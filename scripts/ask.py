"""Command-line entry point for the configured AIHarness providers."""

import argparse
import os
import sys

from harness import AIHarness


def main():
    parser = argparse.ArgumentParser(description="AI 架构设计命令行工具")
    parser.add_argument(
        "-m",
        "--model",
        choices=["ds", "claude"],
        default="ds",
        help="选择模型：ds（DeepSeek）或 claude",
    )
    parser.add_argument(
        "-f",
        "--file",
        help="读取本地文件并作为上下文，例如 graph/nodes.yaml",
    )
    parser.add_argument("-p", "--prompt", required=True, help="给模型的提示词")
    parser.add_argument("-o", "--output", help="可选的答案保存路径")
    args = parser.parse_args()

    final_prompt = args.prompt
    if args.file:
        if not os.path.isfile(args.file):
            print(f"找不到文件：{args.file}")
            return 1
        with open(args.file, "r", encoding="utf-8") as file:
            content = file.read()
        final_prompt = (
            f"以下是背景参考文件（{args.file}）：\n```\n{content}\n```\n\n"
            f"【任务】：{args.prompt}"
        )

    try:
        harness = AIHarness()
        if args.model == "ds":
            result, _total_tokens = harness.ask_deepseek(
                final_prompt,
                system_prompt="你是一位系统架构师，擅长逻辑推演与技术选型。",
            )
        else:
            result, _total_tokens = harness.ask_claude(
                final_prompt,
                system_prompt="你是一位代码架构师与评审专家。",
            )

        if args.output:
            output_dir = os.path.dirname(args.output)
            if output_dir:
                os.makedirs(output_dir, exist_ok=True)
            temporary_path = args.output + ".tmp"
            with open(temporary_path, "w", encoding="utf-8") as file:
                file.write(result)
            os.replace(temporary_path, args.output)
            print(f"执行成功，答案已保存至：{args.output}")
        else:
            print(result)
        return 0
    except Exception as exc:
        # Harness exposes sanitized errors; never print environment or request headers.
        print(f"执行失败：{exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
