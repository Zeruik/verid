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


def lineage(db, state, data):
    """Expanded JSON-LD. Stable roles within one explicitly scoped local export."""
    from uuid import UUID, uuid4
    from .ledger import sha
    from .impact import _table
    ids = data.get("stats")
    if type(ids) is not list or len(ids) not in (2, 3) or any(type(x) is not int for x in ids):
        raise Problem("source_mismatch", 409)
    dual = len(ids) == 3
    if dual and data.get("approve_b") is not True:
        raise Problem("consent_required", 403)
    records = [find(state.get("statistics", []), i, "no_claim") for i in ids]
    a, b = records[:2]
    if (any(not r["enabled"] or r["current_file"] != r["file"] for r in records)
            or a["file"] != b["file"] or a["packet"]["projection"] != b["packet"]["projection"]
            or a["packet"]["result"]["recipe"] == b["packet"]["result"]["recipe"]):
        raise Problem("source_mismatch", 409)
    groups = [records[:2]]
    if dual:
        left, right = (r["packet"]["projection"]["scope"] for r in (a, records[2]))
        if left["source_sha256"] == right["source_sha256"]:
            raise Problem("same_original", 409)
        if left["unit"] != right["unit"] or left["unit"] == "unknown":
            raise Problem("lineage_unit", 409)
        groups.append(records[2:])
    keys = data.get("key_columns")
    if keys is not None and (not dual or type(keys) is not list or len(keys) != 2
                             or any(type(k) is not int or k < 1 for k in keys)):
        raise Problem("lineage_key")
    graphs, tokens, key_tables = [], [], []
    for slot, group in enumerate(groups):
        fields = data.get("fields_b" if slot else "fields")
        if (type(fields) is not list or any(f not in ("source", "numbers") for f in fields)
                or len(set(fields)) != len(fields)):
            raise Problem("source_mismatch", 409)
        token = data.get("token_b" if slot else "token", str(uuid4()))
        try:
            if type(token) is not str or str(UUID(token, version=4)) != token or token in tokens:
                raise ValueError
        except ValueError:
            raise Problem("column_digest", 409) from None
        tokens.append(token)
        file = find(state["files"], group[0]["file"])
        table = _table(db, file)
        for r in group:
            validate_packet(file, r)
            check_table(r, table)
        if keys is not None:
            k = keys[slot] - 1
            if (keys[slot] == group[0]["packet"]["projection"]["scope"]["column"]
                    or any(k >= len(row) for row in table) or not table[0][k].strip()
                    or table[0].count(table[0][k]) != 1):
                raise Problem("lineage_key")
            key_tables.append([[row[k]] for row in table])
        graphs.append(_lineage_graph(group, fields, token))
    if key_tables:
        from .impact import _pair
        pairing = _pair(*key_tables, key=1, index=-1)
        if pairing["reason"] == "key_header":
            raise Problem("lineage_key")
        if pairing["reason"]:
            raise Problem("lineage_key_" + pairing["reason"])
        if pairing["added"] or pairing["removed"] or not pairing["pairs"]:
            raise Problem("lineage_key_set")
    doc = dict(format="verid-two-tables/1", A=graphs[0], B=graphs[1]) if dual else graphs[0]
    raw = canonical(doc)
    digest = sha(raw)
    if any(k in data for k in ("token", "token_b", "expect")) and data.get("expect") != digest:
        raise Problem("column_digest", 409)
    response = dict(token=tokens[0], raw=raw.decode("ascii"), digest=digest)
    if dual:
        response["token_b"] = tokens[1]
        response["key_check"] = "equal_set" if key_tables else "unknown"
    return response


def _lineage_graph(records, fields, token):
    a = records[0]
    prefix = "urn:uuid:" + token + "#"
    prov = "http://www.w3.org/ns/prov#"
    ns = "https://zeruik.github.io/verid/ns/lineage/1#"
    graph = []

    def node(role, kind, links, **values):
        obj = {"@id": prefix + role, "@type": [prov + kind, ns + role]}
        for key, ref in links.items():
            obj[prov + key] = [{"@id": prefix + ref}]
        for key, value in values.items():
            obj[ns + key] = [{"@value": str(value)}]
        graph.append(obj)

    p = a["packet"]["projection"]
    s = p["scope"]
    source = "source" in fields
    exact = "numbers" in fields
    node("synthetic", "Entity", {}, **(dict(sha256=s["source_sha256"], version=s["version"]) if source else {}))
    node("column", "Entity", dict(wasDerivedFrom="synthetic"),
         **(dict(columnIndex=s["column"]) if source else {}),
         **(dict(unit=s["unit"], rows=len(p["values"])) if exact else {}))
    for r in sorted(records, key=lambda x: x["packet"]["result"]["recipe"]):
        result, claim = r["packet"]["result"], r["packet"]["claim"]
        recipe = result["recipe"]
        name = {MEAN: "mean", SAMPLE: "sample", POPULATION: "population"}[recipe]
        node(name + "Calculation", "Activity", dict(used="column"), recipe=recipe)
        node(name + "Result", "Entity", dict(wasGeneratedBy=name + "Calculation", wasDerivedFrom="column"),
             **(dict(exact=result.get("variance", result.get("mean")), power=result.get("unit_power", 1),
                     divisor=result.get("divisor", len(p["values"]))) if exact else {}))
        node(name + "Assessment", "Entity", dict(wasDerivedFrom=name + "Result"),
             **(dict(stated=Fraction(claim["stated"]), verdict=claim["status"]) if exact else {}))
    return graph


def replay_lineage(report, suffix, content):
    """Read one separately approved original. Never infer missing values or a trusted unit."""
    from .ledger import sha
    from .service import prepare
    if sha(content) != report["source"]["sha256"]:
        raise Problem("source_mismatch", 409)
    _, objects = prepare("source" + suffix, content, {})
    table = json.loads(objects["preview"])["table"]
    scope = report["column"]
    index = int(scope["columnIndex"]) - 1
    if len(table) != int(scope["rows"]) + 1 or any(index >= len(row) for row in table):
        raise Problem("projection_mismatch", 409)
    from .column import decimal
    values = [decimal(row[index]) for row in table[1:]]
    n = len(values)
    total = sum(values)
    # Independent second-moment check for both variance methods.
    squares = sum(x*x for x in values) - total*total/n
    for item in report["statistics"].values():
        observed = total/n if item["recipe"] == MEAN else squares/int(item["divisor"])
        if observed != Fraction(item["exact"]):
            raise Problem("projection_mismatch", 409)
    return dict(report, original_replay="one_reproduced" if len(report["statistics"]) == 1 else "both_reproduced")
