"""Verid per-user Linux installer. Run using python3 -I -B install.py --help."""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess
import sys

VERSION = "0.1.12"
MANAGER = "packaging/linux/install.py"
ICON = "verid/static/brand/icon-256.png"
REQUIRED = {"launch.py", MANAGER, "verid/__init__.py", "verid/__main__.py",
            "verid/static/index.html", "LICENSE", "NOTICE", "README.md",
            "README.zh-CN.md", "SBOM.json"}
HASH = re.compile("[0-9a-f]{64}")
SEGMENT = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9_.-]{0,127}")
MAX_MANIFEST = 1024 * 1024
MAX_PACKAGE = 64 * 1024 * 1024
FLAGS = ("-I", "-B", "-S", "-X", "utf8")


class InstallError(ValueError):
    pass


def require(condition, code):
    if not condition:
        raise InstallError(code)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def encode(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def decode(raw):
    def unique(items):
        obj = dict(items)
        require(len(obj) == len(items), "duplicate_json_key")
        return obj

    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
    except (UnicodeError, json.JSONDecodeError, RecursionError):
        raise InstallError("invalid_json") from None


def absolute(value):
    require(type(value) is str and value.startswith("/") and not value.startswith("//")
            and len(value) <= 4096 and ".." not in value.split("/")
            and not any(ord(c) < 32 or ord(c) == 127 for c in value), "unsafe_path")
    result = Path(value)
    require(result != Path("/"), "unsafe_path")
    return result


def directory(path, *, create=False):
    """Reject symbolic links including intermediate components. Never chmod parents."""
    for part in (*reversed(path.parents), path):
        try:
            mode = part.lstat().st_mode
        except FileNotFoundError:
            if not create:
                return False
            part.mkdir(mode=0o700, exist_ok=True)
            mode = part.lstat().st_mode
        require(stat.S_ISDIR(mode), "unsafe_directory")
    return True


def read(path, limit=MAX_MANIFEST):
    if not directory(path.parent):
        return None
    return read_at(None, path, limit)


def read_at(parent_fd, path, limit):
    try:
        info = os.stat(path, dir_fd=parent_fd, follow_symlinks=False)
    except FileNotFoundError:
        return None
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size <= limit,
            "unsafe_file")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent_fd)
    with os.fdopen(fd, "rb") as fp:
        actual = os.fstat(fd)
        require(os.path.samestat(info, actual) and actual.st_nlink == 1, "file_changed")
        raw = fp.read(limit + 1)
        require(len(raw) == actual.st_size <= limit, "file_changed")
        return raw


@contextlib.contextmanager
def open_dir(path, parent_fd=None):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent_fd)
    try:
        yield fd
    finally:
        os.close(fd)


def sync_dir(path):
    with open_dir(path) as fd:
        os.fsync(fd)


def write_new(path, data):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, "wb") as fp:
            fp.write(data)
            fp.flush()
            os.fsync(fp.fileno())
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def replace(path, expected, data):
    """Atomic same-directory replacement, only of the exact bytes we own."""
    require(read(path, MAX_PACKAGE) == expected, "managed_file_changed")
    if data == expected:
        return
    if data is None:
        path.unlink()
    else:
        directory(path.parent, create=True)
        temp = path.with_name(".verid-write-" + secrets.token_hex(12))
        write_new(temp, data)
        try:
            require(read(path, MAX_PACKAGE) == expected, "managed_file_changed")
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)
    sync_dir(path.parent)


def manifest(raw):
    require(raw is not None, "missing_manifest")
    obj = decode(raw)
    require(type(obj) is dict and set(obj) == {"product", "version", "files"}
            and obj["product"] == "Verid" and type(obj["version"]) is str
            and re.fullmatch(r"[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}", obj["version"]),
            "invalid_manifest")
    files = obj["files"]
    require(type(files) is dict and REQUIRED <= files.keys() and len(files) <= 2048,
            "incomplete_manifest")
    seen = {"manifest.json"}
    for name, digest in files.items():
        pieces = name.split("/")
        require(0 < len(name) <= 240 and len(pieces) <= 12
                and all(SEGMENT.fullmatch(part) and not part.endswith(".")
                        and part != "__pycache__" for part in pieces)
                and name.lower() not in seen, "unsafe_member")
        require(type(digest) is str and HASH.fullmatch(digest), "invalid_digest")
        seen.add(name.lower())
    return obj


