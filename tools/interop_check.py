"""Read Verid's synthetic ZIPs offline, independently of the Verid package.

This is a regression reader for a documented subset, not a general JSON-LD,
PROV-N or HTML validator. Never import, extract, execute or dereference members.
"""
from __future__ import annotations

import argparse
from datetime import date, datetime
from hashlib import sha256
from html.parser import HTMLParser
import io
import json
from pathlib import Path
import re
import sys
from uuid import NAMESPACE_URL, uuid5
import zipfile

SPEC = "https://w3id.org/ro/crate/1.2"
DESCRIPTOR = "ro-crate-metadata.json"
MAX_SIZE = 64 * 1024 * 1024


class InterchangeError(ValueError):
    """A stable check code. No untrusted data or local paths."""


def require(condition, code):
    if not condition:
        raise InterchangeError(code)


def digest(blob):
    return sha256(blob).hexdigest()


def canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()


def _unique(items):
    result = dict(items)
    require(len(result) == len(items), "duplicate_json_key")
    return result


def _json(blob):
    return json.loads(blob.decode("utf-8"), object_pairs_hook=_unique)


def _parts(raw):
    require(0 < len(raw) <= MAX_SIZE + 2 * 1024 * 1024, "zip_size")
    with zipfile.ZipFile(io.BytesIO(raw), "r") as archive:
        records = archive.infolist()
        require(1 <= len(records) <= 3000 and sum(i.file_size for i in records) <= MAX_SIZE, "zip_size")
        require(len({i.filename.casefold() for i in records}) == len(records), "duplicate_member")
        parts = {}
        for item in records:
            name = item.filename
            require(re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9._/-]{0,220}", name)
                    and all(p and not p.endswith(".") for p in name.split("/"))
                    and item.orig_filename == name and item.external_attr >> 16 == 0o100644
                    and item.compress_type == zipfile.ZIP_STORED and not item.flag_bits
                    and item.file_size == item.compress_size, "unsafe_member")
            parts[name] = archive.read(item)
    manifest = _json(parts["manifest.json"])
    require(manifest["format"] == "verid-evidence/1"
            and set(manifest["files"]) == set(parts) - {"manifest.json"}, "manifest_members")
    for name, record in manifest["files"].items():
        require(record == dict(sha256=digest(parts[name]), size=len(parts[name])), "member_checksum")
    return parts


def _original(file):
    return f"originals/{file['id']}.{file['kind']}"


def _sources(parts, record, prefix, signature):
    names = [key[len(prefix):] for key in record["objects"] if key.startswith(prefix)]
    keys = {name: record["objects"][prefix + name] for name in names}
    require(names and signature == digest(canonical(keys)), "code_digest")
    for name, key in keys.items():
        require(digest(parts[f"sources/{signature}/{name}"]) == key, "code_snapshot")


