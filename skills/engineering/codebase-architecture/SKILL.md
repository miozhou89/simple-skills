---
name: codebase-architecture
description: 深模块架构的共享词汇与改进流程。当用户想设计或改进模块接口、决定 seam 位置、让代码更可测试或更适合 AI 导航，或需要扫描代码库寻找架构深化机会时使用。
---

# Codebase Architecture

设计**深模块（deep modules）**：在干净的 seam（接缝）处，用小接口承载大量行为，并且可以通过该接口测试。目标是为调用方提供 leverage，为维护者提供 locality，为所有人提供可测试性。

本 skill 有两种用法，按场景取用：

- **词汇与设计参考**——设计或评审接口、判断模块深浅、决定 seam 位置时，读「词汇表」「原则」「为可测试性而设计」。其他 skill 也可以只查阅这些章节，不必运行改进流程。
- **架构改进会话**——用户明确要求扫描代码库、寻找深化机会或改进架构时，走「改进流程」：探索 → HTML 报告 → 追问循环。

## 词汇表

严格使用这些术语——不要替换成 "component"、"service"、"API" 或 "boundary"。语言一致就是全部意义所在。

**Module** — 任何有接口和实现的东西。刻意做到与规模无关：可以是函数、类、包，或横跨多个层级的切片。_避免_：unit、component、service。

**Interface** — 调用方要正确使用模块所必须知道的一切：类型签名，还有不变量、顺序约束、错误模式、所需配置和性能特征。_避免_：API、signature（太窄——它们只指类型层面的表面）。

**Implementation** — 模块内部的东西，它的代码主体。与 **Adapter** 不同：一个东西可以是「小 adapter、大实现」（一个 Postgres repo），也可以是「大 adapter、小实现」（一个内存 fake）。当话题是 seam 时用 "adapter"；否则用 "implementation"。

**Depth** — 接口处的 leverage：调用方（或测试）每学习一单位接口，能驱动多少行为。当一个模块在小接口背后坐着大量行为时，它是**深（deep）**的；当接口几乎和实现一样复杂时，它是**浅（shallow）**的。

**Seam** _（Michael Feathers）_ — 一个可以在不改动该处代码的情况下改变行为的位置；模块接口所在的*位置*。把 seam 放在哪里是一个独立的设计决策，与 seam 背后放什么相互独立。_避免_：boundary（与 DDD 的 bounded context 含义重叠）。

**Adapter** — 在 seam 处满足某个接口的具体物。它描述的是*角色*（填了哪个槽位），而不是实质（里面是什么）。

**Leverage** — 调用方从 depth 中得到的东西：每学习一单位接口，获得更多能力。一份实现在 N 个调用点和 M 个测试上获得回报。

**Locality** — 维护者从 depth 中得到的东西：变更、bug、知识和验证集中在一处，而不是散布到各个调用方。修一次，处处修好。

## 深 vs 浅

**深模块** = 小接口 + 大量实现：

```
┌─────────────────────┐
│   Small Interface   │  ← Few methods, simple params
├─────────────────────┤
│                     │
│  Deep Implementation│  ← Complex logic hidden
│                     │
└─────────────────────┘
```

**浅模块** = 大接口 + 少量实现（应避免）：

```
┌─────────────────────────────────┐
│       Large Interface           │  ← Many methods, complex params
├─────────────────────────────────┤
│  Thin Implementation            │  ← Just passes through
└─────────────────────────────────┘
```

设计接口时，问自己：

- 我能减少方法数量吗？
- 我能简化参数吗？
- 我能把更多复杂度藏进内部吗？

## 原则

- **Depth 是接口的属性，不是实现的属性。** 一个深模块内部可以由小的、可 mock 的、可替换的部件组合而成——它们只是不属于接口。一个模块除了在接口处的**外部 seam**之外，还可以有**内部 seam**（私属于实现，供自己的测试使用）。
- **删除测试（deletion test）。** 想象删掉这个模块。如果复杂度随之消失，它只是个透传层。如果复杂度在 N 个调用方身上重新冒出来，它就是物有所值的。
- **接口就是测试表面。** 调用方和测试穿过同一个 seam。如果你想测到接口*之后*的东西，这个模块的形状大概是错的。
- **一个 adapter 意味着假想的 seam，两个 adapter 才意味着真实的 seam。** 除非确实有东西在 seam 两侧变化，否则不要引入 seam。

## 为可测试性而设计

好的接口让测试自然发生：

1. **接受依赖，而不是创建依赖。**

   ```typescript
   // Testable
   function processOrder(order, paymentGateway) {}

   // Hard to test
   function processOrder(order) {
     const gateway = new StripeGateway();
   }
   ```

2. **返回结果，而不是产生副作用。**

   ```typescript
   // Testable
   function calculateDiscount(cart): Discount {}

   // Hard to test
   function applyDiscount(cart): void {
     cart.total -= discount;
   }
   ```

3. **小表面积。** 方法越少 = 需要的测试越少。参数越少 = 测试 setup 越简单。

## 关系

- 一个 **Module** 恰好有一个 **Interface**（它呈现给调用方和测试的表面）。
- **Depth** 是 **Module** 的属性，相对于其 **Interface** 度量。
- **Seam** 是 **Module** 的 **Interface** 所在的位置。
- **Adapter** 位于 **Seam** 上并满足 **Interface**。
- **Depth** 为调用方产出 **Leverage**，为维护者产出 **Locality**。

## 已否定的框架

- **把 depth 定义为实现行数与接口行数之比**（Ousterhout）：这会奖励给实现注水。我们改用 depth-as-leverage。
- **把 "interface" 理解为 TypeScript 的 `interface` 关键字或类的公有方法**：太窄——这里的 interface 包括调用方必须知道的每一个事实。
- **"Boundary"**：与 DDD 的 bounded context 含义重叠。说 **seam** 或 **interface**。

