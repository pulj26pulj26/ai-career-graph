"""S2 配对统计：独立单位是 JD，重复调用只是 JD 内重复测量。"""

import math
import statistics
from collections import defaultdict
from pathlib import Path

from scipy import stats


class IncompleteExperimentError(ValueError):
    """请求或评分不完整时，禁止输出推断统计结论。"""


def _validate_score(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("match_rate 必须是数值。")
    if not math.isfinite(value) or not 0 <= value <= 100:
        raise ValueError("match_rate 必须是 0—100 的有限数值。")
    return float(value)


def paired_analysis(scores_by_jd, repetitions=3, confidence_level=0.95):
    """输入 {jd: {'A': [...], 'B': [...]}}，不补足或删除失败样本。"""
    if not 0 < confidence_level < 1:
        raise ValueError("confidence_level 必须在 0 和 1 之间。")
    if isinstance(repetitions, bool) or not isinstance(repetitions, int) or repetitions < 1:
        raise ValueError("repetitions 必须是正整数。")
    if len(scores_by_jd) < 2:
        raise ValueError("配对检验至少需要两份独立 JD。")

    per_jd = []
    differences = []
    means_a = []
    means_b = []
    for jd_id in sorted(scores_by_jd):
        variants = scores_by_jd[jd_id]
        if set(variants) != {"A", "B"}:
            raise IncompleteExperimentError(f"{jd_id} 必须同时包含 A、B。")
        if len(variants["A"]) != repetitions or len(variants["B"]) != repetitions:
            raise IncompleteExperimentError(
                f"{jd_id} 的每个变体必须恰好有 {repetitions} 次有效评分。"
            )
        scores_a = [_validate_score(value) for value in variants["A"]]
        scores_b = [_validate_score(value) for value in variants["B"]]
        mean_a = statistics.mean(scores_a)
        mean_b = statistics.mean(scores_b)
        difference = mean_b - mean_a
        means_a.append(mean_a)
        means_b.append(mean_b)
        differences.append(difference)
        per_jd.append({
            "jd_id": jd_id,
            "scores_a": scores_a,
            "scores_b": scores_b,
            "mean_a": mean_a,
            "mean_b": mean_b,
            "difference_b_minus_a": difference,
        })

    if statistics.stdev(differences) == 0:
        raise ValueError("所有 JD 的配对差值完全相同，无法计算配对 t 检验。")

    n_jd = len(differences)
    mean_difference = statistics.mean(differences)
    t_statistic, p_value = stats.ttest_rel(means_b, means_a)
    interval = stats.t.interval(
        confidence_level,
        n_jd - 1,
        loc=mean_difference,
        scale=stats.sem(differences),
    )
    effect_size = mean_difference / statistics.stdev(differences)
    values = [t_statistic, p_value, interval[0], interval[1], effect_size]
    if not all(math.isfinite(float(value)) for value in values):
        raise ValueError("统计结果包含非有限数值。")

    is_significant = bool(p_value < 0.05)
    return {
        "method": "two_sided_paired_t_test_on_jd_level_means",
        "independent_unit": "jd",
        "n_jd": n_jd,
        "repetitions_per_variant": repetitions,
        "mean_a": statistics.mean(means_a),
        "mean_b": statistics.mean(means_b),
        "mean_diff_b_minus_a": mean_difference,
        "t_statistic": float(t_statistic),
        "p_value": float(p_value),
        "confidence_level": confidence_level,
        "ci_95": [float(interval[0]), float(interval[1])],
        "cohens_dz_signed": effect_size,
        "is_significant": is_significant,
        "conclusion": (
            "difference_detected_in_this_sample"
            if is_significant
            else "difference_not_detected_in_this_sample"
        ),
        "equivalence_assessed": False,
        "interpretation_guardrail": (
            "显著性结果只适用于当前 JD 样本和模型自评分；"
            "不显著不代表等效，显著也不证明生产质量提升。"
        ),
        "per_jd": per_jd,
    }


def scores_from_requests(requests, config):
    """只接受完整、唯一且成功的计划请求；失败不会被换算成 0 分。"""
    expected_jds = [Path(path).stem for path in config["jd_files"]]
    repetitions = config["repetitions_per_variant"]
    expected = {
        (jd_id, variant, repetition)
        for jd_id in expected_jds
        for variant in ("A", "B")
        for repetition in range(repetitions)
    }
    actual = set()
    scores = defaultdict(lambda: {"A": {}, "B": {}})
    failures = []

    for request in requests:
        key = (request.get("jd_id"), request.get("variant"), request.get("repetition"))
        if key not in expected:
            raise ValueError(f"请求包含计划外键：{key}")
        if key in actual:
            raise ValueError(f"请求包含重复键：{key}")
        actual.add(key)
        if request.get("status") != "success":
            failures.append({
                "key": key,
                "status": request.get("status"),
                "error_type": request.get("error_type"),
            })
            continue
        scores[key[0]][key[1]][key[2]] = request.get("match_rate")

    if actual != expected:
        missing = sorted(expected - actual)
        raise IncompleteExperimentError(f"缺少 {len(missing)} 条计划请求。")
    if failures:
        raise IncompleteExperimentError(
            f"存在 {len(failures)} 条失败或非法响应，禁止输出推断统计。"
        )

    complete_scores = {}
    for jd_id in expected_jds:
        complete_scores[jd_id] = {}
        for variant in ("A", "B"):
            indexed = scores[jd_id][variant]
            if set(indexed) != set(range(repetitions)):
                raise IncompleteExperimentError(f"{jd_id}/{variant} 重复测量不完整。")
            complete_scores[jd_id][variant] = [
                indexed[index] for index in range(repetitions)
            ]
    return complete_scores


def analyze_requests(requests, config):
    scores = scores_from_requests(requests, config)
    return paired_analysis(
        scores,
        repetitions=config["repetitions_per_variant"],
        confidence_level=config["analysis"]["confidence_level"],
    )
