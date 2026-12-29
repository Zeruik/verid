"""Pack the two offline Verid project pages from trusted repository assets."""

from __future__ import annotations

import argparse
import csv
from html import escape
from html.parser import HTMLParser
import io
import json
from pathlib import Path
import runpy
import struct
from string import Template
import zipfile
import tomllib
import zlib


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PROJECT = "https://github.com/Zeruik/verid"
LOCALES = (("zh-CN", "index.html", "review.png"), ("en", "en.html", "review-en.png"))
VERSION = tomllib.loads((ROOT/"pyproject.toml").read_text("utf8"))["project"]["version"]


def checked(relative: str) -> Path:
    """Keep copied source files, generated files and directories in this tree."""
    path = ROOT / relative
    if path.resolve() != path or not path.is_relative_to(ROOT) or ".." in path.parts:
        raise ValueError(f"Unexpected path or link in {relative}")
    return path


def png_size(data: bytes) -> tuple[int, int]:
    """Read dimensions while rejecting extra screenshot annotations and trailing bytes."""
    if not data.startswith(b"\x89PNG\r\n\x1a\n") or data[12:16] != b"IHDR":
        raise ValueError("Expected a PNG screenshot")
    size = struct.unpack_from(">II", data, 16)
    offset = 8
    while offset + 12 <= len(data):
        length, tag = struct.unpack_from(">I4s", data, offset)
        end = offset + length + 12
        if end > len(data) or tag in {b"tEXt", b"zTXt", b"iTXt", b"eXIf"}:
            raise ValueError("Unexpected screenshot metadata or size")
        if zlib.crc32(data[offset + 4:end - 4]) != struct.unpack_from(">I", data, end - 4)[0]:
            raise ValueError("Screenshot CRC mismatch")
        if tag == b"IEND" and length == 0 and end == len(data):
            return size
        offset = end
    raise ValueError("Screenshot did not end cleanly")


