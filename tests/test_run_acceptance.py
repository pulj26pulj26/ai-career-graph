"""六节点验收清单与重试测试；不会实例化真实 AIHarness。"""

import json
from pathlib import Path
import sys

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from run_acceptance import (
    ACCEPTANCE_SET,
    NODE_IDS,
    print_plan,
    run_acceptance,
    validate_acceptance_set,
)


def review_result(status="verified"):
    return {
        "status": status,
        "reason": "离线验收测试。",
        "missing_signals": [],
        "evidence_anchors": ["code"],
        "experience_vector": {
            "complexity": 2.0,
            "scale": 1.0,
            "uncertainty": 2.0,
            "autonomy": 1.0,
            "evidence_strength": 2.0,
        },
    }


class FakeChecker:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = []

    def review_evidence(self, node, submission):
        self.calls.append((node, submission))
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def write_artifacts(project_root, paths, content="code\nlog\n"):
    for relative_path in paths:
        path = project_root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")


def one_node_set(paths=None):
    return [{"node": "A1", "artifacts": paths or ["a.py"]}]


def test_default_acceptance_set_covers_six_nodes_with_correct_sources():
    validate_acceptance_set(ACCEPTANCE_SET, expected_nodes=NODE_IDS)

    assert tuple(item["node"] for item in ACCEPTANCE_SET) == NODE_IDS
    by_node = {item["node"]: item["artifacts"] for item in ACCEPTANCE_SET}
    assert "apps/ai-career-coach/workflow.yml" not in by_node["A3"]
    assert "scripts/multi_agent_protocol.py" in by_node["A3"]
    assert "docs/evidence/s1_generation_eval.json" in by_node["S1"]
    assert "scripts/s1_rag_pipeline.py" in by_node["S1"]
    assert "evaluation/s1_eval_dataset.json" in by_node["S1"]
    assert "docs/evidence/a2_fault_injection_audit.json" in by_node["A2"]
    assert "docs/evidence/a2_production_audit.json" not in by_node["A2"]
    assert "scripts/run_a1_audit.py" in by_node["A1"]
    assert "README.md" in by_node["A1"]
    assert "docs/evidence/git_history.txt" in by_node["A1"]
    assert "scripts/audit_scenarios.py" in by_node["A2"]
    assert all(
        "review-quarantine" not in path
        for artifacts in by_node.values()
        for path in artifacts
    )


def test_missing_file_short_circuits_without_model_call(tmp_path):
    checker = FakeChecker([review_result()])
    write_artifacts(tmp_path, ["a.py"])

    report = run_acceptance(
        checker=checker,
        acceptance_set=one_node_set(["a.py", "missing.log"]),
        project_root=tmp_path,
        report_path=tmp_path / "out" / "report.json",
        retry_delay=0,
    )

    assert checker.calls == []
    assert report[0]["status"] == "missing_file"
    assert report[0]["missing_files"] == ["missing.log"]
    assert report[0]["attempts"] == 0
    assert report[0]["attempt_history"] == []
    assert not (tmp_path / "out" / "report.json.tmp").exists()


def test_multiple_artifacts_are_all_mounted_into_submission(tmp_path):
    checker = FakeChecker([review_result()])
    write_artifacts(tmp_path, ["a.py"], "alpha-code\n")
    write_artifacts(tmp_path, ["trace.log"], "beta-trace\n")

    report = run_acceptance(
        checker=checker,
        acceptance_set=one_node_set(["a.py", "trace.log"]),
        project_root=tmp_path,
        report_path=tmp_path / "report.json",
        retry_delay=0,
    )

    submission = checker.calls[0][1]
    assert "a.py" in submission and "alpha-code" in submission
    assert "trace.log" in submission and "beta-trace" in submission
    assert report[0]["status"] == "verified"
    assert report[0]["attempts"] == 1


