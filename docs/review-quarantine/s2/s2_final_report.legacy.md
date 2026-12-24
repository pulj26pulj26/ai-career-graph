# S2 节点完整实验报告

## 1. 实验设计正文
# S2 实验设计：Prompt 策略对 LLM 评分影响的 A/B 测试

## 1. 实验设计与流量分割 (Experimental Design & Traffic Split)
- **分流方式：随机化交叉设计 (Randomized Crossover Design)**。由于 JD 样本仅有 7 个，采用传统的随机分桶（Split）会导致两组样本特征不均。因此，我们对每个 JD 在同一时间进行 A、B 两组测试，但使用 `random.random()` **随机打乱执行顺序**（即 50% 概率先跑 A 再跑 B，50% 概率先跑 B 再跑 A），以此消除模型上下文记忆的“顺序效应（Order Effect）”。
- **噪声控制 (Noise Control)**：LLM 生成具有随机性。我们对每一个 JD 在 A 组和 B 组分别进行 **3 次 Monte Carlo 重复采样**，取其平均 `match_rate` 作为最终得分，有效降低单次评分的方差。

## 2. 指标选择的量化理由与效度 (Metric Rationale & Validity)
- **主指标：`match_rate` (匹配度 0-100)**。选择理由：这是一项直接衡量“求职者现有图谱”与“目标岗位要求”对齐程度的连续变量，比单纯看“缺失技能个数（gap 数量）”更能反映真实的简历过筛率。
- **效度验证**：在真实生产环境中，`match_rate` 应与人工作者给出的“简历通过率”呈正相关。本次实验作为内部基线，默认模型内部评分的相对一致性。

## 3. 局限性与替代解释 (Limitations & Alternative Explanations)
- **样本量极低 (n=7)**：统计功效（Power）严重不足。实验结论不能直接泛化到所有 AI 岗位，仅适用于当前收集的顶级高薪样本池。
- **非随机抽样**：7 份 JD 是主观挑选的高优目标，存在选择偏差（Selection Bias）。
- **LLM 评分噪声**：虽然使用了 3 次采样取均值，但仍无法完全消除模型自身对不同公司名称的潜在偏好。
- **替代解释**：若 P 值不显著，可能是因为“架构师角色设定”无法突破 DeepSeek 自身的指令遵循基线；若显著，可能是长 Prompt 激活了更深层的注意力机制，而不单是角色作用。


## 2. 原始数据记录
[
  {
    "jd": "nvidia_fde.txt",
    "scores_a": [
      62,
      42,
      42
    ],
    "scores_b": [
      62,
      62,
      55
    ],
    "avg_a": 48.666666666666664,
    "avg_b": 59.666666666666664
  },
  {
    "jd": "huawei_agent.txt",
    "scores_a": [
      78,
      78,
      72
    ],
    "scores_b": [
      78,
      72,
      78
    ],
    "avg_a": 76,
    "avg_b": 76
  },
  {
    "jd": "siemens_scientist.txt",
    "scores_a": [
      82,
      72,
      72
    ],
    "scores_b": [
      72,
      78,
      72
    ],
    "avg_a": 75.33333333333333,
    "avg_b": 74
  },
  {
    "jd": "transsion_fde.txt",
    "scores_a": [
      62,
      72,
      72
    ],
    "scores_b": [
      78,
      72,
      78
    ],
    "avg_a": 68.66666666666667,
    "avg_b": 76
  },
  {
    "jd": "nvidia_code_agent.txt",
    "scores_a": [
      68,
      72,
      72
    ],
    "scores_b": [
      72,
      82,
      68
    ],
    "avg_a": 70.66666666666667,
    "avg_b": 74
  },
  {
    "jd": "sany_agent.txt",
    "scores_a": [
      85,
      78,
      85
    ],
    "scores_b": [
      78,
      78,
      78
    ],
    "avg_a": 82.66666666666667,
    "avg_b": 78
  },
  {
    "jd": "insta360_expert.txt",
    "scores_a": [
      25,
      35,
      35
    ],
    "scores_b": [
      25,
      62,
      45
    ],
    "avg_a": 31.666666666666668,
    "avg_b": 44
  }
]

## 3. 统计学检验结果
{
  "method": "Paired T-test (on averaged Monte Carlo samples)",
  "mean_diff_B_minus_A": 4.0,
  "t_statistic": 1.641,
  "p_value": 0.1519,
  "ci_95": [
    -1.96,
    9.96
  ],
  "is_significant": false,
  "effect_size_cohens_d": 0.6202
}