def _check_evidence(parts, state):
    events = _json(parts["events.json"])
    study = state["study"]["id"]
    require(events[0]["seq"] == study and events[-1]["seq"] == state["revision"]
            and len(events) == len(state["audit"]), "study_scope")
    previous = None
    for entry, audit in zip(events, state["audit"], strict=True):
        body = {k: v for k, v in entry.items() if k != "digest"}
        require(entry["study"] == study and entry["seq"] == audit["id"]
                and digest(canonical(body)) == entry["digest"] == audit["digest"], "event_digest")
        if previous:
            require(entry["seq"] > previous["seq"], "event_order")
            if entry["seq"] == previous["seq"] + 1:
                require(entry["prev"] == previous["digest"], "event_chain")
        previous = entry

    graph = state["graph"]
    nodes = {n["id"]: n for n in graph["nodes"]}
    edges = {(e["source"], e["rel"], e["target"]) for e in graph["links"]}
    require(len(nodes) == len(graph["nodes"]) and len(edges) == len(graph["links"])
            and all(a in nodes and b in nodes for a, _, b in edges), "graph_endpoint")
    files = {f["id"]: f for f in state["files"]}
    runs = {r["id"]: r for r in state["runs"]}
    for fid, file in files.items():
        raw, preview = parts[_original(file)], parts[f"previews/{fid}.json"]
        require(digest(raw) == file["objects"]["original"] == nodes[f"f{fid}"]["sha256"]
                and len(raw) == file["size"] and digest(preview) == file["objects"]["preview"],
                "original_or_preview")
        data = _json(preview)
        require(data["kind"] == file["kind"] and data["metadata"] == file["metadata"], "preview_metadata")
        if data["table"]:
            require(digest(canonical(data["table"])) == file["table_sha256"], "table_digest")
        _sources(parts, file, "parser/", file["parser_sha256"])
    for rid, run in runs.items():
        file = files[run["file"]]
        result = run["result"]
        _sources(parts, run, "source/", result["code_sha256"])
        expected = {k: result[k] for k in ("metrics", "exact", "sensitivity")}
        require(result["input_sha256"] == file["table_sha256"]
                and run["raw_sha256"] == file["objects"]["original"]
                and result["output_sha256"] == run["objects"]["output"]
                and parts[f"runs/{rid}/metrics.json"] == canonical(expected)
                and parts[f"runs/{rid}/environment.json"] == canonical(result["environment"]), "run_result")
        for key, name in (("chart", "means.svg"), ("output", "metrics.json"), ("environment", "environment.json")):
            require(digest(parts[f"runs/{rid}/{name}"]) == run["objects"][key], "run_object")
        require({(f"r{rid}", "used", f"f{run['file']}"), (f"r{rid}", "executed", f"a{rid}"),
                 (f"r{rid}", "ran_in", f"e{rid}"), (f"o{rid}", "generated_by", f"r{rid}"),
                 (f"p{rid}", "derived_from", f"o{rid}")} <= edges, "run_edges")
    for claim in state["claims"]:
        cid, fid, rid = claim["id"], claim["data_id"], claim["run_id"]
        key = f"c{cid}"
        require((key, "cites", f"f{claim['source_id']}") in edges
                and nodes[key]["status"] == claim["status"]
                and nodes[key]["revision"] == claim["history"][-1]["id"], "claim_citation")
        if rid is not None:
            relation = ("incomparable" if claim["matches"] is None else
                        "agrees_with" if claim["matches"] else "contradicted_by")
            require((key, relation, f"o{rid}") in edges and (key, "tested_against", f"f{fid}") in edges
                    and runs[rid]["file"] == fid and runs[rid]["latest"], "claim_result")
        elif fid is not None:
            require((key, "intended_input", f"f{fid}") in edges, "intended_input")
        else:
            require((key, "requires", f"d{cid}") in edges and claim["status"] == "missing", "claim_gap")
    for item in state["requirements"]:
        relation = "requires" if item["source_current"] else "previously_required"
        key = f"q{item['id']}"
        require((f"f{item['source_id']}", relation, key) in edges
                and nodes[key]["status"] == item["status"], "requirement_citation")
        if item["file"] is not None:
            require((key, "located", f"f{item['file']}") in edges, "requirement_file")
    for stat in state.get("statistics", []):
        i, packet = stat["id"], stat["packet"]
        relation = "agrees_with" if packet["claim"]["status"] == "match" else "contradicted_by"
        require({(f"x{i}", "derived_from", f"f{stat['file']}"), (f"y{i}", "derived_from", f"x{i}"),
                 (f"z{i}", relation, f"y{i}")} <= edges, "stat_edges")
        require(nodes[f"z{i}"]["sha256"] == digest(canonical(packet)) == stat["packet_sha256"]
                and nodes[f"x{i}"]["sha256"] == digest(canonical(packet["projection"])) == packet["result"]["input_sha256"]
                and nodes[f"y{i}"]["sha256"] == digest(canonical(packet["result"])) == packet["claim"]["result_sha256"],
                "stat_binding")
    return len(nodes), len(edges)


def _ref(value):
    require(isinstance(value, dict) and set(value) == {"@id"}
            and isinstance(value["@id"], str), "not_flat_reference")
    return value["@id"]


def _refs(values):
    require(isinstance(values, list), "reference_list")
    names = {_ref(v) for v in values}
    require(len(names) == len(values), "duplicate_reference")
    return names


