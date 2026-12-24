"""使用同一版本化评估集执行纯向量／混合检索及混合检索生成评估。"""

import argparse
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import math
import os
import re
import subprocess

from dotenv import load_dotenv
from openai import OpenAI

from rag_evaluator import (
    METRIC_RATIONALE,
    collect_failure_samples,
    generation_metrics,
    required_fact_coverage,
    retrieval_metrics,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(dotenv_path=PROJECT_ROOT / ".env")
DATASET_PATH = Path("evaluation/s1_eval_dataset.json")


def load_dataset(project_root):
    dataset = json.loads(
        (Path(project_root) / DATASET_PATH).read_text(encoding="utf-8")
    )
    documents = dataset["documents"]
    queries = dataset["queries"]
    if not documents or not queries:
        raise ValueError("S1 评估集的文档和查询不能为空。")
    if len(documents) != len(set(documents)):
        raise ValueError("评估集存在重复文档。")
    if len({item["id"] for item in queries}) != len(queries):
        raise ValueError("评估集存在重复查询 ID。")

    known_documents = set(documents)
    for relative_path in documents:
        path = Path(relative_path)
        if path.is_absolute() or ".." in path.parts:
            raise ValueError(f"文档路径必须是仓库内相对路径: {relative_path}")
        if not (Path(project_root) / path).is_file():
            raise FileNotFoundError(f"评估文档不存在: {relative_path}")
    for query in queries:
        if not query["query"].strip() or not query["required_facts"]:
            raise ValueError(f"查询 {query['id']} 缺少问题或事实标签。")
        unknown = set(query["relevant_docs"]) - known_documents
        if unknown:
            raise ValueError(f"查询 {query['id']} 引用了未知文档: {unknown}")
    return dataset


def _usage_dict(response):
    usage = getattr(response, "usage", None)
    return {
        "prompt_tokens": getattr(usage, "prompt_tokens", 0) or 0,
        "completion_tokens": getattr(usage, "completion_tokens", 0) or 0,
        "total_tokens": getattr(usage, "total_tokens", 0) or 0,
    }


class DeepSeekSiliconFlowClient:
    """DeepSeek 负责生成／评审，硅基流动负责 bge-m3 Embedding。"""

    def __init__(self, llm_model=None, embedding_model=None):
        deepseek_key = os.getenv("DEEPSEEK_API_KEY")
        siliconflow_key = os.getenv("SILICONFLOW_API_KEY")
        missing = [
            name
            for name, value in (
                ("DEEPSEEK_API_KEY", deepseek_key),
                ("SILICONFLOW_API_KEY", siliconflow_key),
            )
            if not value
        ]
        if missing:
            raise ValueError(f"缺少环境变量: {', '.join(missing)}")

        self.llm_model = llm_model or os.getenv("DEEPSEEK_MODEL", "deepseek-chat")
        self.embedding_model = embedding_model or os.getenv(
            "SILICONFLOW_EMBED_MODEL", "BAAI/bge-m3"
        )
        self.llm_provider = "deepseek_api"
        self.embedding_provider = "siliconflow_api"
        self.llm_client = OpenAI(
            base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
            api_key=deepseek_key,
            timeout=180,
            max_retries=0,
        )
        self.embedding_client = OpenAI(
            base_url=os.getenv(
                "SILICONFLOW_BASE_URL", "https://api.siliconflow.cn/v1"
            ),
            api_key=siliconflow_key,
            timeout=180,
            max_retries=0,
        )

    def embed(self, texts):
        response = self.embedding_client.embeddings.create(
            model=self.embedding_model,
            input=texts,
        )
        return [item.embedding for item in response.data]

    def chat(self, system_prompt, user_prompt, max_tokens=500):
        response = self.llm_client.chat.completions.create(
            model=self.llm_model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0,
            max_tokens=max_tokens,
        )
        return response.choices[0].message.content or "", _usage_dict(response)


def _cosine_similarity(left, right):
    if len(left) != len(right) or not left:
        raise ValueError("查询与文档向量维度不一致。")
    dot = sum(a * b for a, b in zip(left, right))
    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))
    if not left_norm or not right_norm:
        raise ValueError("Embedding 不能是零向量。")
    return dot / (left_norm * right_norm)


def _keyword_terms(text):
    identifiers = re.findall(r"[A-Za-z]+\d*|\d+(?:\.\d+)?", text.casefold())
    chinese = re.findall(r"[\u4e00-\u9fff]", text)
    bigrams = ["".join(chinese[index : index + 2]) for index in range(len(chinese) - 1)]
    return set(identifiers + bigrams)


