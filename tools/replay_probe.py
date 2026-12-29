"""Windows-only controlled read denial and recovery on a private copy of the public sample."""
import ctypes
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
SETUP = "ed58e6e872beb044110c5c57301e66b5a1a83722840102169884934a004d3431"
STUDY = "e58d8d4fbbf9bd25e4335043d62d27204b76d6fb10b84a534757fc4fe1160883"


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def main():
    release = Path(sys.argv[1]).resolve()
    if sys.platform != "win32" or not release.is_relative_to(ROOT):
        raise ValueError("Windows and project-local release required")
    work = ROOT / ".work" / ("replay-" + uuid.uuid4().hex)
    if not work.resolve().is_relative_to(ROOT):
        raise ValueError("External work path")
    work.mkdir(parents=True)
    print(work.name, flush=True)
    setup = release / "Verid-Setup-0.1.11-x64.exe"
    raw = (release / "verid-0.1.11-study.zip").read_bytes()
    if digest(raw) != STUDY or digest(setup.read_bytes()) != SETUP:
        raise ValueError("Unexpected fixture")
    sample = work / "sample.zip"
    sample.write_bytes(raw)
    app = work / "program"
    options = dict(cwd=work, timeout=270, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    subprocess.run([setup, "--install", app, work / "workspace"], check=True, **options)

    def attempt(name):
        args = [app / "Verid.exe", "verify", sample, "--receipt", "--replay", "--expect-sha256", STUDY]
        result = subprocess.run(args, **options)
        record = {"trigger": name, "expected": STUDY, "exit": result.returncode}
        for key in ("stdout", "stderr"):
            data = getattr(result, key)
            record[key] = {"size": len(data), "sha256": digest(data)}
            (work / (name + "." + key)).write_bytes(data)
        (work / (name + ".json")).write_text(json.dumps(record), encoding="ascii")
        return result

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateFileW.restype = ctypes.c_void_p
    handle = kernel.CreateFileW(str(sample), 0x80000000, 0, None, 3, 0, None)
    if handle == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        first = attempt("exclusive-read")
    finally:
        kernel.CloseHandle(ctypes.c_void_p(handle))
    failure = json.loads(first.stderr)
    assert first.returncode == 2 and not first.stdout and failure["status"] == "archive_access_denied"
    assert [s["phase"] for s in failure["steps"]] == ["read"]
    assert digest(sample.read_bytes()) == STUDY
    recovered = attempt("released")
    result = json.loads(recovered.stdout)
    assert recovered.returncode == 0 and not recovered.stderr and result["replayed"] == 1
    assert result["archive_sha256"] == digest(sample.read_bytes()) == STUDY
    subprocess.run([setup, "--uninstall", app], check=True, **options)
    print(failure["status"], result["receipt"]["status"], result["replayed_ids"])


if __name__ == "__main__":
    main()
