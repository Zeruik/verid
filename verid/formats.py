"""Bounded, inert previews of evidence. No uploaded name is ever opened as a path.

Only parse_document is an entry point for untrusted bytes. The other readers run
in a fresh, restricted CPython worker. Fail closed on unsupported structures.
"""
from __future__ import annotations

import base64
import codecs
import csv
import io
import json
import os
from pathlib import Path
import re
import stat
import struct
import subprocess
import sys
import unicodedata
from xml.etree import ElementTree as ET
import zipfile
import zlib

MAX_BYTES = 4 * 1024 * 1024
_MAX_PREVIEW = 4096
_MAX_ROWS = 5001  # including header
_MAX_COLUMNS = 64
_MAX_CELLS = 50_000
_MAX_TEXT_BYTES = 512 * 1024
_KINDS = {"csv", "xlsx", "docx", "png", "pdf"}
_INVALID = "Invalid or unsupported document structure."
_ACTIVE = "Active content, formulas or external references are not supported."
_LIMIT = "Document exceeds safe preview limits."
_ISOLATION = "Document worker unavailable or interrupted. No preview was accepted."


class DocumentError(ValueError):
    """A safe-to-display reason for refusing an import."""


def _require(condition: object, message: str = _INVALID) -> None:
    if not condition:
        raise DocumentError(message)


def validate_filename(name: str) -> str:
    """Return the kind of a single, unambiguous file name."""
    reason = "Supply a single safe file name without paths or hidden characters."
    _require(isinstance(name, str) and 1 <= len(name) <= 150, reason)
    normalized = unicodedata.normalize("NFKC", name)
    _require(normalized == name.strip() == name and not name.startswith("."), reason)
    _require(not re.search(r'[<>:"/\\|?*]', name), reason)
    _require(not any(unicodedata.category(c).startswith("C") for c in name), reason)
    _require(len(name.encode("utf-8")) <= 240, reason)
    stem, _, kind = name.lower().rpartition(".")
    _require(stem and stem == stem.strip() and ".." not in name, reason)
    _require(not re.fullmatch(r"(con|prn|aux|nul|com[0-9]|lpt[0-9]|conin\$|conout\$)",
                              stem.split(".")[0].strip()), reason)
    _require(not re.search(r"\.(exe|cmd|bat|lnk|com|vbs|ps1|js|html?|svg|xlsm|docm)$", stem), reason)
    _require(kind in _KINDS, "Supported formats are CSV, XLSX, DOCX, PNG and PDF.")
    return kind


def parser_sources() -> dict[str, bytes]:
    """Ship the parser and its isolation policy even for import-only reviews."""
    source = Path(__file__)
    policy = source.with_name("isolation") / "__init__.py"
    return {"verid/formats.py": source.read_bytes(),
            "verid/isolation/__init__.py": policy.read_bytes()}


def parse_document(name: str, data: bytes) -> dict:
    """Extract a JSON-ready, plain-text preview without evaluating any content."""
    from .isolation import child_environment

    kind = validate_filename(name)
    _require(isinstance(data, bytes) and 0 < len(data) <= MAX_BYTES,
             "Provide a non-empty document up to 4 MiB.")
    command = [sys.executable, "-I", "-B", "-S", "-X", "utf8", os.path.abspath(__file__), kind]
    try:
        run = subprocess.run(
            command, input=data, capture_output=True, close_fds=True,
            timeout=10, env=child_environment(),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        _require(run.returncode == 0 and len(run.stdout) <= 2 * 1024 * 1024, _ISOLATION)
        result = json.loads(run.stdout)
        _require(isinstance(result, dict), _ISOLATION)
        if "error" in result:
            raise DocumentError(result["error"])
        _require(result.get("kind") == kind, _ISOLATION)
        return result
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError, UnicodeError, KeyError):
        raise DocumentError(_ISOLATION) from None


def _plain(value: str) -> str:
    # Plain text is still untrusted. Callers must use textContent, never HTML.
    _require(not any(c not in "\t\n\r" and unicodedata.category(c) in {"Cc", "Cf", "Cs"}
                     for c in value), "Hidden or control characters are unsupported.")
    _require(not re.search(r"<[!?/]?[a-zA-Z][^<>]*>", value), _ACTIVE)
    return value


