# AI Career Graph 项目上下文

## 1. 定位与当前状态

AI Career Graph 是以 GitHub 为原生证据载体的 AI 职业岗位图谱与自动化能力审查引擎。能力声称必须能回溯到代码、日志、实验、原始响应、统计结果和工程决策，不能用课程证书、静态 README、随机分数或不可复现结果替代。

当前工作分支：`evidence-v0.1.1`。六节点最终均为 **VERIFIED**，其中 A1、A3、S2 在第二次尝试后通过。首轮报告提交为 `0ea2c36`，保留 5 VERIFIED＋A1 WARN；A1 单独复核报告提交为 `60180f70acbe3cdaf727895f099c4c1d7c48053c`。VERIFIED 不代表生产能力或一次审查通过。

## 2. 当前技术架构

- 图谱本体：`graph/nodes.yaml`、`graph/edges.yaml`、`graph/rules.yaml`、`graph/experience_vector.yaml`。
- 规则与审查：`scripts/rule_engine.py`、`scripts/evidence_checker.py`。
- 模型网关：`scripts/harness.py`，使用 OpenAI 兼容客户端连接 DeepSeek 与 Claude 兼容端点。
- Agent 工作流：`scripts/agent_workflow.py`，负责工具读取、外层重试、SemanticLoss 中止、备用模型降级与 SRE 指标聚合。
- 多 Agent 协议：`scripts/multi_agent_protocol.py`，ParserAgent 与 CriticAgent 使用严格消息 Schema、真实 UTC 时间和 UUID。
- RAG 评估：`scripts/s1_rag_pipeline.py`，DeepSeek 负责生成与评审，硅基流动 `BAAI/bge-m3` 负责 1024 维 Embedding。
- 实验与统计：`experiments/run_s2_jd_experiment.py`、`scripts/s2_statistics.py`。
- 可视化：`web_console.py`，使用真实 `st.session_state.active_nodes`，所有门禁通过后才写入激活状态。

`nodes.yaml` 的 `prerequisites` 是前置关系；`edges.yaml` 的 M1—M4 是证据迁移边。strong 前置只预警并允许，moderate 按规则允许；证据门禁只检查目标节点自身证据。

## 3. 六节点证据入口

| 节点 | 状态 | 当前证据 | 来源 |
|---|---|---|---|
| A1 | VERIFIED（第 2 次尝试） | `docs/evidence/a1_trace_log.txt`；`docs/acceptance/a1_rerun.json` | 证据 `e26fb77`；复核 `60180f7`；第一次为非法 uncertainty 评分 error |
| A2 | VERIFIED | `docs/evidence/a2_fault_injection_audit.json`；首轮报告 A2 项 | 证据 `e26fb77`；审查 `0ea2c36` |
| A3 | VERIFIED（第 2 次尝试） | `docs/evidence/a3_collab_log.txt`、`a3_collab_fail_log.txt`；首轮报告 A3 项 | 证据 `beb95bc`；审查 `0ea2c36` |
| S1 | VERIFIED | `docs/evidence/s1_eval_report.json`、`s1_generation_eval.json`；首轮报告 S1 项 | 证据 `f8c85b8`；审查 `0ea2c36` |
| S2 | VERIFIED（第 2 次尝试） | `docs/evidence/s2_experiment_raw.json`、`s2_final_report.md`；首轮报告 S2 项 | 证据 `5e5c15f`；审查 `0ea2c36` |
| S3 | VERIFIED | `docs/s3_business_memo.md`；首轮报告 S3 项 | 决策 `5388962`，依据 `5e5c15f`；审查 `0ea2c36` |

详细限制见 `docs/acceptance/limitations.md`，失效材料见 `docs/review-quarantine/`。隔离区文件不得用于通关或简历量化声称。

## 4. 已测结果及其边界

### A1／A2

A1 选择顺序编排而不是路由或并行：读取文件、构造 Prompt 和调用模型存在严格数据依赖，没有独立分支；路由会增加不必要的策略复杂度，并行不能满足下游输入依赖。该决策同时见 README、`docs/a1-orchestration-design.md` 与历史提交 `cd272a207d4e926f898e59725e627de6c8bbb303`。

六个离线确定性故障场景覆盖工具失败、Token 预算、重试、备用模型接管和双模型失败。场景 Token 是脚本化测试值，不是 API usage，不证明生产可用性、模型质量、并发性能或云服务 SLA。

### A3

当前是确定性 Parser／Critic 协议靶子，不调用 LLM 或 RAG。日志证明消息契约、职责分离、有限重解析与人工复核退出，不证明语义抽取效果、分布式持久化或跨进程幂等。

### S1

六个固定查询中，纯向量与混合检索的 Recall@3 均为 1.0、MRR@3 均为 0.8888888889，未观察到混合检索收益。生成成功 6/6；Faithfulness 和 Answer Relevance 平均均为 5.0，Required Fact Coverage 平均为 0.9166666667。Q01 的字面事实覆盖误报与原标签保留。样本很小，LLM-as-a-Judge 不是绝对真值。

### S2／S3

七份独立 JD，A／B 各重复三次，共 42 次真实 DeepSeek 调用且全部成功。均值差 B−A＝−0.2380952381，p＝0.8932479463，95% CI＝[−4.3997651765，3.9235747003]，有符号 dz＝−0.0529117811。只能说当前样本未检出差异，不能证明等效。

A／B 实际总 Token 分别为 7,262／8,349，A 减少约 13.02%。这不是货币成本或年化收益。S3 当前建议是把 A 作为下一轮人工效度验证的低成本候选基线，B 保留对照，不请求直接生产上线。

## 5. Harness 与凭据规则

- `.env` 和 `PROJECT_CONTEXT.md` 均从仓库根目录显式解析，不依赖当前工作目录。
- AIHarness 客户端懒加载，离线导入和初始化不需要凭据；真实调用时缺少对应 Key 会失败关闭。
- 不使用 dummy Key。模型从 `DEEPSEEK_MODEL`、`CLAUDE_MODEL` 读取，Base URL 从对应环境变量读取。
- OpenAI SDK `max_retries=0`；Workflow 调用 Harness 时每次 `max_retries=1`，跨次重试由 Workflow 外层负责。
- 模型返回值中的 `response.usage.total_tokens` 才是真实总 Token；缺失时抛出异常。字符数估算只用于调用前预算拦截，不得进入 usage、成本或实验结论。
- 对外异常不保存完整 SDK 异常文本、请求头或凭据。

API Key 只能放在本地 `.env` 或当前 shell 环境，不得写入 Git、文档、报告、命令行或聊天记录。

## 6. 历史与计划

Dify＋Ollama、Qwen2.5、AutoDL 云边链路和旧“混合检索区分度 0.01→0.06”均为 HISTORICAL_NOT_REVIEWED，不是当前 S1 架构或量化结果。Dify AI 职业教练不是当前 A3 证据。

分层记忆、FastAPI 服务化、并发压测、生产监控告警和自动回滚仍为 PLANNED；大型高并发生产系统运维为 KNOWN_GAP。WeKnora 部署与 Dify 新接入暂缓。

## 7. 当前操作约束

首轮真实验收报告冻结在 `0ea2c36`，A1 单独复核报告冻结在 `60180f7`，均不得覆盖或修改。当前六节点最终均为 VERIFIED；A1、A3、S2 为第二次尝试通过。A1 第一次 error 是非法 uncertainty 评分，已在独立报告中保存；A3 与 S2 首轮第一次 error 详情未保存，不能追溯补写。后续能力变更需要新证据和新审查。最终只推送 `evidence-v0.1.1`，不直接推送 `main`。
