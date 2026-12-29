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


def _pair_history(state, files, result, prior):
    """Intervals are local study event boundaries, never permissions or issue dates."""
    if prior is not None and (type(prior) is not str or len(prior) != 64
                              or any(c not in "0123456789abcdefABCDEF" for c in prior)):
        raise Problem("bad_request")
    sides = result["sides"]
    claims = [s["stat"] for s in sides]
    pins = [s["file"] for s in sides]
    names = {f["name"].casefold(): i for i, f in enumerate(files)}
    versions = {f["id"]: f for f in state["files"] if f["name"].casefold() in names}
    active, enabled = [None, None], [False, False]
    changes, windows = [], []
    joint = False
    for event in state["audit"]:
        kind, seq, linked = event["kind"], event["id"], event["related"]
        if kind in ("file.added", "file.selected"):
            fid = seq if kind == "file.added" else linked
            if fid not in versions:
                continue
            f = versions[fid]
            i = names[f["name"].casefold()]
            active[i] = fid
        elif kind in ("stat.saved", "stat.withdrawn", "stat.restored"):
            stat = seq if kind == "stat.saved" else linked
            if stat not in claims:
                continue
            i = claims.index(stat)
            enabled[i] = kind != "stat.withdrawn"
        else:
            continue
        now = active == pins and all(enabled)
        if now and not joint:
            windows.append(dict(start=seq, stop=None))
        elif not now and joint:
            windows[-1]["stop"] = seq
        joint = now
        changes.append(dict(event=seq, at=event["at"], kind=kind, side=i, active=active[i],
                            version=versions[active[i]]["version"], joint=joint))
    if active != [s["active"] for s in sides] or joint == result["historical"]:
        raise Problem("projection_mismatch")
    comparable = not result["blocked"] and result["mapping"]["pairs"]
    digest = sha(_cross_receipt(result)) if comparable else None
    match = ("not_supplied" if prior is None else "unavailable" if not digest
             else "same_content" if prior.lower() == digest else "different_content")
    return dict(format="verid-pair-history/1", through=state["revision"], changes=changes,
                windows=windows, joint=joint, review_digest=digest, prior=match,
                permissions_checked=False, issued_at=None, calibration_checked=False,
                sources=[dict(active=fid, version=versions[fid]["version"],
                              sha256=versions[fid]["objects"]["original"],
                              needs_recheck=fid != s["file"], withdrawn=s["withdrawn"],
                              pinned_verdict=s["verdict"]) for s, fid in zip(sides, active)])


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
        return _pinned(db, state, data, left, right, key)


