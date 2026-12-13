# 页面处理、水印与密码

先明确页码范围、顺序和旋转角度，写入新文件。以下代码段共用导入。按页复制只适合简单文档；有书签、表单、附件等时优先整份克隆或使用支持相关结构的操作，逐项查验保留情况。

## pypdf

```python
from pypdf import PdfReader, PdfWriter

writer = PdfWriter()
for name in ['doc1.pdf', 'doc2.pdf', 'doc3.pdf']:
    writer.append(name)
with open('merged.pdf', 'wb') as output:
    writer.write(output)
```

拆成单页文件：

```python
reader = PdfReader('input.pdf')
for i, page in enumerate(reader.pages, 1):
    writer = PdfWriter()
    writer.add_page(page)
    with open(f'page_{i}.pdf', 'wb') as output:
        writer.write(output)
```

只旋转第一页，保留其余页面：

```python
writer = PdfWriter(clone_from='input.pdf')
writer.pages[0].rotate(90)  # 顺时针
writer.write('rotated.pdf')
```

加载水印首页叠加到各页。先确认水印透明度、画布大小和旋转方向与目标相符，逐种页面尺寸核查遮挡。

```python
watermark = PdfReader('watermark.pdf').pages[0]
writer = PdfWriter(clone_from='document.pdf')
for page in writer.pages:
    page.merge_page(watermark)
writer.write('watermarked.pdf')
```

仅处理获授权的文件。用支持 AES 的 pypdf 与加密后端；不把实际密码写入脚本、命令历史或报告。验证无密码打不开、指定密码能重开且内容正确。

```python
from getpass import getpass

writer = PdfWriter(clone_from='input.pdf')
user, owner = getpass('User password: '), getpass('Owner password: ')
if not user or not owner:
    raise ValueError('密码不能为空')
writer.encrypt(user, owner, algorithm='AES-256')
writer.write('encrypted.pdf')
```

## 命令行替代方案

qpdf 示例，解密时 `--password-file=-` 从标准输入读取已知密码，使用受保护的输入源。

```bash
qpdf --empty --pages file1.pdf file2.pdf -- merged.pdf
qpdf input.pdf --pages . 1-5 -- pages1-5.pdf
qpdf input.pdf --pages . 6-10 -- pages6-10.pdf
qpdf input.pdf --rotate=+90:1 output.pdf
qpdf --password-file=- --decrypt encrypted.pdf decrypted.pdf
```

有 pdftk 时可用以下命令；`burst` 在空目录执行，避免覆盖同名页。

```bash
pdftk file1.pdf file2.pdf cat output merged.pdf
pdftk input.pdf burst
pdftk input.pdf rotate 1east output rotated.pdf
```
