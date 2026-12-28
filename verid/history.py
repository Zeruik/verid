"""Compare two cuts of the same study. Never rewind or rewrite the ledger."""
from __future__ import annotations

from collections import Counter

from .ledger import MAX_EVENTS, Problem, canonical, sha
from .review import project


def at_revision(db, study, revision, recipe):
    if type(revision) is not int or not 1 <= revision <= MAX_EVENTS:
        raise Problem("unknown_revision", 404)
    events = list(db.events(study, through=revision))
    if not events or events[-1]["seq"] != revision:
        raise Problem("unknown_revision", 404)
    return project(events, recipe)


def summary(state):
    """Return the scope visible at this cut, without including later notes or file names."""
    return dict(revision=state["revision"], event_digest=state["audit"][-1]["digest"],
                at=state["audit"][-1]["at"], events=len(state["audit"]),
                files=len(state["files"]), active=sum(f["active"] for f in state["files"]),
                statistics=len(state.get("statistics", [])), claims=len(state["claims"]), runs=len(state["runs"]), failures=len(state["failures"]),
                reviewed=sum(c["review"] == "reviewed" for c in state["claims"]),
                conflicts=sum(c["status"] in ("conflict", "unit_conflict") for c in state["claims"] + state.get("statistics", [])),
                missing=sum(row["status"] == "missing" for section in ("claims", "requirements", "mirrors", "statistics")
                            for row in state.get(section, [])),
                graph_sha256=sha(canonical(state["graph"])))


def _rows(state, field, fields, *, active_only=False):
    return {row["name"].casefold() if active_only else row["id"]: {k: row[k] for k in fields}
            for row in state.get(field, []) if not active_only or row["active"]}


def _changes(left, right):
    return [dict(before=left.get(k), after=right.get(k)) for k in sorted(set(left) | set(right))
            if left.get(k) != right.get(k)]


def compare(before, after):
    if (before["study"]["id"] != after["study"]["id"] or before["revision"] > after["revision"]
            or before["recipe_sha256"] != after["recipe_sha256"]):
        raise Problem("unknown_revision", 404)
    states = (before, after)
    claims = ("id", "title", "revision", "value", "unit", "tolerance", "source_id", "locator",
              "dataset", "data_id", "run_id", "observed_exact", "status", "review", "current_note")
    content = ("id", "name", "version", "unit", "license", "source", "origin")
    files = []
    for state in states:
        active = _rows(state, "files", content, active_only=True)
        for f in state["files"]:
            if f["active"]:
                active[f["name"].casefold()]["sha256"] = f["objects"]["original"]
        files.append(active)
    events = after["audit"][len(before["audit"]):]
    return dict(before=summary(before), after=summary(after), changes=dict(Counter(e["kind"] for e in events)),
                files=_changes(*files),
                statistics=_changes(*(_rows(s, "statistics", ("id", "file", "status", "revision", "packet_sha256"))
                                      for s in states)),
                claims=_changes(*(_rows(s, "claims", claims) for s in states)),
                requirements=_changes(*(_rows(s, "requirements", ("id", "name", "source_id", "file", "status"))
                                         for s in states)),
                mirrors=_changes(*(_rows(s, "mirrors", ("id", "left", "right", "left_id", "right_id", "status"))
                                    for s in states)),
                consistency=_changes(*({min(row["claim_ids"]): row for row in s["consistency"]} for s in states)),
                run_ids=[e["id"] for e in events if e["kind"] == "run.completed"],
                failed_ids=[e["id"] for e in events if e["kind"] == "run.failed"])