def test_error_is_retried_up_to_three_attempts(tmp_path):
    checker = FakeChecker([
        review_result("error"),
        review_result("error"),
        review_result("verified"),
    ])
    write_artifacts(tmp_path, ["a.py"])

    report = run_acceptance(
        checker=checker,
        acceptance_set=one_node_set(),
        project_root=tmp_path,
        report_path=tmp_path / "report.json",
        max_attempts=3,
        retry_delay=0,
    )

    assert len(checker.calls) == 3
    assert report[0]["status"] == "verified"
    assert report[0]["attempts"] == 3
    assert report[0]["attempt_history"] == [
        {"attempt": 1, "status": "error", "reason": "离线验收测试。"},
        {"attempt": 2, "status": "error", "reason": "离线验收测试。"},
        {"attempt": 3, "status": "verified", "reason": "离线验收测试。"},
    ]


def test_non_error_status_is_not_retried(tmp_path):
    checker = FakeChecker([review_result("warn")])
    write_artifacts(tmp_path, ["a.py"])

    report = run_acceptance(
        checker=checker,
        acceptance_set=one_node_set(),
        project_root=tmp_path,
        report_path=tmp_path / "report.json",
        max_attempts=3,
        retry_delay=0,
    )

    assert len(checker.calls) == 1
    assert report[0]["status"] == "warn"
    assert report[0]["attempts"] == 1
    assert report[0]["attempt_history"] == [
        {"attempt": 1, "status": "warn", "reason": "离线验收测试。"}
    ]


def test_error_stops_at_configured_attempt_limit(tmp_path):
    checker = FakeChecker([review_result("error"), review_result("error")])
    write_artifacts(tmp_path, ["a.py"])

    report = run_acceptance(
        checker=checker,
        acceptance_set=one_node_set(),
        project_root=tmp_path,
        report_path=tmp_path / "report.json",
        max_attempts=2,
        retry_delay=0,
    )

    assert len(checker.calls) == 2
    assert report[0]["status"] == "error"
    assert report[0]["attempts"] == 2


def test_empty_evidence_file_does_not_call_model(tmp_path):
    checker = FakeChecker([review_result()])
    write_artifacts(tmp_path, ["a.py"], "  \n")

    report = run_acceptance(
        checker=checker,
        acceptance_set=one_node_set(),
        project_root=tmp_path,
        report_path=tmp_path / "report.json",
        retry_delay=0,
    )

    assert checker.calls == []
    assert report[0]["status"] == "missing_file"
    assert "为空" in report[0]["reason"]


@pytest.mark.parametrize(
    "acceptance_set,match",
    [
        ([{"node": "UNKNOWN", "artifacts": ["a.py"]}], "未知节点"),
        ([{"node": "A1", "artifacts": []}], "没有声明"),
        (
            [{"node": "A1", "artifacts": ["docs/review-quarantine/a1/x.txt"]}],
            "隔离区",
        ),
        ([{"node": "A1", "artifacts": ["../outside.txt"]}], "相对路径"),
        (
            [
                {"node": "A1", "artifacts": ["a.py"]},
                {"node": "A1", "artifacts": ["b.py"]},
            ],
            "重复节点",
        ),
    ],
)
def test_invalid_acceptance_entries_are_rejected(acceptance_set, match):
    with pytest.raises(ValueError, match=match):
        validate_acceptance_set(acceptance_set)


def test_plan_is_offline_and_reports_missing_paths(tmp_path, capsys):
    print_plan(project_root=tmp_path)

    output = capsys.readouterr().out
    plan = json.loads(output)
    assert [item["node"] for item in plan] == list(NODE_IDS)
    assert all(
        artifact["exists"] is False
        for item in plan
        for artifact in item["artifacts"]
    )
    assert not (tmp_path / "docs" / "acceptance" / "report.json").exists()


@pytest.mark.parametrize("max_attempts", [0, 4, True, 1.5])
def test_invalid_attempt_limit_is_rejected(tmp_path, max_attempts):
    with pytest.raises(ValueError, match="max_attempts"):
        run_acceptance(
            checker=FakeChecker([]),
            acceptance_set=one_node_set(),
            project_root=tmp_path,
            report_path=tmp_path / "report.json",
            max_attempts=max_attempts,
            retry_delay=0,
        )
