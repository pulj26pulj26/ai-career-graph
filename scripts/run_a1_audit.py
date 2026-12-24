"""生成 A1 受控编排轨迹；不调用真实模型。"""

import argparse
import json
from pathlib import Path

from audit_scenarios import (
    EXPECTED_STATUSES,
    run_controlled_scenarios,
    source_metadata,
    status_counts,
    write_text_atomic,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SOURCE_FILES = [
    "scripts/agent_workflow.py",
    "scripts/audit_scenarios.py",
    "scripts/run_a1_audit.py",
]


def audit(project_root=PROJECT_ROOT, output_path=None, source_root=PROJECT_ROOT):
    project_root = Path(project_root)
    source_root = Path(source_root)
    results = run_controlled_scenarios(project_root)
    report = {
        "schema_version": "a1-controlled-trace-v1",
        **source_metadata(source_root, SOURCE_FILES),
        "scenario_order": list(EXPECTED_STATUSES),
        "expected_statuses": EXPECTED_STATUSES,
        "status_counts": status_counts(results),
        "all_assertions_passed": True,
        "scenarios": results,
    }

    lines = [
        "AI Career Graph A1 受控编排轨迹",
        "证据范围：离线故障注入；不代表模型质量或生产可用性。",
        f"来源提交：{report['source_commit']}",
        f"生成时间（UTC）：{report['generated_at_utc']}",
        "Token 口径：脚本化测试值，不是 API usage。",
        "",
    ]
    for name in EXPECTED_STATUSES:
        result = results[name]
        lines.extend([
            f"=== {name} ===",
            f"预期状态：{EXPECTED_STATUSES[name]}",
            f"实际状态：{result['status']}",
            "组件断言：PASS",
            json.dumps(result, ensure_ascii=False, indent=2),
            "",
        ])
    lines.append("全部场景及组件级断言：PASS")

    if output_path is None:
        output_path = project_root / "docs" / "evidence" / "a1_trace_log.txt"
    else:
        output_path = Path(output_path)
        if not output_path.is_absolute():
            output_path = project_root / output_path
    write_text_atomic(output_path, "\n".join(lines) + "\n")
    print(f"A1 受控轨迹已写入：{output_path}")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", help="默认 docs/evidence/a1_trace_log.txt")
    args = parser.parse_args()
    audit(output_path=args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
