"""Bounded offline measurement snapshots. Only the installed recipes are replayed."""
import base64
from datetime import date
import json
import re

from .column import MEAN, POPULATION, SAMPLE, decimal
from .ledger import Problem, canonical, sha

FORMAT = "verid-measurement/1"
LIMIT = 3 * 1024 * 1024
SOURCE_LIMIT = 1024 * 1024
HEADER = "side,source_sha256,version,unit,measured,valid_from,valid_through,standard,reading,tolerance"
FORMULAS = {MEAN: "sum(x)/n", SAMPLE: "sum((x-mean(x))^2)/(n-1)",
            POPULATION: "sum((x-mean(x))^2)/n"}


def _date(value):
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError
    return date.fromisoformat(value)


def _calibration(text, review):
    if not isinstance(text, str) or not text:
        raise Problem("calibration_missing")
    if not text.isascii() or len(text) > 4096 or "\r" in text.replace("\r\n", ""):
        raise Problem("calibration_invalid")
    lines = text.replace("\r\n", "\n").removesuffix("\n").split("\n")
    if lines[0] != HEADER or len(lines) > 3:
        raise Problem("calibration_invalid")
    if len(lines) < 3:
        raise Problem("calibration_missing")
    checks = []
    for i, row in enumerate(lines[1:]):
        source, claim = review["sources"][i], review["claims"][i]
        try:
            side, digest, version, unit, measured, start, end, ref, reading, tolerance = row.split(",")
            first, last, when = map(_date, (start, end, measured))
            residual = decimal(reading) - decimal(ref)
            limit = decimal(tolerance)
            if first > last or limit < 0:
                raise ValueError
        except ValueError as exc:
            raise Problem("calibration_invalid") from exc
        if (side != ("left", "right")[i] or digest != source["sha256"]
                or version != str(source["version"]) or unit != claim["unit"]):
            raise Problem("calibration_binding")
        issues = []
        if not first <= when <= last:
            issues.append("outside_window")
        if abs(residual) > limit:
            issues.append("outside_tolerance")
        checks.append(dict(side=side, line=i+2, measured=measured, start=start, end=end,
                           unit=unit, reference=ref, reading=reading, tolerance=tolerance,
                           residual=str(residual), issues=issues))
    return checks


def assemble(report, originals, calibration):
    review = json.loads(report)
    checks = _calibration(calibration, review)
    if any(len(b) > SOURCE_LIMIT for b in originals):
        raise Problem("lab_limit")
    recipe = review["claims"][0]["recipe"]
    protocol = dict(formula=FORMULAS[recipe], error="reading-standard",
                    criterion="abs(error)<=tolerance", difference="right_scaled-left",
                    key="exact-nonempty-unique/1", approval="explicit-snapshot-only",
                    edges=[["left", "left_claim"], ["right", "right_claim"],
                           ["left", "pairs"], ["right", "pairs"],
                           ["left_claim", "difference"], ["right_claim", "difference"],
                           ["scale", "difference"], ["pairs", "row_differences"],
                           ["scale", "row_differences"], ["calibration", "left_check"],
                           ["calibration", "right_check"], ["left", "left_check"],
                           ["right", "right_check"]])
    data = dict(format=FORMAT, review=review, protocol=protocol, checks=checks,
                calibration=calibration, calibration_sha256=sha(calibration.encode()),
                originals=[base64.b64encode(b).decode("ascii") for b in originals])
    raw = canonical(data)
    if len(raw) > LIMIT:
        raise Problem("lab_limit")
    inventory = [
        dict(kind=src["kind"], version=src["version"], sha256=src["sha256"], size=len(content),
             key=review["key_column" if i == 0 else "right_key"], column=claim["column"],
             n=claim["n"], value=claim["value"], unit=claim["unit"], power=claim["power"])
        for i, (src, claim, content) in enumerate(zip(review["sources"], review["claims"], originals))
    ]
    return raw, dict(digest=sha(raw), checks=checks, protocol=protocol,
                     inventory=inventory, review_sha256=sha(report), delta=review["delta"],
                     pairs=len(review["mapping"]["pairs"]), differences=len(review["differences"]),
                     calibration_sha256=data["calibration_sha256"], size=len(raw))


