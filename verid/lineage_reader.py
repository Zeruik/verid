"""Offline reader for Verid's canonical, expanded lineage profile only."""
import argparse
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import re
import sys

P = "http://www.w3.org/ns/prov#"
V = "https://zeruik.github.io/verid/ns/lineage/1#"
RECIPES = {"mean": "arithmetic-mean/exact-1", "population": "population-variance/exact-1",
           "sample": "sample-variance/exact-1"}


def require(condition):
    if not condition:
        raise ValueError("invalid profile")


def number(s):
    require(re.fullmatch(r"-?[0-9]{1,256}(?:/[1-9][0-9]{0,255})?", s))
    value = Fraction(s)
    require(str(value) == s)
    return value


def integer(s, bound):
    n = int(s)
    require(1 <= n <= bound and str(n) == s)
    return n


def verify(raw, expected=None):
    digest = hashlib.sha256(raw).hexdigest()
    require(expected is None or digest == expected)
    graph = json.loads(raw.decode("ascii"))
    # Round trip also rejects repeated JSON properties, whitespace and escape variants.
    dual = isinstance(graph, dict)
    require(json.dumps(graph, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode() == raw)
    if dual:
        require(set(graph) == {"format", "A", "B"} and graph["format"] == "verid-two-tables/1")
        groups = {"A": _group(graph["A"], 2), "B": _group(graph["B"], 1)}
        a, b = groups.values()
        require(graph["A"][0]["@id"] != graph["B"][0]["@id"])
        if a["source"] and b["source"]:
            require(a["source"]["sha256"] != b["source"]["sha256"])
        if all("unit" in x["column"] for x in groups.values()):
            require(a["column"]["unit"] == b["column"]["unit"])
        result = dict(groups=groups, format=graph["format"], identity="unknown")
    else:
        result = dict(_group(graph, 2), format="verid-lineage/1")
    return dict(result, sha256=digest, external_digest="matched" if expected else "not supplied")


def _group(graph, count):
    require(isinstance(graph, list) and len(graph) == 2 + count*3)
    prefix, sep, role = graph[0]["@id"].partition("#")
    require(sep and role == "synthetic" and re.fullmatch(
        r"urn:uuid:[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}", prefix))
    nodes = {entry["@id"]: entry for entry in graph}
    require(len(nodes) == len(graph))
    edges = []

    def node(name, kind, links, fields):
        entry = nodes[prefix + "#" + name]
        require(entry["@type"] == [P + kind, V + name])
        require(set(entry) == {"@id", "@type"} | {P+k for k in links} | {V+k for k in fields})
        for key, target in links.items():
            ref = prefix + "#" + target
            require(ref in nodes and entry[P + key] == [{"@id": ref}])
            edges.append([name, key, target])
        row = {}
        for key in fields:
            value = entry[V + key][0]["@value"]
            require(type(value) is str and entry[V + key] == [{"@value": value}])
            row[key] = value
        return row

    source = V+"sha256" in graph[0]
    exact = V+"rows" in nodes[prefix+"#column"]
    origin = node("synthetic", "Entity", {}, ["sha256", "version"] if source else [])
    column = node("column", "Entity", {"wasDerivedFrom": "synthetic"},
                  (["columnIndex"] if source else []) + (["rows", "unit"] if exact else []))
    if source:
        require(re.fullmatch("[a-f0-9]{64}", origin["sha256"]))
        integer(origin["version"], 2**31-1)
        integer(column["columnIndex"], 1024)
    if exact:
        n = integer(column["rows"], 256)
        require(column["unit"] in ("1", "%", "ms", "s", "mm", "cm", "m", "g", "kg", "count"))
    results = {}
    for name, recipe in RECIPES.items():
        activity = name + "Calculation"
        if prefix + "#" + activity not in nodes:
            continue
        method = node(activity, "Activity", {"used": "column"}, ["recipe"])
        require(method["recipe"] == recipe)
        out = node(name+"Result", "Entity", {"wasGeneratedBy": activity, "wasDerivedFrom": "column"},
                   ["exact", "power", "divisor"] if exact else [])
        check = node(name+"Assessment", "Entity", {"wasDerivedFrom": name+"Result"},
                     ["stated", "verdict"] if exact else [])
        if exact:
            divisor = n - int(name == "sample")
            require(divisor > 0 and out["divisor"] == str(divisor))
            require(out["power"] == ("1" if name == "mean" else "2"))
            value, stated = number(out["exact"]), number(check["stated"])
            require(name == "mean" or (value >= 0 and (n > 1 or value == 0)))
            require(check["verdict"] == ("match" if value == stated else "conflict"))
        results[name] = dict(**method, **out, **check)
    require(len(results) == count)
    if exact and "sample" in results and "population" in results:
        require(number(results["sample"]["exact"])*(n-1) == number(results["population"]["exact"])*n)
    return dict(edges=edges, source=origin, column=column, statistics=results,
                disclosure=dict(source="disclosed" if source else "withheld",
                                numbers="disclosed" if exact else "withheld"),
                original_replay="unavailable", current_permission="unknown", authenticity="unknown")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--expect-sha256")
    args = parser.parse_args()
    try:
        path = args.manifest
        require(not path.is_symlink() and path.is_file())
        with path.open("rb") as stream:
            raw = stream.read(32769)
        require(len(raw) <= 32768)
        if args.expect_sha256 is not None and hashlib.sha256(raw).hexdigest() != args.expect_sha256:
            print("manifest digest mismatch", file=sys.stderr)
            return 2
        print(json.dumps(verify(raw, args.expect_sha256), indent=2))
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, ArithmeticError, RecursionError):
        print("unreadable, inconsistent or unsupported lineage profile", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
