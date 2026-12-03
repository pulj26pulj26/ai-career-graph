# tests/fixtures/fake_llm.py
import time

class RateLimitError(Exception):
    def __init__(self, retry_after=1): self.retry_after = retry_after
class ServerError(Exception):
    def __init__(self, status=503): self.status = status
class ToolError(Exception):
    def __init__(self, msg="Tool execution failed"): self.msg = msg

class FakeLLMPolicy:
    def __init__(self, name: str, behaviors: list[str], latency_ms: int = 10):
        self.name = name
        self.behaviors = behaviors
        self.latency_ms = latency_ms
        self._cursor = 0

    def next_behavior(self) -> str:
        b = self.behaviors[min(self._cursor, len(self.behaviors) - 1)]
        self._cursor += 1
        return b

class FakeLLMClient:
    def __init__(self, policy: FakeLLMPolicy, token_budget: int = 100):
        self.policy = policy
        self.token_budget = token_budget
        self.calls = []   
        self.last_prompt_was_truncated = False

    def chat(self, prompt: str) -> str:
        # 记录 Token 截断行为
        if len(prompt) > self.token_budget:
            prompt = prompt[:self.token_budget]
            self.last_prompt_was_truncated = True
            
        self.calls.append({"prompt": prompt, "ts": time.time()})
        behavior = self.policy.next_behavior()
        time.sleep(self.policy.latency_ms / 1000)

        if behavior == "ok":
            return f"[{self.policy.name}] ok-response"
        if behavior == "timeout":
            raise TimeoutError("Simulated Timeout")
        if behavior == "rate_limit":
            raise RateLimitError()
        if behavior == "server_error":
            raise ServerError()
        if behavior == "tool_error":
            raise ToolError()