# scripts/run_acceptance.py
import argparse
import json
import os
import time
from pathlib import Path

from evidence_checker import EvidenceChecker

PROJECT_ROOT = Path(__file__).resolve().parents[1]
NODE_IDS = ("A1", "A2", "A3", "S1", "S2", "S3")

# 六节点的预期证据清单。缺失或已隔离的文件必须如实报告，不得替换旧证据充数。
ACCEPTANCE_SET = [
    {
        "node": "A1",
        "artifacts": [
            "README.md",
            "scripts/agent_workflow.py",
            "scripts/audit_scenarios.py",
            "scripts/run_a1_audit.py",
            "tests/test_agent_workflow.py",
            "docs/a1-orchestration-design.md",
            "docs/a1-tool-registry.md",
            "docs/evidence/inputs/controlled_summary_input.txt",
            "docs/evidence/a1_trace_log.txt",
            "docs/evidence/git_history.txt",
        ],
    },
    {
        "node": "A2",
        "artifacts": [
            "scripts/agent_workflow.py",
            "scripts/audit_scenarios.py",
            "scripts/run_a2_audit.py",
            "docs/a2-evaluation-report.md",
            "docs/a2-reliability-matrix.md",
            "docs/evidence/inputs/controlled_summary_input.txt",
            "docs/evidence/a2_fault_injection_audit.json",
        ],
    },
    {
        "node": "A3",
        "artifacts": [
            "scripts/multi_agent_protocol.py",
            "scripts/run_a3_audit.py",
            "tests/test_a3_collaboration.py",
            "tests/test_a3_conflict.py",
            "docs/a3-multi-agent-protocol.md",
            "docs/evidence/a3_collab_log.txt",
            "docs/evidence/a3_collab_fail_log.txt",
        ],
    },
    {
        "node": "S1",
        "artifacts": [
            "evaluation/s1_eval_dataset.json",
            "scripts/rag_evaluator.py",
            "scripts/s1_rag_pipeline.py",
            "scripts/plot_retrieval.py",
            "docs/s1-retrieval-tuning-log.md",
            "docs/s1-generation-metrics.md",
            "docs/evidence/s1_eval_report.json",
            "docs/evidence/s1_generation_eval.json",
        ],
    },
    {
        "node": "S2",
        "artifacts": [
            "experiments/run_s2_jd_experiment.py",
            "scripts/s2_statistics.py",
            "evaluation/s2_experiment_config.json",
            "evaluation/s2_jds/nvidia_fde.txt",
            "evaluation/s2_jds/huawei_agent.txt",
            "evaluation/s2_jds/siemens_scientist.txt",
            "evaluation/s2_jds/transsion_fde.txt",
            "evaluation/s2_jds/nvidia_code_agent.txt",
            "evaluation/s2_jds/sany_agent.txt",
            "evaluation/s2_jds/insta360_expert.txt",
            "tests/test_s2_experiment.py",
            "tests/test_s2_statistics.py",
            "docs/s2_jd_experiment_design.md",
            "docs/evidence/s2_experiment_raw.json",
            "docs/evidence/s2_final_report.md",
        ],
    },
    {
        "node": "S3",
        "artifacts": [
            "experiments/run_s2_jd_experiment.py",
            "scripts/s2_statistics.py",
            "docs/s3_business_memo.md",
            "docs/evidence/s2_experiment_raw.json",
        ],
    },
]


def validate_acceptance_set(acceptance_set, expected_nodes=None):
    """校验节点覆盖和相对路径，禁止把隔离区材料重新挂载为证据。"""
    if not isinstance(acceptance_set, list) or not acceptance_set:
        raise ValueError("验收清单必须是非空数组。")

    nodes = []
    for item in acceptance_set:
        node = item.get("node")
        artifacts = item.get("artifacts")
        if node not in NODE_IDS:
            raise ValueError(f"验收清单包含未知节点: {node}")
        if not isinstance(artifacts, list) or not artifacts:
            raise ValueError(f"节点 {node} 没有声明证据文件。")

        for relative_path in artifacts:
            path = Path(relative_path)
            if path.is_absolute() or ".." in path.parts:
                raise ValueError(f"证据路径必须是仓库内的相对路径: {relative_path}")
            if "review-quarantine" in path.parts:
                raise ValueError(f"隔离区材料不得用于验收: {relative_path}")
        nodes.append(node)

    if len(nodes) != len(set(nodes)):
        raise ValueError("验收清单中存在重复节点。")
    if expected_nodes is not None and set(nodes) != set(expected_nodes):
        raise ValueError("验收清单必须恰好覆盖六个节点。")


def _build_submission(project_root, artifacts):
    sections = []
    for relative_path in artifacts:
        content = (project_root / relative_path).read_text(encoding="utf-8")
        if not content.strip():
            raise ValueError(f"证据文件为空: {relative_path}")
        sections.append(
            f"### 工件：{relative_path}\n```text\n{content}\n```"
        )
    return "\n\n".join(sections)


