"""Original synthetic sources for the Verid two-group audit.

The report and the figure deliberately disagree with the observations.
No document contains real subjects, private metadata, or generated timestamps.
"""
from __future__ import annotations

import functools
import io
import struct
import zipfile
import zlib
from xml.sax.saxutils import escape


_HEADERS = ("sample_id", "group", "value", "batch")
_GROUPS = {"control": (8, 9, 10, 10, 11, 12), "treatment": (10, 11, 12, 12, 13, 14)}
_ROWS = [
    (f"{group[0].upper()}{index:02d}", group, str(value), "A" if index <= 3 else "B")
    for group, values in _GROUPS.items()
    for index, value in enumerate(values, 1)
]
_CONTENT = "http://schemas.openxmlformats.org/package/2006/content-types"
_RELS = "http://schemas.openxmlformats.org/package/2006/relationships"
_REL_TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_XL = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_WORD = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'


def _office(main: str, parts: dict[str, tuple[str, str]], rels: dict[str, str]) -> bytes:
    """Package small OOXML parts with fixed dates, ordering and no host metadata."""
    types = "".join(
        f'<Override PartName="/{path}" ContentType="application/vnd.openxmlformats-officedocument.'
        f'{mime}+xml"/>' for path, (mime, _) in parts.items()
    )
    files = {
        "[Content_Types].xml": (
            f'<Types xmlns="{_CONTENT}">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            f'{types}</Types>'
        ),
        "_rels/.rels": (
            f'<Relationships xmlns="{_RELS}">'
            f'<Relationship Id="rId1" Type="{_REL_TYPE}/officeDocument" Target="{main}"/>'
            '</Relationships>'
        ),
        **{path: value for path, (_, value) in parts.items()},
        **rels,
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, xml in files.items():
            entry = zipfile.ZipInfo(name, (2000, 1, 1, 0, 0, 0))
            entry.create_system = 0
            entry.external_attr = 0x20
            archive.writestr(entry, (_XML + xml).encode("utf-8"))
    return buffer.getvalue()


def _workbook() -> bytes:
    rows = []
    for number, fields in enumerate([_HEADERS, *_ROWS], 1):
        cells = []
        for column, value in zip("ABCD", fields):
            if column == "C" and number > 1:
                cells.append(f'<c r="{column}{number}" t="n"><v>{value}</v></c>')
            else:
                cells.append(f'<c r="{column}{number}" t="inlineStr"><is><t>{escape(value)}</t></is></c>')
        rows.append(f'<row r="{number}">' + "".join(cells) + "</row>")
    workbook = (
        f'<workbook xmlns="{_XL}" xmlns:r="{_REL_TYPE}"><sheets>'
        '<sheet name="Synthetic observations" sheetId="1" r:id="rId1"/>'
        '</sheets></workbook>'
    )
    worksheet = (
        f'<worksheet xmlns="{_XL}"><dimension ref="A1:D13"/>'
        '<cols><col min="1" max="4" width="18" customWidth="1"/></cols>'
        '<sheetData>' + "".join(rows) + '</sheetData></worksheet>'
    )
    rels = (
        f'<Relationships xmlns="{_RELS}">'
        f'<Relationship Id="rId1" Type="{_REL_TYPE}/worksheet" Target="worksheets/sheet1.xml"/>'
        '</Relationships>'
    )
    return _office("xl/workbook.xml", {
        "xl/workbook.xml": ("spreadsheetml.sheet.main", workbook),
        "xl/worksheets/sheet1.xml": ("spreadsheetml.worksheet", worksheet),
    }, {"xl/_rels/workbook.xml.rels": rels})


def _report() -> bytes:
    paragraphs = [
        "SYNTHETIC STUDY  /  GROUP COMPARISON",
        "We report a control mean of 10, a treatment mean of 13, and a difference of 3.",
        "Figure 1 shows the reported group means. Each group contains six observations.",
        "Source files: observations.csv, observations.xlsx and figure.png.",
        "The protocol also calls for an independent calibration.csv record.",
        "Synthetic training case. These claims require verification against the original records.",
    ]
    body = []
    for index, text in enumerate(paragraphs):
        title = index == 0
        style = '<w:b/><w:color w:val="292552"/><w:sz w:val="32"/>' if title else '<w:sz w:val="24"/>'
        body.append(
            '<w:p><w:pPr><w:spacing w:after="240"/></w:pPr>'
            f'<w:r><w:rPr>{style}</w:rPr><w:t>{escape(text)}</w:t></w:r></w:p>'
        )
    document = (
        f'<w:document xmlns:w="{_WORD}"><w:body>' + "".join(body)
        + '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
        '<w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440" '
        'w:header="720" w:footer="720" w:gutter="0"/></w:sectPr></w:body></w:document>'
    )
    return _office("word/document.xml", {
        "word/document.xml": ("wordprocessingml.document.main", document)
    }, {})


def _protocol() -> bytes:
    lines = [
        (11, 730, "VERID    /    SYNTHETIC RESEARCH    /    PROTOCOL 01"),
        (25, 671, "Two-group comparison"),
        (15, 604, "01     Observations"),
        (12, 571, "Synthetic data only. Use equal group sizes: 6 control and 6 treatment."),
        (12, 551, "Read sample_id, group, value and batch from observations.csv."),
        (12, 531, "The workbook is a copy, not an independent sample."),
        (15, 471, "02     Computation"),
        (12, 438, "Calculate each arithmetic mean and subtract control from treatment."),
        (12, 418, "Compare with the reported values in paragraph 2 and Figure 1."),
        (12, 398, "Check the influence of individual observations before drawing conclusions."),
        (15, 338, "03     Evidence gap"),
        (12, 305, "An independent calibration.csv record is required but missing."),
        (12, 285, "A numerical match alone cannot establish instrument calibration."),
        (11, 112, "Training material prepared from synthetic records. No real participants."),
    ]
    commands = ["0.16 0.15 0.32 rg", "0.90 0.72 0.42 RG 3 w 64 705 m 531 705 l S"]
    for size, y, line in lines:
        commands.append(f"BT /F1 {size} Tf 64 {y} Td ({line}) Tj ET")
    content = ("\n".join(commands) + "\n").encode("ascii")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        f"<< /Length {len(content)} >>\nstream\n".encode("ascii") + content + b"endstream",
    ]
    pdf = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for index, obj in enumerate(objects, 1):
        offsets.append(len(pdf))
        pdf.extend(f"{index} 0 obj\n".encode("ascii") + obj + b"\nendobj\n")
    xref = len(pdf)
    count = len(objects) + 1
    pdf.extend(f"xref\n0 {count}\n0000000000 65535 f \n".encode("ascii"))
    for offset in offsets:
        pdf.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    pdf.extend(f"trailer\n<< /Size {count} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode("ascii"))
    return bytes(pdf)


# Original stroke alphabet used only by the synthetic raster chart. Each pair
# encodes x,y in a 6 by 8 unit glyph. Spaces separate pen strokes.
_GLYPHS = {
    "A": "083068 1555", "C": "6150100107185867", "D": "08004061674808",
    "E": "60000868 0454", "F": "600008 0454", "G": "61501001071858676434",
    "H": "0008 6068 0464", "I": "0060 3038 0868", "L": "000868",
    "M": "0800346068", "N": "08006860", "O": "105061675818070110",
    "P": "08005061635404", "R": "08005061635404 3468",
    "S": "615010010314546567581807",
    "T": "0060 3038", "U": "000718586760", "V": "003860",
    "Y": "003460 3438", "0": "105061675818070110 0761",
    "1": "123038 1858", "3": "006024546567581807", "5": "600004546567581807",
}


@functools.lru_cache(maxsize=1)
def _figure() -> bytes:
    """A deliberately conflicting figure. Labels are drawn, never embedded as metadata."""
    width, height = 960, 550
    ink = bytes.fromhex("292552")
    paper = bytes.fromhex("F5F3ED")
    amber = bytes.fromhex("E7B86D")
    grid = bytes.fromhex("D4D0D4")
    rows = [bytearray(paper * width) for _ in range(height)]

    def box(x: int, y: int, w: int, h: int, color: bytes) -> None:
        run = color * w
        for line in rows[y:y + h]:
            line[x * 3:(x + w) * 3] = run

    def label(x: int, y: int, text: str, unit: int, color: bytes = ink) -> None:
        for char in text:
            # Supersample only the glyph, keeping peak memory small.
            if char == " ":
                x += 5 * unit
                continue
            edge = 10 * unit
            scale = 3 * unit
            dots = set()
            radius = max(3, 3 * unit // 2)
            for stroke in _GLYPHS[char].split():
                points = [(int(a) * scale, int(b) * scale) for a, b in zip(stroke[::2], stroke[1::2])]
                for (x0, y0), (x1, y1) in zip(points, points[1:]):
                    n = max(abs(x1 - x0), abs(y1 - y0), 1)
                    for step in range(n + 1):
                        cx = x0 + (x1 - x0) * step // n
                        cy = y0 + (y1 - y0) * step // n
                        for dx in range(-radius, radius + 1):
                            for dy in range(-radius, radius + 1):
                                if dx * dx + dy * dy <= radius * radius:
                                    dots.add((cx + dx, cy + dy))
            cover: dict[tuple[int, int], int] = {}
            for dx, dy in dots:
                point = (x + dx // 3, y + dy // 3)
                cover[point] = cover.get(point, 0) + 1
            for (px, py), alpha in cover.items():
                for channel, target in enumerate(color):
                    i = px * 3 + channel
                    rows[py][i] = (rows[py][i] * (9 - alpha) + target * alpha) // 9
            x += edge - unit

    box(0, 0, width, 9, ink)
    box(52, 51, 24, 19, amber)
    label(92, 52, "FIGURE 01", 2)
    box(719, 35, 189, 49, ink)
    label(736, 52, "SYNTHETIC", 2, paper)
    label(54, 106, "GROUP MEANS", 4)
    box(52, 169, 856, 2, grid)
    for tick in (0, 5, 10, 15):
        x = 303 + tick * 38
        box(x, 203, 2, 249, grid)
        label(x - (6 if tick < 10 else 15), 476, str(tick), 2)
    for name, mean, y, color in (("CONTROL", 10, 220, ink), ("TREATMENT", 13, 354, amber)):
        label(54, y + 28, name, 3)
        box(303, y, mean * 38, 80, color)
        label(324 + mean * 38, y + 24, str(mean), 4)
    box(302, 203, 3, 249, ink)

    def chunk(name: bytes, source: bytes) -> bytes:
        return struct.pack(">I", len(source)) + name + source + struct.pack(">I", zlib.crc32(name + source))

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    pixels = b"".join(b"\0" + line for line in rows)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(pixels, 9)) + chunk(b"IEND", b""))


def sample_documents() -> dict[str, bytes]:
    """Return fresh immutable bytes for five related synthetic evidence sources."""
    csv = "".join(",".join(row) + "\r\n" for row in [_HEADERS, *_ROWS])
    return {
        "observations.csv": csv.encode("utf-8"),
        "observations.xlsx": _workbook(),
        "figure.png": _figure(),
        "report.docx": _report(),
        "protocol.pdf": _protocol(),
    }
