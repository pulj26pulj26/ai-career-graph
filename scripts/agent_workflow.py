# scripts/agent_workflow.py
import os
import time
import json
from collections import defaultdict
from harness import AIHarness, GLOBAL_METRICS, SemanticLossError

class AgentWorkflow:
    def __init__(self):
        self.harness = AIHarness()
        self.audit_logs = [] # 样本级审计库

    def run(self, target_file, scenario_id, force_fail=False, token_limit=100):
        start_time = time.time()
        prompt = "请用一句话总结以下内容：\n" + "A" * (token_limit * 5) # 故意造长文本以测试截断
        
        try:
            # 走真实业务链路
            result = self.harness.ask_deepseek(prompt, force_fail=force_fail, token_limit=token_limit)
            latency = (time.time() - start_time) * 1000
            return {"status": "success", "latency_ms": round(latency, 2), "result": result}
            
        except SemanticLossError as e:
            # 捕获真实的语义丢失异常
            latency = (time.time() - start_time) * 1000
            self.audit_logs.append({
                "sample_id": scenario_id,
                "expected": "success",
                "actual": "abort_semantic_loss",
                "replay_input": prompt[:20] + "...",
                "error_detail": str(e),
                "latency_ms": round(latency, 2)
            })
            return {"status": "abort_semantic_loss", "latency_ms": round(latency, 2)}
            
        except Exception as e:
            # 触发降级 (Fallback)
            try:
                result = self.harness.ask_claude(prompt, force_fail=force_fail)
                GLOBAL_METRICS.fallback_successes += 1
                latency = (time.time() - start_time) * 1000
                return {"status": "degraded_success", "latency_ms": round(latency, 2), "result": result}
            except Exception as ex:
                latency = (time.time() - start_time) * 1000
                self.audit_logs.append({
                    "sample_id": scenario_id,
                    "expected": "success",
                    "actual": "all_models_failed",
                    "replay_input": prompt[:20] + "...",
                    "error_detail": f"Primary: {e} | Fallback: {ex}",
                    "latency_ms": round(latency, 2)
                })
                return {"status": "all_models_failed", "latency_ms": round(latency, 2)}

    def generate_final_report(self):
        report = {
            "component_metrics": GLOBAL_METRICS.get_report(),
            "sample_level_failure_taxonomy": self.audit_logs
        }
        return json.dumps(report, indent=2, ensure_ascii=False)

if __name__ == "__main__":
    agent = AgentWorkflow()
    
    print("=== 开始真实业务链路 A/B 测试 ===")
    
    # 1. 正常场景
    print("场景 A1: 正常执行...")
    agent.run("README.md", "EXP-A1_Normal", token_limit=100)
    
    # 2. 真实触发 Token 截断
    print("场景 A2: Token 截断...")
    agent.run("README.md", "EXP-A2_TokenLoss", token_limit=10)
    
    # 3. 真实触发双模型宕机 (网络故障注入)
    print("场景 B1: 主备全挂...")
    agent.run("README.md", "EXP-B1_AllFail", force_fail=True)
    
    print("\n=== A2 REAL WORKFLOW AUDIT REPORT ===")
    print(agent.generate_final_report())