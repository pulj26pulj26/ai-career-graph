# scripts/evidence_checker.py
import json
import math
from numbers import Real
from pathlib import Path

import yaml

from harness import AIHarness


class EvidenceChecker:
    """调用 LLM 审查证据，并验证结构化输出契约。"""

    VALID_STATUSES = {"verified", "warn", "rejected", "insufficient"}
    VECTOR_DIMENSIONS = (
        "complexity",
        "scale",
        "uncertainty",
        "autonomy",
        "evidence_strength",
    )
    DEFAULT_GRAPH_DIR = Path(__file__).resolve().parents[1] / "graph"

    def __init__(self, graph_dir=None, harness=None):
        self.harness = harness if harness is not None else AIHarness()
        self.graph_dir = Path(graph_dir) if graph_dir else self.DEFAULT_GRAPH_DIR
        self.nodes = self._load_yaml(self.graph_dir / "nodes.yaml")["nodes"]

    @staticmethod
    def _load_yaml(filepath):
        with open(filepath, "r", encoding="utf-8") as file:
            return yaml.safe_load(file)

    def _get_node_criteria(self, node_id):
        for node in self.nodes:
            if node["id"] == node_id:
                return (
                    node.get("capability_signal", ""),
                    node.get("evidence_requirements", []),
                )
        return None, None

    @staticmethod
    def _empty_vector():
        return {dimension: 0.0 for dimension in EvidenceChecker.VECTOR_DIMENSIONS}

    @classmethod
    def _error_result(cls, reason, raw_response=""):
        result = {
            "status": "error",
            "reason": reason,
            "missing_signals": ["审查器未返回通过契约校验的结果"],
            "evidence_anchors": [],
            "experience_vector": cls._empty_vector(),
        }
        if raw_response:
            result["raw_response_excerpt"] = str(raw_response)[:500]
        return result

    @staticmethod
    def _parse_json_object(raw_response):
        if not isinstance(raw_response, str) or not raw_response.strip():
            raise ValueError("LLM 返回了空响应或非字符串响应。")

        text = raw_response.strip()
        try:
            result = json.loads(text)
        except json.JSONDecodeError:
            start = text.find("{")
            end = text.rfind("}")
            if start == -1 or end <= start:
                raise ValueError("LLM 响应中未找到完整 JSON 对象。")
            result = json.loads(text[start : end + 1])

        if not isinstance(result, dict):
            raise ValueError("LLM 返回的 JSON 顶层必须是对象。")
        return result

    @classmethod
    def _validate_string_list(cls, value, field_name):
        if not isinstance(value, list):
            raise ValueError(f"{field_name} 必须是字符串数组。")
        if any(not isinstance(item, str) or not item.strip() for item in value):
            raise ValueError(f"{field_name} 只能包含非空字符串。")
        return value

    @classmethod
    def validate_review_result(cls, result, source_text=None):
        """验证五字段契约，并返回评分统一为浮点数的新字典。"""
        if not isinstance(result, dict):
            raise ValueError("审查结果必须是字典。")

        required_fields = {
            "status",
            "reason",
            "missing_signals",
            "evidence_anchors",
            "experience_vector",
        }
        missing_fields = sorted(required_fields - set(result))
        if missing_fields:
            raise ValueError(f"审查结果缺少字段: {', '.join(missing_fields)}")

        status = result["status"]
        if status not in cls.VALID_STATUSES:
            raise ValueError(f"非法审查状态: {status!r}")

        reason = result["reason"]
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("reason 必须是非空字符串。")

        missing_signals = cls._validate_string_list(
            result["missing_signals"], "missing_signals"
        )
        evidence_anchors = cls._validate_string_list(
            result["evidence_anchors"], "evidence_anchors"
        )

        vector = result["experience_vector"]
        if not isinstance(vector, dict):
            raise ValueError("experience_vector 必须是字典。")

        expected_dimensions = set(cls.VECTOR_DIMENSIONS)
        actual_dimensions = set(vector)
        if actual_dimensions != expected_dimensions:
            missing = sorted(expected_dimensions - actual_dimensions)
            extra = sorted(actual_dimensions - expected_dimensions)
            raise ValueError(
                f"experience_vector 维度不符；缺失={missing}，额外={extra}。"
            )

        normalized_vector = {}
        for dimension in cls.VECTOR_DIMENSIONS:
            score = vector[dimension]
            if isinstance(score, bool) or not isinstance(score, Real):
                raise ValueError(f"{dimension} 必须是 0—5 分的数值。")
            score = float(score)
            if not math.isfinite(score) or not 0.0 <= score <= 5.0:
                raise ValueError(f"{dimension} 必须是 0—5 分的有限数值。")
            normalized_vector[dimension] = score

        if status == "verified":
            if missing_signals:
                raise ValueError("verified 结果的 missing_signals 必须为空。")
            if not evidence_anchors:
                raise ValueError("verified 结果至少需要一个证据锚点。")

        if source_text is not None:
            unmatched = [
                anchor for anchor in evidence_anchors if anchor not in source_text
            ]
            if unmatched:
                raise ValueError("evidence_anchors 包含提交原文中不存在的片段。")

        return {
            "status": status,
            "reason": reason,
            "missing_signals": list(missing_signals),
            "evidence_anchors": list(evidence_anchors),
            "experience_vector": normalized_vector,
        }

    def review_evidence(self, node_id, code_content):
        signal, requirements = self._get_node_criteria(node_id)
        if not signal:
            return self._error_result(f"找不到节点 {node_id}。")

        requirements_text = "\n".join(f"- {item}" for item in requirements)
        system_prompt = """你是一位极其严格的技术评审专家。你需要审查用户提交的代码和日志，判断其是否满足指定节点的能力要求。

你必须只输出一个合法 JSON 对象，不要输出 Markdown 代码块或额外解释。
JSON 必须且至少包含以下五个字段：
{
  "status": "verified",
  "reason": "简要说明判定理由",
  "missing_signals": [],
  "evidence_anchors": ["提交原文中的精确片段"],
  "experience_vector": {
    "complexity": 0,
    "scale": 0,
    "uncertainty": 0,
    "autonomy": 0,
    "evidence_strength": 0
  }
}

【输出契约】
1. status 只能是 verified、warn、rejected、insufficient 之一。
2. missing_signals 和 evidence_anchors 必须是字符串数组。
3. experience_vector 必须恰好包含示例中的五个维度，每维使用 0—5 分，禁止使用 0—1 归一化分数。
4. evidence_anchors 必须逐字摘自用户提交内容，不得改写或虚构；verified 至少需要一个锚点。
5. verified 必须满足全部证据要求，且 missing_signals 为空；否则使用 warn、rejected 或 insufficient。
6. 证据不足时必须使用 insufficient，不得根据代码长度、文件数量或项目声誉推测能力。
"""

        user_prompt = f"""
【目标节点】: {node_id}
【能力信号】: {signal}
【证据要求】:
{requirements_text}

【用户提交的代码/文档】:
{code_content}

请开始审查。"""

        raw_response = ""
        try:
            # Harness 内只调用一次；跨次重试由上层验收流程统一控制。
            response = self.harness.ask_deepseek(
                user_prompt,
                system_prompt,
                max_retries=1,
            )
            raw_response = response[0] if isinstance(response, tuple) else response
            parsed = self._parse_json_object(raw_response)
            return self.validate_review_result(parsed, source_text=code_content)
        except Exception as exc:
            return self._error_result(f"审查异常: {exc}", raw_response)