def _pinned(db, state, data, left, right, key):
    sid = state["study"]["id"]
    records = [find(state.get("statistics", []), i, "no_claim") for i in (left, right)]
    files = [find(state["files"], r["file"]) for r in records]
    if files[0]["name"].casefold() == files[1]["name"].casefold():
        raise Problem("source_mismatch", 409)
    from .formats import parser_sources
    from .service import source_hash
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
    result = dict(format="verid-cross-source/1", study=sid, revision=state["revision"],
                  sides=sides, key_column=key, right_key=None, mapping=None, delta=None,
                  differences=[], blocked=None, historical=any(
                      x["withdrawn"] or x["active"] != x["file"] for x in sides),
                  same_bytes=files[0]["objects"]["original"] == files[1]["objects"]["original"])
    tracing = data.get("calibration_file") is not None or data.get("prior_package") is not None
    if tracing:
        if type(data.get("calibration_file")) is not int or data.get("approve_calibrations") is not True:
            raise Problem("consent_required", 403)
        result["calibration_scope"] = data["calibration_file"]
    if "brief_fields" in data and ("baseline" in data or tracing or data.get("lab") not in ("preview", "download")
                                   or type(data.get("revision")) is not int or data.get("approve_lab")):
        raise Problem("consent_required", 403)
    if "baseline" in data:
        if not tracing or data.get("prior_package") is not None:
            raise Problem("renewal_scope")
        result["renewal_scope"] = sha(canonical(data["baseline"]))
    result = _align(result, tables, data.get("confirm_conversion"))
    result["history"] = _pair_history(state, files, result, data.get("prior_review"))
    if "baseline" in data:
        return _renew(db, state, data, files, tables, result)
    mode = data.get("lab")
    if mode is not None and (mode not in ("preview", "download") or data.get("include_originals") is not True):
        raise Problem("consent_required", 403)
    wants_report = mode is not None or data.get("preview_review") is True or data.get("download_review") is True
    if tracing:
        if wants_report:
            raise Problem("consent_required", 403)
        if result["history"]["review_digest"]:
            from .measurement import calibration_history
            result["history"]["calibrations"] = calibration_history(
                db, state, files, result["history"], _cross_receipt(result), data)
        return result
    if (result["history"]["prior"] != "different_content" and not result["blocked"]
            and not result["historical"] and result["mapping"]["pairs"]):
        raw = _cross_receipt(result)
        result["review_sha256"] = sha(raw)
        if wants_report:
            if data.get("expect") != sha(raw):
                raise Problem("revision_changed", 409)
            if mode:
                from .measurement import assemble
                originals = [db.get(f["objects"]["original"]) for f in files]
                package, summary = assemble(raw, originals, data.get("calibration"))
                if "brief_fields" in data:
                    from .measurement import brief_export
                    return brief_export(summary, result["mapping"], data)
                if mode == "download":
                    if data.get("approve_lab") is not True or data.get("lab_digest") != summary["digest"]:
                        raise Problem("consent_required", 403)
                    summary["raw"] = package.decode("ascii")
                return summary
            result["review"] = raw.decode("ascii")
    elif wants_report:
        raise Problem("consent_required", 403)
    return result


CROSS = "verid-cross-review/1"


def _renew(db, state, data, files, tables, result):
    from .measurement import assemble, calibration_history, compare_measurements
    old = data["baseline"]
    if (not isinstance(old, dict) or set(old) != {"left", "right", "digest", "conversion"}
            or data.get("approve_renewal") is not True or data.get("approve_calibrations") is not True
            or data.get("include_originals") is not True or data.get("lab") not in ("preview", "download")
            or type(data.get("revision")) is not int or result["historical"]):
        raise Problem("consent_required", 403)
    if not result["history"]["review_digest"]:
        if result.get("conversion") and not result["conversion"]["applied"] and data["lab"] == "preview":
            return result
        raise Problem("renewal_scope")
    fid = data["calibration_file"]
    previous = _pinned(db, state, dict(calibration_file=fid, approve_calibrations=True,
                                      prior_package=old["digest"], confirm_conversion=old["conversion"]),
                       old["left"], old["right"], result["key_column"])
    past = previous["history"].get("calibrations")
    if not past or not past["prior_matches"]:
        raise Problem("renewal_anchor")
    for i, side in enumerate(previous["sides"]):
        if side["active"] != files[i]["id"]:
            raise Problem("renewal_scope")
        old_table = _table(db, find(state["files"], side["file"]))
        for col in (side["column"], previous["right_key"] if i else result["key_column"]):
            if col > len(tables[i][0]) or old_table[0][col-1] != tables[i][0][col-1]:
                raise Problem("renewal_scope")
    report = _cross_receipt(result)
    current = calibration_history(db, state, files, result["history"], report, data)
    active = next(r for r in current["records"] if r["file"] == fid)
    if "checks" not in active:
        raise Problem(active["status"])
    originals = [db.get(f["objects"]["original"]) for f in files]
    package, summary = assemble(report, originals, db.get(active["sha256"]).decode("ascii"))
    if summary["digest"] == old["digest"].lower():
        raise Problem("renewal_unchanged")
    prior = next(r for r in past["records"] if r["file"] in past["prior_matches"])
    summary["changes"] = compare_measurements(previous, result, prior["checks"], summary["checks"])
    summary["baseline"] = dict(digest=old["digest"].lower(), files=past["prior_matches"],
                               joint=previous["history"]["joint"], through=state["revision"],
                               withdrawn=[s["withdrawn"] for s in previous["sides"]],
                               calibration=fid, prior_calibration=prior["sha256"])
    if data["lab"] == "download":
        if (data.get("approve_lab") is not True or data.get("reviewed_changes") is not True
                or data.get("lab_digest") != summary["digest"]
                or data.get("renewal_digest") != sha(canonical(summary))):
            raise Problem("consent_required", 403)
        if data.get("link_mode") is not None:
            from .measurement import report_link
            summary["link"] = report_link(data["link_mode"], summary, previous, result)
        summary["raw"] = package.decode("ascii")
    else:
        summary["renewal_digest"] = sha(canonical(summary))
    return summary


