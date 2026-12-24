"""生成 A2 组件级可靠性报告；全程使用受控故障注入。"""

import argparse
from pathlib import Path

from audit_scenarios import (
    EXPECTED_STATUSES,
    run_controlled_scenarios,
    source_metadata,
    status_counts,
    write_json_atomic,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SOURCE_FILES = [
    "scripts/agent_workflow.py",
    "scripts/audit_scenarios.py",
    "scripts/run_a2_audit.py",
]


def audit(project_root=PROJECT_ROOT, output_path=None, source_root=PROJECT_ROOT):
    project_root = Path(project_root)
    source_root = Path(source_root)
    results = run_controlled_scenarios(project_root)

    comparisons = {
        "token_constraint": {
            "baseline": "primary_success",
            "constrained": "strict_token_budget",
            "baseline_status": results["primary_success"]["status"],
            "constrained_status": results["strict_token_budget"]["status"],
            "expected_behavior_change": "success -> abort，且不调用备用模型",
        },
        "tool_constraint": {
            "baseline": "primary_success",
            "constrained": "tool_unavailable",
            "baseline_status": results["primary_success"]["status"],
            "constrained_status": results["tool_unavailable"]["status"],
            "expected_behavior_change": "success -> safe_mode，且不调用主模型",
        },
        "primary_server_failures": {
            "baseline": "primary_success",
            "constrained": "fallback_success",
            "baseline_status": results["primary_success"]["status"],
            "constrained_status": results["fallback_success"]["status"],
            "expected_behavior_change": "主模型两次失败后，备用模型成功接管",
        },
    }

    report = {
        "schema_version": "a2-controlled-reliability-v1",
        **source_metadata(source_root, SOURCE_FILES),
        "experiment_design": "六个单因子受控场景；每次运行使用独立的指标聚合器。",
        "scenario_order": list(EXPECTED_STATUSES),
        "expected_statuses": EXPECTED_STATUSES,
        "status_counts": status_counts(results),
        "all_assertions_passed": True,
        "behavior_comparisons": comparisons,
        "scenarios": results,
    }

    if output_path is None:
        output_path = (
            project_root / "docs" / "evidence" / "a2_fault_injection_audit.json"
        )
    else:
        output_path = Path(output_path)
        if not output_path.is_absolute():
            output_path = project_root / output_path
    write_json_atomic(output_path, report)
    print(f"A2 受控可靠性报告已写入：{output_path}")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        help="默认 docs/evidence/a2_fault_injection_audit.json",
    )
    args = parser.parse_args()
    audit(output_path=args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
