"""隔离清单完整性测试；只读校验，不调用模型或修改证据。"""

import hashlib
import json
from pathlib import Path
import re

PROJECT_ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = PROJECT_ROOT / "docs/review-quarantine/manifest.json"


def load_manifest():
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))


def relative_path(value):
    path = Path(value)
    assert not path.is_absolute()
    assert ".." not in path.parts
    return path


def test_manifest_covers_ten_unique_quarantined_files():
    manifest = load_manifest()
    items = manifest["items"]

    assert manifest["schema_version"] == "review-quarantine-v1"
    assert len(items) == 10
    assert len({item["quarantine_path"] for item in items}) == 10
    assert len({item["original_path"] for item in items}) == 10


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


def test_old_acceptance_and_a2_paths_remain_deleted():
    assert not (PROJECT_ROOT / "docs/acceptance/report.json").exists()
    assert not (PROJECT_ROOT / "docs/evidence/a2_production_audit.json").exists()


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


def test_acceptance_configuration_forbids_quarantine_and_old_a3_mount():
    source = (PROJECT_ROOT / "scripts/run_acceptance.py").read_text(encoding="utf-8")

    assert '"review-quarantine" in path.parts' in source
    assert "apps/ai-career-coach/workflow.yml" not in source
    assert "scripts/multi_agent_protocol.py" in source
    assert "scripts/run_a3_audit.py" in source
