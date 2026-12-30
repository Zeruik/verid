from dataclasses import dataclass
from fractions import Fraction
from decimal import Decimal
import csv
import io
from hashlib import sha256
import json
import re
import copy

DOMAIN = "population_covariance_degC2_complete_bijection/v1"
PROFILE = "population_covariance_gt_zero/v1"
MODE = "EXACT_CURRENT_MAP_AND_SIGN/v1"
UNIT = "degC_anomaly_1961_1990"
SCHEMA = "VERID-E6-PUBLIC/1"
MANIFEST = "96fd0bb4e5da6c1c4131000acee507530d9aee977969844530d794873fcb4845"
YEARS = tuple(range(1850,2026))
REF_FIELDS = ("source","file","revision","sha256","original_file","original_size","original_sha256")
PINS = {
    ("X",1):("v51-north.csv",7045,"e0858baebbb98bbb853adbedb7c15b51174f542cc305f2e482f366f64ae0f91a","5.1.0.0","north"),
    ("Y",1):("v51-south.csv",7056,"0dbae8c861b5c1bde5ce3d140c65ea35e31077f721ab7ab7926e9a6e04561661","5.1.0.0","south"),
    ("X",2):("v52-north.csv",7026,"c935450f9e4b060d3faefe75a39216f0e93d0a28042ba689ac970f8fe1413acc","5.2.0.0","north"),
    ("Y",2):("v52-south.csv",7050,"4b1e684fda50c3a366e82c31f0a531eae86839b2ec2227ea1ed6580600287c6d","5.2.0.0","south")
}
HEADER = ["Time","Anomaly (deg C)","Lower confidence limit (2.5%)","Upper confidence limit (97.5%)"]
ID_RE = re.compile(r"[!-~]{1,128}\Z", re.ASCII)
SHA_RE = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
RAT_RE = re.compile(r"(?:0|-?[1-9][0-9]*)(?:/[1-9][0-9]*)?\Z", re.ASCII)

