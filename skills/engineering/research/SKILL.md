---
name: research
description: 针对高可信度 primary source 调查一个问题，把调研结果留存为 repo 中的 Markdown 文件。当用户想调研某个主题、收集文档或 API 事实，或把阅读跑腿工作委托给后台 agent 时使用。
---

启动一个**后台 agent** 做调研，这样它阅读时你可以继续工作。

它的职责：

1. 针对 **primary source** 调查问题——官方文档、源代码、规范、第一方 API——而不是关于它们的二手文章。把每个论断追溯到拥有它的源头。
2. 把调研结果写入单个 Markdown 文件，为每个论断注明来源。
3. 保存到 repo 已用于存放此类笔记的位置（默认为： `./docs/research/<date>-<subject>.md`，例如：./docs/research/2026-11-17-LLM-frontier.md）；遵循现有约定，如果没有约定，放在一个合理的地方并说明位置。
