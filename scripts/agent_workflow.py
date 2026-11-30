# scripts/agent_workflow.py
import os
import time
from harness import AIHarness

class Tool:
    """模拟外部工具"""
    @staticmethod
    def read_file(filepath):
        if not os.path.exists(filepath):
            raise FileNotFoundError(f"文件不存在: {filepath}")
        with open(filepath, "r", encoding="utf-8") as f:
            return f.read()

class AgentWorkflow:
    """
    多步骤 Agent 编排器
    编排策略：顺序执行 (Sequential)，带有失败降级 (Fallback) 机制
    """
    def __init__(self):
        self.harness = AIHarness()
        self.trace = [] # 记录运行轨迹

    def log(self, step_name, status, detail=""):
        log_entry = f"[{status}] {step_name}: {detail}"
        self.trace.append(log_entry)
        print(log_entry)

    def run(self, target_file):
        self.log("Workflow Start", "INFO", f"Target: {target_file}")
        
        # 步骤 1：调用工具读取文件（模拟工具调用）
        try:
            content = Tool.read_file(target_file)
            self.log("Step 1: ReadFile", "SUCCESS", f"Read {len(content)} chars.")
        except Exception as e:
            self.log("Step 1: ReadFile", "FAILED", str(e))
            return self._fallback("工具调用失败，无法读取源文件。")

        # 步骤 2：LLM 处理（带 Agent 级重试与降级）
        # 模拟编排决策：我们设定最多重试 2 次，如果仍然失败，降级为本地关键词提取。
        max_retries = 2
        for attempt in range(max_retries):
            try:
                self.log("Step 2: LLM Processing", "INFO", f"Attempt {attempt + 1}")
                prompt = f"请用一句话总结以下内容：\n{content[:1000]}"
                result = self.harness.ask_deepseek(prompt)
                self.log("Step 2: LLM Processing", "SUCCESS", "LLM returned result.")
                return result
            except Exception as e:
                self.log("Step 2: LLM Processing", "WARN", f"LLM 调用异常: {e}")
                time.sleep(1) # 退避等待
                
        # 如果循环结束还没 return，说明 LLM 彻底挂了，触发 Agent 级降级
        self.log("Step 2: LLM Processing", "FATAL", "LLM 达到最大重试次数。")
        return self._fallback("LLM 调用彻底失败，已触发降级。")

    def _fallback(self, reason):
        """
        降级策略 (Fallback)：不依赖大模型，直接返回安全提示或本地兜底逻辑
        """
        self.log("Fallback Triggered", "WARN", reason)
        return f"⚠️ [系统降级输出] {reason}。请联系人工核查。"

if __name__ == "__main__":
    agent = AgentWorkflow()
    
    print("=== 正常模式运行 ===")
    # 假设 README.md 存在
    result = agent.run("README.md")
    print(f"\n最终输出:\n{result}")
    
    print("\n=== 受控失败模式运行 (模拟读取不存在的文件) ===")
    # 故意读取一个不存在的文件，触发工具调用失败，看系统是否能优雅降级
    fail_result = agent.run("this_file_does_not_exist_123.txt")
    print(f"\n降级输出:\n{fail_result}")
    
    print("\n=== 运行轨迹 (Trace) ===")
    for t in agent.trace:
        print(t)
    
    # 把 trace 落盘作为证据
    import os
    os.makedirs("docs/evidence", exist_ok=True)
    with open("docs/evidence/a1_trace_log.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(agent.trace))
    print("\n✅ 运行轨迹已保存至 docs/evidence/a1_trace_log.txt")