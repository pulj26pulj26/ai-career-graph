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
        # 节点目标经验矢量统一从 YAML 读取，单一事实源
        self.NODE_REQS = self._load_yaml("experience_vector.yaml", "node_requirements")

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
        """校验：是否有资格解锁该节点。"""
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

    # ================= 经验矢量评估方法 =================
    @staticmethod
    def _normalize_vector(v):
        """兜底：把旧字段名 evidence 归一到 evidence_strength，防御契约漂移"""
        if "evidence" in v and "evidence_strength" not in v:
            v = dict(v)
            v["evidence_strength"] = v.pop("evidence")
        return v

    def compute_gap(self, node_id, user_vector):
        """目标矢量 - 用户矢量 = 能力缺口（分维度）"""
        user_vector = self._normalize_vector(user_vector)
        req = self.NODE_REQS.get(node_id, self.NODE_REQS["A1"])
        gap = {dim: max(0, req[dim] - user_vector.get(dim, 0)) for dim in req}
        return gap, sum(gap.values())

    def can_unlock_by_vector(self, node_id, user_vector, evidence_status):
        """通过经验矢量判断是否允许解锁"""
        if evidence_status != "verified":
            return False, "❌ 证据尚未 verified"

        gap, total_gap = self.compute_gap(node_id, user_vector)

        # 策略：总缺口 ≤ 2 且 evidence_strength 维度已满足才放行
        is_evidence_met = gap.get("evidence_strength", 1) == 0
        return total_gap <= 2 and is_evidence_met, gap


# ================= 模拟测试执行 =================
if __name__ == "__main__":
    engine = OntologyRuleEngine()

    print("=" * 50)
    print("🧪 测试 4：经验矢量缺口分析 (compute_gap)")
    print("=" * 50)

    # 用与 LLM 契约一致的字段名做 mock，避免“测试绿了但线上挂”的陷阱
    mock_user_vector = {
        "complexity": 2,
        "scale": 1,
        "uncertainty": 3,
        "autonomy": 1,
        "evidence_strength": 2
    }

    target_node = "A2"
    gap, total = engine.compute_gap(target_node, mock_user_vector)

    print(f"目标节点: {target_node}")
    print(f"当前用户矢量: {mock_user_vector}")
    print(f"能力缺口: {gap} | 总缺口分: {total}")

    can_unlock, detail = engine.can_unlock_by_vector(target_node, mock_user_vector, "verified")
    print(f"是否允许解锁? {can_unlock} | 详情: {detail}")