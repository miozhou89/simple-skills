# XLSX 与 XLSM

先按 [Office 入口](../SKILL.md) 探测依赖。保留模板格式，先记录工作表名、顺序、隐藏状态、数据范围、合并区域、公式和关键样式。`validate.py` 不支持 XLSX，打包成功不代表正确。

## 创建与编辑 XLSX

分析用 pandas：`pd.read_excel('file.xlsx', sheet_name=None)` 取所有表；用 `dtype`、`usecols`、`parse_dates` 控制类型、列和日期。NaN 用 `pd.notna()` 判断；查全部匹配项，财年数据常在第 50 列之后。需要保留格式或公式时不要用 DataFrame 重写工作簿。

```python
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font

wb = Workbook()
ws = wb.active
ws['A1'] = 10
ws['A1'].font = Font(bold=True, color='FF0000')
ws['B2'] = '=SUM(A1:A10)'
ws.column_dimensions['A'].width = 20
wb.save('output.xlsx')

# 另一示例：增删行列后手工检查并更新依赖公式、图表与命名范围
wb = load_workbook('existing.xlsx')
ws = wb.active
ws.insert_rows(2)
ws.delete_cols(3)
wb.create_sheet('NewSheet')
wb.save('modified.xlsx')
```

大文件流式读取用 `read_only=True`，新建流式写入用 `write_only=True`。代码简洁，避免无关注释和打印；为关键假设、复杂公式和模型部分加说明。总计、百分比、比率和差值用公式（如 `=SUM(B2:B9)`），不要写死 Python 结果。

### 财务模型

- 用户或模板优先；否则统一 Arial 或 Times New Roman。蓝色硬编码输入，黑色计算，绿色工作簿内跨表链接，红色外部链接，黄底关键假设。
- 年份文本 `2024`，货币 `$#,##0` 且表头注明单位，零显示 `-`，百分比 `0.0%`，倍数 `0.0"x"`，负数括号显示。
- 假设单列到独立单元格，如 `=B5*(1+$B$6)` 而非 `=B5*1.05`。硬编码值注明“来源：系统/文档、日期、具体引用、URL”。

## 重算和验证

1. openpyxl 从 1 计数，A1=(1,1)，第 64 列为 BL；一行表头时第 5 条数据在 Excel 第 6 行。先试 2–3 个样例验证列映射、跨表引用 `Sheet1!A1`、绝对引用和预测期一致性，检查循环引用、零分母、负数、极大值。
2. openpyxl 不计算公式。按入口确认宏环境获准后，在技能根目录对 XLSX 输出副本运行 `python scripts/recalc.py output.xlsx 60`（秒）。检查 JSON 的 `error`、`status` 和 `error_summary`；`errors_found` 时定位修复后重算。留意 `#REF!` 无效引用、`#DIV/0!` 除零、`#VALUE!` 类型错误、`#NAME?` 未知名称、`#N/A` 缺失。脚本不可用则用获准的兼容应用重算，否则报告未验证。
3. 分别用 `load_workbook(path, data_only=False)` 核对公式和 `data_only=True` 只读缓存值，**后者绝不能保存**。对照源数据独立核算关键结果，检查空或旧缓存、错误单元格、工作表结构、样式、图表及打印区。仅 `success` 不证明公式业务逻辑正确。

## XLSM 保宏

不执行源宏，不改扩展名，不走 XLSX 解包打包或自动重算流程。先备份，在确认工具能保留所需特性后编辑副本：

```python
from openpyxl import load_workbook
from zipfile import ZipFile

wb = load_workbook('source.xlsm', keep_vba=True, data_only=False, keep_links=True)
# 仅改用户要求的单元格
wb.save('result.xlsm')
with ZipFile('source.xlsm') as src, ZipFile('result.xlsm') as dst:
    assert dst.testzip() is None
    for name in src.namelist():
        if name.lower().endswith('vbaproject.bin'):
            assert dst.read(name) == src.read(name)
```

再用 `keep_vba=True` 重开，核对宏部件清单、内容类型、关系、工作表与公式；在禁用文档宏的兼容应用中复核。字节相同不保证签名、控件或图形保真；涉及这些特性时先选择能保留它们的原生工具，无法保证则停止并说明，不静默降级为 XLSX。
