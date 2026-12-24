# A2 节点可靠性指标与失败分类

## 1. 组件级指标定义

| 指标 | 当前实现口径 | 解释限制 |
| --- | --- | --- |
| `primary.calls` | 主模型实际调用次数，包含重试 | 不等于请求数 |
| `primary.retries` | 主模型发生后续尝试的次数 | 当前每次运行最多重试 1 次 |
| `fallback.calls` | 备用模型实际调用次数 | 只有主模型可恢复失败耗尽后才发生 |
| `tool.calls` | 注册工具执行次数 | 包含失败调用 |
| `runs` | 当前聚合器收到的 Workflow 运行数 | 降级率的请求分母 |
| `degradation_rate` | 降级运行数 ÷ `runs` | 不能再用主模型调用次数作分母 |
| `primary_failure_rate` | 主模型失败次数 ÷ 主模型调用次数 | 这是尝试级失败率，不是请求级失败率 |
| `latency_ms` | 单次 Workflow 的墙钟耗时 | 离线受控值，不代表 API 延迟 |
| `total_tokens` | 各成功调用返回 Token 测试值之和 | 不是真实 API usage |

## 2. 失败分类与预期行为

| 分类 | 受控触发 | 系统预期行为 | 对应场景 |
| --- | --- | --- | --- |
| `RateLimitError` | 首次返回受控 429 | 主模型再尝试一次 | `retry_then_success` |
| `ServerError` | 主模型连续两次受控 500 | 主模型尝试耗尽后切换备用模型 | `fallback_success` |
| `SemanticLossError` | 输入超过 Token 预算 | 返回 `abort`，不切换备用模型 | `strict_token_budget` |
| `ToolUnavailable` | 输入文件不存在 | 返回 `safe_mode`，不调用模型 | `tool_unavailable` |
| `AllModelsFailed` | 主模型与备用模型均失败 | 返回 `error`，保留可回放输入 | `all_models_failed` |

当前没有独立注入 `TimeoutError`，也没有实现指数退避。新增这些能力前，不得在矩阵中标记为已验证。

## 3. 复核入口

- 场景与断言：`scripts/audit_scenarios.py`
- 报告生成：`scripts/run_a2_audit.py`
- 离线回归：`tests/test_agent_workflow.py`、`tests/test_evidence_audits.py`
- 结构化结果：`docs/evidence/a2_fault_injection_audit.json`