def _preview(kind: str, text: str, metadata: dict, warnings: list[str] | None = None,
             table: list[list[str]] | None = None) -> dict:
    warnings = list(warnings or ())
    if len(text) > _MAX_PREVIEW:
        warnings.append("Preview shortened to 4096 characters.")
    return {"kind": kind, "text": _plain(text[:_MAX_PREVIEW]), "metadata": metadata,
            "warnings": warnings, "table": table or []}


_SIGNED_NUMBER = re.compile(r"[+-](?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?")


def _table(kind: str, source, **metadata) -> dict:
    rows: list[list[str]] = []
    size = 0
    for row in source:
        _require(0 < len(row) <= _MAX_COLUMNS and len(rows) < _MAX_ROWS
                 and (len(rows) + 1) * len(row) <= _MAX_CELLS, _LIMIT)
        _require(not rows or len(row) == len(rows[0]), "Inconsistent table width.")
        for value in row:
            _require(len(value) <= 1024, _LIMIT)
            size += len(value.encode("utf-8"))
            _require(size <= _MAX_TEXT_BYTES, _LIMIT)
            clean = unicodedata.normalize("NFKC", _plain(value)).strip()
            if clean.startswith(("=", "+", "-", "@")):
                _require(_SIGNED_NUMBER.fullmatch(clean), _ACTIVE)
            _require(not re.search(r"_x[0-9a-fA-F]{4}_", clean, re.I), _ACTIVE)
        if not rows:
            keys = [unicodedata.normalize("NFKC", s).strip().casefold() for s in row]
            _require(all(keys) and len(set(keys)) == len(keys), "Empty or duplicate column name.")
        rows.append(row)
    _require(len(rows) >= 2, "A header and at least one data row are required.")
    metadata.update(rows=len(rows) - 1, columns=len(rows[0]))
    text = "\n".join("\t".join(row) for row in rows)
    return _preview(kind, text, metadata, table=rows)


def _csv(data: bytes) -> dict:
    _require(not data.startswith((b"PK\x03\x04", b"%PDF-", b"\x89PNG")), _INVALID)
    text = data.decode("utf-8-sig")
    _require(not text.startswith(("%PDF-", "PK\x03\x04")), _INVALID)
    csv.field_size_limit(1024)
    return _table("csv", csv.reader(io.StringIO(text, newline=""), strict=True), encoding="UTF-8")


def _inflate(data: bytes, limit: int, *, raw: bool = False) -> bytes:
    """Reject truncated, concatenated or oversized deflate streams."""
    inflater = zlib.decompressobj(-zlib.MAX_WBITS if raw else zlib.MAX_WBITS)
    result = inflater.decompress(data, limit + 1)
    _require(len(result) <= limit, _LIMIT)
    _require(inflater.eof and not inflater.unused_data and not inflater.unconsumed_tail)
    return result