def _check_crate(parts, state):
    crate = _json(parts[DESCRIPTOR])
    require(crate["@context"] == SPEC + "/context", "crate_context")
    nodes = {v["@id"]: v for v in crate["@graph"]}
    require(len(nodes) == len(crate["@graph"]), "duplicate_crate_id")
    descriptor = nodes[DESCRIPTOR]
    require(descriptor["@type"] == "CreativeWork" and _ref(descriptor["about"]) == "./"
            and _ref(descriptor["conformsTo"]) == SPEC, "descriptor")
    root = nodes["./"]
    require(root["@type"] == "Dataset" and root["name"] == state["study"]["name"]
            and root["description"] and _ref(root["license"]) == "NOTICE.txt"
            and date.fromisoformat(root["datePublished"]).isoformat() == state["audit"][-1]["at"][:10],
            "crate_root")
    identity = nodes[_ref(root["identifier"])]
    require(_ref(root["creator"]) in nodes, "dangling_crate_reference")
    require(identity["@type"] == "PropertyValue"
            and nodes[_ref(root["creator"])]["@type"] == "SoftwareApplication"
            and nodes["NOTICE.txt"]["description"], "crate_metadata")
    snapshot = identity["value"]
    require(snapshot == uuid5(NAMESPACE_URL, "urn:verid:snapshot:" + state["audit"][-1]["digest"]).urn,
            "snapshot_scope")
    seen, queue = set(), [DESCRIPTOR]
    while queue:
        key = queue.pop()
        if key in seen:
            continue
        require(key in nodes, "dangling_crate_reference")
        seen.add(key)
        node = nodes[key]
        require(isinstance(node["@type"], str) and node["@type"], "crate_node_type")
        for prop, value in node.items():
            if key == DESCRIPTOR and prop == "conformsTo":
                continue
            for child in (value if isinstance(value, list) else [value]):
                if not isinstance(child, str):
                    queue.append(_ref(child))
    require(seen == nodes.keys(), "unreachable_crate_node")
    names = _refs(root["hasPart"])
    require(names == parts.keys() - {DESCRIPTOR}
            and names == {k for k, v in nodes.items() if v["@type"] == "File"}, "crate_files")
    for name in names:
        item = nodes[name]
        if name == "manifest.json":
            require(set(item) == {"@id", "@type", "name"}, "manifest_cycle")
            continue
        require(item["sha256"] == digest(parts[name]) and item["contentSize"] == str(len(parts[name]))
                and item["encodingFormat"] and item["name"], "crate_file_bytes")
    files = {f["id"]: _original(f) for f in state["files"]}
    for f in state["files"]:
        preview = nodes[f"previews/{f['id']}.json"]
        sources = {f"sources/{f['parser_sha256']}/{key[7:]}" for key in f["objects"] if key.startswith("parser/")}
        require(_refs(preview["isBasedOn"]) == {files[f["id"]]} | sources
                and nodes[files[f["id"]]]["alternateName"] == f["name"], "crate_preview")
    for run in state["runs"]:
        rid = run["id"]
        action = nodes[f"#run{rid}"]
        metrics, chart = f"runs/{rid}/metrics.json", f"runs/{rid}/means.svg"
        original = files[run["file"]]
        require(action["@type"] == "CreateAction" and _ref(action["object"]) == original
                and _refs(action["result"]) == {metrics, chart}
                and nodes[_ref(action["agent"])]["@type"] == "Person"
                and nodes[_ref(action["instrument"])]["@type"] == "SoftwareApplication"
                and action["startTime"] == run["started"] and action["endTime"] == run["ended"]
                and datetime.fromisoformat(run["started"]) <= datetime.fromisoformat(run["ended"]), "crate_action")
        code = run["result"]["code_sha256"]
        sources = {f"sources/{code}/{key[7:]}" for key in run["objects"] if key.startswith("source/")}
        require(_refs(nodes[metrics]["isBasedOn"]) == {original} | sources
                and _ref(nodes[chart]["isBasedOn"]) == metrics
                and _ref(nodes[f"runs/{rid}/environment.json"]["about"]) == action["@id"], "crate_run_edges")
    for claim in state["claims"]:
        item = nodes[f"#claim{claim['id']}"]
        require(_ref(item["citation"]) == files[claim["source_id"]] and claim["locator"] in item["description"]
                and item["name"] == claim["title"] and "isBasedOn" not in item, "crate_claim_citation")
        value = f"{claim['metric']} = {claim['value']} ± {claim['tolerance']} {claim['unit']}"
        description = f"Revision {claim['revision']} · {claim['locator']} · {value} · {claim['status']}"
        require(item["@type"] == "CreativeWork" and item["description"] == description, "crate_claim_value")
        require(item.get("about", {}).get("@id") == files.get(claim["data_id"]), "crate_claim_input")
        if claim["run_id"] is not None:
            check = nodes[_ref(item["subjectOf"])]
            require(check["@id"] == f"#check{claim['id']}" and check["@type"] == "CreativeWork"
                    and _ref(check["about"]) == item["@id"] and check["description"] == claim["status"]
                    and _refs(check["isBasedOn"]) == {item["@id"], f"runs/{claim['run_id']}/metrics.json"},
                    "crate_comparison")
        else:
            require("subjectOf" not in item, "phantom_comparison")
    for req in state["requirements"]:
        item = nodes[f"#requirement{req['id']}"]
        require(_ref(item["citation"]) == files[req["source_id"]]
                and item.get("about", {}).get("@id") == files.get(req["file"])
                and item["name"] == req["name"], "crate_requirement")
    for stat in state.get("statistics", []):
        i, packet = stat["id"], stat["packet"]
        parent = files[stat["file"]]
        for prefix, value in (("x", packet["result"]["input_sha256"]), ("y", packet["claim"]["result_sha256"]),
                              ("z", stat["packet_sha256"])):
            key = f"#{prefix}{i}"
            require(_ref(nodes[key]["isBasedOn"]) == parent and nodes[key]["identifier"] == value, "crate_stat")
            parent = key
    return len(nodes), len(names), snapshot


