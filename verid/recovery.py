"""Offline recovery. The live ledger is always opened read-only, even for copies."""
from __future__ import annotations

import hashlib
import os
import sqlite3

from .ledger import Ledger, Problem, assure, canonical, is_link, require_clear_sidecars

# The first incompatible event anywhere in the database ends the safe prefix.
# Unknown future event kinds are deliberately excluded.
LEGACY = frozenset("""
study.created file.added file.selected claim.added claim.revised review.recorded
run.completed run.failed requirement.added mirror.added
""".split())


def _summary(db):
    current = db.verify()
    boundary = None
    studies, kinds, sample = {}, {}, []
    for event in db.events():
        kind, seq, sid = event["kind"], event["seq"], event["study"]
        if boundary is None:
            if kind in LEGACY:
                continue
            boundary = dict(events=seq - 1, head=event["prev"])
        kinds[kind] = kinds.get(kind, 0) + 1
        loss = studies.setdefault(sid, dict(study=sid, first=seq, events=0, files=0, absent=sid > boundary["events"]))
        loss["events"] += 1
        if kind == "file.added":
            loss["files"] += 1
        if len(sample) < 20:
            b = event["body"]
            item = dict(seq=seq, study=sid, kind=kind)
            if kind == "file.added":
                item.update(file=seq, version=b["version"])
            elif kind in ("file.selected", "stat.saved"):
                item.update(file=b["file"])
            elif kind in ("stat.restored", "stat.withdrawn"):
                item.update(stat=b["stat"])
            sample.append(item)
    return dict(current=current, prefix=boundary, kinds=kinds, affected=len(studies),
                losses=list(studies.values()), sample=sample)


def _prefix(db, path, stop):
    """Copy exact event tuples and only their object closure into a fresh database."""
    refs = set()
    with Ledger(path, create=True, exclusive=True) as dest, dest.transaction(write=True):
        for e in db.events(through=stop):
            refs.update(e["body"].get("objects", {}).values())
            dest.db.execute(
                "INSERT INTO events(seq,study,kind,actor,at,body,prev,digest) "
                "VALUES(:seq,:study,:kind,:actor,:at,:body,:prev,:digest)",
                {**e, "body": canonical(e["body"]).decode("utf8")})
        for key in sorted(refs):
            dest.put(db.get(key))


def _copy(db, plan, mode):
    target = plan["current" if mode == "full" else "prefix"]
    if not target or not target["events"]:
        raise Problem("no_prefix", 409)
    name = ("backup-" if mode == "full" else "prefix-016-") + target["head"][:16]
    folder = db.path.parent / name
    if is_link(db.path.parent):
        raise Problem("unsafe_database", 409)
    try:
        folder.mkdir(mode=0o700)
    except FileExistsError as exc:
        raise Problem("destination_exists", 409) from exc
    work = folder / "pending.sqlite3"
    final = folder / "verid.sqlite3"
    # Publish only a verified file. Hard links guarantee no replacement on POSIX
    # and Windows. A volume without link support must fail closed.
    if mode == "full":
        db.backup(work)
    else:
        _prefix(db, work, target["events"])
    require_clear_sidecars(work)
    with Ledger(work, readonly=True) as copy, copy.transaction():
        result = copy.verify()
        if any(result[key] != value for key, value in target.items()):
            raise Problem("copy_mismatch", 409)
        with work.open("rb") as f:
            digest = hashlib.file_digest(f, "sha256").hexdigest()
    require_clear_sidecars(final)
    os.link(work, final)
    work.unlink()
    if not assure(final):
        raise Problem("copy_mismatch", 409)
    return dict(folder=name, sha256=digest, check=result, mode=mode,
                omitted=plan["current"]["events"] - result["events"])


def recovery(path, request, *, readonly):
    mode = request.get("mode", "inspect")
    if mode not in ("inspect", "full", "prefix"):
        raise Problem("bad_request")
    if mode != "inspect":
        if readonly:
            raise Problem("read_only", 403)
        if request.get("consent") is not True or request.get("approve") != mode:
            raise Problem("consent_required", 403)
    with Ledger(path, readonly=True) as db, db.transaction():
        plan = _summary(db)
        if mode == "inspect":
            return plan
        if request.get("head") != plan["current"]["head"]:
            raise Problem("recovery_changed", 409)
        try:
            return _copy(db, plan, mode)
        except (OSError, sqlite3.Error) as exc:
            raise Problem("recovery_failed", 409) from exc
