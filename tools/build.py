"""Build releases using explicit source lists, fixed metadata and a reviewed, pinned runtime."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
from pathlib import Path
import os
import subprocess
import sys
import tarfile
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_backend import ROOT, VERSION, application, archive, build_wheel, read

RUNTIME = "python-3.14.11-embed-amd64.zip"
PYTHON_SHA = "52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964"
UPSTREAM_SBOM = "7183fc1df472e219e802993ea8d0bd71349e9abda58e4af4cee200f8d4c5b40a"
COMMON = ("launch.py", "docs/SAMPLE-REVIEW.md", "tools/check-summary.py", "tools/check-brief.py", "tools/check-lineage.py", "docs/LINEAGE.md", "docs/SUMMARY.md", "docs/REVIEW-WALKTHROUGH.md", "docs/CLAIM-TRANSFER.md", "docs/COLUMN.md", "docs/RECOVERY.md", "README.md", "README.zh-CN.md", "NOTICE", "LICENSE", "SBOM.json",
          "CHANGELOG.md", "docs/BUILD.md", "docs/LINUX.md", "docs/WINDOWS.md",
          "docs/UPDATES.md", "docs/PERFORMANCE.md", "docs/BRAND.md",
          "docs/images/setup-zh.png", "docs/images/setup-en.png",
          "docs/DIAGNOSTICS.md", "docs/ANALYSIS.md", "docs/FORMATS.md", "docs/BENCHMARK.md", "docs/UNITS.md",
          "docs/INTERCHANGE.md", "docs/VERIFICATION.md", "docs/images/brand.svg",
          "docs/images/review.png", "docs/images/review-en.png")
WIN_ZIP = f"Verid-{VERSION}-windows-x64.zip"
SETUP = f"Verid-Setup-{VERSION}-x64.exe"


def digest(b):
    return hashlib.sha256(b).hexdigest()


def json_bytes(obj):
    return (json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False)+"\n").encode()


def inventory(parts):
    meta = dict(product="Verid", version=VERSION, files={p: digest(b) for p, b in parts.items()})
    return dict(parts, **{"manifest.json": json_bytes(meta)})


def linux_archive(parts):
    stream = io.BytesIO()
    with gzip.GzipFile(fileobj=stream, mode="wb", filename="", mtime=0, compresslevel=9) as zipped:
        with tarfile.open(fileobj=zipped, mode="w|", format=tarfile.USTAR_FORMAT) as tar:
            for name, content in sorted(parts.items()):
                info = tarfile.TarInfo(f"verid-{VERSION}/"+name)
                info.mtime = 0
                info.size = len(content)
                info.mode = 0o644
                tar.addfile(info, io.BytesIO(content))
    return stream.getvalue()


def windows_runtime():
    base = ROOT/".work"/"vendor"
    original = (base/RUNTIME).read_bytes()
    spdx = (base/(RUNTIME+".spdx.json")).read_bytes()
    if digest(original) != PYTHON_SHA or digest(spdx) != UPSTREAM_SBOM:
        raise ValueError("Unexpected CPython runtime or upstream SBOM")
    parts = {"runtime/python.spdx.json": spdx}
    with zipfile.ZipFile(io.BytesIO(original)) as z:
        for entry in z.infolist():
            if Path(entry.filename).name != entry.filename or entry.is_dir():
                raise ValueError("Unexpected runtime layout")
            parts["runtime/"+entry.filename] = z.read(entry)
    if "runtime/LICENSE.txt" not in parts:
        raise ValueError("CPython license file missing")
    return parts


def compile_windows(kind, target, payload=None):
    args = ["pwsh", "-NoLogo", "-NonInteractive", "-NoProfile", "-File",
            str(ROOT/"packaging/windows/compile.ps1"), "-Target", kind,
            "-Version", VERSION, "-Output", str(target)]
    if payload:
        args += ["-Payload", str(payload)]
    subprocess.run(args, check=True, cwd=ROOT)


def build_windows(destination, common):
    if os.name != "nt":
        raise RuntimeError("Use Windows to build the Windows package")
    work = ROOT/".work"/"windows"/"compiled"
    work.mkdir(parents=True, exist_ok=True)
    compile_windows("Launcher", work/"Verid.exe")
    contents = {**common, **windows_runtime(), "Verid.exe": (work/"Verid.exe").read_bytes()}
    bom = json.loads(contents["SBOM.json"])
    runtime = bom["components"][0]
    runtime["version"] = "3.14.11"
    runtime["hashes"] = [{"alg": "SHA-256", "content": PYTHON_SHA}]
    runtime["externalReferences"] = [
        {"type": "distribution", "url": "https://www.python.org/ftp/python/3.14.11/"+RUNTIME},
        {"type": "bom", "url": "https://www.python.org/ftp/python/3.14.11/"+RUNTIME+".spdx.json"}]
    contents["SBOM.json"] = json_bytes(bom)
    payload = destination/WIN_ZIP
    payload.write_bytes(archive(inventory(contents), compress=True))
    compile_windows("Setup", destination/SETUP, payload)
    return [WIN_ZIP, SETUP]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--windows", action="store_true", help="Also build the native x64 installer and runtime ZIP")
    parser.add_argument("--output", type=Path, default=ROOT/"dist")
    args = parser.parse_args()
    dest = args.output.resolve()
    if not (dest.is_relative_to(ROOT/".work") or dest.is_relative_to(ROOT/"dist")):
        raise SystemExit("Use a clean project-local .work or dist output directory")
    dest.mkdir(mode=0o700, parents=True, exist_ok=True)
    if any(dest.iterdir()):
        raise SystemExit("Use an empty directory for each build")
    common = application()
    common.update({name: read(name) for name in COMMON})
    wheel = build_wheel(dest)
    portable = f"verid-{VERSION}-portable.zip"
    linux = f"verid-{VERSION}-linux.tar.gz"
    installer = "packaging/linux/install.py"
    (dest/portable).write_bytes(archive(inventory(common)))
    (dest/linux).write_bytes(linux_archive(inventory({**common, installer: read(installer)})))
    names = [wheel, portable, linux]
    if args.windows:
        names.extend(build_windows(dest, common))
    sums = "".join(digest((dest/name).read_bytes())+"  "+name+"\n" for name in sorted(names))
    (dest/"SHA256SUMS").write_bytes(sums.encode())
    print(sums, end="")


if __name__ == "__main__":
    main()