def inspect(root, expected=None, *, partial=False):
    """Read the exact declared tree. A partial tree is allowed only during recovery."""
    require(directory(root), "missing_release")
    raw = read(root / "manifest.json")
    if partial and raw is None and not any(root.iterdir()):
        return None
    doc = manifest(raw)
    digest = sha(raw)
    if expected is not None:
        require(expected == digest, "changed_manifest")
    else:
        require(doc["version"] == VERSION, "installer_version_mismatch")
    files = doc["files"]
    directories = {str(p) for name in files for p in Path(name).parents}
    loaded, total = {"manifest.json": raw}, len(raw)
    def visit(parent_fd, prefix):
        nonlocal total
        with os.scandir(parent_fd) as entries:
            for entry in entries:
                name = prefix + entry.name
                if entry.is_dir(follow_symlinks=False):
                    require(name in directories, "unexpected_directory")
                    with open_dir(entry.name, parent_fd) as child_fd:
                        visit(child_fd, name + "/")
                elif name != "manifest.json":
                    require(name in files and entry.is_file(follow_symlinks=False), "unexpected_file")
                    content = read_at(parent_fd, entry.name, MAX_PACKAGE - total)
                    require(content is not None and sha(content) == files[name], "checksum_mismatch")
                    total += len(content)
                    loaded[name] = content

    with open_dir(root) as fd:
        visit(fd, "")
        require(read_at(fd, "manifest.json", MAX_MANIFEST) == raw, "changed_manifest")
    require(partial or set(loaded) == {*files, "manifest.json"}, "missing_file")
    return digest, doc["version"], loaded


def package_root():
    path = absolute(os.path.abspath(__file__))
    require(path.parts[-3:] == tuple(MANAGER.split("/")), "use_extracted_package")
    return path.parents[2]


def remove_tree(root, content):
    """Remove only recorded files and their empty package directories."""
    if not directory(root):
        return
    names = set(content)
    if "manifest.json" in content:
        names.update(manifest(content["manifest.json"])["files"])
    for name, data in content.items():
        if name != "manifest.json":
            replace(root / name, data, None)
    folders = {p for name in names for p in Path(name).parents if p != Path(".")}
    for rel in sorted(folders, key=lambda p: len(p.parts), reverse=True):
        if directory(root / rel):
            (root / rel).rmdir()
    if "manifest.json" in content:
        replace(root / "manifest.json", content["manifest.json"], None)
    root.rmdir()
    sync_dir(root.parent)


@contextlib.contextmanager
def staged(releases, package):
    """Prepare a verified temporary copy. Only a journaled switch may publish it."""
    if package is None:
        yield None
        return
    digest, version, content = package
    directory(releases, create=True)
    final = releases / digest
    require(not directory(final), "unmanaged_release")
    work = releases / (".incoming-" + secrets.token_hex(12))
    work.mkdir(mode=0o700)
    written = {}
    try:
        # Write the manifest first so interrupted staging cleanup knows all directories.
        write_new(work / "manifest.json", content["manifest.json"])
        written["manifest.json"] = content["manifest.json"]
        folders = {p for name in content for p in Path(name).parents}
        for rel in sorted(folders, key=lambda p: len(p.parts)):
            if rel != Path("."):
                (work / rel).mkdir(mode=0o700)
        for name, raw in content.items():
            if name == "manifest.json":
                continue
            write_new(work / name, raw)
            written[name] = raw
        for rel in sorted(folders, key=lambda p: len(p.parts), reverse=True):
            sync_dir(work / rel)
        inspect(work, digest)
        # Verify the actual trusted app entry point before switching the receipt.
        env = {k: v for k, v in os.environ.items() if k.startswith("XDG_")
               or k in ("HOME", "TMPDIR", "TMP", "TEMP")}
        probe = subprocess.run([sys.executable, *FLAGS, str(work / "launch.py"), "--version"],
                               cwd=work, capture_output=True, stdin=subprocess.DEVNULL,
                               timeout=20, env=env, close_fds=True)
        require(not probe.returncode and not probe.stderr
                and probe.stdout.strip() == ("Verid " + version).encode(), "launch_check_failed")
        inspect(work, digest)
        require(not directory(final), "unmanaged_release")
        yield work
    finally:
        if directory(work):
            remove_tree(work, written)