def calibration_history(db, state, files, history, report, data):
    """Read only the explicitly selected synthetic calibration series in this study."""
    from .review import find
    fid, prior = data.get("calibration_file"), data.get("prior_package")
    if data.get("approve_calibrations") is not True or type(fid) is not int:
        raise Problem("consent_required", 403)
    selected = find(state["files"], fid)
    name = selected["name"].casefold()
    if not selected["active"] or name in {f["name"].casefold() for f in files}:
        raise Problem("calibration_binding")
    chain = {f["id"]: f for f in state["files"] if f["name"].casefold() == name}
    if len(chain) > 16:
        raise Problem("calibration_limit")
    if any(f["kind"] != "csv" or f["origin"] != "synthetic" for f in chain.values()):
        raise Problem("consent_required", 403)
    if prior is not None and (not isinstance(prior, str) or not re.fullmatch("[a-fA-F0-9]{64}", prior)):
        raise Problem("bad_request")
    review = json.loads(report)
    originals = [db.get(f["objects"]["original"]) for f in files] if prior else []
    if any(len(b) > SOURCE_LIMIT for b in originals):
        raise Problem("lab_limit")
    records, matches = {}, []
    for key, f in chain.items():
        item = records[key] = dict(file=key, version=f["version"], sha256=f["objects"]["original"])
        if f["size"] > 4096:
            item.update(status="calibration_invalid")
            continue
        raw = db.get(item["sha256"])
        try:
            text = raw.decode("ascii")
            checks = _calibration(text, review)
        except UnicodeDecodeError:
            item.update(status="calibration_invalid")
            continue
        except Problem as error:
            item.update(status=error.code)
            continue
        item.update(status="warning" if any(x["issues"] for x in checks) else "within_limits",
                    checks=checks)
        if prior and sha(assemble(report, originals, text)[0]) == prior.lower():
            matches.append(key)

    # Compare only like-bound records. A changed measurement date is a new assertion.
    baseline = matches[0] if matches else next((k for k, v in records.items() if "checks" in v), None)
    for item in records.values():
        if "checks" in item:
            item["changed_dates"] = [x["side"] for x, ref in zip(item["checks"], records[baseline]["checks"])
                                     if x["measured"] != ref["measured"]]
    # Intersect file selections and claim events in ledger order, never wall-clock order.
    pair = {x["event"]: x for x in history["changes"]}
    intervals = []
    active, joint = None, False
    for event in state["audit"]:
        seq, kind = event["id"], event["kind"]
        if seq in pair:
            joint = pair[seq]["joint"]
        elif kind in ("file.added", "file.selected"):
            key = seq if kind == "file.added" else event["related"]
            if key not in records:
                continue
            active = key
        else:
            continue
        if intervals:
            intervals[-1]["stop"] = seq
        status = records[active]["status"] if active else "calibration_missing"
        intervals.append(dict(start=seq, stop=None, at=event["at"], kind=kind, file=active,
                              joint=joint, status=status))
    if active != fid or joint != history["joint"]:
        raise Problem("projection_mismatch")
    return dict(format="verid-calibration-history/1", records=list(records.values()),
                intervals=intervals, active=active, status=records[active]["status"],
                prior_matches=matches, compared=prior is not None, authenticated=False,
                baseline=baseline, measurement_date_changed=bool(records[active].get("changed_dates")),
                correction_applied=False)


def compare_measurements(before, after, old_checks, checks):
    """Compare explicit positions. Offline, common provenance remains unverified."""
    from fractions import Fraction
    if (before["key_column"], before["right_key"]) != (after["key_column"], after["right_key"]):
        raise Problem("renewal_scope")
    sides = []
    for i, (a, b) in enumerate(zip(before["sides"], after["sides"])):
        if any(a[k] != b[k] for k in ("kind", "recipe", "unit", "power", "column", "parser_sha256")):
            raise Problem("renewal_scope")
        prior, now = old_checks[i], checks[i]
        sides.append(dict(before_version=a["version"], after_version=b["version"],
                          before_sha256=a["source_sha256"], after_sha256=b["source_sha256"],
                          bytes_changed=a["source_sha256"] != b["source_sha256"],
                          before_value=a["value"], after_value=b["value"],
                          value_change=str(Fraction(b["value"]) - Fraction(a["value"])),
                          before_verdict=a["verdict"], after_verdict=b["verdict"],
                          before_stated=a["stated"], after_stated=b["stated"],
                          before_check=prior, after_check=now, check_changed=prior != now))
    return dict(sides=sides, before_delta=before["delta"], after_delta=after["delta"],
                delta_change=str(Fraction(after["delta"]) - Fraction(before["delta"])),
                before_unequal=len(before["differences"]), after_unequal=len(after["differences"]),
                identity_verified=False, permissions_verified=False)


