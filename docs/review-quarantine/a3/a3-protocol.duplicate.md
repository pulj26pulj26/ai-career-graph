# A3 多智能体协作协议

## 1. 角色边界
- **ParserAgent（解析者）**：职责是提取 JD 的 JSON 信息。工具：无。输入：纯文本。输出：JSON。
- **CriticAgent（审查者）**：职责是校验 JSON 的准确性。工具：校验规则库。

## 2. 消息 Schema
```json
{
  "sender": "ParserAgent",
  "receiver": "CriticAgent",
  "action": "review",
  "payload": {
    "extracted_skills": ["Ontology", "Agent"],
    "confidence": 0.85
  }
}
若 CriticAgent 返回 action: "retry"，ParserAgent 必须重试。
