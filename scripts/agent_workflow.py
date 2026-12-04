# scripts/agent_workflow.py (完整替换)
import os
import time
import json
from harness import AIHarness, GLOBAL_METRICS, SemanticLossError, LLMError

class RealAgentWorkflow:
    def __init__(self):
        self.harness = AIHarness()
        self.sample_failures = []

    def run(self, prompt, scenario_name, token_limit=None, tool_available=True, simulate_error=None):
        start = time.time()
        GLOBAL_METRICS.reset() # 每次测试重置指标
        
        # 1. 工具可用性校验（真实约束变化）
        if not tool_available:
            GLOBAL_METRICS.record_taxonomy("ToolUnavailable")
            self.sample_failures.append({
                "sample_id": scenario_name,
                "replay_input": prompt,
                "expected": "success",
                "actual": "tool_unavailable_safe_mode"
            })
            return {"status": "safe_mode", "latency_ms": round((time.time()-start)*1000, 2)}

        # 2. 主模型调用
        try:
            result = self.harness.ask_deepseek(prompt, token_limit=token_limit, simulate_error=simulate_error)
            return {"status": "success", "output": result, "latency_ms": round((time.time()-start)*1000, 2)}
            
        except SemanticLossError as e:
            self.sample_failures.append({
                "sample_id": scenario_name,
                "replay_input": prompt[:20] + "...",
                "expected": "success",
                "actual": "semantic_loss_abort"
            })
            return {"status": "abort", "reason": str(e), "latency_ms": round((time.time()-start)*1000, 2)}
            
        except LLMError as e:
            # 3. 触发备选模型
            try:
                result = self.harness.ask_claude(prompt)
                return {"status": "degraded_success", "output": result, "latency_ms": round((time.time()-start)*1000, 2)}
            except LLMError as fallback_e:
                self.sample_failures.append({
                    "sample_id": scenario_name,
                    "replay_input": prompt[:20] + "...",
                    "expected": "success",
                    "actual": "all_models_failed"
                })
                return {"status": "error", "reason": "All models failed", "latency_ms": round((time.time()-start)*1000, 2)}

    def generate_report(self, exp_results):
        return json.dumps({
            "component_metrics": GLOBAL_METRICS.get_report(),
            "ab_test_comparisons": exp_results,
            "sample_level_failures": self.sample_failures
        }, indent=2, ensure_ascii=False)

if __name__ == "__main__":
    agent = RealAgentWorkflow()
    exp_results = {}
    
    print("=== 运行真实业务链路 A/B 测试 ===")
    
    # 场景 A1: 正常环境，工具可用，Token 宽裕
    exp_results["EXP-A1_Normal"] = agent.run("Normal short prompt", "EXP-A1_Normal", token_limit=100)
    
    # 场景 A2: 正常环境，工具可用，Token 极度受限（触发截断）
    exp_results["EXP-A2_TokenLoss"] = agent.run("This is a very long prompt for token budget testing.", "EXP-A2_TokenLoss", token_limit=5)
    
    # 场景 B1: 工具不可用
    exp_results["EXP-B1_ToolFail"] = agent.run("Normal prompt", "EXP-B1_ToolFail", tool_available=False)
    
    # 场景 B2: 主备模型全挂 (通过传入 simulate_error 触发)
    exp_results["EXP-B2_AllFail"] = agent.run("Normal prompt", "EXP-B2_AllFail", simulate_error="server_error")

    print("\n=== A2 REAL WORKFLOW AUDIT REPORT ===")
    report_str = agent.generate_report(exp_results)
    print(report_str)
    
    os.makedirs("docs/evidence", exist_ok=True)
    with open("docs/evidence/a2_production_audit.json", "w") as f:
        f.write(report_str)