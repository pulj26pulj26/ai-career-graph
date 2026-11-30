# A1 节点通关图解：Agent 是如何“干活”与“自我审查”的？

在 `A1 · Agent 任务编排与工具调用` 节点中，我们不仅实现了一个能自动跑代码的 AI Agent，还给它穿上了“防弹衣（容错机制）”，并设立了“三道安检门（证据审查）”。

---

## 🔄 1. Agent 的干活流程（干活要有条理）

普通的大模型只能“一问一答”，而 Agent 必须能**按顺序调用工具**并**处理突发故障**。

```mermaid
flowchart TD
    Start([接收到任务: 读取并总结文件]) --> Step1[步骤1: 调用静态工具 read_file]
    
    Step1 --读取成功--> Step2[步骤2: 调用大模型生成总结]
    Step1 --文件不存在--> Fallback1[触发降级: 输出安全提示]
    
    Step2 --网络卡顿/大模型超时--> Retry{API层自动重试}
    Retry --重试2次依旧失败--> Fallback2[触发降级: 触发 Agent 级兜底]
    Retry --重试成功--> Done([输出最终结果])
    
    Fallback1 --> Done
    Fallback2 --> Done
```
👨‍💻 简单易懂的介绍：

顺序编排：Agent 知道必须先“读文件”，才能“写总结”。在没有拿到文件内容之前，它是不会去乱叫大模型的。

静态工具注册：就像给工人配了一把固定的螺丝刀（Tool.read_file），不需要每次用的时候临时去造一把，拿起来就能用，既稳定又安全。
## 🛡️ 2. 防崩溃的“双保险”（容错与降级）
大模型 API 经常抽风断连，如果直接报错，整个系统就会崩溃。我们在两个层级设下了防线：
```mermaid
sequenceDiagram
    participant Agent as Agent 编排器
    participant Harness as Harness (API网关)
    participant LLM as 大模型 API

    Agent->>Harness: 请求总结这段文字
    Harness->>LLM: 发送 API 请求 (第1次)
    LLM--xHarness: 超时/网络断开
    Note over Harness: 第一道防线: API层重试机制启动
    Harness->>LLM: 发送 API 请求 (第2次)
    LLM--xHarness: 再次失败
    Note over Harness: 达到最大重试次数，抛出异常！
    Harness-->>Agent: 🚨 抛出 RuntimeError 异常
    Note over Agent: 第二道防线: Agent层捕获异常
    Agent->>Agent: 触发 _fallback() 兜底
    Agent-->>Agent: 返回: "⚠️ [系统降级] 请联系人工"
```
👨‍💻 简单易懂的介绍：

第一道防线（Harness 层）：发现网络断了，网关会自动默默重试两次，给网络一点恢复的机会。

第二道防线（Agent 层）：如果重试两次大模型还是彻底死了，Agent 不会直接报错死机，而是优雅地降级（Fallback），返回一句“系统繁忙，请联系人工”，保证业务流程不中断。
## 🔍 3. 怎么证明我真的做到了？（AI 审查机制）
在系统里，你不能只交一段代码就喊“我通关了”。你的 pipeline_test.py 会像严厉的面试官一样，对你的代码进行三重门禁审查：
```mermaid
flowchart LR
    subgraph 提交证据包
        Code[核心代码 agent_workflow.py]
        Doc[设计文档 说明为什么这么选]
        Trace[带时间戳的失败重试日志]
        Git[真实的 Git Commit 提交记录]
    end

    Code & Doc & Trace & Git --> Gate1
    
    subgraph 三重门禁
        Gate1{门禁一: AI 结构化审查\nDeepSeek 挑刺} -->|输出 verified/warn| Gate2
        Gate2{门禁二: 规则引擎校验\n是否超过2个并发？} -->|通过| Gate3
        Gate3{门禁三: 状态映射\n证据必须是 verified 才能解锁} -->|通过| Unlock[✅ 点亮 A1 节点]
    end

    Gate1 -.->|发现缺失证据| Reject[❌ 驳回：补齐文档或日志]
```
👨‍💻 简单易懂的介绍：

不准自吹自擂：Agent 审查器会强制要求你提交代码、设计文档、带有时间戳的运行日志，以及真实的 Git 提交记录。

AI 无情挑刺：DeepSeek 会像个极其严苛的 P9 架构师一样，仔细阅读你的证据。如果发现你只是“假装重试”或者“没有解释为什么不用并行”，它会直接给你一个 warn 并列出缺失的信号（missing_signals）。

铁面无私的规则：哪怕 AI 给了很高的评价，规则引擎还要做最后一道检查——你的代码到底有没有触发并发限制？只有全部满足，节点才会真正亮起绿灯。
## 💡 架构师面试话术总结
“在 A1 节点的落地中，我实现了一个顺序编排的 Workflow。为了解决大模型 API 不稳定导致的业务中断，我在架构上实现了两级容错：Harness 层负责网络重试，失败后抛出异常；Agent 编排层负责兜底降级，输出安全文本。

为了验证能力，我没有用自评，而是设计了 ‘AI 审查 + 规则引擎’的双重门禁。通过强约束 Prompt 让大模型输出 JSON 评分，再交由 Ontology 规则引擎校验并发限制和证据状态。为了证明这不是玩具，我甚至把真实的 Git Commit 记录和包含时间戳的失败重试 Trace 作为证据打包喂给 AI，直到它抓不出任何毛病，给出 verified 为止。”
