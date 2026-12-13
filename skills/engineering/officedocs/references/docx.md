# DOCX 读取与修订

命令相对 [Office 入口](../SKILL.md) 所在目录。按任务选择：

```bash
pandoc --track-changes=all document.docx -o output.md
# 旧版 .doc 先转换副本
python scripts/office/soffice.py --headless --convert-to docx document.doc
# 仅明确要求接受全部修订时，在隔离环境用 LibreOffice 宏生成干净副本
python scripts/accept_changes.py input.docx output.docx
```

## 创建新文档（docx-js）

先确认 Node 能解析 `docx`。显式设置纸张和边距，不依赖默认 A4。1440 DXA = 1 英寸；US Letter 12240 × 15840，左右各 1 英寸后可用宽度 9360。横向传纵向尺寸加 `orientation: PageOrientation.LANDSCAPE`，库会交换宽高。

覆盖内置样式用精确 ID（Heading1、Heading2…）和 `outlineLevel`（H1=0，H2=1），目录用 HeadingLevel 标题。以下为配置片段：

```javascript
{ id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
  run: { size: 32, bold: true, font: "Arial" },
  paragraph: { spacing: { before: 240, after: 240 }, outlineLevel: 0 } },
```

- 换段用独立 Paragraph 而非 `\n`。列表用 numbering 和 `LevelFormat.BULLET` / `DECIMAL`，不用手插 •；相同 reference 连续编号，不同则重启。
- 表格与每个单元格同时设 `WidthType.DXA` 宽度，避免百分比在 Google Docs 失效。满宽表 `columnWidths` 之和等于内容宽度；底纹用 `ShadingType.CLEAR` 避免 SOLID 变黑；单元格 `margins: { top: 80, bottom: 80, left: 120, right: 120 }`。分隔线用段落 border，不用有最小高度的表格。
- `ImageRun` 传 type（png/jpg）及 altText 的 title、description、name。

```javascript
new Paragraph({ children: [new PageBreak()] }) // 分页符放在段落内
new ExternalHyperlink({ children: [new TextRun({ text: "点此", style: "Hyperlink" })], link: "https://example.org" })
new Bookmark({ id: "c1", children: [new TextRun("第一章")] }) // 配合 InternalHyperlink anchor
footnotes: { 1: { children: [new Paragraph("来源")] } } // 正文用 FootnoteReferenceRun(1)
tabStops: [{ type: TabStopType.RIGHT, position: TabStopPosition.MAX }] // 点引导符用 PositionalTab leader: DOT
column: { count: 2, space: 720, equalWidth: true, separate: true } // 自定义列用 new Column({width, space})
new TableOfContents("目录", { hyperlink: true, headingStyleRange: "1-3" })
headers: { default: new Header({ children: [/*…*/] }) } // 页脚同理，页码用 PageNumber.CURRENT
```

## 编辑现有文档

1. `python scripts/office/unpack.py document.docx unpacked/` 合并相邻文本块并转换智能引号；用 `--merge-runs false` 保留块边界。
2. 用文件编辑工具精确替换 `unpacked/word/` 下 XML。智能引号可用 `&#x2018;` `&#x2019;` `&#x201C;` `&#x201D;`。修订和评论默认作者 Opencode，用户指定时保持一致。
3. `python scripts/office/pack.py unpacked/ output.docx --original document.docx`，检查 durableId、`xml:space="preserve"` 自动修复结果。`--validate false` 会跳过检查，不能作为通过依据。
4. `python scripts/office/validate.py output.docx`，失败则解包修复重打包；对照带修订文本、评论锚点和渲染图，检查目录、页眉页脚、分页、表格和图片。

### XML 参考

替换整个 `<w:r>` 为同级修订，复制原 `<w:rPr>` 保持格式。只标记变更，如“期限为 30 天”只替换数字；用唯一 ID 和实际时间。

```xml
<w:del w:id="2" w:author="Opencode" w:date="2025-01-01T00:00:00Z">
  <w:r><w:delText>30</w:delText></w:r>
</w:del>
<w:ins w:id="3" w:author="Opencode" w:date="2025-01-01T00:00:00Z">
  <w:r><w:t>60</w:t></w:r>
</w:ins>
```

- 删除整段或列表项时在段落标记 `w:pPr/w:rPr` 中也加 `<w:del/>`，避免接受后空段。拒绝他人插入可在其 `w:ins` 内嵌 `w:del`；恢复删除则在原 `w:del` 后加 `w:ins`，不篡改原修订。
- 评论：`python scripts/comment.py unpacked/ 0 "文本"`；回复用新 ID 和 `--parent 0`，作者用 `--author`。在 document.xml 将 `w:commentRangeStart`、`w:commentRangeEnd` 放在 `w:r` 同级，补对应 `w:commentReference`；回复范围嵌在父范围内。
- 图片放 `word/media/`，在 `word/_rels/document.xml.rels` 关联 `rId5` → `media/image1.png`，`[Content_Types].xml` 注册 `<Default Extension="png" ContentType="image/png"/>`。引用 `<a:blip r:embed="rId5"/>`，尺寸 `<wp:extent cx="914400" cy="914400"/>`（914400 EMU = 1 英寸）。
