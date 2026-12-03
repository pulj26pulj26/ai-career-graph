# A2 节点可靠性评估指标与数据记录

## 1. 组件级指标定义 (Metrics Definition)
| 指标名称 | 定义与计算公式 | 观测目标 |
| :--- | :--- | :--- |
| **重试次数分布** | 触发重试的请求中，重试 1 次、2 次成功的比例 | 验证退避策略有效性 |
| **降级触发率** | 降级到备用模型的请求数 / 总请求数 | 评估主模型健康度与容错率 |
| **重试延迟 (Retry Latency)** | 从首次失败到重试成功的耗时分布 | 确保不因重试导致雪崩 |
| **Token 截断率** | 因超出上下文窗口被截断的请求数 / 总请求数 | 评估约束适应性 |

## 2. 失败样本分类表 (Failure Taxonomy)
| 异常类型 | 触发条件 | 系统预期行为 | 测试用例 (Test Case) |
| :--- | :--- | :--- | :--- |
| **RateLimitError** | QPS 超限 | 指数退避重试 (N次) | `test_scenarios[primary_flaky_then_ok]` |
| **TimeoutError** | 响应超时 | 快速失败，触发备用模型降级 | `test_scenarios[primary_timeout_fallback_ok]` |
| **ServerError (503)** | 服务端崩溃 | 捕获异常，结构化抛出 AllModelsFailed | `test_scenarios[all_models_down]` |
| **ToolUnavailable** | 外部工具不可用 | 降级为安全模式，记录工具不可用日志 | `test_tool_unavailable_real` |
