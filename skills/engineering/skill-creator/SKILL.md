---
name: skill-creator
description: 创建、修改、校验、打包或评估 Agent skill，优化触发描述与执行效果。用户要求审查、改进技能或运行 eval 时使用。
---

# Skill Creator

先判断当前交付物，已提供的草稿直接进入相应阶段。不要为简单修改自动运行完整基准。

| 当前目标 | 操作 |
| --- | --- |
| 明确用途并起草 | 读 [编写指南](references/authoring.md) |
| 修改现有技能 | 保留目录名与 `name`，核对调用方和现有行为，再做最小变更 |
| 运行行为评估 | 读 [评估与迭代](references/evaluation.md) |
| 优化触发描述 | 读 [触发评估](references/trigger-evaluation.md)，先确认运行成本 |
| 校验或打包 | 从本技能目录运行下述命令 |

## 通用约束

- 从对话、代码和已有工件提取需求。仅向用户询问无法查到的目标和取舍，说明评估是否值得其时间与运行成本。
- `description` 写清能力、触发条件和相邻任务边界。正文保留执行所需指令，细节放 `references/`，确定性工作放 `scripts/`，模板放 `assets/`。
- 引用资源时使用相对链接。不编造路径或依赖，不创建误导、越权或隐蔽行为的技能。
- 修改后验证目标行为。静态检查与模型 eval 分开报告，未执行的项目不得写成通过。

## 校验与打包

需要 PyYAML 和 Python 文件系统。校验空字段、目录名、frontmatter 和长度限制。

```bash
python scripts/quick_validate.py <path/to/skill>
python -m scripts.package_skill <path/to/skill> <output-directory>
```

输出目录默认是当前工作目录，交付时使用用户指定位置或临时目录。归档逐项核对引用和资源，返回实际 `.skill` 路径。仓库自己的回归测试位于仓库根目录 `tests/`。

## 平台差异

无子代理时顺序执行并保留基线快照。无浏览器时用静态 HTML 或在对话中展示结果。依赖 `claude -p` 的触发优化只在命令可用且用户授权后运行。详见 [平台适配](references/platforms.md)。
