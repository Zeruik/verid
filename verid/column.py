"""Read-only disclosure of one entire synthetic measurement column."""
from fractions import Fraction
import json
import re

from .ledger import Problem, canonical, sha
from .previews import verified_preview
from .review import find
from .units import UNITS

FORMAT = "verid-column-mean/1"
LIMIT = 8192


def require(condition):
    if not condition:
        raise Problem("invalid_column")


def decimal(text):
    if not isinstance(text, str) or not re.fullmatch(r"-?[0-9]{1,10}(?:\.[0-9]{1,9})?", text):
        raise Problem("column_number")
    return Fraction(text)


def construct(source, version, column, unit, values, claimed):
    require(isinstance(source, str) and re.fullmatch("[a-f0-9]{64}", source))
    require(type(version) is int and 1 <= version <= 2**31-1)
    require(type(column) is int and 1 <= column <= 1024)
    require(unit in UNITS and unit != "unknown")
    require(type(values) is list and 1 <= len(values) <= 256)
    mean = sum(map(decimal, values), Fraction()) / len(values)
    try:
        stated = decimal(claimed)
    except Problem as exc:
        raise Problem("column_claim") from exc
    scope = dict(source_sha256=source, version=version, column=column,
                 first_row=2, last_row=len(values)+1, unit=unit)
    projection = dict(scope=scope, values=values)
    dependency = sha(canonical(projection))
    result = dict(input_sha256=dependency, recipe="arithmetic-mean/exact-1", mean=str(mean))
    claim = dict(result_sha256=sha(canonical(result)), stated=claimed,
                 status="match" if stated == mean else "conflict")
    return dict(format=FORMAT, projection=projection, result=result, claim=claim)


def preview_column(db, state, data):
    file = find(state["files"], data.get("file"), "no_file")
    require(file["origin"] == "synthetic" and file["kind"] in ("csv", "xlsx") and file["active"])
    unit = data.get("unit")
    require(file["unit"] in (unit, "unknown"))
    column = data.get("column")
    table = verified_preview(db, file)["table"]
    require(table and type(column) is int and 1 <= column <= len(table[0]))
    if len(table) > 257:
        raise Problem("column_limit")
    values = [row[column-1] for row in table[1:]]
    doc = construct(file["objects"]["original"], file["version"], column, unit, values, data.get("claimed"))
    raw = canonical(doc)
    require(len(raw) <= LIMIT)
    return dict(raw=raw.decode("ascii"), digest=sha(raw))


def inspect_column(raw, digest, *, show_values=False):
    require(isinstance(raw, str) and len(raw) <= LIMIT and raw.isascii())
    if sha(raw.encode()) != digest:
        raise Problem("column_digest")
    try:
        doc = json.loads(raw)
        scope = doc["projection"]["scope"]
        rebuilt = construct(scope["source_sha256"], scope["version"], scope["column"], scope["unit"],
                            doc["projection"]["values"], doc["claim"]["stated"])
        require(canonical(rebuilt) == raw.encode())
        report = dict(digest=digest, scope=scope, result=rebuilt["result"], claim=rebuilt["claim"],
                      format=FORMAT)
        if show_values:
            report["values"] = rebuilt["projection"]["values"]
        return report
    except (ValueError, TypeError, KeyError, RecursionError) as exc:
        raise Problem("invalid_column") from exc


def check_original(checked, suffix, original):
    """Bind the exact projection to a separately chosen, locally parsed original."""
    from .service import prepare
    scope = checked["scope"]
    if suffix not in (".csv", ".xlsx") or sha(original) != scope["source_sha256"]:
        raise Problem("source_mismatch")
    _, objects = prepare("source" + suffix, original, {})
    table = json.loads(objects["preview"])["table"]
    col = scope["column"]
    if not table or col > len(table[0]) or len(table) != scope["last_row"]:
        raise Problem("projection_mismatch")
    projected = dict(scope=scope, values=[row[col-1] for row in table[1:]])
    if sha(canonical(projected)) != checked["result"]["input_sha256"]:
        raise Problem("projection_mismatch")