def quote_exec(value):
    # Escape the Exec token first, then the desktop entry's string layer.
    escaped = "".join(("\\" + ch) if ch in '"$\x60\\' else ch for ch in str(value))
    return '"' + escaped.replace("\\", "\\\\").replace("%", "%%") + '"'


def desktop_entry(interpreter, manager, icon):
    require("=" not in interpreter, "unsafe_interpreter")
    argv = [interpreter, *FLAGS, str(manager), "serve", "--open"]
    lines = [
        "[Desktop Entry]", "Type=Application", "Name=Verid",
        "Comment=Review research evidence on this computer",
        "Exec=" + " ".join(quote_exec(arg) for arg in argv),
        "Terminal=true", "StartupNotify=false", "Categories=Science;Education;",
    ]
    if icon is not None:
        lines.append("Icon=" + str(icon).replace("\\", "\\\\"))
    return ("\n".join(lines) + "\n").encode("utf-8")


class Layout:
    """Every managed target is derived from this user's absolute XDG roots."""

    def __init__(self):
        home = absolute(os.environ.get("HOME"))
        data = absolute(os.getenv("XDG_DATA_HOME") or str(home / ".local/share"))
        config = absolute(os.getenv("XDG_CONFIG_HOME") or str(home / ".config"))
        state = absolute(os.getenv("XDG_STATE_HOME") or str(home / ".local/state"))
        self.root = data / "verid"
        self.releases = self.root / "releases"
        self.workspace = self.root / "workspace"
        self.state = state / "verid"
        self.receipt = self.state / "install.json"
        self.pending = self.state / "transaction.json"
        self.paths = {
            "manager": self.root / "install.py",
            "desktop": data / "applications" / "verid.desktop",
            "autostart": config / "autostart" / "verid.desktop",
        }
        require(self.root not in self.state.parents and self.root not in config.parents,
                "overlapping_roots")
        self.scope = sha(encode([str(data), str(config), str(state)]))
        self.verified = {}  # Cache only within one locked command.

    @contextlib.contextmanager
    def lock(self, shared):
        import fcntl
        directory(self.state, create=True)
        fd = os.open(self.state, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            try:
                fcntl.flock(fd, (fcntl.LOCK_SH if shared else fcntl.LOCK_EX) | fcntl.LOCK_NB)
            except BlockingIOError:
                raise InstallError("installation_busy") from None
            yield fd
        finally:
            os.close(fd)

    def check(self, state):
        if state is None:
            return None
        require(type(state) is dict and set(state) == {
            "product", "schema", "scope", "current", "previous", "owned", "python",
            "desktop", "autostart"
        } and state["product"] == "Verid" and type(state["schema"]) is int and state["schema"] == 1
                and state["scope"] == self.scope, "wrong_installation")
        owned = state["owned"]
        require(type(owned) is list and 1 <= len(owned) <= 128
                and all(type(k) is str and HASH.fullmatch(k) for k in owned)
                and owned == sorted(set(owned)) and state["current"] in owned
                and (state["previous"] is None or state["previous"] in owned)
                and state["previous"] != state["current"]
                and all(type(state[k]) is bool for k in ("desktop", "autostart")),
                "invalid_receipt")
        absolute(state["python"])
        return state

    def get(self):
        raw = read(self.receipt)
        if raw is None:
            return None
        state = self.check(decode(raw))
        require(state is not None and encode(state) == raw, "invalid_receipt")
        return state

    def info(self, key):
        if key not in self.verified:
            _, version, files = inspect(self.releases / key, key)
            self.verified[key] = (version, files[MANAGER], ICON in files)
        return self.verified[key]

    def artifacts(self, state, package=None):
        if state is None:
            return {}
        release = self.releases / state["current"]
        if package is None:
            _, manager, has_icon = self.info(state["current"])
        else:
            digest, _, files = package
            require(digest == state["current"], "changed_manifest")
            manager, has_icon = files[MANAGER], ICON in files
        content = {"manager": manager}
        for key in ("desktop", "autostart"):
            if state[key]:
                content[key] = desktop_entry(state["python"], self.paths["manager"],
                                             release / ICON if has_icon else None)
        return content

    def verify(self, state):
        for key, expected in self.artifacts(state).items():
            require(read(self.paths[key], MAX_PACKAGE) == expected, "managed_file_changed")

    def settle(self):
        """After interruption, the atomically written receipt determines the winner."""
        raw = read(self.pending)
        if raw is None:
            return
        journal = decode(raw)
        require(type(journal) is dict and set(journal) == {"before", "after", "hashes"},
                "invalid_journal")
        old, new = (self.check(journal[k]) for k in ("before", "after"))
        current = self.get()
        require(current in (old, new) and old != new, "receipt_changed")
        other = old if current == new else new
        desired = self.artifacts(current)
        hashes = journal["hashes"]
        keys = [{k for k in self.paths if s and (k == "manager" or s[k])} for s in (old, new)]
        require(type(hashes) is dict and set(hashes) == keys[0] | keys[1], "invalid_journal")
        actual = {}
        for key, allowed in hashes.items():
            require(type(allowed) is list and len(allowed) == 2, "invalid_journal")
            for names, value in zip(keys, allowed):
                require((type(value) is str and HASH.fullmatch(value)) if key in names
                        else value is None, "invalid_journal")
            if key in desired:
                require(sha(desired[key]) == allowed[int(current == new)], "invalid_journal")
            data = read(self.paths[key], MAX_PACKAGE)
            require((sha(data) if data is not None else None) in allowed, "managed_file_changed")
            actual[key] = data
        for key, data in actual.items():
            replace(self.paths[key], data, desired.get(key))
        # Only a fully verified, now unregistered release can be retired. A
        # power loss during retirement leaves the manifest until the last step.
        retired = set((other or {}).get("owned", [])) - set((current or {}).get("owned", []))
        for key in sorted(retired):
            release = self.releases / key
            if directory(release):
                package = inspect(release, key, partial=True)
                remove_tree(release, package[2] if package else {})
        replace(self.pending, raw, None)

    def switch(self, old, new, package=None):
        if old == new:
            return
        before, after = self.artifacts(old), self.artifacts(new, package)
        hashes = {}
        for key in sorted(set(before) | set(after)):
            actual = read(self.paths[key], MAX_PACKAGE)
            require(actual == before.get(key), "unowned_or_modified_entry")
            hashes[key] = [sha(d[key]) if key in d else None for d in (before, after)]
        journal = encode({"before": old, "after": new, "hashes": hashes})
        with staged(self.releases, package) as work:
            replace(self.pending, None, journal)
            try:
                if work is not None:
                    final = self.releases / new["current"]
                    require(not directory(final), "unmanaged_release")
                    work.rename(final)
                    sync_dir(self.releases)
                for key in hashes:
                    replace(self.paths[key], before.get(key), after.get(key))
                replace(self.receipt, encode(old) if old else None, encode(new) if new else None)
            finally:
                self.settle()

    def summary(self, state):
        if state is None:
            return {"installed": False}
        self.verify(state)
        for key in state["owned"]:
            self.info(key)
        version = self.info(state["current"])[0]
        return {"installed": True, "version": version, "builds": len(state["owned"]),
                **{k: state[k] for k in ("current", "previous", "desktop", "autostart")}}


def activate(layout, args, old, package):
    digest, _, _ = package
    if args.command == "upgrade":
        require(old, "not_installed")
    elif old:
        require(digest == old["current"], "use_upgrade")
    existing = (old or {}).get("owned", [])
    previous = (old or {}).get("previous")
    if old and old["current"] != digest:
        previous = old["current"]
    next_state = dict(schema=1, product="Verid", scope=layout.scope, python=sys.executable,
                      current=digest, previous=previous, owned=sorted(set(existing) | {digest}))
    for key in ("desktop", "autostart"):
        value = getattr(args, key)
        next_state[key] = (old or {}).get(key, False) if value is None else value
    layout.check(next_state)
    layout.switch(old, next_state, package if digest not in existing else None)
    return next_state


def serve(layout, state, args, lock_fd):
    require(state, "not_installed")
    require(0 <= args.port <= 65535, "invalid_port")
    root = layout.releases / state["current"]
    _, _, files = inspect(root, state["current"])
    require(read(layout.paths["manager"]) == files[MANAGER], "managed_file_changed")
    directory(layout.workspace, create=not args.read_only)
    cmd = [sys.executable, *FLAGS, str(root / "launch.py"), "serve", "--data-dir",
           str(layout.workspace), "--port", str(args.port)]
    if not args.open:
        cmd.append("--no-open")
    if args.read_only:
        cmd.append("--read-only")
    if args.empty:
        cmd.append("--empty")
    # Keep the shared lock across exec. An active server must retain its code.
    os.set_inheritable(lock_fd, True)
    os.execv(sys.executable, cmd)


def execute(args):
    require(sys.platform == "linux" and sys.implementation.name == "cpython"
            and sys.version_info >= (3, 11), "requires_linux_cpython_311")
    os.umask(0o077)
    command = args.command
    if command in ("verify", "install", "upgrade"):
        source = package_root()
        package = inspect(source)
        if command == "verify":
            digest, version, content = package
            return {"verified": True, "version": version, "manifest_sha256": digest,
                    "files": len(content) - 1}
    layout = Layout()
    if command in ("install", "upgrade"):
        for path in (layout.root, layout.state, layout.paths["autostart"].parent):
            require(not path.is_relative_to(source) and not source.is_relative_to(path),
                    "package_overlaps_installation")
    if command in ("status", "uninstall") and not directory(layout.state):
        return {"installed": False}
    shared = command in ("status", "serve")
    with layout.lock(shared) as fd:
        if shared:
            require(read(layout.pending) is None, "recovery_required")
        else:
            layout.settle()
        old = layout.get()
        if command == "serve":
            return serve(layout, old, args, fd)
        status = layout.summary(old)
        if command in ("status", "recover"):
            return status
        if command == "uninstall":
            layout.switch(old, None)
            return {"installed": False, "workspace_preserved": True}
        if command == "rollback":
            require(old and old["previous"], "no_previous_build")
            new = dict(old, current=old["previous"], previous=old["current"])
            layout.switch(old, new)
        else:
            new = activate(layout, args, old, package)
        return {**layout.summary(new), "changed": old != new}


def main():
    parser = argparse.ArgumentParser(description="Verid · Linux per-user installation")
    parser.add_argument("--version", action="version", version="Verid installer " + VERSION)
    actions = parser.add_subparsers(dest="command", required=True)
    for name in ("verify", "install", "upgrade", "status", "rollback", "recover", "uninstall", "serve"):
        sub = actions.add_parser(name)
        if name in ("install", "upgrade"):
            sub.add_argument("--desktop", action=argparse.BooleanOptionalAction, default=None,
                             help="Register an application menu entry")
            sub.add_argument("--autostart", action=argparse.BooleanOptionalAction, default=None,
                             help="Start Verid and open its UI at graphical login")
        if name == "serve":
            sub.add_argument("--open", action=argparse.BooleanOptionalAction, default=False,
                             help="Open the browser, off by default")
            sub.add_argument("--port", type=int, default=0)
            mode = sub.add_mutually_exclusive_group()
            mode.add_argument("--empty", action="store_true")
            mode.add_argument("--read-only", action="store_true")
    args = parser.parse_args()
    try:
        print(json.dumps(execute(args), sort_keys=True))
        return 0
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        reason = str(exc) if isinstance(exc, InstallError) else type(exc).__name__
        print("Verid installation failed · " + reason, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
