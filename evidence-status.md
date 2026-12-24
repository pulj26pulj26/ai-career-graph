# Evidence Status

Version: evidence-v0.1.1-recovery
Updated: 2026-12-25
Project: AI Career Graph Reliability Lab

## 状态定义

- **EVIDENCE_READY**：已有可复核的代码、原始记录和来源提交，但最终六节点验收尚未执行。
- **VERIFIED**：当前证据已通过明确的验收复核；不得由文档作者自行宣告。
- **HISTORICAL_NOT_REVIEWED**：历史材料，当前轮次未重新核验，不进入当前量化结论。
- **IN_PROGRESS**：正在开发，尚不能作为最终成果。
- **PLANNED**：只有方案或计划。
- **KNOWN_GAP**：明确没有亲手完成过，不得包装成已有经验。

## 六节点当前状态

| 节点 | 状态 | 当前证据与来源 | 使用边界 |
|---|---|---|---|
| A1 Agent 任务编排与工具调用 | EVIDENCE_READY | `docs/evidence/a1_trace_log.txt`；证据提交 `e26fb77` | 离线受控编排，不是生产可用性证明 |
| A2 Agent 可靠性设计与评估 | EVIDENCE_READY | `docs/evidence/a2_fault_injection_audit.json`；证据提交 `e26fb77` | 六场景故障注入；Token 为测试值 |
| A3 多 Agent 协作与协议设计 | EVIDENCE_READY | `docs/evidence/a3_collab_log.txt`、`a3_collab_fail_log.txt`；证据提交 `beb95bc` | 确定性双 Agent 协议，不是 LLM 语义质量评估 |
| S1 RAG 与 LLM 应用评估 | EVIDENCE_READY | `docs/evidence/s1_eval_report.json`、`s1_generation_eval.json`；证据提交 `f8c85b8` | 6 查询；DeepSeek＋硅基流动 bge-m3；混合检索未显示收益 |
| S2 实验设计与因果推断 | EVIDENCE_READY | `docs/evidence/s2_experiment_raw.json`、`s2_final_report.md`；证据提交 `5e5c15f` | 42 次完整真实调用、7 份独立 JD；未检出差异不代表等效 |
| S3 面向业务决策的建模与沟通 | EVIDENCE_READY | `docs/s3_business_memo.md`，依据 `5e5c15f` | A 仅为下一轮验证候选基线；13.02% 是总 Token 减少，不是年化收益 |

六节点当前均不得标记为 VERIFIED，直到最终验收实际运行并保存新报告。

## 历史与未实现能力

| 能力 | 状态 | 当前使用规则 |
|---|---|---|
| Dify＋Ollama 云边 RAG 基线 | HISTORICAL_NOT_REVIEWED | 当前轮次未复核，不与新 S1 结果混用 |
| 旧“混合检索区分度 0.01→0.06” | HISTORICAL_NOT_REVIEWED | 旧材料已隔离；当前六样本中两种检索指标相同 |
| 现有 4 篇 ADR | HISTORICAL_NOT_REVIEWED | 当前轮次未逐篇核验，不作为新量化成果 |
| 分层记忆、记忆净增益与消融 | PLANNED | 不写进简历 |
| FastAPI 模型服务化 | PLANNED | 不写进简历 |
| 并发压测与生产容量评估 | PLANNED | 离线 Token 和延迟记录不能替代压测 |
| 生产监控、告警与自动回滚 | PLANNED | A2 离线故障注入不等于生产监控能力 |
| 发布与回滚 | PLANNED | 不写成已有经验 |
| 大型高并发生产系统运维 | KNOWN_GAP | 明确没有亲手做过 |

## 规则

1. 方案不等于完成，Demo 不等于生产级。
2. 没有原始证据的能力，不进入简历。
3. 负向结果、失败样本和指标误报复核必须保留。
4. 每次状态升级必须附带证据路径、来源提交和适用范围。
5. `EVIDENCE_READY` 只表示可以进入最终验收，不表示已经通关。
6. 隔离区文件不得用于节点通关或简历量化声称。

## 当前模型提供方说明

- 当前 S1 使用 DeepSeek API 和硅基流动 `BAAI/bge-m3`，不是旧 Ollama 评估链路。
- 当前 S2 配置标识为 `deepseek-chat`，响应中的 `response_model` 为 `deepseek-flash`；两者均按原始记录保留。
- Ollama 远端基线属于历史材料，当前轮次未重新复核其模型清单和远端状态。
