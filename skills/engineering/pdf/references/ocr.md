# 扫描件 OCR

先渲染并逐页试提文本，区分纯扫描、已有可用文字、旧 OCR 错误、同页文字与扫描图混排。确认文档语言；示例为简体中文与英文，按实际改。检查 `tesseract --list-langs`、`ocrmypdf --version` 和 Poppler 工具是否可用；缺语言包或依赖时说明限制，不擅自安装或上传文件。

## 交付可搜索 PDF

在新路径写入带文字层的 PDF，保留原件。OCRmyPDF 的 `--skip-text` 按整页跳过已有文字的页面，适合扫描页和正常文本页交替的文件。

```bash
ocrmypdf -l chi_sim+eng --skip-text --output-type pdf scanned.pdf searchable.pdf
pdfinfo scanned.pdf
pdfinfo searchable.pdf
pdftotext -layout searchable.pdf check.txt
```

有页码或页眉的扫描图可能被整页跳过。抽查这些页；需要处理同页混排或坏的隐藏文字层时，在副本上试用 `--redo-ocr` **替代** `--skip-text`，核实原有可见文本未损坏。不要默认强制栅格化；可能破坏矢量、表单和签名。无法安全生成文字层时说明原因，不把纯文本冒充可搜索 PDF。

核对页数、顺序、尺寸和方向。逐页检查非空扫描正文能否提取，特别检查原先无文字的页；用 `pdftotext -f 1 -l 1 searchable.pdf -` 等按页比对真实关键词、姓名和数字，并在阅读器中搜索、选中文字，查看高亮是否对齐。渲染前后比较清晰度、裁切和重影，记录低置信页、漏识别及未完成的验证。

## 只要识别文本

`pytesseract.image_to_string` 只返回字符串，不写 PDF 文字层。`pdf2image` 需要 Poppler；大文件分批指定 `first_page`、`last_page`，分批时校正页码。

```python
import pytesseract
from pdf2image import convert_from_path

images = convert_from_path('scanned.pdf', dpi=300)
text = ''
for i, image in enumerate(images, 1):
    text += f'第 {i} 页:\n'
    text += pytesseract.image_to_string(image, lang='chi_sim+eng') + '\n\n'
print(text)
```
