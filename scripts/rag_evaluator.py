"""S1 纯指标计算：输入真实运行记录，不内置数据集、检索结果或答案。"""

JUDGE_PASS_THRESHOLD = 4.0


def _doc_ids(record):
    return [item["doc_id"] for item in record["retrieved"]]


def retrieval_metrics(records, k):
    """计算 Top-K Recall 与 MRR；排名只截取 Top-K。"""
    if not records:
        raise ValueError("检索评估记录不能为空。")
    if not isinstance(k, int) or isinstance(k, bool) or k < 1:
        raise ValueError("k 必须是大于等于 1 的整数。")

    hits = 0
    reciprocal_ranks = []
    details = []
    for record in records:
        relevant = set(record["relevant_docs"])
        ranked_ids = _doc_ids(record)[:k]
        first_relevant_rank = next(
            (
                rank
                for rank, doc_id in enumerate(ranked_ids, start=1)
                if doc_id in relevant
            ),
            None,
        )
        hit = first_relevant_rank is not None
        hits += int(hit)
        reciprocal_rank = 1.0 / first_relevant_rank if hit else 0.0
        reciprocal_ranks.append(reciprocal_rank)
        details.append({
            "id": record["id"],
            "hit": hit,
            "first_relevant_rank": first_relevant_rank,
            "reciprocal_rank": reciprocal_rank,
        })

    total = len(records)
    return {
        "k": k,
        "sample_count": total,
        "recall_at_k": hits / total,
        "mrr_at_k": sum(reciprocal_ranks) / total,
        "details": details,
    }


def required_fact_coverage(answer, required_facts):
    """字面事实覆盖率；它是可复核代理指标，不等于完整语义正确率。"""
    if not required_facts:
        raise ValueError("required_facts 不能为空。")
    normalized_answer = (answer or "").casefold()
    matched = [
        fact for fact in required_facts if fact.casefold() in normalized_answer
    ]
    missing = [fact for fact in required_facts if fact not in matched]
    return {
        "score": len(matched) / len(required_facts),
        "matched_facts": matched,
        "missing_facts": missing,
    }


def generation_metrics(records):
    """生成失败和评分失败保留在分母中，按 0 分计入，避免隐藏失败样本。"""
    if not records:
        raise ValueError("生成评估记录不能为空。")

    total = len(records)
    return {
        "sample_count": total,
        "successful_generation_count": sum(
            record["status"] == "success" for record in records
        ),
        "average_faithfulness": sum(
            record.get("faithfulness", 0.0) for record in records
        ) / total,
        "average_answer_relevance": sum(
            record.get("answer_relevance", 0.0) for record in records
        ) / total,
        "average_required_fact_coverage": sum(
            record.get("required_fact_coverage", 0.0) for record in records
        ) / total,
        "judge_pass_threshold": JUDGE_PASS_THRESHOLD,
    }


def collect_failure_samples(retrieval_records, generation_records=None):
    failures = []
    generation_by_id = {
        record["id"]: record for record in generation_records or []
    }

    for retrieval in retrieval_records:
        labels = []
        k = retrieval["k"]
        relevant = set(retrieval["relevant_docs"])
        if not relevant.intersection(_doc_ids(retrieval)[:k]):
            labels.append("retrieval_miss")

        generation = generation_by_id.get(retrieval["id"])
        if generation is not None:
            if generation["status"] != "success":
                labels.append(generation["status"])
            if generation.get("required_fact_coverage", 0.0) < 1.0:
                labels.append("required_fact_missing")
            if generation.get("faithfulness", 0.0) < JUDGE_PASS_THRESHOLD:
                labels.append("low_faithfulness")
            if generation.get("answer_relevance", 0.0) < JUDGE_PASS_THRESHOLD:
                labels.append("low_answer_relevance")

        if labels:
            failures.append({
                "id": retrieval["id"],
                "query": retrieval["query"],
                "labels": labels,
                "retrieved_doc_ids": _doc_ids(retrieval),
                "generation_error": (
                    generation.get("error") if generation is not None else None
                ),
            })
    return failures


METRIC_RATIONALE = {
    "retrieval": "Recall@K 检查正确文档是否进入候选池，MRR@K 检查首个正确文档的位置；当前标签是二元相关，不采用 NDCG。",
    "generation": "Faithfulness 与 Answer Relevance 使用固定 Prompt 的 LLM-as-a-Judge；required_fact_coverage 提供可逐字复核的确定性代理指标。",
    "comparison": "纯向量与混合检索使用同一评估集、同一文档版本和同一 Top-K；生成侧只评估混合检索，避免重复生成造成不必要消耗。",
}
