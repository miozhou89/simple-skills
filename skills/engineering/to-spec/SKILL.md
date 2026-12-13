---
name: to-spec
description: 当用户要求将已讨论的需求整理为规格说明时，在当前变更目录生成 spec.md。仅综合现有信息，不重新访谈。
---

本 skill 接收当前对话上下文和代码库理解，产出一份 spec。不要访谈用户——只综合你已经知道的内容。

spec 文档存放位置：当前变更目录下的 `docs/changes/<capability-path>/spec.md`。沿用当前流程中已创建的变更目录；否则根据对话上下文为本次变更命名 `<capability-path>`并创建目录。

`<capability-path>` 使用顺序编号：`0001-<capability-name>`、`0002-<capability-name>`，依此类推。（如 `0001-add-dark-mode`）。

## 流程

1. 探索仓库以了解代码库当前状态（如果还没有的话）。在整份 spec 中使用项目领域词汇表的词汇，并尊重你所触及区域的任何 ADR。

2. 记录能观察验收行为的公开边界（seam）、输入与预期结果。优先沿用已有边界，具体测试文件与函数签名留给计划。未经确认的选择标为待决，不发起新访谈。

3. 使用下面的模板编写 spec。

<spec-template>

## Problem Statement

用户面临的问题，从用户的视角描述。

## Solution

问题的解决方案，从用户的视角描述。

## User Stories

每条已确认需求沿用稳定编号（如 R1），附可观察的验收场景。用户故事可采用以下格式。

1. As an <actor>, I want a <feature>, so that <benefit>

<user-story-example>
1. As a mobile bank customer, I want to see balance on my accounts, so that I can make better informed decisions about my spending
</user-story-example>

只覆盖已讨论的范围，不补造故事。

## Implementation Decisions

已做出的实现决策列表。可以包括：

- 将被构建/修改的模块
- 这些模块将被修改的接口
- 来自开发者的技术澄清
- 架构决策
- Schema 变更
- API 契约
- 具体交互

不要包含具体文件路径或代码片段。它们可能很快就会过时。

例外：如果原型产出了一个比散文更精确地编码决策的片段（状态机、reducer、schema、类型形态），将其内联到相关决策中，并简要注明它来自原型。裁剪到富含决策的部分——不是可运行的 demo，只要重要的部分。

## Testing Decisions

已做出的测试决策列表。包括：

- 对什么是好测试的描述（只测试外部行为，不测试实现细节）
- 哪些模块将被测试
- 测试的既有先例（即代码库中类似类型的测试）

## Out of Scope

对超出本 spec 范围的事物的描述。

## Further Notes

分别列出假设、待决事项及其影响。标明阻止实施的问题，不把缺失信息当成已批准决策。

</spec-template>


交付规格路径和待决项后停止。由用户或已授权的流程编排决定是否进入 `/to-plans`。
