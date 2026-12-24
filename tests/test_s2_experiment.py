"""S2 实验流水线离线测试；FakeClient 不访问任何外部 API。"""

import json
import os
from pathlib import Path
import shutil
import sys

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "experiments"))
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from run_s2_jd_experiment import (
    RAW_OUTPUT,
    SOURCE_FILES,
    DeepSeekJudgeClient,
    build_prompt,
    build_schedule,
    load_config,
    parse_response,
    print_plan,
    run_experiment,
    source_metadata,
    verify_report,
)


def copy_sources(destination):
    for relative_path in SOURCE_FILES:
        target = destination / relative_path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(PROJECT_ROOT / relative_path, target)


class FakeClient:
    def __init__(self, schedule, invalid_at=None):
        self.schedule = schedule
        self.invalid_at = invalid_at
        self.calls = 0

    def chat(self, prompt):
        index = self.calls
        self.calls += 1
        item = self.schedule[index]
        if index == self.invalid_at:
            return {
                "text": "not-json",
                "finish_reason": "stop",
                "response_id": "fake-invalid",
                "response_model": "fake-deepseek",
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
            }
        jd_index = int(item["execution_index"] // 6)
        variant_effect = 5 + (jd_index % 3) if item["variant"] == "B" else 0
        score = 50 + jd_index + variant_effect + item["repetition"]
        return {
            "text": json.dumps({"match_rate": score, "gap": ["fake-gap"]}),
            "finish_reason": "stop",
            "response_id": f"fake-{index}",
            "response_model": "fake-deepseek",
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
        }


class AlwaysFailClient:
    def __init__(self):
        self.calls = 0

    def chat(self, prompt):
        self.calls += 1
        raise RuntimeError("secret-message-must-not-be-persisted")


def test_schedule_is_deterministic_complete_and_records_each_order():
    config = load_config(PROJECT_ROOT)
    first = build_schedule(config)
    second = build_schedule(config)

    assert first == second
    assert len(first) == 42
    assert len({item["execution_index"] for item in first}) == 42
    for jd_path in config["jd_files"]:
        jd_id = Path(jd_path).stem
        for repetition in range(3):
            pair = [
                item for item in first
                if item["jd_id"] == jd_id and item["repetition"] == repetition
            ]
            assert {item["variant"] for item in pair} == {"A", "B"}
            assert {item["order_index"] for item in pair} == {0, 1}


@pytest.mark.parametrize(
    "content",
    [
        '{"match_rate": 80, "gap": ["S2"]}',
        '```json\n{"match_rate": 80, "gap": []}\n```',
    ],
)
def test_valid_json_response_is_strictly_parsed(content):
    assert parse_response(content) == (80, ["S2"] if "S2" in content else [])


@pytest.mark.parametrize(
    "content",
    [
        "",
        "not-json",
        '{"match_rate": 80}',
        '{"match_rate": true, "gap": []}',
        '{"match_rate": 101, "gap": []}',
        '{"match_rate": 80, "gap": [], "extra": 1}',
        'prefix {"match_rate": 80, "gap": []} suffix',
    ],
)
def test_invalid_response_is_not_scored_as_zero(content):
    with pytest.raises((ValueError, json.JSONDecodeError)):
        parse_response(content)


def test_prompt_variants_share_contract_but_b_has_role_instruction():
    config = load_config(PROJECT_ROOT)
    prompt_a = build_prompt("A", config, "JD-CONTENT")
    prompt_b = build_prompt("B", config, "JD-CONTENT")

    assert "JD-CONTENT" in prompt_a and "JD-CONTENT" in prompt_b
    assert "match_rate" in prompt_a and "match_rate" in prompt_b
    assert "顶级猎头" not in prompt_a
    assert "顶级猎头" in prompt_b
    assert len(prompt_b) > len(prompt_a)


def test_complete_fake_run_saves_42_raw_responses_usage_and_verifies(tmp_path):
    copy_sources(tmp_path)
    config = load_config(tmp_path)
    client = FakeClient(build_schedule(config))

    report = run_experiment(
        client,
        project_root=tmp_path,
        source_root=tmp_path,
        require_commit=False,
    )

    assert report["experiment_status"] == "complete"
    assert report["status_counts"] == {"success": 42}
    assert client.calls == 42
    assert len(report["requests"]) == 42
    assert report["statistical_test"]["n_jd"] == 7
    assert report["source_commit"] == "unknown"  # 临时测试产物，不是正式证据
    assert sum(item["usage"]["total_tokens"] for item in report["requests"]) == 630
    assert all(item["raw_response"] for item in report["requests"])
    assert all(item["response_id"] for item in report["requests"])

    recomputed = verify_report(RAW_OUTPUT, project_root=tmp_path)
    assert recomputed == report["statistical_test"]
    final = (tmp_path / "docs/evidence/s2_final_report.md").read_text(encoding="utf-8")
    assert "不显著不代表等效" in final
    assert "POC 验证通过" not in final


def test_invalid_response_is_retained_and_blocks_statistics(tmp_path):
    copy_sources(tmp_path)
    config = load_config(tmp_path)
    client = FakeClient(build_schedule(config), invalid_at=0)

    report = run_experiment(
        client,
        project_root=tmp_path,
        source_root=tmp_path,
        require_commit=False,
    )

    assert report["experiment_status"] == "incomplete"
    assert report["status_counts"] == {"invalid_response": 1, "success": 41}
    assert report["requests"][0]["match_rate"] is None
    assert report["requests"][0]["raw_response"] == "not-json"
    assert report["statistical_test"] is None
    final = (tmp_path / "docs/evidence/s2_final_report.md").read_text(encoding="utf-8")
    assert "不输出推断统计" in final
    with pytest.raises(ValueError, match="不完整实验"):
        verify_report(RAW_OUTPUT, project_root=tmp_path)


def test_consecutive_api_errors_stop_calls_and_do_not_leak_exception_text(tmp_path):
    copy_sources(tmp_path)
    client = AlwaysFailClient()

    report = run_experiment(
        client,
        project_root=tmp_path,
        source_root=tmp_path,
        require_commit=False,
    )

    assert client.calls == 3
    assert len(report["requests"]) == 3
    assert report["status_counts"] == {"api_error": 3}
    assert report["experiment_status"] == "incomplete"
    assert report["statistical_test"] is None
    persisted = (tmp_path / RAW_OUTPUT).read_text(encoding="utf-8")
    assert "secret-message-must-not-be-persisted" not in persisted


def test_plan_does_not_require_api_key_or_call_client(tmp_path, monkeypatch, capsys):
    copy_sources(tmp_path)
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)

    print_plan(tmp_path)
    output = json.loads(capsys.readouterr().out)

    assert output["planned_requests"] == 42
    assert output["independent_jd_count"] == 7
    assert output["api_called"] is False


def test_real_client_fails_closed_when_key_is_missing(monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="未设置"):
        DeepSeekJudgeClient(load_config(PROJECT_ROOT))


def test_formal_execution_requires_a_git_source_commit(tmp_path):
    copy_sources(tmp_path)
    with pytest.raises(RuntimeError, match="代码提交后"):
        source_metadata(tmp_path, require_commit=True)
