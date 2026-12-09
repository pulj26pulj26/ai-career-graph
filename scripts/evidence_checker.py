# scripts/evidence_checker.py
import os
import yaml
import json
import sys
from harness import AIHarness

class EvidenceChecker:
    def __init__(self, graph_dir="graph"):
        self.harness = AIHarness()
        self.nodes = self._load_yaml(os.path.join(graph_dir, "nodes.yaml"))["nodes"]

    def _load_yaml(self, filepath):
        with open(filepath, "r", encoding="utf-8") as f:
            return yaml.safe_load(f)

    def _get_node_criteria(self, node_id):
        for node in self.nodes:
            if node["id"] == node_id:
                return node.get("capability_signal", ""), node.get("evidence_requirements", [])
        return None, None

    def review_evidence(self, node_id, code_content):
        signal, reqs = self._get_node_criteria(node_id)
        if not signal:
            return {"status": "error", "reason": f"找不到节点 {node_id}"}

        reqs_str = "\n".join([f"- {r}" for r in reqs])
        
        system_prompt = """你是一位极其严格的技术评审专家。你需要审查用户提交的代码和日志，判断其是否满足指定节点的能力要求。

你必须严格输出 JSON 格式，不要包含任何 Markdown 代码块符号（如 ```json ），直接输出纯 JSON 字符串。
JSON 结构必须包含以下五个字段：
{
  "status": "verified" | "warn" | "rejected" | "insufficient",
  "reason": "简要说明判定理由",
  "missing_signals": ["缺失的证据1"],
  "evidence_anchors": ["引用的原句1", "引用的日志片段1"], 
  "experience_vector": {
    "complexity": 0.0-1.0之间的浮点数,
    "scale": 0.0-1.0之间的浮点数,
    "uncertainty": 0.0-1.0之间的浮点数,
    "autonomy": 0.0-1.0之间的浮点数,
    "evidence_strength": 0.0-1.0之间的浮点数
  }
}

【方法学约束 - 偏差控制】
1. **证据锚定**：你的判定必须基于用户提供的原文。`evidence_anchors` 必须精确摘抄用户代码或日志中的片段。如果证据中没有提及某项能力，严禁脑补推测。
2. **拒答通道**：如果用户提供的代码和日志极其单薄，根本无法判断，请直接给出 `status: "insufficient"`，并说明原因。
3. **长度偏差控制**：不要因为代码长、报告长就给高分，只考察核心能力是否闭环。
4. **判定标准**：
   - verified: 完全满足要求且证据充分。
   - warn: 部分满足，或有轻微瑕疵。
   - rejected: 核心要求缺失。
   - insufficient: 证据量太少，无法评估。
"""

        user_prompt = f"""
【目标节点】: {node_id}
【能力信号】: {signal}
【证据要求】: 
{reqs_str}

【用户提交的代码/文档】:
        {code_content}

请开始审查。"""

        print(f"🔍 [Harness] 正在调用 DeepSeek 审查节点 {node_id} 的证据...")
        try:
            # 【修复点】：解包元组，提取文本内容
            response_tuple = self.harness.ask_deepseek(user_prompt, system_prompt)
            raw_response = response_tuple[0] if isinstance(response_tuple, tuple) else response_tuple
            
            # 清理可能的大模型废话，提取 JSON
            start_idx = raw_response.find('{')
            end_idx = raw_response.rfind('}') + 1
            json_str = raw_response[start_idx:end_idx]
            
            # 【新增】：正则清洗 LLM 常见的 JSON 格式错误（如尾随逗号）
            import re
            json_str = re.sub(r',\s*([}\]])', r'\1', json_str)
            
            result = json.loads(json_str)
            return result
        except Exception as e:
            return {"status": "error", "reason": f"JSON解析失败: {e}", "raw": str(response_tuple) if 'response_tuple' in locals() else ""}