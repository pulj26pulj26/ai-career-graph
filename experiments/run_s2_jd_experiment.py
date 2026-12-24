"""S2 真实 DeepSeek 配对实验。默认只显示计划；只有 --execute 才调用 API。"""

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import time

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from s2_statistics import IncompleteExperimentError, analyze_requests

CONFIG_PATH = Path("evaluation/s2_experiment_config.json")
RAW_OUTPUT = Path("docs/evidence/s2_experiment_raw.json")
FINAL_REPORT = Path("docs/evidence/s2_final_report.md")
SYSTEM_PROMPT = "你只输出符合用户要求的 JSON 对象。"
SOURCE_FILES = [
    "experiments/run_s2_jd_experiment.py",
    "scripts/s2_statistics.py",
    "evaluation/s2_experiment_config.json",
    "tests/test_s2_experiment.py",
    "tests/test_s2_statistics.py",
    "docs/s2_jd_experiment_design.md",
    "requirements.txt",
    "evaluation/s2_jds/nvidia_fde.txt",
    "evaluation/s2_jds/huawei_agent.txt",
    "evaluation/s2_jds/siemens_scientist.txt",
    "evaluation/s2_jds/transsion_fde.txt",
    "evaluation/s2_jds/nvidia_code_agent.txt",
    "evaluation/s2_jds/sany_agent.txt",
    "evaluation/s2_jds/insta360_expert.txt",
]


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def sha256_bytes(content):
    return hashlib.sha256(content).hexdigest()


def write_text_atomic(path, content):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(content, encoding="utf-8")
    os.replace(temporary, path)


def write_json_atomic(path, value):
    write_text_atomic(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def load_config(project_root=PROJECT_ROOT):
    return json.loads((Path(project_root) / CONFIG_PATH).read_text(encoding="utf-8"))


def build_schedule(config):
    """每个 JD 的每次重复独立打乱顺序；计划本身可完全离线复现。"""
    rng = random.Random(config["randomization"]["seed"])
    repetitions = config["repetitions_per_variant"]
    schedule = []
    for jd_path in config["jd_files"]:
        for repetition in range(repetitions):
            order = ["A", "B"]
            rng.shuffle(order)
            for order_index, variant in enumerate(order):
                schedule.append({
                    "execution_index": len(schedule),
                    "jd_id": Path(jd_path).stem,
                    "jd_path": jd_path,
                    "variant": variant,
                    "repetition": repetition,
                    "order_index": order_index,
                })
    return schedule


def build_prompt(variant, config, jd_text):
    capabilities = "、".join(config["graph_capabilities"])
    contract = '只输出 {"match_rate": 0到100的整数, "gap": ["缺失能力"]}，不要输出其他文字。'
    if variant == "A":
        return (
            f"现有图谱能力：{capabilities}\n\n目标岗位 JD：\n{jd_text}\n\n"
            f"根据文本给出模型自评匹配分。{contract}"
        )
    if variant == "B":
        return (
            "你是一名顶级猎头与 AI 架构师。请严格逐项核对现有能力与岗位要求，"
            "避免遗漏或夸大，并在形成判断后给出结构化结果。\n\n"
            f"现有图谱能力：{capabilities}\n\n目标岗位 JD：\n{jd_text}\n\n"
            f"根据文本给出模型自评匹配分。{contract}"
        )
    raise ValueError(f"未知变体：{variant}")


def parse_response(content):
    """只接受直接 JSON 或完整 Markdown JSON 代码块，不用正则截取半个对象。"""
    if not isinstance(content, str) or not content.strip():
        raise ValueError("空响应")
    text = content.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if len(lines) < 3 or lines[-1].strip() != "```":
            raise ValueError("Markdown 代码块不完整")
        if lines[0].strip().lower() not in ("```json", "```"):
            raise ValueError("不是 JSON 代码块")
        text = "\n".join(lines[1:-1]).strip()
    value = json.loads(text)
    if not isinstance(value, dict) or set(value) != {"match_rate", "gap"}:
        raise ValueError("响应必须且只能包含 match_rate 和 gap")
    score = value["match_rate"]
    if isinstance(score, bool) or not isinstance(score, int) or not 0 <= score <= 100:
        raise ValueError("match_rate 必须是 0—100 的整数")
    gap = value["gap"]
    if not isinstance(gap, list) or any(
        not isinstance(item, str) or not item.strip() for item in gap
    ):
        raise ValueError("gap 必须是字符串数组")
    return score, gap


class DeepSeekJudgeClient:
    """单次调用的真实客户端；SDK 内重试为 0，实验失败不会被隐式重试。"""

    def __init__(self, config):
        from openai import OpenAI

        model_config = config["model"]
        api_key = os.getenv(model_config["api_key_env"])
        if not api_key:
            raise RuntimeError(f"未设置 {model_config['api_key_env']}")
        self.model = os.getenv(
            model_config["model_env"], model_config["default_model"]
        )
        self.temperature = model_config["temperature"]
        self.max_tokens = model_config["max_tokens"]
        self.client = OpenAI(
            api_key=api_key,
            base_url=os.getenv(
                model_config["base_url_env"], model_config["default_base_url"]
            ),
            timeout=model_config["timeout_seconds"],
            max_retries=model_config["sdk_internal_retries"],
        )

    def chat(self, prompt):
        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            temperature=self.temperature,
            max_tokens=self.max_tokens,
        )
        usage = response.usage
        return {
            "text": response.choices[0].message.content or "",
            "finish_reason": response.choices[0].finish_reason,
            "response_id": response.id,
            "response_model": response.model,
            "usage": {
                "prompt_tokens": getattr(usage, "prompt_tokens", None),
                "completion_tokens": getattr(usage, "completion_tokens", None),
                "total_tokens": getattr(usage, "total_tokens", None),
            },
        }


