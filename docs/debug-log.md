# 调试日志 (Debug Log)

> 记录开发过程中的问题排查，每条含：症状 / 排查 / 根因 / 修复 / 沉淀。

> 最新在前。格式模板见文末。
 

 ---

 ## DBG-001 | 2026-11-30 | harness.py DeepSeek 分支 TypeError

**一句话结论**：openai 3.60 + httpx 0.28 版本组合不兼容，钉死 httpx==0.27.2 解决。

### 症状
- DeepSeek 分支调用报 `process() takes no keyword arguments`，重试 3 次失败
- 同一代码 Claude（Atoms 网关）路径正常 → 初步判断非代码/网络问题

### 排查过程（关键：写你怎么排除的，不只是最终答案）
1. 检查报错消息 → 怀疑代码里有 `process` 调用
2. `grep -n "\.process(" scripts/*.py` → 无结果 → 排除业务代码，锁定依赖层
3. `pip show openai httpx httpcore` → openai 3.60.0 + httpx 0.28.1 → 已知不兼容组合
4. `--force-reinstall` 降级 httpx==0.27.2 → 问题消失，根因确认

### 根因
httpx 0.28 移除了部分内部接口，openai SDK 特定请求路径（直连 DeepSeek）触发 TypeError；
网关路径（Atoms）未触发，故表现为「单模型故障」。

### 修复
- `pip install --force-reinstall httpx==0.27.2 httpcore==1.0.5`
- requirements.txt 钉死版本
- except 中增加 `traceback.print_exc()`，不再吞堆栈

### 沉淀（这行是日志的灵魂）
- **方法论**：报错消息≠根因；被 except 捕获的异常要补 traceback 才能定位
- **工程规范**：依赖必须 pin 版本写入 requirements.txt；多模型 harness 的故障
  定位可利用「单路故障 vs 全路故障」快速二分
- **可复用**：此排障链路可直接回答面试题「讲一次你排查线上/开发环境 bug 的经历」

**关联**：commit `feat: multi-LLM harness ...` ｜ 耗时约 30 分钟
