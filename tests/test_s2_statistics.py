"""S2 统计模块离线测试，包括旧报告数值复算和不完整数据拒绝规则。"""

import math
from pathlib import Path
import sys

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from s2_statistics import (
    IncompleteExperimentError,
    analyze_requests,
    paired_analysis,
    scores_from_requests,
)

LEGACY_SCORES = {
    "nvidia_fde": {"A": [62, 42, 42], "B": [62, 62, 55]},
    "huawei_agent": {"A": [78, 78, 72], "B": [78, 72, 78]},
    "siemens_scientist": {"A": [82, 72, 72], "B": [72, 78, 72]},
    "transsion_fde": {"A": [62, 72, 72], "B": [78, 72, 78]},
    "nvidia_code_agent": {"A": [68, 72, 72], "B": [72, 82, 68]},
    "sany_agent": {"A": [85, 78, 85], "B": [78, 78, 78]},
    "insta360_expert": {"A": [25, 35, 35], "B": [25, 62, 45]},
}


def test_legacy_markdown_scores_reproduce_paired_statistics():
    result = paired_analysis(LEGACY_SCORES)

    assert result["n_jd"] == 7
    assert result["mean_diff_b_minus_a"] == pytest.approx(4.0)
    assert result["t_statistic"] == pytest.approx(1.6409714126711397)
    assert result["p_value"] == pytest.approx(0.1519126205237586)
    assert result["ci_95"] == pytest.approx([-1.9645447379535645, 9.964544737953561])
    assert result["cohens_dz_signed"] == pytest.approx(0.6202288952134546)
    assert result["is_significant"] is False
    assert result["equivalence_assessed"] is False
    assert result["conclusion"] == "difference_not_detected_in_this_sample"


def test_effect_size_keeps_direction_instead_of_absolute_value():
    scores = {
        "jd1": {"A": [80, 80, 80], "B": [60, 60, 60]},
        "jd2": {"A": [70, 70, 70], "B": [60, 65, 55]},
    }
    result = paired_analysis(scores)

    assert result["mean_diff_b_minus_a"] < 0
    assert result["cohens_dz_signed"] < 0


@pytest.mark.parametrize("score", [True, -1, 101, float("nan"), float("inf"), "80"])
def test_invalid_match_rate_is_rejected(score):
    scores = {
        "jd1": {"A": [score, 50, 50], "B": [50, 50, 50]},
        "jd2": {"A": [40, 40, 40], "B": [50, 60, 70]},
    }
    with pytest.raises(ValueError):
        paired_analysis(scores)


def test_missing_variant_or_repetition_is_not_imputed():
    scores = {
        "jd1": {"A": [50, 50, 50], "B": [60, 60]},
        "jd2": {"A": [40, 40, 40], "B": [50, 60, 70]},
    }
    with pytest.raises(IncompleteExperimentError):
        paired_analysis(scores)


def test_zero_variance_differences_do_not_emit_nan_statistics():
    scores = {
        "jd1": {"A": [50, 50, 50], "B": [60, 60, 60]},
        "jd2": {"A": [40, 40, 40], "B": [50, 50, 50]},
    }
    with pytest.raises(ValueError, match="完全相同"):
        paired_analysis(scores)


def experiment_config():
    return {
        "jd_files": ["evaluation/s2_jds/jd1.txt", "evaluation/s2_jds/jd2.txt"],
        "repetitions_per_variant": 1,
        "analysis": {"confidence_level": 0.95},
    }


def valid_requests():
    return [
        {"jd_id": "jd1", "variant": "A", "repetition": 0, "status": "success", "match_rate": 50},
        {"jd_id": "jd1", "variant": "B", "repetition": 0, "status": "success", "match_rate": 60},
        {"jd_id": "jd2", "variant": "A", "repetition": 0, "status": "success", "match_rate": 40},
        {"jd_id": "jd2", "variant": "B", "repetition": 0, "status": "success", "match_rate": 70},
    ]


def test_failed_request_is_not_converted_to_zero_and_blocks_analysis():
    requests = valid_requests()
    requests[0] = {
        **requests[0],
        "status": "api_error",
        "match_rate": None,
        "error_type": "RateLimitError",
    }

    with pytest.raises(IncompleteExperimentError, match="失败或非法"):
        analyze_requests(requests, experiment_config())


def test_duplicate_or_missing_scheduled_request_is_rejected():
    duplicate = valid_requests() + [valid_requests()[0]]
    with pytest.raises(ValueError, match="重复键"):
        scores_from_requests(duplicate, experiment_config())

    with pytest.raises(IncompleteExperimentError, match="缺少 1 条"):
        scores_from_requests(valid_requests()[:-1], experiment_config())


def test_unplanned_request_is_rejected():
    requests = valid_requests()
    requests[0]["jd_id"] = "unknown"
    with pytest.raises(ValueError, match="计划外键"):
        scores_from_requests(requests, experiment_config())


def test_complete_requests_produce_finite_statistics():
    result = analyze_requests(valid_requests(), experiment_config())
    assert result["n_jd"] == 2
    assert math.isfinite(result["p_value"])
