"""Deterministic projection from events to a study, including negative findings."""
from __future__ import annotations

import re
import unicodedata
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from urllib.parse import urlsplit

from .ledger import Problem
from .units import UNITS, compare, consistency

METRICS = ("difference", "control_mean", "treatment_mean", "control_n", "treatment_n")
LICENSES = ("CC0-1.0", "CC-BY-4.0", "PDDL-1.0")
STATUSES = ("open", "reviewed", "contested")
UNSAFE = re.compile(r"[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069\ud800-\udfff]")


def label(value, limit=120, *, optional=False) -> str:
    if not isinstance(value, str) or UNSAFE.search(value):
        raise Problem("invalid_text")
    value = unicodedata.normalize("NFC", value.strip())
    if len(value) > limit or (not optional and not value):
        raise Problem("invalid_text")
    return value


def filename(value) -> str:
    from .formats import DocumentError, validate_filename

    name = label(value, 130)
    if name != value:
        raise Problem("invalid_name")
    try:
        validate_filename(name)
    except DocumentError as exc:
        raise Problem("invalid_name") from exc
    return name


def provenance(origin, license_id, source):
    if origin == "synthetic" and license_id == "synthetic":
        return dict(origin=origin, license=license_id, source=label(source, 200))
    if origin == "public" and license_id in LICENSES:
        text = label(source, 240)
        try:
            url = urlsplit(text)
            if (url.scheme == "https" and url.hostname and "." in url.hostname and not url.username
                    and not url.password and not url.query and not url.fragment
                    and "\\" not in text and " " not in text and "@" not in url.netloc):
                return dict(origin=origin, license=license_id, source=text)
        except ValueError:
            pass
    raise Problem("license_required")


def numeric(value, metric, *, tolerance=False) -> str:
    text = str(value)
    if not re.fullmatch(r"[+-]?(?:[0-9]{1,13}(?:\.[0-9]{0,12})?|\.[0-9]{1,12})", text):
        raise Problem("invalid_number")
    try:
        number = Decimal(text)
    except InvalidOperation as exc:
        raise Problem("invalid_number") from exc
    if (abs(number) > 10**12 or (tolerance and number < 0)
            or (metric.endswith("_n") and (number % 1 or number < 0 or (tolerance and number)))):
        raise Problem("invalid_number")
    return "0" if not number else format(number.normalize(), "f")


def find(items, item_id, code="not_found"):
    if type(item_id) is int:
        for item in items:
            if item["id"] == item_id:
                return item
    raise Problem(code, 404)


def entry(event):
    body = event["body"]
    if not isinstance(body, dict) or not body.keys().isdisjoint({"id", "at", "actor"}):
        raise Problem("invalid_event", 409)
    return {"id": event["seq"], "at": event["at"], "actor": event["actor"], **body}


def apply_file(files, active, kind, item):
    """Common projection for lazy file reads and the full study graph."""
    if kind == "file.added":
        item.setdefault("unit", "1" if item["actor"] == "fixture" and item["table_sha256"] else "unknown")
        files[item["id"]] = item
        active[item["name"].casefold()] = item["id"]
    elif kind == "file.selected":
        file = files[item["file"]]
        active[file["name"].casefold()] = file["id"]


def file_index(events):
    files, active = {}, {}
    for event in events:
        apply_file(files, active, event["kind"], entry(event))
    for f in files.values():
        f["active"] = active[f["name"].casefold()] == f["id"]
    return {"files": list(files.values())}


def exact_value(result: dict, metric: str) -> Fraction:
    """Use the worker's exact rational when available, including repeating decimals."""
    raw = result.get("exact", {}).get(metric, result["metrics"][metric])
    if not re.fullmatch(r"-?\d{1,128}(?:/[1-9]\d{0,127})?", str(raw)):
        raise Problem("invalid_metric", 409)
    return Fraction(str(raw))


def unit_name(unit, metric=None):
    if metric and metric.endswith("_n"):
        return "count"
    if not isinstance(unit, str) or unit not in UNITS:
        raise Problem("invalid_unit")
    return unit


def assessment(result, claim, data_unit):
    metric = claim["metric"]
    return compare(exact_value(result, metric), unit_name(data_unit, metric),
                   unit_name(claim["unit"], metric), numeric(claim["value"], metric),
                   numeric(claim["tolerance"], metric, tolerance=True))


