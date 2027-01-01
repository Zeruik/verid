"""CLI, portable deployment entry point and offline verification."""
from __future__ import annotations

import argparse
import errno
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import stat
import sys
import threading
import webbrowser

from . import __version__
from .bundle import Receipt, verify_bundle
from .ledger import Ledger, Problem, sha
from .server import LocalServer
from .service import MAX_EXPORT, initialize, perform


def parser():
    root = argparse.ArgumentParser(prog="verid", description="Verid · local research evidence review")
    root.add_argument("--version", action="version", version="Verid " + __version__)
    subs = root.add_subparsers(dest="command")
    for name, message in (
        ("serve", "Open a loopback workbench. The first database starts with synthetic fixtures."),
        ("check", "Check local objects and the append-only study ledger."),
        ("updates", "Optionally check the public stable release. Never downloads an update."),
        ("backup", "Copy the database into a new backup file and verify it."),
        ("restore", "Restore a trusted Verid backup to a new database only."),
        ("export", "Export a study up to a chosen revision, with all its originals and notes."),
        ("reconcile", "Check two pinned statistics against their original tables by an explicit key."),
        ("impact", "Recompute a recorded statistic against a new active source in the same study."),
        ("compare", "Compare a past revision with the current head of the same study."),
        ("sample-review", "Recheck synthetic CSV selection and chart evidence / 核验合成表筛选与图表。"),
        ("check-brief", "Inspect selected flags or compare with a separately authorized measurement package."),
        ("check-tree", "Inspect a branching report history and optionally replay authorized packages."),
        ("check-chain", "Check ordered report links without originals or replay."),
        ("check-link", "Inspect a report link and optionally replay authorized packages."),
        ("check-lab", "Replay a private measurement snapshot with both embedded synthetic originals."),
        ("check-impact", "Verify a review against two separately authorized synthetic originals."),
        ("check-stat", "Recompute a synthetic column mean or variance with a separate digest."),
        ("check-mean", "Check a synthetic column claim offline with a separate digest."),
        ("verify", "Verify an evidence ZIP. Archived code is never executed."),
        ("sample", "Create a fresh synthetic database and run the fixed recipe once."),
    ):
        sub = subs.add_parser(name, help=message, description=message)
        if name == "updates":
            sub.add_argument("--allow-network", action="store_true",
                             help="Allow one HTTPS request to the project's public GitHub release API")
        if name == "sample-review":
            from . import sample_review
            sample_review.options(sub)
            continue
        if name == "check-brief":
            sub.add_argument("brief", type=Path)
            sub.add_argument("--compare-brief", nargs=2, metavar=("FILE", "SHA256"))
            sub.add_argument("--expect-sha256", required=True)
            sub.add_argument("--approve", action="store_true", required=True)
            sub.add_argument("--package", type=Path)
            sub.add_argument("--package-sha256")
            sub.add_argument("--approve-originals", action="store_true")
            continue
        if name == "check-tree":
            sub.add_argument("--edge", nargs=2, metavar=("FILE", "SHA256"), action="append", required=True)
            sub.add_argument("--package", type=Path, action="append", default=[])
            sub.add_argument("--approve-originals", action="store_true")
            sub.add_argument("--approve", action="store_true", required=True)
            continue
        if name == "check-chain":
            sub.add_argument("--edge", nargs=2, metavar=("FILE", "SHA256"), action="append", required=True)
            sub.add_argument("--approve", action="store_true", required=True)
            continue
        if name == "check-link":
            sub.add_argument("link", type=Path)
            sub.add_argument("--expect-sha256", required=True)
            sub.add_argument("--approve", action="store_true", required=True)
            sub.add_argument("--parent", type=Path)
            sub.add_argument("--child", type=Path)
            sub.add_argument("--approve-originals", action="store_true")
            continue
        if name == "check-lab":
            sub.add_argument("--previous", type=Path, help="Also compare a previous authorized package")
            sub.add_argument("--previous-sha256")
            sub.add_argument("--approve-previous", action="store_true")
            sub.add_argument("package", type=Path)
            sub.add_argument("--expect-sha256", required=True)
            sub.add_argument("--approve", action="store_true", required=True,
                             help="Approve both embedded originals, calibration and physical conversion")
            continue
        if name == "check-impact":
            sub.add_argument("--approve-cross", action="store_true",
                             help="Approve replay of the two claims and any reviewed physical conversion")
            for field in ("review", "original", "comparison"):
                sub.add_argument(field, type=Path)
            sub.add_argument("--expect-sha256", required=True)
            sub.add_argument("--approve", action="store_true", required=True)
            continue
        if name in ("check-mean", "check-stat"):
            sub.add_argument("source", type=Path)
            sub.add_argument("--expect-sha256", required=True)
            sub.add_argument("--source-table", type=Path, help="Also check a separately authorized synthetic CSV or XLSX")
            continue
        if name not in ("verify", "updates"):
            sub.add_argument("--data-dir", type=Path, default=Path(".local") / "verid",
                             help="Chosen private data directory, default .local/verid")
        if name == "check":
            sub.add_argument("--since", type=int, help="Previously verified global event number")
            sub.add_argument("--head", help="SHA-256 head recorded at that event. Verify additions only.")
        if name == "serve":
            sub.add_argument("--port", type=int, default=0, help="Loopback port, default random")
            sub.add_argument("--read-only", action="store_true", help="Allow viewing and export only")
            sub.add_argument("--no-open", action="store_true", help="Print the private URL without opening it")
            sub.add_argument("--control-stdin", action="store_true", help=argparse.SUPPRESS)
            sub.add_argument("--empty", action="store_true", help="Start a new database with a blank study")
        if name in ("export", "sample", "backup"):
            sub.add_argument("output", type=Path, help="New destination, never overwritten")
        if name in ("restore", "verify"):
            sub.add_argument("source", type=Path)
        if name == "restore":
            sub.add_argument("--expect-head", help="Require the independently retained event head before writing")
        if name == "reconcile":
            sub.add_argument("--calibration-file", type=int, help="Active calibration CSV file ID")
            sub.add_argument("--approve-calibrations", action="store_true",
                             help="Approve checking all same-name synthetic CSV versions in this study")
            sub.add_argument("--prior-package", metavar="SHA256", help="Optional full measurement package digest")
            sub.add_argument("--prior-review", metavar="SHA256",
                             help="Compare a prior cross-review digest, not a full package hash")
            sub.add_argument("--confirm-conversion", metavar="SHA256",
                             help="Approve the exact physical scale and inputs shown by the previous check")
            for option in ("study", "left", "right", "key-column"):
                sub.add_argument("--"+option, type=int, required=True)
            sub.add_argument("--approve", action="store_true", required=True)
        if name == "impact":
            for key in ("study", "stat", "current"):
                sub.add_argument("--" + key, required=True, type=int)
            sub.add_argument("--approve", action="store_true", required=True)
            sub.add_argument("--also", type=int, action="append", default=[],
                             help="Additional claim pinned to the same original (repeatable, local comparison only)")
            sub.add_argument("--target", type=int, help="Another same-study file version ID (default active)")
            sub.add_argument("--key-column", type=int, help="Explicit stable key column (1-based, exact text)")
            sub.add_argument("--assume-unit", action="store_true", help="Assume only the primary claim unit for matching claims when the new file has none")
        if name in ("compare", "export"):
            sub.add_argument("--study", type=int, required=True)
            sub.add_argument("--at-revision", type=int, required=name == "compare",
                             help="An event number belonging to this study")
        if name == "export":
            sub.add_argument("--include-originals", action="store_true", required=True)
        if name == "verify":
            sub.add_argument("--attempt", type=Path, metavar="NEW.jsonl",
                             help="Save private phase checkpoints to a new file. Requires --expect-sha256.")
            sub.add_argument("--receipt", action="store_true", help="Include local phase timings and safe error codes")
            sub.add_argument("--expect-sha256", help="Require this independently obtained archive digest before parsing")
            mode = sub.add_mutually_exclusive_group()
            mode.add_argument("--replay", action="store_true", help="Approve replay of every run, require matching code")
            mode.add_argument("--replay-compatible", action="store_true",
                              help="Approve compatible runs and list skipped historical IDs")
        if name == "sample":
            sub.add_argument("--approve", action="store_true", required=True,
                             help="Approve one isolated analysis of built-in synthetic data")
    return root


