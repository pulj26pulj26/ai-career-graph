# scripts/rule_engine.py
import yaml
import os
import sys

class OntologyRuleEngine:
    def __init__(self, graph_dir="graph"):
        self.graph_dir = graph_dir
        self.nodes = self._load_yaml("nodes.yaml", "nodes")
        self.edges = self._load_yaml("edges.yaml", "edges")
        self.rules = self._load_yaml("rules.yaml", None)

    def _load_yaml(self, filename, root_key):
        filepath = os.path.join(self.graph_dir, filename)
        if not os.path.exists(filepath):
            print(f"❌ 找不到文件: {filepath}")
            sys.exit(1)
        with open(filepath, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
            return data[root_key] if root_key else data

    def check_parallel_limit(self, active_nodes, target_node_id):
        """校验：并行激活的节点数量是否超限"""
        # 修复：先检查重复激活
        if target_node_id in active_nodes:
            return False, f"⚠️ 重复激活：节点 {target_node_id} 已经在激活列表中。"
            
        limit = self.rules.get("parallel_limit", 2)
        if len(active_nodes) >= limit:
            return False, f"⛔ 并行超限：规则限制最多同时激活 {limit} 个节点，当前已激活 {len(active_nodes)} 个。"
            
        return True, "✅ 并行限制通过。"

    def check_prerequisite_warning(self, target_node_id):
        """校验：进入该节点是否有前置卡点（返回警告列表）"""
        warnings = []
        strong_policy = self.rules.get("prerequisite_policy", {}).get("strong")
        
        for edge in self.edges:
            if edge["to"] == target_node_id and edge["strength"] == "strong":
                if strong_policy == "warn_and_allow":
                    warnings.append(f"⚠️ 卡点预警：节点 {target_node_id} 强依赖 {edge['from']} (注意: {edge.get('note', '')})。允许进入，但建议先完成前置。")
        return warnings

    def check_evidence_gate(self, target_node_id, source_evidence_statuses):
        """
        校验：是否有资格解锁该节点。
        source_evidence_statuses: 字典，格式为 { 'A1': 'verified', 'S2': 'warn' }
        """
        required_status = self.rules.get("evidence_gate", {}).get("required_status_for_unlock", "verified")
        
        incoming_edges = [e for e in self.edges if e["to"] == target_node_id]
        if not incoming_edges:
            return True, f"✅ 节点 {target_node_id} 无前置依赖，可直接解锁。"

        for edge in incoming_edges:
            source_node = edge["from"]
            actual_status = source_evidence_statuses.get(source_node, "missing")
            
            if actual_status != required_status:
                return False, f"⛔ 证据门禁拒绝：解锁 {target_node_id} 需要 {source_node} 的 {required_status} 证据，但当前状态为 {actual_status}。"
                
        return True, f"✅ 证据门禁通过，允许解锁 {target_node_id}。"

# ================= 模拟测试执行 =================
if __name__ == "__main__":
    engine = OntologyRuleEngine()
    
    print("="*50)
    print("🧪 测试 1：并行限制规则 (parallel_limit = 2)")
    print("="*50)
    # 假设用户当前已经激活了 A1 和 S2
    active = ["A1", "S2"]
    print(f"当前已激活: {active}")
    
    # 测试尝试激活第三个节点 S1
    success, msg = engine.check_parallel_limit(active, "S1")
    print(f"尝试激活 S1: {msg}")
    
    # 测试尝试激活已经存在的节点 A1
    success, msg = engine.check_parallel_limit(active, "A1")
    print(f"尝试激活 A1: {msg}")

    print("\n" + "="*50)
    print("🧪 测试 2：前置卡点预警 (prerequisite_policy)")
    print("="*50)
    # 假设用户尝试直接进入 A2 (强依赖 A1)
    target = "A2"
    warnings = engine.check_prerequisite_warning(target)
    if warnings:
        for w in warnings:
            print(w)
    else:
        print("✅ 无卡点预警。")

    print("\n" + "="*50)
    print("🧪 测试 3：证据门禁规则 (evidence_gate)")
    print("="*50)

    # 场景 A：假设 S1 的证据是 warn 状态，尝试解锁 A2
    user_evidences_warn = {"S1": "warn"}
    success, msg = engine.check_evidence_gate("A2", user_evidences_warn)
    print(f"场景 A (S1状态=warn): {msg}")

    # 场景 B：假设 S1 的证据是 verified 状态，尝试解锁 A2
    user_evidences_verified = {"S1": "verified"}
    success, msg = engine.check_evidence_gate("A2", user_evidences_verified)
    print(f"场景 B (S1状态=verified): {msg}")