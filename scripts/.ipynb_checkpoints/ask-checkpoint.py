# scripts/ask.py (健壮最终版)
import argparse
import sys
import os
from harness import AIHarness

def main():
    parser = argparse.ArgumentParser(description="AI 架构设计命令行工具")
    parser.add_argument("-m", "--model", choices=["ds", "claude"], default="ds", help="选择模型: ds (DeepSeek) 或 claude")
    parser.add_argument("-f", "--file", help="要读取并作为上下文注入的本地文件路径 (比如 graph/nodes.yaml)")
    parser.add_argument("-p", "--prompt", required=True, help="给模型的提示词 (必填)")
    parser.add_argument("-o", "--output", help="将结果保存到指定文件 (如 docs/design/01-hld.md)")
    
    args = parser.parse_args()
    
    harness = AIHarness()
    
    final_prompt = args.prompt
    if args.file:
        if not os.path.exists(args.file):
            print(f"❌ 找不到文件: {args.file}")
            sys.exit(1)
        with open(args.file, 'r', encoding='utf-8') as f:
            content = f.read()
        final_prompt = f"以下是背景参考文件（{args.file}）：\n```\n{content}\n```\n\n【任务】：{args.prompt}"

    try:
        if args.model == "ds":
            result = harness.ask_deepseek(final_prompt, system_prompt="你是一位顶级的系统架构师（P9级别），擅长逻辑推演与技术选型。")
        else:
            result = harness.ask_claude(final_prompt, system_prompt="你是一位严谨的代码架构师与评审专家，擅长生成规范的数据结构和接口设计。")

        if args.output:
            # 安全创建多级目录
            out_dir = os.path.dirname(args.output)
            if out_dir:
                os.makedirs(out_dir, exist_ok=True)
            with open(args.output, 'w', encoding='utf-8') as f:
                f.write(result)
            print(f"✅ 执行成功！已保存至 {args.output}")
        else:
            print("\n" + "="*50 + "\n")
            print(result)
            print("\n" + "="*50)

    except Exception as e:
        print(f"❌ 运行过程中发生错误: {e}")

if __name__ == "__main__":
    main()