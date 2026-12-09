# scripts/agent_workflow.py
import os
import time
import json
from harness import AIHarness, SemanticLossError, LLMError, ServerError, RateLimitError

class ToolRegistry:
    def __init__(self):
        self.tools = {}
    def register(self, name, func):
        self.tools[name] = func
    def execute(self, name, *args, **kwargs):
        if name not in self.tools:
            raise ValueError(f"Tool {name} not found")
        return self.tools[name](*args, **kwargs)


class RealTool:
    """模拟真实的外部工具调用 (如查询数据库)"""
    def __init__(self, available=True):
        self.available = available

    def execute(self, query):
        if not self.available:
            raise ConnectionError("Database connection timed out")
        return f"Tool result for: {query}"




        
class RealAgentWorkflow:
    def __init__(self):
        self.harness = AIHarness()
        self.registry = ToolRegistry()
        self.registry.register("query_db", self._mock_db_query) # 注册工具

    def _mock_db_query(self, query):
        raise ConnectionError("Database connection timed out")
        
    def _fallback(self, reason):
        """降级策略：返回安全文本，供下游兜底"""
        return f"⚠️ [Safe Mode 降级输出] {reason}。系统已介入兜底，请联系人工核查。"

    def run_scenario(self, prompt, scenario_name, token_limit=100, tool_available=True, simulate_error=None):
        start = time.time()
        
        scenario_metrics = {
            "scenario_name": scenario_name,
            "primary_calls": 0,
            "fallback_calls": 0,
            "retries": 0,
            "total_tokens": 0,
            "latency_ms": 0,
            "status": "unknown",
            "output_quality": None,
            "taxonomy": []
        }

    def log_failure(error_type, expected, actual, replay_input):
        scenario_metrics["taxonomy"].append({
            "error_type": error_type,
            "replay_input": replay_input,
            "expected": expected,
            "actual": actual
        })

        # 步骤 1: 工具调用
        tool = RealTool(available=tool_available)
        try:
            tool_output = self.registry.execute("query_db", prompt)
        except Exception as e:
            log_failure("ToolUnavailable", "Tool execute success", "Connection error", prompt)
            scenario_metrics["status"] = "safe_mode"
            scenario_metrics["output_quality"] = self._fallback("数据库连接超时")
            scenario_metrics["latency_ms"] = round((time.time() - start) * 1000, 2)
            return scenario_metrics

        # 步骤 2: 主模型调用
        scenario_metrics["primary_calls"] += 1
        try:
            response_text, tokens = self.harness.ask_deepseek(prompt, token_limit=token_limit, simulate_error=simulate_error)
            scenario_metrics["total_tokens"] += tokens
            scenario_metrics["status"] = "success"
            scenario_metrics["output_quality"] = len(response_text)
            
        except SemanticLossError as e:
            log_failure("SemanticLossError", "Normal generation", str(e), prompt)
            scenario_metrics["status"] = "abort"
            
        except (RateLimitError, ServerError) as e:
            error_type = type(e).__name__
            log_failure(error_type, "Primary success", str(e), prompt)
            scenario_metrics["retries"] += 1
            
        # 步骤 3: 备用模型降级
        scenario_metrics["fallback_calls"] += 1
        try:
            response_text, tokens = self.harness.ask_claude(prompt, simulate_error=simulate_error)
            scenario_metrics["total_tokens"] += tokens
            scenario_metrics["status"] = "degraded_success"
            scenario_metrics["output_quality"] = len(response_text)
        except LLMError as fallback_e:
            log_failure("AllModelsFailed", "Degraded success", str(fallback_e), prompt)
            scenario_metrics["status"] = "error"

        scenario_metrics["latency_ms"] = round((time.time() - start) * 1000, 2)
        return scenario_metrics

if __name__ == "__main__":
    agent = RealAgentWorkflow()
    report = {"ab_tests": {}, "global_taxonomy": []}
    
    print("=== 运行真实业务链路 A/B 测试 ===")
    
    # 实验 A 组：Token 预算对比
    res_loose = agent.run_scenario("This is a short normal prompt.", "EXP-A1_TokenLoose", token_limit=100)
    res_strict = agent.run_scenario("This is a very long prompt designed to exceed the tight budget.", "EXP-A2_TokenStrict", token_limit=5)
    
    # 实验 B 组：工具可用性对比
    res_tool_ok = agent.run_scenario("Normal prompt", "EXP-B1_ToolOK", tool_available=True)
    res_tool_fail = agent.run_scenario("Normal prompt", "EXP-B2_ToolFail", tool_available=False)

    # 实验 C 组：主备降级 (模拟主模型宕机)
    res_fallback = agent.run_scenario("Normal prompt", "EXP-C1_ModelFallback", simulate_error="server_error")

    for res in [res_loose, res_strict, res_tool_ok, res_tool_fail, res_fallback]:
        report["ab_tests"][res["scenario_name"]] = res
        report["global_taxonomy"].extend(res["taxonomy"])

    print("\n=== A2 真实工程可审计报告 ===")
    report_str = json.dumps(report, indent=2, ensure_ascii=False)
    print(report_str)
    
    os.makedirs("docs/evidence", exist_ok=True)
    with open("docs/evidence/a2_production_audit.json", "w", encoding="utf-8") as f:
        f.write(report_str)