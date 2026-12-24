"""OpenAI-compatible model gateway with explicit retry and usage boundaries."""

import os
from pathlib import Path
import time

from dotenv import load_dotenv
from openai import (
    APIConnectionError,
    APITimeoutError,
    OpenAI,
    RateLimitError as OpenAIRateLimitError,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(dotenv_path=PROJECT_ROOT / ".env", override=False)


class LLMError(Exception):
    """Base class for sanitized, expected model-gateway failures."""


class ConfigurationError(LLMError):
    """Raised before a request when required local configuration is absent."""


class RateLimitError(LLMError):
    pass


class ServerError(LLMError):
    pass


class SemanticLossError(LLMError):
    pass


class AIHarness:
    """Lazy provider clients; callers retain control of cross-request retries."""

    PROVIDERS = {
        "deepseek": {
            "label": "DeepSeek",
            "key_env": "DEEPSEEK_API_KEY",
            "base_url_env": "DEEPSEEK_BASE_URL",
            "default_base_url": "https://api.deepseek.com",
            "model_env": "DEEPSEEK_MODEL",
            "default_model": "deepseek-chat",
        },
        "claude": {
            "label": "Claude",
            "key_env": "CLAUDE_API_KEY",
            "base_url_env": "CLAUDE_BASE_URL",
            "default_base_url": "https://api.anthropic.com",
            "model_env": "CLAUDE_MODEL",
            "default_model": "claude-opus-5-5",
        },
    }

    def __init__(
        self,
        client_factory=None,
        project_root=PROJECT_ROOT,
        retry_delay=0.5,
        sleep=None,
    ):
        if retry_delay < 0:
            raise ValueError("retry_delay must be non-negative")
        self.project_root = Path(project_root).resolve()
        self.retry_delay = retry_delay
        self._sleep = sleep if sleep is not None else time.sleep
        self._client_factory = client_factory or self._default_client_factory
        self._clients = {}

    @staticmethod
    def _default_client_factory(provider, **kwargs):
        del provider
        return OpenAI(**kwargs)

    @staticmethod
    def _validate_attempts(max_retries):
        # Backward-compatible name: this is the total attempt budget, so 1 = one call.
        if isinstance(max_retries, bool) or not isinstance(max_retries, int):
            raise ValueError("max_retries must be an integer >= 1")
        if max_retries < 1:
            raise ValueError("max_retries must be an integer >= 1")

    def _model(self, provider):
        config = self.PROVIDERS[provider]
        model = os.getenv(config["model_env"], config["default_model"]).strip()
        if not model:
            raise ConfigurationError(f"{config['model_env']} must not be empty")
        return model

    def _get_client(self, provider):
        if provider in self._clients:
            return self._clients[provider]

        config = self.PROVIDERS[provider]
        api_key = os.getenv(config["key_env"], "").strip()
        if not api_key:
            raise ConfigurationError(
                f"{config['key_env']} is not set; {config['label']} request blocked"
            )
        base_url = os.getenv(
            config["base_url_env"], config["default_base_url"]
        ).strip()
        if not base_url:
            raise ConfigurationError(f"{config['base_url_env']} must not be empty")

        # The SDK must not add a second, hidden retry loop.
        client = self._client_factory(
            provider,
            api_key=api_key,
            base_url=base_url,
            max_retries=0,
        )
        self._clients[provider] = client
        return client

    def _get_system_prompt(self, base_prompt, user_prompt):
        context_path = self.project_root / "PROJECT_CONTEXT.md"
        project_keywords = [
            "AI Career Graph",
            "图谱",
            "Ontology",
            "SRE",
            "Harness",
            "A2",
            "项目上下文",
        ]
        is_project_related = any(
            keyword.casefold() in user_prompt.casefold()
            for keyword in project_keywords
        )
        if is_project_related and context_path.is_file():
            context = context_path.read_text(encoding="utf-8")
            return (
                f"【当前项目背景信息】\n{context}\n\n"
                f"【你的角色与指令】\n{base_prompt}"
            )
        return base_prompt

    @staticmethod
    def _classify_error(provider, exc):
        """Map SDK/HTTP failures without copying raw exception text into evidence."""
        if isinstance(exc, LLMError):
            return exc

        label = AIHarness.PROVIDERS[provider]["label"]
        status_code = getattr(exc, "status_code", None)
        if isinstance(status_code, bool) or not isinstance(status_code, int):
            status_code = None

        if isinstance(exc, OpenAIRateLimitError) or status_code == 429:
            return RateLimitError(f"{label} rate limited (HTTP 429)")
        if status_code is not None and (status_code == 408 or status_code >= 500):
            return ServerError(f"{label} transient service failure (HTTP {status_code})")
        if isinstance(exc, (APIConnectionError, APITimeoutError)):
            return ServerError(
                f"{label} connection/timeout failure ({type(exc).__name__})"
            )
        if status_code is not None:
            return LLMError(f"{label} request rejected (HTTP {status_code})")
        return LLMError(f"{label} request failed ({type(exc).__name__})")

    @staticmethod
    def _content_and_real_usage(provider, response):
        label = AIHarness.PROVIDERS[provider]["label"]
        try:
            content = response.choices[0].message.content
        except (AttributeError, IndexError, TypeError) as exc:
            raise LLMError(f"{label} response has no readable choice") from None

        if not isinstance(content, str) or not content.strip():
            raise LLMError(f"{label} response content is empty")

        usage = getattr(response, "usage", None)
        total_tokens = getattr(usage, "total_tokens", None)
        if (
            isinstance(total_tokens, bool)
            or not isinstance(total_tokens, int)
            or total_tokens < 0
        ):
            raise LLMError(f"{label} response has no valid usage.total_tokens")
        return content, total_tokens

    def _request(
        self,
        provider,
        prompt,
        system_prompt,
        max_retries,
        max_tokens=None,
    ):
        self._validate_attempts(max_retries)
        client = self._get_client(provider)
        model = self._model(provider)
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt},
        ]

        for attempt in range(max_retries):
            try:
                request = {
                    "model": model,
                    "messages": messages,
                }
                if max_tokens is not None:
                    request["max_tokens"] = max_tokens
                response = client.chat.completions.create(**request)
                return self._content_and_real_usage(provider, response)
            except Exception as exc:
                mapped = self._classify_error(provider, exc)
                transient = isinstance(mapped, (RateLimitError, ServerError))
                if not transient or attempt == max_retries - 1:
                    # Do not expose raw SDK messages, headers, or chained tracebacks.
                    raise mapped from None
                self._sleep(self.retry_delay)

        raise LLMError("unreachable request state")

    @staticmethod
    def _simulate_error(provider, simulate_error):
        if simulate_error == "rate_limit":
            label = AIHarness.PROVIDERS[provider]["label"]
            raise RateLimitError(f"Simulated {label} rate limit")
        if simulate_error == "server_error":
            label = AIHarness.PROVIDERS[provider]["label"]
            raise ServerError(f"Simulated {label} server error")

    def ask_deepseek(
        self,
        prompt,
        system_prompt="...",
        max_retries=1,
        token_limit=None,
        simulate_error=None,
    ):
        system_prompt = self._get_system_prompt(system_prompt, prompt)
        if token_limit is not None:
            # This is only a preflight budget heuristic, never reported as API usage.
            estimated_prompt_tokens = len(prompt) // 4
            if estimated_prompt_tokens > token_limit:
                raise SemanticLossError(
                    "Preflight token budget exceeded: "
                    f"estimate {estimated_prompt_tokens} > limit {token_limit}"
                )
        self._simulate_error("deepseek", simulate_error)
        return self._request(
            "deepseek", prompt, system_prompt, max_retries=max_retries
        )

    def ask_claude(
        self,
        prompt,
        system_prompt="...",
        max_retries=1,
        simulate_error=None,
    ):
        system_prompt = self._get_system_prompt(system_prompt, prompt)
        self._simulate_error("claude", simulate_error)
        return self._request(
            "claude",
            prompt,
            system_prompt,
            max_retries=max_retries,
            max_tokens=8192,
        )

    def _stream(self, provider, prompt, system_prompt, max_tokens=None):
        client = self._get_client(provider)
        request = {
            "model": self._model(provider),
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ],
            "stream": True,
        }
        if max_tokens is not None:
            request["max_tokens"] = max_tokens
        try:
            response = client.chat.completions.create(**request)
            for chunk in response:
                content = chunk.choices[0].delta.content
                if content:
                    yield content
        except Exception as exc:
            raise self._classify_error(provider, exc) from None

    def stream_deepseek(
        self, prompt, system_prompt="You are a helpful AI assistant."
    ):
        system_prompt = self._get_system_prompt(system_prompt, prompt)
        yield from self._stream("deepseek", prompt, system_prompt)

    def stream_claude(
        self, prompt, system_prompt="You are a helpful AI assistant."
    ):
        system_prompt = self._get_system_prompt(system_prompt, prompt)
        yield from self._stream(
            "claude", prompt, system_prompt, max_tokens=8192
        )
