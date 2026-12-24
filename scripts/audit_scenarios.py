"""A1/A2 共用的确定性故障注入场景；不访问任何外部模型。"""

from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import os
import subprocess

from agent_workflow import ProductionAgentWorkflow
from harness import LLMError, RateLimitError, SemanticLossError, ServerError


CONTROLLED_INPUT = (
    "AI Career Graph 受控可靠性审计输入。\n"
    "该文本只用于验证工具读取、Token 预算、重试和降级行为，"
    "不用于评价模型的语义质量或生产性能。\n"
) * 4

EXPECTED_STATUSES = {
    "primary_success": "success",
    "retry_then_success": "success",
    "fallback_success": "degraded_success",
    "strict_token_budget": "abort",
    "tool_unavailable": "safe_mode",
    "all_models_failed": "error",
}


class ScriptedHarness:
    """按预置脚本返回结果或抛出异常；Token 数字仅为测试值。"""

    def __init__(self, primary_results=None, fallback_results=None):
        self.primary_results = list(primary_results or [])
        self.fallback_results = list(fallback_results or [])
        self.primary_calls = 0
        self.fallback_calls = 0

    @staticmethod
    def _resolve(results, component):
        if not results:
            raise AssertionError(f"{component} 没有剩余脚本结果，禁止静默成功。")
        outcome = results.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        if (
            not isinstance(outcome, tuple)
            or len(outcome) != 2
            or not isinstance(outcome[1], int)
        ):
            raise AssertionError(f"{component} 的脚本结果必须是 (文本, 整数 Token)。")
        return outcome

    def ask_deepseek(
        self,
        prompt,
        token_limit=None,
        max_retries=1,
        simulate_error=None,
        **kwargs,
    ):
        if max_retries != 1:
            raise AssertionError("Workflow 外层重试时，Harness 必须只尝试一次。")
        self.primary_calls += 1
        estimated_tokens = len(prompt) // 4
        if token_limit is not None and estimated_tokens > token_limit:
            raise SemanticLossError(
                f"Controlled token limit: {estimated_tokens} > {token_limit}"
            )
        if simulate_error is not None:
            raise AssertionError("本测试使用结果脚本，不接受额外 simulate_error。")
        return self._resolve(self.primary_results, "primary")

    def ask_claude(self, prompt, max_retries=1, simulate_error=None, **kwargs):
        if max_retries != 1:
            raise AssertionError("备用模型在 Harness 内必须只尝试一次。")
        self.fallback_calls += 1
        if simulate_error is not None:
            raise AssertionError("本测试使用结果脚本，不接受额外 simulate_error。")
        return self._resolve(self.fallback_results, "fallback")


def _run_agent(input_path, primary_results, fallback_results=None, **run_kwargs):
    harness = ScriptedHarness(primary_results, fallback_results)
    agent = ProductionAgentWorkflow(harness=harness, retry_delay=0)
    result = agent.run(str(input_path), **run_kwargs)
    result["controlled_harness_calls"] = {
        "primary": harness.primary_calls,
        "fallback": harness.fallback_calls,
    }
    return result


def run_controlled_scenarios(project_root):
    """运行六个隔离场景，每个场景使用全新的 Workflow 和指标聚合器。"""
    project_root = Path(project_root)
    input_dir = project_root / "docs" / "evidence" / "inputs"
    input_dir.mkdir(parents=True, exist_ok=True)
    input_path = input_dir / "controlled_summary_input.txt"
    input_path.write_text(CONTROLLED_INPUT, encoding="utf-8")

    missing_path = input_dir / "__controlled_missing_file__.txt"
    if missing_path.exists():
        raise FileExistsError(
            f"受控缺失路径已存在，为避免删除用户文件而停止: {missing_path}"
        )

    results = {
        "primary_success": _run_agent(
            input_path,
            [("controlled primary summary", 12)],
            token_limit=1000,
        ),
        "retry_then_success": _run_agent(
            input_path,
            [
                RateLimitError("controlled 429"),
                ("controlled primary summary after retry", 14),
            ],
            token_limit=1000,
            max_attempts=2,
        ),
        "fallback_success": _run_agent(
            input_path,
            [ServerError("controlled 500"), ServerError("controlled 500")],
            [("controlled fallback summary", 20)],
            token_limit=1000,
            max_attempts=2,
        ),
        "strict_token_budget": _run_agent(
            input_path,
            [("must not be returned", 1)],
            token_limit=1,
        ),
        "tool_unavailable": _run_agent(
            missing_path,
            [],
            token_limit=1000,
        ),
        "all_models_failed": _run_agent(
            input_path,
            [ServerError("controlled primary 500")] * 2,
            [ServerError("controlled fallback 500")],
            token_limit=1000,
            max_attempts=2,
        ),
    }
    verify_controlled_results(results)
    return results


def verify_controlled_results(results):
    """不仅核对状态，还核对重试、降级、短路和失败分类。"""
    if set(results) != set(EXPECTED_STATUSES):
        raise AssertionError("受控场景集合不完整。")

    for name, expected_status in EXPECTED_STATUSES.items():
        actual = results[name]["status"]
        if actual != expected_status:
            raise AssertionError(f"{name}: 预期 {expected_status}，实际 {actual}")

    checks = [
        results["primary_success"]["metrics"]["component_level_metrics"]["primary"]["successes"] == 1,
        results["retry_then_success"]["metrics"]["component_level_metrics"]["primary"]["retries"] == 1,
        results["retry_then_success"]["controlled_harness_calls"]["primary"] == 2,
        results["fallback_success"]["metrics"]["component_level_metrics"]["fallback"]["successes"] == 1,
        results["fallback_success"]["metrics"]["degradation_rate"] == 1.0,
        results["strict_token_budget"]["controlled_harness_calls"]["fallback"] == 0,
        results["tool_unavailable"]["controlled_harness_calls"]["primary"] == 0,
        results["all_models_failed"]["metrics"]["failure_taxonomy"][-1]["error_type"] == "AllModelsFailed",
    ]
    if not all(checks):
        raise AssertionError("受控场景的组件级断言未全部通过。")
    return True


def source_metadata(project_root, source_files):
    """记录来源提交和代码哈希；非 Git 目录中提交号标记为 unknown。"""
    project_root = Path(project_root)
    try:
        commit = subprocess.run(
            ["git", "-C", str(project_root), "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        commit = "unknown"

    hashes = {}
    for relative_path in source_files:
        content = (project_root / relative_path).read_bytes()
        hashes[relative_path] = hashlib.sha256(content).hexdigest()

    return {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_commit": commit,
        "source_sha256": hashes,
        "evidence_scope": "offline_controlled_fault_injection",
        "model_quality_evaluated": False,
        "production_availability_evaluated": False,
        "token_accounting": "scripted_test_values_not_api_usage",
    }


def status_counts(results):
    return dict(sorted(Counter(item["status"] for item in results.values()).items()))


def write_text_atomic(path, content):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(content, encoding="utf-8")
    os.replace(temporary, path)


def write_json_atomic(path, value):
    write_text_atomic(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")
