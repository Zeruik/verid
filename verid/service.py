"""Use cases for the local workbench. No user-supplied script is executable."""
from __future__ import annotations

import base64
import binascii
from copy import deepcopy
import json
from pathlib import Path

from . import __version__
from .calculation import chart, check_result
from .ledger import Ledger, Problem, canonical, sha, utc
from .previews import verified_preview
from .review import METRICS, STATUSES, file_index, filename, find, label, numeric, project, provenance, unit_name

MAX_FILES = 200
MAX_CLAIMS = 250
MAX_RUNS = 150
MAX_EXPORT = 64 * 1024 * 1024
DEMO = "Two-group measurements"
DEMO_LICENSE = dict(origin="synthetic", license="synthetic", unit="1", source="Verid · TechABJ · synthetic example")


def source_hash(files):
    return sha(canonical({k: sha(v) for k, v in files.items()}))


def prepare(name, raw, info):
    from .formats import parse_document, parser_sources, DocumentError

    name = filename(name)
    try:
        parsed = parse_document(name, raw)
    except DocumentError as exc:
        import subprocess
        from .formats import _ISOLATION
        if isinstance(exc.__context__, subprocess.TimeoutExpired):
            raise Problem("parser_timeout", 503) from exc
        if isinstance(exc.__context__, OSError):
            raise Problem("parser_start_failed", 503) from exc
        if str(exc) == _ISOLATION:
            raise Problem("parser_unavailable", 503) from exc
        raise Problem("document_rejected") from exc
    sources = parser_sources()
    table = parsed["table"]
    meta = dict(name=name, kind=parsed["kind"], size=len(raw), metadata=parsed["metadata"],
                warnings=parsed["warnings"], parser_sha256=source_hash(sources),
                table_sha256=sha(canonical(table)) if table else None,
                rows=max(len(table)-1, 0), unit=unit_name(info.get("unit", "unknown")) if table else "unknown",
                **{k: v for k, v in info.items() if k != "unit"})
    return meta, {"original": raw, "preview": canonical(parsed),
                  **{"parser/" + k: v for k, v in sources.items()}}


def upload_items(items):
    if not isinstance(items, list) or not 1 <= len(items) <= 8:
        raise Problem("invalid_upload")
    pending, names, total = [], set(), 0
    for raw in items:
        if not isinstance(raw, dict) or raw.get("consent") is not True:
            raise Problem("license_required", 403)
        name = filename(raw.get("name"))
        if name.casefold() in names:
            raise Problem("duplicate_name")
        names.add(name.casefold())
        info = provenance(raw.get("origin"), raw.get("license"), raw.get("source"))
        info["unit"] = unit_name(raw.get("unit", "unknown"))
        try:
            data = base64.b64decode(raw.get("data"), validate=True)
        except (binascii.Error, ValueError, TypeError) as exc:
            raise Problem("invalid_upload") from exc
        total += len(data)
        if total > 8 * 1024 * 1024 or len(data) > 4 * 1024 * 1024:
            raise Problem("upload_limit", 413)
        pending.append(prepare(name, data, info))
    return pending


def store_file(db, study, material, prior, *, actor="reviewer"):
    meta, content = material
    versions = [f for f in prior if f["name"].casefold() == meta["name"].casefold()]
    key = sha(content["original"])
    for f in versions:
        if (f["active"] and f["objects"]["original"] == key
                and f["parser_sha256"] == meta["parser_sha256"]
                and f["objects"]["preview"] == sha(content["preview"])
                and f["origin"] == meta["origin"] and f["license"] == meta["license"]
                and f["unit"] == meta["unit"]
                and (meta["origin"] == "synthetic" or f["source"] == meta["source"])):
            return f["id"], False
    if len(prior) >= MAX_FILES:
        raise Problem("file_limit", 413)
    refs = {k: db.put(data) for k, data in content.items()}
    seq = db.add(study, "file.added", dict(**meta, objects=refs, version=len(versions)+1),
                 actor=actor)
    return seq, True


