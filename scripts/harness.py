import os
import time
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()
# 新增异常体系
class LLMError(Exception): pass
class RateLimitError(LLMError): pass
class ServerError(LLMError): pass

# 新增全局指标记录器
class RealMetrics:
    def __init__(self):
        self.primary_calls = 0
        self.primary_failures = 0
        self.fallback_successes = 0

    def get_report(self):
        return {
            "primary_calls": self.primary_calls,
            "primary_failure_rate": self.primary_failures / max(1, self.primary_calls),
            "fallback_successes": self.fallback_successes
        }

GLOBAL_METRICS = RealMetrics()
class AIHarness:
    def __init__(self):
        # 初始化 DeepSeek 客户端
        self.deepseek = OpenAI(
            api_key=os.getenv("DEEPSEEK_API_KEY"),
            base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
        )
        
        # 初始化 Claude 客户端（通过 Atoms 网关，复用 OpenAI SDK）
        self.claude = OpenAI(
            api_key=os.getenv("CLAUDE_API_KEY"),
            base_url=os.getenv("CLAUDE_BASE_URL")
        )

    # 在 AIHarness 类里加一个方法
    def _get_system_prompt(self, base_prompt):
        """自动装配项目上下文"""
        context_path = "PROJECT_CONTEXT.md"
        if os.path.exists(context_path):
            with open(context_path, "r", encoding="utf-8") as f:
                context = f.read()
            return f"【当前项目背景信息】\n{context}\n\n【你的角色与指令】\n{base_prompt}"
        return base_prompt

    # 修改 ask_deepseek 和 stream_deepseek，在第一行加上：
    # system_prompt = self._get_system_prompt(system_prompt)

    # ================= 普通调用 =================    
    def ask_deepseek(self, prompt, system_prompt="...", max_retries=3):
        system_prompt = self._get_system_prompt(system_prompt)
        GLOBAL_METRICS.primary_calls += 1
        
        for attempt in range(max_retries):
            try:
                response = self.deepseek.chat.completions.create(
                    model="deepseek-chat",
                    messages=[{"role": "system", "content": system_prompt}, {"role": "user", "content": prompt}]
                )
                return response.choices[0].message.content
            except Exception as e:
                # 【核心修复】无论如何，只要抛出异常，就计入失败
                if attempt == max_retries - 1:
                    GLOBAL_METRICS.primary_failures += 1
                    if "429" in str(e): raise RateLimitError("Rate Limit")
                    elif "500" in str(e) or "503" in str(e): raise ServerError("Server Error")
                    else: raise LLMError(f"Max retries exceeded: {e}")
                time.sleep(2 ** attempt)

    def ask_claude(self, prompt, system_prompt="You are a helpful AI assistant.", max_retries=3):
        system_prompt = self._get_system_prompt(system_prompt)
        print("🎨 [Harness] 正在路由至 Claude Opus 5.5 (via Atoms)...")
        
        GLOBAL_METRICS.primary_calls += 1  # Claude 作为备用时，也算一次实际调用
        
        for attempt in range(max_retries):
            try:
                response = self.claude.chat.completions.create(
                    model="claude-opus-5-5",
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": prompt}
                    ],
                    max_tokens=8192,
                )
                return response.choices[0].message.content
            except Exception as e:
                # 同样抛出真实异常
                if "429" in str(e): raise RateLimitError("Rate Limit")
                elif "500" in str(e) or "503" in str(e): raise ServerError("Server Error")
                elif attempt == max_retries - 1:
                    raise LLMError("Claude Max retries exceeded")
                time.sleep(2 ** attempt)

    # ================= 流式调用 (打字机效果) =================
    def stream_deepseek(self, prompt, system_prompt="You are a helpful AI assistant."):
        system_prompt = self._get_system_prompt(system_prompt)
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
        system_prompt = self._get_system_prompt(system_prompt)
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
