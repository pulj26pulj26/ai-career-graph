"""Bind public status claims to both frozen acceptance reports."""

import hashlib
import json
from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from run_acceptance import ACCEPTANCE_SET


REPORT_HASH = "aac86526a64340c56c53cc783dd4a8d821d2ee6a85d6c9fe018442abe374e044"
REPORT_COMMIT = "0ea2c36c2c4adc836c233428fc0efbdb0ba7df2c"
A1_REPORT_HASH = "5c55e3dea3d710e3d5198d406de35141c4b6af00d418b3ae6b6b0d79efbf964f"
A1_REPORT_COMMIT = "60180f70acbe3cdaf727895f099c4c1d7c48053c"
A1_DECISION_COMMIT = "cd272a207d4e926f898e59725e627de6c8bbb303"
EXPECTED_STATUSES = {
    "A1": "warn",
    "A2": "verified",
    "A3": "verified",
    "S1": "verified",
    "S2": "verified",
    "S3": "verified",
}


def read(relative_path):
    return (PROJECT_ROOT / relative_path).read_text(encoding="utf-8")


def test_frozen_report_and_public_statuses_match_exactly():
    report_path = PROJECT_ROOT / "docs/acceptance/report.json"
    assert hashlib.sha256(report_path.read_bytes()).hexdigest() == REPORT_HASH
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert {item["node"]: item["status"] for item in report} == EXPECTED_STATUSES
    assert {item["node"]: item["attempts"] for item in report} == {
        "A1": 1,
        "A2": 1,
        "A3": 2,
        "S1": 1,
        "S2": 2,
        "S3": 1,
    }

    status_text = read("evidence-status.md")
    readme = read("README.md")
    proof = read("PROOF_OF_WORK.md")
    for text in (status_text, readme, proof):
        assert REPORT_COMMIT in text
        assert REPORT_HASH in text
        assert A1_REPORT_COMMIT in text
        assert A1_REPORT_HASH in text
    assert "5 个 VERIFIED＋A1 WARN" in status_text
    assert "六节点最终均为" in status_text
    assert "A1、A3、S2 在第二次尝试后通过" in readme
    assert "六节点均为 **EVIDENCE_READY**" not in readme + proof


def test_a1_rerun_is_verified_on_second_attempt_with_preserved_error():
    path = PROJECT_ROOT / "docs/acceptance/a1_rerun.json"
    assert hashlib.sha256(path.read_bytes()).hexdigest() == A1_REPORT_HASH
    result = json.loads(path.read_text(encoding="utf-8"))[0]

    assert result["node"] == "A1"
    assert result["status"] == "verified"
    assert result["attempts"] == 2
    assert result["missing_signals"] == []
    assert len(result["evidence_anchors"]) == 8
    assert result["attempt_history"][0] == {
        "attempt": 1,
        "status": "error",
        "reason": "审查异常: uncertainty 必须是 0—5 分的有限数值。",
    }
    assert result["attempt_history"][1]["status"] == "verified"


def test_a1_submission_contains_readme_strategy_and_git_history():
    by_node = {item["node"]: item["artifacts"] for item in ACCEPTANCE_SET}
    assert "README.md" in by_node["A1"]
    assert "docs/evidence/git_history.txt" in by_node["A1"]

    readme = read("README.md")
    assert "A1 编排策略：顺序，而非路由或并行" in readme
    assert "严格的数据依赖屏障" in readme
    assert A1_DECISION_COMMIT in readme


def test_git_history_evidence_retains_the_historical_a1_decision_commit():
    history = read("docs/evidence/git_history.txt")

    assert A1_DECISION_COMMIT in history
    assert "decision to use sequential over routing" in history
    assert "strict data dependency barrier exists" in history
