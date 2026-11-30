import os
import time
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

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

    def ask_deepseek(self, prompt, system_prompt="You are a helpful AI assistant.", max_retries=3):
        """调用 DeepSeek (带重试机制)"""
        print("🧠 [Harness] 正在路由至 DeepSeek...")
        for attempt in range(max_retries):
            try:
                response = self.deepseek.chat.completions.create(
                    model="deepseek-chat",
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": prompt}
                    ],
                    temperature=0.3
                )
                return response.choices[0].message.content
            except Exception as e:
                print(f"⚠️ 调用失败，第 {attempt + 1} 次重试... 错误: {e}")
                time.sleep(2 ** attempt)
        # return "❌ DeepSeek 调用失败。"
        raise RuntimeError("❌ DeepSeek 调用失败，已达最大重试次数。")

    def ask_claude(self, prompt, system_prompt="You are a helpful AI assistant.", max_retries=3):
        """调用 Claude Opus 5.5 (通过 Atoms OpenAI 兼容网关)"""
        print("🎨 [Harness] 正在路由至 Claude Opus 5.5 (via Atoms)...")
        for attempt in range(max_retries):
            try:
                response = self.claude.chat.completions.create(
                    model="claude-opus-5-5",  # 关键修改：官方标准模型 ID
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": prompt}
                    ],
                    max_tokens=8192,  # Opus 5.5 最大输出 128K，8192 够用且安全
                    # 注意：Opus 5.5 的 temperature 参数已被弃用，直接移除
                )
                return response.choices[0].message.content
            except Exception as e:
                print(f"⚠️ 调用失败，第 {attempt + 1} 次重试... 错误: {e}")
                time.sleep(2 ** attempt)
        # return "❌ Claude Opus 5.5 调用失败。"
        raise RuntimeError("❌ Claude 调用失败，已达最大重试次数。")


# 在 AIHarness 类中添加这两个方法：
    def stream_deepseek(self, prompt, system_prompt="You are a helpful AI assistant."):
        """流式调用 DeepSeek"""
        response = self.deepseek.chat.completions.create(
            model="deepseek-chat",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt}
            ],
            stream=True # 开启流式
        )
        for chunk in response:
            if chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content

    def stream_claude(self, prompt, system_prompt="You are a helpful AI assistant."):
        """流式调用 Claude (Atoms)"""
        response = self.claude.chat.completions.create(
            model="claude-opus-5-5",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt}
            ],
            stream=True # 开启流式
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
