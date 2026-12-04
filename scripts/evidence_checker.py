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
        """审查代码是否满足节点要求，并强制返回 JSON"""
        signal, reqs = self._get_node_criteria(node_id)
        if not signal:
            return {"status": "error", "reason": f"找不到节点 {node_id}"}

        reqs_str = "\n".join([f"- {r}" for r in reqs])
        
        system_prompt = """你是一位拥有 15 年经验的架构评审专家。
你需要审查用户提交的代码/文档，判断其是否满足指定节点的能力要求。
你必须严格输出 JSON 格式，不要包含任何 Markdown 代码块符号，直接输出纯 JSON 字符串。
JSON 结构必须包含以下四个字段：
{
  "status": "verified" | "warn" | "rejected",
  "reason": "简要说明判定理由",
  "missing_signals": ["缺失的证据1"],
  "experience_vector": {
    "complexity": 0.0到5.0之间的浮点数,
    "scale": 0.0到5.0之间的浮点数,
    "uncertainty": 0.0到5.0之间的浮点数,
    "autonomy": 0.0到5.0之间的浮点数,
    "evidence_strength": 0.0到5.0之间的浮点数
  }
}
判定标准：
- verified: 完全满足 evidence_requirements。
- warn: 部分满足。
- rejected: 未满足。

对于 experience_vector 的评分标准（满分5分）：
- complexity: 逻辑复杂度（简单CRUD得1，包含回退/重试/状态机得4-5）。
- scale: 规模（单文件得1，包含多模块/多模型路由得3-5）。
- uncertainty: 不确定性处理（无异常处理得1，有完备容错/混沌工程得4-5）。
- autonomy: 自主决策程度（需人指令得1，能自动规划重试得4-5）。
- evidence_strength: 证据强度（只有代码得2，有日志、Git记录、A/B测试得4-5）。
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
        # 这里使用 ask_deepseek，你可以换成 ask_claude
        # 审查长代码时，需要放宽 Token 限制
        raw_response = self.harness.ask_deepseek(user_prompt, system_prompt, token_limit=8192)
        
        # 清理可能的大模型废话，提取 JSON
        try:
            start_idx = raw_response.find('{')
            end_idx = raw_response.rfind('}') + 1
            json_str = raw_response[start_idx:end_idx]
            result = json.loads(json_str)
            return result
        except Exception as e:
            return {"status": "error", "reason": f"JSON解析失败: {e}", "raw": raw_response}

if __name__ == "__main__":
    checker = EvidenceChecker()
    
    # 模拟测试：假设用户提交了 scripts/harness.py 这段代码，去申请解锁 A1 节点
    test_node = "A1" 
    test_file = "scripts/harness.py"
    
    if not os.path.exists(test_file):
        print(f"❌ 找不到测试文件: {test_file}")
        sys.exit(1)
        
    with open(test_file, "r", encoding="utf-8") as f:
        code = f.read()
        
    print("="*50)
    print(f"📝 提交证据文件: {test_file} -> 申请节点: {test_node}")
    print("="*50)
    
    result = checker.review_evidence(test_node, code)
    
    print("\n🎯 审查结果:")
    print(json.dumps(result, indent=2, ensure_ascii=False))