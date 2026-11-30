# scripts/pipeline_test.py
import json
import subprocess
from evidence_checker import EvidenceChecker
from rule_engine import OntologyRuleEngine

def run_pipeline():
    checker = EvidenceChecker()
    engine = OntologyRuleEngine()
    
    node_id = "A1"
    
    print("================ 阶段 1：打包证据并请求审查 ================")
    
    with open("scripts/agent_workflow.py", "r", encoding="utf-8") as f:
        code_content = f.read()
    with open("docs/a1-architecture-note.md", "r", encoding="utf-8") as f:
        doc_content = f.read()
    with open("docs/evidence/a1_trace_log.txt", "r", encoding="utf-8") as f:
        trace_content = f.read()
        
    # 新增：自动读取最近的 Git Commit 记录作为证据
    try:
        git_log = subprocess.check_output(["git", "log", "-1", "--pretty=%B"]).decode("utf-8").strip()
    except Exception:
        git_log = "未获取到 Git Commit"

    submission = "### 1. Python 代码实现\n```python\n" + code_content + "\n```\n\n"
    submission += "### 2. 架构设计说明 (README)\n" + doc_content + "\n\n"
    submission += "### 3. 运行轨迹日志 (包含受控失败的降级证据)\n```text\n" + trace_content + "\n```\n\n"
    submission += "### 4. 最近的 Git Commit 记录 (决策记录)\n```text\n" + git_log + "\n```"
    
    review_result = checker.review_evidence(node_id, submission)
    ai_status = review_result.get("status")
    
    print("🤖 AI 审查结果: " + str(ai_status))
    print("📋 审查原因: " + str(review_result.get("reason")))
    
    if ai_status != "verified":
        print("📋 缺失信号: " + str(review_result.get("missing_signals")))
    
    print("\n================ 阶段 2：进入本体规则门禁 ================")
    active_nodes = ["S2"]
    can_activate, msg = engine.check_parallel_limit(active_nodes, node_id)
    print("检查并行限制: " + str(msg))
    if not can_activate: return

    required_status = engine.rules.get("evidence_gate", {}).get("required_status_for_unlock", "verified")
    if ai_status != required_status:
        print("⛔ 证据门禁拒绝：解锁 " + node_id + " 需要 " + required_status + " 证据，但 AI 审查结果为 " + str(ai_status) + "。")
    else:
        print("✅ 证据门禁通过，节点 " + node_id + " 成功解锁！")

if __name__ == "__main__":
    run_pipeline()