def _png(data: bytes) -> dict:
    _require(data.startswith(b"\x89PNG\r\n\x1a\n"))
    view = memoryview(data)
    offset = 8
    seen: set[bytes] = set()
    compressed = bytearray()
    width = height = channels = 0
    for _ in range(512):
        length, tag = struct.unpack_from(">I4s", view, offset)
        start, end = offset + 8, offset + 8 + length
        _require(end + 4 <= len(view))
        _require(zlib.crc32(view[offset + 4:end]) == struct.unpack_from(">I", view, end)[0])
        body = view[start:end]
        offset = end + 4
        _require(seen or tag == b"IHDR")
        _require(tag not in seen or tag in {b"IDAT", b"tEXt"})
        _require(b"IDAT" not in seen or tag in {b"IDAT", b"IEND"})
        if tag == b"IHDR":
            width, height, depth, color, comp, filt, interlace = struct.unpack(">IIBBBBB", body)
            _require(0 < width <= 4096 and 0 < height <= 4096 and width * height <= 4_000_000, _LIMIT)
            _require(depth == 8 and color in {0, 2, 3, 4, 6} and (comp, filt, interlace) == (0, 0, 0),
                     "Only non-interlaced 8-bit PNG is supported.")
            channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[color]
        elif tag == b"PLTE":
            _require(color in {2, 3, 6} and 0 < length <= 768 and length % 3 == 0)
        elif tag == b"IDAT":
            _require(color != 3 or b"PLTE" in seen)
            compressed.extend(body)
        elif tag == b"IEND":
            _require(length == 0 and compressed and offset == len(view))
            break
        elif tag == b"tEXt":
            _require(length <= 4096 and b"\0" in bytes(body), _LIMIT)
            _plain(bytes(body).replace(b"\0", b" ").decode("latin1"))
        elif tag == b"tRNS":
            _require((color == 3 and b"PLTE" in seen and 0 < length <= 256)
                     or (color == 0 and length == 2) or (color == 2 and length == 6))
        else:
            _require({b"gAMA": 4, b"sRGB": 1, b"pHYs": 9, b"cHRM": 32}.get(tag) == length)
        seen.add(tag)
    else:
        raise DocumentError(_LIMIT)
    stride = width * channels + 1
    pixels = _inflate(compressed, stride * height)
    _require(len(pixels) == stride * height and max(pixels[::stride]) <= 4)
    return _preview("png", f"PNG · {width} × {height} px",
                    {"width": width, "height": height, "bit_depth": 8, "color_type": color},
                    ["Dimensions and stream checked. Read chart labels manually. No OCR."])


# Strict OOXML subset. No extraction to disk, package resolution or renderers.
_PKG = "{http://schemas.openxmlformats.org/package/2006/relationships}"
_TYPES = "{http://schemas.openxmlformats.org/package/2006/content-types}"
_OFFICE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_X = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_PARTS = {
    "xlsx": re.compile(r"xl/(?:workbook|sharedStrings|styles|theme/theme[0-9]+|worksheets/sheet[0-9]+)\.xml"
                       r"|xl/_rels/workbook\.xml\.rels"),
    "docx": re.compile(r"word/(?:document|settings|styles|stylesWithEffects|webSettings|fontTable|"
                       r"numbering|theme/theme[0-9]+)\.xml|word/_rels/document\.xml\.rels"
                       r"|customXml/(?:item1\.xml|itemProps1\.xml|_rels/item1\.xml\.rels)"
                       r"|docProps/thumbnail\.jpeg"),
}
_GENERAL = {"[Content_Types].xml", "_rels/.rels", "docProps/core.xml", "docProps/app.xml"}
_BLOCKED_TAGS = {
    "f", "formula", "formula1", "formula2", "definedname", "connection", "externalreference",
    "hyperlink", "object", "oleobject", "fldchar", "fldsimple", "instrtext", "delinstrtext",
    "altchunk", "attachedtemplate", "activex", "script", "macro", "vbaproject", "subdoc",
    "include", "import", "olelink", "databinding", "dde", "querytable", "ins", "del",
    "movefrom", "moveto", "vanish", "webhidden", "hlinkclick", "pivotcachedefinition",
    "autofilter", "mergecell", "protectedrange",
}
_RELATIONS = {
    "officeDocument", "worksheet", "styles", "theme", "sharedStrings", "settings", "webSettings",
    "fontTable", "numbering", "extended-properties", "customXml", "customXmlProps",
}
_EXTRA_RELATIONS = {
    "http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties",
    "http://schemas.openxmlformats.org/package/2006/relationships/metadata/thumbnail",
    "http://schemas.microsoft.com/office/2007/relationships/stylesWithEffects",
}


def _xml(data: bytes) -> ET.Element:
    xml = data.decode("utf-8-sig")
    if xml.startswith("<?xml "):
        end = xml.find("?>")
        _require(0 < end < 200)
        decl = xml[:end].lower()
        _require("encoding" not in decl or re.search(r"""encoding\s*=\s*["']utf-?8["']""", decl))
        xml = xml[end + 2:]
    _require("<!" not in xml and "<?" not in xml and "\0" not in xml, _ACTIVE)
    depth = count = 0
    parser = ET.XMLPullParser(events=("start", "end"))
    for pos in range(0, len(xml), 8192):
        parser.feed(xml[pos:pos + 8192])
        for event, node in parser.read_events():
            if event == "start":
                depth += 1
                count += 1
                _require(depth <= 64 and count <= 150_000 and len(node.attrib) <= 64, _LIMIT)
                name = node.tag.rsplit("}", 1)[-1].lower()
                _require(name not in _BLOCKED_TAGS, _ACTIVE)
                _require(not any(key.rsplit("}", 1)[-1].lower() in {"href", "src", "base", "action"}
                                 for key in node.attrib), _ACTIVE)
                if name in {"row", "col"}:
                    _require(node.get("hidden", "0") in {"0", "false"}, "Hidden data is unsupported.")
            else:
                depth -= 1
                if depth == 0:
                    root = node
    parser.close()
    _require(count > 0 and depth == 0)
    return root