def verify_lab(raw, expected, *, approved=False):
    from .impact import CROSS, verify_review
    if approved is not True:
        raise Problem("consent_required", 403)
    if type(raw) is not bytes or not 0 < len(raw) <= LIMIT:
        raise Problem("lab_limit")
    if sha(raw) != expected:
        raise Problem("anchor_mismatch")
    try:
        data = json.loads(raw.decode("ascii"))
        review = data["review"]
        if (data["format"] != FORMAT or review["format"] != CROSS or canonical(data) != raw
                or type(data["originals"]) is not list or len(data["originals"]) != 2):
            raise Problem("lab_invalid")
        originals = [base64.b64decode(b, validate=True) for b in data["originals"]]
        if any(not 0 < len(b) <= SOURCE_LIMIT for b in originals):
            raise Problem("lab_limit")
        report = canonical(review)
        if len(report) > 65536:
            raise Problem("lab_invalid")
        inputs = [("." + s["kind"], b) for s, b in zip(review["sources"], originals)]
        result = verify_review(report, sha(report), inputs, approve_cross=True)
        rebuilt, summary = assemble(report, originals, data["calibration"])
        if raw != rebuilt:
            raise Problem("lab_invalid")
        return dict(summary, review=result, current_status="unknown", calibration_authenticated=False)
    except Problem:
        raise
    except (KeyError, TypeError, IndexError, ValueError, RecursionError, AttributeError) as exc:
        raise Problem("lab_invalid") from exc


LINK = "verid-report-link/1"
LOCAL = "verid-local-link/1"
LINK_LIMIT = 32768


def _node(digest, report, calibration, sides):
    return dict(package=digest, report=report, calibration=calibration,
                sources=[dict(sha256=s["source_sha256"], version=s["version"]) for s in sides])


def report_link(mode, summary, previous, result):
    if mode not in ("local", "minimal"):
        raise Problem("link_invalid")
    base = summary["baseline"]
    edge = dict(format=LINK, package_format=FORMAT,
                parent=_node(base["digest"], previous["history"]["review_digest"],
                             base["prior_calibration"], previous["sides"]),
                child=_node(summary["digest"], summary["review_sha256"],
                            summary["calibration_sha256"], result["sides"]))
    if mode == "local":
        def claims(pair):
            return [dict(saved=s["stat"], withdrawn=s["withdrawn"],
                         toggles=[e["event"] for e in pair["history"]["changes"]
                                  if e["side"] == i and e["kind"] in ("stat.withdrawn", "stat.restored")])
                    for i, s in enumerate(pair["sides"])]
        edge = dict(format=LOCAL, edge=edge, through=base["through"],
                    parent_claims=claims(previous), child_claims=claims(result))
    raw = canonical(edge)
    check_link(raw, sha(raw))
    return dict(raw=raw.decode("ascii"), digest=sha(raw))


def _validate_link(doc):
    def require(condition):
        if not condition:
            raise Problem("link_invalid")

    def number(v):
        return type(v) is int and 0 < v < 2**53

    edge = doc
    if doc["format"] not in (LOCAL, LINK):
        raise Problem("link_version")
    if doc["format"] == LOCAL:
        require(set(doc) == {"format", "edge", "through", "parent_claims", "child_claims"})
        edge = doc["edge"]
        require(number(doc["through"]))
        seen = {}
        for role in ("parent_claims", "child_claims"):
            pair = doc[role]
            require(type(pair) is list and len(pair) == 2)
            for c in pair:
                require(set(c) == {"saved", "withdrawn", "toggles"})
                start, events = c["saved"], c["toggles"]
                require(number(start) and type(events) is list and all(map(number, events)))
                seq = [start, *events]
                require(seq == sorted(set(seq)) and seq[-1] <= doc["through"])
                require(c["withdrawn"] is bool(len(events) % 2))
                require(role != "child_claims" or not c["withdrawn"])
                for event in seq:
                    require(seen.setdefault(event, c) == c)
            require(pair[0]["saved"] != pair[1]["saved"])
    if edge["format"] != LINK or edge["package_format"] != FORMAT:
        raise Problem("link_version")
    require(set(edge) == {"format", "package_format", "parent", "child"})
    for role in ("parent", "child"):
        node = edge[role]
        require(set(node) == {"package", "report", "calibration", "sources"})
        sources = node["sources"]
        require(type(sources) is list and len(sources) == 2)
        for s in sources:
            require(set(s) == {"sha256", "version"} and number(s["version"]))
        for digest in [node["package"], node["report"], node["calibration"], *(s["sha256"] for s in sources)]:
            require(re.fullmatch("[0-9a-f]{64}", digest))
    require(edge["parent"]["package"] != edge["child"]["package"])
    return edge


