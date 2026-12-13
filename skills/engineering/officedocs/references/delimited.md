# CSV / TSV 保真编辑

先检查原始字节、BOM、编码、换行及末行是否有换行；用多行样本确认分隔符、引号、双引号转义或 escapechar、表头和空行。TSV 通常为制表符。编码或方言有歧义时先确认，不用替换字符吞掉解码错误。禁止直接按逗号或换行 split。

示例假设已确认 UTF-8 BOM、逗号、双引号、CRLF 和末行换行；无 BOM 改用 `utf-8`，TSV 改用 `delimiter='\t'`，其他参数也按源调整。

```python
import csv

fmt = dict(delimiter=',', quotechar='"', doublequote=True, quoting=csv.QUOTE_MINIMAL)
with open('input.csv', encoding='utf-8-sig', newline='') as f:
    expected = list(csv.reader(f, strict=True, **fmt))
# 仅按请求改 expected，保留表头、空字段、空行和顺序
with open('output.csv', 'x', encoding='utf-8-sig', newline='') as f:
    csv.writer(f, lineterminator='\r\n', **fmt).writerows(expected)
with open('output.csv', encoding='utf-8-sig', newline='') as f:
    assert list(csv.reader(f, strict=True, **fmt)) == expected
```

- 字段默认按字符串保留，尤其是前导零、长编号、日期、`NA` 和空值。pandas 分析可用 `dtype=str, keep_default_na=False, skip_blank_lines=False`，注意重复列名。不要经 Excel 自动推断再回存。对可能被表格应用当作公式的文本提示风险，未经同意不改原值。
- 重读比对逻辑行数、每行列数、列顺序、改动范围、引号内换行及分隔符，再核对 BOM、编码与换行。csv.writer 可能规范化可选引号；要求字节级保留时仅精确修改目标字段，比较未改区域原始字节。大文件分批处理并逐行复核。
- 纯文本不承载多表、样式或工作簿公式结构；需要这些特性时另行确认是否交付 XLSX。
