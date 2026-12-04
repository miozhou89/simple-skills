---
name: taste-styles
description: 高端视觉风格入口。按场景路由到柔和高端、极简编辑、工业粗野主义/战术遥测三种 UI 风格，以及品牌套件图像生成。用户要求某种具体视觉方向、品牌指南板或 logo 系统时使用。
---

# taste-styles

先判断用户要的视觉方向，再读对应参考：

| 场景 | 参考 | 视觉方向 |
| --- | --- | --- |
| 柔和、昂贵、机构级、Awwwards 感动效 | [references/soft.md](references/soft.md) | 高级字体、留白、阴影层次、磁性 hover、scroll 编排 |
| 干净、编辑式、Notion/Linear 风、暖色单色 | [references/minimalist.md](references/minimalist.md) | 严格单色、扁平 bento grid、粉彩点缀、含蓄动效 |
| 工业粗野主义、瑞士印刷、战术遥测、CRT | [references/brutalist.md](references/brutalist.md) | 刚性 grid、极端字号对比、实用主义配色、模拟退化 |
| 品牌指南板、logo、识别手册、品牌视觉世界 | [references/brandkit.md](references/brandkit.md) | 标志概念、3×3 看板、跨品类应用、mockup 与 prompt |

## 选择规则

- 用户明确指定风格时直接用对应参考；未指定时从简报推断，只选一个主方向。
- 三种 UI 风格互斥：同一项目只用一个作为主风格，禁止混搭标志性元素。
- 需要写代码实现时，本 skill 只定视觉方向；平台技术栈与骨架读 `taste-ui` 的 Web / Flutter 参考。
- 品牌套件是图片产出，按 `brandkit.md` 执行，不要拿它替代界面风格参考。
- 简报不属于以上任何方向时不要硬套；说明不匹配并询问方向。

## 硬性规则

- 禁止在没有读对应参考的情况下产出设计或图像。
- 用户明确要求的效果优先于参考中的默认值。
- 不得为了省事把某种风格弱化成泛泛的默认模板。
