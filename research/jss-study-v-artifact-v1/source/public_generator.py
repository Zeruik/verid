#!/usr/bin/env python3
"""Verid E5.2 correctness RevB: public literal fixture materializer only."""
import hashlib
import json
from pathlib import Path
import sys

DOMAIN = "population_covariance_cm2_complete_bijection/v1"
PROFILE = "population_covariance_gt_zero/v1"
VERSION = "VERID-E5.2-CORRECTNESS-PUBLIC/1"
BASE = {
    "A": (("0","1","3","4"), ("0","1","3","4"),
          ((1,1),), ((1,4),), "X", ((2,"3/2"),),
          ((2,"2"),(3,"5/2")), (1,2)),
    "B": (("-3/2","-1/2","-1/2","1","5/2"),
          ("-2","-1/2","-1/2","3/2","2"),
          ((2,2),), ((3,2),), "X", ((5,"3"),),
          ((1,"-1"),(5,"5/2")), (3,4)),
    "C": (("-2","-2","0","1","3","4"), ("-3","0","0","1","2","5"),
          ((1,2),(4,4)), ((2,3),(4,4)), "X", ((6,"9/2"),),
          ((3,"1/4"),(6,"17/4")), (2,5)),
    "D": (("1/2","1/2","1/2","1/2","1/2","1/2"),
          ("-1","0","2","0","0","0"), ((1,3),), ((2,3),),
          "Y", ((6,"1/2"),), ((1,"-2"),(2,"1")), (2,4)),
}

