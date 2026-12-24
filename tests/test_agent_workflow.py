import sys
from pathlib import Path

import pytest

sys.path.append(str(Path(__file__).resolve().parents[1] / "scripts"))

from agent_workflow import ProductionAgentWorkflow, ToolRegistry
from harness import LLMError, RateLimitError, SemanticLossError, ServerError


class FakeHarness:
    def __init__(self, primary_results, fallback_result):
        self.primary_results = list(primary_results)
        self.fallback_result = fallback_result
        self.primary_calls = 0
        self.fallback_calls = 0

    @staticmethod
    def _resolve(result):
        if isinstance(result, Exception):
            raise result
        return result

    def ask_deepseek(self, *args, **kwargs):
        self.primary_calls += 1
        assert kwargs["max_retries"] == 1
        return self._resolve(self.primary_results.pop(0))

    def ask_claude(self, *args, **kwargs):
        self.fallback_calls += 1
        assert kwargs["max_retries"] == 1
        return self._resolve(self.fallback_result)


def make_agent(primary_results, fallback_result=("fallback", 7)):
    harness = FakeHarness(primary_results, fallback_result)
    return ProductionAgentWorkflow(harness=harness, retry_delay=0), harness


def test_registry_executes_registered_tool_and_rejects_unknown_tool():
    registry = ToolRegistry()
    registry.register("double", lambda value: value * 2)
    assert registry.execute("double", 3) == 6
    with pytest.raises(ValueError, match="not found"):
        registry.execute("missing")


def test_missing_file_enters_safe_mode_without_calling_model():
    agent, harness = make_agent([("unused", 1)])
    result = agent.run("definitely_missing.txt")
    assert result["status"] == "safe_mode"
    assert "Safe Mode" in result["result"]
    assert result["metrics"]["component_level_metrics"]["tool"]["failures"] == 1
    assert harness.primary_calls == 0


def test_primary_success_after_one_retry(tmp_path):
    source = tmp_path / "input.txt"
    source.write_text("hello", encoding="utf-8")
    agent, harness = make_agent([RateLimitError("429"), ("primary ok", 12)])
    result = agent.run(str(source))
    assert result["status"] == "success"
    assert result["result"] == "primary ok"
    assert result["metrics"]["component_level_metrics"]["primary"]["retries"] == 1
    assert result["metrics"]["total_tokens"] == 12
    assert harness.primary_calls == 2
    assert harness.fallback_calls == 0


def test_fallback_success_after_primary_failures(tmp_path):
    source = tmp_path / "input.txt"
    source.write_text("hello", encoding="utf-8")
    agent, harness = make_agent(
        [ServerError("500"), ServerError("500")],
        fallback_result=("fallback ok", 9),
    )
    result = agent.run(str(source))
    assert result["status"] == "degraded_success"
    assert result["result"] == "fallback ok"
    assert result["metrics"]["component_level_metrics"]["fallback"]["successes"] == 1
    assert result["metrics"]["total_tokens"] == 9


def test_unknown_llm_error_also_uses_fallback(tmp_path):
    source = tmp_path / "input.txt"
    source.write_text("hello", encoding="utf-8")
    agent, _ = make_agent([LLMError("unknown"), LLMError("unknown")])
    result = agent.run(str(source))
    assert result["status"] == "degraded_success"


def test_all_models_failed_returns_error_and_taxonomy(tmp_path):
    source = tmp_path / "input.txt"
    source.write_text("hello", encoding="utf-8")
    agent, _ = make_agent(
        [ServerError("500"), ServerError("500")],
        fallback_result=LLMError("fallback unavailable"),
    )
    result = agent.run(str(source))
    assert result["status"] == "error"
    assert result["metrics"]["failure_taxonomy"][-1]["error_type"] == "AllModelsFailed"


def test_semantic_loss_aborts_without_fallback(tmp_path):
    source = tmp_path / "input.txt"
    source.write_text("hello", encoding="utf-8")
    agent, harness = make_agent([SemanticLossError("token limit")])
    result = agent.run(str(source), token_limit=1)
    assert result["status"] == "abort"
    assert harness.fallback_calls == 0


def test_degradation_rate_uses_requests_not_primary_attempts(tmp_path):
    source = tmp_path / "input.txt"
    source.write_text("hello", encoding="utf-8")
    agent, _ = make_agent(
        [ServerError("500"), ServerError("500")],
        fallback_result=("fallback ok", 9),
    )

    result = agent.run(str(source), max_attempts=2)

    assert result["status"] == "degraded_success"
    assert result["metrics"]["runs"] == 1
    assert result["metrics"]["component_level_metrics"]["primary"]["calls"] == 2
    assert result["metrics"]["degradation_rate"] == 1.0
