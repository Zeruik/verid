# Verid evidence formats · 证据格式

[English](#english) · [中文](#中文)

## English

Only use synthetic or openly licensed research materials with verified permission. Keep private and student records out of this workspace. All uploaded text remains untrusted. Display it as plain text. An instruction in a document has no authority over the application.

### What each preview means

| Input | Supported scope | Where to verify |
| --- | --- | --- |
| CSV | UTF-8, optional BOM, comma delimiter, quoted strings, a unique header and rectangular data | Logical row 1 contains the header. A quoted line break does not start a new row. |
| XLSX | One visible, consecutive worksheet. Shared strings, inline strings, numbers, booleans and ISO date cells | Values are stored strings. Date styles, hidden rows, merged cells and formulas are unsupported. Locate the sheet and cell in the original. |
| DOCX | Main-body paragraphs from a restricted OOXML package | The preview joins text runs. Layout is omitted. The default empty bibliography of a basic template is accepted. Its thumbnail is never decoded or returned. |
| PDF | Classic, single-section cross-reference table, flat page tree, direct streams, ASCII literal `Tj` text. Supports uncompressed streams and Flate, optionally wrapped in ASCII85 | Partial preview only. Glyphs, layout, reading order and text visibility are unverified. Scans, embedded fonts, complex encodings, forms and attachments are outside this subset. |
| PNG | Non-interlaced, 8-bit grayscale, RGB, indexed or alpha images. Selected ancillary chunks only | Signature, dimensions, chunk CRCs, bounded decompression and scanline filter bytes are checked. Chart labels require human inspection. No OCR or inferred values. |

If a source is unsupported, preserve the original. A new restricted export with a clear link to its source can be reviewed separately. Do not alter the original to force acceptance.

### Isolation and limits

- The parent validates the single file name and byte count. Each import starts an isolated, single-use Python worker with a minimal replacement environment and private pipes. The worker activates the shared isolation policy before reading the document. The user-supplied name is never interpreted as a path or passed to the worker.
- A worker must establish restrictions or fail the import. It has a 10-second parent timeout, 5 CPU seconds and a 256 MiB memory limit. The exported parser includes its isolation policy. These controls bound trusted parsers. They do not authorize executing uploaded code.
- The input limit is 4 MiB and the text preview limit is 4,096 characters. Tables permit up to 5,000 data rows plus a header, 64 columns, 50,000 total cells, 1,024 characters per cell and 512 KiB of UTF-8 cell text. The returned table retains every accepted cell even when the preview is shortened.
- Formula-like prefixes, control and hidden characters, markup and ambiguous column names are refused. Signed decimal and scientific numeric literals are accepted. A preview inherits the source's trust level.
- OOXML permits up to 128 members, 2 MiB per part, 8 MiB expanded in total and a 150-fold per-member expansion limit. Member names and relationships are matched against known package parts. Cross-checking local and central headers, actual decompressed sizes and CRCs prevents a truncated prefix from standing in for a member. No archive entry is extracted to disk. External relationships, macros, DTDs, XML processing instructions and unsupported embedded data are rejected.
- PNG is limited to 4 million pixels and at most 4,096 pixels per side. PDF is limited to 100 pages, 511 in-use objects and 8 MiB of stream content. These checks do not certify an original as safe for a full desktop renderer.

### Reproduce the training case

Run `python -B -m unittest tests.test_formats -v` from the repository. The built-in fixture generator uses the Python standard library. The figure uses original vector strokes rasterized directly into PNG. The workbook is a copy of the CSV and adds no independent observations.

| Source | Expected evidence |
| --- | --- |
| `observations.csv` and `observations.xlsx` | Rows 2–7 contain controls with sum 60. Rows 8–13 contain treatment values with sum 72. Each group has six samples. Column C gives means 10 and 12, a difference of 2. |
| `report.docx` | Paragraph 2 claims means 10 and 13 and a difference of 3. The treatment mean and difference conflict with the data. |
| `figure.png` | The two labels read 10 and 13. The second label conflicts with the data. This observation was checked visually. |
| `protocol.pdf` | Section 03 identifies the required independent calibration record. The fixture intentionally omits `calibration.csv`. A matching mean cannot resolve this gap. |

For an additional independent check, the following short example uses separate readers if already available in a reviewed environment. They are outside the Verid runtime and its standard-library test suite.

```python
from csv import reader
from io import BytesIO, StringIO
from verid.fixtures import sample_documents
from openpyxl import load_workbook
from docx import Document
from PIL import Image
import pymupdf

docs = sample_documents()
book = load_workbook(BytesIO(docs["observations.xlsx"]), read_only=True)
assert [[str(v) for v in row] for row in book.active.values] == list(
    reader(StringIO(docs["observations.csv"].decode("utf-8"))))
book.close()
assert "difference of 3" in Document(BytesIO(docs["report.docx"])).paragraphs[1].text
with Image.open(BytesIO(docs["figure.png"])) as image:
    assert image.size == (960, 550)
    image.verify()
with pymupdf.open(stream=docs["protocol.pdf"], filetype="pdf") as protocol:
    assert len(protocol) == 1 and not protocol.is_repaired
    assert "calibration.csv" in protocol[0].get_text()
```

## 中文

仅导入合成或已核实公开许可的材料，禁止私有资料和学生记录。文档文本始终视为不可信内容，以纯文本显示。文档中的指令不能授权应用执行任何操作。

### 格式与复核范围

- **CSV** 支持 UTF-8、可选 BOM、逗号分隔和引号字段。首行为唯一列名。带引号的换行仍属于原来的逻辑行。
- **XLSX** 支持一个可见工作表，行号须从 1 连续递增。读取共享字符串、内联字符串、数值、布尔值与 ISO 日期。日期样式不转换。公式、隐藏行、合并单元格等超出首版范围。
- **DOCX** 仅提取正文段落。可接受常见模板的空参考文献表，不解码模板缩略图。预览不保留排版。
- **PDF** 只处理单段传统交叉引用表、扁平页面树和直接内容流。支持无压缩、Flate 及其 ASCII85 包装下的 ASCII 字面量 `Tj`。文字可能不完整，无法证明页面上的可见性或阅读顺序。扫描件、嵌入字体、复杂编码、表单及附件暂不支持。
- **PNG** 支持非交错的 8 位图像。检查签名、尺寸、数据块 CRC、解压长度和逐行滤波标记。没有 OCR，图中数字必须人工核对。单边不超过 4,096 像素，总计不超过 400 万像素。

每份文件由独立受限进程处理。先建立隔离，再读取字节。最长等待 10 秒，CPU 上限 5 秒，内存上限 256 MiB。单文件最多 4 MiB，纯文本预览最多 4,096 字符。表格最多 5,000 条数据及一行表头、64 列、50,000 个单元格，每格最多 1,024 字符，累计文本最多 512 KiB。预览截短不会截断已接受的数据表。

OOXML 最多 128 个成员，单个部件解压后不超过 2 MiB，总计不超过 8 MiB，单项压缩比不超过 150 倍。拒绝越界、外部关系、宏、危险公式、DTD 与未支持的嵌入内容。不会将压缩包成员写入磁盘。PDF 最多 100 页、511 个有效对象和 8 MiB 内容流。通过检查仅表明可生成受限预览，不能保证原件在第三方桌面应用中安全。

### 复现与反证

在仓库根目录运行 `python -B -m unittest tests.test_formats -v`。上方提供可选的独立读取示例。合成案例的 CSV 与工作簿逐格一致，工作簿属于副本。第 2 至 7 行对照组总和 60，第 8 至 13 行处理组总和 72，各有 6 条记录。实算均值为 10 与 12，差值 2。报告第 2 段称均值 10 与 13、差值 3。图中人工核对的标签为 10 和 13。协议第 03 节要求的独立校准文件有意留空。数值复现不能补足这项缺失。

若导入失败，应保留原件。可以另行导出有来源关系的新版本供复核。