def demo_materials():
    from .fixtures import sample_documents

    return [prepare(name, data, DEMO_LICENSE) for name, data in sample_documents().items()]


def create(db, name, materials=None):
    if len(db.studies()) >= 50:
        raise Problem("study_limit", 413)
    sid = db.add(None, "study.created", {"name": label(name, 70), "demo": bool(materials)})
    db.focus(sid)
    if not materials:
        return sid
    ids = {}
    for material in materials:
        ids[material[0]["name"]] = store_file(db, sid, material, [], actor="fixture")[0]
    csv, report = "observations.csv", "report.docx"
    for title, metric, value, source, locator in (
        ("Reported difference", "difference", "3", report, "¶ 2"),
        ("Figure · treatment", "treatment_mean", "13", "figure.png", "Fig. 1 · treatment bar"),
        ("Reported control", "control_mean", "10", report, "¶ 2"),
        ("Reported treatment", "treatment_mean", "13", report, "¶ 2"),
        ("Figure · control", "control_mean", "10", "figure.png", "Fig. 1 · control bar"),
    ):
        db.add(sid, "claim.added", dict(title=title, metric=metric, value=value, tolerance="0",
               source_id=ids[source], dataset=csv, locator=locator, method="fixture", unit="1"),
               actor="fixture")
    db.add(sid, "requirement.added", dict(name="calibration.csv", source_id=ids["protocol.pdf"],
           reason="Independent calibration required by the protocol"), actor="fixture")
    db.add(sid, "mirror.added", dict(left=csv, right="observations.xlsx"), actor="fixture")
    return sid


def initialize(path, *, empty=False, readonly=False):
    with Ledger(path, readonly=readonly, create=not readonly) as db:
        checked = db.verify()
        if checked["studies"]:
            return db.studies()[0]["id"]
        if readonly:
            raise Problem("no_study")
        materials = None if empty else demo_materials()
        with db.transaction(write=True):
            if db.studies():
                return db.studies()[0]["id"]
            return create(db, "Untitled study" if empty else DEMO, materials)


def projection(db, sid):
    from .analysis import code_digest

    return project(db.events(sid), code_digest())


def snapshot(db, sid=None):
    studies = db.studies()
    if sid is None and studies:
        sid = db.preferred() or studies[0]["id"]
    if type(sid) is not int:
        raise Problem("no_study", 404)
    state = projection(db, sid)
    for record in state.get("statistics", []):
        old = find(state["files"], record["file"])
        record["alternatives"] = [f["id"] for f in state["files"] if f["id"] != old["id"]
                                  and f["name"].casefold() == old["name"].casefold()
                                  and f["origin"] == "synthetic"]
    return dict(**state, studies=studies, readonly=db.readonly, version=__version__)


def current_file(state, file_id):
    f = find(state["files"], file_id, "no_file")
    if not f["active"]:
        raise Problem("inactive_file", 409)
    return f


def preview(db, state, file_id, offset=0, *, limit=60, cache=None):
    f = find(state["files"], file_id, "no_file")
    parsed = verified_preview(db, f, cache).copy()
    table = parsed.pop("table")
    if type(offset) is not int or offset < 0 or offset > max(len(table)-1, 0):
        raise Problem("bad_offset")
    if table:
        parsed.update(header=table[0], rows=table[1+offset:1+offset+limit],
                      offset=offset, total=len(table)-1)
    return {"file": f, **(deepcopy(parsed) if cache is not None else parsed)}


