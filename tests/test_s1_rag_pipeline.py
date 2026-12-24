"""S1 真实流水线的离线测试；FakeClient 不访问任何外部 API。"""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

import s1_rag_pipeline as pipeline_module
from s1_rag_pipeline import (
    DeepSeekSiliconFlowClient,
    HybridRetriever,
    _cosine_similarity,
    load_dataset,
    parse_judge_response,
    run_evaluation,
)


ANSWERS = {
    "Q01": "M1 携带评估指标定义 + 失败样本分类表，在 A2 / 组件级指标设计消费。",
    "Q02": "A2 的 strong 前置节点是 A1。",
    "Q03": "最多同时激活 2 个节点。",
    "Q04": "采用 warn_and_allow，允许进入但给出预警，不直接阻断。",
    "Q05": "S2 的 evidence_strength 目标评分是 4。",
    "Q06": "返回 abort，不切换备用模型。",
}


class FakeClient:
    llm_model = "fake-llm"
    embedding_model = "fake-embedding"

    def __init__(self):
        self.embed_calls = []
        self.chat_calls = []
        self.query_ids = []

    def embed(self, texts):
        self.embed_calls.append(list(texts))
        vectors = []
        for text in texts:
            digest = hashlib.sha256(text.encode("utf-8")).digest()
            vectors.append([1 + digest[index] for index in range(4)])
        return vectors

    def chat(self, system_prompt, user_prompt, max_tokens=500):
        self.chat_calls.append((system_prompt, user_prompt))
        usage = {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}
        if system_prompt.startswith("你是受控 RAG 回答器"):
            query_id = self._query_id(user_prompt)
            self.query_ids.append(query_id)
            return ANSWERS[query_id], usage
        return json.dumps({
            "faithfulness": 5,
            "answer_relevance": 4,
            "reason": "离线测试评分。",
        }), usage

    @staticmethod
    def _query_id(user_prompt):
        markers = {
            "Q01": "M1 迁移边",
            "Q02": "A2 节点声明",
            "Q03": "最多允许同时激活",
            "Q04": "strong 前置依赖",
            "Q05": "S2 节点",
            "Q06": "SemanticLossError",
        }
        for query_id, marker in markers.items():
            if marker in user_prompt:
                return query_id
        raise AssertionError("测试替身收到未知查询。")


def copy_evaluation_inputs(tmp_path):
    dataset_path = Path("evaluation/s1_eval_dataset.json")
    target = tmp_path / dataset_path
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(PROJECT_ROOT / dataset_path, target)
    dataset = json.loads(target.read_text(encoding="utf-8"))
    for relative_path in dataset["documents"]:
        destination = tmp_path / relative_path
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(PROJECT_ROOT / relative_path, destination)
    return dataset


def test_complete_six_sample_pipeline_with_fake_client(tmp_path):
    copy_evaluation_inputs(tmp_path)
    client = FakeClient()

    report = run_evaluation(tmp_path, client, output_dir=tmp_path / "evidence")

    assert report["query_count"] == 6
    assert set(report["retrieval"]["records"]) == {"pure_vector", "hybrid"}
    assert len(report["generation"]["records"]) == 6
    assert report["generation"]["metrics"]["successful_generation_count"] == 6
    assert report["generation"]["metrics"]["average_required_fact_coverage"] == 1.0
    assert all(
        set(failure["labels"]) <= {"retrieval_miss"}
        for failure in report["failure_samples"]
    )
    assert len(client.embed_calls) == 7  # 文档一批 + 六个缓存查询
    assert len(client.chat_calls) == 12  # 六次生成 + 六次评分
    assert all(
        len(record["retrieved"]) == 3
        for record in report["retrieval"]["records"]["hybrid"]
    )

    combined = json.loads(
        (tmp_path / "evidence" / "s1_eval_report.json").read_text(encoding="utf-8")
    )
    generation = json.loads(
        (tmp_path / "evidence" / "s1_generation_eval.json").read_text(encoding="utf-8")
    )
    assert combined["schema_version"] == "s1-real-rag-evaluation-v1"
    assert len(generation["records"]) == 6
    assert len(generation["usage"]) == 6


def test_empty_generation_is_recorded_and_not_judged(tmp_path):
    copy_evaluation_inputs(tmp_path)

    class EmptyAnswerClient(FakeClient):
        def chat(self, system_prompt, user_prompt, max_tokens=500):
            if system_prompt.startswith("你是受控 RAG 回答器") and "M1 迁移边" in user_prompt:
                self.chat_calls.append((system_prompt, user_prompt))
                return "", {"prompt_tokens": 1, "completion_tokens": 0, "total_tokens": 1}
            return super().chat(system_prompt, user_prompt, max_tokens)

    client = EmptyAnswerClient()
    report = run_evaluation(tmp_path, client, output_dir=tmp_path / "evidence")
    first = report["generation"]["records"][0]

    assert first["status"] == "generation_error"
    assert first["faithfulness"] == 0
    assert first["required_fact_coverage"] == 0
    assert "空答案" in first["error"]
    assert len(client.chat_calls) == 11
    assert report["generation"]["metrics"]["successful_generation_count"] == 5


