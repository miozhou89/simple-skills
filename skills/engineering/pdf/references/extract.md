# 文本、表格与图片

先按页检查文本层。页码从 1 开始报告，保留空页位置；文本为空或乱码时对照渲染图，必要时转 [OCR](ocr.md)。

```python
from pypdf import PdfReader

reader = PdfReader('document.pdf')
print('页数:', len(reader.pages))
meta = reader.metadata
if meta:
    print(meta.title, meta.author, meta.subject, meta.creator)
text = '\f'.join(page.extract_text() or '' for page in reader.pages)
```

## Poppler 命令

```bash
pdftotext input.pdf output.txt
pdftotext -layout input.pdf layout.txt
pdftotext -f 1 -l 5 input.pdf first-five.txt
pdfimages -list input.pdf
pdfimages -j input.pdf output_prefix
```

`-j` 保留 JPEG，其他格式未必输出为 JPEG；`-all` 尽量保留原始格式。提取内嵌图像与渲染整页不同。核对图片数量、遮罩和尺寸。

## pdfplumber 与 pandas

先看版面与表格位置，再决定表头、合并规则。以下假定各表首行为相同且唯一的列名；不同结构应分开导出。

```python
import pdfplumber
import pandas as pd

frames = []
with pdfplumber.open('document.pdf') as pdf:
    for i, page in enumerate(pdf.pages, 1):
        print(page.extract_text(layout=True) or '')
        for j, table in enumerate(page.extract_tables(), 1):
            if not table:
                continue
            print(f'第 {i} 页，表 {j}')
            for row in table:
                print(row)
            df = pd.DataFrame(table[1:], columns=table[0])
            if frames and not df.columns.equals(frames[0].columns):
                raise ValueError('表头不一致，需分别处理')
            frames.append(df)
if frames:
    pd.concat(frames, ignore_index=True).to_excel('extracted_tables.xlsx', index=False)
```

对照原页核查多栏顺序、跨页表头、合并单元格、负号、小数点、行列数与关键合计；表格为空时不要把空结果当作成功。
