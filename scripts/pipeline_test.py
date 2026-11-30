# scripts/pipeline_test.py
import json
from harness import AIHarness
from evidence_checker import EvidenceChecker
from rule_engine import OntologyRuleEngine

def run_pipeline():
    # 1. 初始化我们的组件
    checker = EvidenceChecker()
    engine = OntologyRuleEngine()
    
    node_id = "A1"
    code_file = "scripts/harness.py"
    
    print(f"================ 阶段 1：提交证据并请求审查 ================")
    with open(code_file, "r", encoding="utf-8") as f:
        code_content = f.read()
    
    # AI 审查
    review_result = checker.review_evidence(node_id, code_content)
    ai_status = review_result.get("status")
    print(f"🤖 AI 审查结果: {ai_status}")
    
    print(f"\n================ 阶段 2：进入本体规则门禁 ================")
    # 模拟当前已激活的节点
    active_nodes = ["S2"]
    
    # 规则 A：检查并行限制
    can_activate, msg = engine.check_parallel_limit(active_nodes, node_id)
    print(f"检查并行限制: {msg}")
    if not can_activate:
        print("❌ 流程终止：无法激活新节点。")
        return

    # 规则 B：检查前置卡点预警
    warnings = engine.check_prerequisite_warning(node_id)
    for w in warnings:
        print(w)

    # 规则 C：检查证据门禁（结合 AI 的审查结果）
    # 我们假设 A1 没有前置节点依赖，但我们要检查 A1 自身的证据是否达标。
    # 为了复用规则引擎的 check_evidence_gate，我们需要伪造一个目标节点，或者直接调用核心逻辑。
    print("\n检查证据门禁:")
    required_status = engine.rules.get("evidence_gate", {}).get("required_status_for_unlock", "verified")
    
    if ai_status != required_status:
        print(f"⛔ 证据门禁拒绝：解锁 {node_id} 需要 {required_status} 证据，但 AI 审查结果为 {ai_status}。")
        print("❌ 流程终止：代码被驳回，请修复后重新提交。")
    else:
        print(f"✅ 证据门禁通过，节点 {node_id} 成功解锁！")
        active_nodes.append(node_id)
        print(f"当前激活节点列表: {active_nodes}")

if __name__ == "__main__":
    run_pipeline()