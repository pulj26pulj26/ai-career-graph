"""A1/A2 受控证据生成器测试；不访问真实模型。"""

import copy
import hashlib
import json
from pathlib import Path
import sys

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from audit_scenarios import (
    EXPECTED_STATUSES,
    run_controlled_scenarios,
    verify_controlled_results,
)
from run_a1_audit import audit as run_a1_audit
from run_a2_audit import audit as run_a2_audit


@pytest.fixture(scope="module")
def controlled_results(tmp_path_factory):
    project_root = tmp_path_factory.mktemp("controlled-evidence")
    return run_controlled_scenarios(project_root)


def test_all_six_statuses_and_component_assertions_pass(controlled_results):
    assert verify_controlled_results(controlled_results) is True
    assert {
        name: result["status"] for name, result in controlled_results.items()
    } == EXPECTED_STATUSES


def test_fallback_rate_uses_one_request_not_two_primary_calls(controlled_results):
    result = controlled_results["fallback_success"]

    assert result["metrics"]["runs"] == 1
    assert result["metrics"]["component_level_metrics"]["primary"]["calls"] == 2
    assert result["metrics"]["degradation_rate"] == 1.0
    assert result["controlled_harness_calls"] == {"primary": 2, "fallback": 1}


def test_semantic_loss_and_tool_failure_short_circuit_models(controlled_results):
    strict = controlled_results["strict_token_budget"]
    tool = controlled_results["tool_unavailable"]

    assert strict["status"] == "abort"
    assert strict["controlled_harness_calls"]["fallback"] == 0
    assert tool["status"] == "safe_mode"
    assert tool["controlled_harness_calls"] == {"primary": 0, "fallback": 0}


def test_invalid_scenario_result_is_rejected(controlled_results):
    invalid = copy.deepcopy(controlled_results)
    invalid["fallback_success"]["status"] = "success"

    with pytest.raises(AssertionError, match="fallback_success"):
        verify_controlled_results(invalid)


def test_controlled_missing_path_never_deletes_existing_file(tmp_path):
    missing = (
        tmp_path
        / "docs"
        / "evidence"
        / "inputs"
        / "__controlled_missing_file__.txt"
    )
    missing.parent.mkdir(parents=True)
    missing.write_text("user-owned", encoding="utf-8")

    with pytest.raises(FileExistsError, match="避免删除用户文件"):
        run_controlled_scenarios(tmp_path)

    assert missing.read_text(encoding="utf-8") == "user-owned"


def test_a1_trace_contains_scope_provenance_and_all_scenarios(tmp_path):
    report = run_a1_audit(project_root=tmp_path, source_root=PROJECT_ROOT)
    output = tmp_path / "docs" / "evidence" / "a1_trace_log.txt"
    content = output.read_text(encoding="utf-8")

    assert report["all_assertions_passed"] is True
    assert report["evidence_scope"] == "offline_controlled_fault_injection"
    assert report["model_quality_evaluated"] is False
    assert "全部场景及组件级断言：PASS" in content
    for name in EXPECTED_STATUSES:
        assert name in content
    assert not Path(str(output) + ".tmp").exists()


def test_a2_report_records_comparisons_and_non_production_scope(tmp_path):
    report = run_a2_audit(project_root=tmp_path, source_root=PROJECT_ROOT)
    output = (
        tmp_path / "docs" / "evidence" / "a2_fault_injection_audit.json"
    )
    persisted = json.loads(output.read_text(encoding="utf-8"))

    assert persisted == report
    assert report["production_availability_evaluated"] is False
    assert report["token_accounting"] == "scripted_test_values_not_api_usage"
    assert report["behavior_comparisons"]["token_constraint"]["constrained_status"] == "abort"
    assert report["status_counts"]["degraded_success"] == 1
    assert not Path(str(output) + ".tmp").exists()


def test_evidence_source_hashes_match_repaired_code(tmp_path):
    report = run_a2_audit(project_root=tmp_path, source_root=PROJECT_ROOT)

    for relative_path, expected_hash in report["source_sha256"].items():
        actual = hashlib.sha256((PROJECT_ROOT / relative_path).read_bytes()).hexdigest()
        assert actual == expected_hash


def test_controlled_input_is_persisted_for_replay(tmp_path):
    run_controlled_scenarios(tmp_path)
    input_path = (
        tmp_path
        / "docs"
        / "evidence"
        / "inputs"
        / "controlled_summary_input.txt"
    )

    assert input_path.is_file()
    assert "不用于评价模型的语义质量" in input_path.read_text(encoding="utf-8")
