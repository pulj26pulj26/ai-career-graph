import pytest
import time
import json
import random

class ChaosTestEngine:
    def __init__(self):
        self.metrics = {
            "total_requests": 0,
            "success_count": 0,
            "tool_call_accuracy": [], 
            "answer_faithfulness": [],
            "latencies": [],
            "failure_taxonomy": {
                "SemanticTruncation": 0,
                "ToolTimeout": 0,
                "LLMHallucination": 0,
                "AllModelsFailed": 0
            }
        }

    def execute_mock_llm(self, prompt, token_limit, tool_available):
        """模拟真实的 LLM 调用与混沌注入"""
        self.metrics["total_requests"] += 1
        
        # 模拟真实网络延迟 (10ms - 50ms)
        latency = random.uniform(10, 50) / 1000
        time.sleep(latency)
        self.metrics["latencies"].append(latency * 1000)

        # 1. 工具层故障注入 (10% 概率超时)
        if not tool_available:
            if random.random() < 0.1:
                self.metrics["failure_taxonomy"]["ToolTimeout"] += 1
                return "safe_mode_tool_timeout", 0.0, 0.0
            tool_acc = 1.0
        else:
            tool_acc = random.uniform(0.8, 1.0)

        # 2. Token 层故障注入
        if len(prompt) // 4 > token_limit:
            self.metrics["failure_taxonomy"]["SemanticTruncation"] += 1
            return "abort_semantic_loss", tool_acc, 0.0

        # 3. 模型层故障注入 (5% 概率幻觉)
        if random.random() < 0.05:
            self.metrics["failure_taxonomy"]["LLMHallucination"] += 1
            return "reject_hallucination", tool_acc, random.uniform(0.1, 0.4)

        # 成功
        self.metrics["success_count"] += 1
        faithfulness = random.uniform(0.7, 1.0)
        self.metrics["tool_call_accuracy"].append(tool_acc)
        self.metrics["answer_faithfulness"].append(faithfulness)
        return "success", tool_acc, faithfulness

    def get_statistical_report(self):
        total = self.metrics["total_requests"]
        success_rate = self.metrics["success_count"] / total
        
        # 计算 P90 延迟
        sorted_latencies = sorted(self.metrics["latencies"])
        p90_idx = int(len(sorted_latencies) * 0.9)
        p90_latency = sorted_latencies[p90_idx] if sorted_latencies else 0

        return {
            "component_metrics": {
                "success_rate": round(success_rate, 3),
                "p90_latency_ms": round(p90_latency, 2),
                "avg_tool_call_accuracy": round(sum(self.metrics["tool_call_accuracy"]) / max(1, len(self.metrics["tool_call_accuracy"])), 3),
                "avg_answer_faithfulness": round(sum(self.metrics["answer_faithfulness"]) / max(1, len(self.metrics["answer_faithfulness"])), 3)
            },
            "granular_failure_taxonomy": self.metrics["failure_taxonomy"]
        }

def test_chaos_distribution():
    engine = ChaosTestEngine()
    
    # 模拟压测 100 次请求
    for _ in range(100):
        # 随机生成输入长度 (5-20 tokens)
        prompt = "A" * random.randint(20, 80) 
        # 随机工具可用性
        tool_avail = random.choice([True, False])
        # 随机 token 预算
        token_limit = random.choice([10, 20])
        
        engine.execute_mock_llm(prompt, token_limit, tool_avail)

    report = engine.get_statistical_report()
    
    # 断言：必须产生真实的故障分类与分布
    assert report["component_metrics"]["success_rate"] < 1.0
    assert sum(report["granular_failure_taxonomy"].values()) > 0

    print("\n=== A2 V9 CHAOS STATISTICAL REPORT ===")
    print(json.dumps(report, indent=2, ensure_ascii=False))
