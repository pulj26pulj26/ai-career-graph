# AI Career Graph 项目当前状态与上下文

## 1. 项目定位
以 GitHub 为原生证据载体的 AI 职业岗位图谱。目标是构建一个“自动化的能力审查引擎”，用真实的代码、日志和 Git 记录作为通关凭证。

## 2. 核心架构
- Ontology 规则层：YAML 定义（nodes, edges, rules）。
- 核心引擎：Python 脚本（rule_engine, evidence_checker）。
- Web 界面：基于 Streamlit 搭建的架构控制台，已打通公网访问。

## 3. 当前图谱通关进度
- ✅ A1 · Agent 任务编排与工具调用（已通关）
- ✅ S1 · RAG 与 LLM 应用评估（已通关）
- ✅ A3 · 多 Agent 协作与协议设计（已通关）
- ✅ A2 · Agent 可靠性设计与评估（已通关：重构了真实的 Harness 层指标埋点与失败分类矩阵）
- ✅ S2 · 实验设计与因果推断（已通关：完成带随机化分流与 Monte Carlo 采样的 A/B 测试）
- ⏳ S3 · 面向业务决策的建模与沟通（进行中）

## 4. 技术栈
Python 3.10 / Streamlit / Dify / Ollama / Qwen2.5 / DeepSeek API / Claude API (via Atoms)
