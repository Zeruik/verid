"""Local read-only sensitivity check. Never follow a source across study boundaries."""
from fractions import Fraction
import json
import unicodedata

from .column import construct, decimal
from .ledger import Ledger, Problem
from .review import find
from .stat_records import check_table, validate_packet


def _table(db, file):
    from .service import prepare
    if file["origin"] != "synthetic" or file["kind"] not in ("csv", "xlsx"):
        raise Problem("source_mismatch")
    meta, content = prepare("table." + file["kind"], db.get(file["objects"]["original"]), {})
    if meta["parser_sha256"] != file["parser_sha256"]:
        raise Problem("parser_unavailable")
    if meta["table_sha256"] != file["table_sha256"]:
        raise Problem("projection_mismatch")
    return json.loads(content["preview"])["table"]


def _measure(doc):
    result = doc["result"]
    n = len(doc["projection"]["values"])
    return dict(value=result.get("variance", result.get("mean")), n=n,
                divisor=result.get("divisor", n), verdict=doc["claim"]["status"])


def _pair(prior, table, key, index):
    """Exact parsed text only. Never emit identifiers or guess partial matches."""
    k = key - 1
    if k == index or any(k >= len(t[0]) for t in (prior, table)) or prior[0][k] != table[0][k]:
        return dict(reason="key_header")
    indexes = []
    spellings = {}
    for source, rows in (("pinned", prior), ("current", table)):
        positions = {}
        for i, row in enumerate(rows[1:], 2):
            value = row[k]
            problem = dict(source=source, row=i)
            if not value.strip():
                return dict(reason="empty", **problem)
            if value in positions:
                return dict(reason="duplicate", first=positions[value], **problem)
            folded = unicodedata.normalize("NFKC", value).casefold()
            if (value != value.strip() or any(c in value for c in "\t\r\n")
                    or spellings.setdefault(folded, value) != value):
                return dict(reason="ambiguous", **problem)
            positions[value] = i
        indexes.append(positions)
    left, right = indexes
    pairs = [[i, right[v]] for v, i in left.items() if v in right]
    return dict(reason=None, pairs=pairs, added=[j for v, j in right.items() if v not in left],
                removed=[i for v, i in left.items() if v not in right])


def impact(path, data):
    from .service import projection
    if data.get("consent") is not True:
        raise Problem("consent_required", 403)
    sid, zid, fid = data.get("study"), data.get("stat"), data.get("current")
    if any(type(i) is not int or not 0 < i < 2**63 for i in (sid, zid, fid)):
        raise Problem("bad_request")
    key = data.get("key_column")
    if key is not None and (type(key) is not int or not 1 <= key <= 1024):
        raise Problem("bad_request")
    with Ledger(path, readonly=True) as db, db.transaction():
        if "revision" in data:
            db.check_revision(sid, data["revision"])
        db.verify()
        state = projection(db, sid)
        stat = find(state.get("statistics", []), zid, "no_claim")
        if stat["current_file"] != fid or stat["file"] == fid:
            raise Problem("revision_changed", 409)
        old = find(state["files"], stat["file"])
        new = find(state["files"], fid)
        checked = validate_packet(old, stat)
        doc = stat["packet"]
        scope = checked["scope"]
        index = scope["column"] - 1
        prior = _table(db, old)
        check_table(stat, prior)
        report = dict(format="verid-source-impact/1", study=sid, revision=state["revision"],
                      stat=zid, withdrawn=not stat["enabled"], pinned=old["id"], current=fid,
                      versions=[old["version"], new["version"]], column=index+1,
                      recipe=doc["result"]["recipe"], unit=scope["unit"], current_unit=new["unit"],
                      power=doc["result"].get("unit_power", 1), stated=doc["claim"]["stated"],
                      original=_measure(doc), trial=None, blocked=None, key_column=key, mapping=None)

        def block(code):
            return dict(report, blocked=code)

        if new["origin"] != "synthetic":
            return block("origin")
        if new["unit"] not in ("unknown", scope["unit"]):
            return block("unit")
        if new["unit"] == "unknown" and data.get("assume_unit") is not True:
            return block("unknown")
        table = _table(db, new)
        if any(len(row) <= index for row in table):
            return block("missing")
        if len(table) > 257:
            return block("limit")
        title = prior[0][index]
        if (not title.strip() or table[0][index] != title or
                any(t[0].count(title) != 1 for t in (prior, table))):
            return block("header")
        mapping = _pair(prior, table, key, index) if key is not None else None
        report["mapping"] = mapping
        paired = mapping is not None and mapping["reason"] is None
        if len(table) < len(prior) and not paired:
            return block("missing")
        values = [row[index] for row in table[1:]]
        try:
            trial = construct(new["objects"]["original"], new["version"], index+1,
                              scope["unit"], values, report["stated"], report["recipe"])
        except Problem as error:
            if error.code == "variance_sample_size":
                return block("sample")
            if error.code == "column_number":
                return block("number")
            raise
        check_table({"packet": trial}, table)
        changed = [i for i, (x, y) in enumerate(zip(doc["projection"]["values"], values), 2)
                   if decimal(x) != decimal(y)]
        if paired:
            mapping["changed"] = [[i, j] for i, j in mapping["pairs"]
                                  if decimal(prior[i-1][index]) != decimal(table[j-1][index])]
        measured = _measure(trial)
        return dict(report, trial=measured, changed_rows=changed,
                    extra_positions=max(0, len(table)-len(prior)),
                    delta=str(Fraction(measured["value"]) - Fraction(report["original"]["value"])))