def data_marks(csv_data: bytes) -> tuple[str, str]:
    """Connect each raw reading to its own group mean in the static SVG."""
    rows = list(csv.DictReader(io.StringIO(csv_data.decode("utf-8"))))
    if len(rows) != 12:
        raise ValueError("Review the website example before changing the fixture.")
    groups = (("control", (8, 9, 10, 10, 11, 12)), ("treatment", (10, 11, 12, 12, 13, 14)))
    marks, options = [], []
    for i, row in enumerate(rows):
        group, expected = groups[i // 6]
        value = expected[i % 6]
        sample = f"{group[0].upper()}{i % 6 + 1:02d}"
        if (row["group"], row["sample_id"], row["value"]) != (group, sample, str(value)):
            raise ValueError("The website and synthetic source differ")
        y, mid = 36 + (i % 6) * 26 + (i // 6) * 164, 101 + (i // 6) * 164
        marks.append(
            f'<g class="reading" data-sample="{sample}" data-value="{value}" data-group="{group}">'
            f'<text class="sample" x="2" y="{y + 5}">{sample}</text>'
            f'<text class="raw" text-anchor="end" x="74" y="{y + 6}">{value}</text>'
            f'<path d="M94 {y}C147 {y} 151 {mid} 211 {mid}"/>'
            f'<circle cx="94" cy="{y}" r="4"/></g>'
        )
        options.append(f'<option value="{sample}">{sample} · {value}</option>')
    return "\n            ".join(marks), "\n                ".join(options)


def commands(strings: dict, wheel: bool) -> str:
    entries = []
    filename = f"verid_evidence-{VERSION}-py3-none-any.whl"
    for platform, label, command, python in (
        ("win", "Windows", "py -3.12", r".\.venv\Scripts\python.exe"),
        ("linux", "Linux", "python3", ".venv/bin/python"),
    ):
        if wheel:
            lines = (f"{command} -m venv .venv",
                     f"{python} -m pip install --no-index --no-deps {filename}",
                     f"{python} -I -m verid serve")
        else:
            flags = " -X utf8" if platform == "win" else ""
            lines = (f"{command} -I -B{flags} launch.py serve",)
        lines = "\n".join(lines)
        entries.append(
            f'<div class="command" data-system="{platform}">'
            f'<span class="platform-label">{label}</span>'
            f'<pre><code>{escape(lines)}</code></pre>'
            f'<button type="button" class="copy" hidden data-done="{strings["copied"]}" '
            f'data-select="{strings["selected"]}">{strings["copy"]}</button></div>'
        )
    return "\n            ".join(entries)


class Audit(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()
        self.targets = set()
        self.files = set()

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if "id" in values:
            if values["id"] in self.ids:
                raise ValueError("Duplicate ID")
            self.ids.add(values["id"])
        for key, value in attrs:
            if key.startswith("on") or key in ("srcset", "style"):
                raise ValueError(f"Unexpected active attribute {key}")
            if key not in ("src", "href"):
                continue
            if value.startswith("#"):
                self.targets.add(value[1:])
            elif tag == "a" and value in (PROJECT, PROJECT + "/releases", "mailto:zeruik@qq.com"):
                continue
            else:
                self.files.add(value)


def pages() -> dict[str, bytes]:
    if runpy.run_path(str(checked("verid/__init__.py")))["__version__"] != VERSION:
        raise ValueError("Update the project pages for this Verid release")
    documents = runpy.run_path(str(checked("verid/fixtures.py")))["sample_documents"]()
    data = documents["observations.csv"]
    readings, options = data_marks(data)
    template = Template(checked("site/index.in.html").read_text(encoding="utf-8"))
    copy = json.loads(checked("site/text.json").read_text(encoding="utf-8"))
    sample_links = []
    out = {}
    for name in ("observations.csv", "observations.xlsx", "report.docx", "figure.png", "protocol.pdf"):
        out["assets/" + name] = documents[name]
        if name.endswith((".png", ".pdf")):
            attribute, icon = "", "M6 18L18 6M7 6H18V17"
        else:
            attribute, icon = f' download="{name}"', "M12 3V15M7 10L12 15 17 10M4 15V20H20V15"
        sample_links.append(
            f'<li><a href="assets/{name}"{attribute}>{name}'
            '<svg class="glyph" aria-hidden="true" viewBox="0 0 24 24">'
            f'<path d="{icon}"/></svg></a></li>'
        )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for path, content in out.items():
            entry = zipfile.ZipInfo(Path(path).name, date_time=(2000, 1, 1, 0, 0, 0))
            entry.create_system = 0
            archive.writestr(entry, content)
    out["assets/verid-synthetic.zip"] = buffer.getvalue()
    source_links = "\n          ".join(sample_links)
    for file in ("mark-dark.svg", "favicon.ico"):
        out["assets/" + file] = checked("verid/static/brand/" + file).read_bytes()
    for file in ("style.css", "site.js"):
        out[file] = checked("site/" + file).read_bytes()
    dependencies = set()
    for i, (lang, name, image) in enumerate(LOCALES):
        other_lang, alternate, _ = LOCALES[1 - i]
        screenshot = "assets/" + image
        out[screenshot] = checked("docs/images/" + image).read_bytes()
        width, height = png_size(out[screenshot])
        strings = {k: escape(pair[i]) for k, pair in copy.items()}
        page = template.substitute(
            **strings, project=PROJECT, version=VERSION, lang=lang, source_links=source_links,
            alternate=alternate, other_lang=other_lang, screenshot=screenshot,
            width=width, height=height, readings=readings, options=options,
            direct_commands=commands(strings, False), wheel_commands=commands(strings, True),
        )
        audit = Audit()
        audit.feed(page)
        audit.close()
        if audit.targets - audit.ids:
            raise ValueError(f"Broken anchors on {name}")
        dependencies.update(audit.files)
        out[name] = page.encode("utf-8")
    if dependencies != set(out):
        raise ValueError(f"Unresolved or unused resources: {dependencies.symmetric_difference(out)}")
    return out


def build(dist: bool, check: bool):
    destination = "dist/site" if dist else ".work/site/public"
    base = checked(destination)
    output = pages()
    if base.exists():
        extras = [p for p in base.rglob("*") if p.relative_to(base).as_posix() not in {*output, "assets"}]
        if extras:
            raise ValueError("Unexpected files in the output folder. Choose a clean build directory.")
    for name, body in output.items():
        target = checked(destination + "/" + name)
        if target.exists() and (not target.is_file() or target.stat().st_nlink != 1):
            raise ValueError("Unsafe build target " + name)
        if not check:
            target.parent.mkdir(exist_ok=True, parents=True)
            target.write_bytes(body)
        if not target.is_file() or target.read_bytes() != body:
            raise SystemExit("Missing or outdated page asset " + name)
    print(f"Verified Verid {VERSION} · two pages · {len(output)} files · {destination}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist", action="store_true", help="Use dist/site instead of the private preview folder")
    parser.add_argument("--check", action="store_true", help="Compare with an existing build without writing")
    args = parser.parse_args()
    build(args.dist, args.check)