def write_new(path, content):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0), 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(content)


def read_regular(source, limit):
    try:
        info = source.lstat()
        if (not stat.S_ISREG(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400):
            raise Problem("archive_not_regular")
        if info.st_size > limit:
            raise Problem("bundle_too_large")
        with source.open("rb") as stream:
            opened = os.fstat(stream.fileno())
            if not os.path.samestat(info, opened):
                raise Problem("archive_changed")
            raw = stream.read(limit + 1)
            after = os.fstat(stream.fileno())
        if (len(raw) != info.st_size or after.st_size != len(raw)
                or info.st_mtime_ns != after.st_mtime_ns or not os.path.samestat(after, source.lstat())):
            raise Problem("archive_changed")
    except FileNotFoundError as exc:
        raise Problem("archive_missing") from exc
    except PermissionError as exc:
        raise Problem("archive_access_denied") from exc
    except OSError as exc:
        if exc.errno in (errno.ENOSPC, errno.ENOMEM, errno.EMFILE, errno.ENFILE):
            raise Problem("archive_resource_limit") from exc
        raise Problem("archive_read_failed") from exc
    return raw


class Attempt(Receipt):
    """One exclusive, local attempt. Never retry a worker when the sink fails."""

    def __init__(self, stream):
        super().__init__()
        self.stream = stream
        self.digest = hashlib.sha256()
        self.failed = False

    def record(self, **fields):
        data = (json.dumps(fields, separators=(",", ":"), ensure_ascii=True) + "\n").encode("ascii")
        try:
            # A complete terminal line is the viewer's commit marker. Keep its
            # closing brace and newline until sync succeeds, so even a generic
            # JSON reader cannot parse the pending payload as a success.
            terminal = "end" in fields
            payload = data
            if terminal:
                # Hash the exact bytes before the final comma. This detects
                # accidental mixing of records, not authorship or permission.
                payload = data[:-2]
                self.digest.update(payload)
                payload += b',"commit_sha256":"' + self.digest.hexdigest().encode("ascii") + b'"'
            else:
                self.digest.update(data)
            if self.stream.write(payload) != len(payload):
                raise OSError
            os.fsync(self.stream.fileno())
            if terminal and self.stream.write(data[-2:]) != 2:
                raise OSError
        except OSError as exc:
            self.failed = True
            raise Problem("attempt_write_failed") from exc

    def mark(self, phase, item=None):
        import time
        super().mark(phase, item)
        prior = self.steps[-2]["ms"] if len(self.steps) > 1 else None
        self.record(step=len(self.steps), phase=phase, item=item, prior_ms=prior,
                    observed=self.archive if phase == "container" else None)
        self.started = time.monotonic_ns()

    def complete(self, error=None, result=None):
        self.finish(error)
        self.record(end=len(self.steps), status=error or "ok", observed=self.archive,
                    last_ms=self.steps[-1]["ms"] if self.steps else None,
                    replayed=result["replayed_ids"] if result is not None else None,
                    skipped=result["incompatible_ids"] if result is not None else None)


def verify_attempt(args):
    import re
    digest = args.expect_sha256 or ""
    if not re.fullmatch("[0-9a-fA-F]{64}", digest):
        raise Problem("attempt_digest_required")
    path = args.attempt
    if path.suffix.lower() != ".jsonl" or path.absolute() == args.source.absolute():
        raise Problem("attempt_path")
    if os.name == "nt":
        reserved = os.path.isreserved(path) if hasattr(os.path, "isreserved") else path.is_reserved()
        if reserved or ":" in path.name:
            raise Problem("attempt_path")
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0), 0o600)
    except FileExistsError as exc:
        raise Problem("attempt_exists") from exc
    except OSError as exc:
        raise Problem("attempt_create_failed") from exc
    with os.fdopen(fd, "wb", buffering=0) as stream:
        trace = args.trace = Attempt(stream)
        mode = "strict" if args.replay else "compatible" if args.replay_compatible else "inspect"
        trace.record(format="verid-attempt/2", version=__version__, platform=sys.platform,
                     python=sys.version.split()[0], expected=digest.lower(), mode=mode)
        try:
            result = verify_source(args, trace)
        except KeyboardInterrupt:
            trace.complete("cancelled")
            raise
        except Problem as exc:
            if not trace.failed:
                trace.complete(exc.code)
            raise
        trace.complete(result=result)
        return result


