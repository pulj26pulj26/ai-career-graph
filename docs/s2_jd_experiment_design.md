# S2 实验设计：基于真实 JD 的 Prompt 策略 A/B 测试

## 1. 实验设计 (Experimental Design)
- **流量分割 (Traffic Split)**：选取 7 份真实高薪岗位 JD，采用“配对实验（Paired Design）”，即同一个 JD 分别输入给 A、B 两组 Prompt 模型。
- **指标选择理由 (Metric Rationale)**：选择 `match_rate` 作为主指标，因为它是衡量模型提取有效技能的量化核心；辅助指标为运行延迟。
- **对照组设置**：A 组为无角色设定的直接提取；B 组增加了“顶级猎头与架构师”的角色设定。

## 2. 局限性与替代解释 (Limitations & Alternative Explanations)
- **LLM 评分噪声**：`match_rate` 由大模型主观生成，缺少人类行业专家的 Ground Truth 校准，模型自身存在“位置偏见”或“迎合倾向”。
- **样本量限制**：7 个 JD 构成了小样本，T 检验的自由度极低，可能无法代表整个招聘市场的泛化情况。
- **替代解释**：B 组分数如果高于 A 组，不能直接归因于“角色设定更准”，也可能是因为 Prompt 变长后引发了模型更强的注意力机制。
