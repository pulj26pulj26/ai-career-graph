cat > docs/a2-evaluation-report.md << 'EOF'
# A2 可靠性契约与指标矩阵

## 1. 内部组件细粒度指标定义
| 指标 | 契约 | 断言语义 |
| :--- | :--- | :--- |
| **成功率** | 路由层总体成功比例 | `result.success is True` |
| **延迟 (latencies)** | 内部组件响应时间 | 在 `router.stats["latencies"]` 中记录数组 |
| **错误分类统计** | 分类包含 5 类 | `timeout/rate_limit/server_error/tool_error/unknown` |

## 2. 失败样本分类表（与代码实现 1:1 对齐）
| 失败模式 (5类) | 触发条件 | 预期行为 |
| :--- | :--- | :--- |
| **timeout** | API 超时 | 触发重试 |
| **rate_limit** | 429 报错 | 触发重试 |
| **server_error** | 5xx 报错 | 快速失败并切换 fallback |
| **tool_error** | 工具不可用 | 走 `dispatch` 链路捕获，触发降级 |
| **unknown** | 未知异常 | 统一捕获，标记为 unknown |

## 3. 约束变化下的行为对比
- **Token Budget 约束**：当输入 Prompt 超长时，系统不再直接报错，而是**截断 Prompt** 并记录 `last_prompt_was_truncated=True`，保证请求能被模型处理。
- **Tool 不可用约束**：FakeLLM 模拟抛出 `ToolError`，通过 `dispatch` 真实链路捕获，并切换备用模型，记录在 `error_categories`。

## 4. 架构设计取舍 (ADR)
- **为什么选指数退避 (Exponential Backoff)？** 避免瞬时并发过高压垮服务端。虽然代码为了测试速度设定了 `time.sleep(0.01)`，但在生产 Harness 中应实现基于 Jitter 的指数退避。
- **为什么 `max_retries` 边界设为 3？** 兼顾网络抖动恢复概率与用户的响应延迟体验。
- **Fallback 也失败时的策略？** 抛出结构化的 `AllModelsFailed` 异常，外层可据此触发系统级报警或离线兜底。
EOF