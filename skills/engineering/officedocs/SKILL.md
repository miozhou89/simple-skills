---
name: officedocs
description: "实际读取、提取、创建、编辑、转换或验证 Word DOCX、PowerPoint PPTX、Excel XLSX/XLSM 文件，以及清洗或交付 CSV/TSV 表格文件时使用。仅提到扩展名、写报告文案或演讲提纲、通用编程、PDF 单独处理、HTML 或 Google Docs/Sheets API 任务不触发。"
---

# Office 文件处理

先确认输入、目标格式和必须保留的内容。保留原件，用独立副本工作；只读对应任务的指南。以下及参考页中 `scripts/` 均相对本 SKILL.md 所在目录，不是 references；在工作目录运行时改用脚本绝对路径，输入输出也用明确路径。

## 能力矩阵

| 格式与指南 | 读写路径 | unpack.py / pack.py | validate.py | 交付验证 |
|---|---|---|---|---|
| [DOCX](references/docx.md) | pandoc 读取、docx-js 创建、XML 修订/评论 | 支持 | 支持 | 对照修订、内容和分页 |
| [PPTX](references/pptx.md) | markitdown 读取、[模板编辑](editing.md)、[从零创建](pptxgenjs.md) | 支持 | 支持 | 页序、占位符、逐页渲染 |
| [XLSX](references/xlsx.md) | pandas 分析、openpyxl 公式和样式 | 支持 | 不支持 | 重开、重算、核对结果 |
| [XLSM](references/xlsx.md) | 保留扩展名，`keep_vba=True` | 不支持 | 不支持 | 比对 VBA 部件及关系，不运行源宏 |
| [CSV / TSV](references/delimited.md) | csv 模块按原方言读写 | 不适用 | 不适用 | 重读比对字段、编码和分隔符 |

`scripts/office/validate.py` 只验证 DOCX、PPTX，不支持 XLSX。打包成功不表示已通过 XML 验证。`scripts/recalc.py` 用于 XLSX 公式重算和错误扫描，不验证 XML。

## 依赖与权限

按所选路径先探测，只检查需要的模块和程序，例如：

```bash
python -c "import importlib.util as u; print({n: bool(u.find_spec(n)) for n in ['lxml','defusedxml','openpyxl','pandas','markitdown','PIL']})"
node -p "require.resolve('docx')"
node -p "require.resolve('pptxgenjs')"
command -v pandoc; command -v soffice; command -v pdftoppm
```

缺依赖时先选现有等效工具，或说明影响和所需包，获准后才在虚拟环境或项目本地安装。未经明确授权不得全局安装、提权或更改用户配置。`accept_changes.py` 和 `recalc.py` 会设置 LibreOffice 宏，后者可写入用户配置；仅在获准的隔离环境运行，不启用文档自带宏。

## 共用命令与交付

```bash
python scripts/office/unpack.py file.docx unpacked/
# 编辑后重新打包；DOCX、PPTX 分别使用同格式原件
python scripts/office/pack.py unpacked/ output.docx --original file.docx
python scripts/office/validate.py output.docx
# 视觉检查，亦可替换为 PPTX / XLSX
python scripts/office/soffice.py --headless --convert-to pdf output.docx
pdftoppm -jpeg -r 150 output.pdf page
```

重开最终文件，对照目标核对内容、格式、保留项和矩阵中的检查。版式交付检查逐页图像，修复后重新验证（`pdftoppm -f N -l N` 可复查指定页）。报告文件路径、完成的检查和未验证项，不能把缺少依赖或跳过检查说成通过。