def check_link(raw, digest, parent=None, child=None, *, approved=False):
    if not 0 < len(raw) <= LINK_LIMIT:
        raise Problem("link_invalid")
    if sha(raw) != digest:
        raise Problem("anchor_mismatch")
    try:
        doc = json.loads(raw.decode("ascii"))
        if canonical(doc) != raw:
            raise Problem("link_invalid")
        edge = _validate_link(doc)
    except Problem:
        raise
    except (TypeError, ValueError, KeyError, IndexError, RecursionError, AttributeError) as exc:
        raise Problem("link_invalid") from exc
    result = dict(record=doc, missing=[], replayed=[], changes=None, current_status="unknown",
                  local_events_verified=False, issuance_verified=False)
    verified = []
    for role, content in (("parent", parent), ("child", child)):
        if content is None:
            result["missing"].append(role)
            continue
        if approved is not True:
            raise Problem("consent_required", 403)
        node = edge[role]
        if sha(content) != node["package"]:
            raise Problem("link_" + role)
        lab = verify_lab(content, node["package"], approved=True)
        actual = _node(lab["digest"], lab["review_sha256"], lab["calibration_sha256"], lab["review"]["sides"])
        if actual != node:
            raise Problem("link_binding")
        verified.append(lab)
        result["replayed"].append(role)
    if len(verified) == 2:
        a, b = verified
        result["changes"] = compare_measurements(a["review"], b["review"], a["checks"], b["checks"])
    return result


def check_chain(items):
    """Check supplied edges in order. No inference about unobserved history."""
    if not 1 <= len(items) <= 32:
        raise Problem("link_limit")
    nodes = []
    for position, (raw, digest) in enumerate(items, 1):
        doc = check_link(raw, digest)["record"]
        edge = doc.get("edge", doc)
        if nodes and edge["parent"] != nodes[-1]:
            return dict(connected=False, mismatch_at=position, replayed=False)
        if not nodes:
            nodes.append(edge["parent"])
        nodes.append(edge["child"])
    packages = [node["package"] for node in nodes]
    return dict(connected=True, packages=packages, repeated=len(set(packages)) != len(packages),
                replayed=False, issuance_verified=False, complete_history_verified=False)


def check_tree(items, anchors, packages=(), *, approved=False):
    """One content-addressed tree. Local assertions stay on their respective edges."""
    if not 1 <= len(items) <= 32 or len(anchors) != len(items):
        raise Problem("tree_count")
    if packages and approved is not True:
        raise Problem("consent_required", 403)
    if len(packages) > 8 or sum(map(len, packages)) > 2 * LIMIT:
        raise Problem("tree_size")
    if any(type(h) is not str or not re.fullmatch("[0-9a-f]{64}", h) for h in anchors):
        raise Problem("anchor_mismatch")
    if len(set(anchors)) != len(items) or set(anchors) != {sha(raw) for raw in items}:
        raise Problem("anchor_mismatch")

    nodes, children, incoming = {}, {}, {}
    for raw in items:
        digest = sha(raw)
        doc = check_link(raw, digest)["record"]
        edge = doc.get("edge", doc)
        for role in ("parent", "child"):
            node = edge[role]
            key = node["package"]
            if nodes.setdefault(key, node) != node:
                raise Problem("tree_conflict")
        parent, child = edge["parent"]["package"], edge["child"]["package"]
        if child in incoming:
            raise Problem("tree_duplicate" if incoming[child]["parent"] == parent else "tree_merge")
        children.setdefault(parent, []).append(child)
        incoming[child] = dict(parent=parent, digest=digest,
                               snapshot={k: doc[k] for k in ("through", "parent_claims", "child_claims")}
                               if "edge" in doc else None)
    roots = set(nodes) - set(incoming)
    if len(roots) > 1:
        raise Problem("tree_disconnected")
    order = []

    def visit(key, depth):
        order.append((key, depth))
        for child in sorted(children.get(key, [])):
            visit(child, depth + 1)

    if roots:
        visit(next(iter(roots)), 0)
    if len(order) != len(nodes):
        raise Problem("tree_cycle")
    supplied = {sha(p): p for p in packages}
    if len(supplied) != len(packages) or not supplied.keys() <= nodes.keys():
        raise Problem("tree_package")
    verified = {}
    for key, raw in supplied.items():
        lab = verify_lab(raw, key, approved=True)
        if _node(key, lab["review_sha256"], lab["calibration_sha256"], lab["review"]["sides"]) != nodes[key]:
            raise Problem("link_binding")
        verified[key] = lab
    rows = []
    for key, depth in order:
        link = incoming.get(key)
        parent = link and link["parent"]
        changes = None
        if key in verified and parent in verified:
            a, b = verified[parent], verified[key]
            delta = compare_measurements(a["review"], b["review"], a["checks"], b["checks"])
            changes = delta["delta_change"]
        lab = verified.get(key)
        unit = None
        if lab:
            s = lab["inventory"][0]
            unit = s["unit"] + ("²" if s["power"] == 2 else "")
        rows.append(dict(node=nodes[key], depth=depth, incoming=link, children=len(children.get(key, [])),
                         replayed=bool(lab), delta=lab["delta"] if lab else None, unit=unit,
                         delta_change=changes, warnings=[c["issues"] for c in lab["checks"]] if lab else None))
    return dict(rows=rows, replayed=len(verified), forks=sum(len(v) > 1 for v in children.values()),
                complete_history_verified=False, local_events_verified=False, current_status="unknown",
                issuance_verified=False)