def enc(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode("ascii")

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def row_id(f, axis, relabeled, j):
    return f"{f}-{axis}-{'R' if relabeled else 'L'}{j}"

def anchor(f, axis, rev, relabeled, values):
    n = len(values)
    order = list(range(1,n+1))
    if relabeled:
        order = [n]+order[:-1] if axis == "X" else order[1:]+[1]
    raw = "row,value\n" + "".join(
        f"{row_id(f,axis,relabeled,j)},{values[j-1]}\n" for j in order)
    raw_b = raw.encode("ascii")
    return {"project":f+"-P","source":f+"-"+axis,
            "file":f+"-"+axis+"-v"+str(rev),"revision":rev,
            "column":2,"unit":"cm","raw_ascii":raw,"sha256":sha(raw_b)}

def anchor_refs(anchors):
    out = {}
    for axis in ("X","Y"):
        for field in ("source","file","revision","sha256"):
            out[axis.lower()+"_"+field] = anchors[axis][field]
    return out

def make_cohort(f, rev, anchors, n):
    return {"id":f+"-H"+str(rev),"kind":"DECLARED_COMPLETE_BIJECTION",
            **anchor_refs(anchors),"cardinality":n}

def edge(f, edge_id, cohort, anchors, pair, relabeled):
    i,j = pair
    return {"id":edge_id,"cohort_id":cohort["id"],**anchor_refs(anchors),
            "x_row":row_id(f,"X",relabeled,i),
            "y_row":row_id(f,"Y",relabeled,j),
            "kind":"DECLARED_CERTIFIED_PAIR"}

def snapshot(f, rid, sequence, parent, anchors, cohort, edges):
    return {"request_id":rid,"family":f,"sequence":sequence,
            "parent_request_id":parent,"profile":PROFILE,
            "anchors":anchors,"cohort":cohort,
            "edges":sorted(edges,key=lambda e:e["id"])}

def family(f):
    x,y,old_pairs,new_pairs,axis,ch4,ch5,conflict = BASE[f]
    values = {"X":list(x),"Y":list(y)}
    n = len(x)
    assert len(y) == n == {"A":4,"B":5,"C":6,"D":6}[f]
    main = []
    for g in range(7):
        rid = f"{f}-G{g:02d}"
        parent = None if g == 0 else main[-1]["request_id"]
        if g <= 2:
            anchors = {a:anchor(f,a,g+1,g==2,values[a]) for a in ("X","Y")}
            cohort = make_cohort(f,g+1,anchors,n)
        elif g == 3:
            anchors = main[-1]["anchors"]
            cohort = main[-1]["cohort"]
        elif g in (4,5):
            for j,newval in (ch4 if g == 4 else ch5):
                values[axis][j-1] = newval
            anchors = dict(main[-1]["anchors"])
            anchors[axis] = anchor(f,axis,g,True,values[axis])
            cohort = make_cohort(f,g,anchors,n)
        else:
            anchors = main[-1]["anchors"]
            cohort = None
        pairs = old_pairs if g <= 2 else new_pairs
        edges = [] if g == 6 else [
            edge(f,f"{rid}-E{k}",cohort,anchors,pair,g>=2)
            for k,pair in enumerate(sorted(pairs),1)]
        main.append(snapshot(f,rid,g,parent,anchors,cohort,edges))
    base = main[3]
    drid = f+"-D-AUTH"
    # Add only one authorized literal conflicting pair. Original DTO is
    # untouched; existing G03 edge identifiers and complete docs retained.
    d_edges = list(base["edges"]) + [
        edge(f,drid+"-E1",base["cohort"],base["anchors"],conflict,True)]
    auth = snapshot(f,drid,4,base["request_id"],base["anchors"],
                    base["cohort"],d_edges)
    diagnostics = [
        {"request_id":drid,"family":f,"base_request_id":f+"-G03",
         "kind":"D_AUTH","authority_append":auth},
        {"request_id":f+"-D-CACHE","family":f,"base_request_id":f+"-G02",
         "kind":"D_CACHE",
         "cache_fault":{"kind":"WRONG_NUMERIC_ARTIFACT_KEY_BINDING",
                        "source":"own_saved_current_numeric_artifact",
                        "replacement_binding_digest":"0"*64}}]
    assert len(main)==7 and len(diagnostics)==2
    return {"family":f,"main":main,"diagnostics":diagnostics}

def main(argv):
    if len(argv) != 2:
        raise SystemExit("usage: public_generator.py NEW_OUTPUT_DIRECTORY")
    dest = Path(argv[1])
    dest.mkdir(parents=False, exist_ok=False)
    families = [family(f) for f in ("A","B","C","D")]
    doc = {"version":VERSION,"domain":DOMAIN,"families":families}
    public = enc(doc)+b"\n"
    # Duplicate references are checked, never silently overwritten.
    source_bytes = {}
    occurrences = []
    operations = []
    for fdoc in families:
        f = fdoc["family"]
        for req in fdoc["main"]:
            rid=req["request_id"]
            operations.extend([
                {"family":f,"group":rid,"api":"admit_snapshot"},
                {"family":f,"group":rid,"api":"evaluate_current",
                 "mode":"EXACT_CURRENT_MAP_AND_SIGN/v1"}])
            for axis in ("X","Y"):
                a = req["anchors"][axis]
                raw = a["raw_ascii"].encode("ascii")
                name = a["file"]+".csv"
                if name in source_bytes:
                    assert source_bytes[name] == raw
                else:
                    source_bytes[name] = raw
                assert sha(raw) == a["sha256"]
                occurrences.append({"family":f,"group":rid,"axis":axis,
                                    "file":name,"bytes":len(raw),"sha256":sha(raw)})
        for d in fdoc["diagnostics"]:
            op = {"family":f,"group":d["request_id"],
                  "api":"admit_snapshot" if d["kind"]=="D_AUTH" else "evaluate_current"}
            if d["kind"]=="D_CACHE":
                op["mode"]="EXACT_CURRENT_MAP_AND_SIGN/v1"
            operations.append(op)
            if d["kind"]=="D_AUTH":
                for axis in ("X","Y"):
                    a=d["authority_append"]["anchors"][axis]
                    raw=a["raw_ascii"].encode("ascii")
                    name=a["file"]+".csv"
                    assert source_bytes[name]==raw and sha(raw)==a["sha256"]
                    occurrences.append({"family":f,"group":d["request_id"],
                                        "axis":axis,"file":name,"bytes":len(raw),
                                        "sha256":sha(raw)})
    assert sum(len(f["main"]) + len(f["diagnostics"]) for f in families)==36
    assert len(operations)==64
    assert sum(o["api"]=="admit_snapshot" for o in operations)==32
    assert sum(o["api"]=="evaluate_current" for o in operations)==32
    assert len(source_bytes)==32 and len(occurrences)==64
    files=[]
    for name, raw in sorted(source_bytes.items()):
        with (dest/name).open("xb") as fp:
            fp.write(raw)
        files.append({"file":name,"bytes":len(raw),"sha256":sha(raw)})
    with (dest/"public.json").open("xb") as fp:
        fp.write(public)
    manifest = {"schema":"VERID-E5.2-public-manifest/1",
                "public":{"file":"public.json","bytes":len(public),"sha256":sha(public)},
                "raw_sources":files,"anchor_occurrences":occurrences,
                "ordered_api_inventory":operations,
                "groups":36,"api_calls":64}
    with (dest/"public-manifest.json").open("xb") as fp:
        fp.write(enc(manifest)+b"\n")

if __name__ == "__main__":
    main(sys.argv)