def compare_files(db, state, left, right, *, cache=None):
    first, second = (find(state["files"], i, "no_file") for i in (left, right))
    a, b = (verified_preview(db, x, cache) for x in (first, second))
    tabular = bool(a["table"] and b["table"])
    rows_a, rows_b = (x["table"] if tabular else [[line] for line in x["text"].splitlines()]
                      for x in (a, b))
    changed, examples = 0, []
    for i in range(max(len(rows_a), len(rows_b))):
        r1 = rows_a[i] if i < len(rows_a) else []
        r2 = rows_b[i] if i < len(rows_b) else []
        for j in range(max(len(r1), len(r2))):
            before = r1[j] if j < len(r1) else None
            after = r2[j] if j < len(r2) else None
            if before != after:
                changed += 1
                if len(examples) < 40:
                    examples.append(dict(row=i+1, column=j+1, before=before, after=after))
    return dict(before=first, after=second, changed=changed, examples=examples, tabular=tabular,
                same_bytes=first["objects"]["original"] == second["objects"]["original"])


def check_capacity(db, sid):
    """Refuse an unexportable transaction while rollback can still protect the study."""
    events = list(db.events(sid))
    sizes = dict(db.db.execute("SELECT sha,length(bytes) FROM objects"))
    # Includes every referenced snapshot, even when a shared source will only be written once.
    estimate = 512 * 1024
    for ev in events:
        estimate += 10 * len(canonical(ev)) + 3500
        estimate += sum(sizes[v] for v in ev["body"].get("objects", {}).values())
    if estimate >= MAX_EXPORT * 0.8:
        from .bundle import _payload
        _payload(projection(db, sid), events, db.get)


def record_run(db, state, request):
    from .analysis import AnalysisError, analysis_sources, run_analysis

    if request.get("approved") is not True:
        raise Problem("consent_required", 403)
    item = current_file(state, request.get("file"))
    if item["origin"] != "synthetic":
        raise Problem("synthetic_only", 403)
    if item["kind"] not in ("csv", "xlsx"):
        raise Problem("table_required")
    if len(state["runs"]) >= MAX_RUNS:
        raise Problem("run_limit", 413)
    sid = state["study"]["id"]
    raw = db.get(item["objects"]["original"])
    if sha(raw) != item["objects"]["original"]:
        raise Problem("object_corrupt", 409)
    table = json.loads(db.get(item["objects"]["preview"]))["table"]
    if sha(canonical(table)) != item["table_sha256"]:
        raise Problem("input_mismatch", 409)
    started = utc()
    result = None

    def fail(code, row=None):
        details = dict(file=item["id"], name=item["name"], started=started, ended=utc(),
                       captured_revision=state["revision"], raw_sha256=item["objects"]["original"],
                       error=code, row=row, discarded_output=result["output_sha256"] if result else None)
        db.add(sid, "run.failed", details, actor="runner")
        check_capacity(db, sid)
        return dict(failed=True, code=code, row=row)

    try:
        sources = analysis_sources()
        result = run_analysis(table, approved=True)
        ended = utc()
        payload = check_result(table, result)
        if result["code_sha256"] != source_hash(sources) or result["code_sha256"] != state["recipe_sha256"]:
            raise Problem("code_mismatch", 409)
    except (AnalysisError, Problem) as exc:
        with db.transaction(write=True):
            return fail(exc.code, getattr(exc, "row", None))
    with db.transaction(write=True):
        if db.revision(sid) != state["revision"]:
            return fail("revision_changed")
        refs = {"output": db.put(canonical(payload)), "chart": db.put(chart(result)),
                "environment": db.put(canonical(result["environment"])),
                **{"source/" + k: db.put(v) for k, v in sources.items()}}
        rid = db.add(sid, "run.completed", dict(file=item["id"], name=item["name"],
                     raw_sha256=item["objects"]["original"], objects=refs, started=started, ended=ended,
                     result=result, approval="reviewer · single run", check="independent_fraction"),
                     actor="runner")
        check_capacity(db, sid)
    return {"run": rid}


