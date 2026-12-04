# scripts/harness.py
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
        self.primary_calls = 0
        self.primary_failures = 0
        self.fallback_successes = 0

    def get_report(self):
        return {
            "primary_calls": self.primary_calls,
            "primary_failure_rate": round(self.primary_failures / max(1, self.primary_calls), 2),
            "fallback_successes": self.fallback_successes
        }

GLOBAL_METRICS = RealMetrics()

class AIHarness:
    def __init__(self):
        self.deepseek = OpenAI(
            api_key=os.getenv("DEEPSEEK_API_KEY"),
            base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
        )
        self.claude = OpenAI(
            api_key=os.getenv("CLAUDE_API_KEY"),
            base_url=os.getenv("CLAUDE_BASE_URL")
        )

    def _get_system_prompt(self, base_prompt, user_prompt):
        context_path = "PROJECT_CONTEXT.md"
        project_keywords = [
            "AI Career Graph", "图谱", "Ontology", "本体", 
            "Dify", "Ollama", "Harness", "SRE", "证据审查", 
            "节点", "A1", "A2", "A3", "S1", "S2", "S3", "项目上下文"
        ]
        is_project_related = any(keyword.lower() in user_prompt.lower() for keyword in project_keywords)

        if is_project_related and os.path.exists(context_path):
            with open(context_path, "r", encoding="utf-8") as f:
                context = f.read()
            return f"【当前项目背景信息】\n{context}\n\n【你的角色与指令】\n{base_prompt}"
        
        no_context_prompt = (
            "You are a helpful AI assistant. "
            "The user is asking a GENERAL question that is NOT related to any specific software project. "
            "DO NOT mention or assume anything about 'AI Career Graph', '职业图谱', 'Ontology', 'SRE'."
        )
        return f"{no_context_prompt}\n\n【你的角色与指令】\n{base_prompt}"

    def _check_token_budget(self, prompt, token_limit=50):
        """真实的 Token 预算校验"""
        tokens = len(prompt) // 4
        if tokens > token_limit:
            raise SemanticLossError(f"Token limit exceeded: {tokens} > {token_limit}")

    def ask_deepseek(self, prompt, system_prompt="...", max_retries=2, force_fail=False, token_limit=100):
        system_prompt = self._get_system_prompt(system_prompt, prompt)
        GLOBAL_METRICS.primary_calls += 1
        
        try:
            # 真实拦截 Token 超限
            self._check_token_budget(prompt, token_limit)
        except SemanticLossError as e:
            GLOBAL_METRICS.primary_failures += 1
            raise e

        for attempt in range(max_retries):
            try:
                # 故障注入：用于测试真实降级链路
                if force_fail:
                    raise RateLimitError("Simulated API Rate Limit (429)")
                    
                response = self.deepseek.chat.completions.create(
                    model="deepseek-chat",
                    messages=[{"role": "system", "content": system_prompt}, {"role": "user", "content": prompt}]
                )
                return response.choices[0].message.content
            except Exception as e:
                if attempt == max_retries - 1:
                    GLOBAL_METRICS.primary_failures += 1
                    if isinstance(e, RateLimitError): raise e
                    if "429" in str(e): raise RateLimitError("Rate Limit")
                    elif "500" in str(e) or "503" in str(e): raise ServerError("Server Error")
                    else: raise LLMError(f"Max retries exceeded: {e}")
                time.sleep(1)

    def ask_claude(self, prompt, system_prompt="...", max_retries=2, force_fail=False):
        # （此处省略 Claude 的重复逻辑，与 DeepSeek 基本一致，为了篇幅重点展示 DeepSeek）
        # 实际代码中请保留原有的 Claude 逻辑，只需加上 force_fail 参数即可
        system_prompt = self._get_system_prompt(system_prompt, prompt)
        GLOBAL_METRICS.primary_calls += 1
        
        for attempt in range(max_retries):
            try:
                if force_fail:
                    raise ServerError("Simulated Claude Down")
                response = self.claude.chat.completions.create(
                    model="claude-opus-5-5",
                    messages=[{"role": "system", "content": system_prompt}, {"role": "user", "content": prompt}]
                )
                return response.choices[0].message.content
            except Exception as e:
                if attempt == max_retries - 1:
                    raise LLMError("Claude Max retries exceeded")
                time.sleep(1)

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
