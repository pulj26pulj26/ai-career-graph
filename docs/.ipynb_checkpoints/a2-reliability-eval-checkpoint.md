# A2 节点证据：Agent 可靠性设计与评估报告

## 1. 组件级指标定义
在 `ModelRouter` 调度器的测试中，我们不仅验证最终成功与否，更定义了以下可量化指标进行观测：
- **重试触发率 (Retry Rate)**：主模型发生异常且触发重试的次数占比。
- **降级切换率 (Fallback Rate)**：主模型耗尽重试后，转入备用模型的比率。
- **失败类型分布 (Failure Distribution)**：统计 429(rate_limit)、503(server_error)、timeout 三种异常的发生频次。
- **重试策略**：`max_retries` 默认设为 2。设计依据：平衡网络抖动的恢复概率与用户体验的延迟容忍度（指数退避 1s, 2s）。

## 2. 失败样本分类表 (Failure Taxonomy)
我们在 FakeLLM 中注入了三类核心故障，并对其归因：
| 故障类型 | 模拟方法 | 触发原因 | 系统行为 | 归因分类 |
| :--- | :--- | :--- | :--- | :--- |
| **限流 (Rate Limit)** | 抛出 429 模拟 | 并发过高或配额耗尽 | 触发重试（指数退避） | 外部依赖异常 |
| **超时 (Timeout)** | `asyncio/thread` 延迟挂起 | 网络延迟或模型推理卡死 | 达到 `max_retries` 后降级切备用 | 基础设施异常 |
| **服务端错误 (5xx)** | 抛出 503 模拟 | 供应商服务宕机 | 直接降级或抛出 AllModelsFailed | 供应商灾难 |

## 3. 约束变化下的行为对比记录 (Constraint Variation)
**测试场景：Context 窗口 / Token Budget 缩减约束**
*   **约束**：将传递给备用模型的 `token_budget` 限制缩减 50%。
*   **行为对比**：
    *   主模型（健康时）：接收完整上下文，正常输出。
    *   备用模型（发生降级时）：在 `FakeLLMClient.chat()` 注入截断逻辑（模拟 Token 超限报错）。
    *   **结果**：系统捕获 `ContextWindowExceeded` 异常后，触发 Agent 层的二次兜底（Fallback），返回降级的安全文本，而非直接崩溃。
*   **证据记录**：在 `test_fallback_chain.py` 的日志中，明确打印了 `[DEGRADED] Context truncated due to token budget limit, using safe fallback.`。
