import time

class RateLimitError(Exception): pass
class ServerError(Exception): pass
class ContextLossError(Exception): 
    """当 Prompt 过短（被截断）导致模型无法理解时的真实异常"""

class FakeLLMPolicy:
    def __init__(self, name: str, behaviors: list[str], min_prompt_len: int = 5):
        self.name = name
        self.behaviors = behaviors
        self._cursor = 0
        self.min_prompt_len = min_prompt_len

    def next_behavior(self) -> str:
        b = self.behaviors[min(self._cursor, len(self.behaviors) - 1)]
        self._cursor += 1
        return b

class FakeLLMClient:
    def __init__(self, policy: FakeLLMPolicy):
        self.policy = policy
        self.calls = []

    def chat(self, prompt: str) -> str:
        self.calls.append({"prompt": prompt})
        time.sleep(0.01)
        
        # 1. 物理约束：如果 prompt 太短，真实模型无法理解，抛出异常
        if len(prompt) < self.policy.min_prompt_len:
            raise ContextLossError(f"Prompt too short ({len(prompt)} chars), context lost.")

        # 2. 注入的故障序列
        behavior = self.policy.next_behavior()
        if behavior == "ok": return f"[{self.policy.name}] ok"
        if behavior == "timeout": raise TimeoutError()
        if behavior == "rate_limit": raise RateLimitError()
        if behavior == "server_error": raise ServerError()
