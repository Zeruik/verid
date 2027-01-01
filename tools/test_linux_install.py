"""Real Linux installer exercise. All writable state lives under .work/linux."""

from __future__ import annotations

import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import selectors
import signal
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).absolute().parents[1]
SCRATCH = ROOT / ".work" / "linux"
COMMAND = [sys.executable, "-I", "-B", "-S", "-X", "utf8"]
ENTRY = "packaging/linux/install.py"
METADATA = ("LICENSE", "NOTICE", "README.md", "README.zh-CN.md", "SBOM.json")


def expect(condition, label):
    if not condition:
        raise AssertionError(label)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def environment(root):
    """No inherited XDG values, browser, proxies, credentials or user temp paths."""
    expect(root.resolve() == root and root.is_relative_to(SCRATCH), "test root escaped")
    home = root / "Home 31% $LAB 工作区"
    mapping = {
        "HOME": home, "XDG_DATA_HOME": home / "local data", "XDG_CONFIG_HOME": home / "settings",
        "XDG_STATE_HOME": home / "state", "XDG_CACHE_HOME": home / "cache",
        "XDG_RUNTIME_DIR": home / "runtime", "XDG_DATA_DIRS": home / "other data",
        "XDG_CONFIG_DIRS": home / "other settings", "TMPDIR": home / "tmp",
        "TEMP": home / "tmp", "TMP": home / "tmp",
    }
    for folder in mapping.values():
        expect(folder.resolve() == folder, "linked test path")
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    return {key: str(value) for key, value in mapping.items()} | {
        "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8", "PATH": "/usr/bin:/bin",
    }


def fixture(folder):
    """Use actual application and installer bytes. Never package this disposable tree."""
    paths = [Path("launch.py"), Path(ENTRY)]
    for src in sorted((ROOT / "verid").rglob("*")):
        expect(not src.is_symlink(), "linked source")
        if src.is_file() and src.suffix in {".py", ".html", ".css", ".js", ".png", ".svg", ".ico"}:
            paths.append(src.relative_to(ROOT))
    files = {}
    for rel in paths + [Path(name) for name in METADATA]:
        src = ROOT / rel
        dest = folder / rel
        expect(src.resolve() == src and not src.is_symlink(), "linked source")
        dest.parent.mkdir(mode=0o700, exist_ok=True, parents=True)
        data = src.read_bytes()
        dest.write_bytes(data)
        files[rel.as_posix()] = sha(data)
    doc = {"product": "Verid", "version": "0.1.18", "files": files}
    return doc


def parse_exec(data):
    # Decode the string layer, then the quoted Exec arguments and literal percents.
    line = next(x[5:] for x in data.splitlines() if x.startswith("Exec="))
    raw = line.replace("\\\\", "\\")
    parts = re.findall(r'"((?:\\.|[^"\\])*)"', raw)
    expect(raw == " ".join('"' + arg + '"' for arg in parts), "unquoted desktop argument")
    return [re.sub(r'\\(["$\x60\\])', r'\1', arg).replace("%%", "%") for arg in parts]


# Synthetic faults exist only in this test, never in the shipped installer.
FAULT = r"""
import importlib.util, os, pathlib, sys
script, fault = sys.argv[1:3]
sys.argv = [script, *sys.argv[3:]]
spec = importlib.util.spec_from_file_location("installer_test", script)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
original = module.replace
def interrupted(path, expected, data):
    if path.name == "install.json":
        if fault == "fail":
            raise OSError("synthetic failure before receipt commit")
        if fault == "stop":
            os._exit(91)
    original(path, expected, data)
    if fault == "retire" and path.name == "launch.py" and data is None:
        os._exit(92)
module.replace = interrupted
rename = pathlib.Path.rename
def stop_after_rename(path, target):
    destination = rename(path, target)
    if fault == "publish" and path.name.startswith(".incoming-"):
        os._exit(93)
    return destination
pathlib.Path.rename = stop_after_rename
run = module.subprocess.run
def failed_version_probe(*args, **kwargs):
    result = run(*args, **kwargs)
    if fault == "probe":
        result.stdout = b"unexpected version"
    return result
module.subprocess.run = failed_version_probe
raise SystemExit(module.main())
"""


