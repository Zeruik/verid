"""Bounded offline attempt diagnostics. Uses only a freshly generated synthetic study."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid


ROOT = Path(__file__).resolve().parents[1]
PY = [sys.executable, "-I", "-B", "-X", "utf8"]
LAUNCH = PY + ["launch.py"]
# Test-only child entry points. No worker or archive code is replaced in production.
BOOT = """
import os, sys
sys.path.insert(0, os.getcwd())
from verid import analysis
from verid.__main__ import main
"""
STOP = """
def stop(*args, **kwargs):
    sys.stdin.buffer.read(1)
    os._exit(91)
analysis.run_analysis = stop
"""


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def run(*args, rc=0, command=LAUNCH):
    p = subprocess.run([*command, *args], capture_output=True, cwd=ROOT, timeout=90)
    assert p.returncode == rc and not (p.stdout and p.stderr), p.returncode
    return p.stderr if rc else p.stdout


def main():
    if not __debug__ or sys.argv[1:] != ["--approve"]:
        raise SystemExit("Use --approve to run the synthetic study and controlled stops")
    work = ROOT / ".work"
    if work.resolve() != work:
        raise SystemExit("Use a local project work directory")
    base = work / ("attempt-" + uuid.uuid4().hex)
    base.mkdir(mode=0o700, parents=True)
    print(base.name, flush=True)
    study, data = base / "study.zip", base / "data"
    run("sample", "--approve", "--data-dir", data, study)
    db = data / "verid.sqlite3"
    digest, original = sha(study), sha(db)
    head = json.loads(run("check", "--data-dir", data))["head"]
    results = {}

    def path(key):
        return base / (key + ".jsonl")

    def args(key):
        return ["verify", study, "--attempt", path(key), "--expect-sha256", digest, "--receipt"]

    def record(key, phase, status):
        raw = path(key).read_bytes()
        assert str(base).encode() not in raw and study.name.encode() not in raw
        rows = [json.loads(row) for row in raw.splitlines()]
        assert rows[0]["expected"] == digest and rows[0]["mode"] == ("inspect" if key == "inspect" else "strict")
        steps = [row for row in rows if "step" in row]
        assert steps[-1]["phase"] == phase and rows[-1].get("status", "incomplete") == status
        assert sum(row["phase"] == "replay" for row in steps) == int(phase == "replay")
        results[key] = dict(phase=phase, status=status, sha256=sha(path(key)))
        print(key, phase, status, flush=True)

    if os.name == "nt":
        import ctypes
        from ctypes import wintypes as wt
        dll = ctypes.WinDLL("kernel32", use_last_error=True)
        create = dll.CreateFileW
        create.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, ctypes.c_void_p, wt.DWORD, wt.DWORD, wt.HANDLE]
        create.restype = wt.HANDLE
        handle = create(str(study), 0x80000000, 0, None, 3, 128, None)
        assert handle != wt.HANDLE(-1).value
        try:
            denied = run(*args("blocked"), "--replay", rc=2)
        finally:
            dll.CloseHandle(wt.HANDLE(handle))
        assert json.loads(denied)["status"] == "archive_access_denied"
        record("blocked", "read", "archive_access_denied")

    # Stop before invoking the worker. A duplicate command must not run it either.
    cmd = PY + ["-c", BOOT + STOP + "raise SystemExit(main())", *args("stop"), "--replay"]
    with subprocess.Popen(cmd, cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE) as child:
        try:
            until = time.monotonic() + 60
            while not (path("stop").exists() and b'"phase":"replay"' in path("stop").read_bytes()):
                assert child.poll() is None and time.monotonic() < until
                time.sleep(.05)
            assert b"attempt_exists" in run(*args("stop"), "--replay", rc=2)
        finally:
            streams = child.communicate(b"x", timeout=30)
        assert child.returncode == 91 and streams == (b"", b"")
    record("stop", "replay", "incomplete")

    # Run the real built-in worker with a test-only one millisecond deadline.
    short = PY + ["-c", BOOT + "analysis.TIMEOUT = .001\nraise SystemExit(main())"]
    failed = json.loads(run(*args("timeout"), "--replay", command=short, rc=2))
    assert failed["status"] == "replay_timeout"
    record("timeout", "replay", "replay_timeout")
    assert json.loads(run("check", "--data-dir", data))["head"] == head
    assert json.loads(run(*args("inspect")))["replayed"] == 0
    record("inspect", "compatibility", "ok")
    assert json.loads(run(*args("renewed"), "--replay"))["replayed_ids"] == [14]
    record("renewed", "replay", "ok")
    assert sha(study) == digest and sha(db) == original
    assert all(sha(path(key)) == entry["sha256"] for key, entry in results.items())
    (base / "results.json").write_text(json.dumps(results, indent=2), encoding="utf8")
    print("PASS repeated launch refused, isolated timeout, unchanged synthetic ZIP, ledger and attempts")


if __name__ == "__main__":
    main()