def project(events, recipe_sha):
    events = list(events)
    if not events or events[0]["kind"] != "study.created":
        raise Problem("no_study", 404)
    study = entry(events[0])
    files, active, claims, runs, requirements, pairs, failures = {}, {}, {}, [], [], [], []
    audit = []
    stats = {}
    for event in events:
        item, kind = entry(event), event["kind"]
        seq = item["id"]
        if kind in ("file.added", "file.selected"):
            apply_file(files, active, kind, item)
        elif kind == "stat.saved":
            stats[seq] = dict(**item, enabled=True, revision=seq)
        elif kind in ("stat.withdrawn", "stat.restored"):
            stats[item["stat"]].update(enabled=kind == "stat.restored", revision=seq)
        elif kind == "claim.added":
            item.setdefault("unit", unit_name("1" if item["actor"] == "fixture" else "unknown", item["metric"]))
            claims[seq] = {**item, "history": [item], "notes": [], "undo_stack": []}
        elif kind == "claim.revised":
            claim = claims[item["claim"]]
            if item["operation"] == "undo":
                if not claim["undo_stack"]:
                    raise Problem("invalid_history", 409)
                claim["undo_stack"].pop()
            else:
                claim["undo_stack"].append(claim["history"][-1]["id"])
            item.setdefault("unit", claim["unit"])
            item.setdefault("tolerance", claim["tolerance"])
            claim["history"].append(item)
            claim.update(value=item["value"], source_id=item["source_id"], locator=item["locator"],
                         unit=item["unit"], tolerance=item["tolerance"], dataset=item.get("dataset", claim["dataset"]))
            claim["method"] = "manual"
        elif kind == "review.recorded":
            claims[item["claim"]]["notes"].append(item)
        elif kind == "run.completed":
            runs.append(item)
        elif kind == "run.failed":
            failures.append(item)
        elif kind == "requirement.added":
            requirements.append(item)
        elif kind == "mirror.added":
            pairs.append(item)
        elif kind != "study.created":
            raise Problem("unsupported_event", 409)
        audit.append(dict(id=seq, at=item["at"], actor=item["actor"], kind=kind,
                          digest=event["digest"], prev=event["prev"],
                          summary=item.get("name") or item.get("title") or item.get("reason", ""),
                          related=item.get("stat") or item.get("claim") or item.get("file") or item.get("source_id")))
    for file in files.values():
        file["active"] = active[file["name"].casefold()] == file["id"]
    last_runs = {}
    for run in runs:
        run["active"] = files[run["file"]]["active"] and run["result"]["code_sha256"] == recipe_sha
        run["latest"] = False
        if run["active"]:
            last_runs[run["file"]] = run
    for run in last_runs.values():
        run["latest"] = True
    for c in claims.values():
        data_id = active.get(c["dataset"].casefold())
        source = files[c["source_id"]]
        run = last_runs.get(data_id) if source["active"] else None
        c.update(data_id=data_id, run_id=run["id"] if run else None,
                 revision=c["history"][-1]["id"], original=c["history"][0]["value"],
                 observed=None, observed_exact=None, matches=None, original_matches=None, unit_status="unchecked",
                 data_unit=unit_name(files[data_id]["unit"], c["metric"]) if data_id else "unknown",
                 source_current=source["active"], source_name=source["name"])
        if run:
            c.update(assessment(run["result"], c, c["data_unit"]))
            origin = c["history"][0]
            if (c["dataset"].casefold() == origin["dataset"].casefold()
                    and c["source_id"] == origin["source_id"]):
                c["original_matches"] = assessment(run["result"], origin, c["data_unit"])["matches"]
        if data_id is None:
            c["status"] = "missing"
        elif not source["active"]:
            c["status"] = "source_changed"
        elif not run:
            previous = any(files[r["file"]]["name"].casefold() == c["dataset"].casefold() for r in runs)
            c["status"] = "stale" if previous else "unverified"
        elif c["unit_status"] in ("unknown", "incompatible"):
            c["status"] = "unit_unknown" if c["unit_status"] == "unknown" else "unit_conflict"
        else:
            c["status"] = "match" if c["matches"] else "conflict"
        scope = dict(version=c["revision"], input=data_id, run=c["run_id"],
                     source=active[source["name"].casefold()])
        c["scope"] = scope
        for note in c["notes"]:
            note["current"] = note["scope"] == scope
        last = next((n for n in reversed(c["notes"]) if n["current"]), None)
        c["current_note"] = last["id"] if last else None
        c["review"] = last["review"] if last else "open"
    for req in requirements:
        req["file"] = active.get(req["name"].casefold())
        req["source_current"] = files[req["source_id"]]["active"]
        req["status"] = ("present" if req["file"] else "missing") if req["source_current"] else "source_changed"
    for pair in pairs:
        left, right = (active.get(pair[k].casefold()) for k in ("left", "right"))
        pair.update(left_id=left, right_id=right)
        if not left or not right:
            pair["status"] = "missing"
        else:
            equal = files[left]["table_sha256"] == files[right]["table_sha256"]
            pair["status"] = "match" if equal else "conflict"
            units = (files[left]["unit"], files[right]["unit"])
            if equal and ("unknown" in units or units[0] != units[1]):
                pair["status"] = "unit_unknown" if "unknown" in units else "unit_conflict"
    state = dict(study=study, revision=events[-1]["seq"], files=list(files.values()),
                 claims=list(claims.values()), runs=runs, requirements=requirements,
                 mirrors=pairs, failures=failures, audit=audit, recipe_sha256=recipe_sha,
                 consistency=consistency(list(claims.values())))
    if stats:
        from .stat_records import project_stats
        state["statistics"] = project_stats(stats, files, active)
    state["graph"] = make_graph(state)
    return state