def _cross_receipt(result):
    sources = [dict(kind=s["kind"], version=s["version"], unit=s["file_unit"],
                    sha256=s["source_sha256"], parser=s["parser_sha256"]) for s in result["sides"]]
    fields = ("column", "unit", "recipe", "power", "stated", "value", "n", "divisor", "verdict")
    claims = [{k: s[k] for k in fields} for s in result["sides"]]
    conversion = {k: v for k, v in result.get("conversion", {}).items() if k != "digest"}
    return canonical(dict(format=CROSS, sources=sources, claims=claims, conversion=conversion,
                          key_column=result["key_column"], right_key=result["right_key"],
                          mapping=result["mapping"], differences=result["differences"], delta=result["delta"]))


def _rebuild_cross(raw, expected, r, tables):
    sides = []
    for src, claim, table in zip(r["sources"], r["claims"], tables):
        col = claim["column"]
        if type(col) is not int or not 1 <= col <= len(table[0]):
            raise Problem("source_mismatch")
        doc = construct(src["sha256"], src["version"], col, claim["unit"],
                        [row[col-1] for row in table[1:]], claim["stated"], claim["recipe"])
        check_table({"packet": doc}, table)
        sides.append(dict(kind=src["kind"], version=src["version"], file_unit=src["unit"],
                          parser_sha256=src["parser"], source_sha256=src["sha256"], column=col,
                          recipe=doc["result"]["recipe"], power=doc["result"].get("unit_power", 1),
                          unit=claim["unit"], stated=claim["stated"], **_measure(doc)))
    result = dict(format=CROSS, sides=sides, key_column=r["key_column"], right_key=None,
                  mapping=None, delta=None, differences=[], blocked=None,
                  same_bytes=sides[0]["source_sha256"] == sides[1]["source_sha256"])
    result = _align(result, tables, None, replay=True)
    if result["blocked"] or not result["mapping"]["pairs"] or _cross_receipt(result) != raw:
        raise Problem("review_result_mismatch")
    return dict(result, originals_checked=True, digest=expected, ledger_checked=False,
                units_checked=False, identity_checked=False, version_labels_checked=False,
                current_status="unknown", withdrawal_checked=False, report_linkable=True)


def _align(result, tables, approval, *, replay=False):
    from .units import physical_scale
    a, b = result["sides"]
    key = result["key_column"]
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
        if not replay and approval is None:
            return dict(result, blocked="unit")
        if not replay and approval != digest:
            raise Problem("consent_required", 403)
        scaled = Fraction(b["value"]) * factor ** a["power"]
        if replay:
            del result["conversion"]["digest"]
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


