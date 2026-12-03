import time
from tests.fixtures.fake_llm import RateLimitError

class AllModelsFailed(Exception):
    pass

class UnifiedModelRouter:
    def __init__(self, primary, fallback):
        self.primary = primary
        self.fallback = fallback
        self.degraded = False
        self.metrics = {"latencies": [], "retries": 0}

    def dispatch(self, prompt, max_retries=3):
        start_time = time.time()
        for attempt in range(max_retries):
            try:
                result = self.primary.chat(prompt)
                self.metrics["latencies"].append(time.time() - start_time)
                return result
            except RateLimitError as e:
                self.metrics["retries"] += 1
                # 真正的指数退避 + 尊重 retry_after
                backoff = max(getattr(e, 'retry_after', 0), 2 ** attempt * 0.01)
                time.sleep(backoff)
            except Exception:
                self.metrics["retries"] += 1
                time.sleep(2 ** attempt * 0.01)
                
        # 触发降级
        self.degraded = True
        try:
            result = self.fallback.chat(prompt)
            self.metrics["latencies"].append(time.time() - start_time)
            return result
        except Exception:
            raise AllModelsFailed("主备模型均不可用")
