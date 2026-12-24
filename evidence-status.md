# Evidence Status

Version: evidence-v0.1.1-recovery
Updated: 2026-12-25
Project: AI Career Graph Reliability Lab

## 状态定义

- **EVIDENCE_READY**：已有可复核代码与证据，但对应真实验收尚未执行。
- **VERIFIED**：当前证据已在真实验收中获得 verified，并能定位到冻结报告。
- **WARN**：真实验收已执行，但仍有 missing_signals；不得自行改写为 VERIFIED。
- **HISTORICAL_NOT_REVIEWED**：历史材料，当前轮次未重新核验，不进入当前量化结论。
- **IN_PROGRESS**：正在开发，尚不能作为最终成果。
- **PLANNED**：只有方案或计划。
- **KNOWN_GAP**：明确没有亲手完成过，不得包装成已有经验。

## 首轮真实验收记录

- 验收来源 HEAD：`7550c303c7975281008a1abce47a3f79853b9deb`。
- 冻结报告：`docs/acceptance/report.json`。
- 报告提交：`0ea2c36c2c4adc836c233428fc0efbdb0ba7df2c`。
- 报告 SHA256：`aac86526a64340c56c53cc783dd4a8d821d2ee6a85d6c9fe018442abe374e044`。
- 结果：5 个 VERIFIED＋A1 WARN，不是全图通过。
- A3、S2 均在第二次尝试后获得 VERIFIED；首轮运行器未保存第一次 error 的详情，因此不声称一次通过。

## 六节点当前状态

| 节点 | 状态 | 当前证据与验收来源 | 使用边界 |
|---|---|---|---|
| A1 Agent 任务编排与工具调用 | WARN | `docs/evidence/a1_trace_log.txt`；首轮报告 A1 项；审查提交 `0ea2c36` | 离线受控编排有证据；首轮未完整呈现 README 编排策略和历史决策提交，不是生产可用性证明 |
| A2 Agent 可靠性设计与评估 | VERIFIED | `docs/evidence/a2_fault_injection_audit.json`；首轮报告 A2 项；审查提交 `0ea2c36` | 六场景故障注入通过复核；Token 为测试值，不代表生产能力 |
| A3 多 Agent 协作与协议设计 | VERIFIED（第 2 次尝试） | `docs/evidence/a3_collab_log.txt`、`a3_collab_fail_log.txt`；首轮报告 A3 项；审查提交 `0ea2c36` | 确定性双 Agent 协议通过最终复核，不是 LLM 语义质量评估 |
| S1 RAG 与 LLM 应用评估 | VERIFIED | `docs/evidence/s1_eval_report.json`、`s1_generation_eval.json`；首轮报告 S1 项；审查提交 `0ea2c36` | 6 查询；DeepSeek＋硅基流动 bge-m3；混合检索未显示收益 |
| S2 实验设计与因果推断 | VERIFIED（第 2 次尝试） | `docs/evidence/s2_experiment_raw.json`、`s2_final_report.md`；首轮报告 S2 项；审查提交 `0ea2c36` | 42 次完整真实调用、7 份独立 JD；未检出差异不代表等效 |
| S3 面向业务决策的建模与沟通 | VERIFIED | `docs/s3_business_memo.md`；首轮报告 S3 项；审查提交 `0ea2c36` | A 仅为下一轮验证候选基线；13.02% 是总 Token 减少，不是年化收益 |

A1 只有在其单独复核报告实际返回 VERIFIED 后才能升级。首轮报告不得覆盖；A1 复核使用独立文件 `docs/acceptance/a1_rerun.json`。

## 历史与未实现能力

| 能力 | 状态 | 当前使用规则 |
|---|---|---|
| Dify＋Ollama 云边 RAG 基线 | HISTORICAL_NOT_REVIEWED | 当前轮次未复核，不与新 S1 结果混用 |
| 旧“混合检索区分度 0.01→0.06” | HISTORICAL_NOT_REVIEWED | 旧材料已隔离；当前六样本中两种检索指标相同 |
| 历史 ADR | HISTORICAL_NOT_REVIEWED | 保留架构决策背景，不作为新量化成果 |
| 分层记忆、记忆净增益与消融 | PLANNED | 不写进简历 |
| FastAPI 模型服务化 | PLANNED | 不写进简历 |
| 并发压测与生产容量评估 | PLANNED | 离线 Token 和延迟记录不能替代压测 |
| 生产监控、告警与自动回滚 | PLANNED | A2 离线故障注入不等于生产监控能力 |
| 发布与回滚 | PLANNED | 不写成已有经验 |
| 大型高并发生产系统运维 | KNOWN_GAP | 明确没有亲手做过 |

## 规则

1. 方案不等于完成，Demo 不等于生产级。
2. 没有原始证据的能力，不进入简历。
3. 负向结果、失败样本、WARN 和指标误报复核必须保留。
4. 每次状态升级必须附带证据路径、真实报告、来源提交和适用范围。
5. VERIFIED 只表示对应证据通过当前审查，不代表生产能力或一次审查通过。
6. 隔离区文件不得用于节点通关或简历量化声称，也不得被测试运行器执行。

## 当前模型提供方说明

- 当前 S1 使用 DeepSeek 和硅基流动 `BAAI/bge-m3`，不是旧 Ollama 评估链路。
- 当前 S2 配置标识为 `deepseek-chat`，响应中的 `response_model` 为 `deepseek-flash`；两者均按原始记录保留。
- Ollama 远端基线属于历史材料，当前轮次未重新复核其模型清单和远端状态。
