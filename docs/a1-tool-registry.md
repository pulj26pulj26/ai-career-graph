# A1 节点：工具注册与实际调用边界

`ToolRegistry` 提供两个最小契约：

- `register(name, func)`：注册可调用对象；不可调用对象会触发 `TypeError`。
- `execute(name, *args, **kwargs)`：按名称执行；未注册名称会触发 `ValueError`。

当前 `agent_workflow.py` 注册了两个工具：

| 工具 | 当前实现 | 证据边界 |
| --- | --- | --- |
| `read_file` | 读取本地 UTF-8 文本；文件不存在时抛出 `FileNotFoundError` | 用于真实文件读取和工具缺失场景 |
| `check_db` | 返回固定的 `DB OK` 占位值 | 只是健康检查桩，不作为真实数据库连通性证据 |

代码中不存在名为 `RealTool` 的类，也没有实现“LLM 动态路由工具”。当前 Workflow 显式调用 `read_file`，这是有意的顺序编排，而不是文档所暗示的自动工具选择。

对应离线回归：`tests/test_agent_workflow.py` 覆盖注册工具执行、未知工具拒绝、缺失文件进入安全模式及安全模式下零模型调用。
