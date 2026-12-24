# S2 Prompt 配对实验报告

- 实验 ID：`s2_prompt_short_vs_role_20261225`
- 来源提交：`e4770bdd7400dcbaed0fa911b46a562ef4d68abd`
- 原始报告 SHA256：`97398af3085481ef8d82bc65391f02fa622a8950862ffdaaf07c694a20c4d4d2`
- 状态：**complete**
- 计划请求：42；成功：42
- 主指标是模型自评 `match_rate`，不是人工标注准确率或简历通过率。
- 独立单位为 JD；不显著不代表等效，本实验未执行等效性检验。

## 请求状态

```json
{
  "success": 42
}
```

## 配对统计结果

- 独立 JD 数：7
- A 组 JD 均值的总平均：63.9048
- B 组 JD 均值的总平均：63.6667
- 均值差 B−A：-0.2381
- t：-0.139991
- p：0.89324795
- 95% CI：[-4.3998, 3.9236]
- 有符号 Cohen's dz：-0.052912
- 结论标签：`difference_not_detected_in_this_sample`

该结论只描述当前 7 份 JD 的模型自评分差异，不证明生产质量、因果效应或两组等效。

## 复核入口

```bash
python experiments/run_s2_jd_experiment.py --verify docs/evidence/s2_experiment_raw.json
```

离线复核会核对计划、Prompt 哈希、文件哈希并重新计算统计；不会重新调用 API。
