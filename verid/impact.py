"""Local read-only sensitivity check. Never follow a source across study boundaries."""
from fractions import Fraction
import json
import unicodedata

from .column import construct, decimal
from .ledger import Ledger, Problem, canonical, sha
from .review import find
from .stat_records import LIMIT, check_table, validate_packet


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


def reconcile(path, data):
    """Compare two pinned columns, never substituting a newer source or guessing keys."""
    from .service import projection
    if data.get("consent") is not True:
        raise Problem("consent_required", 403)
    sid, left, right, key = (data.get(k) for k in ("study", "left", "right", "key_column"))
    if (any(type(i) is not int or not 0 < i < 2**63 for i in (sid, left, right, key))
            or left == right or key > 1024):
        raise Problem("bad_request")
    with Ledger(path, readonly=True) as db, db.transaction():
        if "revision" in data:
            db.check_revision(sid, data["revision"])
        db.verify()
        state = projection(db, sid)
        records = [find(state.get("statistics", []), i, "no_claim") for i in (left, right)]
        files = [find(state["files"], r["file"]) for r in records]
        if files[0]["name"].casefold() == files[1]["name"].casefold():
            raise Problem("source_mismatch", 409)
        from .formats import parser_sources
        from .service import source_hash
        from .units import physical_scale
        local = source_hash(parser_sources())
        if any(f["parser_sha256"] != local for f in files):
            raise Problem("source_parser_mismatch", 409)
        sides, tables = [], []
        for f, record in zip(files, records):
            scope = validate_packet(f, record)["scope"]
            table = _table(db, f)
            check_table(record, table)
            tables.append(table)
            doc = record["packet"]
            sides.append(dict(stat=record["id"], file=f["id"], version=f["version"], kind=f["kind"],
                              parser_sha256=f["parser_sha256"], source_sha256=f["objects"]["original"],
                              active=record["current_file"], withdrawn=not record["enabled"],
                              column=scope["column"], unit=scope["unit"], file_unit=f["unit"],
                              recipe=doc["result"]["recipe"], power=doc["result"].get("unit_power", 1),
                              stated=doc["claim"]["stated"], **_measure(doc)))
        a, b = sides
        result = dict(format="verid-cross-source/1", study=sid, revision=state["revision"],
                      sides=sides, key_column=key, right_key=None, mapping=None, delta=None,
                      differences=[], blocked=None, historical=any(
                          x["withdrawn"] or x["active"] != x["file"] for x in sides),
                      same_bytes=files[0]["objects"]["original"] == files[1]["objects"]["original"])
        approval = data.get("confirm_conversion")
        converting = a["unit"] != b["unit"]
        if not converting and approval is not None:
            raise Problem("consent_required", 403)
        if a["recipe"] != b["recipe"]:
            return dict(result, blocked="recipe")
        factor = Fraction(1)
        if converting and result["same_bytes"]:
            return dict(result, blocked="unit_conflict")
        if converting:
            dimension, factor = physical_scale(b["unit"], a["unit"])
            if factor is None:
                return dict(result, blocked=dimension)
        i, j = a["column"]-1, b["column"]-1
        x, y = tables
        title = x[0][i]
        if (not title.strip() or title != y[0][j] or x[0].count(title) != 1 or y[0].count(title) != 1):
            return dict(result, blocked="header")
        if not converting:
            result["delta"] = str(Fraction(b["value"]) - Fraction(a["value"]))
        k = key-1
        if (k >= len(x[0]) or k == i or not x[0][k].strip()
                or x[0].count(x[0][k]) != 1 or y[0].count(x[0][k]) != 1):
            return dict(result, blocked="key_header")
        m = y[0].index(x[0][k])
        result["right_key"] = m+1
        # Project only the two chosen fields, preserving the original row positions.
        pair = _pair([[row[k], row[i]] for row in x], [[row[m], row[j]] for row in y], 1, 1)
        result["mapping"] = pair
        if pair["reason"]:
            return dict(result, blocked="key")
        if converting and not pair["pairs"]:
            return dict(result, blocked="no_overlap")
        if converting:
            # Bind approval to both immutable records, parser, revision, mapping and exact rule.
            rule = dict(method="verid-physical-scale/1", dimension=dimension,
                        source=b["unit"], target=a["unit"], row_factor=str(factor),
                        statistic_factor=str(factor ** a["power"]))
            digest = sha(canonical(dict(review=result, rule=rule)))
            result["conversion"] = dict(rule, digest=digest, applied=False)
            if approval is None:
                return dict(result, blocked="unit")
            if approval != digest:
                raise Problem("consent_required", 403)
            scaled = Fraction(b["value"]) * factor ** a["power"]
            result["conversion"].update(applied=True, value=str(scaled))
            result["delta"] = str(scaled - Fraction(a["value"]))
        for u, v in pair["pairs"]:
            change = decimal(y[v-1][j]) * factor - decimal(x[u-1][i])
            if change:
                result["differences"].append([u, v, str(change)])
        return result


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
        if stat["current_file"] != fid:
            raise Problem("revision_changed", 409)
        old = find(state["files"], stat["file"])
        target = data.get("target")
        new = find(state["files"], fid if target is None else target, "no_file")
        if new["id"] == old["id"] or new["name"].casefold() != old["name"].casefold():
            raise Problem("source_mismatch", 409)
        also = data.get("also", [])
        if (type(also) is not list or len(also) >= LIMIT
                or any(type(i) is not int or not 0 < i < 2**63 for i in also)
                or len(set([zid, *also])) != len(also) + 1):
            raise Problem("bad_request")
        if also and any(data.get(k) for k in ("preview_review", "download_review", "expect")):
            raise Problem("consent_required", 403)
        records = [stat] + [find(state["statistics"], i, "no_claim") for i in also]
        if any(s["file"] != old["id"] or s["current_file"] != fid for s in records):
            raise Problem("source_mismatch", 409)

        # A single read transaction and one parse per file, even for several methods.
        prior = _table(db, old)
        table = None
        assumed = stat["packet"]["projection"]["scope"]["unit"] if data.get("assume_unit") is True else None

        def evaluate(record):
            nonlocal table
            scope = validate_packet(old, record)["scope"]
            doc = record["packet"]
            check_table(record, prior)
            report = dict(format="verid-source-impact/1", study=sid, revision=state["revision"],
                          stat=record["id"], withdrawn=not record["enabled"], pinned=old["id"],
                          current=new["id"], active=fid, versions=[old["version"], new["version"]],
                          column=scope["column"], recipe=doc["result"]["recipe"],
                          unit=scope["unit"], current_unit=new["unit"],
                          power=doc["result"].get("unit_power", 1), stated=doc["claim"]["stated"],
                          original=_measure(doc), trial=None, blocked=None, key_column=key, mapping=None)
            if new["origin"] != "synthetic":
                return dict(report, blocked="origin")
            if new["unit"] not in ("unknown", scope["unit"]):
                return dict(report, blocked="unit")
            if new["unit"] == "unknown" and assumed != scope["unit"]:
                return dict(report, blocked="unknown")
            if table is None:
                table = _table(db, new)
            return _compare(report, prior, table, doc, new)

        def eligible(result):
            return not (result["withdrawn"] or result["blocked"] or (result["mapping"] or {}).get("reason"))

        if also:
            results = [evaluate(record) for record in records]
            # Anchor individual candidates without granting a batch download.
            for item in results:
                if eligible(item):
                    item["review_sha256"] = sha(_receipt(item, old, new))
            return dict(format="verid-shared-impact/1", study=sid, revision=state["revision"],
                        pinned=old["id"], current=new["id"], active=fid, results=results)
        result = evaluate(stat)
        if eligible(result):
            raw = _receipt(result, old, new)
            result["review_sha256"] = sha(raw)
            if data.get("preview_review") is True or data.get("download_review") is True:
                if data.get("expect") != sha(raw):
                    raise Problem("revision_changed", 409)
                result["review"] = raw.decode("ascii")
        return result