def _part_bytes(data: bytes, item: zipfile.ZipInfo, boundary: int) -> bytes:
    """Cross-check the local header and bound actual inflation, even if both
    directory and local headers understate the size and hash just a prefix.
    """
    local = item.header_offset
    fields = struct.unpack_from("<4sHHHHHIIIHH", data, local)
    signature, _, flags, method, _, _, crc, stored, size, strlen, extra = fields
    _require(signature == b"PK\x03\x04" and method == item.compress_type and flags == item.flag_bits)
    _require(flags & ~0x080E == 0)  # compression options, descriptors, UTF-8 names
    _require(data[local + 30:local + 30 + strlen] == item.filename.encode("ascii"))
    start = local + 30 + strlen + extra
    end = start + item.compress_size
    _require(end <= boundary)
    expected = (item.CRC, item.compress_size, item.file_size)
    if flags & 8:
        descriptor = data[end:boundary]
        _require(len(descriptor) == 12 or (len(descriptor) == 16 and descriptor.startswith(b"PK\x07\x08")))
        _require(struct.unpack("<III", descriptor[-12:]) == expected)
    else:
        _require(end == boundary and (crc, stored, size) == expected)
    raw = data[start:end]
    if method == zipfile.ZIP_DEFLATED:
        raw = _inflate(raw, item.file_size, raw=True)
    _require(len(raw) == item.file_size and zlib.crc32(raw) == item.CRC)
    return raw


def _office_parts(kind: str, data: bytes) -> dict[str, ET.Element]:
    # Check the central directory before constructing a ZipFile or allocating
    # a list of entries. ZIP64, encrypted archives and comments are unsupported.
    _require(data.startswith(b"PK\x03\x04") and data[-22:-18] == b"PK\x05\x06")
    disk, start, local, count, size, offset, comment = struct.unpack_from("<HHHHIIH", data, len(data) - 18)
    _require(disk == start == comment == 0 and local == count and offset + size == len(data) - 22)
    _require(1 <= count <= 128 and size <= 128 * 1024, _LIMIT)
    parts: dict[str, ET.Element] = {}
    total = 0
    names = set()
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        _require(len(archive.infolist()) == count)
        entries = sorted(archive.infolist(), key=lambda x: x.header_offset)
        _require(entries[0].header_offset == 0)
        boundaries = [item.header_offset for item in entries[1:]] + [offset]
        for item, boundary in zip(entries, boundaries):
            name = item.filename
            _require(item.orig_filename == name and name.casefold() not in names)
            names.add(name.casefold())
            _require(len(name) <= 160 and not name.startswith("/") and "\\" not in name
                     and not {".", "..", ""}.intersection(name.rstrip("/").split("/")))
            _require(not stat.S_ISLNK(item.external_attr >> 16))
            _require(item.compress_type in {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED}
                     and not item.flag_bits & (1 | 32 | 64))
            if item.is_dir():
                _require(item.file_size == 0 and re.fullmatch(r"[a-zA-Z0-9_/]+", name))
                _part_bytes(data, item, boundary)
                continue
            _require(name in _GENERAL or _PARTS[kind].fullmatch(name), _ACTIVE)
            total += item.file_size
            _require(0 < item.file_size <= 2 * 1024 * 1024 and total <= 8 * 1024 * 1024
                     and item.file_size <= 150 * max(1, item.compress_size), _LIMIT)
            raw = _part_bytes(data, item, boundary)
            if name == "docProps/thumbnail.jpeg":
                # Opaque template thumbnail. Never decode or return its pixels.
                _require(len(raw) <= 128 * 1024 and raw.startswith(b"\xff\xd8\xff\xe0")
                         and raw[6:11] == b"JFIF\0" and raw.rstrip(b"\0").endswith(b"\xff\xd9"))
                parts[name] = ET.Element("ignored-thumbnail")
            else:
                parts[name] = _xml(raw)
    if any(path.startswith("customXml/") for path in parts):
        # Some default DOCX templates include an empty bibliography. Reject
        # arbitrary custom data, embedded references and populated source lists.
        bibliography = "http://schemas.openxmlformats.org/officeDocument/2006/bibliography"
        custom = "{http://schemas.openxmlformats.org/officeDocument/2006/customXml}"
        sources = parts["customXml/item1.xml"]
        props = parts["customXml/itemProps1.xml"]
        _require(sources.tag == "{" + bibliography + "}Sources" and len(sources) == 0
                 and not (sources.text or "").strip() and props.tag == custom + "datastoreItem"
                 and [child.tag for child in props.iter()] ==
                 [custom + "datastoreItem", custom + "schemaRefs", custom + "schemaRef"]
                 and props[0][0].get(custom + "uri") == bibliography
                 and "customXml/_rels/item1.xml.rels" in parts, _ACTIVE)
    return parts


