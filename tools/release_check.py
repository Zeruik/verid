"""Local preflight for trusted checkouts. Only --finalize writes the release manifest. No network and no package execution."""
from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import re
import runpy
import stat
import subprocess
import sys
import tarfile
import zipfile

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT)]

import build
import build_backend as backend
from interop_check import inspect_archive
from verid.fixtures import sample_documents

VERSION = backend.VERSION
PUBLIC = "TechABJ"
EMAIL = "zeruik@qq.com"
LIMIT = 96 << 20
SOURCE = re.compile(
    r"(?:\.gitignore|\.gitattributes|\.github/workflows/ci\.yml|LICENSE|NOTICE|CHANGELOG\.md|"
    r"README(?:\.zh-CN)?\.md|SBOM\.json|launch\.py|pyproject\.toml|docs/[A-Z-]+\.md|"
    r"docs/images/(?:brand\.svg|(?:review(?:-en|-dark)?|setup-(?:en|zh)|graph|run|narrow|compare-revisions)\.png)|"
    r"packaging/linux/install\.py|packaging/windows/(?:[A-Za-z]+\.cs|compile\.ps1|app\.manifest)|"
    r"site/(?:README\.md|build\.py|index\.in\.html|site\.js|style\.css|text\.json)|"
    r"tests/(?:__init__|test_[a-z_]+)\.py|tools/[a-z_-]+\.(?:py|mjs))"
)
RULES = {
    "local path": re.compile(r"(?i)(?:[a-z]:[\\/]+(?:users|documents and settings)[\\/]|"
                             r"(?:^|[\s\"'])/(?:home|Users)/[^/\s]+/|[a-z]:[\\/]+[^/\\\n]*labproof)"),
    "credential": re.compile(r"(?i)(?:gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[\w]{20,}|"
                             r"sk-(?:proj-)?[\w-]{24,}|AKIA[A-Z0-9]{16}|"
                             r"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----|"
                             r"https?://[^/\s:@]+:[^/\s@]+@|Bearer\s+[\w.-]{20,}|"
                             r"127\.0\.0\.1:[0-9]+/#[A-Za-z0-9_-]{32,})"),
    "identity": re.compile("(?i)" + "|".join(("zero" + "to" + "hand", r"\bZ" + r"TH\b",
                                              chr(0x80e1) + chr(0x946b)))),
}
MAIL = re.compile(r"[\w.+-]+@[\w-]+\.[a-zA-Z]{2,}\b", re.ASCII)


def require(ok, message):
    if not ok:
        raise SystemExit("FAIL · " + message)


def git(*args, data=None):
    process = subprocess.run(["git", *args], cwd=ROOT, input=data, capture_output=True,
                             env={**os.environ, "GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0"})
    require(process.returncode == 0, "Git check failed: " + args[0])
    return process.stdout


def safe(path):
    require(path.is_relative_to(ROOT), "outside project")
    for part in [path, *path.parents]:
        if part == ROOT:
            break
        info = part.lstat()
        require(not stat.S_ISLNK(info.st_mode) and not getattr(info, "st_file_attributes", 0) & 1024,
                "link or reparse point")
    require(path.resolve().is_relative_to(ROOT), "outside project")
    return path


def read(path):
    p = safe(path)
    require(p.is_file() and p.stat().st_nlink == 1 and p.stat().st_size <= LIMIT, "unsafe release file")
    return p.read_bytes()


def scan(label, raw, *, binary=False):
    if binary:
        for value in (str(ROOT), "C:" + "\\" + "Users" + "\\"):
            for enc in ("utf-8", "utf-16le"):
                require(value.lower().encode(enc) not in raw.lower(), "local metadata in " + label)
        value = raw.replace(b"\x00", b"").decode("utf-8", "ignore")
    else:
        value = raw.decode("utf-8")
        require("\x00" not in value, "binary content in " + label)
    for category, pattern in RULES.items():
        require(not pattern.search(value), category + " in " + label)
    allowed = {EMAIL}
    if label == "tests/test_service.py":
        allowed.add("test@" + "example.org")
    if label == "tests/test_updates.py":
        allowed.add("github.com@" + "other.invalid")
    require(all(m.group() in allowed for m in MAIL.finditer(value)), "unapproved email in " + label)


