# ADR-007: 脱离本地 GPU 依赖，全面转向 Serverless 云端模型 API

## 背景
原数据面采用 AutoDL 部署 Ollama + Qwen2.5-7B 及 bge-m3。近期由于算力平台资源枯竭及成本考量，本地推理环境无法持续保障，导致 Dify 控制面的 RAG 与 Agent 应用不可用。

## 决策
1. **LLM 推理**：从本地 Qwen2.5 切换至 DeepSeek 官方云端 API (`deepseek-flash`)，兼顾极高性价比与生成质量。
2. **Embedding 推理**：从本地 bge-m3 容器切换至云端 OpenAI 兼容 API (`BAAI/bge-m3`)。
3. **应用层**：保持 Dify 的 Prompt 编排与工作流逻辑完全不动，实现“业务与底层算力解耦”。

## 影响
- **正面**：彻底摆脱了 GPU 服务器到期的可用性风险；推理延迟大幅降低（从本地 Ollama 的数十秒缩短至云端秒级）；免去模型运维成本；验证了系统架构的**“模型无关性（Model-Agnostic）”**。
- **负面**：依赖公网网络。但 Dify 的重试机制与我们在 Harness 层的兜底逻辑（A2 节点的 SRE 设计）足以覆盖此风险。

## 数据重建
因 Embedding 模型服务商变更，重新对测试知识库进行了 Re-index（向量重构），耗时 X 分钟，RAG 检索链路恢复正常。
