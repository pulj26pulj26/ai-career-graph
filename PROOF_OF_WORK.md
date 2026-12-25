# Proof of Work — AI Career Graph

本档案把每项能力声称绑定到可复核工件、来源提交和适用边界。六节点最终均为 **VERIFIED**，A1、A3、S2 在第二次尝试后通过。首轮报告位于 `docs/acceptance/report.json`，提交 `0ea2c36c2c4adc836c233428fc0efbdb0ba7df2c`，SHA256 `aac86526a64340c56c53cc783dd4a8d821d2ee6a85d6c9fe018442abe374e044`，保留 5 VERIFIED＋A1 WARN。A1 独立报告位于 `docs/acceptance/a1_rerun.json`，提交 `60180f70acbe3cdaf727895f099c4c1d7c48053c`，SHA256 `5c55e3dea3d710e3d5198d406de35141c4b6af00d418b3ae6b6b0d79efbf964f`。

## 1. 六节点证据矩阵

| 能力节点 | 可复核工件 | 来源提交 | 当前可支持的表述 | 明确不能声称 |
|---|---|---|---|---|
| A1 Agent 任务编排与工具调用 | `README.md`；`scripts/agent_workflow.py`；`scripts/audit_scenarios.py`；`scripts/run_a1_audit.py`；`docs/a1-orchestration-design.md`；`docs/evidence/a1_trace_log.txt`；`docs/evidence/git_history.txt`；`docs/acceptance/a1_rerun.json` | 工作流 `2b55565`；审计 `666f425`；证据 `e26fb77`；编排决策 `cd272a207d4e926f898e59725e627de6c8bbb303`；复核 `60180f7` 第 2 次尝试 VERIFIED | 实现了工具注册、顺序工作流、外层重试、语义损失中止和备用模型降级；顺序而非路由／并行的理由同时写入 README 和真实历史提交 | 一次审查通过、生产级 Agent、真实模型质量、生产 SLA 或真实 API Token 成本 |
| A2 Agent 可靠性设计与评估 | `docs/a2-evaluation-report.md`；`docs/a2-reliability-matrix.md`；`docs/evidence/a2_fault_injection_audit.json`；`tests/test_agent_workflow.py` | 工作流 `2b55565`；审计 `666f425`；证据 `e26fb77` | 建立组件级指标、Failure Taxonomy 和六场景故障注入；降级率按 Workflow 运行数计算 | 生产监控、告警、自动回滚、并发容量或云服务可用性 |
| A3 多 Agent 协作与协议设计 | `scripts/multi_agent_protocol.py`；`scripts/run_a3_audit.py`；`docs/a3-multi-agent-protocol.md`；`docs/evidence/a3_collab_log.txt`；`docs/evidence/a3_collab_fail_log.txt` | 代码 `6a0e18f`；证据 `beb95bc` | 实现 Parser／Critic 双 Agent、严格消息 Schema、真实 UTC／UUID、有限重解析与人工复核退出，并保存成功、冲突恢复和未解决冲突日志 | LLM 语义抽取效果、RAG 能力、分布式消息队列、网络容错或跨进程幂等 |
| S1 RAG 与 LLM 应用评估 | `evaluation/s1_eval_dataset.json`；`scripts/s1_rag_pipeline.py`；`docs/s1-retrieval-tuning-log.md`；`docs/s1-generation-metrics.md`；`docs/evidence/s1_eval_report.json`；`docs/evidence/s1_generation_eval.json` | 流水线 `2480b73`、`0024a25`、`c353648`；证据 `f8c85b8` | 使用 DeepSeek 生成与评审、硅基流动 `BAAI/bge-m3` Embedding，完成六样本检索与生成评估，保留真实 usage 和失败标签 | 混合检索已经优于纯向量、开放领域泛化能力、LLM 评分是绝对真值 |
| S2 实验设计与因果推断 | `evaluation/s2_experiment_config.json`；`evaluation/s2_jds/`；`experiments/run_s2_jd_experiment.py`；`scripts/s2_statistics.py`；`docs/s2_jd_experiment_design.md`；`docs/evidence/s2_experiment_raw.json`；`docs/evidence/s2_final_report.md` | 代码 `e4770bd`；证据 `5e5c15f` | 七份独立 JD、A/B 各三次、固定种子和逐对随机顺序；保存 42 条原始响应、真实 usage、配对 t 检验、95% CI 与有符号 dz | 42 次调用等于 42 个独立样本、未检出差异等于等效、单因素因果效应、技能匹配准确率或简历通过率 |
| S3 面向业务决策的建模与沟通 | `docs/s3_business_memo.md`；其上游 S2 代码、原始报告与统计报告 | 决策 `5388962`；依据 `5e5c15f` | 把使用者、决策场景、统计不确定性和真实 Token 用量连成决策链；建议 A 进入下一轮人工效度验证，B 保留对照 | 生产全量上线、实际费用同比下降、年化 ROI、人工抽检或自动回滚已经实现 |

## 2. 可量化结果

### S1 当前六样本