def change(db, state, op, data, uploads=None):
    sid = state["study"]["id"]
    if op == "import":
        if len(state["files"]) + len(uploads) > MAX_FILES:
            raise Problem("file_limit", 413)
        imported = [store_file(db, sid, m, state["files"]) for m in uploads]
        return dict(added=sum(new for _, new in imported),
                    duplicate=sum(not new for _, new in imported), files=[i for i, _ in imported])
    if op == "select":
        item = find(state["files"], data.get("file"), "no_file")
        if item["active"]:
            raise Problem("already_active", 409)
        return dict(event=db.add(sid, "file.selected", dict(file=item["id"], name=item["name"],
                    reason=label(data.get("reason"), 300))))
    if op == "toggle-stat":
        from .stat_records import toggle
        db.verify()
        return toggle(db, state, data)
    if op == "claim":
        if len(state["claims"]) >= MAX_CLAIMS:
            raise Problem("claim_limit", 413)
        metric = data.get("metric")
        if metric not in METRICS:
            raise Problem("bad_metric")
        dataset = filename(data.get("dataset"))
        if not dataset.lower().endswith((".csv", ".xlsx")):
            raise Problem("table_required")
        src = current_file(state, data.get("source_id"))
        body = dict(title=label(data.get("title"), 100), metric=metric,
                    value=numeric(data.get("value"), metric), source_id=src["id"],
                    tolerance=numeric(data.get("tolerance", 0), metric, tolerance=True),
                    locator=label(data.get("locator"), 160), dataset=dataset, method="manual",
                    unit=unit_name(data.get("unit", "unknown"), metric))
        return dict(claim=db.add(sid, "claim.added", body))
    if op == "require":
        src = current_file(state, data.get("source_id"))
        name = filename(data.get("name"))
        if any(r["name"].casefold() == name.casefold() and r["source_id"] == src["id"]
               for r in state["requirements"]):
            raise Problem("duplicate_name")
        return dict(event=db.add(sid, "requirement.added", dict(name=name, source_id=src["id"],
                    reason=label(data.get("reason"), 300))))
    if op == "mirror":
        left, right = (current_file(state, data.get(k)) for k in ("left", "right"))
        if left == right or not all(f["table_sha256"] for f in (left, right)):
            raise Problem("table_required")
        if any({m["left_id"], m["right_id"]} == {left["id"], right["id"]} for m in state["mirrors"]):
            raise Problem("duplicate_name")
        return dict(event=db.add(sid, "mirror.added", dict(left=left["name"], right=right["name"])))
    if op in ("revise", "undo", "review"):
        c = find(state["claims"], data.get("claim"), "no_claim")
        reason = label(data.get("reason"), 500)
        if op == "review":
            status = data.get("review")
            if status not in STATUSES:
                raise Problem("invalid_review")
            return dict(event=db.add(sid, "review.recorded", dict(claim=c["id"], review=status,
                        reason=reason, scope=c["scope"])))
        if op == "undo":
            if not c["undo_stack"]:
                raise Problem("no_history", 409)
            previous = find(c["history"], c["undo_stack"][-1])
            dataset = previous.get("dataset", c["history"][0]["dataset"])
            unit = previous["unit"]
            tolerance = previous["tolerance"]
            value, source_id, locator = (previous[k] for k in ("value", "source_id", "locator"))
        else:
            dataset = filename(data.get("dataset", c["dataset"]))
            unit = unit_name(data.get("unit", c["unit"]), c["metric"])
            if unit != c["unit"] and c["tolerance"] != "0" and "tolerance" not in data:
                raise Problem("confirm_tolerance")
            tolerance = numeric(data.get("tolerance", c["tolerance"]), c["metric"], tolerance=True)
            if not dataset.lower().endswith((".csv", ".xlsx")):
                raise Problem("table_required")
            value = numeric(data.get("value"), c["metric"])
            source_id = current_file(state, data.get("source_id", c["source_id"]))["id"]
            locator = label(data.get("locator", c["locator"]), 160)
        if (value, source_id, locator, dataset, unit, tolerance) == (
                c["value"], c["source_id"], c["locator"], c["dataset"], c["unit"], c["tolerance"]):
            raise Problem("no_changes")
        return dict(event=db.add(sid, "claim.revised", dict(claim=c["id"], reason=reason,
                    value=value, source_id=source_id, locator=locator, dataset=dataset, unit=unit, operation=op,
                    tolerance=tolerance, previous=c["revision"])))
    raise Problem("unknown_action", 404)


