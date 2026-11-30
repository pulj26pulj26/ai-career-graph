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

    # 1. 读取核心代码
    with open("scripts/agent_workflow.py", "r", encoding="utf-8") as f:
        code_content = f.read()
    with open("scripts/harness.py", "r", encoding="utf-8") as f:
        harness_content = f.read()

    # 2. 读取架构说明文档    
    with open("docs/a1-architecture-note.md", "r", encoding="utf-8") as f:
        doc_content = f.read()

    # 3. 读取刚刚生成的失败日志
    with open("docs/evidence/a1_trace_log.txt", "r", encoding="utf-8") as f:
        trace_content = f.read()

    # 新增：获取目录树结构
    import subprocess
    try:
        tree_out = subprocess.check_output(["tree", "-L", "2", "scripts", "docs"]).decode("utf-8")
    except Exception:
        tree_out = "无法获取 tree 结构"        
        
    # 新增：自动读取最近的 Git Commit 记录作为证据
    try:
        # 抓取最近 3 次 commit 的详细记录，并保存到文件作为硬证据
        git_log = subprocess.check_output(["git", "log", "-3", "--pretty=format:%H%n%an%n%s%n%b%n----"]).decode("utf-8").strip()
        os.makedirs("docs/evidence", exist_ok=True)
        with open("docs/evidence/git_history.txt", "w", encoding="utf-8") as f:
            f.write(git_log)
    except Exception:
        git_log = "未获取到 Git Commit"

    submission = "### 1. 仓库目录结构\n```text\n" + tree_out + "\n```\n\n"
    submission += "### 2. 核心代码实现\n**agent_workflow.py**\n```python\n" + code_content + "\n```\n"
    submission += "**底层依赖 harness.py**\n```python\n" + harness_content + "\n```\n\n"
    submission += "### 3. 架构设计说明 (README)\n" + doc_content + "\n\n"
    submission += "### 4. 运行轨迹日志 (包含受控失败的降级证据)\n```text\n" + trace_content + "\n```\n\n"
    submission += "### 5. 真实的 Git 可核验记录 (最近3次提交)\n```text\n" + git_log + "\n```\n\n"
    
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