# 运行时与主题

可执行文件只有 `assets/runtime.js`、`assets/palette.js` 和 `assets/styles.css`，页面外壳为 `assets/template.html`。`scripts/render.mjs` 将它们内联到输出，不需要模型复制代码。

## 交互

- 节点点击高亮相邻边，空白点击清除聚焦。
- 拖拽平移，滚轮或控件缩放，适配按钮恢复视图。
- 主题按钮切换暗色与亮色，SVG 按钮导出当前图形。
- `static: true` 隐藏交互控件，导出前仍需检查图形本身。

## 语义颜色

`PALETTE` 为每种 kind 定义暗色与亮色。渲染器在布局前同时校验两套色板，未知 kind 会报错，不会静默变灰。

三种及以上 kind 自动生成图例。标题、标签和 GRAPH 数据经过 HTML 或 JSON 转义。文本过长会截断，应缩短标签或拆图。

修改资源后运行 `tests/test_diagram.py` 并实际检查三种布局。浏览器 DOM 与视觉结果无法由几何测试替代。
