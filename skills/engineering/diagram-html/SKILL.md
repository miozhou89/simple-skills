---
name: diagram-html
description: 将架构、流程、时序、数据流或状态流转生成单文件交互式 HTML 图。适用于文字描述或 Mermaid 的可视化，不用于数值图表和仪表盘。
---

# Diagram HTML

只编写语义数据，布局由本地脚本计算。不要手绘坐标、SVG 路径或复制运行时代码。

## 选择布局

| type | 适用问题 | 方向 |
| --- | --- | --- |
| `architecture` | 组件及依赖关系 | 默认 `TB` |
| `workflow` | 步骤与分支 | 默认 `LR` |
| `dataflow` | 数据来源、转换和去向 | 默认 `LR` |
| `sequence` | 参与者按时间的消息 | 固定自上而下 |
| `lifecycle` | 状态和允许的迁移 | 默认 `LR` |

只读所选布局的 [layered](references/layout-layered.md)、[timeline](references/layout-timeline.md) 或 [machine](references/layout-machine.md) 契约。视觉与交互见 [styles](references/styles.md) 和 [runtime](references/runtime.md)，通常无需加载。

## 编写 GRAPH

在临时目录写 UTF-8 JSON，包含 `type`、`title`、`nodes`、`edges`，可选 `subtitle`、`footer`、`lang`、`direction`、`static`、`bands`。

```json
{
  "type": "workflow",
  "title": "申请处理",
  "nodes": [
    {"id": "submit", "label": "提交", "kind": "frontend"},
    {"id": "review", "label": "审核", "kind": "backend"}
  ],
  "edges": [{"from": "submit", "to": "review", "label": "待审核"}]
}
```

- `id` 非空且唯一，所有边引用已声明节点，包括时序图。
- `label` 和 `kind` 必填。普通 kind 为 `frontend`、`backend`、`database`、`cloud`、`security`、`messagebus`、`external`、`neutral`。`start`、`success`、`failure` 仅用于 lifecycle。
- 标签尽量短，节点最多 20 个。分层布局每层最多 6 个、回边最多 3 条，边最多跨 2 层。复杂图先拆成有导航关系的多图。
- 可选边 `variant` 为 `dashed` 或 `emphasis`。分层背景带 `bands` 使用 `label` 和两个层号组成的 `layers`。

## 渲染与验证

从本技能目录运行，输入输出必须是不同文件。

```bash
node scripts/render.mjs GRAPH.json OUTPUT.html
```

脚本只执行打包资源，GRAPH 始终作为 JSON 数据。它校验字段、枚举、引用和布局限制，检查节点及边路径都在有效画布内，再内联 CSS 和 JavaScript。输出无 CDN、构建或运行时依赖，可离线打开、缩放、切换主题和导出 SVG。

失败时按错误定位修正 JSON，不绕过校验或修改算法。交付前在浏览器实际打开，检查标题、节点和边数量、文本截断、主题、缩放和 SVG 导出。无浏览器时只报告几何验证，明确未做视觉确认。

返回 HTML 绝对路径、图类型、节点与边数量，以及几何、浏览器和交互的实际验证结果。修改 `assets/` 或渲染器后运行仓库 `tests/test_diagram.py`，至少生成 layered、timeline、machine 三种图做视觉检查。
