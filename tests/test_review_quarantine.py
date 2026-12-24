"""隔离清单完整性测试；只读校验，不调用模型或修改证据。"""

import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = PROJECT_ROOT / "docs/review-quarantine/manifest.json"


def load_manifest():
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))


def relative_path(value):
    path = Path(value)
    assert not path.is_absolute()
    assert ".." not in path.parts
    return path


def test_manifest_covers_twelve_unique_quarantined_files():
    manifest = load_manifest()
    items = manifest["items"]

    assert manifest["schema_version"] == "review-quarantine-v1"
    assert len(items) == 12
    assert len({item["quarantine_path"] for item in items}) == 12
    assert len({item["original_path"] for item in items}) == 12


def test_every_quarantine_copy_exists_and_matches_recorded_hash():
    for item in load_manifest()["items"]:
        path = PROJECT_ROOT / item["quarantine_path"]
        assert path.is_file(), item["quarantine_path"]
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        assert actual == item["sha256"], item["quarantine_path"]


def test_manifest_paths_cannot_escape_or_point_into_quarantine_replacements():
    for item in load_manifest()["items"]:
        original = relative_path(item["original_path"])
        quarantined = relative_path(item["quarantine_path"])
        assert quarantined.parts[:2] == ("docs", "review-quarantine")
        assert "review-quarantine" not in original.parts

        replacement = item["replacement_path"]
        if replacement is not None:
            replacement = relative_path(replacement)
            assert "review-quarantine" not in replacement.parts
            assert re.fullmatch(r"[0-9a-f]{7,40}", item["replacement_commit"])
        else:
            assert item["replacement_commit"] is None


def test_outdated_original_paths_are_absent_or_replaced_by_new_content():
    old_hashes = {
        item["original_path"]: item["sha256"]
        for item in load_manifest()["items"]
    }

    # A real first-round report now occupies this path; it must not match quarantine.
    current_report = PROJECT_ROOT / "docs/acceptance/report.json"
    assert current_report.is_file()
    assert hashlib.sha256(current_report.read_bytes()).hexdigest() != old_hashes[
        "docs/acceptance/report.json"
    ]
    assert not (PROJECT_ROOT / "docs/evidence/a2_production_audit.json").exists()

    for relative_path in ("docs/evidence/s2_final_report.md", "docs/s3_business_memo.md"):
        current = PROJECT_ROOT / relative_path
        if current.exists():
            assert hashlib.sha256(current.read_bytes()).hexdigest() != old_hashes[relative_path]


def test_old_acceptance_report_is_the_six_node_record_with_known_misjudgements():
    report = json.loads(
        (
            PROJECT_ROOT
            / "docs/review-quarantine/acceptance/report.json"
        ).read_text(encoding="utf-8")
    )
    by_node = {item["node"]: item for item in report}

    assert set(by_node) == {"A1", "A2", "A3", "S1", "S2", "S3"}
    assert by_node["A3"]["status"] == "rejected"
    assert by_node["S1"]["status"] == "verified"
    assert by_node["S2"]["status"] == "verified"


def test_acceptance_configuration_forbids_quarantine_and_old_evidence_mounts():
    source = (PROJECT_ROOT / "scripts/run_acceptance.py").read_text(encoding="utf-8")

    assert '"review-quarantine" in path.parts' in source
    assert "apps/ai-career-coach/workflow.yml" not in source
    assert "scripts/multi_agent_protocol.py" in source
    assert "scripts/run_a3_audit.py" in source
    assert "experiments/run_s2_jd_experiment.py" in source
    assert "docs/evidence/s2_experiment_raw.json" in source
    assert '"tests/test_s2_jd_analysis.py"' not in source


def test_pytest_does_not_collect_executable_files_from_review_quarantine():
    """Archived tests must never run against current evidence paths."""
    process = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q"],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )

    assert process.returncode == 0, process.stderr
    combined_output = process.stdout + process.stderr
    assert "docs/review-quarantine" not in combined_output
    assert "docs/review-quarantine/a3/test_a3_conflict.py::test_conflict" not in combined_output