## 改进流程

暴露架构摩擦点，并提出**深化机会**——将浅层模块重构为深层模块。目标是可测试性与 AI 可导航性。

本流程参考项目的领域模型：`CONTEXT.md` 中的领域语言为好的 seam 提供了名称；`docs/adr/` 中的 ADR 记录了本流程不应重新争论的决策。

### 1. 探索

**先定范围再扫描——YAGNI。** 深化模块的回报在于让未来对它的修改更容易，因此要格外关注代码库中近期改动过的部分。在动手之前先决定*去哪里*看：

- 如果用户给出了方向——某个模块、某个子系统、某个痛点——就采用它，并跳过下面的推断。
- 否则，回溯一段足够长的提交历史（`git log --oneline`）找出代码库的热点——反复出现的文件和区域——让这些路径优先吸引你的注意力。如果改动很分散、没有明显热点，就扩大搜索范围。

先阅读项目的领域术语表（`CONTEXT.md`），以及你要触及区域内的所有 ADR。

然后派生一个 sub-agent 遍历代码库。不要遵循死板的启发式规则——有机地探索，记录你遇到摩擦的地方：

- 哪里理解一个概念需要在许多小模块之间来回跳转？
- 哪些模块是**浅层的**——interface 的复杂度几乎赶上实现？
- 哪些纯函数只是为了可测试性而被抽取出来，但真正的 bug 隐藏在它们的调用方式中（没有 **locality**）？
- 哪些紧密耦合的模块跨 seam 泄漏？
- 代码库哪些部分未被测试，或难以通过其当前 interface 进行测试？

对任何你怀疑是浅层的东西应用**删除测试**：删除它会集中复杂度，还是只是转移复杂度？"会集中"就是你想要的信号。

### 2. 以 HTML 报告呈现候选项

写一个自包含的 HTML 文件到操作系统的临时目录，确保不往 repo 里落任何东西。从 `$TMPDIR` 解析临时目录，回退到 `/tmp`（Windows 上为 `%TEMP%`），写入 `<tmpdir>/architecture-review-<timestamp>.html`，使每次运行都得到一个文件。为用户打开它——Linux 上 `xdg-open <path>`，macOS 上 `open <path>`，Windows 上 `start <path>`——并告知其绝对路径。

报告使用 **Tailwind（经 CDN）** 进行布局与样式，并在图/流/序列能可靠传达结构的地方使用 **Mermaid（经 CDN）** 绘制图表。将 Mermaid 与手工制作的 CSS/SVG 可视化混合使用——当关系呈图状（调用图、依赖、序列）时用 Mermaid，当你想要更具编辑感的东西（体量图、剖面图、折叠动画）时用手工搭建的 div/SVG。每个候选项都要有**前后对比可视化**。要视觉化。

每个候选项渲染一张卡片，包含：

- **文件**——涉及哪些文件/模块
- **问题**——为什么当前架构造成摩擦
- **方案**——用平实的语言描述会有什么变化
- **收益**——用 locality 和 leverage 来解释，以及测试会如何改善
- **前后对比图**——并排、定制绘制，展示浅层性与深化
- **推荐强度**——`Strong`、`Worth exploring`、`Speculative` 之一，以徽章形式呈现

报告以 **Top recommendation** 部分收尾：你会首先处理哪个候选项，以及原因。

**领域词汇用 CONTEXT.md 的，架构词汇用上面词汇表的。** 如果 `CONTEXT.md` 定义了 "Order"，就说 "the Order intake module"——而不是 "the FooBarHandler"，也不是 "the Order service"。

**ADR 冲突**：如果某个候选项与现有 ADR 矛盾，只有当摩擦真实到值得重新审视该 ADR 时才提出来。在卡片中清楚标注（例如一个警告提示框：_"与 ADR-0007 矛盾——但值得重新开启，因为…"_）。不要列出 ADR 禁止的每一个理论上的重构。

完整的 HTML 骨架、图表模式和样式指导见 [HTML-REPORT.md](HTML-REPORT.md)。

此时禁止提出 interface 设计。文件写完后，问用户："你想探索其中哪一个？"

### 3. 追问循环

用户选定候选项后，运行 `/atelier` skill 与他们一起走完决策树——约束、依赖、深化后模块的形态、seam 背后是什么、哪些测试能存活，并保持领域模型为最新。

- **用 `CONTEXT.md` 中不存在的概念为深化模块命名？** 把该术语加入 `CONTEXT.md`。如果文件不存在就惰性创建。
- **对话中某个模糊术语变得更清晰了？** 当场更新 `CONTEXT.md`。
- **用户以一个关键理由否决了候选项？** 提议一个 ADR，表述为：_"要我把这个记录为 ADR，以便未来的架构审查不再重复提出它吗？"_ 只有当理由确实会被未来的探索者需要、以避免重复提出同一建议时才提议——跳过临时性理由（"现在不值得做"）和不言自明的理由。
- **想为深化的模块探索备选 interface？** 使用 [DESIGN-IT-TWICE.md](DESIGN-IT-TWICE.md) 的并行 sub-agent 模式。

## 深入阅读

- **在依赖已定的前提下深化一个模块簇** — 见 [DEEPENING.md](DEEPENING.md)：依赖分类、seam 纪律，以及「替换而非叠加」的测试策略。
- **探索备选接口** — 见 [DESIGN-IT-TWICE.md](DESIGN-IT-TWICE.md)：并行启动多个 sub-agent，用几种截然不同的方式设计接口，然后从 depth、locality 和 seam 位置上做比较。
- **HTML 报告格式** — 见 [HTML-REPORT.md](HTML-REPORT.md)：骨架、图表模式与样式指导。
