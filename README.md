# AI Career Graph

以 GitHub 为原生证据载体的 AI 职业岗位图谱与自动化能力审查引擎：用真实代码、日志、实验、原始响应和工程决策证明能力，而不是用课程证书、静态 README 或不可复现指标包装能力。

当前分支为 `evidence-v0.1.1`。六节点最终均为 **VERIFIED**：A2、S1、S3 一次审查通过；A1、A3、S2 在第二次尝试后通过。VERIFIED 只表示当前证据通过最终审查，不代表生产可用性、模型质量或一次通过。

首轮报告：`docs/acceptance/report.json`，提交 `0ea2c36c2c4adc836c233428fc0efbdb0ba7df2c`，SHA256 `aac86526a64340c56c53cc783dd4a8d821d2ee6a85d6c9fe018442abe374e044`，原样保留 5 VERIFIED＋A1 WARN。A1 单独复核报告：`docs/acceptance/a1_rerun.json`，提交 `60180f70acbe3cdaf727895f099c4c1d7c48053c`，SHA256 `5c55e3dea3d710e3d5198d406de35141c4b6af00d418b3ae6b6b0d79efbf964f`。A1 第一次因非法 uncertainty 评分返回 error，第二次通过；A3 和 S2 的首轮第一次 error 详情未保存。

## 1. 当前证据状态

| 节点 | 当前状态 | 主要证据 | 代码／证据来源 | 能证明什么，不能证明什么 |
|---|---|---|---|---|
| A1 Agent 任务编排与工具调用 | VERIFIED（第 2 次尝试） | `docs/evidence/a1_trace_log.txt`；`docs/acceptance/a1_rerun.json` | 代码 `2b55565`；证据 `e26fb77`；复核 `60180f7` | 顺序编排、工具注册、重试与降级证据通过最终复核；不证明生产可用性 |
| A2 Agent 可靠性设计与评估 | VERIFIED | `docs/evidence/a2_fault_injection_audit.json`；首轮报告 A2 项 | 代码 `2b55565`、`666f425`；证据 `e26fb77`；审查 `0ea2c36` | 六场景故障注入通过最终复核；Token 是测试值，不是 API usage |
| A3 多 Agent 协作与协议设计 | VERIFIED（第 2 次尝试） | `docs/evidence/a3_collab_log.txt`、`docs/evidence/a3_collab_fail_log.txt`；首轮报告 A3 项 | 代码 `6a0e18f`；证据 `beb95bc`；审查 `0ea2c36` | 严格消息契约、冲突恢复和人工复核退出通过最终复核；不证明 LLM 语义质量 |
| S1 RAG 与 LLM 应用评估 | VERIFIED | `docs/evidence/s1_eval_report.json`、`docs/evidence/s1_generation_eval.json`；首轮报告 S1 项 | 代码 `c353648`；证据 `f8c85b8`；审查 `0ea2c36` | 六样本真实评估流水线通过复核；不能外推为开放领域质量 |
| S2 实验设计与因果推断 | VERIFIED（第 2 次尝试） | `docs/evidence/s2_experiment_raw.json`、`docs/evidence/s2_final_report.md`；首轮报告 S2 项 | 代码 `e4770bd`；证据 `5e5c15f`；审查 `0ea2c36` | 42 次完整真实调用与配对统计通过最终复核；未检出差异不代表等效 |
| S3 面向业务决策的建模与沟通 | VERIFIED | `docs/s3_business_memo.md`；首轮报告 S3 项 | 决策 `5388962`；依据 `5e5c15f`；审查 `0ea2c36` | 数据到决策建议的可追溯链路通过复核；不证明生产收益 |

状态定义和未实现能力见 [`evidence-status.md`](evidence-status.md)，完整证据矩阵见 [`PROOF_OF_WORK.md`](PROOF_OF_WORK.md)，限制声明见 [`docs/acceptance/limitations.md`](docs/acceptance/limitations.md)。

## 2. 系统架构

```mermaid
flowchart LR
    User["提交代码、日志或实验"] --> Console["Streamlit 控制台"]
    User --> Checker["EvidenceChecker"]
    Graph["nodes.yaml / rules.yaml"] --> Rules["Rule Engine"]
    Edges["edges.yaml：M1—M4 证据迁移边"] --> Checker
    Checker --> Harness["AIHarness：凭据、模型配置、异常与 usage 边界"]
    Harness --> DeepSeek["DeepSeek API"]
    Harness --> Claude["Claude 兼容 API"]
    Checker --> Review["结构化五字段审查结果"]
    Review --> Rules
    Rules --> Gate["并行限制、前置预警、证据与经验矢量门禁"]
    Gate --> State["真实 session_state.active_nodes"]
    Evidence["Git 提交、原始响应、Trace、统计报告"] --> Checker
```

两个容易混淆的概念已经分离：

