"""Offline, bounded Verid workload. See docs/PERFORMANCE.md for measurement scope."""

from __future__ import annotations

import argparse
import base64
from collections import defaultdict
from contextlib import contextmanager
import ctypes
import http.client
import json
import os
from pathlib import Path
import queue
import re
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).absolute().parents[1]
SCRATCH = ROOT / ".work" / "performance"
if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(ROOT))

from verid import __version__
from verid.bundle import verify_bundle
from verid.isolation import child_environment
from verid.ledger import Ledger, canonical, is_link, sha
from verid.review import make_graph
from verid.service import change, check_capacity, initialize, perform, projection

FORMAT = "verid-workload/1"
DATA = "observations.csv"
REPORT = "reported.csv"
HEADER = ["sample_id", "group", "value", "batch"]
DB = "verid.sqlite3"
STAMP = "synthetic.json"


class Invalid(ValueError):
    """Fixed diagnostics only. Never print a link, a credential or a user path."""


def require(ok, reason):
    if not ok:
        raise Invalid(reason)


def tag(name):
    if not re.fullmatch("[a-z0-9][a-z0-9_-]{0,31}", name):
        raise argparse.ArgumentTypeError("use a short lowercase label, never a path")
    return name


def safe(path):
    require(path.is_relative_to(ROOT) and not is_link(path)
            and path.resolve() == path, "unexpected_link")
    return path


def existing(path, limit):
    path = safe(path)
    require(path.is_file() and path.stat().st_nlink == 1 and path.stat().st_size <= limit,
            "missing_or_unsafe_file")
    return path.read_bytes()


def write_once(path, value):
    with safe(path).open("xb") as fp:
        fp.write(canonical(value) + b"\n")


def report_path(label):
    return safe(SCRATCH / ("report-" + label + ".json"))


@contextmanager
def workspace(args):
    require(ROOT.resolve() == ROOT and not is_link(ROOT), "linked_project")
    for folder in (ROOT / ".work", SCRATCH):
        safe(folder).mkdir(mode=0o700, exist_ok=True)
    if args.save:
        require(not report_path(args.save).exists(), "report_exists")
    name = args.reuse or args.keep
    if name:
        folder = safe(SCRATCH / ("study-" + name))
        if args.reuse:
            require(folder.is_dir() and {p.name for p in folder.iterdir()} == {STAMP, DB},
                    "unrecognized_workspace")
        else:
            require(not folder.exists(), "workspace_exists")
            folder.mkdir(mode=0o700)
        yield folder
    else:
        with tempfile.TemporaryDirectory(dir=SCRATCH, prefix="trial-") as trial:
            yield safe(Path(trial))


def digest(value):
    return sha(canonical(value))


def elapsed(ns):
    return round(ns / 1_000_000, 4)


def measure(once, key, fn):
    cpu, start = time.process_time_ns(), time.perf_counter_ns()
    result = fn()
    once[key] = {"wall_ms": elapsed(time.perf_counter_ns() - start),
                 "parent_cpu_ms": elapsed(time.process_time_ns() - cpu)}
    return result