def _git(project_root, *args):
    return subprocess.run(
        ["git", "-C", str(project_root), *args],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def source_metadata(source_root, require_commit=True):
    source_root = Path(source_root)
    try:
        commit = _git(source_root, "rev-parse", "HEAD")
    except (OSError, subprocess.CalledProcessError) as exc:
        if require_commit:
            raise RuntimeError("正式 S2 实验必须在代码提交后执行。") from exc
        commit = "unknown"

    if require_commit:
        for relative_path in SOURCE_FILES:
            try:
                _git(source_root, "ls-files", "--error-unmatch", "--", relative_path)
                _git(source_root, "diff", "--quiet", "--", relative_path)
                _git(source_root, "diff", "--cached", "--quiet", "--", relative_path)
            except subprocess.CalledProcessError as exc:
                raise RuntimeError(f"S2 来源文件未提交或仍有修改：{relative_path}") from exc

    hashes = {}
    for relative_path in SOURCE_FILES:
        path = source_root / relative_path
        if not path.is_file():
            raise FileNotFoundError(f"S2 来源文件不存在：{relative_path}")
        hashes[relative_path] = sha256_bytes(path.read_bytes())
    return {
        "source_commit": commit,
        "source_sha256": hashes,
        "experiment_started_at_utc": utc_now(),
        "evidence_scope": "real_deepseek_calls_with_recorded_raw_responses",
        "equivalence_assessed": False,
        "production_quality_evaluated": False,
    }


def dataset_hashes(project_root, config):
    hashes = {}
    for relative_path in config["jd_files"]:
        path = Path(project_root) / relative_path
        if not path.is_file():
            raise FileNotFoundError(f"JD 文件缺失：{relative_path}；不会跳过或缩减样本。")
        hashes[relative_path] = sha256_bytes(path.read_bytes())
    return hashes


def _execute_one(client, config, item, jd_text):
    prompt = build_prompt(item["variant"], config, jd_text)
    record = {
        **item,
        "prompt": prompt,
        "prompt_sha256": sha256_bytes(prompt.encode("utf-8")),
        "started_at_utc": utc_now(),
        "status": "running",
        "match_rate": None,
        "gap": None,
    }
    started = time.perf_counter()
    try:
        response = client.chat(prompt)
    except Exception as exc:
        record.update({
            "status": "api_error",
            "error_type": type(exc).__name__,
            "http_status": getattr(exc, "status_code", None),
            "error_summary": "API 调用失败；未保存请求头、凭据或异常全文。",
        })
    else:
        record.update({
            "raw_response": response["text"],
            "finish_reason": response.get("finish_reason"),
            "response_id": response.get("response_id"),
            "response_model": response.get("response_model"),
            "usage": response.get("usage"),
        })
        try:
            score, gap = parse_response(response["text"])
        except (ValueError, json.JSONDecodeError) as exc:
            record.update({
                "status": "invalid_response",
                "error_type": type(exc).__name__,
                "error_summary": str(exc),
            })
        else:
            record.update({
                "status": "success",
                "match_rate": score,
                "gap": gap,
            })
    record["ended_at_utc"] = utc_now()
    record["latency_ms"] = round((time.perf_counter() - started) * 1000, 3)
    return record


def render_final_report(report, raw_sha256):
    lines = [
        "# S2 Prompt 配对实验报告",
        "",
        f"- 实验 ID：`{report['config']['experiment_id']}`",
        f"- 来源提交：`{report['source_commit']}`",
        f"- 原始报告 SHA256：`{raw_sha256}`",
        f"- 状态：**{report['experiment_status']}**",
        f"- 计划请求：{len(report['schedule'])}；成功：{report['status_counts'].get('success', 0)}",
        "- 主指标是模型自评 `match_rate`，不是人工标注准确率或简历通过率。",
        "- 独立单位为 JD；不显著不代表等效，本实验未执行等效性检验。",
        "",
        "## 请求状态",
        "",
        "```json",
        json.dumps(report["status_counts"], ensure_ascii=False, indent=2),
        "```",
        "",
    ]
    if report["experiment_status"] != "complete":
        lines += [
            "## 不输出推断统计",
            "",
            report.get("analysis_error", "实验未完成。"),
            "",
            "失败和非法响应保留在原始 JSON 中，不按 0 分处理，不输出 p 值或置信区间。",
        ]
    else:
        result = report["statistical_test"]
        lines += [
            "## 配对统计结果",
            "",
            f"- 独立 JD 数：{result['n_jd']}",
            f"- A 组 JD 均值的总平均：{result['mean_a']:.4f}",
            f"- B 组 JD 均值的总平均：{result['mean_b']:.4f}",
            f"- 均值差 B−A：{result['mean_diff_b_minus_a']:.4f}",
            f"- t：{result['t_statistic']:.6f}",
            f"- p：{result['p_value']:.8f}",
            f"- 95% CI：[{result['ci_95'][0]:.4f}, {result['ci_95'][1]:.4f}]",
            f"- 有符号 Cohen's dz：{result['cohens_dz_signed']:.6f}",
            f"- 结论标签：`{result['conclusion']}`",
            "",
            "该结论只描述当前 7 份 JD 的模型自评分差异，不证明生产质量、因果效应或两组等效。",
        ]
    lines += [
        "",
        "## 复核入口",
        "",
        "```bash",
        "python experiments/run_s2_jd_experiment.py --verify docs/evidence/s2_experiment_raw.json",
        "```",
        "",
        "离线复核会核对计划、Prompt 哈希、文件哈希并重新计算统计；不会重新调用 API。",
    ]
    return "\n".join(lines) + "\n"


def run_experiment(
    client,
    project_root=PROJECT_ROOT,
    source_root=PROJECT_ROOT,
    output_path=RAW_OUTPUT,
    final_report_path=FINAL_REPORT,
    require_commit=True,
):
    project_root = Path(project_root)
    config = load_config(project_root)
    schedule = build_schedule(config)
    hashes = dataset_hashes(project_root, config)
    metadata = source_metadata(source_root, require_commit=require_commit)
    output_path = Path(output_path)
    if not output_path.is_absolute():
        output_path = project_root / output_path
    final_report_path = Path(final_report_path)
    if not final_report_path.is_absolute():
        final_report_path = project_root / final_report_path

    report = {
        "schema_version": "s2-real-paired-experiment-v2",
        **metadata,
        "config": config,
        "dataset_sha256": hashes,
        "schedule": schedule,
        "experiment_status": "running",
        "status_counts": {},
        "requests": [],
        "statistical_test": None,
    }
    write_json_atomic(output_path, report)

    consecutive_api_errors = 0
    for item in schedule:
        jd_text = (project_root / item["jd_path"]).read_text(encoding="utf-8")
        record = _execute_one(client, config, item, jd_text)
        report["requests"].append(record)
        report["status_counts"] = dict(sorted(Counter(
            request["status"] for request in report["requests"]
        ).items()))
        write_json_atomic(output_path, report)
        print(
            f"[{len(report['requests'])}/{len(schedule)}] "
            f"{item['jd_id']} {item['variant']} 第{item['repetition'] + 1}次：{record['status']}"
        )
        if record["status"] == "api_error":
            consecutive_api_errors += 1
        else:
            consecutive_api_errors = 0
        if consecutive_api_errors >= config["model"]["max_consecutive_api_errors"]:
            print("连续 API 失败达到上限，停止后续请求；当前实验将标记为 incomplete。")
            break

    report["experiment_finished_at_utc"] = utc_now()
    try:
        report["statistical_test"] = analyze_requests(report["requests"], config)
    except IncompleteExperimentError as exc:
        report["experiment_status"] = "incomplete"
        report["analysis_error"] = str(exc)
    else:
        report["experiment_status"] = "complete"
    write_json_atomic(output_path, report)
    raw_hash = sha256_bytes(output_path.read_bytes())
    write_text_atomic(final_report_path, render_final_report(report, raw_hash))
    print(f"S2 原始记录：{output_path}")
    print(f"S2 报告：{final_report_path}")
    print(f"实验状态：{report['experiment_status']}")
    return report


def verify_report(path, project_root=PROJECT_ROOT):
    path = Path(path)
    if not path.is_absolute():
        path = Path(project_root) / path
    report = json.loads(path.read_text(encoding="utf-8"))
    config = report["config"]
    if report["experiment_status"] != "complete":
        raise ValueError("不完整实验不能通过完整证据核验。")
    if report["schedule"] != build_schedule(config):
        raise AssertionError("实际计划与固定种子重建的计划不一致。")
    if dataset_hashes(project_root, config) != report["dataset_sha256"]:
        raise AssertionError("JD 文件哈希发生变化。")
    for relative_path, expected in report["source_sha256"].items():
        actual = sha256_bytes((Path(project_root) / relative_path).read_bytes())
        if actual != expected:
            raise AssertionError(f"来源文件哈希变化：{relative_path}")
    for request in report["requests"]:
        actual = sha256_bytes(request["prompt"].encode("utf-8"))
        if actual != request["prompt_sha256"]:
            raise AssertionError("Prompt 哈希不匹配。")
    recomputed = analyze_requests(report["requests"], config)
    if recomputed != report["statistical_test"]:
        raise AssertionError("统计结果无法由原始请求记录复算。")
    print(f"S2 离线复核通过：{path}")
    print(f"完整请求：{len(report['requests'])}；独立 JD：{recomputed['n_jd']}")
    return recomputed


def print_plan(project_root=PROJECT_ROOT):
    config = load_config(project_root)
    schedule = build_schedule(config)
    hashes = dataset_hashes(project_root, config)
    print(json.dumps({
        "experiment_id": config["experiment_id"],
        "planned_requests": len(schedule),
        "independent_jd_count": len(config["jd_files"]),
        "seed": config["randomization"]["seed"],
        "dataset_sha256": hashes,
        "schedule": schedule,
        "api_called": False,
    }, ensure_ascii=False, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true", help="明确授权真实 DeepSeek API 调用")
    parser.add_argument("--verify", help="离线复核已保存的原始 JSON，不调用 API")
    parser.add_argument("--output", default=str(RAW_OUTPUT))
    parser.add_argument("--report", default=str(FINAL_REPORT))
    args = parser.parse_args()

    if args.execute and args.verify:
        parser.error("--execute 与 --verify 不能同时使用")
    if args.verify:
        verify_report(args.verify)
        return 0
    if not args.execute:
        print_plan()
        return 0

    load_dotenv(dotenv_path=PROJECT_ROOT / ".env")
    config = load_config(PROJECT_ROOT)
    client = DeepSeekJudgeClient(config)
    report = run_experiment(client, require_commit=True)
    return 0 if report["experiment_status"] == "complete" else 2


if __name__ == "__main__":
    raise SystemExit(main())