| 指标 | 纯向量 | 混合检索 |
|---|---:|---:|
| Recall@3 | 1.0 | 1.0 |
| MRR@3 | 0.8888888889 | 0.8888888889 |

生成成功 6/6。Faithfulness 平均 5.0，Answer Relevance 平均 5.0，Required Fact Coverage 平均 0.9166666667。Q01 的 `required_fact_missing` 保留为字面指标误报案例，不删除原答案、分数或标签。

### S2 当前真实实验

| 指标 | 结果 |
|---|---:|
| 独立 JD | 7 |
| 成功真实调用 | 42/42 |
| 均值差 B−A | −0.2380952381 |
| p | 0.8932479463 |
| 95% CI | [−4.3997651765，3.9235747003] |
| 有符号 Cohen's dz | −0.0529117811 |
| 推断边界 | 当前样本未检出差异，不证明等效 |

原始报告 SHA256：`97398af3085481ef8d82bc65391f02fa622a8950862ffdaaf07c694a20c4d4d2`。统计报告 SHA256：`3407e0f1536debcd73bfa8205df5cbe2263edd4a3b5bc1dd7fbed658595138cd`。

### S3 当前用量与决策

| 用量 | A | B |
|---|---:|---:|
| 调用数 | 21 | 21 |
| 输入 Token | 5,637 | 6,372 |
| 输出 Token | 1,625 | 1,977 |
| 总 Token | 7,262 | 8,349 |

A 的总 Token 减少约 13.02%，只描述本次 42 次调用。货币成本必须按计费时点的输入、输出及适用缓存或阶梯价格分别计算，不能由该比例直接推导出年化收益。

## 3. 支撑性工程证据

| 工程能力 | 工件 | 复核重点 |
|---|---|---|
| 本体与规则解耦 | `graph/nodes.yaml`、`graph/edges.yaml`、`graph/rules.yaml`、`scripts/rule_engine.py` | 前置只读 nodes；M1—M4 是迁移边；评分拒绝 bool、NaN、Infinity 和越界值 |
| 结构化审查与防伪造锚点 | `scripts/evidence_checker.py`、`tests/test_evidence_checker.py` | 五字段契约、verified 约束、锚点逐字存在、0—5 五维经验矢量 |
| 真实控制台状态 | `web_console.py`、`tests/test_web_console.py` | 门禁全部通过后才写 `session_state.active_nodes` |
| 模型网关边界 | `scripts/harness.py`、`tests/test_harness.py` | 显式路径、懒加载、缺 Key 失败关闭、SDK 零内部重试、真实 usage、异常脱敏 |
| 证据隔离与可逆审计 | `docs/review-quarantine/manifest.json`、`tests/test_review_quarantine.py` | 哈希证明副本未漂移，不证明原材料真实；禁止重新挂载为通关证据 |
| 原子报告写入 | `scripts/run_acceptance.py`、`experiments/run_s2_jd_experiment.py` | 临时文件加 `os.replace`；失败不伪造完整结果 |

## 4. 推荐的简历与面试口径

可以使用：

> 设计并实现了一个本体驱动的 AI 能力证据审查项目，把 YAML 能力图谱、结构化 LLM 审查、规则门禁和 Git 证据链组合起来。项目中保留了失败样本和负向实验结果：六样本 RAG 评估没有观察到混合检索收益；七份 JD 的 Prompt 配对实验未检出质量差异，但真实 usage 显示短 Prompt 总 Token 减少 13.02%，因此只建议进入下一轮人工效度验证，而不宣称生产等效或 ROI。

面试中应主动补充：

- A1／A2 是离线确定性故障注入，不是生产运维经历。
- A3 是严格双 Agent 协议靶子，不是多 Agent 语义质量证明。
- S1 样本量只有 6，Q01 暴露了字面覆盖指标的误报。
- S2 的独立样本量是 7，不是 42；当前未做等效性检验。
- 首轮冻结报告保留 5 个 VERIFIED＋A1 WARN；A1 独立复核后，六节点最终均为 VERIFIED。
- A1、A3、S2 都是第二次尝试后通过；A1 第一次为非法 uncertainty 评分 error，A3／S2 首轮第一次 error 详情未保存。

## 5. 历史材料与方法纪律

Dify＋Ollama、Qwen2.5、AutoDL 云边链路和 `docs/decisions/` 中的 ADR 保留为 HISTORICAL_NOT_REVIEWED。旧“混合检索区分度 0.01→0.06”、旧 S2 过度推断和旧 S3 成本声称不得继续作为当前成果；对应材料已按清单隔离或由 Git 历史保存。

长期规则：

1. 先提交代码和测试，再生成带来源提交的证据。
2. 原始答案、分数、失败标签和统计结果不得为追求全绿而修改。
3. 无真实 usage 不使用 Token 成本口径，无计费数据不计算货币 ROI。
4. 无原始证据的能力不进入简历；方案、Demo、离线测试和生产经验严格区分。
5. 隔离材料只能用于审计，不得重新复制为当前证据。
