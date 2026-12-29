"""A bounded, inspectable study archive. Verification never imports archive code."""
from __future__ import annotations

import io
import json
import re
import struct
import subprocess
import time
import zipfile

from . import __version__
from .calculation import chart, check_result
from .integrity import validate_history
from .ledger import Problem, ZERO, canonical, sha
from .report import html_report
from .review import find, project
from .service import MAX_CLAIMS, MAX_EXPORT, MAX_FILES, MAX_RUNS, source_hash
from .standards import crate, original, prov

FORMAT = "verid-evidence/1"
# Checked writers (including released 0.1.17, independent of the running version) for this format. A version match never skips reconstruction.
CHECKED_WRITERS = tuple(f"0.1.{patch}" for patch in range(18))
NOTICE = """Verid · TechABJ · zeruik@qq.com
This package records a local review. It does not grant rights to third-party works.
For each original see evidence.json, including origin, license label and source.
Verid's built-in examples are original synthetic training materials.
A reviewer-supplied label is a declaration, not an authenticity check.
Treat originals as untrusted. Do not run code from an archive you receive.
"""
START = """Verid · Offline evidence review / 离线证据审查

Open report.html locally. No network or additional reader is needed for that report.
解压可信来源的证据包后，在本地打开 report.html。无需联网。请勿运行收到的附件或源码。
Use an installed, trusted Verid release to check the original ZIP without extracting it.
使用可信的本机安装核验原 ZIP，勿把包内代码加入 Python 路径。

    python -I -m verid verify study.zip
    python -I -m verid verify study.zip --replay

Replay explicitly authorizes running the installed recipe on synthetic inputs.
复算需显式授权，只运行本机配方，并检查代码摘要。归档中的代码只作为记录。
Numbers refer to the table with its header. The first observation is row 2.
Difference is treatment mean minus control mean. Numerics, links and integrity are separate checks.
Original values and corrections are separate. Missing dependencies and human judgments remain visible.
No signature or trusted timestamp is implied. Check the archive digest out of band.

evidence.json · current study graph and revision history
events.json · study events only, with anchors to the local ledger
originals/ · original bytes, named by file ID, plus previews in previews/
sources/ · exact stored parser and analysis code, grouped by code digest
runs/ · isolated results, exact fractions, charts and environments when present
ro-crate-metadata.json · RO-Crate mapping
provenance.provn · PROV-N subset
manifest.json · SHA-256 and size of every other archive member
"""
SAFE = re.compile(r"[a-zA-Z0-9_][a-zA-Z0-9._/-]{0,220}\Z")


def valid_path(name):
    return isinstance(name, str) and SAFE.fullmatch(name) and all(
        part and part not in (".", "..") and not part.endswith(".")
        for part in name.split("/")
    )


def expect(ok, code="bundle_invalid"):
    if not ok:
        raise Problem(code, 409)


def _payload(state, events, get, *, producer=__version__):
    parts = {}
    size = 0

    def add(name, raw):
        nonlocal size
        expect(valid_path(name))
        if name in parts:
            expect(parts[name] == raw)
            return
        size += len(raw)
        if size > MAX_EXPORT or len(parts) >= 3000:
            raise Problem("export_limit", 413)
        parts[name] = raw

    def sources(obj, prefix, digest):
        group = {}
        for k, key in obj.items():
            if k.startswith(prefix):
                rel = k.removeprefix(prefix)
                expect(rel in ("verid/formats.py", "verid/isolation/__init__.py",
                               "verid/analysis.py", "verid/worker.py"))
                group[rel] = get(key)
                add(f"sources/{digest}/{rel}", group[rel])
        expect(source_hash(group) == digest, "code_mismatch")

    add("START.txt", START.encode())
    add("NOTICE.txt", NOTICE.encode())
    add("report.html", html_report(state, producer=producer))
    add("events.json", canonical(events))
    add("evidence.json", canonical(state))
    add("provenance.provn", prov(state))
    for file in state["files"]:
        objects = file["objects"]
        add(original(file), get(objects["original"]))
        add(f"previews/{file['id']}.json", get(objects["preview"]))
        sources(objects, "parser/", file["parser_sha256"])
    for run in state["runs"]:
        rid, objs = run["id"], run["objects"]
        for file, k in (("metrics.json", "output"), ("means.svg", "chart"), ("environment.json", "environment")):
            add(f"runs/{rid}/{file}", get(objs[k]))
        sources(objs, "source/", run["result"]["code_sha256"])
    add("ro-crate-metadata.json", canonical(crate(state, parts, producer=producer)))
    manifest = dict(format=FORMAT, version=producer,
                    files={name: dict(sha256=sha(raw), size=len(raw)) for name, raw in parts.items()})
    add("manifest.json", canonical(manifest))
    return parts


