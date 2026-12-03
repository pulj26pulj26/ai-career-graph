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
        
        system_prompt = """你是一位极其严格的技术评审专家。
你需要审查用户提交的代码/文档，判断其是否满足指定节点的能力要求。
你必须严格输出 JSON 格式，不要包含任何 Markdown 代码块符号（如 ```json ），直接输出纯 JSON 字符串。
JSON 结构必须包含以下三个字段：
{
  "status": "verified" | "warn" | "rejected",
  "reason": "简要说明你的判定理由",
  "missing_signals": ["缺失的证据1", "缺失的证据2"]
}
判定标准：
- verified: 完全满足所有 evidence_requirements。
- warn: 部分满足，或者代码能跑但缺少关键的设计取舍/边界条件说明。
- rejected: 未满足核心要求。
【审查边界声明】
作为审查专家，你只需验证用户是否提供了以下核心证据：
1. 包含异常体系与重试逻辑的测试代码（允许使用 Mock）。
2. 包含成功率/降级率等指标的 JSON 报告。
只要满足上述条件，且测试代码能跑通（有 passed 日志），你必须给出 `verified` 结论。
不要再去纠结“是否有生产环境真实调用”、“指标是否完美”等次要因素，也不要再要求用户提供额外的 A/B 测试或更细分的维度。"""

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
        raw_response = self.harness.ask_deepseek(user_prompt, system_prompt)
        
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