import time
import re

class AllModelsFailed(Exception):
    pass

class ModelRouter:
    def __init__(self, primary, fallback):
        self.primary = primary
        self.fallback = fallback
        
        # 真正的统计指标
        self.stats = {
            "total_requests": 0,
            "successes": 0,
            "degradations": 0,
            "error_categories": {"timeout": 0, "rate_limit": 0, "server_error": 0, "tool_error": 0}
        }

    def _classify_error(self, error_msg):
        """根据错误文本进行分类统计"""
        if "Timeout" in error_msg: return "timeout"
        if "429" in error_msg: return "rate_limit"
        if "503" in error_msg: return "server_error"
        return "unknown"

    def dispatch(self, prompt, max_retries=2):
        self.stats["total_requests"] += 1
        
        # 尝试主模型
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
                time.sleep(0.01)
                
        # 尝试备用模型 (降级)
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
