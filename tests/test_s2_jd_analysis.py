import os
import sys
import json
import yaml
import re
import statistics
import random
from scipy import stats

sys.path.append(os.path.join(os.path.dirname(__file__), "..", "scripts"))
from harness import AIHarness

def analyze_jds_ab_test():
    harness = AIHarness()
    
    # 读取文档正文
    doc_path = os.path.join(os.path.dirname(__file__), "..", "docs", "s2_jd_experiment_design.md")
    with open(doc_path, "r", encoding="utf-8") as f:
        design_doc_text = f.read()

    # 读取图谱
    graph_path = os.path.join(os.path.dirname(__file__), "..", "graph", "nodes.yaml")
    with open(graph_path, "r", encoding="utf-8") as f:
        current_skills = [n["title"] for n in yaml.safe_load(f)["nodes"]]
    
    jd_dir = os.path.join(os.path.dirname(__file__), "..", "data", "jds")
    jd_files = [
        "nvidia_fde.txt", "huawei_agent.txt", "siemens_scientist.txt",
        "transsion_fde.txt", "nvidia_code_agent.txt", "sany_agent.txt", "insta360_expert.txt"
    ]
    
    group_a_scores = []
    group_b_scores = []
    detailed_logs = []
    
    print("=== 开始真实 JD 的随机交叉 A/B 测试 (Monte Carlo x3) ===")
    
    for jd_file in jd_files:
        filepath = os.path.join(jd_dir, jd_file)
        if not os.path.exists(filepath): continue
            
        with open(filepath, "r", encoding="utf-8") as f:
            jd_text = f.read()
            
        prompt_a = f"现有图谱能力：{current_skills}\n目标岗位 JD：{jd_text}\n请输出 JSON：包含 \"match_rate\" (0-100的整数) 和 \"gap\" (缺失能力)。"
        prompt_b = f"你是一个顶级的猎头与架构师。\n现有图谱能力：{current_skills}\n目标岗位 JD：{jd_text}\n请严格对比并输出 JSON：包含 \"match_rate\" (0-100的整数) 和 \"gap\" (缺失能力)。"
        
        print(f"正在测试 {jd_file} ...")
        
        # 随机化执行顺序 (Crossover)
        execution_order = ["A", "B"] if random.random() > 0.5 else ["B", "A"]
        
        scores_A, scores_B = [], []
        
        for _ in range(3): # 3次重复采样
            for group in execution_order:
                prompt = prompt_a if group == "A" else prompt_b
                res, _ = harness.ask_deepseek(prompt)
                match = re.search(r'\{.*\}', res, re.DOTALL)
                score = json.loads(match.group(0)).get("match_rate", 0) if match else 0
                if group == "A": scores_A.append(score)
                else: scores_B.append(score)
                
        avg_a = statistics.mean(scores_A)
        avg_b = statistics.mean(scores_B)
        
        group_a_scores.append(avg_a)
        group_b_scores.append(avg_b)
        detailed_logs.append({"jd": jd_file, "scores_a": scores_A, "scores_b": scores_B, "avg_a": avg_a, "avg_b": avg_b})
        print(f"  -> A组均值: {avg_a:.1f}% | B组均值: {avg_b:.1f}%")

    # 统计学分析 (配对 T 检验)
    report = {
        "experiment_design_doc": design_doc_text,
        "metrics_definition": "主指标: match_rate 多次采样均值",
        "raw_data": detailed_logs,
        "statistical_test": {}
    }
    
    if len(group_a_scores) > 1:
        t_stat, p_value = stats.ttest_rel(group_b_scores, group_a_scores)
        diffs = [b - a for a, b in zip(group_a_scores, group_b_scores)]
        mean_diff = statistics.mean(diffs)
        ci = stats.t.interval(0.95, len(diffs)-1, loc=mean_diff, scale=stats.sem(diffs)) if len(diffs) > 1 else (mean_diff, mean_diff)

        sd_diff = statistics.stdev(diffs) if len(diffs) > 1 else 1
        effect_size = abs(mean_diff) / sd_diff if sd_diff != 0 else 0

        report["statistical_test"] = {
            "method": "Paired T-test (on averaged Monte Carlo samples)",
            "mean_diff_B_minus_A": round(mean_diff, 2),
            "t_statistic": round(t_stat, 4),
            "p_value": round(p_value, 4),
            "ci_95": [round(ci[0], 2), round(ci[1], 2)],
            "is_significant": bool(p_value < 0.05),
            "effect_size_cohens_d": round(effect_size, 4)
        }

    # 输出包含所有内容的终极 Markdown 报告
    final_md = f"""# S2 节点完整实验报告

## 1. 实验设计正文
{design_doc_text}

## 2. 原始数据记录
{json.dumps(detailed_logs, indent=2, ensure_ascii=False)}

## 3. 统计学检验结果
{json.dumps(report["statistical_test"], indent=2, ensure_ascii=False)}
"""

    print("\n=== 最终完整 Markdown 报告 ===")
    print(final_md)
    
    os.makedirs(os.path.join(os.path.dirname(__file__), "..", "docs", "evidence"), exist_ok=True)
    with open(os.path.join(os.path.dirname(__file__), "..", "docs", "evidence", "s2_final_report.md"), "w", encoding="utf-8") as f:
        f.write(final_md)

if __name__ == "__main__":
    analyze_jds_ab_test()
