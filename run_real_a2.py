# run_real_a2.py
import os
import sys
import json

# 【关键修复】把 scripts 目录加入到系统路径中，解决模块找不到的问题
sys.path.append(os.path.join(os.path.dirname(__file__), "scripts"))

# 现在可以直接从 scripts 内部导入了
from agent_workflow import RealAgentWorkflow
from harness import GLOBAL_METRICS

def main():
    # 初始化真实工作流
    workflow = RealAgentWorkflow()
    
    # ---------------------------------------------------------
    # 场景 1: 正常场景 (Token 不超限)
    workflow.harness.token_limit = 1000
    print("\n--- 场景 1: 正常执行 ---")
    workflow.run("请简单介绍一下你自己。", "EXP-1_Normal")

    # ---------------------------------------------------------
    # 场景 2: Token 截断场景 (强制超限)
    workflow.harness.token_limit = 5 # 设得非常小，必然超限
    print("\n--- 场景 2: Token 截断 ---")
    workflow.run("这句话的长度绝对超过了五个token的上限。", "EXP-2_Token_Abort")
    
    # 恢复 Token 限制
    workflow.harness.token_limit = 1000

    # ---------------------------------------------------------
    # 场景 3: 真实 API 宕机触发降级 (注入真实故障)
    print("\n--- 场景 3: 主模型宕机，触发降级 ---")
    # 我们用真实代码直接改写 deepseek 的内部请求，让它物理抛出异常
    def broken_api(*args, **kwargs):
        raise Exception("503 Service Unavailable")
    workflow.harness.deepseek.chat.completions.create = broken_api
    
    workflow.run("这句活会触发主备降级。", "EXP-3_Degraded_Success")

    # ---------------------------------------------------------
    # 场景 4: 全链路瘫痪 (主备都挂)
    print("\n--- 场景 4: 全链路瘫痪 ---")
    def broken_claude(*args, **kwargs):
        raise Exception("500 Internal Error")
    workflow.harness.claude.chat.completions.create = broken_claude
    
    workflow.run("这句活会触发全链路崩溃。", "EXP-4_All_Failed")

    # ---------------------------------------------------------
    # 输出真实的 JSON 审计报告
    print("\n" + "="*50)
    print("=== REAL PRODUCTION SRE REPORT ===")
    print(workflow.generate_report())
    
    # 保存到本地作为证据
    os.makedirs("docs/evidence", exist_ok=True)
    with open("docs/evidence/a2_real_production_report.json", "w", encoding="utf-8") as f:
        f.write(workflow.generate_report())

if __name__ == "__main__":
    main()