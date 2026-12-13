---
name: pdf
description: "实际读取、提取、创建或修改 PDF 文件时使用，包括表格与图片提取、合并拆分、旋转、水印、表单填写、授权加解密和扫描件 OCR 可搜索文字层。仅提及 .pdf、讨论格式或撰写不要求 PDF 交付的文案时不触发。"
---

# PDF 处理指南

先确认交付物是提取结果、修改后的 PDF 还是两者。检查页数、页码范围、加密、表单和签名；逐页试提文本并与页面图像对照。保留原件，输出到新路径。修改可能使签名失效，需保留签名时先说明限制。不上传私密文档，不擅自安装依赖。

## 按任务读取

| 任务 | 路径 |
|---|---|
| 读取、元数据、文本、表格、内嵌图像 | [提取示例](references/extract.md)：pypdf、pdfplumber、Poppler |
| 扫描件、乱码或可搜索 PDF | [OCR](references/ocr.md)：OCRmyPDF 写入文字层；pytesseract 只提取文字 |
| 合并、拆分、旋转、水印、加解密 | [页面与保护](references/pages.md)：pypdf、qpdf、pdftk |
| 新建、分页、上下标 | [ReportLab 示例](references/create.md)：Canvas 或 Platypus |
| 填表、定位字段、叠印 | 先读[表单指南](forms.md)，检测交互字段，再选字段写入或坐标填写 |
| 渲染、JavaScript、复杂表格、性能与排错 | [高级参考](reference.md)：按需查 pypdfium2、pdf-lib 和命令行章节 |

所有 `scripts/` 命令相对本 SKILL.md 所在目录运行，不相对 references。先检查所选工具和语言包可用性，示例路径换成实际文件。

## 交付前验证

1. 重开最终文件，用 `pdfinfo output.pdf` 核对页数、尺寸、旋转和加密状态；可用 `qpdf --check output.pdf` 补查结构。对照预期页序，尤其是拼接处及拆分边界。
2. `pdftotext -layout output.pdf -` 抽查正文和数字。OCR 必须在原扫描页验证搜索与文字选区，不以生成文本文件代替。提取结果对照源页检查行列、空页和缺失内容。
3. `pdftoppm -png -r 120 output.pdf preview` 渲染，检查改动页及首尾、不同版式页的缺字、裁切、重叠和方向。表单重读字段并核对勾选、显示值与定位；保护操作核对授权开启结果。
4. 修复后复查，交付时列出文件路径、已验证范围、未验证项和可疑页码。工具不可用或仅做抽样时不要宣称全面通过。