def _cohort(prior, table, index, mapping, recipe, before, after):
    """Compare the six arithmetic paths through eight possible row sets."""
    from itertools import permutations
    from statistics import mean, pvariance, variance
    from .column import MEAN, POPULATION, SAMPLE
    pairs = mapping["pairs"]
    n = len(pairs)
    if not n or (recipe == SAMPLE and n < 2):
        return dict(n=n, reason="sample" if n else "no_overlap"), None
    calculate = {MEAN: mean, POPULATION: pvariance, SAMPLE: variance}[recipe]
    old = [decimal(prior[i-1][index]) for i, _ in pairs]
    new = [decimal(table[j-1][index]) for _, j in pairs]
    removed = [decimal(prior[i-1][index]) for i in mapping["removed"]]
    added = [decimal(table[j-1][index]) for j in mapping["added"]]
    actions = ("remove", "paired", "add")
    cache = {}

    def measure(done):
        key = frozenset(done)
        if key not in cache:
            rows = list(new if "paired" in key else old)
            if "remove" not in key:
                rows.extend(removed)
            if "add" in key:
                rows.extend(added)
            cache[key] = calculate(rows), len(rows)
        return cache[key]

    start, finish = Fraction(before), Fraction(after)
    if measure(())[0] != start or measure(actions)[0] != finish:
        raise Problem("projection_mismatch")
    paths = []
    terms = {a: set() for a in actions}
    for order in permutations(actions):
        previous = start
        steps = []
        for pos, action in enumerate(order, 1):
            value, count = measure(order[:pos])
            delta = value - previous
            terms[action].add(delta)
            steps.append(dict(action=action, n=count, divisor=count-int(recipe == SAMPLE),
                              value=str(value), delta=str(delta)))
            previous = value
        paths.append(steps)
    fixed = paths[0]
    cohort = dict(n=n, divisor=fixed[0]["divisor"], reason=None,
                  pinned=fixed[0]["value"], current=fixed[1]["value"],
                  **{step["action"]: step["delta"] for step in fixed})
    return cohort, dict(paths=paths, sensitive=[a for a in actions if len(terms[a]) > 1],
                        total=str(finish-start))


def _compare(report, prior, table, doc, new):
    report["source_digests"] = [doc["projection"]["scope"]["source_sha256"], new["objects"]["original"]]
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
            issues = {"blank": [], "unsupported": []}
            for row, value in enumerate(values, 2):
                try:
                    decimal(value)
                except Problem:
                    issues["blank" if not value.strip() else "unsupported"].append(row)
            report["invalid_rows"] = issues
            return block("number")
        raise
    check_table({"packet": trial}, table)
    changed = [i for i, (x, y) in enumerate(zip(doc["projection"]["values"], values), 2)
               if decimal(x) != decimal(y)]
    if paired:
        mapping["changed"] = [[i, j] for i, j in mapping["pairs"]
                              if decimal(prior[i-1][index]) != decimal(table[j-1][index])]
    measured = _measure(trial)
    if paired:
        cohort, orders = _cohort(prior, table, index, mapping, report["recipe"],
                                 report["original"]["value"], measured["value"])
        report["cohort"] = cohort
        if orders:
            report["order_check"] = orders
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


def verify_review(raw, expected, originals, *, approve_cross=False):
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
        require(canonical(r) == raw and r["format"] in ("verid-impact-review/1", CROSS))
        cross = r["format"] == CROSS
        key = r["key_column"]
        if cross:
            if approve_cross is not True:
                raise Problem("consent_required", 403)
            require(type(r["claims"]) is list and len(r["claims"]) == 2)
        else:
            col = r["column"]
            require(type(col) is int and 1 <= col <= 1024)
        require((not cross and key is None) or type(key) is int and 1 <= key <= 1024)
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
            claim = r["claims"][len(files)] if cross else r
            require(unit_name(source["unit"]) in ("unknown", claim["unit"]))
            meta, parts = prepare("source"+suffix, content, {"unit": source["unit"]})
            meta.update(version=source["version"], objects={"original": sha(content)})
            files.append(meta)
            tables.append(json.loads(parts["preview"])["table"])
        if cross:
            return _rebuild_cross(raw, expected, r, tables)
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
        if exc.code in ("consent_required", "review_parser_mismatch", "review_result_mismatch", "parser_timeout",
                        "parser_start_failed", "parser_unavailable", "source_mismatch"):
            raise
        raise Problem("source_mismatch") from exc
    except (TypeError, KeyError, IndexError, ValueError, RecursionError, AttributeError) as exc:
        raise Problem("source_mismatch") from exc
