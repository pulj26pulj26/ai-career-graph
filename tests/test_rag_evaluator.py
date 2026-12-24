"""S1 指标计算测试；测试数据只存在于测试中。"""

import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from rag_evaluator import (
    collect_failure_samples,
    generation_metrics,
    required_fact_coverage,
    retrieval_metrics,
)


def retrieval_record(sample_id, relevant, retrieved):
    return {
        "id": sample_id,
        "query": f"query-{sample_id}",
        "relevant_docs": relevant,
        "k": 3,
        "retrieved": [{"doc_id": doc_id} for doc_id in retrieved],
    }


def test_recall_and_mrr_use_only_top_k():
    records = [
        retrieval_record("Q1", ["doc1"], ["doc2", "doc1", "doc3"]),
        retrieval_record("Q2", ["doc2"], ["doc2", "doc3", "doc4"]),
        retrieval_record("Q3", ["doc3"], ["doc4", "doc5", "doc6", "doc3"]),
    ]

    result = retrieval_metrics(records, k=3)

    assert result["recall_at_k"] == pytest.approx(2 / 3)
    assert result["mrr_at_k"] == pytest.approx(0.5)
    assert result["details"][0]["first_relevant_rank"] == 2
    assert result["details"][2]["first_relevant_rank"] is None


def test_all_retrieval_misses_have_zero_scores():
    records = [retrieval_record("Q1", ["doc1"], ["doc2", "doc3"])]

    result = retrieval_metrics(records, k=2)

    assert result["recall_at_k"] == 0
    assert result["mrr_at_k"] == 0


def test_empty_retrieval_records_are_rejected():
    with pytest.raises(ValueError, match="不能为空"):
        retrieval_metrics([], k=3)


def test_required_fact_coverage_reports_matched_and_missing():
    result = required_fact_coverage(
        "A1 是 strong 前置，策略为 WARN_AND_ALLOW。",
        ["a1", "warn_and_allow", "missing"],
    )

    assert result["score"] == pytest.approx(2 / 3)
    assert result["matched_facts"] == ["a1", "warn_and_allow"]
    assert result["missing_facts"] == ["missing"]


def test_generation_failures_remain_in_denominator():
    records = [
        {
            "id": "Q1",
            "status": "success",
            "faithfulness": 5.0,
            "answer_relevance": 4.0,
            "required_fact_coverage": 1.0,
        },
        {
            "id": "Q2",
            "status": "generation_error",
            "faithfulness": 0.0,
            "answer_relevance": 0.0,
            "required_fact_coverage": 0.0,
        },
    ]

    result = generation_metrics(records)

    assert result["sample_count"] == 2
    assert result["successful_generation_count"] == 1
    assert result["average_faithfulness"] == 2.5
    assert result["average_answer_relevance"] == 2.0
    assert result["average_required_fact_coverage"] == 0.5


def test_failure_samples_include_retrieval_and_generation_labels():
    retrieval = [retrieval_record("Q1", ["doc1"], ["doc2"])]
    generation = [{
        "id": "Q1",
        "status": "judge_error",
        "faithfulness": 0.0,
        "answer_relevance": 0.0,
        "required_fact_coverage": 0.5,
        "error": "bad json",
    }]

    failures = collect_failure_samples(retrieval, generation)

    assert len(failures) == 1
    assert failures[0]["labels"] == [
        "retrieval_miss",
        "judge_error",
        "required_fact_missing",
        "low_faithfulness",
        "low_answer_relevance",
    ]
    assert failures[0]["generation_error"] == "bad json"


def test_production_evaluator_contains_no_embedded_demo_dataset():
    source = (PROJECT_ROOT / "scripts" / "rag_evaluator.py").read_text(encoding="utf-8")

    assert "M1芯片电压" not in source
    assert "random.uniform" not in source
    assert "retrieved_docs\": [\"doc1" not in source
