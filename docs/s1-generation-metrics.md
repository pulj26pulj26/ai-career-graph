# S1 生成侧评估指标说明

## 1. 真实输入与生成边界

评估查询、相关文档和必需事实全部来自 `evaluation/s1_eval_dataset.json`。代码不内置检索结果或生成答案。每次运行都保存实际 Top-3 上下文、DeepSeek API 生成答案与评审结果、硅基流动 bge-m3 Embedding 模型名，以及生成／评审响应中的 Token usage。

旧版使用 `random.uniform` 生成 20 个 Faithfulness 分数，相关内容已隔离，不属于本评估。当前评估集只有六个仓库冒烟样本，用于验证可复现流水线，不声称大规模泛化能力。

## 2. 指标定义

| 指标 | 范围 | 计算与用途 |
| --- | --- | --- |
| Faithfulness | 0—5 | 固定 Prompt 的 LLM-as-a-Judge，检查答案是否受给定上下文支持 |
| Answer Relevance | 0—5 | 固定 Prompt 的 LLM-as-a-Judge，检查是否直接回答问题 |
| Required Fact Coverage | 0—1 | 必需事实在答案中的逐字覆盖率，提供确定性复核信号 |

LLM 评分不是绝对真值。Faithfulness 低于 4、Relevance 低于 4、必需事实未全覆盖、生成失败或评分失败，都会进入 `failure_samples`。生成和评分失败按 0 分保留在平均分母中，禁止只汇总成功样本。

## 3. 复现入口

```bash
python scripts/s1_rag_pipeline.py --validate-data
python scripts/s1_rag_pipeline.py
```

实际结果以以下文件为准，本文不手工填写分数：

- `docs/evidence/s1_eval_report.json`
- `docs/evidence/s1_generation_eval.json`

不存在 `eval_script.py`，也不能使用 `plot_retrieval.py --eval-generation` 生成评估数据。`plot_retrieval.py` 只负责读取正式报告并绘制检索指标。
