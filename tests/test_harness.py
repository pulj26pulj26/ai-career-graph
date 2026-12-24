"""Offline AIHarness contract tests; no test creates a real provider client."""

from pathlib import Path
import sys
from types import SimpleNamespace

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

import ask
from harness import (
    AIHarness,
    ConfigurationError,
    LLMError,
    RateLimitError,
    SemanticLossError,
    ServerError,
)


def response(text="ok", total_tokens=37):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=text))],
        usage=SimpleNamespace(
            prompt_tokens=20,
            completion_tokens=17,
            total_tokens=total_tokens,
        ),
    )


class FakeCompletions:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class FakeClient:
    def __init__(self, outcomes):
        self.chat = SimpleNamespace(completions=FakeCompletions(outcomes))


class FakeFactory:
    def __init__(self, clients):
        self.clients = clients
        self.calls = []

    def __call__(self, provider, **kwargs):
        self.calls.append({"provider": provider, **kwargs})
        return self.clients[provider]


class HTTPError(Exception):
    def __init__(self, status_code, text="secret-token-and-request-headers"):
        super().__init__(text)
        self.status_code = status_code


def make_harness(outcomes, monkeypatch, provider="deepseek", **kwargs):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "offline-test-key")
    monkeypatch.setenv("CLAUDE_API_KEY", "offline-test-claude-key")
    client = FakeClient(outcomes)
    factory = FakeFactory({provider: client})
    kwargs.setdefault("sleep", lambda _: None)
    harness = AIHarness(client_factory=factory, **kwargs)
    return harness, client, factory