class Trial:
    def __init__(self, base):
        self.base = base
        self.env = environment(base)
        self.source = base / "Test package"
        self.doc = fixture(self.source)
        self.manifest = self.source / "manifest.json"
        self.first = json.dumps(self.doc, sort_keys=True).encode()
        # The application bytes and version are identical. Only JSON whitespace changes.
        self.second = json.dumps(self.doc, sort_keys=True, indent=2).encode()
        self.manifest.write_bytes(self.first)
        self.script = self.source / ENTRY
        data = Path(self.env["XDG_DATA_HOME"])
        self.root = data / "verid"
        self.manager = self.root / "install.py"
        self.db = self.root / "workspace" / "verid.sqlite3"
        self.desktop = data / "applications" / "verid.desktop"
        self.autostart = Path(self.env["XDG_CONFIG_HOME"]) / "autostart" / "verid.desktop"
        self.state = Path(self.env["XDG_STATE_HOME"]) / "verid"
        self.inputs = 0

    def invoke(self, *args, script=None, error=None, fault=None, env=None):
        target = str(script or self.script)
        command = [*COMMAND, "-c", FAULT, target, fault] if fault else [*COMMAND, target]
        out = subprocess.run([*command, *args], cwd=self.base, env=env or self.env,
                             stdin=subprocess.DEVNULL, capture_output=True, timeout=90)
        self.inputs += 1
        expected = 0 if error is None else (error if type(error) is int else 2)
        label = " ".join(args)
        safe = out.stderr.decode("utf8", "replace").strip()
        if len(safe) > 100 or "/" in safe:
            safe = "diagnostic withheld"
        expect(out.returncode == expected, f"{label} expected {expected}, got {out.returncode}: {safe}")
        if error is None:
            expect(not out.stderr, label + " emitted a diagnostic")
            return json.loads(out.stdout)
        if type(error) is str:
            expect(safe.endswith(error), label + " expected " + error + " got " + safe)

    def corruptions(self):
        verified = self.invoke("verify")
        expect(verified["manifest_sha256"] == sha(self.first), "manifest identity mismatch")
        extra = self.source / "extra"
        extra.write_bytes(b"not declared")
        self.invoke("verify", error="unexpected_file")
        extra.unlink()
        launch = self.source / "launch.py"
        data = launch.read_bytes()
        launch.write_bytes(data + b"\n")
        self.invoke("verify", error="checksum_mismatch")
        launch.unlink()
        self.invoke("verify", error="missing_file")
        outside = self.base / "sentinel"
        outside.write_bytes(data)
        launch.symlink_to(outside)
        self.invoke("verify", error="unexpected_file")
        launch.unlink()
        os.link(outside, launch)
        self.invoke("verify", error="unsafe_file")
        launch.unlink()
        launch.write_bytes(data)
        for name in ("../sentinel", "verid//fail", str(outside), "verid\\file"):
            files = dict(self.doc["files"])
            files[name] = sha(data)
            self.manifest.write_text(json.dumps(dict(self.doc, files=files)), encoding="utf8")
            self.invoke("verify", error="unsafe_member")
        self.manifest.write_bytes(b'{"version":"0.1.18",' + self.first[1:])
        self.invoke("verify", error="duplicate_json_key")
        self.manifest.write_bytes(self.first)
        self.invoke("install", error="unsafe_path", env=dict(self.env, XDG_DATA_HOME="relative"))
        self.root.symlink_to(self.base, target_is_directory=True)
        self.invoke("install", error="unsafe_directory")
        self.root.unlink()
        expect(outside.read_bytes() == data, "sibling sentinel changed")

    def request(self, port, token, path, payload=None, expected=200):
        client = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
        try:
            if payload is None:
                client.request("GET", path)
            else:
                headers = {"Content-Type": "application/json", "Origin": f"http://127.0.0.1:{port}"}
                if token:
                    headers["X-Verid-Key"] = token
                client.request("POST", path, json.dumps(payload).encode(), headers)
            response = client.getresponse()
            body = response.read()
            expect(response.status == expected, "unexpected HTTP status at " + path)
            return body if payload is None else json.loads(body)
        finally:
            client.close()

    def http(self, readonly=False):
        args = [*COMMAND, str(self.manager), "serve"]
        if readonly:
            args.append("--read-only")
        child = subprocess.Popen(args, cwd=self.base, env=self.env, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
        try:
            # Keep the one-use private URL in memory. No credentials enter the test report.
            output = b""
            with selectors.DefaultSelector() as selector:
                selector.register(child.stdout, selectors.EVENT_READ)
                deadline = time.monotonic() + 90
                while len(output) < 8192:
                    remaining = deadline - time.monotonic()
                    expect(remaining > 0 and selector.select(remaining), "launcher timed out")
                    block = os.read(child.stdout.fileno(), 2048)
                    expect(block, "launcher stopped early")
                    output += block
                    match = re.search(rb"http://127\.0\.0\.1:(\d+)/#([A-Za-z0-9_-]+)\s", output)
                    if match:
                        break
            expect(match, "private URL unavailable")
            port, token = int(match[1]), match[2].decode("ascii")
            expect(b"Verid" in self.request(port, None, "/"), "missing HTML")
            self.request(port, None, "/api/state", {}, expected=403)
            state = self.request(port, token, "/api/state", {})
            expect(state["readonly"] is readonly and len(state["files"]) == 5, "wrong fixture")
            expect(all(f["origin"] == "synthetic" for f in state["files"]), "unexpected data")
            dataset = next(f for f in state["files"] if f["name"] == "observations.csv")
            run = dict(study=state["study"]["id"], revision=state["revision"],
                       file=dataset["id"], approved=True)
            if readonly:
                self.request(port, token, "/api/run", run, expected=403)
            else:
                state = self.request(port, token, "/api/run", run)["state"]
                self.invoke("uninstall", error="installation_busy")
            expect(state["runs"][-1]["result"]["metrics"]["difference"] == 2, "incorrect result")
            return state["revision"]
        finally:
            if child.poll() is None:
                child.send_signal(signal.SIGINT)
            try:
                child.communicate(timeout=15)
            except subprocess.TimeoutExpired:
                child.kill()
                child.communicate()
                raise AssertionError("own test server failed to stop") from None
            expect(child.returncode == 0, "launcher exited abnormally")

    def defaults(self):
        # Empty XDG values use the defaults under our disposable HOME only.
        env = dict(self.env, XDG_DATA_HOME="", XDG_STATE_HOME="", XDG_CONFIG_HOME="")
        home = Path(env["HOME"])
        manager = home / ".local/share/verid/install.py"
        desktop = home / ".local/share/applications/verid.desktop"
        autostart = home / ".config/autostart/verid.desktop"
        receipt = home / ".local/state/verid/install.json"
        self.invoke("install", "--desktop", "--autostart", env=env)
        expect(all(p.is_file() for p in (manager, desktop, autostart, receipt)), "XDG defaults")
        self.invoke("uninstall", script=manager, env=env)
        expect(not any(p.exists() for p in (manager, desktop, autostart, receipt)), "XDG removal")

    def scenario(self):
        self.corruptions()
        self.defaults()
        expect(not self.invoke("status")["installed"], "unexpected old state")
        first = self.invoke("install")
        expect(first["current"] == sha(self.first), "initial activation failed")
        expect(not self.desktop.exists() and not self.autostart.exists(), "entry enabled by default")
        expect(not self.invoke("install")["changed"], "repeat install changed state")
        self.invoke("rollback", error="no_previous_build")
        revision = self.http()
        preserved = sha(self.db.read_bytes())
        self.desktop.parent.mkdir(exist_ok=True)
        self.desktop.write_bytes(b"unrelated desktop entry\n")
        self.invoke("install", "--desktop", error="unowned_or_modified_entry")
        expect(self.desktop.read_bytes() == b"unrelated desktop entry\n", "desktop collision")
        self.desktop.unlink()
        self.invoke("install", "--desktop", "--autostart")
        entries = {p: p.read_bytes() for p in (self.desktop, self.autostart)}
        for data in entries.values():
            argv = parse_exec(data.decode("utf-8"))
            expect(argv == [*COMMAND, str(self.manager), "serve", "--open"], "desktop argv mismatch")
        self.manifest.write_bytes(self.second)
        self.invoke("install", error="use_upgrade")
        self.invoke("upgrade", fault="probe", error="launch_check_failed")
        releases = self.root / "releases"
        expect({p.name for p in releases.iterdir()} == {sha(self.first)}, "failed probe left files")
        self.invoke("upgrade", fault="publish", error=93)
        expect((releases / sha(self.second)).is_dir(), "release switch was not reached")
        self.invoke("status", error="recovery_required")
        expect(self.invoke("recover")["current"] == sha(self.first), "failed publish recovery")
        expect(not (releases / sha(self.second)).exists(), "unclaimed release blocks a retry")
        self.invoke("upgrade", "--no-desktop", "--no-autostart", fault="fail", error="OSError")
        expect(self.invoke("status")["current"] == sha(self.first), "failure did not roll back")
        expect(all(p.read_bytes() == v for p, v in entries.items()), "entries not restored")
        self.invoke("upgrade", "--no-desktop", "--no-autostart", fault="stop", error=91)
        self.invoke("status", error="recovery_required")
        pending = self.state / "transaction.json"
        journal = pending.read_bytes()
        invalid = json.loads(journal)
        invalid["hashes"]["manager"] = [None, None]
        pending.write_bytes(json.dumps(invalid).encode())
        self.invoke("recover", error="invalid_journal")
        expect(not self.desktop.exists() and not self.autostart.exists(), "invalid journal applied")
        pending.write_bytes(journal)
        recovered = self.invoke("recover")
        expect(recovered["current"] == sha(self.first), "interrupted update was visible")
        expect(all(p.read_bytes() == v for p, v in entries.items()), "incomplete recovery")
        second = self.invoke("upgrade")
        expect(second["current"] == sha(self.second) and second["previous"] == sha(self.first),
               "second manifest activation failed")
        expect(second["desktop"] and second["autostart"], "upgrade dropped chosen flags")
        rolled = self.invoke("rollback", script=self.manager)
        expect(rolled["current"] == sha(self.first) and rolled["previous"] == sha(self.second),
               "rollback did not restore the prior package")
        expect(sha(self.db.read_bytes()) == preserved, "rollback touched the workspace")
        self.invoke("upgrade", "--no-autostart")
        expect(self.desktop.exists() and not self.autostart.exists(), "autostart opt-out ignored")
        expected_desktop = self.desktop.read_bytes()
        self.desktop.write_bytes(b"user edited\n")
        self.invoke("uninstall", error="managed_file_changed")
        expect(self.desktop.read_bytes() == b"user edited\n", "edited entry removed")
        self.desktop.write_bytes(expected_desktop)
        local = self.root / "keep.txt"
        local.write_bytes(b"unrelated data\n")
        unexpected = self.root / "releases" / sha(self.second) / "keep.txt"
        unexpected.write_bytes(b"unexpected data\n")
        self.invoke("uninstall", error="unexpected_file")
        expect(unexpected.read_bytes() == b"unexpected data\n", "unexpected payload removed")
        unexpected.unlink()
        self.invoke("uninstall", script=self.manager)
        expect(not any((self.manager.exists(), self.desktop.exists(), self.autostart.exists())),
               "managed files remain")
        expect(not any((self.root / "releases").iterdir()), "release files remain")
        expect(not self.invoke("status")["installed"], "still installed")
        expect(sha(self.db.read_bytes()) == preserved, "uninstall touched user data")
        self.invoke("install")
        expect(self.http(readonly=True) == revision, "study did not reopen after reinstall")
        self.invoke("uninstall", fault="retire", error=92)
        self.invoke("status", error="recovery_required")
        expect(not self.invoke("recover")["installed"], "retirement failed to resume")
        expect(not any((self.root / "releases").iterdir()), "partial cleanup remains")
        expect(sha(self.db.read_bytes()) == preserved and local.read_bytes() == b"unrelated data\n",
               "unmanaged data changed")
        return {
            "version": self.doc["version"], "python": ".".join(map(str, sys.version_info[:3])),
            "machine": os.uname().machine, "installer_invocations": self.inputs,
            "upgrade": "same files, distinct manifests",
            "http": {"home": 200, "unauthorized": 403, "readonly_write": 403, "difference": 2},
            "checked": ["manifest", "path containment", "XDG defaults", "lock", "opt-in entries",
                        "launcher probe", "interrupted publish", "failure rollback", "invalid journal",
                        "interruption recovery", "manual rollback", "uninstall", "reinstall", "preserved data"],
        }


def installed_archive(trial):
    """Run installed entry points from the actual local release, not a test fixture."""
    import tarfile
    sys.path.insert(0, str(ROOT / "tools"))
    from build import COMMON, VERSION, application, inventory, read
    expected = inventory({**application(), **{name: read(name) for name in (*COMMON, ENTRY)}})
    source = trial.base / "Release build"
    archive = ROOT / "dist" / f"verid-{VERSION}-linux.tar.gz"
    expect(archive.resolve() == archive, "unexpected release path")
    with tarfile.open(archive, "r:gz") as stream:
        for item in stream:
            name = item.name.removeprefix(f"verid-{VERSION}/")
            expect(name != item.name and name in expected and item.isfile(), "unexpected archive member")
            raw = expected.pop(name)
            expect(item.size == len(raw) and stream.extractfile(item).read() == raw, "release differs from source")
            out = source / name
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(raw)
    expect(not expected, "missing files")
    trial.script = source / ENTRY
    trial.invoke("verify")
    trial.invoke("install")
    rev = trial.http()
    before = sha(trial.db.read_bytes())
    expect(trial.http(readonly=True) == rev, "unexpected revision")
    trial.invoke("uninstall", script=trial.manager)
    expect(sha(trial.db.read_bytes()) == before, "retained study changed")
    return dict(archive=archive.name, sha256=sha(archive.read_bytes()), revision=rev,
                preserved=True, installed_http=True, readonly_restart=True)


def main():
    expect(sys.platform == "linux" and sys.flags.isolated and sys.flags.dont_write_bytecode,
           "run with Linux python3 -I -B tools/test_linux_install.py")
    expect(SCRATCH.resolve() == SCRATCH, "linked scratch directory")
    SCRATCH.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.environ.clear()
    os.environ.update(environment(SCRATCH / "test-bootstrap"))
    with tempfile.TemporaryDirectory(prefix="verid-", dir=SCRATCH) as tmp:
        base = Path(tmp)
        expect(base.resolve() == base and base.parent == SCRATCH, "unexpected disposable directory")
        trial = Trial(base)
        expect(sys.argv[1:] in ([], ["--archive"]), "use --archive for dist")
        result = installed_archive(trial) if sys.argv[1:] else trial.scenario()
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