def make_graph(state):
    """Give every relation typed endpoints. A matching number is not proof of provenance."""
    nodes, links = [], []

    def node(key, kind, title, **extra):
        nodes.append(dict(id=key, kind=kind, title=title, **extra))

    def link(left, rel, right):
        links.append(dict(source=left, rel=rel, target=right))

    for file in state["files"]:
        node(f"f{file['id']}", "file", file["name"], sha256=file["objects"]["original"],
             active=file["active"], version=file["version"], unit=file["unit"])
    for r in state["runs"]:
        rid = r["id"]
        node(f"r{rid}", "run", f"R{rid}", active=r["latest"])
        node(f"a{rid}", "code", "analysis.py", sha256=r["result"]["code_sha256"])
        node(f"e{rid}", "environment", "Python " + str(r["result"]["environment"].get("python", "")))
        node(f"o{rid}", "result", "metrics.json", sha256=r["objects"]["output"])
        node(f"p{rid}", "chart", "means.svg", sha256=r["objects"]["chart"])
        link(f"r{rid}", "used", f"f{r['file']}")
        link(f"r{rid}", "executed", f"a{rid}")
        link(f"r{rid}", "ran_in", f"e{rid}")
        link(f"o{rid}", "generated_by", f"r{rid}")
        link(f"p{rid}", "derived_from", f"o{rid}")
    for c in state["claims"]:
        cid = c["id"]
        node(f"c{cid}", "claim", c["title"], status=c["status"], unit=c["unit"], revision=c["revision"])
        link(f"c{cid}", "cites", f"f{c['source_id']}")
        if c["data_id"]:
            link(f"c{cid}", "tested_against" if c["run_id"] else "intended_input", f"f{c['data_id']}")
        else:
            node(f"d{cid}", "gap", c["dataset"])
            link(f"c{cid}", "requires", f"d{cid}")
        if c["run_id"]:
            rel = ("incomparable" if c["matches"] is None else
                   ("agrees_with" if c["matches"] else "contradicted_by"))
            link(f"c{cid}", rel, f"o{c['run_id']}")
        for note in c["notes"]:
            node(f"n{note['id']}", "review", note["review"], active=note["current"])
            link(f"n{note['id']}", "reviews", f"c{cid}")
    for req in state["requirements"]:
        node(f"q{req['id']}", "requirement", req["name"], status=req["status"])
        link(f"f{req['source_id']}", "requires" if req["source_current"] else "previously_required", f"q{req['id']}")
        if req["file"]:
            link(f"q{req['id']}", "located", f"f{req['file']}")
    for pair in state["mirrors"]:
        if pair["left_id"] and pair["right_id"]:
            link(f"f{pair['left_id']}", "incomparable" if pair["status"].startswith("unit_") else
                 ("same_table" if pair["status"] == "match" else "different_table"),
                 f"f{pair['right_id']}")
    for test in state["consistency"]:
        key = "s" + str(min(test["claim_ids"]))
        node(key, "statistic", "Δ = treatment − control", status=test["status"])
        for cid in test["claim_ids"]:
            link(key, "checks", f"c{cid}")
    if state.get("statistics"):
        from .stat_records import graph_stats
        graph_stats(state["statistics"], node, link)
    return dict(nodes=nodes, links=links)