def _check_prov(parts, state, snapshot):
    """Parse the restricted grammar rather than comparing regenerated lines."""
    lines = [line.strip() for line in parts["provenance.provn"].decode("ascii").splitlines()]
    require(lines[:2] == ["document", f"prefix v <{snapshot}#>"] and lines[-1] == "endDocument",
            "prov_scope")
    nodes, relations = {}, set()
    for line in lines[2:-1]:
        m = re.fullmatch(r"([A-Za-z]+)\(v:([a-z0-9]+)(?:, (.*))?\)", line)
        require(m, "prov_syntax")
        op, first, args = m.groups()
        if op in {"entity", "activity", "agent"}:
            require(first not in nodes, "duplicate_prov_node")
            if op == "entity":
                pair = re.fullmatch(r'\[v:sha256="([a-f0-9]{64})"\]', args or "")
                require(args is None or pair, "prov_entity")
                nodes[first] = (op, pair[1] if pair else None)
            elif op == "activity":
                start, end = args.split(", ")
                require(datetime.fromisoformat(start) <= datetime.fromisoformat(end), "prov_time")
                nodes[first] = (op, start, end)
            else:
                role = re.fullmatch(r"\[prov:type='prov:(Person|SoftwareAgent)'\]", args or "")
                require(role, "prov_agent")
                nodes[first] = (op, role[1])
        else:
            require(op in {"used", "wasGeneratedBy", "wasAssociatedWith", "wasDerivedFrom"}, "prov_relation")
            if op == "wasDerivedFrom":
                ref = re.fullmatch(r"v:([a-z0-9]+)(, \[prov:type='prov:Revision'\])?", args or "")
                if ref and ref[2]:
                    op = "revision"
            else:
                ref = re.fullmatch(r"v:([a-z0-9]+), -", args or "")
            require(ref and (op, first, ref[1]) not in relations, "prov_relation")
            relations.add((op, first, ref[1]))
    require(all(a in nodes and b in nodes for _, a, b in relations), "prov_endpoint")
    expected = {f"f{f['id']}": ("entity", f["objects"]["original"]) for f in state["files"]}
    if state["runs"]:
        expected.update(reviewer=("agent", "Person"), verid=("agent", "SoftwareAgent"))
    links = set()
    for run in state["runs"]:
        rid, fid = run["id"], run["file"]
        activity, metrics, chart = f"r{rid}", f"o{rid}", f"p{rid}"
        expected[activity] = ("activity", run["started"], run["ended"])
        expected[f"a{rid}"] = ("entity", run["result"]["code_sha256"])
        expected[f"e{rid}"] = ("entity", run["objects"]["environment"])
        expected[metrics] = ("entity", run["objects"]["output"])
        expected[chart] = ("entity", run["objects"]["chart"])
        links.update(("used", activity, value) for value in (f"f{fid}", f"a{rid}", f"e{rid}"))
        links.update(("wasAssociatedWith", activity, actor) for actor in ("reviewer", "verid"))
        links.update(("wasGeneratedBy", value, activity) for value in (metrics, chart))
        links.update({("wasDerivedFrom", metrics, f"f{fid}"), ("wasDerivedFrom", chart, metrics)})
    for claim in state["claims"]:
        last = None
        for change in claim["history"]:
            current = f"c{change['id']}"
            expected[current] = ("entity", None)
            links.add(("wasDerivedFrom", current, f"f{change['source_id']}"))
            if last:
                links.add(("revision", current, last))
            last = current
        if claim["run_id"] is not None:
            node = f"k{claim['revision']}"
            expected[node] = ("entity", None)
            links.update({("wasDerivedFrom", node, last), ("wasDerivedFrom", node, f"o{claim['run_id']}")})
    for stat in state.get("statistics", []):
        i, packet = stat["id"], stat["packet"]
        expected[f"x{i}"] = ("entity", packet["result"]["input_sha256"])
        expected[f"y{i}"] = ("entity", packet["claim"]["result_sha256"])
        expected[f"z{i}"] = ("entity", stat["packet_sha256"])
        links.update({("wasDerivedFrom", f"x{i}", f"f{stat['file']}"), ("wasDerivedFrom", f"y{i}", f"x{i}"),
                      ("wasDerivedFrom", f"z{i}", f"y{i}")})
    require(nodes == expected and relations == links, "prov_mapping")
    return len(nodes), len(relations)


