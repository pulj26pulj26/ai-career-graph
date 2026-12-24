"""Streamlit 控制台离线测试；所有 AI 审查均由测试替身返回。"""

from pathlib import Path
import shutil
import sys

import pytest
from streamlit.testing.v1 import AppTest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from evidence_checker import EvidenceChecker
from rule_engine import OntologyRuleEngine


@pytest.fixture
def isolated_console(tmp_path, monkeypatch):
    """在临时目录运行，避免读取或改写真实 data/sessions。"""
    graph_target = tmp_path / "graph"
    graph_target.mkdir()
    for filename in (
        "nodes.yaml",
        "edges.yaml",
        "rules.yaml",
        "experience_vector.yaml",
    ):
        shutil.copy(PROJECT_ROOT / "graph" / filename, graph_target / filename)

    monkeypatch.chdir(tmp_path)
    engine = OntologyRuleEngine(graph_dir=str(graph_target))
    calls = []

    def fake_review(self, node_id, submission):
        calls.append((node_id, submission))
        return {
            "status": "verified",
            "reason": "离线界面测试替身，不是真实证据审查。",
            "missing_signals": [],
            "evidence_anchors": [],
            "experience_vector": engine.get_node_requirements(node_id),
        }

    monkeypatch.setattr(EvidenceChecker, "review_evidence", fake_review)

    app = AppTest.from_file(str(PROJECT_ROOT / "web_console.py"), default_timeout=30)
    app.run()
    assert not app.exception
    assert app.session_state["active_nodes"] == []
    return app, calls


def select_node(app, node_id):
    selectbox = next(
        item for item in app.selectbox if item.label == "选择要挑战的节点"
    )
    selectbox.set_value(node_id)


def submit_review(app, node_id, with_code=True):
    select_node(app, node_id)
    if with_code:
        app.text_area[0].set_value("offline UI test input")
        app.text_area[1].set_value("offline UI test trace")
        app.text_area[2].set_value("offline UI test decision")
    submit_button = next(item for item in app.button if "提交审查" in item.label)
    submit_button.click().run()
    assert not app.exception


def test_empty_submission_does_not_call_reviewer(isolated_console):
    app, calls = isolated_console

    submit_review(app, "A1", with_code=False)

    assert calls == []
    assert app.session_state["active_nodes"] == []
    assert any("请先粘贴代码" in item.value for item in app.warning)


def test_successful_review_writes_actual_activation_state(isolated_console):
    app, calls = isolated_console

    submit_review(app, "A1")

    assert len(calls) == 1
    assert app.session_state["active_nodes"] == ["A1"]


def test_duplicate_activation_is_blocked_without_duplicate_state(isolated_console):
    app, _ = isolated_console
    submit_review(app, "A1")

    submit_review(app, "A1")

    assert app.session_state["active_nodes"] == ["A1"]
    assert any("重复激活" in item.value for item in app.error)


def test_parallel_limit_uses_session_state(isolated_console):
    app, _ = isolated_console
    app.session_state["active_nodes"] = ["S2", "S1"]

    submit_review(app, "A2")

    assert app.session_state["active_nodes"] == ["S2", "S1"]
    assert any("并行超限" in item.value for item in app.error)


def test_a2_warning_uses_a1_not_s1_migration_edge(isolated_console):
    app, _ = isolated_console

    submit_review(app, "A2")

    assert app.session_state["active_nodes"] == ["A2"]
    warning_text = "\n".join(item.value for item in app.warning)
    assert "A1" in warning_text
    assert "S1" not in warning_text


def test_out_of_range_vector_cannot_unlock(isolated_console, monkeypatch):
    app, _ = isolated_console

    def invalid_review(self, node_id, submission):
        return {
            "status": "verified",
            "reason": "离线非法评分测试。",
            "experience_vector": {"complexity": 6},
        }

    monkeypatch.setattr(EvidenceChecker, "review_evidence", invalid_review)
    submit_review(app, "A1")

    assert app.session_state["active_nodes"] == []
    assert any("0—5" in item.value for item in app.error)
