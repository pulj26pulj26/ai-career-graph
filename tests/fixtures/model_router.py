import time

class AllModelsFailed(Exception):
    pass

class ModelRouter:
    def __init__(self, primary, fallback):
        self.primary = primary
        self.fallback = fallback
        self.stats = {
            "total_requests": 0, "successes": 0, "degradations": 0,
            "error_categories": {"timeout": 0, "rate_limit": 0, "server_error": 0, "token_limit": 0, "tool_error": 0},
            "backoff_intervals": [] # 记录退避时长供断言
        }

    def _classify_error(self, error_msg):
        if "Timeout" in error_msg: return "timeout"
        if "429" in error_msg: return "rate_limit"
        if "503" in error_msg: return "server_error"
        if "400" in error_msg: return "token_limit"
        if "Tool" in error_msg: return "tool_error"
        return "unknown"

    def dispatch(self, prompt, max_retries=2):
        self.stats["total_requests"] += 1
        
        for attempt in range(max_retries):
            try:
                res = self.primary.chat(prompt)
                self.stats["successes"] += 1
                return res, False
            except Exception as e:
                err_type = self._classify_error(str(e))
                self.stats["error_categories"][err_type] += 1
                
                if attempt == max_retries - 1:
                    break
                
                # 真实的指数退避 (0.01, 0.02, 0.04...)
                wait_time = 0.01 * (2 ** attempt)
                self.stats["backoff_intervals"].append(wait_time)
                time.sleep(wait_time)
                
        self.stats["degradations"] += 1
        try:
            res = self.fallback.chat(prompt)
            self.stats["successes"] += 1
            return res, True
        except Exception as e:
            err_type = self._classify_error(str(e))
            self.stats["error_categories"][err_type] += 1
            raise AllModelsFailed("All models failed")

    @property
    def success_rate(self):
        if self.stats["total_requests"] == 0: return 0.0
        return self.stats["successes"] / self.stats["total_requests"]

    @property
    def degradation_rate(self):
        if self.stats["total_requests"] == 0: return 0.0
        return self.stats["degradations"] / self.stats["total_requests"]