def _relationships(parts: dict[str, ET.Element], path: str) -> dict[str, tuple[str, str]]:
    root = parts[path]
    _require(root.tag == _PKG + "Relationships")
    prefix = "" if path == "_rels/.rels" else path.split("/", 1)[0] + "/"
    targets = {}
    for rel in root:
        rid = rel.get("Id")
        target = rel.get("Target", "")
        relation = rel.get("Type", "")
        _require(rel.tag == _PKG + "Relationship" and rid and rid not in targets)
        _require(relation in _EXTRA_RELATIONS
                 or (relation.startswith(_OFFICE + "/") and relation[len(_OFFICE) + 1:] in _RELATIONS),
                 _ACTIVE)
        _require(rel.get("TargetMode", "Internal") == "Internal" and not target.startswith("//"), _ACTIVE)
        if (path == "word/_rels/document.xml.rels" and relation == _OFFICE + "/customXml"
                and target == "../customXml/item1.xml"):
            full = "customXml/item1.xml"  # exact package member, never a filesystem path
        else:
            full = target[1:] if target.startswith("/") else prefix + target
        _require(full in parts and not full.endswith(".rels"), _ACTIVE)
        targets[rid] = (relation.rsplit("/", 1)[-1], full)
    return targets


def _office(kind: str, data: bytes) -> dict:
    parts = _office_parts(kind, data)
    main, subtype = (("xl/workbook.xml", "spreadsheetml.sheet") if kind == "xlsx"
                     else ("word/document.xml", "wordprocessingml.document"))
    mime = "application/vnd.openxmlformats-officedocument." + subtype + ".main+xml"
    types = parts["[Content_Types].xml"]
    _require(types.tag == _TYPES + "Types" and main in parts)
    assigned = {}
    for node in types:
        value = node.get("ContentType", "")
        if value == "image/jpeg" and kind == "docx":
            _require(node.tag == _TYPES + "Default" and node.get("Extension") == "jpeg")
            continue
        _require(value.startswith(("application/vnd.openxmlformats-", "application/vnd.ms-word.styles",
                                   "application/xml")) and not re.search(r"macro|vba|activex", value, re.I),
                 _ACTIVE)
        if node.tag == _TYPES + "Override":
            key = node.get("PartName")
            _require(key and key not in assigned)
            assigned[key] = value
        else:
            _require(node.tag == _TYPES + "Default")
    _require(assigned.get("/" + main) == mime)
    links = {path: _relationships(parts, path) for path in parts if path.endswith(".rels")}
    roots = [target for rel, target in links["_rels/.rels"].values() if rel == "officeDocument"]
    _require(roots == [main])
    if kind == "xlsx":
        return _xlsx(parts, links["xl/_rels/workbook.xml.rels"])
    document = parts[main]
    body = document.find(_W + "body")
    _require(document.tag == _W + "document" and body is not None)
    lines = []
    for para in body.iter(_W + "p"):
        pieces = []
        for child in para.iter():
            if child.tag == _W + "t":
                pieces.append(child.text or "")
            elif child.tag in {_W + "tab", _W + "br", _W + "cr"}:
                pieces.append(" ")
        lines.append("".join(pieces))
    text = "\n".join(lines)
    _require(text.strip() and len(text.encode("utf-8")) <= _MAX_TEXT_BYTES, _LIMIT)
    return _preview("docx", _plain(text), {"paragraphs": len(lines)},
                    ["Main body text only. Layout and formatting are not reproduced."])


