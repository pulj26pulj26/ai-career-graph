# scripts/agent_workflow.py (完全替换)
import os
import time
import json
from harness import AIHarness, GLOBAL_METRICS, SemanticLossError, LLMError

class RealAgentWorkflow:
    def __init__(self):
        self.harness = AIHarness()
        self.trace = []
        self.ab_test_results = {}
        self.sample_failures = []

    def log(self, step, status, detail=""):
        self.trace.append(f"[{status}] {step}: {detail}")

    def run(self, prompt, scenario_name, token_limit=None, force_fail=False):
        start = time.time()
        self.log("Workflow", "INFO", f"Scenario: {scenario_name}")
        
        # 模拟主备模型全挂的测试
        if force_fail:
            self.harness.ask_deepseek = lambda *args, **kwargs: (_ for _ in ()).throw(LLMError("Forced DeepSeek Failure"))
            self.harness.ask_claude = lambda *args, **kwargs: (_ for _ in ()).throw(LLMError("Forced Claude Failure"))

        try:
            # 真实调用主模型，传递 token_limit
            result = self.harness.ask_deepseek(prompt, token_limit=token_limit)
            self.ab_test_results[scenario_name] = {"status": "success", "latency": round(time.time()-start, 3)}
            return result
            
        except SemanticLossError as e:
            # 业务层记录真实的截断样本
            self.ab_test_results[scenario_name] = {"status": "abort_semantic_loss", "latency": round(time.time()-start, 3)}
            self.sample_failures.append({
                "sample_id": scenario_name,
                "replay_input": prompt[:20] + "...",
                "expected": "success",
                "actual": str(e)
            })
            return "⚠️ [系统拦截] 触发语义丢失截断"
            
        except LLMError as e:
            # 触发主备降级
            self.log("Fallback", "WARN", f"DeepSeek Failed. Switching to Claude...")
            try:
                result = self.harness.ask_claude(prompt)
                self.ab_test_results[scenario_name] = {"status": "degraded_success", "latency": round(time.time()-start, 3)}
                return result
            except LLMError as fallback_e:
                self.ab_test_results[scenario_name] = {"status": "all_models_failed", "latency": round(time.time()-start, 3)}
                self.sample_failures.append({
                    "sample_id": scenario_name,
                    "replay_input": prompt[:20] + "...",
                    "expected": "success",
                    "actual": "All models failed"
                })
                return "⚠️ [系统崩溃] 所有模型均不可用"

    def generate_report(self):
        return json.dumps({
            "component_metrics": GLOBAL_METRICS.get_report(),
            "ab_test_results": self.ab_test_results,
            "sample_level_failures": self.sample_failures,
            "workflow_trace": self.trace
        }, indent=2, ensure_ascii=False)
        
if __name__ == "__main__":
    agent = RealAgentWorkflow()
    
    print("=== 开始真实业务链路 A/B 测试 ===")
    
    # 1. 正常场景
    print("场景 A1: 正常执行...")
    agent.run("Normal short prompt", "EXP-A1_Normal", token_limit=100)
    
    # 2. 真实触发 Token 截断 (长提示词 + 严格限额)
    print("场景 A2: Token 截断...")
    agent.run("This is a very long prompt for token budget testing.", "EXP-A2_TokenLoss", token_limit=5)
    
    # 3. 真实触发双模型宕机 (网络故障注入)
    print("场景 B1: 主备全挂...")
    agent.run("Normal short prompt", "EXP-B1_AllFail", force_fail=True)
    
    print("\n=== A2 REAL WORKFLOW AUDIT REPORT ===")
    print(agent.generate_report())