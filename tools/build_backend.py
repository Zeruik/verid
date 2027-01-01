"""Self-contained PEP 517 wheel backend using the standard library."""
from __future__ import annotations

import base64
import hashlib
import json
import io
from pathlib import Path
import tomllib
import zipfile

ROOT = Path(__file__).resolve().parents[1]
VERSION = tomllib.loads((ROOT/"pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
PACKAGE = "verid_evidence-" + VERSION
DIST = PACKAGE + ".dist-info/"
WHEEL = PACKAGE + "-py3-none-any.whl"
MODULES = (
    "__init__", "__main__", "sample_plot", "sample_review", "review_map", "submission", "source_review", "source_audit", "analysis", "bundle", "calculation", "column", "fixtures", "formats", "history", "impact", "integrity", "ledger", "measurement", "previews",
    "recovery", "report", "review", "server", "service", "standards", "stat_records", "lineage_reader", "transfer", "units", "updates", "worker", "isolation/__init__"
)
STATIC = ("app.js", "dialogs.js", "index.html", "panels.js", "style.css", "ui.js", "workbench.js")
BRAND = ["favicon.ico", "mark.svg", "mark-dark.svg"] + [
    f"{style}-{px}.png" for style in ("mark", "mark-dark", "icon") for px in (16, 32, 64, 256)
]


def read(name: str):
    file = ROOT / name
    if file.is_symlink() or not file.resolve().is_relative_to(ROOT) or not file.is_file():
        raise ValueError("Unsafe or missing package file " + name)
    raw = file.read_bytes()
    if file.suffix not in (".ico", ".png"):
        raw = raw.replace(b"\r\n", b"\n")
    return raw


def check_versions():
    for name in ("README.md", "README.zh-CN.md"):
        titles = [line for line in read(name).decode().splitlines() if line.startswith("# ")]
        if titles != [f"# Verid {VERSION}"]:
            raise ValueError("Version mismatch in " + name)
    if (read("NOTICE").decode().splitlines()[0] != f"Verid {VERSION}"
            or json.loads(read("SBOM.json"))["metadata"]["component"]["version"] != VERSION
            or f'VERSION = "{VERSION}"' not in read("packaging/linux/install.py").decode().splitlines()
            or not read("CHANGELOG.md").decode().splitlines()[2].startswith(f"## {VERSION} · ")):
        raise ValueError("Release metadata differs from pyproject.toml")


def application():
    check_versions()
    parts = {f"verid/{m}.py": read(f"verid/{m}.py") for m in MODULES}
    for name in [*STATIC, *("brand/"+b for b in BRAND)]:
        parts["verid/static/"+name] = read("verid/static/"+name)
    if f'__version__ = "{VERSION}"'.encode() not in parts["verid/__init__.py"]:
        raise ValueError("Version mismatch")
    return parts


def archive(parts: dict, *, compress=False):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        for name, content in sorted(parts.items(), key=lambda kv: (kv[0].endswith(".dist-info/RECORD"), kv[0])):
            item = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            z.writestr(item, content, compress_type=zipfile.ZIP_DEFLATED if compress else zipfile.ZIP_STORED,
                       compresslevel=9 if compress else None)
    return buffer.getvalue()


def build_wheel(wheel_directory, config_settings=None, metadata_directory=None):
    parts = application()
    parts[DIST+"METADATA"] = (
        "Metadata-Version: 2.4\nName: verid-evidence\nVersion: " + VERSION +
        "\nSummary: Offline reproducible research evidence review\n"
        "Author-email: TechABJ <zeruik@qq.com>\nRequires-Python: >=3.11\n"
        "License-Expression: MIT\nLicense-File: LICENSE\nDescription-Content-Type: text/markdown\n\n"
        "Run verid serve to review the built-in synthetic study locally.\n"
    ).encode()
    parts[DIST+"WHEEL"] = b"Wheel-Version: 1.0\nGenerator: Verid\nRoot-Is-Purelib: true\nTag: py3-none-any\n"
    parts[DIST+"entry_points.txt"] = b"[console_scripts]\nverid = verid.__main__:main\n"
    parts[DIST+"licenses/LICENSE"] = read("LICENSE")
    parts[DIST+"NOTICE"] = read("NOTICE")
    parts[DIST+"SBOM.json"] = read("SBOM.json")
    rows = []
    for name, data in sorted(parts.items()):
        digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode().rstrip("=")
        rows.append(f"{name},sha256={digest},{len(data)}\n")
    rows.append(DIST+"RECORD,,\n")
    parts[DIST+"RECORD"] = "".join(rows).encode()
    target = Path(wheel_directory)/WHEEL
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(archive(parts))
    return WHEEL