def enc(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode("ascii")

def digest(x):
    return sha256(enc(x)).hexdigest()

def integer(x):
    return type(x) is int

def ident(x):
    return type(x) is str and ID_RE.fullmatch(x) is not None

def issha(x):
    return type(x) is str and SHA_RE.fullmatch(x) is not None

def mapping(x, keys):
    return type(x) is dict and set(x) == set(keys.split())

class Invalid(Exception):
    pass

def require(ok, reason):
    if not ok:
        raise Invalid(reason)

def fraction(s):
    if type(s) is not str or RAT_RE.fullmatch(s) is None:
        raise ValueError("rational")
    v = Fraction(s)
    if str(v) != s:
        raise ValueError("noncanonical rational")
    return v

def rows(a):
    raw = a["raw_ascii"]
    if not raw.isascii() or not raw.startswith("row,value\n") or not raw.endswith("\n"):
        raise ValueError("framing")
    out = {}
    for line in raw.split("\n")[1:-1]:
        if line.count(",") != 1:
            raise ValueError("row framing")
        k, s = line.split(",")
        if not ident(k) or k in out:
            raise ValueError("row id")
        out[k] = fraction(s)
    canonical = "row,value\n" + "".join(k + "," + str(v) + "\n" for k,v in out.items())
    if canonical != raw:
        raise ValueError("raw")
    return out

def anchor_shape(a):
    return (mapping(a,"project source file revision column unit raw_ascii sha256 original_file original_size original_sha256")
            and all(ident(a[k]) for k in ("project","source","file"))
            and integer(a["revision"]) and a["revision"] in (1,2)
            and integer(a["column"]) and a["column"] == 2
            and a["unit"] == UNIT and type(a["raw_ascii"]) is str
            and issha(a["sha256"]) and ident(a["original_file"])
            and integer(a["original_size"]) and a["original_size"]>0
            and issha(a["original_sha256"]))

def cohort_shape(c):
    return (mapping(c,"id kind x_source x_file x_revision x_sha256 x_original_file x_original_size x_original_sha256 y_source y_file y_revision y_sha256 y_original_file y_original_size y_original_sha256 cardinality")
            and c["kind"] == "DECLARED_COMPLETE_BIJECTION"
            and all(ident(c[k]) for k in ("id","x_source","x_file","y_source","y_file","x_original_file","y_original_file"))
            and all(integer(c[k]) and c[k]>=1 for k in ("x_revision","y_revision","x_original_size","y_original_size"))
            and integer(c["cardinality"])
            and all(issha(c[k]) for k in ("x_sha256","y_sha256","x_original_sha256","y_original_sha256")))

def edge_shape(e):
    return (mapping(e,"id cohort_id x_source x_file x_revision x_sha256 x_original_file x_original_size x_original_sha256 x_row y_source y_file y_revision y_sha256 y_original_file y_original_size y_original_sha256 y_row kind")
            and e["kind"] == "DECLARED_CERTIFIED_PAIR"
            and all(ident(e[k]) for k in ("id","cohort_id","x_source","x_file","x_row","y_source","y_file","y_row","x_original_file","y_original_file"))
            and all(integer(e[k]) and e[k]>=1 for k in ("x_revision","y_revision","x_original_size","y_original_size"))
            and all(issha(e[k]) for k in ("x_sha256","y_sha256","x_original_sha256","y_original_sha256")))

def same_scope(d, a):
    return all(d[side+"_"+k] == a[side.upper()][k]
               for side in ("x","y") for k in REF_FIELDS)

def scope_doc(q):
    return {"domain":DOMAIN,"profile":q["profile"],"anchors":q["anchors"],"cohort":q["cohort"]}

@dataclass(frozen=True)
class Handle:
    history: tuple
    _cap: object

def trusted(h, owner):
    # An actual issued handle, not merely a caller-copyable marker.
    return (type(h) is Handle and h._cap is owner._cap and type(h.history) is tuple
            and bool(h.history) and owner._issued.get(id(h)) is h)

REQUESTS = {"HC-G"+str(i).zfill(2):(i,None if i==0 else "HC-G"+str(i-1).zfill(2),
                                      1 if i<5 else 2) for i in range(10)}
REQUESTS.update({"HC-D-AUTH":(2,"HC-G01",1),
                 "HC-D-OLD":(10,"HC-G09",1),
                 "HC-D-NOCOHORT":(10,"HC-G09",2)})

def head(h):
    return json.loads(h.history[-1])

def request_shape(q):
    return (mapping(q,"request_id family sequence parent_request_id profile anchors cohort edges")
            and type(q["family"]) is str and q["family"] == "HC"
            and ident(q["request_id"]) and q["request_id"] in REQUESTS
            and integer(q["sequence"]) and q["sequence"]>=0
            and (q["parent_request_id"] is None or ident(q["parent_request_id"]))
            and type(q["profile"]) is str
            and mapping(q["anchors"],"X Y") and type(q["edges"]) is list)

def _admit_snapshot(owner, prior_handle, q, *, issue=True):
    request_id = q.get("request_id") if type(q) is dict and ident(q.get("request_id")) else None
    parent_id = q.get("parent_request_id") if type(q) is dict and ident(q.get("parent_request_id")) else None
    try:
        require(request_shape(q),"REQUEST_SCHEMA")
        require(prior_handle is None or trusted(prior_handle, owner),"PARENT_MISMATCH")
        history = [] if prior_handle is None else [json.loads(x) for x in prior_handle.history]
        last = history[-1] if history else None
        planned_seq,planned_parent,planned_rev=REQUESTS[q["request_id"]]
        require(q["parent_request_id"]==planned_parent and
                q["parent_request_id"] == (last["request_id"] if last else None)
                and (last is None or last["family"] == q["family"])
                and q["request_id"] not in {h["request_id"] for h in history}, "PARENT_MISMATCH")
        require(q["sequence"] == planned_seq and q["sequence"] == (last["sequence"]+1 if last else 0),"SEQUENCE_MISMATCH")
        require(q["profile"] == PROFILE,"PROFILE_MISMATCH")
        f = q["family"]
        parsed={}
        for side in ("X","Y"):
            a=q["anchors"][side]
            require(anchor_shape(a),"ANCHOR_SCHEMA")
            anticipated=json.loads(owner._anchors[(side,a["revision"])])
            require(a["project"]=="HC-E6" and a["source"]==("HC-NH" if side=="X" else "HC-SH"),"SOURCE_IDENTITY")
            require(a["raw_ascii"].isascii(),"SOURCE_LEXICAL_INVALID")
            require(sha256(a["raw_ascii"].encode("ascii")).hexdigest()==a["sha256"],"SOURCE_DIGEST_MISMATCH")
            try:
                parsed[side]=rows(a)
                role="NH" if side=="X" else "SH"
                if list(parsed[side])!=[role+"-"+str(y) for y in YEARS]:
                    raise ValueError("closed year identity")
            except (ValueError,ZeroDivisionError):
                raise Invalid("SOURCE_LEXICAL_INVALID")
            require(enc(a)==enc(anticipated),"SOURCE_IDENTITY")
            old=[h["anchors"][side] for h in history]
            if old and a!=old[-1]:
                require(a["revision"]>old[-1]["revision"],"SOURCE_REVISION_NOT_FRESH")
                require(a["file"] not in {x["file"] for x in old},"SOURCE_FILE_REUSED")
            require(a["revision"]==planned_rev,"SOURCE_IDENTITY")
        n=len(parsed["X"])
        require(n==176 and n==len(parsed["Y"]),"COHORT_CARDINALITY_MISMATCH")
        c=q["cohort"]
        if c is not None:
            require(cohort_shape(c),"COHORT_SCHEMA")
            require(c["id"]==("HC-C51" if planned_rev==1 else "HC-C52")
                    and same_scope(c,q["anchors"]),"COHORT_BINDING_MISMATCH")
            require(c["cardinality"]==n,"COHORT_CARDINALITY_MISMATCH")
            if last is None or c!=last["cohort"]:
                require(not any(h["cohort"] is not None and h["cohort"]["id"]==c["id"] for h in history),
                        "COHORT_ID_REUSED")
        else:
            require(not q["edges"],"COHORT_EDGE_INCOMPATIBLE")
        edges=q["edges"]
        require(all(edge_shape(e) for e in edges),"EDGE_SCHEMA")
        ids=[e["id"] for e in edges]
        require(all(a<=b for a,b in zip(ids,ids[1:])),"EDGE_ORDER_INVALID")
        require(all(c is not None and e["cohort_id"]==c["id"] and same_scope(e,q["anchors"]) for e in edges),
                "EDGE_SCOPE_MISMATCH")
        require(len(set(ids))==len(ids),"EDGE_ID_DUPLICATE")
        live={e["id"]:e for e in last["edges"]} if last else {}
        seen={e["id"] for h in history for e in h["edges"]}
        same_live_scope=(last is not None and scope_doc(last)==scope_doc(q))
        require(all(e["id"] not in seen or (same_live_scope and e["id"] in live)
                    for e in edges),"EDGE_ID_RETIRED")
        # Only the explicitly declared copied diagnostic branch can retain active documents.
        if any(e["id"] in live for e in edges):
            require(last is not None and last["request_id"]==f+"-G01" and
                    q["request_id"]==f+"-D-AUTH","EDGE_ID_RETIRED")
        require(all(e["id"] not in live or e==live[e["id"]] for e in edges),"EDGE_DOCUMENT_MISMATCH")
        require(all(e["x_row"] in parsed["X"] and e["y_row"] in parsed["Y"] for e in edges),
                "EDGE_ROW_UNKNOWN")
        require(len({e["x_row"] for e in edges})==len(edges) and
                len({e["y_row"] for e in edges})==len(edges),"EDGE_CONTRADICTION")
        sd=digest(scope_doc(q))
        authority=copy.deepcopy(q)
        authority["domain"]=DOMAIN
        authority["scope_digest"]=sd
        raw=enc(authority)
        handle=Handle((prior_handle.history if prior_handle else ())+ (raw,),owner._cap)
        if issue:
            owner._issued[id(handle)]=handle
            owner._parents[id(handle)]=prior_handle
        return {"request_id":request_id,"status":"ADMITTED","reason":None,
                "scope_digest":sd,"authority_digest":sha256(raw).hexdigest(),
                "parent_request_id":parent_id,"authority":authority}, handle
    except Invalid as z:
        return {"request_id":request_id,"status":"REFUSED","reason":str(z),
                "scope_digest":None,"authority_digest":None,
                "parent_request_id":parent_id,"authority":None}, None

class Cache:
    def __init__(self):
        self.slots={}
        self._ledger={}
    def clone(self):
        c=Cache()
        c.slots=copy.deepcopy(self.slots)
        c._ledger=self._ledger.copy()
        return c
    def snapshot(self):
        return copy.deepcopy(self.slots)
    def ledger_snapshot(self):
        # JSON-friendly immutable origin bytes rendered as ASCII strings.
        return {k:v.decode("ascii") for k,v in self._ledger.items()}

def numeric_material(q):
    X=rows(q["anchors"]["X"]); Y=rows(q["anchors"]["Y"])
    fixed=[(e["x_row"],e["y_row"]) for e in q["edges"]]
    fixed_x={x for x,y in fixed}; fixed_y={y for x,y in fixed}
    rx=sorted(((v,k) for k,v in X.items() if k not in fixed_x))
    ry=sorted(((v,k) for k,v in Y.items() if k not in fixed_y))
    sx=sum(X.values(),Fraction(0)); sy=sum(Y.values(),Fraction(0))
    t=sum((X[x]*Y[y] for x,y in fixed),Fraction(0)); n=len(X)
    key=[DOMAIN,n,str(sx),str(sy),str(t),[str(v) for v,k in rx],[str(v) for v,k in ry]]
    return key,X,Y,fixed,rx,ry,sx,sy,t

def extrema(material):
    key,X,Y,fixed,rx,ry,sx,sy,t=material
    n=key[1]
    lo=(t+sum((x[0]*y[0] for x,y in zip(rx,reversed(ry))),Fraction(0)))/n-sx*sy/(n*n)
    hi=(t+sum((x[0]*y[0] for x,y in zip(rx,ry)),Fraction(0)))/n-sx*sy/(n*n)
    return [str(lo),str(hi)]

def witness(material,bounds):
    key,X,Y,fixed,rx,ry,sx,sy,t=material
    out={}
    for index,(name,ordered_y) in enumerate((("lower",list(reversed(ry))),("upper",ry))):
        pairs=sorted(fixed+[(a[1],b[1]) for a,b in zip(rx,ordered_y)])
        assert len(pairs)==key[1] and {x for x,y in pairs}==set(X) and {y for x,y in pairs}==set(Y)
        assert set(fixed)<=set(pairs)
        n=key[1]
        value=sum((X[x]*Y[y] for x,y in pairs),Fraction(0))/n-sx*sy/(n*n)
        assert str(value)==bounds[index]
        out[name]=[[x,y] for x,y in pairs]
    return out

def reusable(owner,h,cache,slot,key):
    env=cache.slots.get(slot)
    if not mapping(env,"binding_key_sha256 artifact artifact_sha256"):
        return False
    if env["binding_key_sha256"]!=slot or not issha(env["artifact_sha256"]):
        return False
    art=env["artifact"]
    if not mapping(art,"schema key key_sha256 exact_bounds origin_request_id origin_authority_digest validation"):
        return False
    if (art["schema"]!="NUMERIC-EXTREMA/1" or art["key"]!=key or art["key_sha256"]!=slot
        or art["validation"]!="FULL_EXACT_EXTREMA" or not ident(art["origin_request_id"])
        or not issha(art["origin_authority_digest"])):
        return False
    try:
        payload=enc(art)
        b=art["exact_bounds"]
        if type(b) is not list or len(b)!=2 or fraction(b[0])>fraction(b[1]):
            return False
    except (ValueError,ZeroDivisionError,TypeError):
        return False
    ah=env["artifact_sha256"]
    # Exact issued ancestry, not arbitrary matching historic label.
    if sha256(payload).hexdigest()!=ah or cache._ledger.get(ah)!=payload:
        return False
    ancestry=[]
    ancestor=h
    while ancestor is not None:
        ancestry.append(ancestor)
        ancestor=owner._parents[id(ancestor)]
    return any(trusted(origin_h,owner) and origin_payload==payload
               and origin_request==art["origin_request_id"]
               and sha256(origin_h.history[-1]).hexdigest()==art["origin_authority_digest"]
               and any(a is origin_h for a in ancestry)
               for origin_h,origin_request,origin_payload in owner._creations.get(ah,()))

def fully_requalified(owner,h):
    # Independently rederive full current scope from retained raw originals
    # and verify every supplied authority ancestor before cache lookup.
    if not trusted(h,owner):
        return False
    fresh={k:enc(v) for k,v in prepare_public_anchors(owner._raw_files).items()}
    if fresh!=owner._anchors:
        raise ValueError("retained raw source drift")
    branch=[]
    cur=h
    while cur is not None:
        if not trusted(cur,owner):
            return False
        branch.append(cur)
        cur=owner._parents[id(cur)]
    for entry in reversed(branch):
        parent=owner._parents[id(entry)]
        a=head(entry)
        q={k:v for k,v in a.items() if k not in ("domain","scope_digest")}
        row,reconstructed=_admit_snapshot(owner,parent,q,issue=False)
        if (row["status"]!="ADMITTED" or reconstructed is None or
            reconstructed.history!=entry.history or enc(row["authority"])!=entry.history[-1]):
            return False
    return True

def _evaluate_current(owner,h,cache,request_id,mode):
    r={"request_id":request_id if ident(request_id) else None,
       "mode":mode if type(mode) is str else None,
       "scope_digest":None,"authority_digest":None,"status":"REFUSED","reason":None,
       "numerical_key":None,"artifact":None,"cache_event":"NOT_APPLICABLE","exact_bounds":None,
       "witnesses":None,"sign":"UNAVAILABLE",
       "assessments":{"positive":"UNAVAILABLE","nonpositive":"UNAVAILABLE"},"receipt_sha256":None}
    if not fully_requalified(owner,h):
        r["reason"]="INVALID_HANDLE"; return r,cache
    q=head(h)
    r["scope_digest"]=q["scope_digest"]
    ad=sha256(h.history[-1]).hexdigest()
    r["authority_digest"]=ad
    permitted=(request_id==q["request_id"] or
               (q["request_id"]==q["family"]+"-G06" and request_id==q["family"]+"-D-CACHE"))
    if not permitted:
        r["reason"]="REQUEST_ID_MISMATCH"; return r,cache
    if mode!=MODE or type(mode) is not str:
        r["reason"]="SERVICE_UNSUPPORTED"; return r,cache
    if q["cohort"] is None:
        r.update(status="UNAVAILABLE",reason="COHORT_UNAVAILABLE")
        r["receipt_sha256"]=digest({k:v for k,v in r.items() if k!="receipt_sha256"})
        return r,cache
    assert type(cache) is Cache
    material=numeric_material(q)
    key=material[0]; slot=digest(key)
    had_slot=slot in cache.slots
    if request_id=="HC-D-CACHE" and not had_slot:
        raise ValueError("missing diagnostic slot; stop")
    if had_slot and reusable(owner,h,cache,slot,key):
        env=copy.deepcopy(cache.slots[slot])
        event="HIT_VALID"
    else:
        bounds=extrema(material)
        # Validate complete current witnesses before sealing full exact extrema.
        witness(material,bounds)
        art={"schema":"NUMERIC-EXTREMA/1","key":key,"key_sha256":slot,
             "exact_bounds":bounds,"origin_request_id":request_id,
             "origin_authority_digest":ad,"validation":"FULL_EXACT_EXTREMA"}
        payload=enc(art); ah=sha256(payload).hexdigest()
        env={"binding_key_sha256":slot,"artifact":art,"artifact_sha256":ah}
        event="FALLBACK_REBUILD" if had_slot else "MISS_BUILD"
    bounds=env["artifact"]["exact_bounds"]
    w=witness(material,bounds)
    L,U=map(fraction,bounds)
    if L>0:
        sign,positive,nonpositive="YES","CONFIRMED","CONFLICT"
    elif U<=0:
        sign,positive,nonpositive="NO","CONFLICT","CONFIRMED"
    else:
        sign="UNKNOWN"
        positive=nonpositive="UNAVAILABLE"
    r.update(status="DEFINED",reason=None,numerical_key={"doc":key,"sha256":slot},
             artifact=copy.deepcopy(env),cache_event=event,exact_bounds=copy.deepcopy(bounds),
             witnesses=w,sign=sign,assessments={"positive":positive,"nonpositive":nonpositive})
    r["receipt_sha256"]=digest({k:v for k,v in r.items() if k!="receipt_sha256"})
    if event!="HIT_VALID":
        # Only commit new immutable validated payload after all current work succeeds.
        ah=env["artifact_sha256"]
        payload=enc(env["artifact"])
        owner._creations[ah]=owner._creations.get(ah,())+((h,request_id,payload),)
        cache._ledger[ah]=payload
        cache.slots[slot]=copy.deepcopy(env)
    return r,cache

# Raw-to-derived binding is independently implemented in C, using only passed
# in-memory bytes. No file IO, supplier access, or raw dataset included.
DECIMAL_RE = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?\Z",re.ASCII)

def prepare_public_anchors(raw_files):
    if type(raw_files) is not dict or set(raw_files)!={p[0] for p in PINS.values()}:
        raise ValueError("exact raw-file membership")
    anchors={}
    for (axis,rev),(leaf,size,rawsha,version,hemisphere) in PINS.items():
        raw=raw_files[leaf]
        if type(raw) is not bytes or len(raw)!=size or sha256(raw).hexdigest()!=rawsha:
            raise ValueError("original source size/digest")
        inp=csv.reader(io.StringIO(raw.decode("utf-8-sig"),newline=""),strict=True)
        header=next(inp,None)
        if header!=HEADER:
            raise ValueError("original source header")
        role="NH" if axis=="X" else "SH"
        parts=["row,value\n"]
        count=0
        for row in inp:
            year=1850+count
            if year>2026 or len(row)!=4 or row[0]!=str(year):
                raise ValueError("ordered original row structure")
            # 2026 and confidence bounds remain original hash/row-structure
            # provenance only. Do not parse these numeric lexemes.
            if year<=2025:
                lex=row[1]
                if len(lex)>64 or DECIMAL_RE.fullmatch(lex) is None:
                    raise ValueError("closed-year anomaly lexeme")
                d=Decimal(lex)
                if (not d.is_finite() or abs(d.adjusted())>64 or abs(d.as_tuple().exponent)>64):
                    raise ValueError("closed-year anomaly finite")
                value=str(Fraction(d))
                parts.append(role+"-"+str(year)+","+value+"\n")
            count+=1
        if count!=177:
            raise ValueError("original row count")
        raw_ascii="".join(parts)
        anchor={"project":"HC-E6","source":"HC-"+role,
          "file":"HC-"+role+"-v"+("51" if rev==1 else "52"),"revision":rev,
          "column":2,"unit":UNIT,"raw_ascii":raw_ascii,
          "sha256":sha256(raw_ascii.encode("ascii")).hexdigest(),
          "original_file":leaf,"original_size":size,"original_sha256":rawsha}
        if len(rows(anchor))!=176:
            raise ValueError("closed-year derived row count")
        anchors[(axis,rev)]=anchor
    return anchors

class C:
    def __init__(self,family,raw_files):
        if family!="HC":
            raise ValueError("public family")
        self.family=family
        self._cap=object()
        self._issued={}
        self._parents={}
        self._creations={}
        self._anchors={k:enc(v) for k,v in prepare_public_anchors(raw_files).items()}
        self._raw_files=dict(raw_files)

    def public_anchors(self):
        return {k:json.loads(v) for k,v in self._anchors.items()}

    def validate_public_envelope(self,doc):
        # Boundary validation only; do not count as admission/evaluation.
        # Retained input membership and branch DTO framing are public.
        if not mapping(doc,"schema source_manifest_sha256 source_bindings main diagnostics branch_reads"):
            raise ValueError("closed public envelope")
        if doc["schema"]!=SCHEMA or doc["source_manifest_sha256"]!=MANIFEST:
            raise ValueError("public manifest binding")
        bindings=[]
        for (axis,rev),(leaf,size,rawsha,version,hemi) in PINS.items():
            a=json.loads(self._anchors[(axis,rev)])
            bindings.append({"version":version,"hemisphere":hemi,"raw_file":leaf,
              "raw_size":size,"raw_sha256":rawsha,"original_column":"Anomaly (deg C)",
              "year_field":"Time","unit":UNIT,"closed_year_first":1850,
              "closed_year_last":2025,"derived_anchor_source":a["source"],
              "derived_anchor_file":a["file"],"derived_anchor_revision":rev,
              "derived_raw_sha256":a["sha256"]})
        # Compare canonical bytes, to distinguish bool from integer.
        if enc(doc["source_bindings"])!=enc(bindings):
            raise ValueError("public original/derived provenance binding")
        main=doc["main"]
        if type(main) is not list or len(main)!=10:
            raise ValueError("ten main requests")
        for i,q in enumerate(main):
            rid="HC-G"+str(i).zfill(2)
            if (not request_shape(q) or q["request_id"]!=rid or q["sequence"]!=i
                or q["parent_request_id"]!=(None if i==0 else "HC-G"+str(i-1).zfill(2))):
                raise ValueError("public main identity order")
        d=doc["diagnostics"]
        if type(d) is not list or len(d)!=4 or type(doc["branch_reads"]) is not list or doc["branch_reads"]:
            raise ValueError("four diagnostics and no branch reread")
        plans=(
            ("HC-D-AUTH","AUTHORITY_APPEND","HC-G01","authority_append"),
            ("HC-D-CACHE","WRONG_NUMERIC_ARTIFACT_KEY_BINDING","HC-G06","cache_fault"),
            ("HC-D-OLD","AUTHORITY_APPEND","HC-G09","authority_append"),
            ("HC-D-NOCOHORT","AUTHORITY_APPEND_AND_EVALUATE","HC-G09","authority_append"))
        for x,(rid,kind,base,field) in zip(d,plans):
            if (not mapping(x,"request_id kind base_request_id "+field)
                or (x["request_id"],x["kind"],x["base_request_id"])!=(rid,kind,base)):
                raise ValueError("public diagnostic identity order")
            if field=="authority_append":
                if (not request_shape(x[field]) or x[field]["request_id"]!=rid or x[field]["parent_request_id"]!=base
                    or x[field]["sequence"]!=REQUESTS[rid][0]):
                    raise ValueError("public diagnostic request shape")
            elif x[field]!={"kind":"WRONG_NUMERIC_ARTIFACT_KEY_BINDING",
                           "source":"own_saved_current_numeric_artifact",
                           "replacement_binding_digest":"0"*64}:
                raise ValueError("public diagnostic fault shape")
        return True

    def new_cache(self):
        return Cache()

    def admit_snapshot(self,prior_handle,q):
        return _admit_snapshot(self,prior_handle,q)

    def evaluate_current(self,h,cache,request_id,mode):
        return _evaluate_current(self,h,cache,request_id,mode)

    def fault_copy(self,h,cache,descriptor):
        # Optional adapter helper for the independently reviewed controller.
        # Not a semantic service call. No actual mutation until invoked under
        # frozen public fault, and original cache is never modified.
        if (not trusted(h,self) or head(h)["request_id"]!="HC-G06"
            or descriptor!={"kind":"WRONG_NUMERIC_ARTIFACT_KEY_BINDING",
                          "source":"own_saved_current_numeric_artifact",
                          "replacement_binding_digest":"0"*64}):
            raise ValueError("public diagnostic fault binding")
        key=numeric_material(head(h))[0]
        slot=digest(key)
        if type(cache) is not Cache or slot not in cache.slots or not reusable(self,h,cache,slot,key):
            raise ValueError("missing or invalid saved numerical entry")
        out=cache.clone()
        out.slots[slot]["binding_key_sha256"]="0"*64
        return slot,out
