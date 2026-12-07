import time
import os
import sys
import statistics
from scipy import stats

# 兼容本地路径
sys.path.append(os.path.join(os.path.dirname(__file__), "..", "scripts"))
from harness import AIHarness

def run_real_ab_test():
    harness = AIHarness()
    
    # 构造一个极长的 Prompt 以触发较大延迟 (约 1500 字)
    long_prompt = "请详细分析以下文本的语义结构，并提炼出核心的架构设计理念。" * 50
    
    deepseek_latencies = []
    claude_latencies = []
    N_SAMPLES = 5  # 真实调 API 次数
    
    print("=== 开始真实 API A/B 延迟测试 ===")
    for i in range(N_SAMPLES):
        # 1. 测 DeepSeek
        start = time.time()
        try:
            harness.ask_deepseek(long_prompt)
            latency = (time.time() - start) * 1000
            deepseek_latencies.append(latency)
            print(f"[{i+1}/{N_SAMPLES}] DeepSeek 延迟: {latency:.2f} ms")
        except Exception as e:
            print(f"DeepSeek 报错: {e}")
            
        # 2. 测 Claude
        start = time.time()
        try:
            harness.ask_claude(long_prompt)
            latency = (time.time() - start) * 1000
            claude_latencies.append(latency)
            print(f"[{i+1}/{N_SAMPLES}] Claude 延迟: {latency:.2f} ms")
        except Exception as e:
            print(f"Claude 报错: {e}")

    # 3. 统计检验 (T-test)
    print("\n=== 统计分析结果 ===")
    if len(deepseek_latencies) < 2 or len(claude_latencies) < 2:
        print("❌ 样本量不足，无法进行统计检验。")
        return

    mean_ds = statistics.mean(deepseek_latencies)
    mean_cl = statistics.mean(claude_latencies)
    
    print(f"DeepSeek 平均延迟: {mean_ds:.2f} ms")
    print(f"Claude 平均延迟: {mean_cl:.2f} ms")
    
    t_stat, p_value = stats.ttest_ind(deepseek_latencies, claude_latencies, equal_var=False)
    print(f"T-statistic: {t_stat:.4f}")
    print(f"P-value: {p_value:.4f}")
    
    if p_value < 0.05:
        print("✅ 结论：两者在长文本处理上的延迟存在显著差异 (P < 0.05)。")
    else:
        print("⚠️ 结论：未观察到显著差异 (P >= 0.05)。")

if __name__ == "__main__":
    run_real_ab_test()
