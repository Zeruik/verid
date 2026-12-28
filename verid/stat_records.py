"""Append-only statistical assertions over an explicitly chosen local table."""
from fractions import Fraction
import json

from .column import MEAN, POPULATION, SAMPLE, check_original, inspect_column, preview_column
from .ledger import Problem, canonical
from .review import find, label

LIMIT = 64


def validate_packet(file, record):
    """Require an exact, canonical packet linked to the pinned local file version."""
    packet = record["packet"]
    checked = inspect_column(canonical(packet).decode("ascii"), record["packet_sha256"])
    scope = checked["scope"]
    if (file["origin"] != "synthetic" or file["kind"] not in ("csv", "xlsx")
            or file["objects"]["original"] != scope["source_sha256"]
            or file["version"] != scope["version"] or file["rows"] != scope["last_row"] - 1
            or file.get("unit", "unknown") not in ("unknown", scope["unit"])):
        raise Problem("source_mismatch", 409)
    return checked


def check_table(record, table):
    """Independently check the original positions and the second moment identity."""
    packet = record["packet"]
    projection, result = packet["projection"], packet["result"]
    scope = projection["scope"]
    index = scope["column"] - 1
    if (len(table) != scope["last_row"] or not all(index < len(row) for row in table)
            or [row[index] for row in table[1:]] != projection["values"]):
        raise Problem("projection_mismatch", 409)
    values = list(map(Fraction, projection["values"]))
    total = sum(values)
    n = len(values)
    if result["recipe"] == MEAN:
        ok = total / n == Fraction(result["mean"])
    else:
        divisor = n - int(result["recipe"] == SAMPLE)
        squares = sum(x*x for x in values) - total*total/n
        ok = (result["recipe"] in (SAMPLE, POPULATION) and result["divisor"] == divisor
              and squares == Fraction(result["sum_squares"]) and squares/divisor == Fraction(result["variance"]))
    if not ok:
        raise Problem("output_mismatch", 409)


def prepare_record(db, state, data):
    """Only local inputs. Never accept client-supplied computed results as study evidence."""
    from .previews import verified_preview
    if data.get("consent") is not True or data.get("persist") is not True:
        raise Problem("consent_required", 403)
    if len(state.get("statistics", [])) >= LIMIT:
        raise Problem("stat_limit", 413)
    preview = preview_column(db, state, data)
    if preview["digest"] != data.get("digest"):
        raise Problem("column_digest", 409)
    if any(s["file"] == data["file"] and s["packet_sha256"] == preview["digest"]
           for s in state.get("statistics", [])):
        raise Problem("stat_duplicate", 409)
    file = find(state["files"], data["file"])
    record = dict(file=file["id"], packet=json.loads(preview["raw"]), packet_sha256=preview["digest"])
    checked = validate_packet(file, record)
    check_table(record, verified_preview(db, file)["table"])
    check_original(checked, "." + file["kind"], db.get(file["objects"]["original"]))
    return record


def recheck(db, state, sid):
    record = find(state.get("statistics", []), sid, "no_claim")
    file = find(state["files"], record["file"])
    checked = validate_packet(file, record)
    check_original(checked, "." + file["kind"], db.get(file["objects"]["original"]))
    return dict(raw=canonical(record["packet"]).decode("ascii"), digest=record["packet_sha256"],
                status=record["status"], source_checked=True)


def toggle(db, state, data):
    record = find(state.get("statistics", []), data.get("stat"), "no_claim")
    enabled = data.get("enabled")
    if type(enabled) is not bool or enabled == record["enabled"]:
        raise Problem("no_changes", 409)
    reason = label(data.get("reason"), 300)
    event = db.add(state["study"]["id"], "stat.restored" if enabled else "stat.withdrawn",
                   dict(stat=record["id"], reason=reason))
    return dict(stat=record["id"], event=event)


def project_stats(records, files, active):
    for record in records.values():
        source = files[record["file"]]
        current = files[active[source["name"].casefold()]]
        scope = record["packet"]["projection"]["scope"]
        record["current_file"] = current["id"]
        if not record["enabled"]:
            status = "withdrawn"
        elif current["id"] == source["id"]:
            status = record["packet"]["claim"]["status"]
        elif current["rows"] < scope["last_row"] - 1 or current["metadata"].get("columns", 0) < scope["column"]:
            status = "missing"
        else:
            status = "source_changed"
        record["status"] = status
    return list(records.values())


def graph_stats(records, node, link):
    groups = {}
    for record in records:
        packet, seq = record["packet"], record["id"]
        scope, result, claim = packet["projection"]["scope"], packet["result"], packet["claim"]
        col, output, statement = f"x{seq}", f"y{seq}", f"z{seq}"
        node(col, "projection", f"C{scope['column']} · {scope['first_row']}–{scope['last_row']}",
             sha256=result["input_sha256"], unit=scope["unit"])
        node(output, "calculation", result["recipe"], sha256=claim["result_sha256"])
        node(statement, "assertion", claim["stated"], sha256=record["packet_sha256"], status=record["status"])
        link(col, "derived_from", f"f{record['file']}")
        link(output, "derived_from", col)
        link(statement, "agrees_with" if claim["status"] == "match" else "contradicted_by", output)
        if record["status"] in ("match", "conflict"):
            key = (record["file"], result["input_sha256"], result["recipe"])
            group = groups.setdefault(key, [])
            value = Fraction(claim["stated"])
            for other, asserted in group:
                if value != asserted:
                    link(statement, "conflicts_with", other)
            group.append((statement, value))