def test_initialization_is_lazy_and_does_not_require_credentials(monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.delenv("CLAUDE_API_KEY", raising=False)

    harness = AIHarness(client_factory=lambda *args, **kwargs: pytest.fail("client created"))

    assert harness._clients == {}


@pytest.mark.parametrize(
    "provider,method,key_name",
    [
        ("deepseek", "ask_deepseek", "DEEPSEEK_API_KEY"),
        ("claude", "ask_claude", "CLAUDE_API_KEY"),
    ],
)
def test_missing_key_fails_before_client_creation(
    monkeypatch, provider, method, key_name
):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.delenv("CLAUDE_API_KEY", raising=False)
    harness = AIHarness(client_factory=lambda *args, **kwargs: pytest.fail("client created"))

    with pytest.raises(ConfigurationError) as error:
        getattr(harness, method)("prompt")

    assert key_name in str(error.value)
    assert harness._clients == {}


def test_deepseek_returns_real_usage_and_configures_sdk_without_retries(monkeypatch):
    harness, client, factory = make_harness([response(total_tokens=37)], monkeypatch)
    monkeypatch.setenv("DEEPSEEK_MODEL", "offline-deepseek-model")
    monkeypatch.setenv("DEEPSEEK_BASE_URL", "https://offline.invalid/v1")

    content, tokens = harness.ask_deepseek("x" * 1000)

    assert (content, tokens) == ("ok", 37)
    assert tokens != len("x" * 1000) // 4
    assert factory.calls == [{
        "provider": "deepseek",
        "api_key": "offline-test-key",
        "base_url": "https://offline.invalid/v1",
        "max_retries": 0,
    }]
    assert client.chat.completions.calls[0]["model"] == "offline-deepseek-model"


def test_claude_uses_environment_model_and_real_usage(monkeypatch):
    harness, client, factory = make_harness(
        [response("claude-ok", 51)], monkeypatch, provider="claude"
    )
    monkeypatch.setenv("CLAUDE_MODEL", "offline-claude-model")

    content, tokens = harness.ask_claude("prompt")

    assert (content, tokens) == ("claude-ok", 51)
    assert factory.calls[0]["max_retries"] == 0
    request = client.chat.completions.calls[0]
    assert request["model"] == "offline-claude-model"
    assert request["max_tokens"] == 8192


def test_clients_are_cached_per_provider(monkeypatch):
    harness, _client, factory = make_harness(
        [response(total_tokens=1), response(total_tokens=2)], monkeypatch
    )

    assert harness.ask_deepseek("one")[1] == 1
    assert harness.ask_deepseek("two")[1] == 2
    assert len(factory.calls) == 1


def test_project_context_uses_explicit_root_not_process_cwd(
    monkeypatch, tmp_path
):
    project_root = tmp_path / "project"
    project_root.mkdir()
    (project_root / "PROJECT_CONTEXT.md").write_text(
        "OFFLINE-PROJECT-CONTEXT", encoding="utf-8"
    )
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    harness, client, _factory = make_harness(
        [response()], monkeypatch, project_root=project_root
    )

    harness.ask_deepseek("Review AI Career Graph", system_prompt="BASE")

    system = client.chat.completions.calls[0]["messages"][0]["content"]
    assert "OFFLINE-PROJECT-CONTEXT" in system
    assert system.endswith("BASE")


def test_missing_usage_fails_closed_instead_of_estimating(monkeypatch):
    invalid = response()
    invalid.usage = None
    harness, _client, _factory = make_harness([invalid], monkeypatch)

    with pytest.raises(LLMError, match="usage.total_tokens"):
        harness.ask_deepseek("prompt")


@pytest.mark.parametrize(
    "status,error_type",
    [(429, RateLimitError), (500, ServerError), (503, ServerError)],
)
def test_http_failures_are_classified_and_sanitized(
    monkeypatch, status, error_type
):
    harness, _client, _factory = make_harness(
        [HTTPError(status)], monkeypatch
    )

    with pytest.raises(error_type) as error:
        harness.ask_deepseek("prompt")

    assert str(status) in str(error.value)
    assert "secret" not in str(error.value)
    assert "headers" not in str(error.value)


def test_non_transient_http_error_is_not_retried(monkeypatch):
    sleeps = []
    harness, client, _factory = make_harness(
        [HTTPError(400), response()], monkeypatch, sleep=sleeps.append
    )

    with pytest.raises(LLMError, match="HTTP 400"):
        harness.ask_deepseek("prompt", max_retries=3)

    assert len(client.chat.completions.calls) == 1
    assert sleeps == []


def test_transient_error_can_be_retried_with_explicit_attempt_budget(monkeypatch):
    sleeps = []
    harness, client, _factory = make_harness(
        [HTTPError(503), response(total_tokens=19)],
        monkeypatch,
        sleep=sleeps.append,
        retry_delay=0.25,
    )

    assert harness.ask_deepseek("prompt", max_retries=2)[1] == 19
    assert len(client.chat.completions.calls) == 2
    assert sleeps == [0.25]


def test_unknown_exception_is_sanitized_and_not_retried(monkeypatch):
    harness, client, _factory = make_harness(
        [RuntimeError("secret-token-and-request-headers")], monkeypatch
    )

    with pytest.raises(LLMError) as error:
        harness.ask_deepseek("prompt", max_retries=3)

    assert "RuntimeError" in str(error.value)
    assert "secret" not in str(error.value)
    assert len(client.chat.completions.calls) == 1


def test_preflight_semantic_loss_does_not_create_client(monkeypatch):
    harness = AIHarness(client_factory=lambda *args, **kwargs: pytest.fail("client created"))

    with pytest.raises(SemanticLossError, match="Preflight"):
        harness.ask_deepseek("x" * 1000, token_limit=1)


def test_simulated_failures_remain_offline_and_deterministic(monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    harness = AIHarness(client_factory=lambda *args, **kwargs: pytest.fail("client created"))

    with pytest.raises(RateLimitError, match="Simulated"):
        harness.ask_deepseek("prompt", simulate_error="rate_limit")


@pytest.mark.parametrize("value", [0, -1, True, 1.5])
def test_invalid_attempt_budget_is_rejected(monkeypatch, value):
    harness = AIHarness(client_factory=lambda *args, **kwargs: pytest.fail("client created"))

    with pytest.raises(ValueError, match="max_retries"):
        harness.ask_deepseek("prompt", max_retries=value)


def test_cli_unpacks_answer_and_atomically_writes_output(monkeypatch, tmp_path, capsys):
    class FakeHarness:
        def ask_deepseek(self, *args, **kwargs):
            return "plain answer", 23

    output = tmp_path / "answer.md"
    monkeypatch.setattr(ask, "AIHarness", lambda: FakeHarness())
    monkeypatch.setattr(
        sys,
        "argv",
        ["ask.py", "--prompt", "offline", "--output", str(output)],
    )

    assert ask.main() == 0
    assert output.read_text(encoding="utf-8") == "plain answer"
    assert not (tmp_path / "answer.md.tmp").exists()
    assert "答案已保存" in capsys.readouterr().out