class _Report(HTMLParser):
    """Read the emitted static subset without a DOM, script or network loader."""
    tags = set(("html head body title meta style main header h1 h2 h3 section p table thead tbody tr th td "
                "b strong code small br a article footer svg line rect g text").split())

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ids, self.labels, self.links, self.rows, self.text = set(), set(), [], [], []
        self.csp = self.utf8 = self.in_style = False
        self.row = None

    def handle_starttag(self, tag, attrs):
        require(tag in self.tags, "report_active_tag")
        values = dict(attrs)
        require(len(values) == len(attrs), "report_duplicate_attribute")
        for key, value in attrs:
            require(not key.startswith("on") and key not in {"src", "style", "srcset", "data", "ping",
                    "action", "xlink:href", "formaction", "background"} and value is not None,
                    "report_active_attribute")
            if key == "href":
                require(tag == "a", "report_unexpected_link")
                self.links.append(value)
                if self.row is not None:
                    self.row["links"].append(value)
            if key == "id":
                require(value and value not in self.ids, "report_duplicate_id")
                self.ids.add(value)
            if key == "aria-labelledby":
                self.labels.update(value.split())
        if tag == "meta" and "http-equiv" in values:
            require(values["http-equiv"].casefold() == "content-security-policy", "report_meta")
            directives = {part.strip() for part in values["content"].split(";")}
            self.csp = {"default-src 'none'", "base-uri 'none'", "form-action 'none'"} <= directives
        if tag == "meta" and values.get("charset", "").lower() == "utf-8":
            self.utf8 = True
        if tag == "style":
            self.in_style = True
        if tag == "tr":
            self.row = {"cells": [], "links": []}
        if tag == "br" and self.row and self.row["cells"]:
            self.row["cells"][-1].append("\n")
        if tag == "td":
            require(self.row is not None, "report_table")
            self.row["cells"].append([])

    def handle_endtag(self, tag):
        if tag == "style":
            self.in_style = False
        if tag == "tr":
            if self.row and self.row["cells"]:
                self.rows.append((["".join(cell) for cell in self.row["cells"]], self.row["links"]))
            self.row = None

    def handle_data(self, data):
        if self.in_style:
            require(not re.search(r"url\s*\(|@import", data, re.I), "report_external_style")
        else:
            self.text.append(data)
        if self.row and self.row["cells"]:
            self.row["cells"][-1].append(data)


