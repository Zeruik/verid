"""Exercise Windows setup in new project subfolders only. No shell integrations."""
from __future__ import annotations

import argparse
import http.client
import json
from pathlib import Path
import queue
import re
import subprocess
import sys
import threading
from urllib.parse import urlsplit
import uuid
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build import VERSION, ROOT, SETUP, WIN_ZIP, compile_windows, digest


def call(*args, ok=True):
    options = dict(cwd=ROOT, timeout=260, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    result = subprocess.run(list(map(str, args)), **options)
    if (result.returncode == 0) != ok:
        # Older launchers merged stderr into stdout. Never print a raw stream,
        # even on failure, as it can include a workspace path or a private link.
        codes = []
        for name, raw in (("stderr", result.stderr), ("stdout", result.stdout)):
            match = re.fullmatch(rb"Verid [^\r\n]{1,4} ([A-Za-z_0-9]{1,64})", raw.strip())
            if match:
                codes.append(name + "=" + match[1].decode("ascii"))
        if "--receipt" in args and len(result.stderr) <= 65536:
            try:
                status = json.loads(result.stderr).get("status")
                if isinstance(status, str) and re.fullmatch("[a-z_0-9]{1,64}", status):
                    codes.append("receipt=" + status)
            except (AttributeError, ValueError, RecursionError):
                pass
        raise RuntimeError(f"Unexpected exit {result.returncode} " + " ".join(codes))
    return result.stdout.decode("utf-8", "replace").strip()


def serve(exe, data, *, readonly=False):
    command = [str(exe), "serve", "--no-open", "--control-stdin", "--data-dir", str(data)]
    if readonly:
        command.append("--read-only")
    proc = subprocess.Popen(command, cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW)
    urls = queue.Queue()

    def address():
        for line in proc.stdout:
            if line.startswith(b"http://127.0.0.1:"):
                urls.put(line.decode("ascii").strip())
                return

    threading.Thread(target=address, daemon=True).start()
    try:
        url = urlsplit(urls.get(timeout=80))
        connection = http.client.HTTPConnection(url.hostname, url.port, timeout=20)
        connection.request("POST", "/api/state", "{}", {
            "Content-Type": "application/json", "Origin": "http://" + url.netloc,
            "X-Verid-Key": url.fragment,
        })
        response = connection.getresponse()
        state = json.loads(response.read())
        assert response.status == 200 and state["readonly"] == readonly
        assert [c["status"] for c in state["claims"]] == ["conflict", "conflict", "match", "conflict", "match"]
        connection.close()
    finally:
        if proc.poll() is None:
            proc.stdin.write(b"stop\n")
            proc.stdin.flush()
            proc.stdin.close()
        try:
            assert proc.wait(timeout=20) == 0
        except subprocess.TimeoutExpired:
            proc.kill()
            raise
    return state


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--release", default="dist", type=Path)
    p.add_argument("--previous", type=Path)
    pins = {"0.1.17": "1d85fc825b74518be8357e195694da68e63d1b03b9bbf8c655bd09726994a226",
            "0.1.14": "1ed08d6cfe7df83f3288bdabafbf9107562ee661863121d45f722fe40616be4b",
            "0.1.13": "c07bb9e00a0e29930d15fd17fdaaab49460415c75d4ab63ebdf3e7f1a11ece4c",
            "0.1.12": "9687111358e0073961a282d4f0d3e1545f89f2c5fb0e4dfa69c4b538d0d0cc47",
            "0.1.11": "ed58e6e872beb044110c5c57301e66b5a1a83722840102169884934a004d3431",
            "0.1.10": "569c2b64ef41c943f66967ce2e091d16b6ee310ef8172a9260f0aea9aced7a46",
            "0.1.9": "2b0914f8ef22e58afad2511881958760e7017af80304dda2a04ea12ea9aa77e5",
            "0.1.8": "df73e8bf892a2f039f605013c8cbc306819cde64ae406ddc5f786d984b798a3f",
            "0.1.7": "b36136b9eac604d6f1119d497c304ceb7a3847725a896e4c7ad10bfc77b60ef6",
            "0.1.6": "03a8a302ddc17109cbd8494a3871a81449d57f2a705a58d1dc57e050f9baea14",
            "0.1.5": "697f7802d0f8f0ff2c551d976d8b7929a7ae5e61b79b50be52243986a4fc157a",
            "0.1.3": "30e16115869201f6f50791baa20ac3b4a412940c2613cbb489c166c2e9e48bc5",
            "0.1.2": "8cdc1c374064f9cdcbfab29956706d672aeb2eac9265255b2f843b7761d463c7",
            "0.1.0": "b8d03aac5930a9c584c000bd594009242414d2972a516f8529d560ab015631aa",
            "0.1.1": "b1c06a74a4b7338ee4ff21fbe17871e5f1904a9087c1b574b5ae2f11d4dd8f99"}
    p.add_argument("--upgrade-from", choices=sorted(pins), help="Require the pinned, distinct release")
    args = p.parse_args()
    dist = args.release.resolve()
    if not dist.is_relative_to(ROOT):
        raise ValueError("Use a release in this project")
    old = args.previous.resolve() if args.previous else dist
    if not old.is_relative_to(ROOT):
        raise ValueError("Use a previous payload from this project")
    previous = args.upgrade_from or VERSION
    old_setup = old / f"Verid-Setup-{previous}-x64.exe"
    if args.upgrade_from:
        if not args.previous or old == dist or tuple(map(int, VERSION.split("."))) <= tuple(map(int, previous.split("."))):
            p.error("A newer candidate and separate previous release are required")
        if (not old_setup.resolve().is_relative_to(old) or
                digest(old_setup.read_bytes()) != pins[previous]):
            p.error("Previous release digest mismatch")
    folder = ROOT/".work"/"windows"/("qa-"+uuid.uuid4().hex[:10])
    folder.mkdir(parents=True)
    print("Private test folder", folder.name, flush=True)
    setup = dist/SETUP
    launcher_zip = dist/WIN_ZIP
    assert digest(launcher_zip.read_bytes()) in call(setup, "--verify-setup")
    print("PASS embedded payload digest", flush=True)
    compile_windows("Probe", folder/"Probe.exe", launcher_zip)
    print(call(folder/"Probe.exe", folder/"ui"), flush=True)
    unowned = folder/"empty"
    unowned.mkdir()
    call(setup, "--uninstall", unowned, ok=False)
    assert unowned.is_dir()
    probe = folder/"Probe.exe"
    interrupted = folder/"interrupted"
    interrupted.mkdir()
    target, space = interrupted/"app", interrupted/"data"
    pointer = target/"verid-install.json"
    for operation, step in (("install", "record"), ("install", "stage"), ("install", "launcher"),
                            ("rollback", "launcher")):
        before = pointer.read_bytes() if pointer.exists() else None
        result = subprocess.run([str(probe), str(interrupted), operation, step], cwd=ROOT, timeout=120,
                                creationflags=subprocess.CREATE_NO_WINDOW)
        assert result.returncode == 86
        assert (pointer.read_bytes() if pointer.exists() else None) == before
        assert len(list(target.glob("*.pending"))) == 1
        if operation == "install":
            call(setup, "--install", target, interrupted/"wrong-workspace", ok=False)
            call(setup, "--install", target, space)
        else:
            call(setup, "--rollback", target)
        assert not list(target.glob("*.pending"))
        assert "Verid" in call(target/"Verid.exe", "--version")
    call(setup, "--uninstall", target)
    print("PASS foreign empty folder retained, process exit and retry through install/update/rollback", flush=True)
    app = folder/"程序 A · Verid"
    data = folder/"工作区 01"
    moved = folder/"工作区 02"
    exe = app/"Verid.exe"
    backup = folder/"study.zip"
    print(call(old_setup, "--install", app, data), flush=True)
    assert call(exe, "--version") == "Verid " + previous
    assert json.loads(call(exe, "sample", backup, "--approve"))["conflicts"] == 3
    replay_options = ("--receipt",) if tuple(map(int, previous.split("."))) >= (0, 1, 2) else ()
    assert json.loads(call(exe, "verify", backup, "--replay", *replay_options))["replayed"] == 1
    first = serve(exe, data)
    head = json.loads(call(exe, "check"))["head"]
    assert first["audit"][-1]["digest"] == head
    print("PASS installed CLI → sample → replay → private HTTP → stop", flush=True)
    marker = data/"other.txt"
    marker.write_text("retained")
    before = json.loads((app/"verid-install.json").read_bytes())
    call(setup, "--install", app, moved)
    assert call(exe, "--version") == "Verid " + VERSION
    # Check the old writer's actual export through the newly installed reader.
    previous_archive = json.loads(call(exe, "verify", backup.relative_to(ROOT), "--replay", "--receipt"))
    assert previous_archive["report_rebuilt"] and previous_archive["replayed"] == 1
    assert previous_archive["archive_sha256"] == digest(backup.read_bytes())
    after = json.loads((app/"verid-install.json").read_bytes())
    assert after["Previous"]["Folder"] == before["Current"]["Folder"]
    assert first["claims"] == serve(exe, moved, readonly=True)["claims"]
    assert json.loads(call(exe, "check"))["head"] == head
    assert json.loads(call(exe, "check", "--data-dir", data))["head"] == head
    rejected = subprocess.run([str(exe), "verify", str(backup), "--receipt", "--expect-sha256", "0"*64],
                              cwd=ROOT, timeout=260, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    assert rejected.returncode == 2 and not rejected.stdout
    failure = json.loads(rejected.stderr)
    assert failure["status"] == "archive_identity_mismatch"
    assert [step["phase"] for step in failure["steps"]] == ["read", "identity"]
    checked = json.loads(call(exe, "verify", backup, "--receipt", "--expect-sha256", digest(backup.read_bytes()), "--replay"))
    assert checked["receipt"]["status"] == "ok" and checked["replayed"] == 1
    print("PASS installed receipt, rejected identity on stderr, strict replay after migration", flush=True)
    print(f"PASS {previous} to {VERSION}, copy migration, saved audit digest and read-only restart", flush=True)
    for expected, manifest in ((previous, before), (VERSION, after)):
        call(setup, "--rollback", app)
        live = json.loads((app/"verid-install.json").read_bytes())
        assert live["Current"]["Folder"] == manifest["Current"]["Folder"]
        assert call(exe, "--version") == "Verid " + expected
        assert json.loads(call(exe, "check"))["head"] == head
    print("PASS rollback and forward activation", flush=True)
    other = folder/("Long local path " + "y"*60)
    call(setup, "--install", other, folder/"second workspace")
    assert call(other/"Verid.exe", "--version") == call(exe, "--version")
    call(setup, "--uninstall", other)
    assert not (other/"Verid.exe").exists() and exe.exists()
    call(setup, "--install", folder/("z"*188), folder/"alternate", ok=False)
    call(setup, "--install", data, folder/"alternate", ok=False)
    print("PASS parallel installation, long supported path, over-limit and nonempty target refusal", flush=True)
    active = app/after["Current"]["Folder"]
    unrelated = active/"retain-user-file.txt"
    unrelated.write_text("untouched")
    edited = active/"README.md"
    edited.write_text("my notes", encoding="utf-8")
    call(exe, "--version", ok=False)
    call(setup, "--uninstall", app)
    assert not exe.exists() and marker.read_text() == "retained"
    assert (moved/"verid.sqlite3").exists() and (data/"verid.sqlite3").exists()
    assert unrelated.read_text() == "untouched" and edited.read_text() == "my notes"
    print("PASS modified-package refusal, uninstall retained unrelated and modified files and workspaces", flush=True)
    portable = folder/"portable"
    with zipfile.ZipFile(launcher_zip) as z:
        assert all((portable/n).resolve().is_relative_to(portable) for n in z.namelist())
        z.extractall(portable)
    assert serve(portable/"Verid.exe", moved, readonly=True)["claims"] == first["claims"]
    print("PASS standalone Windows ZIP starts against the retained database", flush=True)


if __name__ == "__main__":
    main()
