# A2 可靠性评估：受控故障注入

## 评估对象与边界

评估对象是 `ProductionAgentWorkflow` 的工具调用、重试、降级、终止和指标记录。六个场景全部通过 `ScriptedHarness` 离线执行，不访问 DeepSeek 或 Claude，因此可以独立复现，但不能用于声称真实模型质量、生产可用性或 API 延迟水平。

运行命令：

```bash
python scripts/run_a2_audit.py
```

输出：`docs/evidence/a2_fault_injection_audit.json`。旧的 `a2_production_audit.json` 不属于本次受控证据。

## 场景与硬性断言

| 场景 | 注入条件 | 预期状态 | 组件级断言 |
| --- | --- | --- | --- |
| `primary_success` | 主模型首次成功 | `success` | 主模型成功数为 1，无降级 |
| `retry_then_success` | 首次 429，第二次成功 | `success` | 主模型调用 2 次，重试数为 1 |
| `fallback_success` | 主模型连续两次 500，备用成功 | `degraded_success` | 备用成功数为 1，单请求降级率为 1.0 |
| `strict_token_budget` | 输入超过受控 Token 预算 | `abort` | 备用模型调用数为 0 |
| `tool_unavailable` | 受控输入文件不存在 | `safe_mode` | 主模型调用数为 0 |
| `all_models_failed` | 主备模型均失败 | `error` | 最后一条分类为 `AllModelsFailed` |

只有状态与组件级断言全部满足，脚本才会写出 `all_assertions_passed: true`。每个场景使用独立的 Workflow 和指标聚合器，避免跨场景污染分子与分母。

## 结果解释限制

报告中的 Token 是脚本化测试值，不是 API `usage`；延迟只反映本地离线代码执行。当前重试间隔为固定值，不是指数退避。真实 API 的 Token、成本和故障率需要另立生产实验，不与本报告混写。
