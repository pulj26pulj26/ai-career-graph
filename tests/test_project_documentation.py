"""Keep overview documents aligned with the reviewed evidence boundary."""

import os
from pathlib import Path
import subprocess
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def read(relative_path):
    return (PROJECT_ROOT / relative_path).read_text(encoding="utf-8")


def test_overviews_do_not_restore_rejected_completion_or_provider_claims():
    documents = "\n".join(
        read(path) for path in ("README.md", "PROJECT_CONTEXT.md", "PROOF_OF_WORK.md")
    )

    for rejected in (
        "6/6 节点全线通关",
        "全图大满贯",
        "A1-agent-orchestration/",
        "scripts/pipeline_test.py",
        "docs/evidence/a2_final_report.json",
    ):
        assert rejected not in documents
    assert "retrieval-comparison.png" not in read("README.md")
    assert "六节点最终均为 **VERIFIED**" in documents
    assert "六节点均为 **EVIDENCE_READY**" not in documents
    assert "HISTORICAL_NOT_REVIEWED" in documents


def test_readme_uses_current_s1_chart_and_measured_results():
    readme = read("README.md")

    assert "docs/assets/retrieval-metrics.png" in readme
    assert (PROJECT_ROOT / "docs/assets/retrieval-metrics.png").is_file()
    assert "DeepSeek API＋硅基流动 `BAAI/bge-m3`" in readme
    assert "0.8888888889" in readme
    assert "当前没有观察到混合检索收益" in readme
    assert "required_fact_missing" in readme


def test_s2_and_s3_documentation_preserve_negative_result_and_cost_boundary():
    documents = read("README.md") + read("PROOF_OF_WORK.md")

    for expected in (
        "0.8932479463",
        "−0.0529117811",
        "7,262",
        "8,349",
        "13.02%",
        "未检出差异",
        "不证明等效",
        "不是实际货币成本或年化 ROI",
    ):
        assert expected in documents
    assert "97398af3085481ef8d82bc65391f02fa622a8950862ffdaaf07c694a20c4d4d2" in documents
    assert "3407e0f1536debcd73bfa8205df5cbe2263edd4a3b5bc1dd7fbed658595138cd" in documents


def test_all_six_nodes_have_current_evidence_paths_and_source_commits():
    proof = read("PROOF_OF_WORK.md")

    for node in ("A1", "A2", "A3", "S1", "S2", "S3"):
        assert node in proof
    for path in (
        "docs/evidence/a1_trace_log.txt",
        "docs/evidence/a2_fault_injection_audit.json",
        "docs/evidence/a3_collab_log.txt",
        "docs/evidence/s1_eval_report.json",
        "docs/evidence/s2_experiment_raw.json",
        "docs/s3_business_memo.md",
    ):
        assert path in proof
    for commit in ("e26fb77", "beb95bc", "f8c85b8", "5e5c15f", "5388962"):
        assert commit in proof


def test_runtime_dependencies_remain_explicitly_pinned():
    requirements = read("requirements.txt").splitlines()
    pinned = {
        line.split("==", 1)[0].lower()
        for line in requirements
        if "==" in line and not line.lstrip().startswith("#")
    }

    assert {
        "openai",
        "python-dotenv",
        "pyyaml",
        "streamlit",
        "matplotlib",
        "plotly",
        "scipy",
        "pytest",
    } <= pinned


def test_harness_import_and_init_from_stdin_need_no_credentials():
    environment = dict(os.environ)
    environment.pop("DEEPSEEK_API_KEY", None)
    environment.pop("CLAUDE_API_KEY", None)
    environment["PYTHONPATH"] = os.pathsep.join(
        [str(PROJECT_ROOT / "scripts"), environment.get("PYTHONPATH", "")]
    )
    process = subprocess.run(
        [sys.executable, "-"],
        input=(
            "from harness import AIHarness\n"
            "AIHarness(client_factory=lambda *a, **k: (_ for _ in ()).throw("
            "AssertionError('client created')))\n"
            "print('import-ok')\n"
        ),
        text=True,
        capture_output=True,
        cwd=PROJECT_ROOT,
        env=environment,
        check=False,
    )

    assert process.returncode == 0, process.stderr
    assert "import-ok" in process.stdout


def test_limitations_no_longer_describe_harness_fix_as_pending():
    limitations = read("docs/acceptance/limitations.md")

    assert "旧 `AIHarness` 仍存在" not in limitations
    assert "response.usage.total_tokens" in limitations
    assert "首轮真实六节点验收报告" in limitations
    assert "其历史结果始终是 5 VERIFIED＋A1 WARN" in limitations
    assert "六节点最终均为 VERIFIED" in limitations
    assert "首轮报告和 A1 独立报告均不得覆盖" in limitations
