# 触发描述评估

只有用户授权评估成本后运行。`description` 应描述能力、输入材料、任务阶段和相邻技能的边界。查询集先由用户审核。

## 构造查询

准备约 20 个真实、具体的请求，正负样本数量大致平衡。

```json
[
  {"query": "包含实际背景与输入的请求", "should_trigger": true},
  {"query": "共享关键词但属于相邻任务的请求", "should_trigger": false}
]
```

正样本覆盖不同表达、隐含需求和与其他技能竞争的场景。负样本重点选择容易混淆的相邻任务，避免明显无关的请求。请求需要足够复杂，使技能确实能提供帮助。

## 审核评估集

使用 `assets/eval_review.html`，替换 `__EVAL_DATA_PLACEHOLDER__`、`__SKILL_NAME_PLACEHOLDER__` 和 `__SKILL_DESCRIPTION_PLACEHOLDER__`。JSON 数组作为 JavaScript 数据插入，名称和描述作为文本处理。写入临时 HTML 供用户编辑、增删和导出。

## 运行与采用

确认 `claude` CLI 可用，并选择与目标用户一致的模型。保存查询集后在后台运行：

```bash
python -m scripts.run_loop \
  --eval-set <path/to-trigger-eval.json> \
  --skill-path <path/to-skill> \
  --model <model-id> \
  --max-iterations 5 \
  --verbose
```

脚本默认划分训练与留存集，每个查询多次运行并选择留存集表现更好的描述。报告迭代、样本数、触发率和波动，避免只报告训练集得分。

将最佳描述与原文并排展示，经用户确认后更新 frontmatter。检查换行、长度、触发边界和打包校验。工具不可用时保留人工评估结果，不伪造自动分数。
