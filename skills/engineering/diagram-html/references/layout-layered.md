# Layered 布局契约

`architecture`、`workflow`、`dataflow` 共用 `assets/layout-layered.js`。唯一可执行来源由 `scripts/render.mjs` 加载，这里不复制代码。

## 输入

- `nodes` 按阅读顺序声明，节点字段为 `id`、`label`、`kind` 和可选 `sub`。
- `edges` 使用 `from`、`to`，可选 `label`、`variant`。`direction` 为 `TB` 或 `LR`。
- `bands` 用于标记连续层，格式为 `{"label":"外部","layers":[0,1]}`。层号从零开始。

## 行为与限制

按最长路径确定层级，仅为排名临时移除回边，最终仍绘制所有回边和自环。通过相邻层重心扫描减少交叉，节点顺序提供初始次序。

最多 20 个节点，每层 6 个，非自环回边 3 条。边跨超过 2 层、背景带超出最终层、未知端点时渲染失败。补齐中间节点或拆图，不放宽限制。

几何计算保证有效尺寸和画布内路径，允许边交叉。长边从外侧绕行，密集箭头可能重叠。对外展示前仍需浏览器检查。

需要表达明确的消息顺序时使用 [timeline](layout-timeline.md)，状态语义使用 [machine](layout-machine.md)。
