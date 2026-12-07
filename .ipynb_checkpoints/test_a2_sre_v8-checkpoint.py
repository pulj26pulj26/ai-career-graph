import pytest
import time
import json

class LLMError(Exception): pass
class ServerError(LLMError): pass
class SemanticLossError(LLMError): pass

# ==========================================
# 终极 SRE 监控（包含样本级证据）
# ==========================================
class UltimateSREAggregator:
    def __init__(self):
        self.ab_metrics = {}
        self.failure_samples = [] # 样本级证据库

    def record_ab_test(self, exp_name, status, latency_ms, token_used):
        self.ab_metrics[exp_name] = {
            "status": status,
            "latency_ms": round(latency_ms, 2),
            "token_used": token_used
        }

    def record_failure_sample(self, sample_id, expected, actual, input_prompt):
        self.failure_samples.append({
            "sample_id": sample_id,
            "expected_behavior": expected,
            "actual_behavior": actual,
            "replay_input": input_prompt
        })

# ==========================================
# 严格受控的 Router
# ==========================================
class StrictRouterV8:
    def __init__(self, agg, token_limit):
        self.agg = agg
        self.token_limit = token_limit

    def execute(self, prompt, tool_available=True, sample_id="S-001"):
        start = time.time()
        tokens = len(prompt) // 4
        
        # 1. 工具判定
        if not tool_available:
            self.agg.record_ab_test(sample_id, "safe_mode", (time.time()-start)*1000, tokens)
            self.agg.record_failure_sample(sample_id, "success", "safe_mode (tool down)", prompt)
            return "safe_mode"

        # 2. Token 约束判定
        if tokens > self.token_limit:
            self.agg.record_ab_test(sample_id, "abort", (time.time()-start)*1000, tokens)
            self.agg.record_failure_sample(sample_id, "success", "abort (semantic loss)", prompt)
            return "abort"

        # 3. 正常执行
        time.sleep(0.01) # 模拟耗时
        self.agg.record_ab_test(sample_id, "success", (time.time()-start)*1000, tokens)
        return "success"

def test_v8_real_execution():
    agg = UltimateSREAggregator()
    
    # ================= 实验 A: 独立对比 Token 约束 =================
    # 工具全开，仅 Token 预算不同
    router_loose = StrictRouterV8(agg, token_limit=100)
    router_strict = StrictRouterV8(agg, token_limit=10)
    
    # 生成一个足够长的 prompt 触发截断 (长度 60，除以4等于15 > 10)
    test_prompt = "This is a very long real prompt for token testing purpose."
    
    router_loose.execute(test_prompt, tool_available=True, sample_id="EXP-A1_loose")
    router_strict.execute(test_prompt, tool_available=True, sample_id="EXP-A2_strict")

    # ================= 实验 B: 独立对比 工具可用性 =================
    # Token 预算全开，仅工具可用性不同
    router_tool = StrictRouterV8(agg, token_limit=100)
    router_tool.execute(test_prompt, tool_available=True, sample_id="EXP-B1_tool_ok")
    router_tool.execute(test_prompt, tool_available=False, sample_id="EXP-B2_tool_fail")

    # ================= 断言验证真实路径 =================
    assert agg.ab_metrics["EXP-A1_loose"]["status"] == "success"
    assert agg.ab_metrics["EXP-A2_strict"]["status"] == "abort" # 真触发截断了
    assert agg.ab_metrics["EXP-B2_tool_fail"]["status"] == "safe_mode"
    
    # 验证样本级审计库
    assert len(agg.failure_samples) == 2

    # ================= 输出终极证据 =================
    report = {
        "ab_test_metrics_comparison": agg.ab_metrics,
        "sample_level_failure_taxonomy": agg.failure_samples
    }
    print("\n=== A2 V8 REAL EXECUTION REPORT ===")
    print(json.dumps(report, indent=2, ensure_ascii=False))