def _compare(report, prior, table, doc, new):
    key = report["key_column"]
    index = report["column"] - 1
    scope = doc["projection"]["scope"]

    def block(code):
        return dict(report, blocked=code)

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


def _receipt(result, old, new):
    fields = ("column", "key_column", "recipe", "unit", "stated", "original", "trial",
              "mapping", "changed_rows", "delta")
    sources = [dict(kind=f["kind"], version=f["version"], unit=f["unit"],
                    sha256=f["objects"]["original"], parser=f["parser_sha256"]) for f in (old, new)]
    return canonical(dict(format="verid-impact-review/1", sources=sources,
                          **{name: result[name] for name in fields}))


def verify_review(raw, expected, originals):
    """Rebuild all arithmetic and row correspondences without a study database."""
    from .service import prepare, source_hash
    from .formats import parser_sources
    from .review import unit_name
    if sha(raw) != expected:
        raise Problem("anchor_mismatch")

    def require(ok):
        if not ok:
            raise Problem("source_mismatch")

    try:
        r = json.loads(raw.decode("ascii"))
        require(canonical(r) == raw and r["format"] == "verid-impact-review/1")
        col, key = r["column"], r["key_column"]
        require(type(col) is int and 1 <= col <= 1024)
        require(key is None or type(key) is int and 1 <= key <= 1024)
        require(len(r["sources"]) == len(originals) == 2)
        # Check both authorizations before starting either parser.
        for source, (suffix, content) in zip(r["sources"], originals):
            require(suffix in (".csv", ".xlsx") and "." + source["kind"] == suffix
                    and sha(content) == source["sha256"])
        local_parser = source_hash(parser_sources())
        if any(s["parser"] != local_parser for s in r["sources"]):
            raise Problem("review_parser_mismatch")
        files, tables = [], []
        for source, (suffix, content) in zip(r["sources"], originals):
            require(unit_name(source["unit"]) in ("unknown", r["unit"]))
            meta, parts = prepare("source"+suffix, content, {"unit": source["unit"]})
            meta.update(version=source["version"], objects={"original": sha(content)})
            files.append(meta)
            tables.append(json.loads(parts["preview"])["table"])
        old, new = files
        require(old["kind"] == new["kind"] and old["version"] != new["version"])
        prior, table = tables
        doc = construct(old["objects"]["original"], old["version"], col, r["unit"],
                        [row[col-1] for row in prior[1:]], r["stated"], r["recipe"])
        check_table({"packet": doc}, prior)
        report = dict(column=col, key_column=key, recipe=r["recipe"], unit=r["unit"],
                      stated=r["stated"], original=_measure(doc), blocked=None)
        result = _compare(report, prior, table, doc, new)
        require(not result["blocked"] and not (result["mapping"] or {}).get("reason"))
        if _receipt(result, old, new) != raw:
            raise Problem("review_result_mismatch")
        return dict(result, originals_checked=True, digest=expected, ledger_checked=False,
                    versions=[old["version"], new["version"]], source_units=[old["unit"], new["unit"]],
                    units_checked=False, identity_checked=False, version_labels_checked=False,
                    current_status="unknown", withdrawal_checked=False, report_linkable=True)
    except Problem as exc:
        # Problem inherits ValueError. Preserve actionable, path-free stage failures.
        if exc.code in ("review_parser_mismatch", "review_result_mismatch", "parser_timeout",
                        "parser_start_failed", "parser_unavailable", "source_mismatch"):
            raise
        raise Problem("source_mismatch") from exc
    except (TypeError, KeyError, IndexError, ValueError, RecursionError, AttributeError) as exc:
        raise Problem("source_mismatch") from exc
