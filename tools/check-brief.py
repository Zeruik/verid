"""Offline scope check for one or two minimal Verid records. No Verid installation required."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import sys


FIELDS = ("calibration_warning", "rows_differ", "statistic_differs")


def inspect(path, expected):
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400
            or not 1 <= info.st_size <= 512):
        raise ValueError
    with path.open("rb") as stream:
        if not os.path.samestat(info, os.fstat(stream.fileno())):
            raise ValueError
        raw = stream.read(513)
        end = os.fstat(stream.fileno())
    if len(raw) != info.st_size or info.st_mtime_ns != end.st_mtime_ns or not os.path.samestat(info, path.lstat()):
        raise ValueError
    if hashlib.sha256(raw).hexdigest() != expected.lower():
        raise ValueError
    doc = json.loads(raw.decode("ascii"))
    flags = doc["flags"]
    if type(flags) is not dict or not flags:
        raise ValueError
    # Rebuild solely from the permitted vocabulary. This also rejects extra and duplicate keys.
    clean = {k: flags[k] for k in FIELDS if k in flags and type(flags[k]) is bool}
    safe = {"flags": clean, "format": "verid-measurement-brief/1"}
    if json.dumps(safe, separators=(",", ":")).encode("ascii") != raw:
        raise ValueError
    return {"flags": clean, "bytes": len(raw)}


def main():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("file", type=Path)
    p.add_argument("--expect-sha256", required=True, help="Digest from an independent trusted source")
    p.add_argument("--compare-brief", nargs=2, metavar=("FILE", "SHA256"))
    p.add_argument("--approve", required=True, action="store_true")
    args = p.parse_args()
    try:
        records = [inspect(args.file, args.expect_sha256)]
        if args.compare_brief:
            records.append(inspect(Path(args.compare_brief[0]), args.compare_brief[1]))
    except (OSError, ValueError, TypeError, KeyError, RecursionError):
        sys.exit("Invalid record or digest mismatch")
    a = records[0]["flags"]
    b = records[1]["flags"] if len(records) == 2 else {}
    print(json.dumps(dict(records=records, withheld=sorted(set(FIELDS) - a.keys() - b.keys()),
                          added=sorted(b.keys() - a.keys()),
                          conflicts=sorted(k for k in a.keys() & b.keys() if a[k] != b[k]),
                          replayed=False, origin_verified=False, digest_source_verified=False,
                          permission_verified=False, current_status="unknown",
                          warning="Structure and supplied digest only. Linkable. Keep output private."),
                     indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