BRIEF = "verid-measurement-brief/1"
BRIEF_LIMIT = 512
BRIEF_FIELDS = frozenset(("rows_differ", "statistic_differs", "calibration_warning"))


def selected_flags(summary, mapping, fields):
    """Only three fixed binary questions. No pass-through values or source fingerprints."""
    if (type(fields) is not list or not 1 <= len(fields) <= len(BRIEF_FIELDS)
            or any(type(k) is not str or k not in BRIEF_FIELDS for k in fields)
            or len(set(fields)) != len(fields)):
        raise Problem("brief_fields")
    flags = dict(rows_differ=bool(mapping["added"] or mapping["removed"] or summary["differences"]),
                 statistic_differs=summary["delta"] != "0",
                 calibration_warning=any(c["issues"] for c in summary["checks"]))
    return canonical(dict(format=BRIEF, flags={k: flags[k] for k in fields}))


def brief_export(summary, mapping, data):
    raw = selected_flags(summary, mapping, data["brief_fields"])
    receipt = dict(raw=raw.decode("ascii"), digest=sha(raw))
    if data["lab"] == "download":
        if (data.get("approve_brief") is not True or data.get("brief_digest") != receipt["digest"]
                or data.get("lab_digest") != summary["digest"]):
            raise Problem("consent_required", 403)
    # Keep the full digest only in the local preview for stale-input detection.
    elif data["lab"] == "preview":
        receipt["local_anchor"] = summary["digest"]
        receipt["preview_revision"] = data["revision"]
    return receipt


def check_brief(raw, digest, package=None, package_digest=None, *, approved=False, comparison=None):
    if not 0 < len(raw) <= BRIEF_LIMIT:
        raise Problem("brief_invalid")
    if sha(raw) != digest:
        raise Problem("anchor_mismatch")
    try:
        doc = json.loads(raw.decode("ascii"))
        flags = doc["flags"]
        valid = (canonical(doc) == raw and set(doc) == {"format", "flags"} and doc["format"] == BRIEF
                 and type(flags) is dict and bool(flags) and flags.keys() <= BRIEF_FIELDS
                 and all(type(value) is bool for value in flags.values()))
    except (TypeError, ValueError, KeyError, RecursionError):
        valid = False
    if not valid:
        raise Problem("brief_invalid")
    result = dict(flags=flags, replayed=False, current_status="unknown", origin_verified=False,
                  permission_verified=False, anonymous=False)
    records = [(raw, flags)]
    if comparison is not None:
        other = check_brief(*comparison)
        records.append((comparison[0], other["flags"]))
        result["second_flags"] = other["flags"]
    a = set(flags)
    b = set(result.get("second_flags", {}))
    conflicts = sorted(k for k in a & b if flags[k] != result["second_flags"][k])
    result["scope"] = dict(visible=sorted(a | b), withheld=sorted(BRIEF_FIELDS - a - b),
                           added=sorted(b - a), overlap=sorted(a & b), conflicts=conflicts,
                           identical_bytes=comparison is not None and raw == comparison[0],
                           sizes=[len(blob) for blob, _ in records], common_origin_verified=False,
                           digest_source_verified=False, originals_in_record=False)
    if package is not None or package_digest is not None:
        if approved is not True or package is None or package_digest is None:
            raise Problem("consent_required", 403)
        if conflicts:
            raise Problem("brief_conflict")
        full = verify_lab(package, package_digest, approved=True)
        if any(selected_flags(full, full["review"]["mapping"], list(keys)) != blob for blob, keys in records):
            raise Problem("brief_mismatch")
        result["replayed"] = True
    return result
