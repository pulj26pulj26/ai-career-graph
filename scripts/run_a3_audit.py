"""生成 A3 双 Agent 成功/失败证据；只在全部行为断言通过后写日志。"""

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess

from multi_agent_protocol import (
    AgentMessage,
    CriticAgent,
    MultiAgentCollaboration,
    ParserAgent,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SOURCE_FILES = [
    "scripts/multi_agent_protocol.py",
    "scripts/run_a3_audit.py",
    "tests/test_a3_collaboration.py",
    "tests/test_a3_conflict.py",
    "docs/a3-multi-agent-protocol.md",
]
EXPECTED_STATUSES = {
    "direct_success": "success",
    "conflict_resolved": "success",
    "conflict_unresolved": "human_review",
}
EXPECTED_ACTIONS = {
    "direct_success": ["review_skills", "accept"],
    "conflict_resolved": [
        "review_skills",
        "request_reparse",
        "review_skills",
        "accept",
    ],
    "conflict_unresolved": [
        "review_skills",
        "request_reparse",
        "review_skills",
        "request_reparse",
        "human_review",
    ],
}
ASSERTION_DESCRIPTIONS = [
    "三个受控场景的状态与预期完全一致",
    "直接成功场景不发生重解析",
    "冲突恢复场景恰好重解析一次，并由 CriticAgent 接受",
    "未解决冲突恰好重解析一次，最终转人工复核而非成功",
    "每条消息均可重新通过 Schema 校验",
    "同一 Trace 内消息 ID 唯一，Trace ID 保持一致",
    "所有消息时间均带时区，且不使用旧写死时间戳",
]


def _run_scenario(jd_id, raw_text, required_skills, supplemental_text=""):
    parser = ParserAgent()
    critic = CriticAgent(required_skills=required_skills)
    collaboration = MultiAgentCollaboration(parser, critic, max_reparse=1)
    return collaboration.run(
        jd_id=jd_id,
        raw_text=raw_text,
        supplemental_text=supplemental_text,
    ).to_dict()


def run_controlled_scenarios():
    """每次使用独立 Agent 实例，避免跨场景复用 Trace 或审查状态。"""
    results = {
        "direct_success": _run_scenario(
            jd_id="controlled-direct-success",
            raw_text="岗位要求：熟悉 Python 与 Ontology。",
            required_skills=["Python", "Ontology"],
        ),
        "conflict_resolved": _run_scenario(
            jd_id="controlled-conflict-resolved",
            raw_text="岗位要求：熟悉 Python 和 Agent 开发。",
            supplemental_text="补充材料：候选人具备 Foundry 使用经验。",
            required_skills=["Python", "Agent", "Foundry"],
        ),
        "conflict_unresolved": _run_scenario(
            jd_id="controlled-conflict-unresolved",
            raw_text="岗位要求：熟悉 Python。",
            supplemental_text="补充材料：具备 Agent 开发经验。",
            required_skills=["Python", "Agent", "Foundry"],
        ),
    }
    verify_controlled_results(results)
    return results


def verify_controlled_results(results):
    """任何行为漂移都会抛出 AssertionError，审计脚本不得写出 PASS 日志。"""
    if set(results) != set(EXPECTED_STATUSES):
        raise AssertionError("A3 受控场景集合不完整。")

    for name, expected_status in EXPECTED_STATUSES.items():
        actual = results[name]["status"]
        if actual != expected_status:
            raise AssertionError(f"{name}：预期 {expected_status}，实际 {actual}")
        actions = [message["action"] for message in results[name]["messages"]]
        if actions != EXPECTED_ACTIONS[name]:
            raise AssertionError(f"{name} 消息序列漂移：{actions}")
        if results[name]["message_count"] != len(actions):
            raise AssertionError(f"{name} message_count 与消息链长度不一致。")

        trace_ids = {message["trace_id"] for message in results[name]["messages"]}
        if trace_ids != {results[name]["trace_id"]}:
            raise AssertionError(f"{name} 存在跨 Trace 消息。")
        message_ids = [message["message_id"] for message in results[name]["messages"]]
        if len(message_ids) != len(set(message_ids)):
            raise AssertionError(f"{name} 出现重复 message_id。")
        for message in results[name]["messages"]:
            AgentMessage.from_dict(message)
            if message["timestamp_utc"] == "123456789":
                raise AssertionError("仍使用旧写死时间戳。")

    if results["direct_success"]["reparse_count"] != 0:
        raise AssertionError("直接成功场景不应重解析。")
    if results["conflict_resolved"]["reparse_count"] != 1:
        raise AssertionError("冲突恢复场景必须恰好重解析一次。")
    if "Foundry" not in results["conflict_resolved"]["validated_skills"]:
        raise AssertionError("冲突恢复后缺少 Foundry，不得接受。")
    unresolved = results["conflict_unresolved"]
    if unresolved["reparse_count"] != 1 or unresolved["missing_skills"] != ["Foundry"]:
        raise AssertionError("未解决冲突的重解析次数或缺失技能不正确。")
    if unresolved["validated_skills"]:
        raise AssertionError("转人工复核的场景不得写入已验证技能。")
    return True


def _git(project_root, *args):
    return subprocess.run(
        ["git", "-C", str(project_root), *args],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def source_metadata(project_root, source_files=SOURCE_FILES, require_commit=True):
    """正式证据必须绑定已提交且无未提交修改的 A3 源文件。"""
    project_root = Path(project_root)
    try:
        commit = _git(project_root, "rev-parse", "HEAD")
    except (OSError, subprocess.CalledProcessError) as exc:
        if require_commit:
            raise RuntimeError("正式 A3 证据必须在代码提交后生成。") from exc
        commit = "unknown"

    if require_commit:
        for relative_path in source_files:
            try:
                _git(project_root, "ls-files", "--error-unmatch", "--", relative_path)
                _git(project_root, "diff", "--quiet", "--", relative_path)
                _git(project_root, "diff", "--cached", "--quiet", "--", relative_path)
            except subprocess.CalledProcessError as exc:
                raise RuntimeError(
                    f"A3 来源文件未提交或仍有修改：{relative_path}"
                ) from exc

    hashes = {}
    for relative_path in source_files:
        path = project_root / relative_path
        if not path.is_file():
            raise FileNotFoundError(f"A3 来源文件不存在：{relative_path}")
        hashes[relative_path] = hashlib.sha256(path.read_bytes()).hexdigest()

    return {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_commit": commit,
        "source_sha256": hashes,
        "evidence_scope": "offline_deterministic_two_agent_protocol",
        "external_api_calls": 0,
        "model_quality_evaluated": False,
        "production_availability_evaluated": False,
        "parser_implementation": "controlled_casefold_keyword_extraction_not_rag",
    }


def write_text_atomic(path, content):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(content, encoding="utf-8")
    os.replace(temporary, path)


def render_log(report, scenario_names, title):
    payload = {
        "title": title,
        "schema_version": report["schema_version"],
        "generated_at_utc": report["generated_at_utc"],
        "source_commit": report["source_commit"],
        "source_sha256": report["source_sha256"],
        "evidence_scope": report["evidence_scope"],
        "external_api_calls": report["external_api_calls"],
        "model_quality_evaluated": report["model_quality_evaluated"],
        "production_availability_evaluated": report["production_availability_evaluated"],
        "parser_implementation": report["parser_implementation"],
        "scenario_order": list(scenario_names),
        "scenarios": {name: report["scenarios"][name] for name in scenario_names},
        "assertions": [
            {"description": description, "status": "PASS"}
            for description in ASSERTION_DESCRIPTIONS
        ],
        "all_assertions_passed": report["all_assertions_passed"],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


def audit(
    project_root=PROJECT_ROOT,
    output_dir=None,
    source_root=PROJECT_ROOT,
    require_commit=True,
):
    """正式运行使用 require_commit=True；测试临时目录可显式关闭 Git 检查。"""
    project_root = Path(project_root)
    source_root = Path(source_root)
    results = run_controlled_scenarios()
    verify_controlled_results(results)
    metadata = source_metadata(
        source_root, source_files=SOURCE_FILES, require_commit=require_commit
    )
    report = {
        "schema_version": "a3-controlled-collaboration-v1",
        **metadata,
        "scenario_order": list(EXPECTED_STATUSES),
        "expected_statuses": EXPECTED_STATUSES,
        "expected_actions": EXPECTED_ACTIONS,
        "status_counts": dict(
            sorted(Counter(item["status"] for item in results.values()).items())
        ),
        "assertions": ASSERTION_DESCRIPTIONS,
        "all_assertions_passed": True,
        "scenarios": results,
    }

    if output_dir is None:
        output_dir = project_root / "docs" / "evidence"
    else:
        output_dir = Path(output_dir)
        if not output_dir.is_absolute():
            output_dir = project_root / output_dir

    success_path = output_dir / "a3_collab_log.txt"
    failure_path = output_dir / "a3_collab_fail_log.txt"
    write_text_atomic(
        success_path,
        render_log(
            report,
            ["direct_success", "conflict_resolved"],
            "A3 双 Agent 协作成功与冲突恢复记录",
        ),
    )
    write_text_atomic(
        failure_path,
        render_log(
            report,
            ["conflict_unresolved"],
            "A3 双 Agent 未解决冲突与人工复核记录",
        ),
    )
    print(f"A3 成功/冲突恢复日志：{success_path}")
    print(f"A3 未解决冲突日志：{failure_path}")
    print(f"场景状态：{json.dumps(report['status_counts'], ensure_ascii=False)}")
    print("全部 A3 行为断言：PASS")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        help="默认 docs/evidence；正式证据生成前必须先提交 A3 代码与文档",
    )
    args = parser.parse_args()
    audit(output_dir=args.output_dir, require_commit=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
