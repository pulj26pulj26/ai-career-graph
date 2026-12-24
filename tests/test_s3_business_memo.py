"""S3 备忘录必须与 S2 原始记录一致；只读测试，不调用 API。"""

import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
MEMO = (PROJECT_ROOT / "docs/s3_business_memo.md").read_text(encoding="utf-8")
RAW = json.loads(
    (PROJECT_ROOT / "docs/evidence/s2_experiment_raw.json").read_text(encoding="utf-8")
)


def normalized_memo():
    return MEMO.replace("−", "-")


def test_statistics_match_s2_raw_report_and_do_not_claim_equivalence():
    result = RAW["statistical_test"]
    memo = normalized_memo()

    assert f"{result['mean_diff_b_minus_a']:.6f}" in memo
    assert f"{result['p_value']:.10f}" in memo
    assert f"{result['ci_95'][0]:.6f}" in memo
    assert f"{result['ci_95'][1]:.6f}" in memo
    assert f"{result['cohens_dz_signed']:.6f}" in memo
    assert result["equivalence_assessed"] is False
    assert "未执行" in MEMO
    assert "不代表等效" in MEMO or "不构成等效证明" in MEMO


def test_group_usage_and_token_reduction_match_actual_api_usage():
    usage = {}
    for variant in ("A", "B"):
        requests = [item for item in RAW["requests"] if item["variant"] == variant]
        assert len(requests) == 21
        usage[variant] = {
            key: sum(item["usage"][key] for item in requests)
            for key in ("prompt_tokens", "completion_tokens", "total_tokens")
        }

    a = usage["A"]
    b = usage["B"]
    assert f"{a['prompt_tokens']:,}" == "5,637"
    assert f"{b['prompt_tokens']:,}" == "6,372"
    assert f"{a['completion_tokens']:,}" == "1,625"
    assert f"{b['completion_tokens']:,}" == "1,977"
    assert f"{a['total_tokens']:,}" in MEMO
    assert f"{b['total_tokens']:,}" in MEMO
    assert f"{a['total_tokens'] + b['total_tokens']:,}" in MEMO

    total_reduction = (b["total_tokens"] - a["total_tokens"]) / b["total_tokens"]
    prompt_reduction = (b["prompt_tokens"] - a["prompt_tokens"]) / b["prompt_tokens"]
    output_reduction = (
        b["completion_tokens"] - a["completion_tokens"]
    ) / b["completion_tokens"]
    assert f"{total_reduction:.2%}" in MEMO
    assert f"{prompt_reduction:.2%}" in MEMO
    assert f"{output_reduction:.2%}" in MEMO


def test_configured_and_response_model_identities_are_both_preserved():
    assert RAW["config"]["model"]["default_model"] == "deepseek-chat"
    assert {item["response_model"] for item in RAW["requests"]} == {"deepseek-flash"}
    assert "deepseek-chat" in MEMO
    assert "deepseek-flash" in MEMO
    assert "不自行推断" in MEMO


def test_decision_is_limited_to_further_validation_not_production_rollout():
    assert "下一轮人工效度验证的低成本候选基线" in MEMO
    assert "不请求基于当前结果直接生产上线" in MEMO
    assert "POC 验证通过" not in MEMO
    assert "生产环境全面采用" not in MEMO
    assert "效果一样" not in MEMO
    assert "70%" not in MEMO


def test_memo_keeps_raw_and_final_report_provenance_hashes():
    assert "e4770bdd7400dcbaed0fa911b46a562ef4d68abd" in MEMO
    assert "5e5c15f" in MEMO
    assert "97398af3085481ef8d82bc65391f02fa622a8950862ffdaaf07c694a20c4d4d2" in MEMO
    assert "3407e0f1536debcd73bfa8205df5cbe2263edd4a3b5bc1dd7fbed658595138cd" in MEMO


def test_s2_and_s3_quarantine_items_point_to_rebuilt_evidence():
    manifest = json.loads(
        (PROJECT_ROOT / "docs/review-quarantine/manifest.json").read_text(encoding="utf-8")
    )
    by_original = {item["original_path"]: item for item in manifest["items"]}

    for path in ("docs/evidence/s2_final_report.md", "docs/s3_business_memo.md"):
        assert by_original[path]["replacement_path"] == path
        assert by_original[path]["replacement_commit"] == "5e5c15f"
        assert "planned_replacement_path" not in by_original[path]
