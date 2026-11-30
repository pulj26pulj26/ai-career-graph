# scripts/pipeline_test.py
import json
from evidence_checker import EvidenceChecker
from rule_engine import OntologyRuleEngine

def run_pipeline():
    checker = EvidenceChecker()
    engine = OntologyRuleEngine()
    
    node_id = "A1"
    
    # 1. 收集证据（代码 + 架构说明）
    print("================ 阶段 1：打包证据并请求审查 ================")
    with open("scripts/agent_workflow.py", "r", encoding="utf-8") as f:
        code_content = f.read()
        
    with open("docs/a1-architecture-note.md", "r", encoding="utf-8") as f:
        doc_content = f.read()
        
    # 把它们拼在一起作为提交物
    submission = f"### Python 代码实现\n```python\n{code_content}\n```\n\n### 架构设计说明 (README)\n{doc_content}"
    
    # AI 审查
    review_result = checker.review_evidence(node_id, submission)
    ai_status = review_result.get("status")
    print(f"🤖 AI 审查结果: {ai_status}")
    
    print(f"\n================ 阶段 2：进入本体规则门禁 ================")
    # ... 原有的规则引擎代码保持不变 ...
    active_nodes = ["S2"]
    
    can_activate, msg = engine.check_parallel_limit(active_nodes, node_id)
    print(f"检查并行限制: {msg}")
    if not can_activate:
        return

    warnings = engine.check_prerequisite_warning(node_id)
    for w in warnings:
        print(w)

    required_status = engine.rules.get("evidence_gate", {}).get("required_status_for_unlock", "verified")
    
    if ai_status != required_status:
        print(f"⛔ 证据门禁拒绝：解锁 {node_id} 需要 {required_status} 证据，但 AI 审查结果为 {ai_status}。")
    else:
        print(f"✅ 证据门禁通过，节点 {node_id} 成功解锁！")

if __name__ == "__main__":
    run_pipeline()