# tests/test_reliability.py
import pytest
from tests.fixtures.fake_llm import FakeLLMClient, FakeLLMPolicy

class ModelRouter:
    def __init__(self, primary, fallback):
        self.primary = primary
        self.fallback = fallback
        # 新增：失败归因统计（对应 AI 要求的失败样本分类表）
        self.error_stats = {"timeout": 0, "rate_limit": 0, "server_error": 0}

    def dispatch(self, prompt, max_retries=2):
        for attempt in range(max_retries):
            try:
                return self.primary.chat(prompt), False
            except TimeoutError:
                self.error_stats["timeout"] += 1
                if attempt == max_retries - 1: pass
                else: continue
            except RuntimeError as e:
                if "Rate Limit" in str(e):
                    self.error_stats["rate_limit"] += 1
                elif "Server Error" in str(e):
                    self.error_stats["server_error"] += 1
                
                if attempt == max_retries - 1: pass
                else: continue
        
        try:
            return self.fallback.chat(prompt), True
        except Exception:
            raise RuntimeError("AllModelsFailed: 主备模型均不可用")

    # 新增：处理 Token Budget 约束的调度逻辑
    def dispatch_with_budget(self, prompt, max_tokens=15):
        # 模拟截断约束
        if len(prompt) > max_tokens:
            truncated_prompt = prompt[:max_tokens]
            try:
                # 行为改变：携带截断警告去调用模型
                response = self.primary.chat(truncated_prompt)
                return f"[WARN: TOKEN_BUDGET_EXCEEDED] {response}", False
            except Exception:
                return "[ERROR]", False
        return self.primary.chat(prompt), False

# ================= 基础重试与降级测试 =================
def test_primary_flaky_then_ok():
    primary = FakeLLMClient(FakeLLMPolicy("primary", ["rate_limit", "rate_limit", "ok"]))
    fallback = FakeLLMClient(FakeLLMPolicy("fallback", ["ok"]))
    router = ModelRouter(primary, fallback)
    result, degraded = router.dispatch("hello", max_retries=3)
    assert "ok-response" in result
    assert degraded is False
    assert router.error_stats["rate_limit"] == 2 # 验证分类统计

def test_primary_timeout_fallback_ok():
    primary = FakeLLMClient(FakeLLMPolicy("primary", ["timeout"]))
    fallback = FakeLLMClient(FakeLLMPolicy("fallback", ["ok"]))
    router = ModelRouter(primary, fallback)
    result, degraded = router.dispatch("hello", max_retries=2)
    assert "ok-response" in result
    assert degraded is True
    assert router.error_stats["timeout"] == 2 

def test_all_models_down():
    primary = FakeLLMClient(FakeLLMPolicy("primary", ["server_error"]))
    fallback = FakeLLMClient(FakeLLMPolicy("fallback", ["server_error"]))
    router = ModelRouter(primary, fallback)
    with pytest.raises(RuntimeError, match="AllModelsFailed"):
        router.dispatch("hello", max_retries=2)
    assert router.error_stats["server_error"] == 2

# ================= 新增：约束变化测试 =================
def test_token_budget_constraint_behavior_change():
    """验证在 Token 预算约束下，Agent 的输出行为是否发生了真实改变"""
    primary = FakeLLMClient(FakeLLMPolicy("primary", ["ok"]))
    fallback = FakeLLMClient(FakeLLMPolicy("fallback", ["ok"]))
    router = ModelRouter(primary, fallback)
    
    long_prompt = "This is a very long prompt that exceeds the token budget."
    result, degraded = router.dispatch_with_budget(long_prompt, max_tokens=15)
    
    # 断言 1：行为改变（输出了截断警告）
    assert "[WARN: TOKEN_BUDGET_EXCEEDED]" in result
    # 断言 2：传入模型的 prompt 确实被截断了
    assert len(primary.calls[0]["prompt"]) == 15