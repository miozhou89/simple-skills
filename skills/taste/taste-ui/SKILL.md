---
name: taste-ui
description: 高端 UI 设计与实现入口。按场景路由到平台参考：Web（React / Next.js / Tailwind / Motion / GSAP）、Flutter（Dart / Material / Cupertino），或对现有网站/应用做设计审计与改版。必须先读 ../taste-common/SKILL.md。
---

# taste-ui

先读平台无关核心 [../taste-common/SKILL.md](../taste-common/SKILL.md)，再按场景读对应参考：

| 场景 | 参考 | 内容 |
| --- | --- | --- |
| 新建或实现 Web 界面 | [references/web.md](references/web.md) | 设计系统 npm 映射、React/Next/Tailwind 约定、动画代码骨架、性能护栏、Web 专属检查与附录 |
| 新建或实现 Flutter 界面 | [references/flutter.md](references/flutter.md) | Material/Cupertino 映射、pubspec 约定、sliver 动画骨架、帧预算、ThemeData token、Flutter 专属检查与附录 |
| 审计并升级现有网站/应用 | [references/redesign.md](references/redesign.md) | 设计审计清单、升级技巧、修复优先级；在现有技术栈上做定向改进，不重写、不破坏功能 |

## 选择规则

- 从项目配置判断平台：`pubspec.yaml` → Flutter；`next.config.*`、React 或 Tailwind → Web。无法确定时问用户，不要猜。
- 改版任务以 `redesign.md` 为审计主线；需要具体实现细节时，再补读对应平台参考。
- 同一项目既有新页面又有旧页面改造：新页面按平台参考实现，旧页面按 `redesign.md` 审计升级。
- `taste-common` 的简报推断、三大旋钮、设计工程指令、AI 破绽清单与起飞前检查始终适用。

## 硬性规则

- 禁止在没有读对应参考的情况下直接产出界面代码。
- 改版禁止迁移框架或样式库，禁止破坏现有功能。
- 新依赖先查项目依赖文件，不凭假设引入。
