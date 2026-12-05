# scripts/harness.py
import os
import time
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

# ================= 异常体系 =================
class LLMError(Exception): pass
class RateLimitError(LLMError): pass
class ServerError(LLMError): pass
class SemanticLossError(LLMError): pass

class AIHarness:
    def __init__(self):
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
        estimated_tokens = len(prompt) // 4

        if token_limit and estimated_tokens > token_limit:
            raise SemanticLossError(f"Token limit exceeded: {estimated_tokens} > {token_limit}")

        if simulate_error == "rate_limit":
            raise RateLimitError("Simulated 429 Rate Limit")
        elif simulate_error == "server_error":
            raise ServerError("Simulated 500 Server Error")

        for attempt in range(max_retries):
            try:
                response = self.deepseek.chat.completions.create(
                    model="deepseek-chat",
                    messages=[{"role": "system", "content": system_prompt}, {"role": "user", "content": prompt}]
                )
                return response.choices[0].message.content, estimated_tokens
            except Exception as e:
                if attempt == max_retries - 1:
                    # 精确抛出异常，供上层分类
                    if "429" in str(e):
                        raise RateLimitError(f"DeepSeek RateLimit: {e}")
                    elif "500" in str(e) or "503" in str(e):
                        raise ServerError(f"DeepSeek ServerError: {e}")
                    else:
                        raise LLMError(f"DeepSeek Unknown Error: {e}")
                time.sleep(0.5)

    def ask_claude(self, prompt, system_prompt="...", max_retries=2, simulate_error=None):
        system_prompt = self._get_system_prompt(system_prompt, prompt)
        estimated_tokens = len(prompt) // 4

        if simulate_error == "server_error":
            raise ServerError("Simulated Claude 500")

        for attempt in range(max_retries):
            try:
                response = self.claude.chat.completions.create(
                    model="claude-opus-5-5",
                    messages=[{"role": "system", "content": system_prompt}, {"role": "user", "content": prompt}],
                    max_tokens=8192,
                )
                return response.choices[0].message.content, estimated_tokens
            except Exception as e:
                if attempt == max_retries - 1:
                    if "429" in str(e):
                        raise RateLimitError(f"Claude RateLimit: {e}")
                    elif "500" in str(e) or "503" in str(e):
                        raise ServerError(f"Claude ServerError: {e}")
                    else:
                        raise LLMError(f"Claude Unknown Error: {e}")
                time.sleep(0.5)

    def stream_deepseek(self, prompt, system_prompt="You are a helpful AI assistant."):
        system_prompt = self._get_system_prompt(system_prompt, prompt)
        response = self.deepseek.chat.completions.create(
            model="deepseek-chat",
            messages=[{"role": "system", "content": system_prompt}, {"role": "user", "content": prompt}],
            stream=True
        )
        for chunk in response:
            if chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content

    def stream_claude(self, prompt, system_prompt="You are a helpful AI assistant."):
        system_prompt = self._get_system_prompt(system_prompt, prompt)
        response = self.claude.chat.completions.create(
            model="claude-opus-5-5",
            messages=[{"role": "system", "content": system_prompt}, {"role": "user", "content": prompt}],
            max_tokens=8192,
            stream=True
        )
        for chunk in response:
            if chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content