def synthetic(rows, claims):
    table = [HEADER]
    for i in range(rows // 2):
        for shift, group in ((0, "control"), (2, "treatment")):
            table.append([f"{group[0].upper()}{i + 1:05d}", group,
                          str(8 + i % 5 + shift), f"B{i % 8}"])
    old = table.copy()
    old[rows // 2] = list(old[rows // 2])
    old[rows // 2][2] = str(int(old[rows // 2][2]) + 1)
    expected = dict(control_mean=10, treatment_mean=12, difference=2,
                    control_n=rows // 2, treatment_n=rows // 2)
    statements = [["statement", "metric", "value", "unit"]]
    for i in range(claims):
        metric = tuple(expected)[i % len(expected)]
        value = expected[metric] + int(i % 7 == 0)
        if metric.endswith("_n"):
            number, unit = str(value), "count"
        elif i % 2:
            number, unit = f"0.{value:03}", "s"
        else:
            number, unit = str(value), "ms"
        statements.append([f"S{i + 1:03d}", metric, number, unit])
    return old, table, statements, expected


def csv_bytes(table):
    return "".join(",".join(row) + "\n" for row in table).encode("ascii")


def material(name, table):
    return dict(name=name, data=base64.b64encode(csv_bytes(table)).decode("ascii"),
                source="Verid synthetic workload", origin="synthetic", license="synthetic",
                consent=True, unit="ms" if name == DATA else "unknown")


def seed(path, inputs, once):
    old, table, statements, _ = inputs
    sid = measure(once, "initialize_empty", lambda: initialize(path, empty=True))
    first = measure(once, "import_old", lambda: perform(path, "import", dict(
        study=sid, revision=sid, files=[material(DATA, old)])))
    second = measure(once, "import_current_and_claims", lambda: perform(path, "import", dict(
        study=sid, revision=first["state"]["revision"],
        files=[material(DATA, table), material(REPORT, statements)])))
    file_id, source = second["outcome"]["files"]

    # Bulk fixture setup uses the application's event validation and object store.
    # Each batch shares a stable source set. Never report it as interactive latency.
    def batch_claims():
        with Ledger(path) as db, db.transaction(write=True):
            state = projection(db, sid)
            for row, (label, metric, value, unit) in enumerate(statements[1:], 2):
                change(db, state, "claim", dict(title="Statement " + label, metric=metric,
                       value=value, unit=unit, source_id=source, dataset=DATA,
                       locator=f"row {row}, column 3"))
            check_capacity(db, sid)
            return db.revision(sid)

    cut = measure(once, "seed_claims", batch_claims)
    result = measure(once, "approved_run", lambda: perform(path, "run", dict(
        study=sid, revision=cut, file=file_id, approved=True)))
    require("run" in result["outcome"], "approved_analysis_failed")

    def batch_reviews():
        with Ledger(path) as db, db.transaction(write=True):
            state = projection(db, sid)
            for claim in state["claims"]:
                for status in ("open", "contested" if claim["status"] == "conflict" else "reviewed"):
                    change(db, state, "review", dict(claim=claim["id"], review=status,
                           reason="Synthetic review " + status))
            check_capacity(db, sid)

    measure(once, "seed_reviews", batch_reviews)


def windows_handle(child):
    return ctypes.c_void_p(int(child._handle)) if child else ctypes.c_void_p(-1)


def windows_peak(child=None):
    class Counters(ctypes.Structure):
        _fields_ = [("size", ctypes.c_uint32), ("faults", ctypes.c_uint32),
                    ("peak", ctypes.c_size_t), ("other", ctypes.c_size_t * 7)]

    counters = Counters()
    size = counters.size = ctypes.sizeof(counters)
    try:
        ok = ctypes.windll.kernel32.K32GetProcessMemoryInfo(
            windows_handle(child), ctypes.byref(counters), size)
        return counters.peak if ok else None
    except (OSError, AttributeError):
        return None


def own_peak():
    if sys.platform == "win32":
        return windows_peak()
    import resource
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024


def cpu_clock(child):
    """Read CPU time only for the one local server created by this tool."""
    if sys.platform == "win32":
        def read():
            fields = [ctypes.c_uint64() for _ in range(4)]
            ok = ctypes.windll.kernel32.GetProcessTimes(
                windows_handle(child), *(ctypes.byref(t) for t in fields))
            return (fields[2].value + fields[3].value) * 100 if ok else None
        return read
    try:
        key = ctypes.c_int()
        if not ctypes.CDLL(None).clock_getcpuclockid(child.pid, ctypes.byref(key)):
            return lambda: time.clock_gettime_ns(key.value)
    except (AttributeError, OSError):
        pass
    return lambda: None


def stop(child):
    if child.stdin and not child.stdin.closed:
        child.stdin.close()  # --control-stdin shuts the foreground server down at EOF.
    if sys.platform == "win32":
        code = child.wait(timeout=12)
        require(code == 0, "server_exit")
        return None
    end = time.monotonic() + 12
    while time.monotonic() < end:
        pid, code, usage = os.wait4(child.pid, os.WNOHANG)
        if pid:
            child.returncode = os.waitstatus_to_exitcode(code)
            require(child.returncode == 0, "server_exit")
            return usage.ru_maxrss * 1024
        time.sleep(0.025)
    raise Invalid("server_stop_timeout")


@contextmanager
def running(path, resources, once):
    argv = [sys.executable, "-I", "-B", "-S", "-X", "utf8", str(ROOT / "launch.py"),
            "serve", "--read-only", "--no-open", "--control-stdin", "--port", "0",
            "--data-dir", str(path.parent)]
    options = dict(cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                   stderr=subprocess.DEVNULL, env=child_environment(), close_fds=True,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    begin = time.perf_counter_ns()
    child = subprocess.Popen(argv, **options)
    private = queue.Queue(maxsize=1)

    def read_link():
        for _ in range(4):
            line = child.stdout.readline(512)
            match = re.fullmatch(rb"http://127\.0\.0\.1:(\d{1,5})/#([A-Za-z0-9_-]{32,64})", line.strip())
            if match:
                private.put((int(match[1]), match[2].decode("ascii")))
                return
            if not line:
                break
        private.put(None)

    try:
        threading.Thread(target=read_link, daemon=True).start()
        result = private.get(timeout=30)
        require(result, "private_link_missing")
        once["start_to_private_link"] = {"wall_ms": elapsed(time.perf_counter_ns() - begin)}
        port, key = result

        def request(action, payload):
            client = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
            try:
                if action == "home":
                    client.request("GET", "/")
                else:
                    headers = {"Content-Type": "application/json", "Origin": f"http://127.0.0.1:{port}",
                               "X-Verid-Key": key}
                    client.request("POST", "/api/" + action, payload, headers)
                response = client.getresponse()
                require(response.status == 200, "http_" + action + "_failed")
                data = response.read(8 * 1024 * 1024 + 1)
                require(0 < len(data) <= 8 * 1024 * 1024, "response_size")
                return data
            finally:
                client.close()

        clock = cpu_clock(child)
        yield request, clock
        total = clock()
        resources["server_cpu_ms_before_stop"] = elapsed(total) if total is not None else None
        peak = windows_peak(child) if sys.platform == "win32" else None
        resources["server_peak_bytes"] = stop(child) or peak
    finally:
        if child.returncode is None:
            try:
                stop(child)
            except (OSError, Invalid, subprocess.TimeoutExpired):
                child.kill()
                child.wait(timeout=5)
        child.stdout.close()


class Samples:
    def __init__(self):
        self.times = defaultdict(list)

    def take(self, name, fn, clock=time.process_time_ns):
        before = clock()
        start = time.perf_counter_ns()
        result = fn()
        wall = time.perf_counter_ns() - start
        after = clock()
        cpu = None if before is None or after is None else after - before
        self.times[name].append((wall, cpu))
        return result

    def summary(self):
        output = {}
        for name, records in sorted(self.times.items()):
            wall = sorted(w for w, _ in records)
            cpu = [c for _, c in records if c is not None]
            n = len(wall)
            output[name] = dict(n=n, p50_ms=elapsed(wall[(50 * n - 1) // 100]),
                                p95_ms=elapsed(wall[(95 * n - 1) // 100]),
                                mean_cpu_ms=elapsed(sum(cpu) / n) if len(cpu) == n else None)
        return output


def inspect_state(state, inputs):
    old, table, statements, expected = inputs
    count = len(statements) - 1
    require(state["readonly"] is True and len(state["studies"]) == 1
            and len(state["files"]) == 3 and len(state["runs"]) == 1
            and not state["failures"] and len(state["claims"]) == count
            and state["revision"] == len(state["audit"]) == 5 + 3 * count,
            "unexpected_study")
    for f, data in zip(state["files"], (old, table, statements)):
        require(f["origin"] == "synthetic" and f["license"] == "synthetic"
                and f["objects"]["original"] == sha(csv_bytes(data))
                and f["table_sha256"] == digest(data), "synthetic_input_changed")
    run = state["runs"][0]
    result = run["result"]
    require(run["latest"] and result["metrics"] == expected
            and result["input_sha256"] == digest(table)
            and result["output_sha256"] == digest({key: result[key] for key in (
                "exact", "metrics", "sensitivity")}), "wrong_analysis")
    for i, claim in enumerate(state["claims"]):
        status, review = ("conflict", "contested") if i % 7 == 0 else ("match", "reviewed")
        require(claim["status"] == status and claim["review"] == review
                and claim["run_id"] == run["id"] and len(claim["notes"]) == 2,
                "incorrect_claim_or_scope")
    graph = state["graph"]
    nodes = {node["id"] for node in graph["nodes"]}
    require(len(nodes) == len(graph["nodes"]) and all(
        link["source"] in nodes and link["target"] in nodes for link in graph["links"]),
        "broken_relation")
    return dict(raw=run["raw_sha256"], table=result["input_sha256"], output=result["output_sha256"],
                code=result["code_sha256"], chart=run["objects"]["chart"],
                graph=digest(graph), links=digest(graph["links"]), claims=digest(state["claims"]),
                ledger=state["audit"][-1]["digest"], state=digest(state))


def http_trials(path, inputs, n, once, samples, resources):
    with running(path, resources, once) as (request, clock):
        home = measure(once, "first_home", lambda: request("home", None))
        require(b"Verid" in home, "home_unavailable")
        first = measure(once, "first_state", lambda: request("state", b"{}"))
        state = json.loads(first)
        evidence = inspect_state(state, inputs)
        rows = len(inputs[1]) - 1
        sid, rev = state["study"]["id"], state["revision"]
        old, current, _ = state["files"]
        fixed = dict(study=sid, revision=rev)
        calls = [
            ("state", "state", {}),
            ("preview_start", "preview", dict(study=sid, file=current["id"], offset=0)),
            ("preview_middle", "preview", dict(study=sid, file=current["id"], offset=rows // 2)),
            ("preview_end", "preview", dict(study=sid, file=current["id"], offset=rows - 60)),
            ("compare", "compare", dict(study=sid, left=old["id"], right=current["id"])),
            ("history", "history", dict(**fixed, at_revision=state["runs"][0]["id"] - 1)),
            ("check", "check", {}),
            ("export", "export", dict(**fixed, consent=True)),
        ]
        jobs = []
        for label, action, payload in calls:
            body = canonical(payload)
            raw = request(action, body)
            value = json.loads(raw) if action != "export" else None
            if action == "state":
                require(value == state, "unstable_state")
            elif action == "preview":
                pos = payload["offset"] + 1
                require(value["rows"] == inputs[1][pos:pos + 60] and value["total"] == rows,
                        "unexpected_page")
            elif action == "compare":
                require(value["changed"] == 1 and value["examples"][0]["column"] == 3
                        and value["examples"][0]["row"] == rows // 2 + 1, "wrong_diff")
            elif action == "history":
                require(len(value["claims"]) == len(state["claims"])
                        and value["changes"] == {"run.completed": 1,
                                                  "review.recorded": 2 * len(state["claims"])},
                        "wrong_history")
            elif action == "check":
                require(value["head"] == evidence["ledger"] and value["events"] == rev,
                        "ledger_mismatch")
            elif action == "export":
                archive = raw
            evidence["response_" + label] = sha(raw)
            jobs.append((label, action, body))

        # Rotate the starting point each round, with one outstanding request at most.
        for i in range(n):
            offset = i % len(jobs)
            for label, action, body in jobs[offset:] + jobs[:offset]:
                raw = samples.take("http_" + label, lambda: request(action, body), clock)
                require(sha(raw) == evidence["response_" + label], "unstable_response")
    return state, archive, evidence


def core_trials(path, state, n, samples):
    sid = state["study"]["id"]
    expected = state["graph"]
    with Ledger(path, readonly=True) as db, db.transaction():
        for i in range(n + 1):
            if i:
                result = samples.take("projection", lambda: projection(db, sid))
                graph = samples.take("make_graph", lambda: make_graph(state))
            else:
                result, graph = projection(db, sid), make_graph(state)
            require(result["graph"] == expected == graph, "projection_mismatch")


def valid_size(rows, claims):
    require(type(rows) is int and 120 <= rows <= 5000 and rows % 10 == 0,
            "rows_must_be_120_to_5000_in_steps_of_10")
    require(type(claims) is int and 5 <= claims <= 200, "claims_must_be_5_to_200")


def service_digest():
    files = ["launch.py", "tools/profile_study.py", "verid/isolation/__init__.py"]
    files.extend("verid/" + p.name for p in (ROOT / "verid").glob("*.py"))
    return digest({name: sha(existing(ROOT / name, 512 * 1024)) for name in files})


def comparison(label, report):
    previous = json.loads(existing(report_path(label), 128 * 1024))
    # Archive/report size can legitimately change across revisions. Detect that
    # explicitly as a changed response, even when the underlying study is intact.
    require(previous["format"] == FORMAT and previous["samples"] == report["samples"]
            and previous["runtime"] == report["runtime"]
            and previous["sha256"]["database"] == report["sha256"]["database"],
            "incompatible_baseline")
    require(set(previous["sha256"]) == set(report["sha256"]), "missing_digest")
    changed = sorted(k for k in report["sha256"]
                     if previous["sha256"].get(k) != report["sha256"].get(k))
    deltas = {}
    for name, stats in report["repeated"].items():
        old = previous["repeated"][name]
        deltas[name] = {k: round((stats[k] / old[k] - 1) * 100, 2) if old[k] else None
                        for k in ("p50_ms", "p95_ms")}
    return dict(equal=not changed, changed=changed, elapsed_change_percent=deltas)


def paired(path, state, n):
    import gc
    import tracemalloc
    from verid.previews import PreviewCache
    sid = state["study"]["id"]
    old, new, _ = state["files"]
    jobs = {
        "preview": dict(study=sid, file=new["id"], offset=new["rows"] // 2),
        "compare": dict(study=sid, left=old["id"], right=new["id"]),
    }
    def call(name, cache):
        return perform(path, name, jobs[name], readonly=True, preview_cache=cache)
    answers = {name: digest(call(name, None)) for name in jobs}
    cache = PreviewCache()
    samples = Samples()
    for name in jobs:
        require(digest(call(name, cache)) == answers[name], "warm_cache_mismatch")
    order = (("plain", None), ("cache", cache))
    for i in range(n):
        for name in jobs:
            for label, policy in order if i % 2 == 0 else reversed(order):
                reply = samples.take(name + "_" + label, lambda: call(name, policy))
                require(digest(reply) == answers[name], "cache_changed_response")
    cache.clear()
    gc.collect()
    tracemalloc.start()
    try:
        base = tracemalloc.get_traced_memory()[0]
        for name in jobs:
            call(name, cache)
        gc.collect()
        retained = tracemalloc.get_traced_memory()[0] - base
        cache.clear()
        gc.collect()
        cleared = tracemalloc.get_traced_memory()[0] - base
    finally:
        tracemalloc.stop()
    return dict(repeated=samples.summary(), retained_bytes=retained,
                released_bytes=retained - cleared, all_answers_equal=True)


def execute(args, folder):
    path = safe(folder / DB)
    steps, resources, samples = {}, {}, Samples()
    version = service_digest()
    if args.reuse:
        stamp = json.loads(existing(folder / STAMP, 1024))
        require(stamp["format"] == FORMAT and stamp["database"] == sha(existing(path, 32 << 20)),
                "workspace_changed")
        rows, claims = stamp["rows"], stamp["claims"]
    else:
        rows, claims = args.rows or 4000, args.claims or 100
    valid_size(rows, claims)
    inputs = synthetic(rows, claims)
    if not args.reuse:
        require(args.approve, "approval_required")
        seed(path, inputs, steps)
        stamp = dict(format=FORMAT, rows=rows, claims=claims, database=sha(existing(path, 32 << 20)))
    if args.pair_cache:
        state = perform(path, "state", {}, readonly=True)
        evidence = inspect_state(state, inputs)
        evidence["database"] = stamp["database"]
        result = paired(path, state, args.samples)
        require(sha(existing(path, 32 << 20)) == stamp["database"], "readonly_database_changed")
        require(version == service_digest(), "code_changed_during_trial")
        report = dict(format=FORMAT + "/cache", source_sha256=version, rows=rows, claims=claims,
                      platform=sys.platform, python=".".join(map(str, sys.version_info[:3])),
                      samples=args.samples, approved_runs=0, sha256=evidence, **result)
        if args.save:
            write_once(report_path(args.save), report)
        return report
    state, archive, evidence = http_trials(path, inputs, args.samples, steps, samples, resources)
    core_trials(path, state, args.samples, samples)
    checked = measure(steps, "verify_bundle_no_replay", lambda: verify_bundle(archive))
    require(checked["replayed"] == 0 and checked["numeric_runs"] == 1
            and checked["claims"] == claims and checked["conflicts"] == (claims + 6) // 7
            and checked["report_rebuilt"] and checked["archive_sha256"] == evidence["response_export"],
            "archive_mismatch")
    evidence["database"] = sha(existing(path, 32 << 20))
    require(evidence["database"] == stamp["database"], "readonly_database_changed")
    require(version == service_digest(), "code_changed_during_trial")
    resources["harness_peak_bytes"] = own_peak()
    dataset = dict(rows=rows, claims=claims, events=state["revision"],
                   conflicts=checked["conflicts"], nodes=len(state["graph"]["nodes"]),
                   edges=checked["graph_edges"], archive_bytes=len(archive),
                   database_bytes=path.stat().st_size)
    report = dict(format=FORMAT, runtime=dict(platform=sys.platform, app=__version__,
                  python=".".join(map(str, sys.version_info[:3])), sqlite=sqlite3.sqlite_version),
                  source_sha256=version, approved_runs=int(args.approve), dataset=dataset,
                  samples=args.samples, once=steps, repeated=samples.summary(),
                  resources=resources, sha256=evidence)
    if not args.reuse and args.keep:
        write_once(folder / STAMP, stamp)
    if args.against:
        report["comparison"] = comparison(args.against, report)
    if args.save:
        write_once(report_path(args.save), report)
    return report


def main():
    parser = argparse.ArgumentParser(description="One synthetic study, offline, inside .work/performance",
                                     allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--approve", action="store_true",
                      help="Create synthetic data and approve exactly one analysis")
    mode.add_argument("--reuse", type=tag, help="Read an existing synthetic workspace, without replay")
    parser.add_argument("--keep", type=tag, help="Keep the newly generated workspace by label")
    parser.add_argument("--samples", type=int, default=21, help="Measured rounds per operation, 3 to 31")
    parser.add_argument("--rows", type=int, help="Rows, 120 to 5000, multiples of ten. Default 4000")
    parser.add_argument("--claims", type=int, help="Claims, 5 to 200. Default 100")
    parser.add_argument("--save", type=tag, help="Save a local JSON report under a new label")
    parser.add_argument("--against", type=tag, help="Compare with a report from the same study and runtime")
    parser.add_argument("--pair-cache", action="store_true",
                        help="Measure warm versus uncached direct reads, alternating order on a retained database")
    args = parser.parse_args()
    if args.pair_cache and (not args.reuse or args.against):
        parser.error("--pair-cache requires --reuse without --against")
    if args.reuse and (args.keep or args.rows is not None or args.claims is not None):
        parser.error("--reuse uses the retained fixture and its size")
    if args.against and not args.reuse:
        parser.error("--against requires --reuse")
    try:
        require(sys.platform in {"linux", "win32"} and sys.version_info >= (3, 11)
                and sys.flags.dont_write_bytecode and sys.flags.isolated,
                "use_python_3_11_or_later_with_I_B")
        require(3 <= args.samples <= 31, "samples_must_be_3_to_31")
        if args.approve:
            valid_size(4000 if args.rows is None else args.rows,
                       100 if args.claims is None else args.claims)
        with workspace(args) as folder:
            report = execute(args, folder)
        print(json.dumps(report, sort_keys=True, indent=2, allow_nan=False))
        return 0 if report.get("comparison", {}).get("equal", True) else 1
    except Exception as exc:
        message = str(exc) if type(exc) is Invalid else type(exc).__name__
        print("Profile stopped · " + message, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