def test_judge_error_keeps_answer_but_scores_zero(tmp_path):
    copy_evaluation_inputs(tmp_path)

    class BadJudgeClient(FakeClient):
        def chat(self, system_prompt, user_prompt, max_tokens=500):
            if system_prompt.startswith("你是严格") and "M1 迁移边" in user_prompt:
                self.chat_calls.append((system_prompt, user_prompt))
                return "bad-json", {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}
            return super().chat(system_prompt, user_prompt, max_tokens)

    client = BadJudgeClient()
    report = run_evaluation(tmp_path, client, output_dir=tmp_path / "evidence")
    first = report["generation"]["records"][0]

    assert first["status"] == "judge_error"
    assert "评估指标定义" in first["answer"]
    assert first["faithfulness"] == 0
    assert first["required_fact_coverage"] == 1.0
    assert any(
        failure["id"] == "Q01" and "judge_error" in failure["labels"]
        for failure in report["failure_samples"]
    )


def test_hybrid_keyword_channel_rewards_exact_identifier():
    documents = [
        {"id": "a.yaml", "content": "M2 迁移边"},
        {"id": "b.yaml", "content": "M1 迁移边"},
    ]
    client = FakeClient()
    client.embed = lambda texts: [[1.0, 0.0] for _ in texts]
    retriever = HybridRetriever(documents, [[1.0, 0.0], [1.0, 0.0]])

    result = retriever.retrieve(
        "M1 的工件是什么？",
        client,
        mode="hybrid",
        top_k=1,
        weights={"semantic": 0.7, "keyword": 0.3},
    )

    assert result[0]["doc_id"] == "b.yaml"
    assert result[0]["keyword_score"] == 1.0


@pytest.mark.parametrize(
    "raw,field",
    [
        (json.dumps({"faithfulness": 6, "answer_relevance": 4, "reason": "x"}), "faithfulness"),
        (json.dumps({"faithfulness": True, "answer_relevance": 4, "reason": "x"}), "faithfulness"),
        (json.dumps({"faithfulness": 5, "answer_relevance": 4}), "reason"),
    ],
)
def test_invalid_judge_contract_is_rejected(raw, field):
    with pytest.raises(ValueError, match=field):
        parse_judge_response(raw)


def test_fenced_judge_json_is_accepted():
    raw = '```json\n{"faithfulness": 5, "answer_relevance": 4, "reason": "ok"}\n```'

    result = parse_judge_response(raw)

    assert result["faithfulness"] == 5.0
    assert result["answer_relevance"] == 4.0


def test_zero_vector_is_rejected():
    with pytest.raises(ValueError, match="零向量"):
        _cosine_similarity([0, 0], [1, 0])


def test_dataset_rejects_unknown_relevant_document(tmp_path):
    copy_evaluation_inputs(tmp_path)
    path = tmp_path / "evaluation" / "s1_eval_dataset.json"
    dataset = json.loads(path.read_text(encoding="utf-8"))
    dataset["queries"][0]["relevant_docs"] = ["not-in-corpus.md"]
    path.write_text(json.dumps(dataset), encoding="utf-8")

    with pytest.raises(ValueError, match="未知文档"):
        load_dataset(tmp_path)


def test_pipeline_contains_no_random_score_generation():
    source = (PROJECT_ROOT / "scripts" / "s1_rag_pipeline.py").read_text(encoding="utf-8")

    assert "random.uniform" not in source
    assert "eval_script.py" not in source


def test_provider_client_requires_both_keys_without_printing_them(monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.delenv("SILICONFLOW_API_KEY", raising=False)

    with pytest.raises(ValueError) as error:
        DeepSeekSiliconFlowClient()

    assert "DEEPSEEK_API_KEY" in str(error.value)
    assert "SILICONFLOW_API_KEY" in str(error.value)


def test_provider_client_separates_deepseek_and_siliconflow(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-deepseek-key")
    monkeypatch.setenv("SILICONFLOW_API_KEY", "test-siliconflow-key")
    created = []

    class FakeOpenAI:
        def __init__(self, **kwargs):
            created.append(kwargs)

    monkeypatch.setattr(pipeline_module, "OpenAI", FakeOpenAI)
    client = DeepSeekSiliconFlowClient()

    assert client.llm_provider == "deepseek_api"
    assert client.embedding_provider == "siliconflow_api"
    assert client.llm_model == "deepseek-chat"
    assert client.embedding_model == "BAAI/bge-m3"
    assert created[0]["base_url"] == "https://api.deepseek.com"
    assert created[1]["base_url"] == "https://api.siliconflow.cn/v1"
    assert created[0]["api_key"] != created[1]["api_key"]


def test_dataset_is_versioned_outside_ignored_data_directory():
    assert pipeline_module.DATASET_PATH.parts[0] == "evaluation"
    assert (PROJECT_ROOT / pipeline_module.DATASET_PATH).is_file()


def test_module_import_from_stdin_uses_explicit_dotenv_path():
    environment = dict(os.environ)
    environment["PYTHONPATH"] = os.pathsep.join([
        str(PROJECT_ROOT / "scripts"),
        environment.get("PYTHONPATH", ""),
    ])
    process = subprocess.run(
        [sys.executable, "-"],
        input="import s1_rag_pipeline\nprint('import-ok')\n",
        text=True,
        capture_output=True,
        cwd=PROJECT_ROOT,
        env=environment,
        check=False,
    )

    assert process.returncode == 0, process.stderr
    assert "import-ok" in process.stdout
