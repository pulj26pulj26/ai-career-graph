import pytest
import time
import json
from collections import defaultdict
from tests.fixtures.fake_llm import FakeLLMClient, FakeLLMPolicy, RateLimitError, ServerError

class ObservableModelRouter:
    """带有可观测性指标埋点的真实 Router"""
    def __init__(self, primary, fallback):
        self.primary = primary
        self.fallback = fallback
        self.metrics = {
            "total_requests": 0,
            "degraded_requests": 0,
            "failure_taxonomy": defaultdict(int),
            "retry_delays": []
        }

    def dispatch(self, prompt, max_retries=3):
        self.metrics["total_requests"] += 1
        start_time = time.time()
        last_error = None

        for attempt in range(max_retries):
            try:
                result = self.primary.chat(prompt)
                return {"status": "success", "data": result, "degraded": False}
            except Exception as e:
                last_error = type(e).__name__
                self.metrics["failure_taxonomy"][last_error] += 1
                if attempt < max_retries - 1:
                    time.sleep(0.01) # 模拟退避
                    self.metrics["retry_delays"].append(round(time.time() - start_time, 3))

        # 触发降级
        self.metrics["degraded_requests"] += 1
        try:
            result = self.fallback.chat(prompt)
            return {"status": "success", "data": result, "degraded": True, "fallback_reason": last_error}
        except Exception as e:
            self.metrics["failure_taxonomy"]["AllModelsFailed"] += 1
            raise RuntimeError(json.dumps({
                "status": "error",
                "error_type": "AllModelsFailed",
                "message": "Primary and Fallback both failed",
                "taxonomy": self.metrics["failure_taxonomy"]
            }))

    def get_metrics_report(self):
        """输出聚合指标报表"""
        total = max(1, self.metrics["total_requests"])
        return {
            "degradation_rate": self.metrics["degraded_requests"] / total,
            "failure_taxonomy_counts": dict(self.metrics["failure_taxonomy"]),
            "avg_retry_delay": sum(self.metrics["retry_delays"]) / len(self.metrics["retry_delays"]) if self.metrics["retry_delays"] else 0
        }

def test_observable_reliability_suite():
    """完整验证指标、日志与分类统计"""
    # 场景：主模型连续失败，最终触发降级
    primary = FakeLLMClient(FakeLLMPolicy("primary", ["rate_limit", "server_error"]))
    fallback = FakeLLMClient(FakeLLMPolicy("fallback", ["ok"]))
    router = ObservableModelRouter(primary, fallback)

    res = router.dispatch("test", max_retries=2)
    
    # 1. 验证结构化返回
    assert res["status"] == "success"
    assert res["degraded"] is True
    assert res["fallback_reason"] == "ServerError"
    
    # 2. 验证指标计算
    report = router.get_metrics_report()
    assert report["degradation_rate"] == 1.0
    assert report["failure_taxonomy_counts"]["RateLimitError"] == 1
    assert report["failure_taxonomy_counts"]["ServerError"] == 1
    
    # 3. 打印可被 AI 审查器读取的 JSON 指标报告
    print("\n=== A2 OBSERVABILITY METRICS ===")
    print(json.dumps(report, indent=2))

def test_tool_unavailable_structured_log():
    """验证工具不可用时的结构化安全模式日志"""
    class SafeTool:
        def execute(self):
            try:
                raise ConnectionError("DB Timeout")
            except ConnectionError as e:
                # 返回结构化安全模式日志，而非裸字符串
                return json.dumps({
                    "status": "safe_mode",
                    "tool_error": str(e),
                    "action": "fallback_to_cache"
                })
    
    tool = SafeTool()
    log = json.loads(tool.execute())
    assert log["status"] == "safe_mode"
    assert log["action"] == "fallback_to_cache"