def review_summary(state, mode='bands'):
    """Fixed vocabulary and counts only. Never serialize a study field or object hash."""
    rows = {status: dict(open=0, contested=0, reviewed=0) for status in
            ("missing", "source_changed", "stale", "unverified", "unit_unknown",
             "unit_conflict", "match", "conflict")}
    for claim in state["claims"]:
        rows[claim["status"]][claim["review"]] += 1
    total = len(state["claims"])
    for stat in state.get("statistics", []):
        if stat["enabled"]:
            rows[stat["status"]]["open"] += 1
            total += 1
    if mode == "bands":
        # Include zero in the smallest bucket. Do not publish totals, margins,
        # a digest of the original table, or any study-specific identifiers.
        def band(n):
            return "0-4" if n < 5 else "5-9" if n < 10 else "10-19" if n < 20 else "20+"

        match = sum(rows["match"].values())
        conflict = sum(rows["conflict"].values())
        payload = dict(format="verid-bands/1", bands=dict(
            match=band(match), conflict=band(conflict),
            unresolved=band(total - match - conflict)))
    elif mode == "exact":
        payload = dict(format="verid-review/1", counts=rows, claims=total,
                       missing_requirements=sum(r["status"] == "missing" for r in state["requirements"]))
    else:
        raise Problem("invalid_summary_mode")
    return dict(summary=payload, sha256=sha(canonical(payload)))


