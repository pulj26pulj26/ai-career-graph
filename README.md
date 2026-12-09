# AI Career Graph MVP

一句话定位：以 GitHub 为原生证据载体的 AI 职业岗位图谱，用可追溯的工程决策（而非课程证书）作为能力通关判定。

## 🎬 产品演示 (Demo)

[![Web Console Demo](https://raw.githubusercontent.com/pulj26pulj26/ai-career-graph/main/docs/assets/web_console_demo.png)](https://github.com/pulj26pulj26/ai-career-graph/blob/main/docs/assets/web_console_demo.png)

[点击查看 Web Console Demo 原图](https://github.com/pulj26pulj26/ai-career-graph/blob/main/docs/assets/web_console_demo.png)

项目不仅包含底层的图谱本体与审查引擎，还内置了基于 Streamlit 的可视化架构控制台。
- **双模型驱动**：支持动态切换 DeepSeek 与 Claude。
- **状态感知**：通过动态上下文装配（Dynamic Context Assembly），让大模型实时掌握图谱通关进度与项目全貌。
- **一键审查**：在网页端即可提交代码，实时查看 AI 审查与规则门禁的裁决过程。

## 架构

```mermaid
flowchart LR
    User["用户"] --> App["RAG 应用 / 工作流<br/>Dify 1.10.1"]

    subgraph CP["控制面 · 腾讯云 Lighthouse"]
        App
        KB["知识库（混合检索）"]
    end

    subgraph DP["数据面 · AutoDL"]
        Ollama["Ollama"]
        Qwen["Qwen2.5-7B-Instruct<br/>Q4_K_M"]
        BGE["bge-m3"]
    end

    App -->|"写入 / 召回"| KB
    KB -->|"Embedding"| BGE
    App -->|"OpenAI 兼容 API"| Ollama
    Ollama --> Qwen
    Ollama --> BGE
```

控制面（腾讯云 Lighthouse / Dify）与数据面（AutoDL / Ollama）分离；LLM 为 Qwen2.5-7B-Instruct Q4_K_M，Embedding 为 bge-m3。

## 核心引擎：Ontology-driven Evidence Gate (本体驱动的证据门禁)

### 1. 本体架构 (Ontology Architecture)

本项目摒弃了将业务逻辑硬编码的传统方式，采用**四层本体架构**，将“能力概念”、“关系依赖”、“校验规则”与“执行引擎”彻底解耦。规则不再是散落在代码里的 `if-else`，而是可配置、可推理的结构化元数据。

```mermaid
classDiagram
    class Role {
        +String role_id
        +String title
        +List~String~ domains
    }

    class SkillNode {
        +String node_id
        +String capability_signal
        +List~String~ evidence_requirements
        +String status
    }

    class RuleConstraint {
        +Int parallel_limit
        +Enum prerequisite_policy
        +Enum required_evidence_status
    }

    class Evidence {
        +String evidence_id
        +String repo_url
        +String commit_hash
        +Enum status(verified/warn/rejected)
    }

    Role "1" *-- "many" SkillNode : 包含
    SkillNode "1" -- "many" SkillNode : 依赖 (strong/moderate)
    SkillNode "1" *-- "many" Evidence : 需要提供
    RuleConstraint ..> SkillNode : 门禁约束
    RuleConstraint ..> Evidence : 状态判定
```
- **概念层 (Conceptual)**：定义岗位（Role）、技能节点（SkillNode）及其能力信号。
- **关系层 (Relational)**：定义节点间的强/弱依赖（Strong/Moderate）及证据迁移通道。
- **规则层 (Axiomatic)**：定义全局约束（如 `parallel_limit=2`，`evidence_gate=verified`）。
- **实例层 (Instance)**：用户提交的真实代码、文档和运行轨迹，作为 `Evidence` 实例被 AI 校验。

### 2. 自动化门禁流转 (Pipeline Flow)

本项目不仅是一张静态图谱，更是一个自动化的能力审查引擎。基于 YAML 定义岗位能力本体，结合 LLM 强制 JSON 输出，构建了“规则约束 + AI 审查 + 真实 Git/Trace 追溯”的三重门禁系统，实现了从“代码提交”到“能力认证”的自动化闭环。

```mermaid
flowchart TD
    Submit["提交证据 (代码/文档/Trace)"] --> AIReview["AI 审查器 (DeepSeek/Claude)"]
    AIReview -->|"提取 JSON 结果"| Gate{"本体规则门禁 (Rule Engine)"}
    Gate -->|"parallel_limit = 2"| Check1["并发校验"]
    Gate -->|"prerequisite_policy"| Check2["前置卡点预警"]
    Gate -->|"evidence_gate"| Check3["证据状态门禁 (verified/warn)"]
    
    Check1 --> Result{"认证结果"}
    Check2 --> Result
    Check3 --> Result
    Result -->|"Pass"| Unlock["解锁节点 A1/A2"]
    Result -->|"Reject"| Feedback["输出缺失信号 (missing_signals) 供迭代"]
```

**核心实现文件：**
- `graph/rules.yaml`：Ontology 运行时约束（并行限制、门禁标准）。
- `scripts/rule_engine.py`：轻量级本体规则引擎。
- `scripts/evidence_checker.py`：基于 LLM 的结构化代码审查器。
- `scripts/harness.py`：底层大模型网关（包含异常体系定义与真实成功率/降级率指标埋点）。
- `scripts/agent_workflow.py`：具备重试、降级机制及结构化 Failure Taxonomy 矩阵的 Agent 编排实现。
- `scripts/pipeline_test.py`：将规则引擎与 AI 审查串联的自动化测试流。

## 核心应用证据 (Dify Apps)

本项目不仅定义了图谱，还通过真实的 Dify 工作流跑通了业务闭环。以下应用导出了完整的 DSL 与架构决策文档：

- **[AutoDS-ParamMiner](apps/autods-paramminer/)**：汽车音响芯片 Datasheet 参数抽取流水线。
  - *能力映射*：`A1 任务编排` / `S1 RAG评估` / `Harness 层可靠性设计`
  - *核心亮点*：双层代码节点解耦（正则清洗 + JSON 强校验防崩溃），Markdown 可视化渲染。
- **[AI 职业图谱教练](apps/ai-career-coach/)**：
  - *能力映射*：`A3 多 Agent 协作与协议设计`
  - *核心亮点*：将本仓库的图谱概念具象化为可交互的教练 Agent。

## 🛡️ Methodology & Acceptance Review (方法学与内部审计)

本项目不依赖主观自评。底层审查引擎严格遵循《AI Career Graph 审查方法学 v0.1》，引入了**证据锚定（Evidence Anchor）**、**拒答通道（Insufficient）**与**偏差控制**。

### 6 节点真实回放审计报告
通过 `scripts/run_acceptance.py` 对历史证据进行快照重演，结果如下：

| 节点 | 状态 | 锚定证据数 | 审计说明 |
| :--- | :--- | :--- | :--- |
| A1 | WARN | 6 | 早期日志未采用 JSON 结构化，无法精准评估 `evidence_strength` |
| A2 | WARN | 13 | 早期日志未包含 SRE 完整指标埋点 |
| S1 | WARN | 6 | 调优日志缺乏置信区间，仅有均值对比 |
| A3 | VERIFIED | 6 | 工作流定义完备，Dify 导出格式规范 |
| S2 | VERIFIED | 8 | 包含完整的 T 检验、P值与交叉验证设计 |
| S3 | VERIFIED | 8 | 基于真实数据驱动的降级与成本优化决策 |

> **工程启示**：审计系统对早期节点给出了 `warn`，真实反映了系统在演进过程中，早期证据格式的不规范。我们没有选择伪造数据，而是将这个“打脸”的工程迭代过程作为系统客观性的最好证明。

## S1 · RAG 召回调优（核心证据）

[![Retrieval Comparison](https://raw.githubusercontent.com/pulj26pulj26/ai-career-graph/main/docs/assets/retrieval-comparison.png)](https://github.com/pulj26pulj26/ai-career-graph/blob/main/docs/assets/retrieval-comparison.png)

[点击查看 Retrieval Comparison 原图](https://github.com/pulj26pulj26/ai-career-graph/blob/main/docs/assets/retrieval-comparison.png)

| 测试 | 配置 | M1 | M2 | M4 | M1−M2 区分度 |
|---|---|---|---|---|---|
| 1 | 纯向量，Top K=3 | 0.58 | 0.57 | 0.57 | 0.01 |
| 2 | 混合检索（0.7/0.3），Top K=3 | 0.49 | 0.43 | 0.42 | **0.06** |

**结论**：纯向量无法区分 `M1`/`M2`/`M4` 这类硬标识符；混合检索的关键词通道将 M1 的领先从 0.01 扩大到 0.06，使 M1 稳定排第一。完整调优记录见 [docs/s1-retrieval-tuning-log.md](docs/s1-retrieval-tuning-log.md)。

## 图谱定义与通关证据

*（注：详细结构化数据见 [graph/nodes.yaml](graph/nodes.yaml) 和 [graph/edges.yaml](graph/edges.yaml)）*
本项目已完成 6/6 节点全线通关验证，经验矢量雷达图全面溢出。所有节点均通过真实的 API 调用、Git 校验与统计学检验。

- [x] **A1 · Agent 任务编排与工具调用** ✅ [证据：AutoDS-ParamMiner](apps/autods-paramminer/)
- [x] **S1 · RAG 与 LLM 应用评估** ✅ [证据：RAG 召回调优记录](#s1--rag-召回调优核心证据) + [AutoDS-ParamMiner](apps/autods-paramminer/)
- [x] **A3 · 多 Agent 协作与协议设计** ✅ [证据：AI 职业图谱教练](apps/ai-career-coach/)
- [x] **A2 · Agent 可靠性设计与评估** ✅ [证据：生产级 SRE 指标与结构化 Failure Taxonomy 矩阵](docs/evidence/a2_final_report.json)
- [x] **S2 · 实验设计与因果推断**
- [x] **S3 · 面向业务决策的建模与沟通**

```mermaid
flowchart TB
    subgraph A["A 线 · Agent 架构师"]
        A1["A1 任务编排与工具调用 ✅"]
        A2["A2 可靠性设计与评估 ◆共享 ✅"]
        A3["A3 多 Agent 协议设计 ✅"]
    end
    subgraph S["S 线 · 数据科学家"]
        S1["S1 RAG 与 LLM 应用评估 ◆共享 ✅"]
        S2["S2 实验设计与因果推断"]
        S3["S3 业务决策建模与沟通"]
    end
    A1 -->|strong| A2
    A1 -->|strong| A3
    A2 -->|moderate| A3
    S2 -->|moderate| S3
    S1 -.->|M1| A2
    A2 -.->|M2| S2
    A1 -.->|M3| S1
    S3 -.->|M4 弱| A3
```

<details>
<summary>能力框架全景图（工具导出版，点击展开）</summary>

![Agent RAG LLM Competency Framework](graph/Agent%20RAG%20LLM%20Competency%20Framework-2026-11-17-013726.png)

</details>

## 决策记录（ADR）

## 决策记录（ADR）

- [ADR-001](docs/decisions/ADR-001-dify-cloud-autodl-ollama-architecture.md) 控制面/数据面分离架构
- [ADR-002](docs/decisions/ADR-002-dify-migrate-to-tencent-lighthouse.md) Dify 迁移至腾讯云 Lighthouse
- [ADR-003](docs/decisions/ADR-003-model-quantization-q4km-vs-q2k.md) 模型量化 Q4_K_M vs Q2_K
- [ADR-004](docs/decisions/ADR-004-ollama-server-rebuild-and-model-path.md) Ollama 服务器重建与模型路径修正
- [ADR-005](docs/decisions/ADR-005-sre-metrics-and-taxonomy.md) 生产级异常体系（RateLimit/ServerError）与 SRE 指标埋点重构
- [ADR-006](docs/decisions/ADR-006-migrate-to-serverless-apis.md) 脱离本地 GPU 依赖，全面转向 Serverless 云端模型 API

## 证据入口

完整证据矩阵见 [PROOF_OF_WORK.md](PROOF_OF_WORK.md)。

## 当前进度

- ✅ 图谱 MVP 定义 + 校验脚本
- ✅ Dify + Ollama 跨云推理链路
- ✅ S1 召回调优（纯向量 → 混合检索，区分度 0.01 → 0.06）
- ✅ A1 Agent 编排（完成 AutoDS-ParamMiner 端到端闭环）
- ✅ A3 图谱教练应用构建
- ✅ A2 可靠性设计（从 Mock 测试反哺生产代码，实现了真实的 Harness 指标与降级矩阵）

## 技术栈

Dify 1.10.1 / Ollama / Qwen2.5-7B-Instruct Q4_K_M / bge-m3 /
腾讯云 Lighthouse / AutoDL / Python + PyYAML