def verify_source(args, trace):
    trace.mark("read")
    raw = read_regular(args.source, MAX_EXPORT + 2 * 1024 * 1024)
    result = verify_bundle(raw, replay=args.replay or args.replay_compatible,
                           compatible=args.replay_compatible, receipt=trace,
                           expected_sha256=args.expect_sha256)
    if args.receipt:
        result["receipt"] = trace.summary()
    return result


def execute(args):
    if args.command == "sample-review":
        from . import sample_review
        return sample_review.run(args, read_regular)
    if args.command == "check-brief":
        from .measurement import BRIEF_LIMIT, LIMIT, check_brief
        raw = read_regular(args.brief, BRIEF_LIMIT)
        digest = args.expect_sha256.lower()
        comparison = None
        if args.compare_brief:
            name, other = args.compare_brief
            comparison = (read_regular(Path(name), BRIEF_LIMIT), other.lower())
        result = check_brief(raw, digest, comparison=comparison)
        if args.package or args.package_sha256 is not None or args.approve_originals:
            if not (args.package and args.package_sha256 and args.approve_originals):
                raise Problem("consent_required", 403)
            if result["scope"]["conflicts"]:
                raise Problem("brief_conflict")
            return check_brief(raw, digest, read_regular(args.package, LIMIT), args.package_sha256.lower(),
                               approved=True, comparison=comparison)
        return result
    if args.command == "check-tree":
        from .measurement import LINK_LIMIT, LIMIT, check_tree
        if len(args.edge) > 32:
            raise Problem("tree_count")
        if args.package and not args.approve_originals:
            raise Problem("consent_required", 403)
        if len(args.package) > 8:
            raise Problem("tree_size")
        items = [read_regular(Path(name), LINK_LIMIT) for name, _ in args.edge]
        anchors = [digest.lower() for _, digest in args.edge]
        tree = check_tree(items, anchors)
        if not args.package:
            return tree
        packages = []
        for name in args.package:
            packages.append(read_regular(name, LIMIT))
            if sum(map(len, packages)) > 2 * LIMIT:
                raise Problem("tree_size")
        return check_tree(items, anchors, packages, approved=True)
    if args.command == "check-chain":
        from .measurement import LINK_LIMIT, check_chain
        if len(args.edge) > 32:
            raise Problem("link_limit")
        chain = check_chain([(read_regular(Path(name), LINK_LIMIT), digest.lower()) for name, digest in args.edge])
        if not chain["connected"]:
            raise Problem("link_mismatch_at_" + str(chain["mismatch_at"]))
        return chain
    if args.command == "check-link":
        from .measurement import LIMIT, LINK_LIMIT, check_link
        if (args.parent or args.child) and not args.approve_originals:
            raise Problem("consent_required", 403)
        raw = read_regular(args.link, LINK_LIMIT)
        digest = args.expect_sha256.lower()
        check_link(raw, digest)
        return check_link(raw, digest, read_regular(args.parent, LIMIT) if args.parent else None,
                          read_regular(args.child, LIMIT) if args.child else None, approved=args.approve_originals)
    if args.command == "check-lab":
        from .measurement import LIMIT, verify_lab
        result = verify_lab(read_regular(args.package, LIMIT), args.expect_sha256.lower(), approved=args.approve)
        if args.previous is not None or args.previous_sha256 is not None or args.approve_previous:
            from .measurement import compare_measurements
            if not (args.previous and args.previous_sha256 and args.approve_previous):
                raise Problem("consent_required", 403)
            old = verify_lab(read_regular(args.previous, LIMIT), args.previous_sha256.lower(), approved=True)
            result["previous_digest"] = old["digest"]
            result["changes"] = compare_measurements(old["review"], result["review"], old["checks"], result["checks"])
        return result
    if args.command == "check-impact":
        from .impact import verify_review
        from .formats import MAX_BYTES
        raw = read_regular(args.review, 65536)
        return verify_review(raw, args.expect_sha256.lower(),
                             [(f.suffix.lower(), read_regular(f, MAX_BYTES)) for f in (args.original, args.comparison)],
                             approve_cross=args.approve_cross)
    if args.command == "updates":
        from .updates import check_update
        return check_update(__version__, consent=args.allow_network)
    if args.command == "verify":
        if getattr(args, "attempt", None) is not None:
            return verify_attempt(args)
        args.trace = Receipt()
        return verify_source(args, args.trace)
    if args.command in ("check-mean", "check-stat"):
        from .column import FORMAT, LIMIT, inspect_column
        raw = read_regular(args.source, LIMIT)
        result = inspect_column(raw.decode("ascii"), args.expect_sha256.lower())
        if args.command == "check-mean" and result["format"] != FORMAT:
            raise Problem("expected_mean")
        result["source_checked"] = False
        if args.source_table is not None:
            from .column import check_original
            from .formats import MAX_BYTES
            check_original(result, args.source_table.suffix.lower(), read_regular(args.source_table, MAX_BYTES))
            result["source_checked"] = True
        return result
    path = args.data_dir.absolute() / "verid.sqlite3"
    if args.command == "serve":
        if not 0 <= args.port <= 65535:
            raise Problem("invalid_port")
        initialize(path, empty=args.empty, readonly=args.read_only)
        with LocalServer(path, port=args.port, readonly=args.read_only) as server:
            print("Verid " + __version__ + " · Local only. Ctrl+C stops the server.", flush=True)
            if args.no_open or not webbrowser.open(server.url):
                print("Private link, do not share\n" + server.url, flush=True)
            if args.control_stdin:
                def stop_on_eof():
                    try:
                        while sys.stdin.readline().strip().lower() not in ("", "stop"):
                            pass
                    finally:
                        server.shutdown()
                threading.Thread(target=stop_on_eof, daemon=True).start()
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
        return
    if args.command in ("check", "backup"):
        with Ledger(path, readonly=True) as db:
            if args.command == "backup":
                return db.backup(args.output)
            with db.transaction():
                if args.since is not None or args.head is not None:
                    return db.verify_since(args.since, args.head)
                return db.verify()
    if args.command == "restore":
        with Ledger(args.source, readonly=True) as db, db.transaction():
            checked = db.verify()
            if args.expect_head is not None and args.expect_head != checked["head"]:
                raise Problem("anchor_mismatch", 409)
            return db.backup(path)
    if args.command == "reconcile":
        from .impact import reconcile
        return reconcile(path, dict(study=args.study, left=args.left, right=args.right,
                                    key_column=args.key_column, consent=args.approve,
                                    calibration_file=args.calibration_file, prior_package=args.prior_package,
                                    approve_calibrations=args.approve_calibrations,
                                    confirm_conversion=args.confirm_conversion, prior_review=args.prior_review))
    if args.command == "impact":
        from .impact import impact
        return impact(path, dict(study=args.study, stat=args.stat, current=args.current, also=args.also,
                                 consent=args.approve, target=args.target, key_column=args.key_column, assume_unit=args.assume_unit))
    if args.command == "compare":
        state = perform(path, "state", {"study": args.study}, readonly=True)
        return perform(path, "history", dict(study=args.study, revision=state["revision"],
                                             at_revision=args.at_revision), readonly=True)
    if args.output.exists():
        raise Problem("destination_exists")
    if args.command == "sample":
        if path.exists():
            raise Problem("destination_exists")
        sid = initialize(path)
        state = perform(path, "state", {"study": sid})
        data_id = next(f["id"] for f in state["files"] if f["name"] == "observations.csv")
        run = perform(path, "run", dict(study=sid, revision=state["revision"],
                                        file=data_id, approved=args.approve))
        if run["outcome"].get("failed"):
            raise Problem(run["outcome"]["code"])
        state = run["state"]
    else:
        sid = args.study
        state = perform(path, "state", {"study": sid}, readonly=True)
    options = dict(study=sid, revision=state["revision"], consent=True)
    if getattr(args, "at_revision", None) is not None:
        options["at_revision"] = args.at_revision
    archive = perform(path, "export", options, readonly=True)
    validation = verify_bundle(archive)
    write_new(args.output, archive)
    return validation


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    args = parser().parse_args(argv or ["serve"])
    try:
        result = execute(args)
        if args.command == "sample-review":
            print(json.dumps(result, ensure_ascii=True, sort_keys=True, indent=2))
            return 2 if result["hold"] else 0
        if result is not None:
            print(json.dumps(result, ensure_ascii=True, sort_keys=True, indent=2))
        return 0
    except KeyboardInterrupt:
        if getattr(args, "command", None) != "verify":
            raise
        if getattr(args, "receipt", False) and hasattr(args, "trace"):
            print(json.dumps(args.trace.summary("cancelled"), sort_keys=True), file=sys.stderr)
        else:
            print("Verid · cancelled", file=sys.stderr)
        return 130
    except (Problem, OSError, sqlite3.Error, ValueError, webbrowser.Error) as exc:
        code = exc.code if isinstance(exc, Problem) else type(exc).__name__
        # A failed diagnostic sink is not a failed research step. In particular,
        # the last replay may already have returned before its final log flush.
        if code == "attempt_write_failed":
            print("Verid · attempt_write_failed", file=sys.stderr)
        elif getattr(args, "receipt", False) and hasattr(args, "trace"):
            print(json.dumps(args.trace.summary(code), sort_keys=True), file=sys.stderr)
        else:
            print(f"Verid · {code}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
