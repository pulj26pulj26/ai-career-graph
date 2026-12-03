import time

class AllModelsFailed(Exception):
    pass

class ModelRouter:
    """生产级路由：包含指数退避重试与双模型降级"""
    def __init__(self, primary, fallback):
        self.primary = primary
        self.fallback = fallback
        self.degraded = False

    def dispatch(self, prompt, max_retries=3):
        # 真实的生产级指数退避
        for attempt in range(max_retries):
            try:
                return self.primary.chat(prompt)
            except Exception:
                if attempt == max_retries - 1:
                    break
                # 指数退避: 0.01s, 0.02s, 0.04s...
                time.sleep(0.01 * (2 ** attempt))
                
        self.degraded = True
        try:
            return self.fallback.chat(prompt)
        except Exception:
            raise AllModelsFailed("主备模型均不可用，任务彻底失败")
