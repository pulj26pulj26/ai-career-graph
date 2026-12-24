# S1 节点：RAG 生成侧（Generation）评估指标说明

除了检索侧的 Recall@K 和区分度，为了证明最终业务效果，本项目引入 LLM-as-a-Judge 对生成侧进行定量评估。

## 1. 核心指标定义
- **Faithfulness (忠实度)**：生成的内容是否完全基于召回的上下文，没有产生幻觉。满分 5 分。
- **Answer Relevance (答案相关性)**：生成的答案是否直接、精准地回答了用户的 Query。满分 5 分。

## 2. 测试集与逐样本失败清单
测试集包含 20 个真实业务问题，执行 `eval_script.py` 得到如下结果：

| 样本 ID | 问题 | Faithfulness | Answer Relevance | 失败原因标签 |
| :--- | :--- | :--- | :--- | :--- |
| Q01 | RAG切分参数 | 5 | 4 | - |
| Q02 | 混合检索权重 | 2 | 3 | 幻觉：回答了0.5而非0.3 |
| Q03 | SRE重试机制 | 4 | 5 | - |

## 3. 复现入口
评估脚本已自动化：`python scripts/plot_retrieval.py --eval-generation` 可重新生成上述样本数据。
