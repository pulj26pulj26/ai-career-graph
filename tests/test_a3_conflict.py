"""A3 真实冲突检测、有限重试、审计日志与来源绑定测试。"""

import copy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from uuid import UUID

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from multi_agent_protocol import (
    AgentMessage,
    CriticAgent,
    MultiAgentCollaboration,
    ParserAgent,
)
import run_a3_audit
from run_a3_audit import (
    EXPECTED_STATUSES,
    SOURCE_FILES,
    audit,
    run_controlled_scenarios,
    source_metadata,
    verify_controlled_results,
)

TRACE_ID = str(UUID(int=300))


def conflict_collaboration(max_reparse=1):
    return MultiAgentCollaboration(
        ParserAgent(),
        CriticAgent(required_skills=["Python", "Agent", "Foundry"]),
        max_reparse=max_reparse,
    )


def test_conflict_is_derived_from_actual_parser_payload():
    collaboration = conflict_collaboration()
    result = collaboration.run(
        "jd-conflict",
        "只写了 Python。",
        supplemental_text="补充 Agent 与 Foundry。",
        trace_id=TRACE_ID,
    )

    request = result.messages[1]
    assert request.action == "request_reparse"
    assert request.payload["missing_skills"] == ["Agent", "Foundry"]
    assert request.payload["jd_id"] == "jd-conflict"
    assert request.payload["attempt"] == 0


def test_reparse_uses_supplemental_context_and_then_is_accepted():
    result = conflict_collaboration().run(
        "jd-resolved",
        "只写了 Python。",
        supplemental_text="补充 Agent 与 Foundry。",
        trace_id=TRACE_ID,
    )

    assert result.status == "success"
    assert result.reparse_count == 1
    assert set(result.validated_skills) == {"Python", "Agent", "Foundry"}
    assert [message.action for message in result.messages] == [
        "review_skills",
        "request_reparse",
        "review_skills",
        "accept",
    ]
    assert result.messages[-1].payload["reparse_count"] == 1


def test_unresolved_conflict_exits_to_human_review_not_false_success():
    result = conflict_collaboration().run(
        "jd-unresolved",
        "只写了 Python。",
        supplemental_text="只补充 Agent。",
        trace_id=TRACE_ID,
    )

    assert result.status == "human_review"
    assert result.missing_skills == ("Foundry",)
    assert result.validated_skills == ()
    assert result.reparse_count == 1
    assert [message.action for message in result.messages][-2:] == [
        "request_reparse",
        "human_review",
    ]
    assert len(result.messages) == 5


def test_missing_supplemental_context_does_not_trigger_empty_retry_loop():
    result = conflict_collaboration(max_reparse=2).run(
        "jd-no-context", "只写了 Python。", trace_id=TRACE_ID
    )

    assert result.status == "human_review"
    assert result.reparse_count == 0
    assert len(result.messages) == 3
    assert result.missing_skills == ("Agent", "Foundry")


def test_all_controlled_scenarios_and_message_chains_pass():
    results = run_controlled_scenarios()

    assert verify_controlled_results(results) is True
    assert {name: result["status"] for name, result in results.items()} == EXPECTED_STATUSES
    for result in results.values():
        for raw_message in result["messages"]:
            assert AgentMessage.from_dict(raw_message).to_dict() == raw_message


def test_behavior_drift_is_rejected_before_any_log_is_written(tmp_path, monkeypatch):
    invalid = run_controlled_scenarios()
    invalid["conflict_unresolved"]["status"] = "success"
    monkeypatch.setattr(run_a3_audit, "run_controlled_scenarios", lambda: invalid)

    with pytest.raises(AssertionError, match="conflict_unresolved"):
        audit(
            project_root=tmp_path,
            source_root=PROJECT_ROOT,
            require_commit=False,
        )

    assert not (tmp_path / "docs/evidence/a3_collab_log.txt").exists()
    assert not (tmp_path / "docs/evidence/a3_collab_fail_log.txt").exists()


def test_audit_generates_real_success_and_failure_logs_in_temp_directory(tmp_path):
    report = audit(
        project_root=tmp_path,
        source_root=PROJECT_ROOT,
        require_commit=False,
    )
    success_path = tmp_path / "docs/evidence/a3_collab_log.txt"
    failure_path = tmp_path / "docs/evidence/a3_collab_fail_log.txt"
    success = json.loads(success_path.read_text(encoding="utf-8"))
    failure = json.loads(failure_path.read_text(encoding="utf-8"))

    assert report["all_assertions_passed"] is True
    assert report["external_api_calls"] == 0
    assert report["model_quality_evaluated"] is False
    assert report["production_availability_evaluated"] is False
    assert success["scenario_order"] == ["direct_success", "conflict_resolved"]
    assert failure["scenario_order"] == ["conflict_unresolved"]
    assert failure["scenarios"]["conflict_unresolved"]["status"] == "human_review"
    assert all(item["status"] == "PASS" for item in failure["assertions"])
    assert "Trace ID: conflict-001" not in failure_path.read_text(encoding="utf-8")
    assert not Path(str(success_path) + ".tmp").exists()
    assert not Path(str(failure_path) + ".tmp").exists()


def test_audit_hashes_match_the_repaired_source_files(tmp_path):
    report = audit(
        project_root=tmp_path,
        source_root=PROJECT_ROOT,
        require_commit=False,
    )

    assert set(report["source_sha256"]) == set(SOURCE_FILES)
    for relative_path, expected in report["source_sha256"].items():
        actual = hashlib.sha256((PROJECT_ROOT / relative_path).read_bytes()).hexdigest()
        assert actual == expected


def test_formal_metadata_requires_committed_clean_source_files(tmp_path):
    for relative_path in SOURCE_FILES:
        destination = tmp_path / relative_path
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(PROJECT_ROOT / relative_path, destination)

    subprocess.run(["git", "-C", str(tmp_path), "init", "-q"], check=True)
    subprocess.run(
        ["git", "-C", str(tmp_path), "config", "user.email", "a3-test@example.invalid"],
        check=True,
    )
    subprocess.run(
        ["git", "-C", str(tmp_path), "config", "user.name", "A3 Test"],
        check=True,
    )
    subprocess.run(["git", "-C", str(tmp_path), "add", "--", *SOURCE_FILES], check=True)
    subprocess.run(
        ["git", "-C", str(tmp_path), "commit", "-q", "-m", "test A3 sources"],
        check=True,
    )

    metadata = source_metadata(tmp_path, require_commit=True)
    expected_commit = subprocess.run(
        ["git", "-C", str(tmp_path), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    assert metadata["source_commit"] == expected_commit

    (tmp_path / SOURCE_FILES[0]).write_text("# uncommitted drift\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="未提交或仍有修改"):
        source_metadata(tmp_path, require_commit=True)


def test_tampered_missing_skill_is_detected_by_audit_assertions():
    invalid = copy.deepcopy(run_controlled_scenarios())
    invalid["conflict_unresolved"]["missing_skills"] = []

    with pytest.raises(AssertionError, match="缺失技能"):
        verify_controlled_results(invalid)