- `graph/nodes.yaml` 的 `prerequisites` 才是节点前置关系。strong 前置采用 `warn_and_allow`，moderate 按规则允许；前置预警不等同于证据门禁。
- `graph/edges.yaml` 的 M1—M4 是证据迁移边，不要求来源节点先被标记为 VERIFIED，也不构成额外的前置阻断。

## 3. 核心实现

| 模块 | 入口 | 当前职责 |
|---|---|---|
| 图谱定义与校验 | `graph/`、`scripts/validate.py` | 节点、前置、迁移边、规则与 Schema 校验 |
| 规则引擎 | `scripts/rule_engine.py` | 并行限制、前置预警、证据和经验矢量门禁 |
| 证据审查 | `scripts/evidence_checker.py` | 强制 status、reason、missing_signals、evidence_anchors、experience_vector 五字段契约 |
| 模型网关 | `scripts/harness.py` | 显式 `.env`、懒加载客户端、环境模型配置、SDK 零内部重试、异常脱敏、真实 usage |
| Agent 工作流 | `scripts/agent_workflow.py` | 工具读取、外层重试、语义损失中止、备用模型降级、SRE 聚合 |
| 多 Agent 协议 | `scripts/multi_agent_protocol.py` | Parser／Critic 职责分离、严格消息 Schema、有限重解析、人工复核 |
| S1 评估 | `scripts/s1_rag_pipeline.py` | DeepSeek 生成与评审，硅基流动 `BAAI/bge-m3` Embedding，失败样本保留 |
| S2 实验 | `experiments/run_s2_jd_experiment.py`、`scripts/s2_statistics.py` | 固定种子、逐 JD 与 repetition 打乱 A/B、原始响应、配对统计、离线复核 |
| 控制台 | `web_console.py` | 所有门禁通过后写入真实 `st.session_state.active_nodes` |

### A1 编排策略：顺序，而非路由或并行

当前任务链路是“读取文件 → 构造总结 Prompt → 调用模型”。后一步依赖前一步输出，存在严格的数据依赖屏障，因此选择**顺序编排**。当前没有需要分类到不同执行链的分支，路由只会增加不必要的策略复杂度；也没有可以独立执行的模型任务，并行无法消除下游对上游输入的依赖。

该取舍同时存在于 `docs/a1-orchestration-design.md` 和历史提交 `cd272a207d4e926f898e59725e627de6c8bbb303`。验收时通过 `README.md` 与 `docs/evidence/git_history.txt` 同时挂载代码说明和真实 commit message，避免只提交结果性提交描述。

### Harness 调用边界

- `AIHarness()` 初始化不读取或打印 Key，也不创建客户端；只有实际调用对应提供方时才检查凭据并创建客户端。
- 不再使用 dummy Key。缺少 `DEEPSEEK_API_KEY` 或 `CLAUDE_API_KEY` 时，在请求前抛出 `ConfigurationError`。
- 模型由 `DEEPSEEK_MODEL`、`CLAUDE_MODEL` 配置；默认值只保留兼容性，不代表提供方当前可用型号承诺。
- OpenAI SDK 固定 `max_retries=0`。`ProductionAgentWorkflow` 调用 Harness 时每次只尝试一次，跨次重试由 Workflow 外层控制。
- `ask_deepseek`／`ask_claude` 返回 `(答案, response.usage.total_tokens)`。缺失真实 usage 时失败关闭，不再把 `len(prompt) // 4` 当成真实用量。
- `len(prompt) // 4` 仅保留为调用前预算拦截启发式，不进入 API usage、成本或实验统计。
- 对外异常只保留类型和 HTTP 状态等安全信息，不复制完整 SDK 异常、请求头或凭据。

Key 只能放在本地 `.env` 或当前 shell 环境，不得写入 Git、报告、命令行或聊天记录。

## 4. 离线复核

在仓库根目录、现有已验证虚拟环境中执行：

```bash
python scripts/validate.py
python -m pytest -q
python scripts/s1_rag_pipeline.py --validate-data
```

这些命令使用测试替身或本地数据，不需要模型 Key，不访问外部模型服务。依赖以 `requirements.txt` 为准；当前收尾不随意改变已经通过回归的版本。

`pytest.ini` 将默认收集范围限制为 `tests/`，并排除 `docs/review-quarantine/`。隔离区保存的是仅供审计的历史材料，其中旧测试可能写入原证据路径，绝不能被全量回归执行。复核时可先运行 `python -m pytest --collect-only -q`，确认收集输出不包含隔离区路径。

六节点 `scripts/run_acceptance.py` 的真实执行不属于离线复核：它会调用 DeepSeek，并覆盖写入 `docs/acceptance/report.json`。首轮报告已经冻结提交；后续 A1 单独复核必须写入独立报告，不能覆盖首轮结果。任何 VERIFIED 升级都必须由对应真实报告支持。