def checkout(working):
    require(Path(git("rev-parse", "--show-toplevel").decode().strip()).resolve() == ROOT, "unexpected repository")
    for role in ("AUTHOR", "COMMITTER"):
        ident = git("var", "GIT_" + role + "_IDENT").decode()
        require(ident.startswith(f"{PUBLIC} <{EMAIL}> "), "unexpected " + role.lower())
    names = set(git("ls-files", "--cached", "-z").decode().split("\0")[:-1])
    if working:
        names.update(git("ls-files", "--others", "--exclude-standard", "-z").decode().split("\0")[:-1])
    else:
        modes = git("ls-files", "--stage", "-z").split(b"\0")[:-1]
        require(len(modes) == len(names) and all(x.startswith((b"100644 ", b"100755 ")) for x in modes),
                "index contains non-files or conflicts")
    app = set(backend.application())
    required = app | set(build.COMMON) | {"tools/release_check.py", "pyproject.toml", "packaging/linux/install.py"}
    require(required <= names, "missing release source or empty index")
    for name in sorted(names):
        require(name in app or SOURCE.fullmatch(name), "unexpected file in release sources")
        scan("source path", name.encode())
        raw = read(ROOT/name)
        binary = name.endswith((".png", ".ico"))
        scan(name, raw, binary=binary)
        if name in ("README.md", "README.zh-CN.md", "LICENSE", "NOTICE", "pyproject.toml"):
            require(PUBLIC.encode() in raw and EMAIL.encode() in raw, "missing identity in " + name)
        if not working:
            mode = next(row for row in modes if row.split(b"\t", 1)[1] == name.encode())
            expected = mode.split()[1].decode()
            clean = raw if binary else raw.replace(b"\r\n", b"\n")
            h = hashlib.new("sha1" if len(expected) == 40 else "sha256")
            h.update(f"blob {len(clean)}\0".encode() + clean)
            require(h.hexdigest() == expected, "index differs from scanned file " + name)
    print("PASS", len(names), "working files" if working else "index files", "and current Git identity")


