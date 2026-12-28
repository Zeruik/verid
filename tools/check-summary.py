"""Check a count summary offline with Python's standard library only."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROWS = {"missing", "source_changed", "stale", "unverified", "unit_unknown",
        "unit_conflict", "match", "conflict"}
COLS = {"open", "contested", "reviewed"}


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError
    return obj


def check(raw, expected):
    if not 0 < len(raw) <= 4096:
        raise ValueError
    doc = json.loads(raw.decode("ascii"), object_pairs_hook=unique)
    if type(doc) is not dict or set(doc) != {"summary", "sha256"}:
        raise ValueError
    s = doc["summary"]
    if type(s) is not dict:
        raise ValueError
    canonical = json.dumps(s, sort_keys=True, separators=(",", ":")).encode("ascii")
    digest = hashlib.sha256(canonical).hexdigest()
    if not digest == doc["sha256"] == expected:
        raise ValueError
    if s.get("format") == "verid-bands/1":
        if (set(s) != {"format", "bands"} or type(s["bands"]) is not dict
                or set(s["bands"]) != {"match", "conflict", "unresolved"}
                or any(value not in ("0-4", "5-9", "10-19", "20+") for value in s["bands"].values())):
            raise ValueError
        return None
    if (set(s) != {"format", "counts", "claims", "missing_requirements"}
            or s["format"] != "verid-review/1" or type(s["counts"]) is not dict or set(s["counts"]) != ROWS):
        raise ValueError
    values = []
    for row in s["counts"].values():
        if type(row) is not dict or set(row) != COLS:
            raise ValueError
        values.extend(row.values())
    if (any(type(n) is not int or not 0 <= n <= 250 for n in [*values, s["claims"]])
            or sum(values) != s["claims"] or type(s["missing_requirements"]) is not int
            or not 0 <= s["missing_requirements"] <= 100000):
        raise ValueError
    return s["claims"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--expect-sha256", required=True, help="Summary digest from a separate trusted channel")
    args = parser.parse_args()
    try:
        if not args.file.is_file() or args.file.is_symlink():
            raise ValueError
        with args.file.open("rb") as stream:
            claims = check(stream.read(4097), args.expect_sha256.lower())
    except (ValueError, OSError, RecursionError):
        sys.exit("Invalid count summary or digest mismatch")
    scope = "bands only, exact counts withheld" if claims is None else f"{claims} claims"
    print(f"PASS · {scope} · structure and supplied digest only. No anonymity or authenticity guarantee.")