## 5. 当前真实结果

### S1：六样本 RAG 与生成评估

当前提供方是 **DeepSeek API＋硅基流动 `BAAI/bge-m3`**，不是旧 Dify＋Ollama 链路。

| 检索模式 | Recall@3 | MRR@3 |
|---|---:|---:|
| 纯向量 | 1.0 | 0.8888888889 |
| 混合检索 | 1.0 | 0.8888888889 |

![S1 检索指标：纯向量与混合检索](docs/assets/retrieval-metrics.png)

两种检索在六个查询上的逐样本名次一致，当前没有观察到混合检索收益。生成成功 6/6，Faithfulness 和 Answer Relevance 平均均为 5.0，Required Fact Coverage 平均为 0.9166666667。

Q01 的 `required_fact_missing` 标签保留：人工复核认为答案语义完整，这是字面事实覆盖指标的误报，不通过修改答案、分数或标签来追求全绿。LLM-as-a-Judge 也不是绝对真值。

复核入口：

- [`docs/s1-retrieval-tuning-log.md`](docs/s1-retrieval-tuning-log.md)
- [`docs/s1-generation-metrics.md`](docs/s1-generation-metrics.md)
- [`docs/evidence/s1_eval_report.json`](docs/evidence/s1_eval_report.json)

### S2：42 次真实调用与配对实验

七份 JD 是独立实验单位；每份 JD 的 A／B 各重复三次，共 42 次真实 DeepSeek 调用，42/42 成功。逐“JD × repetition”打乱 A/B 顺序，先对每份 JD 的重复结果取均值，再进行双侧配对 t 检验。

| 指标 | 当前结果 |
|---|---:|
| 均值差 B−A | −0.2380952381 |
| p | 0.8932479463 |
| 95% CI | [−4.3997651765，3.9235747003] |
| 有符号 Cohen's dz | −0.0529117811 |
| 结论 | 当前样本未检出差异 |

p＞0.05 不证明 A/B 等效。当前未执行 TOST 或非劣效检验，且 B 同时改变长度、角色和约束，不能识别单因素因果效应。失败或非法响应不会被补成 0 分；数据不完整时输出 `incomplete`，不输出推断统计。

### S3：由证据约束决策，而不是夸大 ROI

当前业务使用者假设是未来需要安排学习优先级的求职者；本轮没有真实求职者或生产流量。当前决策者是项目维护者／技术管理者，要决定的是是否投入下一轮人工效度验证，而不是是否直接全量上线。

真实 usage 显示：A 总 Token 为 7,262，B 为 8,349，A 减少约 13.02%。这只是本次 42 次调用的总 Token 减少，不是实际货币成本或年化 ROI。

当前建议是：**把 A 作为下一轮人工效度验证的低成本候选基线，保留 B 作为对照；不据此请求生产全量采用。** 完整决策边界见 [`docs/s3_business_memo.md`](docs/s3_business_memo.md)。

## 6. Web 控制台

![Web Console Demo](docs/assets/web_console_demo.png)

控制台展示节点、规则与激活过程。只有并行限制、重复激活、证据门禁和经验矢量门禁全部通过后，才追加到真实 `st.session_state.active_nodes`。本地启动：

```bash
streamlit run web_console.py
```

启动控制台本身不需要调用模型；实际证据审查仍需对应模型配置，并受上述 Harness 边界约束。

## 7. 历史材料与未实现能力

Dify＋Ollama、Qwen2.5、AutoDL 云边链路以及旧“混合检索区分度 0.01→0.06”均属于 **HISTORICAL_NOT_REVIEWED**。它们不是当前 S1 提供方，也不是当前量化结论。AI 职业图谱教练 Dify 应用不再是 A3 证据；A3 当前只使用本仓库的双 Agent 协议、测试与真实协作日志。

[`docs/decisions/`](docs/decisions/) 中的 ADR 用于保留历史架构决策，不自动代表当前轮次已复核或节点已通关。

分层记忆、FastAPI 模型服务化、并发压测、生产监控告警、自动回滚仍属 PLANNED；大型高并发生产系统运维属于 KNOWN_GAP。方案、Demo 与离线测试均不写成生产经验。

## 8. 仓库导航

```text
graph/                    图谱、前置、迁移边与规则
scripts/                  规则、审查、Harness、工作流与评估代码
experiments/              S2 真实实验执行与离线复核
evaluation/               版本化评估集、实验配置与七份 JD
docs/evidence/            当前证据；隔离材料不得重新挂载
docs/review-quarantine/   可逆隔离副本及哈希清单
docs/acceptance/          两份冻结验收报告与限制声明
tests/                    离线行为与契约回归
PROOF_OF_WORK.md          六节点证据矩阵与可用口径
evidence-status.md        状态定义与能力边界
```