def pack(parts):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", allowZip64=False) as output:
        for p, content in sorted(parts.items()):
            entry = zipfile.ZipInfo(p, (1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            output.writestr(entry, content, compress_type=zipfile.ZIP_STORED)
    return stream.getvalue()


def export_bundle(db, state, *, verified=None):
    events = list(db.events(state["study"]["id"], through=state["revision"]))
    return pack(_payload(state, events, db.get if verified is None else verified.__getitem__))


def _members(raw):
    expect(isinstance(raw, bytes) and 22 <= len(raw) <= MAX_EXPORT + 2 * 1024 * 1024)
    # The canonical writer uses neither comments nor ZIP64. Limit the central directory
    # before ZipFile allocates an object for each entry in an untrusted archive.
    marker, disk, start, local, count, size, offset, comment = struct.unpack("<4s4H2IH", raw[-22:])
    expect(marker == b"PK\x05\x06" and disk == start == comment == 0)
    expect(local == count and 1 <= count <= 3000 and 46*count <= size <= (46+221)*count)
    expect(offset + size + 22 == len(raw))
    with zipfile.ZipFile(io.BytesIO(raw), "r") as archive:
        expect(len(archive.infolist()) == count and not archive.comment)
        total, parts, lower = 0, {}, set()
        for info in archive.infolist():
            path = info.filename
            expect(valid_path(path) and path.lower() not in lower and path == info.orig_filename)
            expect(info.compress_type == zipfile.ZIP_STORED and info.flag_bits == 0
                   and info.compress_size == info.file_size and info.external_attr >> 16 == 0o100644)
            total += info.file_size
            expect(total <= MAX_EXPORT)
            lower.add(path.lower())
            parts[path] = archive.read(info)
    expect(pack(parts) == raw, "noncanonical_archive")
    return parts


def _check_events(events):
    expect(type(events) is list and 1 <= len(events) <= 20000)
    validate_history(events)
    sid = events[0]["seq"]
    if sid == 1:
        expect(events[0]["prev"] == ZERO, "event_corrupt")
    prev, previous = None, 0
    for event in events:
        seq = event["seq"]
        expect(type(seq) is int and seq > previous and event["study"] == sid)
        digest = sha(canonical({k: v for k, v in event.items() if k != "digest"}))
        expect(event["digest"] == digest, "event_corrupt")
        if seq == previous + 1 and prev:
            expect(event["prev"] == prev, "event_corrupt")
        prev, previous = digest, seq
    return True


class Receipt:
    """Optional, per-invocation diagnostics. Never serialize paths or child output."""
    def __init__(self):
        self.steps = []
        self.started = time.monotonic_ns()
        self.archive = None

    def mark(self, phase, item=None):
        self.finish()
        self.started = time.monotonic_ns()
        step = {"phase": phase}
        if type(item) is int:
            step["id"] = item
        self.steps.append(step)

    def finish(self, error=None):
        if self.steps and "ms" not in self.steps[-1]:
            step = self.steps[-1]
            step["ms"] = (time.monotonic_ns() - self.started) // 1_000_000
            step["status"] = error or "ok"

    def summary(self, error=None):
        self.finish(error)
        return dict(format="verid-check/1", archive_sha256=self.archive, steps=self.steps,
                    status=error or (self.steps[-1]["status"] if self.steps else "ok"))


def _verify(raw, replay, compatible, trace):
    from .analysis import AnalysisError, code_digest, run_analysis
    from .formats import DocumentError, _ISOLATION, parse_document, parser_sources

    trace.mark("container")
    parts = _members(raw)
    trace.mark("manifest")
    manifest = json.loads(parts["manifest.json"])
    # Rebuild the exact old footer and crate, never import a renderer from the ZIP.
    producer = manifest["version"]
    expect(manifest["format"] == FORMAT and producer in (*CHECKED_WRITERS, __version__), "bundle_version")
    expect(set(manifest["files"]) == set(parts) - {"manifest.json"})
    objects = {}
    for name, info in manifest["files"].items():
        data = parts[name]
        key = sha(data)
        expect(key == info["sha256"] and info["size"] == len(data), "checksum_mismatch")
        objects[key] = data
    trace.mark("ledger")
    events = json.loads(parts["events.json"])
    expect(canonical(events) == parts["events.json"])
    _check_events(events)
    state = json.loads(parts["evidence.json"])
    expect(len(state["files"]) <= MAX_FILES and len(state["runs"]) <= MAX_RUNS
           and len(state["claims"]) <= MAX_CLAIMS)
    trace.mark("graph")
    rebuilt = project(events, state["recipe_sha256"])
    expect(canonical(rebuilt) == parts["evidence.json"], "graph_mismatch")
    ids = {n["id"] for n in state["graph"]["nodes"]}
    expect(len(ids) == len(state["graph"]["nodes"]))
    expect(all(link["source"] in ids and link["target"] in ids for link in state["graph"]["links"]),
           "graph_mismatch")
    tables = {}
    historical_parsers = []
    parser_sha = source_hash(parser_sources())
    for f in state["files"]:
        trace.mark("original", f["id"])
        raw_file = parts[original(f)]
        expect(len(raw_file) == f["size"] and sha(raw_file) == f["objects"]["original"])
        stored = parts[f"previews/{f['id']}.json"]
        parsed = json.loads(stored)
        if f["parser_sha256"] != parser_sha:
            historical_parsers.append(f["id"])
        else:
            trace.mark("parse", f["id"])
            try:
                preview = parse_document(f["name"], raw_file)
            except DocumentError as exc:
                cause = exc.__context__
                if isinstance(cause, subprocess.TimeoutExpired):
                    raise Problem("parser_timeout", 503) from exc
                if isinstance(cause, OSError):
                    raise Problem("parser_start_failed", 503) from exc
                if str(exc) == _ISOLATION:
                    raise Problem("parser_unavailable", 503) from exc
                raise Problem("parser_rejected", 409) from exc
            expect(canonical(preview) == stored, "preview_mismatch")
        expect(parsed["kind"] == f["kind"] and parsed["metadata"] == f["metadata"]
               and parsed["warnings"] == f["warnings"] and type(parsed["table"]) is list
               and max(len(parsed["table"])-1, 0) == f["rows"])
        expect(bool(parsed["table"]) == (f["kind"] in ("csv", "xlsx")))
        if parsed["table"]:
            expect(sha(canonical(parsed["table"])) == f["table_sha256"], "input_mismatch")
            tables[f["id"]] = parsed["table"]
    if state.get("statistics"):
        from .stat_records import check_table
        expect(producer not in ("0.1.0", "0.1.1", "0.1.2", "0.1.3", "0.1.4", "0.1.5", "0.1.6"), "bundle_version")
        for stat in state["statistics"]:
            trace.mark("numeric", stat["id"])
            expect(stat["file"] not in historical_parsers, "parser_unavailable")
            check_table(stat, tables[stat["file"]])
    replayed, skipped, approved = [], [], []
    for r in state["runs"]:
        trace.mark("numeric", r["id"])
        file = find(state["files"], r["file"])
        expect(file["origin"] == "synthetic" and file["objects"]["original"] == r["raw_sha256"])
        result, refs, table = r["result"], r["objects"], tables[r["file"]]
        output = check_result(table, result)
        expect(objects[refs["output"]] == canonical(output), "output_mismatch")
        trace.mark("chart", r["id"])
        expect(objects[refs["chart"]] == chart(result), "chart_mismatch")
        expect(objects[refs["environment"]] == canonical(result["environment"]), "environment_mismatch")
        if replay:
            if code_digest() != result["code_sha256"] or file["id"] in historical_parsers:
                skipped.append(r["id"])
            else:
                approved.append((r["id"], table, result["output_sha256"]))
    # Reject any inconsistency in the entire snapshot before running even a trusted
    # local recipe. A strict multi-run replay is all-or-nothing for compatibility.
    trace.mark("render")
    expect(parts == _payload(rebuilt, events, objects.__getitem__, producer=producer), "report_mismatch")
    trace.mark("compatibility")
    if skipped and not compatible:
        raise Problem("code_mismatch", 409)
    for rid, table, output_sha in approved:
        trace.mark("replay", rid)
        try:
            repeated = run_analysis(table, approved=True)
        except AnalysisError as exc:
            code = "start_failed" if isinstance(exc.__context__, OSError) else exc.code
            raise Problem("replay_" + code, 503) from exc
        expect(output_sha == repeated["output_sha256"], "replay_mismatch")
        replayed.append(rid)
    gaps = {group: sum(x["status"] == "missing" for x in state[group])
            for group in ("claims", "requirements", "mirrors")}
    if state.get("statistics"):
        gaps["statistics"] = sum(s["status"] == "missing" for s in state["statistics"])
    trace.finish()
    return dict(archive_sha256=trace.archive, members=len(parts), objects=len(objects),
                originals=len(state["files"]), claims=len(state["claims"]),
                conflicts=sum(c["status"] in ("conflict", "unit_conflict") for c in state["claims"]),
                unit_conflicts=sum(c["status"] == "unit_conflict" for c in state["claims"]),
                within_source_checks=len(state["consistency"]),
                missing=sum(gaps.values()), gaps=gaps, historical_parser_files=historical_parsers,
                statistics_checked=len(state.get("statistics", [])),
                statistic_conflicts=sum(s["status"] == "conflict" for s in state.get("statistics", [])),
                numeric_runs=len(state["runs"]), sensitivity_runs=len(state["runs"]),
                replayed=len(replayed), replayed_ids=replayed, incompatible_ids=skipped,
                graph_edges=len(state["graph"]["links"]), report_rebuilt=True)


def verify_bundle(raw, *, replay=False, compatible=False, receipt=None, expected_sha256=None):
    trace = receipt if receipt is not None else Receipt()
    try:
        trace.mark("identity")
        expect(type(raw) is bytes and len(raw) <= MAX_EXPORT + 2 * 1024 * 1024)
        trace.archive = sha(raw)
        if expected_sha256 is not None:
            expect(type(expected_sha256) is str and re.fullmatch("[0-9a-fA-F]{64}", expected_sha256)
                   and trace.archive == expected_sha256.lower(), "archive_identity_mismatch")
        return _verify(raw, replay is True, compatible is True, trace)
    except Problem as exc:
        trace.finish(exc.code)
        raise
    except (ValueError, KeyError, IndexError, TypeError, ArithmeticError, AttributeError, OSError,
            RuntimeError, RecursionError, zipfile.BadZipFile, EOFError) as exc:
        trace.finish("bundle_invalid")
        raise Problem("bundle_invalid", 409) from exc
