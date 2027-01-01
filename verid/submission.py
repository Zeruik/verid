"""Two private inventory snapshots. Read selected regular files as opaque bytes only."""
import json
import re

from .ledger import Problem, sha

AUDIENCES = ("public", "reviewer-only", "owner-private")

FORMAT = "verid-submission/1"


def require(ok, reason="submission_shape"):
    if not ok:
        raise Problem(reason)


def unique(pairs):
    require(len(dict(pairs)) == len(pairs))
    return dict(pairs)


def decode(data):
    try:
        doc = json.loads(data.decode("utf-8"), object_pairs_hook=unique)
    except (ValueError, RecursionError):
        raise Problem("submission_shape") from None
    require(type(doc) is dict)
    return doc


def validate(items, stored=False):
    require(type(items) is dict and 1 <= len(items) <= 32)
    names = set()
    for key, r in items.items():
        require(re.fullmatch("[A-Za-z][A-Za-z0-9_-]{0,31}", key))
        fields = {"name", "role", "source", "scope"}
        require(type(r) is dict and set(r) == (fields | {"sha256"} if stored else fields))
        require(all(type(v) is str and v and v.isprintable() and v == v.strip() and len(v) <= 160
                    for v in r.values()))
        require(r["role"] in ("manuscript", "figure", "reproduction", "review"))
        require(r["scope"] in (*AUDIENCES, "unknown"))
        name = r["name"]
        require(name not in (".", "..") and "/" not in name and "\\" not in name)
        require(name.casefold() not in names)
        names.add(name.casefold())
        if stored:
            require(re.fullmatch("[0-9a-f]{64}", r["sha256"]))
    require(sum(r["role"] == "manuscript" for r in items.values()) == 1)


def differences(old, new):
    return {k: [f for f in ("name", "role", "source", "scope", "sha256") if f in new[k] and old[k][f] != new[k][f]]
            for k in sorted(old.keys() & new.keys()) if any(old[k][field] != value for field, value in new[k].items())}


def load_snapshot(archive, which, pin, parent, read_regular):
    raw = read_regular(archive/(which+".json"), 131072)
    require(sha(raw) == pin, "submission_pin_mismatch")
    doc = decode(raw)
    require(set(doc) == {"format", "stage", "initial", "items"} and doc["format"] == FORMAT
            and doc["stage"] == which and doc["initial"] == parent, "submission_version")
    validate(doc["items"], True)
    return doc["items"]
