"""从真实 S1 报告绘制检索指标；不再硬编码 Dify 历史分数。"""

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def plot_report(report_path, output_path):
    report = json.loads(Path(report_path).read_text(encoding="utf-8"))
    metrics = report["retrieval"]["metrics"]
    modes = ["pure_vector", "hybrid"]
    recall = [metrics[mode]["recall_at_k"] for mode in modes]
    mrr = [metrics[mode]["mrr_at_k"] for mode in modes]

    positions = [0, 1]
    width = 0.35
    figure, axis = plt.subplots(figsize=(7, 4.5))
    bars = [
        axis.bar(
            [position - width / 2 for position in positions],
            recall,
            width,
            label="Recall@K",
            color="#9aa5b1",
        ),
        axis.bar(
            [position + width / 2 for position in positions],
            mrr,
            width,
            label="MRR@K",
            color="#2f6feb",
        ),
    ]
    for group in bars:
        for bar in group:
            height = bar.get_height()
            axis.annotate(
                f"{height:.3f}",
                (bar.get_x() + bar.get_width() / 2, height),
                ha="center",
                va="bottom",
                fontsize=9,
            )

    axis.set_xticks(positions)
    axis.set_xticklabels(["Pure Vector", "Hybrid"])
    axis.set_ylabel("Metric value")
    axis.set_title("S1 evaluation: retrieval metrics from s1_eval_report.json")
    axis.set_ylim(0, 1.1)
    axis.legend(loc="upper right", fontsize=8)
    axis.grid(axis="y", linestyle="--", alpha=0.4)
    figure.tight_layout()

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(output_path, dpi=150)
    plt.close(figure)
    return output_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--report",
        default=PROJECT_ROOT / "docs" / "evidence" / "s1_eval_report.json",
        type=Path,
    )
    parser.add_argument(
        "--output",
        default=PROJECT_ROOT / "docs" / "assets" / "retrieval-metrics.png",
        type=Path,
    )
    args = parser.parse_args()
    output = plot_report(args.report, args.output)
    print(f"已保存：{output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
