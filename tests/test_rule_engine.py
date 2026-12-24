"""OntologyRuleEngine 离线回归测试；不调用任何外部模型。"""

from pathlib import Path
import math
import sys

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from rule_engine import OntologyRuleEngine


@pytest.fixture
def engine():
    return OntologyRuleEngine(graph_dir=str(PROJECT_ROOT / "graph"))


def test_a2_prerequisite_comes_from_nodes_not_migration_edges(engine):
    warnings = engine.check_prerequisite_warning("A2")

    assert len(warnings) == 1
    assert "A1" in warnings[0]
    assert "S1" not in warnings[0]
    assert "不阻断" in warnings[0]


def test_moderate_prerequisite_honors_silent_allow_policy(engine):
    assert engine.check_prerequisite_warning("S3") == []


def test_node_without_prerequisites_has_no_warnings(engine):
    assert engine.check_prerequisite_warning("S1") == []


def test_evidence_gate_checks_target_nodes_own_status(engine):
    passed, message = engine.check_evidence_gate("A2", "verified")

    assert passed is True
    assert "A2" in message
    assert "S1" not in message


@pytest.mark.parametrize("status", ["warn", "missing", None, ""])
def test_evidence_gate_rejects_non_verified_status(engine, status):
    passed, message = engine.check_evidence_gate("A2", status)

    assert passed is False
    assert "A2" in message


@pytest.mark.parametrize(
    "method_name,args",
    [
        ("check_prerequisite_warning", ("UNKNOWN",)),
        ("check_evidence_gate", ("UNKNOWN", "verified")),
        ("get_node_requirements", ("UNKNOWN",)),
        ("compute_gap", ("UNKNOWN", {})),
        ("check_parallel_limit", ([], "UNKNOWN")),
    ],
)
def test_unknown_node_raises_instead_of_falling_back_to_a1(
    engine, method_name, args
):
    with pytest.raises(ValueError, match="未知节点"):
        getattr(engine, method_name)(*args)


def test_parallel_limit_uses_actual_active_nodes(engine):
    assert engine.check_parallel_limit([], "A2")[0] is True
    assert engine.check_parallel_limit(["S2"], "A2")[0] is True
    assert engine.check_parallel_limit(["S2"], "S2")[0] is False
    assert engine.check_parallel_limit(["A1", "S2"], "A2")[0] is False


def test_unknown_existing_active_node_is_rejected(engine):
    with pytest.raises(ValueError, match="未知节点"):
        engine.check_parallel_limit(["UNKNOWN"], "A2")


def test_vector_validation_uses_zero_to_five_scale_and_legacy_alias(engine):
    source = {
        "complexity": 2,
        "scale": 1,
        "uncertainty": 3,
        "autonomy": 2,
        "evidence": 3,
    }

    normalized = engine.validate_experience_vector(source)

    assert normalized["evidence_strength"] == 3.0
    assert "evidence" not in normalized
    assert source["evidence"] == 3
    assert "evidence_strength" not in source


def test_missing_vector_dimensions_default_to_zero(engine):
    normalized = engine.validate_experience_vector({"complexity": 2})

    assert normalized == {
        "complexity": 2.0,
        "scale": 0.0,
        "uncertainty": 0.0,
        "autonomy": 0.0,
        "evidence_strength": 0.0,
    }


@pytest.mark.parametrize(
    "score",
    [-0.01, 5.01, float("nan"), float("inf"), True, "3"],
)
def test_invalid_vector_scores_are_rejected(engine, score):
    with pytest.raises(ValueError):
        engine.validate_experience_vector({"complexity": score})


def test_non_dictionary_vector_is_rejected(engine):
    with pytest.raises(ValueError, match="字典"):
        engine.validate_experience_vector(None)


def test_compute_gap_truncates_overflow_to_zero(engine):
    user_vector = {
        "complexity": 4,
        "scale": 1,
        "uncertainty": 2,
        "autonomy": 2,
        "evidence_strength": 3,
    }

    gap, total_gap = engine.compute_gap("A2", user_vector)

    assert gap["complexity"] == 0.0
    assert gap["uncertainty"] == 1.0
    assert total_gap == 1.0
    assert math.isclose(total_gap, sum(gap.values()))


def test_vector_unlock_requires_verified_evidence(engine):
    requirements = engine.get_node_requirements("A2")

    unlocked, detail = engine.can_unlock_by_vector("A2", requirements, "warn")

    assert unlocked is False
    assert "A2" in detail


def test_vector_unlock_requires_evidence_strength_dimension(engine):
    requirements = dict(engine.get_node_requirements("A2"))
    requirements["evidence_strength"] -= 1

    unlocked, gap = engine.can_unlock_by_vector("A2", requirements, "verified")

    assert unlocked is False
    assert gap["evidence_strength"] == 1.0


def test_vector_unlock_rejects_total_gap_above_two(engine):
    unlocked, gap = engine.can_unlock_by_vector(
        "A2",
        {"evidence_strength": 3},
        "verified",
    )

    assert unlocked is False
    assert sum(gap.values()) > 2


def test_vector_unlock_accepts_requirements_with_verified_evidence(engine):
    requirements = engine.get_node_requirements("A2")

    unlocked, gap = engine.can_unlock_by_vector("A2", requirements, "verified")

    assert unlocked is True
    assert sum(gap.values()) == 0.0