def _keyword_score(query, document):
    query_terms = _keyword_terms(query)
    document_terms = _keyword_terms(document)
    if not query_terms or not document_terms:
        return 0.0
    overlap = len(query_terms & document_terms)
    if not overlap:
        return 0.0
    precision = overlap / len(query_terms)
    recall = overlap / len(document_terms)
    f1 = 2 * precision * recall / (precision + recall)

    query_ids = set(re.findall(r"[A-Za-z]+\d+", query.casefold()))
    if query_ids:
        exact_id_score = sum(
            identifier in document.casefold() for identifier in query_ids
        ) / len(query_ids)
        return max(f1, exact_id_score)
    return f1


class HybridRetriever:
    def __init__(self, documents, document_embeddings):
        self.documents = documents
        self.document_embeddings = document_embeddings
        self._query_embeddings = {}

    def _query_embedding(self, query, client):
        if query not in self._query_embeddings:
            self._query_embeddings[query] = client.embed([query])[0]
        return self._query_embeddings[query]

    def retrieve(self, query, client, mode, top_k, weights):
        if mode not in {"pure_vector", "hybrid"}:
            raise ValueError(f"未知检索模式: {mode}")
        query_embedding = self._query_embedding(query, client)
        ranked = []
        for document, embedding in zip(self.documents, self.document_embeddings):
            cosine = _cosine_similarity(query_embedding, embedding)
            semantic = (cosine + 1.0) / 2.0
            keyword = _keyword_score(query, document["content"])
            score = semantic
            if mode == "hybrid":
                score = (
                    weights["semantic"] * semantic
                    + weights["keyword"] * keyword
                )
            ranked.append({
                "doc_id": document["id"],
                "score": score,
                "semantic_score": semantic,
                "keyword_score": keyword,
            })
        ranked.sort(key=lambda item: (-item["score"], item["doc_id"]))
        return ranked[:top_k]


def _context_text(documents, retrieved):
    by_id = {document["id"]: document for document in documents}
    contexts = []
    for item in retrieved:
        document = by_id[item["doc_id"]]
        contexts.append({
            "doc_id": item["doc_id"],
            "content": document["content"],
        })
    return contexts


def _answer_prompt(query, contexts):
    context_block = "\n\n".join(
        f"[{context['doc_id']}]\n{context['content']}" for context in contexts
    )
    return f"问题：{query}\n\n上下文：\n{context_block}"


def generate_answer(client, query, contexts):
    return client.chat(
        "你是受控 RAG 回答器。只能依据给定上下文回答，保留 ID、数字和字段原文；"
        "上下文不足时回答‘无法根据上下文确定’，不要补充外部知识。答案控制在 150 字内。",
        _answer_prompt(query, contexts),
        max_tokens=350,
    )


def parse_judge_response(raw_response):
    try:
        result = json.loads(raw_response.strip())
    except json.JSONDecodeError:
        start = raw_response.find("{")
        end = raw_response.rfind("}")
        if start == -1 or end <= start:
            raise ValueError("评分器未返回 JSON 对象。")
        result = json.loads(raw_response[start : end + 1])
    if not isinstance(result, dict):
        raise ValueError("评分器顶层必须是 JSON 对象。")

    normalized = {}
    for field in ("faithfulness", "answer_relevance"):
        score = result.get(field)
        if isinstance(score, bool) or not isinstance(score, (int, float)):
            raise ValueError(f"{field} 必须是 0—5 分。")
        score = float(score)
        if not math.isfinite(score) or not 0 <= score <= 5:
            raise ValueError(f"{field} 必须是 0—5 分的有限数值。")
        normalized[field] = score
    reason = result.get("reason")
    if not isinstance(reason, str) or not reason.strip():
        raise ValueError("评分器 reason 不能为空。")
    normalized["reason"] = reason
    return normalized


def judge_answer(client, query, contexts, answer):
    raw, usage = client.chat(
        "你是严格的 RAG 评审器。只输出 JSON：faithfulness、answer_relevance、reason。"
        "两个评分均为 0—5 分。Faithfulness 只衡量答案是否被上下文支持；"
        "Relevance 只衡量是否直接回答问题。信息不足或答非所问必须低分。",
        _answer_prompt(query, contexts) + f"\n\n待评答案：{answer}",
        max_tokens=250,
    )
    return parse_judge_response(raw), usage