def _cell_text(node: ET.Element) -> str:
    return "".join(t.text or "" for t in node.iter(_X + "t"))


def _sheet_rows(sheet: ET.Element, shared: list[str]):
    rows = sheet.findall(_X + "sheetData")
    _require(sheet.tag == _X + "worksheet" and len(rows) == 1)
    width = 0
    for number, row in enumerate(rows[0], 1):
        _require(row.tag == _X + "row" and row.get("r") == str(number),
                 "Worksheet row numbers must start at 1 and be consecutive.")
        values: list[str] = []
        for cell in row:
            match = re.fullmatch(r"([A-Z]{1,2})([1-9][0-9]{0,5})", cell.get("r", ""))
            _require(cell.tag == _X + "c" and match and int(match[2]) == number)
            column = 0
            for letter in match[1]:
                column = column * 26 + ord(letter) - 64
            _require(len(values) < column <= _MAX_COLUMNS, _LIMIT)
            values.extend([""] * (column - len(values) - 1))
            kind = cell.get("t", "n")
            _require(kind in {"inlineStr", "s", "n", "d", "b"}, "Unsupported cell type.")
            tag = _X + ("is" if kind == "inlineStr" else "v")
            _require(len(cell) <= 1 and (not len(cell) or cell[0].tag == tag))
            value = _cell_text(cell) if kind == "inlineStr" else cell.findtext(tag, "")
            if kind == "s":
                _require(re.fullmatch(r"[0-9]{1,6}", value) and int(value) < len(shared))
                value = shared[int(value)]
            elif kind == "b":
                _require(value in {"0", "1"})
                value = "TRUE" if value == "1" else "FALSE"
            elif kind == "n" and value:
                _require(re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?", value))
            values.append(value)
        if number == 1:
            width = len(values)
        values.extend([""] * (width - len(values)))
        yield values


def _xlsx(parts: dict[str, ET.Element], links: dict[str, tuple[str, str]]) -> dict:
    workbook = parts["xl/workbook.xml"]
    sheets = list(workbook.iter(_X + "sheet"))
    _require(workbook.tag == _X + "workbook" and len(sheets) == 1
             and sheets[0].get("state", "visible") == "visible"
             and sum(key.startswith("xl/worksheets/") for key in parts) == 1,
             "Only one visible worksheet is supported.")
    sheet = sheets[0]
    sheet_name = _plain(sheet.get("name", ""))
    _require(1 <= len(sheet_name) <= 31)
    relation, target = links[sheet.get("{" + _OFFICE + "}id")]
    _require(relation == "worksheet" and target.startswith("xl/worksheets/"))
    shared = []
    if "xl/sharedStrings.xml" in parts:
        root = parts["xl/sharedStrings.xml"]
        _require(("sharedStrings", "xl/sharedStrings.xml") in links.values() and root.tag == _X + "sst")
        shared = [_cell_text(item) for item in root.findall(_X + "si")]
    result = _table("xlsx", _sheet_rows(parts[target], shared), sheet=sheet_name)
    result["warnings"].append("Stored cell values only. Formatting and date styles are not applied.")
    return result


# PDF preview is intentionally narrower than a PDF renderer. Follow only a
# classic cross-reference table, a flat page tree and direct text streams.
_PDF_ACTIVE = re.compile(
    rb"/(?:JS|JavaScript|OpenAction|AA|A|Launch|RichMedia|URI|EmbeddedFiles?|Filespec|AcroForm|XFA|"
    rb"SubmitForm|ImportData|GoToR|GoToE|Sound|Movie|ObjStm|Encrypt|Action|Annots|XRefStm|Prev|"
    rb"EF|F|FFilter|DecodeParms|Names|Collection|Metadata|XObject|FontFile\d*|Pattern|Shading)\b", re.I)
_SPACE = b" \t\r\n\f"


def _pdf_passive(item: bytes) -> None:
    _require(item.startswith(b"<<") and item.endswith(b">>") and len(item) <= 128 * 1024)
    _require(b"#" not in item and b"\0" not in item and not _PDF_ACTIVE.search(item), _ACTIVE)
    _require(not re.search(rb"\b(?:obj|endobj|stream|endstream|xref|trailer)\b", item))


def _pdf_ref(item: bytes, key: bytes) -> int:
    matches = re.findall(rb"/" + key + rb"\s+([0-9]{1,5})\s+0\s+R\b", item)
    _require(len(matches) == 1)
    return int(matches[0])


def _pdf_offsets(data: bytes) -> tuple[list[tuple[int, int]], int]:
    _require(re.match(rb"%PDF-1\.[0-7][\r\n]", data))
    final = re.search(rb"startxref\s+([0-9]{1,9})\s+%%EOF[ \t\r\n]*\Z", data[-1024:])
    _require(final)
    offset = int(final[1])
    tail = len(data) - len(final[0])
    _require(0 < tail - offset <= 128 * 1024)
    table, sep, trailer = data[offset:tail].partition(b"trailer")
    _require(sep and table.startswith(b"xref"))
    _pdf_passive(trailer.strip())
    root = _pdf_ref(trailer, b"Root")
    lines = table.strip().splitlines()
    _require(len(lines) >= 4 and lines[0].strip() == b"xref" and lines[2].split()[-1] == b"f")
    count = len(lines) - 2
    _require(count <= 512 and lines[1].split() == [b"0", str(count).encode("ascii")], _LIMIT)
    offsets = []
    for number, line in enumerate(lines[3:], 1):
        _require(re.fullmatch(rb"[0-9]{10}\s+00000\s+n\s*", line))
        start = int(line[:10])
        _require(0 < start < offset)
        offsets.append((start, number))
    offsets.sort()
    _require(offsets[0][0] <= 1024 and all(line.startswith(b"%")
                                           for line in data[:offsets[0][0]].strip().splitlines()))
    return [*offsets, (offset, 0)], root


def _pdf_objects(data: bytes) -> tuple[dict[int, bytes], dict[int, bytes], int]:
    offsets, root = _pdf_offsets(data)
    dictionaries: dict[int, bytes] = {}
    streams: dict[int, bytes] = {}
    remaining = 8 * 1024 * 1024
    for (start, number), (end, _) in zip(offsets, offsets[1:]):
        item = data[start:end].rstrip(_SPACE)
        header = re.match(str(number).encode("ascii") + rb"\s+0\s+obj\b", item)
        _require(header and item.endswith(b"endobj"))
        obj = item[header.end():-6].strip(_SPACE)
        stream = re.search(rb"\bstream\r?\n", obj)
        props = obj[:stream.start()].rstrip(_SPACE) if stream else obj
        _pdf_passive(props)
        dictionaries[number] = props
        if not stream:
            continue
        lengths = re.findall(rb"/Length\s+([0-9]{1,8})\b", props)
        _require(len(lengths) == 1 and not re.search(rb"/Length\s+\d+\s+\d+\s+R", props))
        finish = stream.end() + int(lengths[0])
        _require(obj[finish:].strip(_SPACE) == b"endstream")
        raw = obj[stream.end():finish]
        if b"/Filter" in props:
            filters = re.findall(rb"/Filter\s*(\[[^\]]{1,80}\]|/[A-Za-z0-9]+)", props)
            _require(len(filters) == 1)
            names = filters[0].strip(b"[]").split()
            if names and names[0] == b"/ASCII85Decode":
                _require(len(raw) <= 1024 * 1024, _LIMIT)
                raw = base64.a85decode(raw.strip(), adobe=True)
                names.pop(0)
            _require(names == [b"/FlateDecode"])
            raw = _inflate(raw, remaining)
        remaining -= len(raw)
        _require(remaining >= 0, _LIMIT)
        _require(not _PDF_ACTIVE.search(raw), _ACTIVE)
        streams[number] = raw
    return dictionaries, streams, root


def _pdf_lines(source: bytes) -> list[str]:
    """Extract basic ASCII literal Tj strings only. Never run a PDF interpreter."""
    result = []
    pos = 0
    while pos < len(source):
        start = source.find(b"(", pos)
        if start < 0:
            break
        depth = 1
        pos = start + 1
        line = bytearray()
        while depth and pos < len(source):
            char = source[pos]
            pos += 1
            if char == 92:
                _require(pos < len(source))
                char = source[pos]
                pos += 1
                if 48 <= char <= 55:
                    digits = bytes([char])
                    while pos < len(source) and len(digits) < 3 and 48 <= source[pos] <= 55:
                        digits += bytes([source[pos]])
                        pos += 1
                    char = int(digits, 8)
                    _require(char < 256)
                elif char in b"nrtbf":
                    char = 32
                elif char in b"\n\r":
                    continue
            elif char == 40:
                depth += 1
            elif char == 41:
                depth -= 1
            if depth:
                line.append(char)
                _require(len(line) <= 8192 and depth <= 16, _LIMIT)
        _require(depth == 0)
        if re.match(rb"\s*Tj\b", source[pos:pos + 64]) and line:
            result.append(line.decode("ascii"))
            _require(len(result) <= 4096, _LIMIT)
    return result


def _pdf(data: bytes) -> dict:
    objects, streams, root = _pdf_objects(data)
    _require(re.search(rb"/Type\s*/Catalog\b", objects[root]))
    parent = _pdf_ref(objects[root], b"Pages")
    tree = objects[parent]
    _require(re.search(rb"/Type\s*/Pages\b", tree))
    kids = re.search(rb"/Kids\s*\[([^\]]{1,4096})\]", tree)
    count = re.search(rb"/Count\s+([0-9]{1,3})\b", tree)
    _require(kids and count)
    pages = [int(n) for n in re.findall(rb"([0-9]{1,5})\s+0\s+R\b", kids[1])]
    _require(0 < len(pages) == len(set(pages)) == int(count[1]) <= 100, _LIMIT)
    visited = set()
    lines = []
    for page in pages:
        properties = objects[page]
        _require(re.search(rb"/Type\s*/Page\b", properties) and _pdf_ref(properties, b"Parent") == parent)
        content = _pdf_ref(properties, b"Contents")
        _require(content not in visited)
        visited.add(content)
        lines.append("\n".join(_pdf_lines(streams[content])))
    _require(visited == streams.keys())
    text = "\n\n".join(lines)
    _require(text.strip(), "No supported plain PDF text found. Scans and complex layouts are unsupported.")
    _require(len(text) <= _MAX_TEXT_BYTES, _LIMIT)
    return _preview("pdf", _plain(text), {"pages": len(pages)},
                    ["Partial ASCII text preview only. Verify page layout and source before citing."])


def _worker(kind: str) -> None:
    # -I excludes the project and all user site directories from sys.path.
    # Load the adjacent trusted worker policy before handling any input bytes.
    sys.path.append(os.path.dirname(os.path.abspath(__file__)))
    from isolation import lockdown

    for codec in ("utf-8-sig", "cp437", "ascii", "latin1"):
        codecs.lookup(codec)
    lockdown()
    try:
        data = sys.stdin.buffer.read(MAX_BYTES + 1)
        _require(0 < len(data) <= MAX_BYTES, _LIMIT)
        if kind in {"docx", "xlsx"}:
            result = _office(kind, data)
        else:
            result = {"csv": _csv, "png": _png, "pdf": _pdf}[kind](data)
    except DocumentError as error:
        result = {"error": str(error)}
    except (ValueError, OverflowError, IndexError, KeyError, TypeError, ET.ParseError, csv.Error,
            struct.error, zlib.error, zipfile.BadZipFile, NotImplementedError, EOFError):
        result = {"error": _INVALID}
    sys.stdout.buffer.write(json.dumps(result, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in _KINDS:
        raise SystemExit(2)
    _worker(sys.argv[1])
