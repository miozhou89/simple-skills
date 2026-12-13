# Machine 布局契约

`lifecycle` 使用 `assets/layout-machine.js` 和 layered 布局。节点表示稳定状态，边表示允许的迁移。

除普通 kind 外，可使用 `start` 表示入口，`success` 表示正常终态，`failure` 表示异常终态。这些 kind 在普通架构或流程图中会被拒绝。

```json
{
  "type": "lifecycle",
  "title": "订单状态",
  "nodes": [
    {"id":"new","label":"待支付","kind":"start"},
    {"id":"paid","label":"已支付","kind":"success"}
  ],
  "edges": [{"from":"new","to":"paid","label":"支付成功"}]
}
```

自环和有限回边可表示重复动作与回退。布局约束与 [layered](layout-layered.md) 相同。状态很多时按生命周期阶段拆图，避免把每个瞬时操作都建成状态。
