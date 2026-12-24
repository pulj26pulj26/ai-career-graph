"""EvidenceChecker 契约测试；FakeHarness 不访问外部服务。"""

import json
from pathlib import Path
import sys

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from evidence_checker import EvidenceChecker

SOURCE = "def run():\n    return True\n"


def valid_result(status="verified"):
    return {
        "status": status,
        "reason": "基于提交原文的离线测试结论。",
        "missing_signals": [],
        "evidence_anchors": ["def run():"],
        "experience_vector": {
            "complexity": 2,
            "scale": 1,
            "uncertainty": 3,
            "autonomy": 2,
            "evidence_strength": 3,
        },
    }


class FakeHarness:
    def __init__(self, response):
        self.response = response
        self.calls = []

    def ask_deepseek(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        if isinstance(self.response, Exception):
            raise self.response
        return self.response, 10


def make_checker(response):
    harness = FakeHarness(response)
    checker = EvidenceChecker(
        graph_dir=PROJECT_ROOT / "graph",
        harness=harness,
    )
    return checker, harness


def test_valid_verified_response_is_normalized_and_uses_single_harness_attempt():
    checker, harness = make_checker(json.dumps(valid_result()))

    result = checker.review_evidence("A1", SOURCE)

    assert result["status"] == "verified"
    assert result["experience_vector"]["complexity"] == 2.0
    assert len(harness.calls) == 1
    args, kwargs = harness.calls[0]
    assert kwargs["max_retries"] == 1
    assert "0—5" in args[1]
    assert "禁止使用 0—1" in args[1]


def test_markdown_fenced_json_is_accepted():
    response = f"```json\n{json.dumps(valid_result())}\n```"
    checker, _ = make_checker(response)

    result = checker.review_evidence("A1", SOURCE)

    assert result["status"] == "verified"


@pytest.mark.parametrize("status", ["warn", "rejected", "insufficient"])
def test_non_verified_statuses_can_have_anchors(status):
    result = valid_result(status)

    normalized = EvidenceChecker.validate_review_result(result, SOURCE)

    assert normalized["status"] == status


@pytest.mark.parametrize(
    "field",
    [
        "status",
        "reason",
        "missing_signals",
        "evidence_anchors",
        "experience_vector",
    ],
)
def test_missing_required_field_returns_error(field):
    response = valid_result()
    del response[field]
    checker, _ = make_checker(json.dumps(response))

    result = checker.review_evidence("A1", SOURCE)

    assert result["status"] == "error"
    assert "缺少字段" in result["reason"]


@pytest.mark.parametrize("status", ["passed", "error", None, ""])
def test_invalid_model_status_is_rejected(status):
    response = valid_result()
    response["status"] = status
    checker, _ = make_checker(json.dumps(response))

    assert checker.review_evidence("A1", SOURCE)["status"] == "error"


@pytest.mark.parametrize("field", ["missing_signals", "evidence_anchors"])
@pytest.mark.parametrize("value", ["not-a-list", [""], [123], None])
def test_invalid_string_arrays_are_rejected(field, value):
    response = valid_result()
    response[field] = value
    checker, _ = make_checker(json.dumps(response))

    assert checker.review_evidence("A1", SOURCE)["status"] == "error"


@pytest.mark.parametrize(
    "score",
    [-0.1, 5.1, True, "3", None],
)
def test_invalid_vector_score_is_rejected(score):
    response = valid_result()
    response["experience_vector"]["scale"] = score
    checker, _ = make_checker(json.dumps(response))

    result = checker.review_evidence("A1", SOURCE)

    assert result["status"] == "error"
    assert "0—5" in result["reason"]


def test_non_finite_vector_score_is_rejected_by_direct_validator():
    response = valid_result()
    response["experience_vector"]["scale"] = float("nan")

    with pytest.raises(ValueError, match="有限数值"):
        EvidenceChecker.validate_review_result(response, SOURCE)


def test_missing_vector_dimension_is_rejected():
    response = valid_result()
    del response["experience_vector"]["scale"]
    checker, _ = make_checker(json.dumps(response))

    assert checker.review_evidence("A1", SOURCE)["status"] == "error"


def test_extra_vector_dimension_is_rejected():
    response = valid_result()
    response["experience_vector"]["extra"] = 1
    checker, _ = make_checker(json.dumps(response))

    assert checker.review_evidence("A1", SOURCE)["status"] == "error"


def test_verified_requires_at_least_one_anchor():
    response = valid_result()
    response["evidence_anchors"] = []

    with pytest.raises(ValueError, match="至少需要一个"):
        EvidenceChecker.validate_review_result(response, SOURCE)


def test_verified_cannot_contain_missing_signals():
    response = valid_result()
    response["missing_signals"] = ["缺少受控失败日志"]

    with pytest.raises(ValueError, match="必须为空"):
        EvidenceChecker.validate_review_result(response, SOURCE)


def test_anchor_must_exist_verbatim_in_submission():
    response = valid_result()
    response["evidence_anchors"] = ["模型编造的原文"]

    with pytest.raises(ValueError, match="不存在"):
        EvidenceChecker.validate_review_result(response, SOURCE)


@pytest.mark.parametrize("response", ["", None, "no json", "[]", "{broken"])
def test_empty_or_malformed_model_response_returns_error(response):
    checker, _ = make_checker(response)

    result = checker.review_evidence("A1", SOURCE)

    assert result["status"] == "error"
    assert result["evidence_anchors"] == []


def test_harness_exception_is_converted_to_structured_error():
    checker, _ = make_checker(RuntimeError("offline test failure"))

    result = checker.review_evidence("A1", SOURCE)

    assert result["status"] == "error"
    assert "offline test failure" in result["reason"]


def test_unknown_node_does_not_call_model():
    checker, harness = make_checker(json.dumps(valid_result()))

    result = checker.review_evidence("UNKNOWN", SOURCE)

    assert result["status"] == "error"
    assert harness.calls == []
