"""Offline, deterministic projections of one Verid snapshot. Never dereference IRIs."""
from __future__ import annotations

from datetime import datetime
from hashlib import sha256
import re
from uuid import NAMESPACE_URL, uuid5

from . import __version__


_TYPES = {
    "csv": "text/csv",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pdf": "application/pdf",
    "png": "image/png",
    "txt": "text/plain",
    "json": "application/json",
    "html": "text/html",
    "svg": "image/svg+xml",
    "py": "text/plain",
    "provn": "text/provenance-notation",
}


def _number(value):
    if type(value) is not int or value < 1:
        raise ValueError("Invalid provenance identifier")
    return value


def _digest(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{64}", value):
        raise ValueError("Invalid provenance digest")
    return value


def _instant(value):
    if not isinstance(value, str) or not re.fullmatch(
            r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|\+00:00)", value, re.ASCII):
        raise ValueError("Invalid provenance time")
    datetime.fromisoformat(value)
    return value


def _snapshot(state):
    # Sequence numbers start over in another database, and a restored database
    # can branch. Scope *all* PROV names to this study's selected event head.
    digest = _digest(state["audit"][-1]["digest"])
    return uuid5(NAMESPACE_URL, "urn:verid:snapshot:" + digest).urn


def original(f):
    if f["kind"] not in {"csv", "xlsx", "docx", "pdf", "png"}:
        raise ValueError("Invalid original kind")
    return f"originals/{_number(f['id'])}.{f['kind']}"


def _ref(name):
    return {"@id": name}


def _file(path, parts):
    item = {"@id": path, "@type": "File", "name": path.rsplit("/", 1)[-1]}
    # The manifest is written last and covers this metadata. Index by name
    # only, so the package never depends on a checksum of itself.
    if path == "manifest.json":
        return item
    if isinstance(parts, dict) and isinstance(parts.get(path), bytes):
        item.update(contentSize=str(len(parts[path])), sha256=sha256(parts[path]).hexdigest())
    item["encodingFormat"] = _TYPES.get(path.rsplit(".", 1)[-1], "application/octet-stream")
    return item


def crate(state, paths, *, producer=__version__):
    """RO-Crate 1.2 mapping. Keep citations distinct from downstream checks."""
    files = {f["id"]: f for f in state["files"]}
    names = sorted((set(paths) | {"manifest.json"}) - {"ro-crate-metadata.json"})
    items = {name: _file(name, paths) for name in names}
    root = {
        "@id": "./", "@type": "Dataset", "name": state["study"]["name"],
        "description": "Local evidence review. Source labels are declarations, not proof of authenticity.",
        "datePublished": _instant(state["audit"][-1]["at"])[:10],
        "identifier": _ref("#snapshot"),
        "creator": _ref("#verid"),
        "license": _ref("NOTICE.txt"),
        "hasPart": [_ref(p) for p in names],
    }
    items["NOTICE.txt"]["description"] = "Item-level permissions and limitations of this review."
    graph = [
        {"@id": "ro-crate-metadata.json", "@type": "CreativeWork",
         "conformsTo": _ref("https://w3id.org/ro/crate/1.2"), "about": _ref("./")},
        root,
        {"@id": "#snapshot", "@type": "PropertyValue", "name": "Verid review snapshot",
         "value": _snapshot(state)},
        {"@id": "#verid", "@type": "SoftwareApplication", "name": "Verid",
         "softwareVersion": producer,
         "description": "Exporting application. Each result links to the exact source used in its run."},
        *items.values(),
    ]
    if state["runs"]:
        graph.append({"@id": "#reviewer", "@type": "Person", "name": "Local reviewer"})
    mentions = []
    for f in files.values():
        path = original(f)
        items[path].update(name=f["name"], alternateName=f["name"], description=f["source"],
                           license=_ref("NOTICE.txt") if f["license"] == "synthetic" else f["license"])
        items[f"previews/{f['id']}.json"]["isBasedOn"] = [_ref(path)] + [
            _ref(f"sources/{f['parser_sha256']}/{key[7:]}")
            for key in sorted(f["objects"]) if key.startswith("parser/")]
    for run in state["runs"]:
        rid = run["id"]
        raw = _ref(original(files[run["file"]]))
        metrics, chart = f"runs/{rid}/metrics.json", f"runs/{rid}/means.svg"
        code = run["result"]["code_sha256"]
        items[metrics]["isBasedOn"] = [raw] + [
            _ref(f"sources/{code}/{key[7:]}") for key in sorted(run["objects"]) if key.startswith("source/")]
        items[chart]["isBasedOn"] = _ref(metrics)
        items[f"runs/{rid}/environment.json"]["about"] = _ref(f"#run{rid}")
        graph.append({
            "@id": f"#run{rid}", "@type": "CreateAction", "name": f"Two-group contrast R{rid}",
            "agent": _ref("#reviewer"), "instrument": _ref("#verid"),
            "startTime": _instant(run["started"]), "endTime": _instant(run["ended"]),
            "object": raw, "result": [_ref(metrics), _ref(chart)],
        })
        mentions.append(_ref(f"#run{rid}"))
    for c in state["claims"]:
        cid = c["id"]
        subject = {
            "@id": f"#claim{cid}", "@type": "CreativeWork", "name": c["title"],
            "citation": _ref(original(files[c["source_id"]])),
            "description": (f"Revision {c['revision']} · {c['locator']} · "
                            f"{c['metric']} = {c['value']} ± {c['tolerance']} {c['unit']} · {c['status']}"),
        }
        if c["data_id"] is not None:
            subject["about"] = _ref(original(files[c["data_id"]]))
        if c["run_id"] is not None:
            # A reported value can contradict the result. Only the comparison
            # is based on that result, never the original assertion.
            subject["subjectOf"] = _ref(f"#check{cid}")
            graph.append({
                "@id": f"#check{cid}", "@type": "CreativeWork", "name": f"Comparison C{cid}",
                "about": _ref(subject["@id"]), "description": c["status"],
                "isBasedOn": [_ref(subject["@id"]), _ref(f"runs/{c['run_id']}/metrics.json")],
            })
        graph.append(subject)
        mentions.append(_ref(subject["@id"]))
    for stat in state.get("statistics", []):
        i = stat["id"]
        packet = stat["packet"]
        scope, result = packet["projection"]["scope"], packet["result"]
        source = original(files[stat["file"]])
        for key, parent, name, digest in (
                (f"#x{i}", source, f'Column {scope["column"]} rows 2–{scope["last_row"]}', result["input_sha256"]),
                (f"#y{i}", f"#x{i}", result["recipe"], packet["claim"]["result_sha256"]),
                (f"#z{i}", f"#y{i}", f'Statistical check Z{i} · {stat["status"]}', stat["packet_sha256"])):
            graph.append({"@id": key, "@type": "CreativeWork", "name": name, "identifier": digest,
                          "isBasedOn": _ref(parent), "subjectOf": _ref("evidence.json")})
        mentions.append(_ref(f"#z{i}"))
    for req in state["requirements"]:
        requirement = {
            "@id": f"#requirement{req['id']}", "@type": "CreativeWork", "name": req["name"],
            "citation": _ref(original(files[req["source_id"]])),
            "description": f"{req['status']} · {req['reason']}",
        }
        if req["file"] is not None:
            requirement["about"] = _ref(original(files[req["file"]]))
        graph.append(requirement)
        mentions.append(_ref(requirement["@id"]))
    if mentions:
        root["mentions"] = mentions
    return {"@context": "https://w3id.org/ro/crate/1.2/context", "@graph": graph}


def prov(state) -> bytes:
    """PROV-N subset. IDs, digests and timestamps are checked before interpolation."""
    lines = ["document", f"  prefix v <{_snapshot(state)}#>"]
    if state["runs"]:
        lines.extend(["  agent(v:reviewer, [prov:type='prov:Person'])",
                      "  agent(v:verid, [prov:type='prov:SoftwareAgent'])"])

    def entity(name, digest):
        lines.append(f'  entity(v:{name}, [v:sha256="{_digest(digest)}"])')

    for f in state["files"]:
        entity(f"f{_number(f['id'])}", f["objects"]["original"])
    for run in state["runs"]:
        i, source = _number(run["id"]), _number(run["file"])
        lines.append(f'  activity(v:r{i}, {_instant(run["started"])}, {_instant(run["ended"])})')
        entity(f"a{i}", run["result"]["code_sha256"])
        entity(f"e{i}", run["objects"]["environment"])
        entity(f"o{i}", run["objects"]["output"])
        entity(f"p{i}", run["objects"]["chart"])
        lines.extend([
            f'  used(v:r{i}, v:f{source}, -)', f'  used(v:r{i}, v:a{i}, -)',
            f'  used(v:r{i}, v:e{i}, -)', f'  wasAssociatedWith(v:r{i}, v:verid, -)',
            f'  wasAssociatedWith(v:r{i}, v:reviewer, -)',
            f'  wasGeneratedBy(v:o{i}, v:r{i}, -)', f'  wasGeneratedBy(v:p{i}, v:r{i}, -)',
            f'  wasDerivedFrom(v:o{i}, v:f{source})', f'  wasDerivedFrom(v:p{i}, v:o{i})',
        ])
    for c in state["claims"]:
        last = None
        for change in c["history"]:
            current, source = _number(change["id"]), _number(change["source_id"])
            lines.append(f"  entity(v:c{current})")
            lines.append(f"  wasDerivedFrom(v:c{current}, v:f{source})")
            if last:
                lines.append(f"  wasDerivedFrom(v:c{current}, v:c{last}, [prov:type='prov:Revision'])")
            last = current
        if c["run_id"] is not None:
            current = _number(last)
            lines.extend([f"  entity(v:k{current})", f"  wasDerivedFrom(v:k{current}, v:c{current})",
                          f"  wasDerivedFrom(v:k{current}, v:o{_number(c['run_id'])})"])
    for stat in state.get("statistics", []):
        i = _number(stat["id"])
        packet = stat["packet"]
        entity(f"x{i}", packet["result"]["input_sha256"])
        entity(f"y{i}", packet["claim"]["result_sha256"])
        # z identifies the local comparison packet, not the author's assertion in isolation.
        entity(f"z{i}", stat["packet_sha256"])
        lines.extend([f'  wasDerivedFrom(v:x{i}, v:f{_number(stat["file"])})',
                      f'  wasDerivedFrom(v:y{i}, v:x{i})', f'  wasDerivedFrom(v:z{i}, v:y{i})'])
    lines.append("endDocument")
    return ("\n".join(lines) + "\n").encode()
