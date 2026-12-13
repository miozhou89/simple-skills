# PPTX 读取、设计与验收

相对 [Office 入口](../SKILL.md) 运行。按任务提取文字、分析版式或查看 XML：

```bash
python -m markitdown presentation.pptx
python scripts/thumbnail.py presentation.pptx
python scripts/office/unpack.py presentation.pptx unpacked/
```

套用模板按[编辑流程](../editing.md)分析缩略图 → 解包 → 调整幻灯片及顺序 → 编辑内容 → 清理 → 打包。从零创建读 [PptxGenJS 示例](../pptxgenjs.md)。

## 设计

优先遵守用户和模板要求。用图片、图表、图标、形状支撑内容，避免满屏文字。交替使用双栏、图标行、2×2/2×3 网格、半出血图；用大数字、对比列、时间线突出数据。主色占 60–70%，配 1–2 种辅助色和一种强调色，按主题选色，不默认用蓝。

| 主题 | 主色 | 辅助色 | 强调色 |
|---|---|---|---|
| 午夜商务 | 1E2761 | CADCFC | FFFFFF |
| 森林与苔藓 | 2C5F2D | 97BC62 | F5F5F5 |
| 珊瑚活力 | F96167 | F9E795 | 2F3C7E |
| 暖陶土 | B85042 | E7E8D1 | A7BEAE |
| 海洋渐变 | 065A82 | 1C7293 | 21295C |
| 炭灰极简 | 36454F | F2F2F2 | 212121 |
| 青色信赖 | 028090 | 00A896 | 02C39A |
| 浆果与奶油 | 6D2E46 | A26769 | ECE2D0 |
| 鼠尾草宁静 | 84B59F | 69A297 | 50808E |
| 樱桃大胆 | 990011 | FCF6F5 | 2F3C7E |

标题 36–44pt 粗体，章节标题 20–24pt 粗体，正文 14–16pt，图注 10–12pt。边距至少 0.5 英寸，内容间距统一在 0.3–0.5 英寸。避免正文居中、标题下装饰线和低对比度；用空白或背景色分区。

## 交付检查

1. `python scripts/office/validate.py output.pptx`，再用 `python -m markitdown output.pptx` 核对页序、缺失、拼写。可用 `python -m markitdown output.pptx | grep -iE 'xxxx|lorem|ipsum|this.*(page|slide).*layout'` 筛查残留占位符，确认提取本身成功。
2. 按入口转为逐页全尺寸图，不能只看缩略图。逐页找重叠、文字溢出或截断、标题意外折行、间距和边距不足、错位、低对比度、模板残留。可请独立审阅者复核。
3. 列出问题、修复，重新验证结构并渲染受影响页；母版或主题改变时复查整套。未能渲染时明确说明。