def _check_html(parts, state):
    parser = _Report()
    parser.feed(parts["report.html"].decode("utf-8"))
    parser.close()
    require(parser.csp and parser.utf8 and parser.labels <= parser.ids, "report_head")
    for link in parser.links:
        if link.startswith("#"):
            require(link[1:] in parser.ids, "report_anchor")
        else:
            require(link in parts and (link.endswith(".json") or link == "provenance.provn"),
                    "report_link")
    targets = set(parser.links)
    require({DESCRIPTOR, "evidence.json", "events.json", "manifest.json", "provenance.provn"} <= targets,
            "report_navigation")
    for file in state["files"]:
        require(f"f{file['id']}" in parser.ids and f"previews/{file['id']}.json" in targets,
                "report_preview")
    for run in state["runs"]:
        rid = run["id"]
        require(f"r{rid}" in parser.ids and f"#f{run['file']}" in targets
                and {f"runs/{rid}/metrics.json", f"runs/{rid}/environment.json"} <= targets,
                "report_run")
    require(len(parser.rows) == len(state["claims"]), "report_row_count")
    files = {f["id"]: f for f in state["files"]}
    for claim, (cells, links) in zip(state["claims"], parser.rows, strict=True):
        source = files[claim["source_id"]]
        original = f"{claim['original']} {claim['history'][0]['unit']}"
        expected = [f"C{claim['id']} · {claim['title']}", claim["metric"],
                    f"Unit · {claim['unit']} · {claim['unit_status']}",
                    f"{source['name']} v{source['version']} · {claim['locator']}", f"vs {claim['dataset']}"]
        require(len(cells) == 5 and cells[0] == "\n".join(expected)
                and f"#f{claim['source_id']}" in links and cells[1] == original
                and cells[2] == f"{claim['value']} ± {claim['tolerance']}"
                and cells[4] == f"{claim['status']}\n{claim['review']}", "report_claim")
        detail = ""
        if claim["run_id"] is not None:
            require(f"#r{claim['run_id']}" in links, "report_claim_run")
            detail = f"R{claim['run_id']}"
        if claim["observed_exact"] is not None:
            detail += " · " + claim["observed_exact"]
        observed = "—" if claim["observed"] is None else str(claim["observed"])
        require(cells[3] == observed + "\n" + detail, "report_exact")
    text = "".join(parser.text)
    require(state["study"]["name"] in text and all(req["name"] in text for req in state["requirements"]),
            "report_text")
    return len(parser.links), len(parser.rows)


def inspect_archive(raw: bytes):
    """Check a generated package independently. Errors name a check, never an input value."""
    try:
        parts = _parts(raw)
        state = _json(parts["evidence.json"])
        nodes, edges = _check_evidence(parts, state)
        crate_nodes, crate_files, snapshot = _check_crate(parts, state)
        prov_nodes, prov_links = _check_prov(parts, state, snapshot)
        html_links, rows = _check_html(parts, state)
        return dict(archive_sha256=digest(raw), members=len(parts), graph_nodes=nodes, graph_edges=edges,
                    crate_nodes=crate_nodes, crate_files=crate_files, prov_nodes=prov_nodes,
                    prov_relations=prov_links, report_links=html_links, claims=rows, runs=len(state["runs"]),
                    statistical_records=len(state.get("statistics", [])),
                    claim_revisions=sum(len(c["history"]) for c in state["claims"]),
                    snapshot=snapshot, checked="verid-interchange-subset-1")
    except InterchangeError:
        raise
    except (ValueError, KeyError, IndexError, TypeError, ArithmeticError, AttributeError,
            OSError, RuntimeError, RecursionError, zipfile.BadZipFile, EOFError) as exc:
        raise InterchangeError("invalid_structure") from exc


def main():
    cli = argparse.ArgumentParser(prog="interop_check.py", description="Check one Verid ZIP offline.")
    cli.add_argument("archive", type=Path)
    args = cli.parse_args()
    try:
        require(args.archive.is_file() and args.archive.stat().st_size <= MAX_SIZE + 2 * 1024 * 1024,
                "invalid_archive")
        result = inspect_archive(args.archive.read_bytes())
    except (OSError, InterchangeError) as exc:
        print(json.dumps({"error": str(exc) if isinstance(exc, InterchangeError) else "read_failed"}),
              file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
