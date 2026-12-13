# 行为评估与迭代

用户确认评估范围和成本后执行。简单修改可用针对性测试代替完整循环。

## 准备基线

结果放在用户指定位置或临时工作区，默认 `<skill-name>-workspace/iteration-N/`。每个用例有独立目录。编辑现有技能前保留原始快照。

同一轮次运行以下配置，资源不足时顺序执行。

- 新技能使用 `with_skill/` 与 `without_skill/`。
- 改进技能使用新版本与原始快照。持续迭代时可增加上一版本作为对照。

每次运行使用相同提示词和输入，只改变技能版本。输出放到对应 `outputs/`，记录可获得的耗时和 token 到 `timing.json`。没有独立执行环境时明确上下文污染的局限。

每个用例写 `eval_metadata.json`，包含稳定的 `eval_id`、`eval_name`、`prompt` 和 `assertions`。断言应观察用户关心的结果，客观项用脚本检查，主观项保留人工评审。

## 评分与汇总

读取 `agents/grader.md` 进行评分。每个运行的 `grading.json` 使用 `expectations` 数组，每项严格包含 `text`、`passed`、`evidence`。格式见 [Schema](schemas.md)。

从 skill-creator 目录运行：

```bash
python -m scripts.aggregate_benchmark <workspace>/iteration-N --skill-name <name>
```

脚本生成 `benchmark.json` 和 `benchmark.md`，包含通过率、时间、token、标准差和变化量。阅读运行日志，检查无区分度的断言、高方差用例、重复劳动和成本变化。需要独立分析时参考 `agents/analyzer.md`。

## 提供评审

有显示环境时启动查看器并记录 PID：

```bash
nohup python <skill-creator-path>/eval-viewer/generate_review.py \
  <workspace>/iteration-N --skill-name "my-skill" \
  --benchmark <workspace>/iteration-N/benchmark.json \
  > /dev/null 2>&1 &
VIEWER_PID=$!
```

后续迭代增加 `--previous-workspace <workspace>/iteration-(N-1)`。无显示环境时生成静态 HTML：

```bash
python <skill-creator-path>/eval-viewer/generate_review.py \
  <workspace>/iteration-N --skill-name "my-skill" \
  --benchmark <workspace>/iteration-N/benchmark.json \
  --static <output-path>
```

查看器展示提示词、输出、评分和基准。静态模式由用户下载 `feedback.json`。不能打开文件时在对话中逐项展示。反馈为空表示无需修改，优先处理具体失败。

## 修改与复验

1. 从反馈提炼通用行为，阅读日志定位多余步骤或缺失约束，避免过拟合少量提示词。
2. 将跨用例重复的确定性操作提取为脚本，保留必要验证和边界。
3. 在下一迭代重新运行所有相关用例及基线，附带上一迭代供比较。
4. 评审反馈、指标和成本，直到用户接受、没有剩余有效反馈或继续迭代没有实质收益。

查看器使用结束后终止自己启动的 PID。严格比较两个版本时可按 `agents/comparator.md` 和 `agents/analyzer.md` 做盲测，需独立子代理。