def _write_report(report_path, report):
    report_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = report_path.with_name(report_path.name + ".tmp")
    temporary_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    os.replace(temporary_path, report_path)


def run_acceptance(
    checker=None,
    acceptance_set=None,
    project_root=PROJECT_ROOT,
    report_path=None,
    max_attempts=3,
    retry_delay=1.0,
):
    """执行证据验收；只有 error 会重试，missing_file 不调用模型。"""
    project_root = Path(project_root)
    use_default_set = acceptance_set is None
    acceptance_set = ACCEPTANCE_SET if use_default_set else acceptance_set
    validate_acceptance_set(
        acceptance_set,
        expected_nodes=NODE_IDS if use_default_set else None,
    )

    if not isinstance(max_attempts, int) or isinstance(max_attempts, bool):
        raise ValueError("max_attempts 必须是 1—3 的整数。")
    if not 1 <= max_attempts <= 3:
        raise ValueError("max_attempts 必须是 1—3 的整数。")
    if retry_delay < 0:
        raise ValueError("retry_delay 不能为负数。")

    checker = (
        checker
        if checker is not None
        else EvidenceChecker(graph_dir=str(project_root / "graph"))
    )
    report = []

    print("=== 开始执行六节点证据验收 ===")
    for item in acceptance_set:
        node = item["node"]
        artifacts = item["artifacts"]
        missing_files = [
            relative_path
            for relative_path in artifacts
            if not (project_root / relative_path).is_file()
        ]
        base_result = {
            "node": node,
            "artifacts": list(artifacts),
            "missing_files": missing_files,
            "attempts": 0,
            "attempt_history": [],
        }

        print(f"\n▶ 正在验收节点：{node}")
        if missing_files:
            result = {
                **base_result,
                "status": "missing_file",
                "reason": "证据文件缺失，未调用模型。",
                "missing_signals": missing_files,
                "evidence_anchors": [],
                "experience_vector": {},
            }
            print(f"  文件缺失：{', '.join(missing_files)}")
            report.append(result)
            continue

        try:
            submission = _build_submission(project_root, artifacts)
        except Exception as exc:
            report.append({
                **base_result,
                "status": "missing_file",
                "reason": str(exc),
                "missing_signals": [str(exc)],
                "evidence_anchors": [],
                "experience_vector": {},
            })
            print(f"  证据读取失败：{exc}")
            continue

        result = None
        attempt_history = []
        for attempt in range(1, max_attempts + 1):
            result = checker.review_evidence(node, submission)
            status = result.get("status")
            attempt_history.append({
                "attempt": attempt,
                "status": status,
                # Preserve the sanitized failure reason, not raw provider responses.
                "reason": str(result.get("reason", ""))[:1000],
            })
            if status != "error" or attempt == max_attempts:
                break
            if retry_delay:
                time.sleep(retry_delay)

        result = {
            **base_result,
            **result,
            "attempts": attempt,
            "attempt_history": attempt_history,
        }
        report.append(result)
        print(f"  判定结果：{result.get('status')}；尝试次数：{attempt}")

    if report_path is None:
        report_path = project_root / "docs" / "acceptance" / "report.json"
    else:
        report_path = Path(report_path)
        if not report_path.is_absolute():
            report_path = project_root / report_path
    _write_report(report_path, report)

    print(f"\n验收报告已保存至：{report_path}")
    return report


def print_plan(project_root=PROJECT_ROOT):
    """只打印清单和文件存在性，不实例化审查器、不调用模型、不写报告。"""
    validate_acceptance_set(ACCEPTANCE_SET, expected_nodes=NODE_IDS)
    project_root = Path(project_root)
    plan = []
    for item in ACCEPTANCE_SET:
        artifacts = [
            {
                "path": relative_path,
                "exists": (project_root / relative_path).is_file(),
            }
            for relative_path in item["artifacts"]
        ]
        plan.append({"node": item["node"], "artifacts": artifacts})
    print(json.dumps(plan, ensure_ascii=False, indent=2))


def main():
    parser = argparse.ArgumentParser(description="AI Career Graph 六节点证据验收")
    parser.add_argument(
        "--plan",
        action="store_true",
        help="只查看证据清单及缺失情况，不调用模型、不写报告",
    )
    parser.add_argument("--report", help="报告输出路径；默认 docs/acceptance/report.json")
    parser.add_argument("--max-attempts", type=int, default=3, choices=(1, 2, 3))
    parser.add_argument("--retry-delay", type=float, default=1.0)
    args = parser.parse_args()

    if args.plan:
        print_plan()
        return 0

    final_report = run_acceptance(
        report_path=args.report,
        max_attempts=args.max_attempts,
        retry_delay=args.retry_delay,
    )
    print("\n=== 最终验收结果汇总 ===")
    for result in final_report:
        print(f"节点 {result['node']}：{result['status'].upper()}")
    return 0 if all(item["status"] == "verified" for item in final_report) else 1


if __name__ == "__main__":
    raise SystemExit(main())
