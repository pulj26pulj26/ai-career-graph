# A3：双 Agent 协作与协议设计

## 1. 证据边界

本节点当前实现是一个**离线、确定性的双 Agent 协议靶子**，用于验证消息契约、职责边界、冲突检测、有限重解析和失败退出。

- `ParserAgent` 使用受控词表和大小写不敏感的字面匹配提取技能，不调用 RAG 或外部 API。
- `CriticAgent` 使用显式配置的 `required_skills` 审查解析结果，不执行文本解析。
- 三个受控场景证明代码行为，不证明语义理解质量、模型质量、生产可用性或协作性能。
- 所有运行均生成真实 UTC 时间和随机 UUID；测试可注入时钟与 ID 工厂，正式审计不使用固定时间戳。

## 2. 角色职责边界

| 组件 | 输入 | 职责 | 明确不负责 |
|---|---|---|---|
| `ParserAgent` | JD 原文、补充上下文、受控技能词表 | 生成 `review_skills`，报告字面提取结果与尝试次数 | 不判断技能是否满足岗位要求 |
| `CriticAgent` | `review_skills`、显式必需技能集合 | 检测缺失技能，返回 `request_reparse` 或 `accept`；无法满足时生成 `human_review` | 不修改 Parser 的文本或伪造提取结果 |
| `MultiAgentCollaboration` | 两个 Agent、重解析上限 | 保存完整 Trace，控制有限状态流转 | 不作为第三个 Agent，不绕过 Critic 接受结果 |

Critic 是无隐式会话状态的规则审查器。`request_reparse` 自身携带 `jd_id` 和 `attempt`，转人工复核不需要依赖上一次调用的私有变量。

## 3. 消息信封 Schema

所有消息必须且只能包含以下七个顶层字段：

| 字段 | 类型与约束 |
|---|---|
| `trace_id` | 标准 UUID；同一次协作的所有消息保持一致 |
| `message_id` | 标准 UUID；同一 Trace 内不得重复 |
| `sender` | `ParserAgent` 或 `CriticAgent` |
| `receiver` | `ParserAgent` 或 `CriticAgent` |
| `action` | 下表四种动作之一 |
| `payload` | 与 action 对应的严格 JSON object；拒绝缺失和额外字段 |
| `timestamp_utc` | 带时区的 ISO 8601 时间，读取后统一规范化为 UTC |

允许的消息方向：

| action | 方向 | payload 必填字段 |
|---|---|---|
| `review_skills` | Parser → Critic | `jd_id`、`extracted_skills`、`attempt` |
| `request_reparse` | Critic → Parser | `jd_id`、`missing_skills`、`reason`、`attempt` |
| `accept` | Critic → Parser | `jd_id`、`validated_skills`、`reparse_count` |
| `human_review` | Critic → Parser | `jd_id`、`missing_skills`、`reason`、`reparse_count` |

`extracted_skills` 可以是空数组，使“没有提取到技能”成为可审查结果；其余技能数组必须非空。所有技能数组不得包含空字符串或重复项。`attempt` 与 `reparse_count` 必须是非负整数，`bool` 不被当作整数接受。

下面只是 Schema 示例，不是运行证据：

```json
{
  "trace_id": "00000000-0000-0000-0000-000000000064",
  "message_id": "00000000-0000-0000-0000-000000000065",
  "sender": "ParserAgent",
  "receiver": "CriticAgent",
  "action": "review_skills",
  "payload": {
    "jd_id": "jd-example",
    "extracted_skills": ["Python", "Agent"],
    "attempt": 0
  },
  "timestamp_utc": "2026-12-24T10:00:00+00:00"
}
```

`AgentMessage.from_json()` 会重新执行完整校验。非法 JSON、重复 JSON key、未知角色、错误路由、无时区时间、非法 UUID、额外字段和非法 payload 都会抛出 `MessageValidationError`，不会被静默修正后继续使用。

## 4. 协作状态与冲突消解

正常路径：

```text
Parser 解析
  -> Critic 审查
  -> accept
  -> success
```

可恢复冲突路径：

```text
Parser 第 0 次解析
  -> Critic 发现缺失技能并返回 request_reparse
  -> Parser 合并调用方提供的补充上下文，第 1 次重解析
  -> Critic 重新审查
  -> accept
  -> success
```

不可恢复冲突路径：

```text
Parser 解析 / 重解析
  -> Critic 仍发现缺失技能
  -> 没有补充上下文，或达到 max_reparse
  -> human_review
```

默认 `max_reparse=1`，代码只允许配置为 0—2 的整数。没有补充上下文时直接转人工复核，避免空重试。`human_review` 不是成功状态，不得写入 `validated_skills`，也不得为了“全绿”而改写成 `accept`。

## 5. 受控场景与日志对应关系

| 场景 | 预期结果 | 写入文件 |
|---|---|---|
| `direct_success` | 两条消息直接完成，`success` | `docs/evidence/a3_collab_log.txt` |
| `conflict_resolved` | 一次冲突、一次重解析后恢复，`success` | `docs/evidence/a3_collab_log.txt` |
| `conflict_unresolved` | 一次重解析后仍缺 `Foundry`，`human_review` | `docs/evidence/a3_collab_fail_log.txt` |

两份日志均为带缩进的 JSON 文本，保存完整消息链、逐条断言、来源提交、来源文件 SHA256 和证据边界。审计器先运行并复核全部场景；任何状态、消息顺序、Trace、消息 ID、Schema 或重解析次数漂移都会抛出 `AssertionError`，不会写出“PASS”日志。

正式生成命令：

```bash
python scripts/run_a3_audit.py
```

正式生成前必须先提交本节点的代码、测试和协议文档。若来源文件未进入 Git、存在未提交修改，或当前目录没有可用 HEAD，脚本会停止。测试临时目录可以显式关闭该检查，但由此产生的 `source_commit=unknown` 文件只是测试产物，不得作为正式通关证据。

## 6. 离线验证入口

```bash
python -m pytest tests/test_a3_collaboration.py tests/test_a3_conflict.py -q
```

测试覆盖正常协作、真实冲突检测、补充上下文后的恢复、未解决冲突、无补充上下文短路、重试上限、Schema 往返、非法输入、时钟与 ID 注入、日志原子写入、行为篡改拦截，以及正式来源提交和洁净工作区检查。

## 7. 文档正典与局限

本文件是 A3 唯一协议正典。旧 `docs/a3-protocol.md` 与误放在 `tests/a3-protocol.md` 的重复说明应移除，避免角色、字段和重试规则继续分叉。

当前局限：

1. 字面匹配可能漏掉同义表达，也可能产生子串误匹配；这里验证的是协议和冲突流程，不是信息抽取效果。
2. `required_skills` 是受控输入，不是从真实岗位图谱自动推导的结果。
3. 当前为单进程顺序执行，未验证并发、持久化消息队列、网络重试、超时或分布式幂等。
4. 日志中的 UUID 和 UTC 时间证明每次运行真实发生，不证明其内容来自真实 LLM；本实现明确没有 LLM 调用。
