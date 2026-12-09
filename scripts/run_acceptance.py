import os
import json
import time
from evidence_checker import EvidenceChecker

# 重新校准 6 节点验收清单 (确保文件路径与你仓库里一致)
ACCEPTANCE_SET = [
    {"node": "A1", "files": ["scripts/agent_workflow.py", "docs/a1-architecture-note.md"]},
    {"node": "A2", "files": ["scripts/harness.py", "scripts/agent_workflow.py", "docs/evidence/a2_production_audit.json", "docs/acceptance/limitations.md"]},
    {"node": "S1", "files": ["docs/s1-retrieval-tuning-log.md", "docs/acceptance/limitations.md"]}, 
    {"node": "A3", "files": ["docs/a3-multi-agent-protocol.md", "docs/evidence/a3_collab_log.txt"]}, 
    {"node": "S2", "files": ["tests/test_s2_jd_analysis.py", "docs/s2_jd_experiment_design.md", "docs/evidence/s2_final_report.md"]},
    {"node": "S3", "files": ["docs/s3_business_memo.md", "docs/evidence/s2_final_report.md"]}
]

def run_acceptance():
    checker = EvidenceChecker()
    report = []
    
    print("=== 开始执行 6 节点内部验收 (Acceptance Review) ===")
    
    for item in ACCEPTANCE_SET:
        node = item["node"]
        submission = ""
        
        print(f"\n▶ 正在回放节点: {node}")
        
        for file_path in item["files"]:
            if file_path.endswith((".png", ".jpg", ".zip")):
                print(f"  ⏭️ 跳过二进制文件 {file_path}")
                continue
            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    content = f.read()
                    submission += f"\n\n### File: {file_path}\n```\n{content}\n```"
            except Exception as e:
                print(f"  ⚠️ 找不到文件 {file_path}: {e}")
                submission += f"\n\n### File: {file_path}\n[文件缺失]"
        
        max_retries = 3
        for attempt in range(max_retries):
            try:
                res = checker.review_evidence(node, submission)
                status = res.get("status")
                
                if status == "error":
                    raise ValueError(res.get("reason"))
                    
                print(f"  判定结果: {status}")
                print(f"  锚定证据数: {len(res.get('evidence_anchors', []))}")
                
                report.append({
                    "node": node,
                    "status": status,
                    "reason": res.get("reason"),
                    "evidence_anchors": res.get("evidence_anchors", [])
                })
                break
            except Exception as e:
                print(f"  ⚠️ 第 {attempt+1} 次调用失败: {e}")
                if attempt == max_retries - 1:
                    report.append({"node": node, "status": "error", "reason": str(e)})
                else:
                    time.sleep(3)

    os.makedirs("docs/acceptance", exist_ok=True)
    with open("docs/acceptance/report.json", "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
        
    print("\n✅ 验收结束，报告已保存至 docs/acceptance/report.json")
    return report

if __name__ == "__main__":
    final_report = run_acceptance()
    
    # 打印真实结果汇总
    print("\n=== 最终验收结果汇总 ===")
    for r in final_report:
        print(f"节点 {r['node']}: {r['status'].upper()}")