"""Domain constraints for a ledger slice before projection or archive replay.

Integrity is an internal consistency check only. It cannot authenticate an actor,
prove who created a measurement, or establish the truth of a provenance label.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime
import math
import re

from .ledger import MAX_EVENTS, Problem, canonical, sha
from .review import METRICS, STATUSES, filename, label, numeric, provenance, unit_name


def require(ok):
    if not ok:
        raise Problem("invalid_event", 409)


def integer(n, low=1, high=MAX_EVENTS):
    require(type(n) is int and low <= n <= high)
    return n


def digest(s):
    require(isinstance(s, str) and re.fullmatch(r"[a-f0-9]{64}", s))
    return s


def timestamp(value):
    require(isinstance(value, str) and re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{6}Z", value))
    datetime.fromisoformat(value)


def fields(obj, required, optional=""):
    mandatory = set(required.split())
    require(type(obj) is dict and mandatory <= obj.keys() <= mandatory.union(optional.split()))


def text(value, limit):
    require(label(value, limit) == value)


def sources(objects, prefix, expected):
    by_path = {key.removeprefix(prefix): digest(value) for key, value in objects.items()
               if key.startswith(prefix)}
    require(digest(expected) == sha(canonical(by_path)))


def source_file(body, counts):
    fields(body, "kind license metadata name objects origin parser_sha256 rows size source "
                 "table_sha256 version warnings", "unit")
    name = filename(body["name"])
    kind = body["kind"]
    require(kind in ("csv", "xlsx", "pdf", "docx", "png") and name.lower().endswith("."+kind))
    require(type(body["metadata"]) is dict and type(body["warnings"]) is list)
    require(all(type(w) is str for w in body["warnings"]))
    integer(body["size"], 1, 4*1024**2)
    table = kind in ("csv", "xlsx")
    integer(body["rows"], int(table), 5000 if table else 0)
    if table:
        digest(body["table_sha256"])
    else:
        require(body["table_sha256"] is None)
    unit_name(body.get("unit", "unknown"))
    require(provenance(body["origin"], body["license"], body["source"])["source"] == body["source"])
    objects = body["objects"]
    fields(objects, "original preview parser/verid/formats.py parser/verid/isolation/__init__.py")
    digest(objects["original"])
    digest(objects["preview"])
    sources(objects, "parser/", body["parser_sha256"])
    counts[name.casefold()] += 1
    require(integer(body["version"]) == counts[name.casefold()])


def result_record(body, file):
    fields(body, "approval check ended file name objects raw_sha256 result started")
    require(body["approval"] == "reviewer · single run" and body["check"] == "independent_fraction")
    objects = body["objects"]
    fields(objects, "chart environment output source/verid/analysis.py source/verid/worker.py "
                    "source/verid/isolation/__init__.py")
    result = body["result"]
    fields(result, "code_sha256 input_sha256 output_sha256 environment exact metrics sensitivity")
    sources(objects, "source/", result["code_sha256"])
    require(digest(result["input_sha256"]) == file["table_sha256"])
    require(digest(result["output_sha256"]) == objects["output"])
    require(digest(objects["environment"]) == sha(canonical(result["environment"])))
    require(digest(objects["output"]) == sha(canonical(
        {k: result[k] for k in ("exact", "metrics", "sensitivity")})))
    digest(objects["chart"])
    metrics = result["metrics"]
    fields(metrics, " ".join(METRICS))
    for metric, value in metrics.items():
        if metric.endswith("_n"):
            integer(value, 1, 5000)
        else:
            require(type(value) is float and math.isfinite(value))
    require(metrics["control_n"] + metrics["treatment_n"] == file["rows"])


def assertion(body, metric):
    require(filename(body["dataset"]).lower().endswith((".csv", ".xlsx")))
    text(body["locator"], 160)
    for key in ("value", "tolerance"):
        require(numeric(body[key], metric, tolerance=key == "tolerance") == body[key])
    if "unit" in body:
        require(unit_name(body["unit"], metric) == body["unit"])


def validate_history(events):
    try:
        _validate(events)
    except (KeyError, IndexError, TypeError, ValueError, AttributeError, ArithmeticError,
            OverflowError, UnicodeError, RecursionError) as exc:
        raise Problem("invalid_event", 409) from exc


def _validate(events):
    require(1 <= len(events) <= MAX_EVENTS)
    sid = integer(events[0]["seq"])
    seen, files, active, counts, claims, runs = set(), {}, {}, Counter(), {}, {}
    saved, packets = {}, set()
    previous = 0

    def current(fid):
        f = files[integer(fid)]
        require(active[f["name"].casefold()] == fid)
        return f

    for event in events:
        fields(event, "seq study kind actor at body prev digest")
        seq, kind, actor, b = integer(event["seq"]), event["kind"], event["actor"], event["body"]
        require(integer(event["study"]) == sid and seq > previous)
        require((seq == sid) == (kind == "study.created"))
        digest(event["prev"])
        digest(event["digest"])
        timestamp(event["at"])
        require(type(b) is dict)
        if kind in ("file.added", "claim.added", "requirement.added", "mirror.added"):
            require(actor in ("reviewer", "fixture"))
        else:
            require(actor == ("runner" if kind in ("run.completed", "run.failed") else "reviewer"))

        if kind == "study.created":
            fields(b, "name demo")
            require(type(b["demo"]) is bool)
            text(b["name"], 70)
        elif kind == "file.added":
            source_file(b, counts)
            files[seq] = b
            active[b["name"].casefold()] = seq
            require(len(files) <= 200)
        elif kind == "file.selected":
            fields(b, "file name reason")
            fid = integer(b["file"])
            require(files[fid]["name"] == b["name"])
            require(active[b["name"].casefold()] != fid)
            active[b["name"].casefold()] = fid
            text(b["reason"], 300)
        elif kind == "stat.saved":
            from .stat_records import LIMIT, validate_packet
            fields(b, "file packet packet_sha256")
            file = current(b["file"])
            key = (b["file"], digest(b["packet_sha256"]))
            require(len(saved) < LIMIT and key not in packets)
            validate_packet(file, b)
            packets.add(key)
            saved[seq] = True
        elif kind in ("stat.withdrawn", "stat.restored"):
            fields(b, "stat reason")
            target = integer(b["stat"])
            enabled = kind == "stat.restored"
            require(saved[target] != enabled)
            text(b["reason"], 300)
            saved[target] = enabled
        elif kind == "claim.added":
            fields(b, "dataset locator method metric source_id title tolerance value", "unit")
            require(b["metric"] in METRICS and b["method"] == ("fixture" if actor == "fixture" else "manual"))
            current(b["source_id"])
            text(b["title"], 100)
            assertion(b, b["metric"])
            claims[seq] = [b["metric"], seq, b, []]
            require(len(claims) <= 250)
        elif kind == "claim.revised":
            fields(b, "claim dataset locator operation previous reason source_id tolerance value", "unit")
            row = claims[integer(b["claim"])]
            require(row[1] == integer(b["previous"]))
            text(b["reason"], 500)
            assertion(b, row[0])
            integer(b["source_id"])
            if b["operation"] == "undo":
                last = row[3].pop()
                require(all(b.get(k) == last.get(k) for k in
                            ("dataset", "locator", "source_id", "value", "tolerance")))
                if "unit" in last:
                    require(b.get("unit") == last["unit"])
            else:
                require(b["operation"] == "revise")
                current(b["source_id"])
                row[3].append(row[2])
            row[1], row[2] = seq, b
        elif kind == "review.recorded":
            fields(b, "claim reason review scope")
            text(b["reason"], 500)
            require(b["review"] in STATUSES)
            _, revision, change, _ = claims[integer(b["claim"])]
            scope = b["scope"]
            fields(scope, "input run source version")
            require(integer(scope["version"]) == revision)
            source = files[change["source_id"]]["name"].casefold()
            require(integer(scope["source"]) == active[source])
            if scope["input"] is not None:
                integer(scope["input"])
            require(scope["input"] == active.get(change["dataset"].casefold()))
            if scope["run"] is not None:
                require(runs[integer(scope["run"])] == scope["input"] and scope["source"] == change["source_id"])
        elif kind in ("run.completed", "run.failed"):
            timestamp(b["started"])
            timestamp(b["ended"])
            source = files[integer(b["file"])]
            require(source["origin"] == "synthetic" and source["kind"] in ("csv", "xlsx"))
            require(b["name"] == source["name"] and b["raw_sha256"] == source["objects"]["original"])
            if kind == "run.completed":
                current(b["file"])
                result_record(b, source)
                runs[seq] = b["file"]
                require(len(runs) <= 150)
            else:
                fields(b, "file name started ended captured_revision raw_sha256 error row discarded_output")
                require(integer(b["captured_revision"]) in seen)
                require(re.fullmatch(r"[a-z_0-9]{1,64}", b["error"]) is not None)
                if b["row"] is not None:
                    integer(b["row"], 1, 5001)
                if b["discarded_output"] is not None:
                    digest(b["discarded_output"])
        elif kind == "requirement.added":
            fields(b, "name reason source_id")
            filename(b["name"])
            current(b["source_id"])
            text(b["reason"], 300)
        elif kind == "mirror.added":
            fields(b, "left right")
            require(b["left"].casefold() != b["right"].casefold())
            for key in ("left", "right"):
                file = current(active[filename(b[key]).casefold()])
                require(file["table_sha256"] and file["name"] == b[key])
        else:
            raise Problem("invalid_event", 409)
        seen.add(seq)
        previous = seq
