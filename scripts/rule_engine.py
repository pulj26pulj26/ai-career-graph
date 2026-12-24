# scripts/rule_engine.py
import math
import os
from numbers import Real

import yaml


class OntologyRuleEngine:
    """执行图谱规则，并明确区分前置预警、目标证据门禁与证据迁移边。"""

    VECTOR_DIMENSIONS = (
        "complexity",
        "scale",
        "uncertainty",
        "autonomy",
        "evidence_strength",
    )
    VECTOR_MIN_SCORE = 0.0
    VECTOR_MAX_SCORE = 5.0

    def __init__(self, graph_dir="graph"):
        self.graph_dir = graph_dir
        self.nodes = self._load_yaml("nodes.yaml", "nodes")
        self.edges = self._load_yaml("edges.yaml", "edges")
        self.rules = self._load_yaml("rules.yaml", None)
        self.NODE_REQS = self._load_yaml(
            "experience_vector.yaml", "node_requirements"
        )

        self._node_by_id = {node["id"]: node for node in self.nodes}
        if len(self._node_by_id) != len(self.nodes):
            raise ValueError("nodes.yaml 中存在重复节点 ID。")

    def _load_yaml(self, filename, root_key):
        filepath = os.path.join(self.graph_dir, filename)
        if not os.path.exists(filepath):
            raise FileNotFoundError(f"找不到图谱文件: {filepath}")

        with open(filepath, "r", encoding="utf-8") as file:
            data = yaml.safe_load(file) or {}

        if root_key:
            if not isinstance(data, dict) or root_key not in data:
                raise ValueError(f"{filepath} 缺少根字段: {root_key}")
            return data[root_key]
        return data

    def _get_node(self, node_id):
        if node_id not in self._node_by_id:
            raise ValueError(f"未知节点: {node_id}")
        return self._node_by_id[node_id]

    def get_node_requirements(self, node_id):
        """返回指定节点的目标矢量；禁止未知节点静默回退到 A1。"""
        self._get_node(node_id)
        if node_id not in self.NODE_REQS:
            raise ValueError(f"节点 {node_id} 缺少经验矢量要求。")

        requirements = self.NODE_REQS[node_id]
        missing = [
            dimension
            for dimension in self.VECTOR_DIMENSIONS
            if dimension not in requirements
        ]
        if missing:
            raise ValueError(
                f"节点 {node_id} 的经验矢量缺少维度: {', '.join(missing)}"
            )
        return requirements

    def check_parallel_limit(self, active_nodes, target_node_id):
        """校验并行激活数量；重复激活和超限都不得新增激活记录。"""
        self._get_node(target_node_id)
        for node_id in active_nodes:
            self._get_node(node_id)

        if target_node_id in active_nodes:
            return False, f"重复激活：节点 {target_node_id} 已在激活列表中。"

        limit = self.rules.get("parallel_limit", 2)
        if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
            raise ValueError("parallel_limit 必须是大于等于 1 的整数。")

        if len(active_nodes) >= limit:
            return False, (
                f"并行超限：最多同时激活 {limit} 个节点，"
                f"当前已激活 {len(active_nodes)} 个。"
            )

        return True, "并行限制通过。"

    def check_prerequisite_warning(self, target_node_id):
        """只读取 nodes.yaml 的 prerequisites，返回预警但不阻断。"""
        node = self._get_node(target_node_id)
        warnings = []

        policies = self.rules.get("prerequisite_policy", {})
        for prerequisite in node.get("prerequisites", []) or []:
            source_node = prerequisite["node"]
            self._get_node(source_node)
            strength = prerequisite.get("strength", "unspecified")
            policy = policies.get(strength, "warn_and_allow")
            if policy == "silent_allow":
                continue

            scope = prerequisite.get("scope", "未提供前置范围说明")
            warnings.append(
                f"前置预警：{target_node_id} 对 {source_node} 的前置强度为 "
                f"{strength}；{scope}。此预警不阻断进入。"
            )

        return warnings

    def check_evidence_gate(self, target_node_id, evidence_status):
        """只审查目标节点自身证据，不把 edges.yaml 迁移边当作门禁。"""
        self._get_node(target_node_id)
        required_status = self.rules.get("evidence_gate", {}).get(
            "required_status_for_unlock", "verified"
        )

        if evidence_status != required_status:
            return False, (
                f"证据门禁拒绝：节点 {target_node_id} 自身证据需要 "
                f"{required_status}，当前为 {evidence_status}。"
            )

        return True, f"证据门禁通过：节点 {target_node_id} 自身证据已满足要求。"

    @staticmethod
    def _normalize_vector(vector):
        """兼容旧字段名 evidence，但不修改调用方传入的字典。"""
        normalized = dict(vector)
        if "evidence" in normalized and "evidence_strength" not in normalized:
            normalized["evidence_strength"] = normalized.pop("evidence")
        return normalized

    def validate_experience_vector(self, vector):
        """校验并返回统一的 0—5 分矢量，缺失维度按 0 分处理。"""
        if not isinstance(vector, dict):
            raise ValueError("经验矢量必须是字典。")

        vector = self._normalize_vector(vector)
        normalized = {}
        for dimension in self.VECTOR_DIMENSIONS:
            score = vector.get(dimension, 0)
            if isinstance(score, bool) or not isinstance(score, Real):
                raise ValueError(f"经验矢量 {dimension} 必须是数值。")

            score = float(score)
            if not math.isfinite(score):
                raise ValueError(f"经验矢量 {dimension} 必须是有限数值。")
            if not self.VECTOR_MIN_SCORE <= score <= self.VECTOR_MAX_SCORE:
                raise ValueError(
                    f"经验矢量 {dimension} 必须位于 "
                    f"{self.VECTOR_MIN_SCORE:g}—{self.VECTOR_MAX_SCORE:g} 分。"
                )
            normalized[dimension] = score

        return normalized

    def compute_gap(self, node_id, user_vector):
        """计算目标矢量减用户矢量，负缺口截断为 0。"""
        requirements = self.validate_experience_vector(
            self.get_node_requirements(node_id)
        )
        user_vector = self.validate_experience_vector(user_vector)
        gap = {
            dimension: max(
                0.0, requirements[dimension] - user_vector[dimension]
            )
            for dimension in self.VECTOR_DIMENSIONS
        }
        return gap, sum(gap.values())

    def can_unlock_by_vector(self, node_id, user_vector, evidence_status):
        """在目标证据通过后，再按经验矢量策略判断是否允许解锁。"""
        evidence_ok, evidence_message = self.check_evidence_gate(
            node_id, evidence_status
        )
        if not evidence_ok:
            return False, evidence_message

        gap, total_gap = self.compute_gap(node_id, user_vector)
        is_evidence_met = gap["evidence_strength"] == 0
        return total_gap <= 2 and is_evidence_met, gap
