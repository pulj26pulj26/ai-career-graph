# scripts/harness.py (完整替换)
import os
import time
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

class LLMError(Exception): pass
class RateLimitError(LLMError): pass
class ServerError(LLMError): pass
class SemanticLossError(LLMError): pass

class RealMetrics:
    def __init__(self):
        self.reset()
        
    def reset(self):
        self.primary_calls = 0
        self.primary_failures = 0
        self.fallback_calls = 0
        self.fallback_successes = 0
        self.total_tokens_consumed = 0
        self.latencies = []
        self.failure_taxonomy = {}

    def record_taxonomy(self, error_type):
        self.failure_taxonomy[error_type] = self.failure_taxonomy.get(error_type, 0) + 1

    def get_report(self):
        return {
            "component_metrics": {
                "primary_calls": self.primary_calls,
                "primary_failures": self.primary_failures,
                "fallback_calls": self.fallback_calls,
                "fallback_successes": self.fallback_successes,
                "total_tokens_consumed": self.total_tokens_consumed,
                "avg_latency_ms": round(sum(self.latencies) / max(1, len(self.latencies)), 2)
            },
            "failure_taxonomy": self.failure_taxonomy
        }

GLOBAL_METRICS = RealMetrics()

class AIHarness:
    def __init__(self):
        # 为了演示，如果没有配置 Key，使用 dummy（实际会从 .env 读）
        self.deepseek = OpenAI(
            api_key=os.getenv("DEEPSEEK_API_KEY", "dummy"),
            base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
        )
        self.claude = OpenAI(
            api_key=os.getenv("CLAUDE_API_KEY", "dummy"),
            base_url=os.getenv("CLAUDE_BASE_URL", "https://api.anthropic.com")
        )

    def _get_system_prompt(self, base_prompt, user_prompt):
        context_path = "PROJECT_CONTEXT.md"
        project_keywords = ["AI Career Graph", "图谱", "Ontology", "SRE", "Harness", "A2", "项目上下文"]
        is_project_related = any(keyword.lower() in user_prompt.lower() for keyword in project_keywords)
        if is_project_related and os.path.exists(context_path):
            with open(context_path, "r", encoding="utf-8") as f:
                context = f.read()
            return f"【当前项目背景信息】\n{context}\n\n【你的角色与指令】\n{base_prompt}"
        return base_prompt

    def ask_deepseek(self, prompt, system_prompt="...", max_retries=2, token_limit=None, simulate_error=None):
        system_prompt = self._get_system_prompt(system_prompt, prompt)
        
        # 1. 真实记录调用和 Token
        GLOBAL_METRICS.primary_calls += 1
        estimated_tokens = len(prompt) // 4
        GLOBAL_METRICS.total_tokens_consumed += estimated_tokens

        # 2. 原生 Token 预算校验（真实拦截）
        if token_limit and estimated_tokens > token_limit:
            GLOBAL_METRICS.record_taxonomy("SemanticLossError")
            raise SemanticLossError(f"Token limit exceeded: {estimated_tokens} > {token_limit}")

        # 3. 原生故障注入模拟（用于生产级压测）
        if simulate_error == "rate_limit":
            GLOBAL_METRICS.primary_failures += 1
            GLOBAL_METRICS.record_taxonomy("RateLimitError")
            raise RateLimitError("Simulated 429")
        elif simulate_error == "server_error":
            GLOBAL_METRICS.primary_failures += 1
            GLOBAL_METRICS.record_taxonomy("ServerError")
            raise ServerError("Simulated 500")

        for attempt in range(max_retries):
            start = time.time()
            try:
                response = self.deepseek.chat.completions.create(
                    model="deepseek-chat",
                    messages=[{"role": "system", "content": system_prompt}, {"role": "user", "content": prompt}]
                )
                GLOBAL_METRICS.latencies.append((time.time() - start) * 1000)
                return response.choices[0].message.content
            except Exception as e:
                if attempt == max_retries - 1:
                    GLOBAL_METRICS.primary_failures += 1
                    GLOBAL_METRICS.record_taxonomy("UnknownError")
                    raise LLMError(f"DeepSeek failed: {e}")
                time.sleep(0.5)

    def ask_claude(self, prompt, system_prompt="...", max_retries=2, simulate_error=None):
        system_prompt = self._get_system_prompt(system_prompt, prompt)
        
        GLOBAL_METRICS.fallback_calls += 1
        estimated_tokens = len(prompt) // 4
        GLOBAL_METRICS.total_tokens_consumed += estimated_tokens

        if simulate_error == "server_error":
            GLOBAL_METRICS.record_taxonomy("ClaudeServerError")
            raise LLMError("Simulated Claude 500")

        for attempt in range(max_retries):
            start = time.time()
            try:
                response = self.claude.chat.completions.create(
                    model="claude-opus-5-5",
                    messages=[{"role": "system", "content": system_prompt}, {"role": "user", "content": prompt}],
                    max_tokens=8192,
                )
                GLOBAL_METRICS.latencies.append((time.time() - start) * 1000)
                GLOBAL_METRICS.fallback_successes += 1
                return response.choices[0].message.content
            except Exception as e:
                if attempt == max_retries - 1:
                    GLOBAL_METRICS.record_taxonomy("ClaudeError")
                    raise LLMError(f"Claude Max retries exceeded: {e}")
                time.sleep(0.5)




                
                
     # ================= 流式调用 (打字机效果) =================
    def stream_deepseek(self, prompt, system_prompt="You are a helpful AI assistant."):
        # 【修改点】传入 prompt 进行判断
        system_prompt = self._get_system_prompt(system_prompt, prompt)
        
        response = self.deepseek.chat.completions.create(
            model="deepseek-chat",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt}
            ],
            stream=True
        )
        for chunk in response:
            if chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content

    def stream_claude(self, prompt, system_prompt="You are a helpful AI assistant."):
        # 【修改点】传入 prompt 进行判断
        system_prompt = self._get_system_prompt(system_prompt, prompt)
        
        response = self.claude.chat.completions.create(
            model="claude-opus-5-5",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt}
            ],
            max_tokens=8192,
            stream=True
        )
        for chunk in response:
            if chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content

                
if __name__ == "__main__":
    harness = AIHarness()
    
    print("--- 测试 DeepSeek ---")
    ds_prompt = "简单用一句话证明你是一个强大的推理模型。"
    print(harness.ask_deepseek(ds_prompt))
    
    print("\n--- 测试 Claude ---")
    claude_prompt = "请写一段 5 行以内的 Python 代码，实现 Hello World，并用中文注释。"
    print(harness.ask_claude(claude_prompt))