def _source_commit(project_root):
    try:
        return subprocess.run(
            ["git", "-C", str(project_root), "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def _write_json_atomic(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary, path)


def run_evaluation(project_root, client, output_dir=None):
    project_root = Path(project_root)
    output_dir = Path(output_dir) if output_dir else project_root / "docs" / "evidence"
    dataset = load_dataset(project_root)
    documents = [
        {
            "id": relative_path,
            "content": (project_root / relative_path).read_text(encoding="utf-8"),
        }
        for relative_path in dataset["documents"]
    ]
    retriever = HybridRetriever(documents, client.embed([d["content"] for d in documents]))
    top_k = dataset["top_k"]
    weights = dataset["hybrid_weights"]

    retrieval_records = {}
    for mode in ("pure_vector", "hybrid"):
        retrieval_records[mode] = [
            {
                "id": query["id"],
                "query": query["query"],
                "relevant_docs": query["relevant_docs"],
                "k": top_k,
                "retrieved": retriever.retrieve(
                    query["query"], client, mode, top_k, weights
                ),
            }
            for query in dataset["queries"]
        ]

    generation_records = []
    usage_records = []
    for query, retrieval in zip(dataset["queries"], retrieval_records["hybrid"]):
        contexts = _context_text(documents, retrieval["retrieved"])
        record = {
            "id": query["id"],
            "query": query["query"],
            "contexts": contexts,
            "required_facts": query["required_facts"],
        }
        try:
            answer, generation_usage = generate_answer(
                client, query["query"], contexts
            )
            if not answer.strip():
                raise ValueError("生成器返回空答案。")
            usage_records.append({"id": query["id"], "generation": generation_usage})
            coverage = required_fact_coverage(answer, query["required_facts"])
            record.update({
                "answer": answer,
                "required_fact_coverage": coverage["score"],
                "matched_facts": coverage["matched_facts"],
                "missing_facts": coverage["missing_facts"],
            })
        except Exception as exc:
            record.update({
                "status": "generation_error",
                "answer": "",
                "faithfulness": 0.0,
                "answer_relevance": 0.0,
                "required_fact_coverage": 0.0,
                "error": str(exc),
            })
            generation_records.append(record)
            continue

        try:
            judgment, judge_usage = judge_answer(
                client, query["query"], contexts, answer
            )
            usage_records[-1]["judge"] = judge_usage
            record.update(judgment)
            record["status"] = "success"
        except Exception as exc:
            record.update({
                "status": "judge_error",
                "faithfulness": 0.0,
                "answer_relevance": 0.0,
                "error": str(exc),
            })
        generation_records.append(record)

    retrieval_summary = {
        mode: retrieval_metrics(records, top_k)
        for mode, records in retrieval_records.items()
    }
    generation_summary = generation_metrics(generation_records)
    failures = collect_failure_samples(
        retrieval_records["hybrid"], generation_records
    )
    dataset_bytes = (project_root / DATASET_PATH).read_bytes()
    metadata = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_commit": _source_commit(project_root),
        "dataset_sha256": hashlib.sha256(dataset_bytes).hexdigest(),
        "dataset_path": str(DATASET_PATH),
        "document_count": len(documents),
        "query_count": len(dataset["queries"]),
        "llm_model": getattr(client, "llm_model", "test-double"),
        "embedding_model": getattr(client, "embedding_model", "test-double"),
        "llm_provider": getattr(client, "llm_provider", "test-double"),
        "embedding_provider": getattr(client, "embedding_provider", "test-double"),
        "usage_source": "deepseek_and_siliconflow_openai_response_usage",
    }
    report = {
        "schema_version": "s1-real-rag-evaluation-v1",
        **metadata,
        "configuration": {
            "top_k": top_k,
            "hybrid_weights": weights,
            "generation_mode": "hybrid",
            "temperature": 0,
        },
        "retrieval": {
            "metrics": retrieval_summary,
            "records": retrieval_records,
        },
        "generation": {
            "metrics": generation_summary,
            "records": generation_records,
            "usage": usage_records,
        },
        "failure_samples": failures,
        "metric_rationale": METRIC_RATIONALE,
        "limitations": "六个仓库冒烟样本只验证评估流水线，不能外推为大规模 RAG 质量；LLM 评分存在主观性，需结合逐字事实覆盖率和人工抽检。",
    }
    generation_report = {
        "schema_version": "s1-generation-evaluation-v1",
        **metadata,
        "generation_mode": "hybrid",
        **report["generation"],
        "failure_samples": failures,
        "metric_rationale": METRIC_RATIONALE["generation"],
    }
    _write_json_atomic(output_dir / "s1_eval_report.json", report)
    _write_json_atomic(output_dir / "s1_generation_eval.json", generation_report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--validate-data", action="store_true", help="只校验评估集，不调用模型")
    parser.add_argument("--llm-model")
    parser.add_argument("--embed-model")
    parser.add_argument("--output-dir")
    args = parser.parse_args()

    if args.validate_data:
        dataset = load_dataset(PROJECT_ROOT)
        print(
            f"评估集有效：{len(dataset['documents'])} 个文档，"
            f"{len(dataset['queries'])} 个查询；未调用模型。"
        )
        return 0

    client = DeepSeekSiliconFlowClient(
        llm_model=args.llm_model,
        embedding_model=args.embed_model,
    )
    report = run_evaluation(PROJECT_ROOT, client, output_dir=args.output_dir)
    print(json.dumps({
        "retrieval": {
            mode: {
                "recall_at_k": values["recall_at_k"],
                "mrr_at_k": values["mrr_at_k"],
            }
            for mode, values in report["retrieval"]["metrics"].items()
        },
        "generation": report["generation"]["metrics"],
        "failure_sample_count": len(report["failure_samples"]),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
