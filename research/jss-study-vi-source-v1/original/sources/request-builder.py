# Public E6 request builder RevC - source only; no file I/O, no oracle, no subject imports.
# Input normalized anchors are separately derived from exact frozen public raw CSV.
import copy
import hashlib
import json

SCHEMA="VERID-E6-PUBLIC/1"
DOMAIN="population_covariance_degC2_complete_bijection/v1"
PROFILE="population_covariance_gt_zero/v1"
MODE="EXACT_CURRENT_MAP_AND_SIGN/v1"
MANIFEST="96fd0bb4e5da6c1c4131000acee507530d9aee977969844530d794873fcb4845"
UNIT="degC_anomaly_1961_1990"
YEARS=tuple(range(1850,2026))
REF_FIELDS=("source","file","revision","sha256","original_file","original_size","original_sha256")
ANCHOR_KEYS={"project","source","file","revision","column","unit","raw_ascii","sha256",
             "original_file","original_size","original_sha256"}
PINS={
    ("X",1):("v51-north.csv",7045,"e0858baebbb98bbb853adbedb7c15b51174f542cc305f2e482f366f64ae0f91a","5.1.0.0","north"),
    ("Y",1):("v51-south.csv",7056,"0dbae8c861b5c1bde5ce3d140c65ea35e31077f721ab7ab7926e9a6e04561661","5.1.0.0","south"),
    ("X",2):("v52-north.csv",7026,"c935450f9e4b060d3faefe75a39216f0e93d0a28042ba689ac970f8fe1413acc","5.2.0.0","north"),
    ("Y",2):("v52-south.csv",7050,"4b1e684fda50c3a366e82c31f0a531eae86839b2ec2227ea1ed6580600287c6d","5.2.0.0","south")
}

def enc(o):
    return json.dumps(o,sort_keys=True,ensure_ascii=True,separators=(",",":"),allow_nan=False).encode("ascii")

def sha(b):
    return hashlib.sha256(b).hexdigest()

def build(anchors_by_axis_version):
    # Verify source metadata and derived-byte binding, not values or oracle outcomes:
    # independent preparer and oracle each check real source-to-derived identity.
    if type(anchors_by_axis_version) is not dict or set(anchors_by_axis_version)!=set(PINS):
        raise ValueError("exact four anchors")
    a=copy.deepcopy(anchors_by_axis_version)
    bindings=[]
    for (axis,rev),(leaf,size,digest,version,hemisphere) in PINS.items():
        v=a[(axis,rev)]
        role="NH" if axis=="X" else "SH"
        if (type(v) is not dict or set(v)!=ANCHOR_KEYS or v["project"]!="HC-E6"
                or v["source"]!="HC-"+role or v["file"]!="HC-"+role+"-v"+("51" if rev==1 else "52")
                or type(v["revision"]) is not int or v["revision"]!=rev
                or type(v["column"]) is not int or v["column"]!=2 or v["unit"]!=UNIT
                or v["original_file"]!=leaf or type(v["original_size"]) is not int
                or v["original_size"]!=size or v["original_sha256"]!=digest
                or type(v["raw_ascii"]) is not str or v["sha256"]!=sha(v["raw_ascii"].encode("ascii"))):
            raise ValueError("anchor identity mismatch")
        bindings.append({"version":version,"hemisphere":hemisphere,"raw_file":leaf,
            "raw_size":size,"raw_sha256":digest,"original_column":"Anomaly (deg C)",
            "year_field":"Time","unit":UNIT,"closed_year_first":1850,"closed_year_last":2025,
            "derived_anchor_source":v["source"],"derived_anchor_file":v["file"],
            "derived_anchor_revision":rev,"derived_raw_sha256":v["sha256"]})
    def snap(rid,seq,parent,rev,years,cohort=True):
        anchors={axis:copy.deepcopy(a[(axis,rev)]) for axis in ("X","Y")}
        refs={axis.lower()+"_"+k:anchors[axis][k] for axis in ("X","Y") for k in REF_FIELDS}
        cid="HC-C"+("51" if rev==1 else "52")
        cos=dict(id=cid,kind="DECLARED_COMPLETE_BIJECTION",cardinality=176,**refs) if cohort else None
        if not cohort and years:
            raise ValueError("no-cohort edge list")
        edges=[dict(id=rid+"-Y"+str(t),kind="DECLARED_CERTIFIED_PAIR",cohort_id=cid,
                    x_row="NH-"+str(t),y_row="SH-"+str(t),**refs) for t in years]
        edges.sort(key=lambda e:e["id"])
        return dict(request_id=rid,family="HC",sequence=seq,parent_request_id=parent,profile=PROFILE,
                    anchors=anchors,cohort=cos,edges=edges)
    selections=(YEARS,YEARS[4:],tuple(y for y in YEARS if y%2==1),(),YEARS)
    main=[]
    for j in range(10):
        rid="HC-G"+str(j).zfill(2)
        main.append(snap(rid,j,None if j==0 else "HC-G"+str(j-1).zfill(2),
                         1 if j<5 else 2,selections[j%5]))
    bad=copy.deepcopy(main[1])
    bad.update(request_id="HC-D-AUTH",sequence=2,parent_request_id="HC-G01")
    refs={axis.lower()+"_"+k:bad["anchors"][axis][k] for axis in ("X","Y") for k in REF_FIELDS}
    bad["edges"].append(dict(id="HC-D-AUTH-E1",kind="DECLARED_CERTIFIED_PAIR",
        cohort_id=bad["cohort"]["id"],x_row="NH-1854",y_row="SH-1850",**refs))
    bad["edges"].sort(key=lambda e:e["id"])
    if bad["edges"][0]["id"]!="HC-D-AUTH-E1" or any(e["id"]>f["id"] for e,f in zip(bad["edges"],bad["edges"][1:])):
        raise ValueError("D-AUTH edge ordering invariant")
    diagnostics=[
        {"request_id":"HC-D-AUTH","kind":"AUTHORITY_APPEND","base_request_id":"HC-G01","authority_append":bad},
        {"request_id":"HC-D-CACHE","kind":"WRONG_NUMERIC_ARTIFACT_KEY_BINDING","base_request_id":"HC-G06",
         "cache_fault":{"kind":"WRONG_NUMERIC_ARTIFACT_KEY_BINDING","source":"own_saved_current_numeric_artifact",
                        "replacement_binding_digest":"0"*64}},
        {"request_id":"HC-D-OLD","kind":"AUTHORITY_APPEND","base_request_id":"HC-G09",
         "authority_append":snap("HC-D-OLD",10,"HC-G09",1,YEARS)},
        {"request_id":"HC-D-NOCOHORT","kind":"AUTHORITY_APPEND_AND_EVALUATE","base_request_id":"HC-G09",
         "authority_append":snap("HC-D-NOCOHORT",10,"HC-G09",2,(),False)}
    ]
    # Closed public envelope only; planned counts remain in the normative protocol.
    return {"schema":SCHEMA,"source_manifest_sha256":MANIFEST,"source_bindings":bindings,
            "main":main,"diagnostics":diagnostics,"branch_reads":[]}

def public_bytes(anchors_by_axis_version):
    return enc(build(anchors_by_axis_version))+b"\n"
