# ReportLab 创建 PDF

## 固定位置：Canvas

坐标默认从左下角起算，单位为点（72 点/英寸）。

```python
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

c = canvas.Canvas('hello.pdf', pagesize=letter)
width, height = letter
c.drawString(100, height - 100, 'Hello World!')
c.drawString(100, height - 120, 'This is a PDF created with reportlab')
c.line(100, height - 140, 400, height - 140)
c.save()
```

## 自动流式分页：Platypus

```python
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak

doc = SimpleDocTemplate('report.pdf', pagesize=letter)
styles = getSampleStyleSheet()
story = [
    Paragraph('Report Title', styles['Title']), Spacer(1, 12),
    Paragraph('This is the body of the report. ' * 20, styles['Normal']),
    PageBreak(), Paragraph('Page 2', styles['Heading1']),
    Paragraph('Content for page 2', styles['Normal']),
    Paragraph('H<sub>2</sub>O', styles['Normal']),
    Paragraph('x<super>2</super> + y<super>2</super>', styles['Normal']),
]
doc.build(story)
```

内置字体可能缺少 Unicode 上下标，显示为黑框。Paragraph 用 `<sub>`、`<super>`，Canvas 手动调整字号和基线。动态内容中的 `&`、`<`、`>` 先转义。中文先注册支持所需字形且许可允许嵌入的字体，设置段落样式和 Canvas 字体，再渲染检查缺字、分页和截断。复杂表格参考[高级示例](../reference.md)。