def perform(path: Path, op: str, data: dict, *, readonly=False, preview_cache=None):
    """UI and CLI share the same permissions, optimistic revision checks and writes."""
    if not isinstance(data, dict):
        raise Problem("bad_request")
    if op == "reconcile":
        if type(data.get("revision")) is not int:
            raise Problem("revision_changed", 409)
        from .impact import reconcile
        return reconcile(path, data)
    if op == "impact":
        if type(data.get("revision")) is not int:
            raise Problem("revision_changed", 409)
        from .impact import impact
        return impact(path, data)
    if op == "recovery":
        from .recovery import recovery
        return recovery(path, data, readonly=readonly)
    if op == "inspect-brief":
        from .measurement import check_brief
        if data.get("approve_brief") is not True:
            raise Problem("consent_required", 403)
        raw, package = data.get("raw"), data.get("package")
        if type(raw) is not str or not raw.isascii():
            raise Problem("brief_invalid")
        if package is not None and (type(package) is not str or not package.isascii()):
            raise Problem("lab_invalid")
        comparison = None
        if "second" in data or "second_digest" in data:
            other = data.get("second")
            if type(other) is not str or not other.isascii():
                raise Problem("brief_invalid")
            comparison = (other.encode("ascii"), data.get("second_digest"))
        return check_brief(raw.encode("ascii"), data.get("digest"),
                           package.encode("ascii") if package is not None else None,
                           data.get("package_digest"), approved=data.get("approve_lab"), comparison=comparison)
    if op == "inspect-tree":
        from .measurement import check_tree, LIMIT, LINK_LIMIT
        if data.get("approve_link") is not True:
            raise Problem("consent_required", 403)
        links, anchors, packages = (data.get(k) for k in ("links", "anchors", "packages"))
        if any(type(v) is not list for v in (links, anchors, packages)):
            raise Problem("link_invalid")
        if len(links) > 32 or len(packages) > 8:
            raise Problem("tree_count")

        def content(value, limit):
            if type(value) is not str or not value.isascii() or not 0 < len(value) <= limit:
                raise Problem("link_invalid")
            return value.encode("ascii")

        return check_tree([content(v, LINK_LIMIT) for v in links], anchors,
                          [content(v, LIMIT) for v in packages], approved=data.get("approve_lab"))
    if op == "inspect-link":
        from .measurement import check_link
        if data.get("approve_link") is not True:
            raise Problem("consent_required", 403)

        def content(name):
            value = data.get(name)
            if value is None and name != "raw":
                return None
            if type(value) is not str or not value.isascii():
                raise Problem("link_invalid")
            return value.encode("ascii")

        return check_link(content("raw"), data.get("digest"), content("parent"), content("child"),
                          approved=data.get("approve_lab"))
    if op == "inspect-lab":
        from .measurement import verify_lab
        raw = data.get("raw")
        if type(raw) is not str or not raw.isascii():
            raise Problem("lab_invalid")
        return verify_lab(raw.encode("ascii"), data.get("digest"), approved=data.get("approve_lab"))
    if op in ("inspect-impact", "inspect-lineage"):
        from .formats import MAX_BYTES
        from .impact import verify_review
        if data.get("consent") is not True:
            raise Problem("consent_required", 403)
        raw, digest, inputs = (data.get(k) for k in ("raw", "digest", "inputs"))
        if (not isinstance(raw, str) or not raw.isascii() or not 0 < len(raw) <= 65536
                or not isinstance(digest, str) or sha(raw.encode("ascii")) != digest):
            raise Problem("anchor_mismatch")
        if op == "inspect-lineage":
            from .lineage_reader import verify
            if len(raw) > 32768:
                raise Problem("lineage_invalid")
            try:
                report = verify(raw.encode("ascii"), digest)
            except (ValueError, TypeError, KeyError, IndexError, AttributeError, ArithmeticError, RecursionError):
                raise Problem("lineage_invalid") from None
            if inputs == [] and data.get("approve_original") is not True:
                return report
            if data.get("approve_original") is not True:
                raise Problem("consent_required", 403)
            if "groups" in report:
                slot = data.get("slot")
                if slot not in ("A", "B"):
                    raise Problem("consent_required", 403)
                report = dict(report["groups"][slot], slot=slot, format=report["format"], sha256=digest)
            elif "slot" in data:
                raise Problem("lineage_invalid")
            if "withheld" in report["disclosure"].values():
                raise Problem("lineage_incomplete")
        if not isinstance(inputs, list) or len(inputs) != (1 if op == "inspect-lineage" else 2):
            raise Problem("invalid_upload")
        originals = []
        for item in inputs:
            if (not isinstance(item, dict) or set(item) != {"suffix", "data"}
                    or item["suffix"] not in (".csv", ".xlsx") or not isinstance(item["data"], str)
                    or len(item["data"]) > ((MAX_BYTES + 2) // 3) * 4):
                raise Problem("invalid_upload")
            try:
                content = base64.b64decode(item["data"], validate=True)
            except (ValueError, binascii.Error) as exc:
                raise Problem("invalid_upload") from exc
            if not 0 < len(content) <= MAX_BYTES:
                raise Problem("upload_limit")
            originals.append((item["suffix"], content))
        if op == "inspect-lineage":
            from .stat_records import replay_lineage
            return replay_lineage(report, *originals[0])
        return verify_review(raw.encode("ascii"), digest, originals, approve_cross=data.get("approve_cross"))
    if op == "inspect-column":
        from .column import inspect_column
        return inspect_column(data.get("raw"), data.get("digest"), show_values=True)
    if op == "inspect-slice":
        from .transfer import inspect_slice
        return inspect_slice(data.get("raw"), data.get("digest"))
    if op == "updates":
        from .updates import check_update
        return check_update(__version__, consent=data.get("consent") is True)
    sid = data.get("study")
    with Ledger(path, readonly=readonly) as db:
        if op == "state":
            with db.transaction():
                return snapshot(db, sid)
        if op == "focus":
            with db.transaction(write=True):
                db.focus(sid)
                return snapshot(db, sid)
        if op == "check":
            with db.transaction():
                if "after" in data or "head" in data:
                    return db.verify_since(data.get("after"), data.get("head"))
                return db.verify()
        if type(sid) is not int and op != "create":
            raise Problem("no_study", 404)
        if op in ("preview", "compare", "image", "raw", "chart", "history", "export", "summary", "slice", "column", "recheck-stat", "lineage"):
            with db.transaction():
                if op == "chart":
                    return db.run_chart(sid, data.get("run"))
                if op in ("preview", "compare", "image", "raw"):
                    if not db.revision(sid):
                        raise Problem("no_study", 404)
                    state = file_index(db.events(sid, files_only=True))
                else:
                    state = projection(db, sid)
                if op == "preview":
                    return preview(db, state, data.get("file"), data.get("offset", 0), cache=preview_cache)
                if op == "compare":
                    return compare_files(db, state, data.get("left"), data.get("right"), cache=preview_cache)
                if op in ("image", "raw"):
                    f = find(state["files"], data.get("file"), "no_file")
                    if op == "image" and f["kind"] != "png":
                        raise Problem("image_required")
                    return db.get(f["objects"]["original"])
                from .history import at_revision, compare
                db.check_revision(sid, data.get("revision"))
                if op == "history":
                    before = at_revision(db, sid, data.get("at_revision"), state["recipe_sha256"])
                    return compare(before, state)
                if data.get("consent") is not True:
                    raise Problem("consent_required", 403)
                if op == "lineage":
                    from .stat_records import lineage
                    db.verify()
                    return lineage(db, state, data)
                if op == "recheck-stat":
                    from .stat_records import recheck
                    db.verify()
                    return recheck(db, state, data.get("stat"))
                if op == "column":
                    from .column import preview_column
                    db.verify()
                    return preview_column(db, state, data)
                if op == "slice":
                    from .transfer import export_slice
                    db.verify()
                    return export_slice(state, data.get("claim"))
                if op == "summary":
                    db.verify()
                    return review_summary(state, data.get("mode", "bands"))
                if "at_revision" in data and (type(data["at_revision"]) is not int
                                             or data["at_revision"] != state["revision"]):
                    state = at_revision(db, sid, data["at_revision"], state["recipe_sha256"])
                # Reuse exactly the SHA-checked bytes of this snapshot in this read transaction.
                needed = {v for group in ("files", "runs") for row in state[group]
                          for v in row["objects"].values()}
                verified = {}
                db.verify(retain=verified, needed=needed)
                from .bundle import export_bundle
                return export_bundle(db, state, verified=verified)
        if readonly:
            raise Problem("read_only", 403)
        if op == "create":
            materials = demo_materials() if data.get("demo") is True else None
            with db.transaction(write=True):
                sid = create(db, data.get("name"), materials)
            outcome = {"created": sid}
        else:
            with db.transaction():
                db.check_revision(sid, data.get("revision"))
                state = projection(db, sid)
            if op == "save-stat":
                from .stat_records import prepare_record
                with db.transaction():
                    db.check_revision(sid, data.get("revision"))
                    db.verify()
                    record = prepare_record(db, state, data)
                with db.transaction(write=True):
                    db.check_revision(sid, data.get("revision"))
                    outcome = dict(stat=db.add(sid, "stat.saved", record))
                    check_capacity(db, sid)
            elif op == "run":
                outcome = record_run(db, state, data)
            else:
                uploads = upload_items(data.get("files")) if op == "import" else None
                with db.transaction(write=True):
                    db.check_revision(sid, data.get("revision"))
                    outcome = change(db, state, op, data, uploads)
                    check_capacity(db, sid)
        with db.transaction():
            return {"outcome": outcome, "state": snapshot(db, sid)}
