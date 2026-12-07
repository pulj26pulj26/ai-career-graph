import os
import sys
import json
import yaml
import re

sys.path.append(os.path.join(os.path.dirname(__file__), "..", "scripts"))
from harness import AIHarness

def analyze_jds():
    harness = AIHarness()
    
    # 1. 读取现有的能力图谱 (Ontology)
    graph_path = os.path.join(os.path.dirname(__file__), "..", "graph", "nodes.yaml")
    with open(graph_path, "r", encoding="utf-8") as f:
        nodes_data = yaml.safe_load(f)
    current_skills = [n["title"] for n in nodes_data["nodes"]]
    
    jd_dir = os.path.join(os.path.dirname(__file__), "..", "data", "jds")
    jd_files = [
        "nvidia_fde.txt", 
        "huawei_agent.txt", 
        "siemens_scientist.txt",
        "transsion_fde.txt",
        "nvidia_code_agent.txt",
        "sany_agent.txt",
        "insta360_expert.txt"
    ]
    
    report = {"metrics_definition": "计算目标岗位的高频技能词，并与现有图谱进行覆盖率对比", "results": {}}
    
    print("=== 开始真实 JD 数据解析与能力映射 ===")
    
    for jd_file in jd_files:
        filepath = os.path.join(jd_dir, jd_file)
        if not os.path.exists(filepath):
            print(f"⚠️ 找不到文件: {filepath}")
            continue
            
        with open(filepath, "r", encoding="utf-8") as f:
            jd_text = f.read()
            
        print(f"正在解析 {jd_file} ...")
        
        prompt = f"""
        你是一个顶级的猎头与架构师。请分析以下真实的岗位 JD，并输出 JSON 格式的分析结果。
        
        【现有图谱能力】：{current_skills}
        
        【目标岗位 JD】：
        {jd_text}
        
        请输出：
        1. "extracted_skills": 提取该 JD 要求的 3-5 个核心硬核技能（如：Ontology, SRE, Agent记忆等）。
        2. "match_rate": 该 JD 要求与【现有图谱能力】的匹配度百分比（0-100）。
        3. "gap": 该岗位最看重，但现有图谱中缺失的能力。
        
        必须只输出纯 JSON，不要任何 Markdown 格式。
        """

        try:
            # 【关键修复】：解包返回的元组，只取字符串部分
            raw_res, tokens = harness.ask_deepseek(prompt)
            
            # 提取 JSON
            json_match = re.search(r'\{.*\}', raw_res, re.DOTALL)
            if json_match:
                parsed = json.loads(json_match.group(0))
                report["results"][jd_file] = parsed
                print(f"✅ {jd_file} 解析成功！匹配度: {parsed.get('match_rate')}%")
            else:
                print(f"❌ {jd_file} 返回格式错误: {raw_res}")
        except Exception as e:
            print(f"❌ 调用 API 失败: {e}")

    print("\n=== S2 JD 真实分析实验报告 ===")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    
    os.makedirs(os.path.join(os.path.dirname(__file__), "..", "docs", "evidence"), exist_ok=True)
    with open(os.path.join(os.path.dirname(__file__), "..", "docs", "evidence", "s2_jd_analysis_report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)

if __name__ == "__main__":
    analyze_jds()
