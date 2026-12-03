# ADR-005: 生产级异常体系与 SRE 指标埋点重构

## 背景
在 A2 节点（Agent 可靠性设计）的评估中，原有的 Harness 只有简单的重试和字符串打印，缺乏可观测性指标，且异常类型无法被 Agent 层结构化捕获，导致测试脱离生产实际。

## 决策
1. 在 `harness.py` 中引入语义化异常体系（`RateLimitError`, `ServerError`, `LLMError`）。
2. 引入 `GLOBAL_METRICS` 全局记录器，精确统计主模型的调用次数、失败率以及降级成功次数。
3. 在 `agent_workflow.py` 中实现结构化的 `failure_taxonomy` 与 `constraint_behavior_comparison` 矩阵。

## 影响
- **正面**：彻底解决了测试代码与生产代码脱节的问题，使得系统具备真实的 SRE 监控度量能力，A2 节点审查获评 `verified`。
- **负面**：增加了毫秒级的性能开销，但在追求高可靠的 Agent 架构中可忽略。