def unzip(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        entries = z.infolist()
        require(len(entries) <= 500 and sum(i.file_size for i in entries) <= LIMIT, "ZIP bounds")
        require(len({i.filename.casefold() for i in entries}) == len(entries), "duplicate ZIP name")
        require(all(i.filename == i.orig_filename and not stat.S_ISLNK(i.external_attr >> 16)
                    and not i.is_dir() and not i.comment for i in entries) and not z.comment, "ZIP metadata")
        return {i.filename: z.read(i) for i in entries}


def wheel(raw, app):
    contents = unzip(raw)
    d = backend.DIST
    for name, data in app.items():
        require(contents.pop(name) == data, "wheel source mismatch")
    for name in ("NOTICE", "SBOM.json", "LICENSE"):
        path = d + ("licenses/" if name == "LICENSE" else "") + name
        require(contents.pop(path) == backend.read(name), "wheel license or inventory")
    require(set(contents) == {d+k for k in ("METADATA", "WHEEL", "entry_points.txt", "RECORD")}, "wheel files")
    for name, data in contents.items():
        scan(name, data)
    require(f"Version: {VERSION}\n".encode() in contents[d+"METADATA"], "wheel version")
    require(f"{PUBLIC} <{EMAIL}>".encode() in contents[d+"METADATA"], "wheel identity")
    rows = []
    files = unzip(raw)
    require(backend.archive(files) == raw, "noncanonical wheel")
    for name, data in sorted(files.items()):
        if name != d+"RECORD":
            digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode().rstrip("=")
            rows.append(f"{name},sha256={digest},{len(data)}\n")
    require(contents[d+"RECORD"] == ("".join(rows)+d+"RECORD,,\n").encode(), "wheel RECORD")


def windows(payload, setup, common):
    contents = unzip(payload)
    for path in (build.RUNTIME, build.RUNTIME+".spdx.json"):
        safe(ROOT/".work"/"vendor"/path)
    runtime = build.windows_runtime()
    exe = contents["Verid.exe"]
    scan("launcher", exe, binary=True)
    require(exe.startswith(b"MZ") and setup.startswith(b"MZ"), "Windows executable header")
    require(setup.count(payload) == 1, "installer payload")
    scan("installer", setup.replace(payload, b""), binary=True)
    bom = contents["SBOM.json"]
    scan("Windows SBOM", bom)
    require(json.loads(bom)["metadata"]["component"]["version"] == VERSION, "Windows application version")
    component = json.loads(bom)["components"][0]
    require(component["hashes"][0]["content"] == build.PYTHON_SHA, "runtime SBOM")
    expected = build.inventory({**common, **runtime, "Verid.exe": exe, "SBOM.json": bom})
    require(contents == expected, "Windows contents, source or runtime mismatch")
    require(backend.archive(contents, compress=True) == payload, "noncanonical Windows ZIP")
    print("PASS embedded ZIP,", len(runtime), "pinned runtime files including license and SPDX")


def study(raw):
    parts = unzip(raw)
    report = inspect_archive(raw)
    require(report["claims"] == 5 and report["runs"] == 1, "unexpected sample counts")
    state = json.loads(parts["evidence.json"])
    samples = sample_documents()
    require(len(state["files"]) == len(samples) and len(state["audit"]) == 14, "sample scope")
    for f in state["files"]:
        path = f"originals/{f['id']}.{f['kind']}"
        require(f["origin"] == "synthetic" and parts.pop(path) == samples.pop(f["name"]), "foreign material")
    require(not samples, "missing sample")
    for name, data in parts.items():
        scan("study member", data)


def checksums(files):
    return "".join(build.digest(files[n]) + "  " + n + "\n" for n in sorted(files)).encode("ascii")


def release(finalize=False):
    folder = safe(ROOT/"dist")
    names = {f.name for f in folder.iterdir()}
    package = f"verid-{VERSION}"
    sample = package+"-study.zip"
    portable = package+"-portable.zip"
    linux = package+"-linux.tar.gz"
    assets = {backend.WHEEL, build.WIN_ZIP, build.SETUP, portable, linux, sample, "benchmark.json"}
    require(names == assets | {"site", "SHA256SUMS"}, "unexpected or missing dist asset")
    files = {name: read(folder/name) for name in assets}
    sums = read(folder/"SHA256SUMS")
    built = {n: data for n, data in files.items() if n not in (sample, "benchmark.json")}
    require(sums == checksums(built if finalize else files), "SHA256SUMS")
    app = backend.application()
    common = {**app, **{n: backend.read(n) for n in build.COMMON}}
    require(files[portable] == backend.archive(build.inventory(common)), "portable sources")
    wheel(files[backend.WHEEL], app)
    windows(files[build.WIN_ZIP], files[build.SETUP], common)
    installer = "packaging/linux/install.py"
    expected = build.inventory({**common, installer: backend.read(installer)})
    require(files[linux] == build.linux_archive(expected), "noncanonical Linux tar")
    with tarfile.open(fileobj=io.BytesIO(files[linux]), mode="r:gz") as archive:
        for info in archive:
            require(info.isfile() and info.name.startswith(package+"/") and info.size <= LIMIT, "tar member")
            name = info.name[len(package)+1:]
            require(name in expected and archive.extractfile(info).read() == expected.pop(name), "Linux package")
        require(not expected, "incomplete Linux package")
    study(files[sample])
    scan("benchmark", files["benchmark.json"])
    bench = json.loads(files["benchmark.json"])
    require(bench["origin"] == "synthetic" and bench["version"] == VERSION
            and bench["benchmark_sha256"] == build.digest(backend.read("tools/benchmark.py"))
            and len(bench["cases"]) == 7 and len(bench["claims"]) == 41
            and len(bench["requirements"]) == 4, "benchmark provenance or scope")
    site = safe(folder/"site")
    pages = runpy.run_path(str(ROOT/"site/build.py"))["pages"]()
    actual = {}
    for base, dirs, children in os.walk(site):
        for directory in dirs:
            safe(Path(base)/directory)
        for child in children:
            path = Path(base)/child
            actual[path.relative_to(site).as_posix()] = read(path)
    require(actual == pages, "website differs from source")
    for name, data in pages.items():
        if name.endswith((".html", ".js", ".css", ".svg", ".csv")):
            scan("website", data)
    if finalize:
        require(all(read(folder/n) == data for n, data in files.items()), "asset changed during review")
        require(read(folder/"SHA256SUMS") == sums, "build manifest changed")
        tmp = folder/"SHA256SUMS.new"
        with tmp.open("xb") as stream:
            stream.write(checksums(files))
        tmp.replace(folder/"SHA256SUMS")
    print("PASS", len(assets), "assets, checksums and", len(pages), "website files")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--working", action="store_true", help="Preview allowed unstaged files before staging")
    parser.add_argument("--dist", action="store_true", help="Check all final local packages and website")
    parser.add_argument("--finalize", action="store_true", help="Validate build hashes before adding study and benchmark")
    args = parser.parse_args()
    if args.finalize and not args.dist:
        parser.error("--finalize requires --dist")
    try:
        checkout(args.working)
        if args.dist:
            release(args.finalize)
    except Exception as error:
        raise SystemExit("FAIL · invalid release inputs · " + type(error).__name__) from None
