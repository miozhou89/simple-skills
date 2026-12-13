# Timeline 布局契约

`sequence` 使用 `assets/layout-timeline.js`，由渲染器加载。

`nodes` 是参与者，声明顺序就是从左到右的列顺序。`edges` 是消息，数组顺序就是从上到下的事件顺序。每条消息的 `from` 和 `to` 必须引用已声明参与者，渲染器不会为拼写错误自动创建参与者。

```json
{
  "type": "sequence",
  "title": "登录",
  "nodes": [
    {"id":"user","label":"用户","kind":"external"},
    {"id":"api","label":"API","kind":"backend"}
  ],
  "edges": [{"from":"user","to":"api","label":"提交凭据"}]
}
```

支持自消息和 `dashed`、`emphasis`。方向固定自上而下，不支持 bands。生命周期线、消息间距和画布尺寸由算法计算。

如果节点代表系统组件而非交互参与者，或需要分支和并行结构，改用 [layered](layout-layered.md)。
