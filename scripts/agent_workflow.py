import json
import os
import time

from harness import (
    AIHarness,
    LLMError,
    RateLimitError,
    SemanticLossError,
    ServerError,
)


class ToolRegistry:
    def __init__(self):
        self.tools = {}

    def register(self, name, func):
        if not callable(func):
            raise TypeError(f"Tool {name} must be callable")
        self.tools[name] = func

    def execute(self, name, *args, **kwargs):
        if name not in self.tools:
            raise ValueError(f"Tool {name} not found")
        return self.tools[name](*args, **kwargs)


class SREMetricsAggregator:
    def __init__(self):
        self.metrics = {
            "primary": {"calls": 0, "successes": 0, "failures": 0, "retries": 0},
            "fallback": {"calls": 0, "successes": 0, "failures": 0},
            "tool": {"calls": 0, "successes": 0, "failures": 0},
        }
        self.degradations = 0
        self.runs = 0
        self.taxonomy = []
        self.total_tokens = 0
        self.latency_ms = 0.0

    def record_failure(self, error_type, expected, actual, replay_input):
        self.taxonomy.append({
            "error_type": error_type,
            "expected": expected,
            "actual": actual,
            "replay_input": replay_input,
        })

    def get_report(self):
        total_primary = self.metrics["primary"]["calls"]
        return {
            "component_level_metrics": self.metrics,
            "runs": self.runs,
            "degradation_rate": round(self.degradations / max(1, self.runs), 3),
            "primary_failure_rate": round(
                self.metrics["primary"]["failures"] / max(1, total_primary), 3
            ),
            "total_tokens": self.total_tokens,
            "latency_ms": self.latency_ms,
            "failure_taxonomy": self.taxonomy,
        }


class ProductionAgentWorkflow:
    def __init__(self, harness=None, retry_delay=0.1):
        self.harness = harness if harness is not None else AIHarness()
        self.retry_delay = retry_delay
        self.registry = ToolRegistry()
        self.metrics = SREMetricsAggregator()
        self.registry.register("read_file", self._tool_read_file)
        self.registry.register("check_db", self._tool_check_db)

    @staticmethod
    def _tool_read_file(filepath):
        if not os.path.isfile(filepath):
            raise FileNotFoundError(f"File {filepath} not found")
        with open(filepath, "r", encoding="utf-8") as f:
            return f.read()

    @staticmethod
    def _tool_check_db(query):
        return "DB OK"

    def _finish(self, status, started_at, trace, result=None):
        self.metrics.latency_ms = round((time.time() - started_at) * 1000, 2)
        response = {
            "status": status,
            "trace": trace,
            "metrics": self.metrics.get_report(),
        }
        if result is not None:
            response["result"] = result
        return response

    def run(
        self,
        target_file,
        token_limit=100,
        max_attempts=2,
        primary_error=None,
        fallback_error=None,
    ):
        if max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")

        started_at = time.time()
        self.metrics.runs += 1
        trace = []

        self.metrics.metrics["tool"]["calls"] += 1
        try:
            content = self.registry.execute("read_file", target_file)
            self.metrics.metrics["tool"]["successes"] += 1
            trace.append(f"[SUCCESS] 工具读取: {target_file}")
        except OSError as exc:
            self.metrics.metrics["tool"]["failures"] += 1
            self.metrics.record_failure("ToolUnavailable", "success", str(exc), target_file)
            trace.append(f"[FAILED] 工具读取失败: {exc}")
            safe_text = f"[Safe Mode] 工具不可用，已转人工核查：{exc}"
            return self._finish("safe_mode", started_at, trace, safe_text)

        prompt = f"请总结以下内容:\n{content[:500]}"

        for attempt in range(max_attempts):
            self.metrics.metrics["primary"]["calls"] += 1
            try:
                result, tokens = self.harness.ask_deepseek(
                    prompt,
                    token_limit=token_limit,
                    max_retries=1,
                    simulate_error=primary_error,
                )
                self.metrics.metrics["primary"]["successes"] += 1
                self.metrics.total_tokens += tokens
                trace.append(f"[SUCCESS] 主模型调用成功 (Tokens: {tokens})")
                return self._finish("success", started_at, trace, result)
            except SemanticLossError as exc:
                self.metrics.metrics["primary"]["failures"] += 1
                self.metrics.record_failure("SemanticLossError", "success", str(exc), prompt)
                trace.append(f"[ABORT] Token 截断: {exc}")
                return self._finish("abort", started_at, trace)
            except LLMError as exc:
                self.metrics.metrics["primary"]["failures"] += 1
                self.metrics.record_failure(type(exc).__name__, "success", str(exc), prompt)
                trace.append(f"[WARN] 主模型调用失败: {exc}")
                if attempt < max_attempts - 1:
                    self.metrics.metrics["primary"]["retries"] += 1
                    time.sleep(self.retry_delay)

        self.metrics.degradations += 1
        self.metrics.metrics["fallback"]["calls"] += 1
        try:
            result, tokens = self.harness.ask_claude(
                prompt,
                max_retries=1,
                simulate_error=fallback_error,
            )
            self.metrics.metrics["fallback"]["successes"] += 1
            self.metrics.total_tokens += tokens
            trace.append("[DEGRADED] 降级至 Claude 成功")
            return self._finish("degraded_success", started_at, trace, result)
        except LLMError as exc:
            self.metrics.metrics["fallback"]["failures"] += 1
            self.metrics.record_failure("AllModelsFailed", "degraded_success", str(exc), prompt)
            trace.append(f"[FATAL] 所有模型均失败: {exc}")
            return self._finish("error", started_at, trace)


if __name__ == "__main__":
    agent = ProductionAgentWorkflow()
    print("=== 运行 Agent 编排 ===")
    print(json.dumps(agent.run("README.md"), indent=2, ensure_ascii=False))
