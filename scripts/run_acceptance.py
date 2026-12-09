import os
import json
from evidence_checker import EvidenceChecker

# 定义 6 个节点的验收清单（把原始数据映射好）
ACCEPTANCE_SET = [
    {"node": "A1", "code": "scripts/agent_workflow.py", "log": "docs/evidence/a1_trace_log.txt"},
    {"node": "A2", "code": "scripts/agent_workflow.py", "log": "docs/evidence/a2_production_audit.json"},
    {"node": "S1", "code": "apps/autods-paramminer/workflow.yml", "log": "docs/s1-retrieval-tuning-log.md"},
    {"node": "A3", "code": "apps/ai-career-coach/workflow.yml", "log": "docs/a1-visual-guide.md"},
    {"node": "S2", "code": "tests/test_s2_jd_analysis.py", "log": "docs/evidence/s2_final_report.md"},
    {"node": "S3", "code": "docs/s3_business_memo.md", "log": "docs/evidence/s2_final_report.md"}
]

def run_acceptance():
    checker = EvidenceChecker()
    report = []
    
    print("=== 开始执行 6 节点内部验收 (Acceptance Review) ===")
    
    for item in ACCEPTANCE_SET:
        node = item["node"]
        code_path = item["code"]
        log_path = item["log"]
        
        print(f"\n▶ 正在回放节点: {node}")
        
        try:
            with open(code_path, "r", encoding="utf-8") as f:
                code = f.read()
            with open(log_path, "r", encoding="utf-8") as f:
                log = f.read()
                
            # 组装打包证据
            submission = f"### 代码/文档\n```\n{code}\n```\n\n### 运行日志\n```\n{log}\n```"
            
            # 调用升级后的审查器
            res = checker.review_evidence(node, submission)
            
            status = res.get("status")
            print(f"  判定结果: {status}")
            print(f"  锚定证据数: {len(res.get('evidence_anchors', []))}")
            
            report.append({
                "node": node,
                "status": status,
                "evidence_anchors": res.get("evidence_anchors", []),
                "reason": res.get("reason")
            })
            
        except Exception as e:
            print(f"  ❌ 回放失败: {e}")
            report.append({"node": node, "status": "error", "reason": str(e)})

    # 落盘验收报告
    os.makedirs("docs/acceptance", exist_ok=True)
    with open("docs/acceptance/report.json", "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
        
    print("\n✅ 验收结束，报告已保存至 docs/acceptance/report.json")

if __name__ == "__main__":
    run_acceptance()