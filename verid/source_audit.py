"""Read only pinned synthetic declarations. Never grant disclosure rights."""
import re

from .ledger import Problem, canonical, sha
from .submission import decode


def need(ok):
    if not ok:
        raise Problem("source_audit_shape")


def label(x):
    return type(x) is str and 0 < len(x) <= 96 and x.isprintable() and x == x.strip()


def number(x):
    return type(x) is int and 0 <= x <= 10**12


def run(args, read):
    raw = read(args.record, 65536)
    if sha(raw) != args.pin:
        raise Problem("source_index_changed")
    doc = decode(raw)
    need(set(doc) == {"format", "dataset", "version", "scope", "claim", "notes"}
         and doc["format"] == "verid-source-audit/1" and label(doc["dataset"])
         and label(doc["version"]) and doc["scope"] in ("public", "reviewer-only"))
    notes, claim = doc["notes"], doc["claim"]
    need(type(notes) is dict and 1 <= len(notes) <= 64)
    need(type(claim) is dict and set(claim) == {"target", "cite", "value"}
         and claim["target"] in ("raw_records", "filtered_samples") and label(claim["cite"])
         and number(claim["value"]))
    readings = {}
    verdicts, counts = set(), {"raw_records": set(), "filtered_samples": set()}
    gaps = doc["version"].casefold() in ("unknown", "latest")
    for key, pin in sorted(notes.items()):
        need(re.fullmatch("[A-Za-z0-9_-]{1,48}", key) and type(pin) is str
             and re.fullmatch("[0-9a-f]{64}", pin))
        row = readings[key] = dict(expected=pin)
        try:
            data = read(args.folder/(key+".json"), 16384)
        except Problem as exc:
            row["state"] = exc.code
            gaps = True
            continue
        row["observed"] = sha(data)
        if row["observed"] != pin:
            row["state"] = "changed"
            gaps = True
            continue
        note = decode(data)
        fields = {"resource", "id", "version", "source", "kind"}
        need(all(label(note.get(k)) for k in fields) and note["resource"] in ("dataset", "software"))
        kind = note["kind"]
        if kind == "terms":
            need(set(note) == fields | {"scope", "statement"}
                 and note["scope"] in ("public", "reviewer-only", "all")
                 and note["statement"] in ("permits", "restricts", "unknown"))
        else:
            need(kind in counts and set(note) == fields | {"value"} and number(note["value"])
                 and note["resource"] == "dataset")
        row.update(note)
        if note["resource"] != "dataset" or note["id"] != doc["dataset"]:
            row["state"] = "other_resource"
        elif note["version"].casefold() in ("unknown", "latest"):
            row["state"] = "version_unknown"
            gaps = True
        elif note["version"] != doc["version"]:
            row["state"] = "other_version"
        elif kind == "terms" and note["scope"] not in ("all", doc["scope"]):
            row["state"] = "other_scope"
        else:
            row["state"] = "applicable"
            if kind == "terms":
                verdicts.add(note["statement"])
            else:
                counts[kind].add(note["value"])

    terms = "unknown"
    if {"permits", "restricts"} <= verdicts:
        terms = "conflict"
    elif "restricts" in verdicts:
        terms = "restriction_recorded"
    elif not gaps and verdicts == {"permits"}:
        terms = "consistent_statements"

    ref = readings.get(claim["cite"], {})
    if ref.get("state") != "applicable":
        status = "unknown"
    elif ref["kind"] != claim["target"]:
        status = "basis_mismatch"
    elif len(counts[claim["target"]]) > 1:
        status = "conflict"
    elif ref["value"] != claim["value"]:
        status = "value_mismatch"
    else:
        status = "match"
    hold = gaps or terms != "consistent_statements" or status != "match" or any(
        len(values) > 1 for values in counts.values())
    report = dict(format="verid-source-receipt/1", index=args.pin, dataset=doc["dataset"],
                  version=doc["version"], scope=doc["scope"], claim=claim, count_check=status,
                  counts={k: sorted(v) for k, v in counts.items()}, terms=terms, notes=readings,
                  incomplete=gaps, hold=hold, disclosure="not_determined")
    digest = sha(canonical(report))
    stale = args.expect_receipt is not None and args.expect_receipt != digest
    return dict(report=report, receipt=digest, stale=stale, hold=hold or stale,
                notice="Only compares listed statements. No legal decision or sharing. / "
                       "只比较所列声明，不作法律判断，不授权或执行分享。")
