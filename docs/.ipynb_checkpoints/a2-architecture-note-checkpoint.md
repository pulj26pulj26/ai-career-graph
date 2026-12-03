# A2 节点：Agent 可靠性设计与评估说明

## 1. 组件级指标定义
在本系统中，可靠性由以下核心指标定义，并在 `test_reliability.py` 中实现了自动化计算与断言：
- **Retry Rate (重试率)**：`retry_count / total_requests`，反映主模型的瞬时不稳定程度。
- **Fallback Rate (降级率)**：`fallback_count / total_requests`，反映系统完全依赖备用模型的频率。

## 2. 故障注入与失败样本分类
我们设计了 `FakeLLMClient` 进行受控故障注入，分类覆盖：
- `rate_limit` (429 限流)
- `timeout` (网络超时)
- `server_error` (503 宕机)

## 3. Token Budget 约束变化记录
当系统面临上下文超限时，设计了截断机制。测试记录（`test_token_budget_truncation`）表明：截断前后 Prompt 长度从 2000 降至 500 字符，虽能继续运行，但会触发降级。

## 4. 失败模式识别与改进闭环
**发现失败**：通过 Metrics 发现 Fallback Rate 升高。
**归因分析**：捕获 503 错误，确认是主模型服务端宕机。
**改进闭环**：系统自动捕获 `AllModelsFailed`，阻止向业务层抛出未捕获异常，并记录带时间戳的 Trace 供后续调优。
