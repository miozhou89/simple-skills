# 样式维护

视觉资源位于 `assets/styles.css`、`assets/palette.js` 和 `assets/template.html`。修改这些文件即可改变所有后续输出，入口和布局文档不保存副本。

样式包含页面布局、暗色和亮色变量、画布、节点、边、背景带、图例及控件。调色板的两套主题必须覆盖同一组 kind。

验收包括离线打开、无外部资源请求、标题与图例可见、节点文本可读、主题切换、缩放平移和 SVG 导出。几何自动检查见 `tests/test_diagram.py`。
