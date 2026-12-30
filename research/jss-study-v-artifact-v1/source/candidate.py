from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
import json
import re
import copy

DOMAIN = "population_covariance_cm2_complete_bijection/v1"
PROFILE = "population_covariance_gt_zero/v1"
MODE = "EXACT_CURRENT_MAP_AND_SIGN/v1"
_CAPABILITY = object()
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
    return (mapping(a,"project source file revision column unit raw_ascii sha256")
            and all(ident(a[k]) for k in ("project","source","file"))
            and integer(a["revision"]) and a["revision"] >= 1
            and integer(a["column"]) and a["column"] == 2
            and a["unit"] == "cm" and type(a["raw_ascii"]) is str
            and issha(a["sha256"]))

def cohort_shape(c):
    return (mapping(c,"id kind x_source x_file x_revision x_sha256 y_source y_file y_revision y_sha256 cardinality")
            and c["kind"] == "DECLARED_COMPLETE_BIJECTION"
            and all(ident(c[k]) for k in ("id","x_source","x_file","y_source","y_file"))
            and all(integer(c[k]) and c[k]>=1 for k in ("x_revision","y_revision"))
            and integer(c["cardinality"])
            and all(issha(c[k]) for k in ("x_sha256","y_sha256")))

def edge_shape(e):
    return (mapping(e,"id cohort_id x_source x_file x_revision x_sha256 x_row y_source y_file y_revision y_sha256 y_row kind")
            and e["kind"] == "DECLARED_CERTIFIED_PAIR"
            and all(ident(e[k]) for k in ("id","cohort_id","x_source","x_file","x_row","y_source","y_file","y_row"))
            and all(integer(e[k]) and e[k]>=1 for k in ("x_revision","y_revision"))
            and all(issha(e[k]) for k in ("x_sha256","y_sha256")))

def same_scope(d, a):
    return all(d[side+"_"+k] == a[side.upper()][k]
               for side in ("x","y") for k in ("source","file","revision","sha256"))

def scope_doc(q):
    return {"domain":DOMAIN,"profile":q["profile"],"anchors":q["anchors"],"cohort":q["cohort"]}

@dataclass(frozen=True)
class Handle:
    history: tuple
    _cap: object

def trusted(h):
    return type(h) is Handle and h._cap is _CAPABILITY and type(h.history) is tuple and bool(h.history)

def head(h):
    return json.loads(h.history[-1])

def request_shape(q):
    return (mapping(q,"request_id family sequence parent_request_id profile anchors cohort edges")
            and type(q["family"]) is str and q["family"] in ("A","B","C","D")
            and ident(q["request_id"]) and integer(q["sequence"]) and q["sequence"]>=0
            and (q["parent_request_id"] is None or ident(q["parent_request_id"]))
            and type(q["profile"]) is str
            and mapping(q["anchors"],"X Y") and type(q["edges"]) is list)

def admit_snapshot(prior_handle, q):
    request_id = q.get("request_id") if type(q) is dict and ident(q.get("request_id")) else None
    parent_id = q.get("parent_request_id") if type(q) is dict and ident(q.get("parent_request_id")) else None
    try:
        require(request_shape(q),"REQUEST_SCHEMA")
        require(prior_handle is None or trusted(prior_handle),"PARENT_MISMATCH")
        history = [] if prior_handle is None else [json.loads(x) for x in prior_handle.history]
        last = history[-1] if history else None
        require(q["parent_request_id"] == (last["request_id"] if last else None)
                and (last is None or last["family"] == q["family"])
                and q["request_id"] not in {h["request_id"] for h in history}, "PARENT_MISMATCH")
        require(q["sequence"] == (last["sequence"]+1 if last else 0),"SEQUENCE_MISMATCH")
        require(q["profile"] == PROFILE,"PROFILE_MISMATCH")
        f = q["family"]
        parsed={}
        for side in ("X","Y"):
            a=q["anchors"][side]
            require(anchor_shape(a),"ANCHOR_SCHEMA")
            require(a["project"]==f+"-P" and a["source"]==f+"-"+side,"SOURCE_IDENTITY")
            require(a["raw_ascii"].isascii() and sha256(a["raw_ascii"].encode("ascii")).hexdigest()==a["sha256"],
                    "SOURCE_DIGEST_MISMATCH")
            try:
                parsed[side]=rows(a)
            except (ValueError,ZeroDivisionError):
                raise Invalid("SOURCE_LEXICAL_INVALID")
            old=[h["anchors"][side] for h in history]
            if old and a!=old[-1]:
                require(a["revision"]>old[-1]["revision"],"SOURCE_REVISION_NOT_FRESH")
                require(a["file"] not in {x["file"] for x in old},"SOURCE_FILE_REUSED")
        n=len(parsed["X"])
        require(n in (4,5,6) and n==len(parsed["Y"]),"COHORT_CARDINALITY_MISMATCH")
        c=q["cohort"]
        if c is not None:
            require(cohort_shape(c),"COHORT_SCHEMA")
            require(same_scope(c,q["anchors"]),"COHORT_BINDING_MISMATCH")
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
        require(all(e["id"] not in live or e==live[e["id"]] for e in edges),"EDGE_DOCUMENT_MISMATCH")
        # RevB only permits reusing exact live IDs in copied D_AUTH diagnostic.
        # Normal main snapshots always supply fresh IDs. Identify permitted public
        # branch relation, not hidden label, before allowing live reuse.
        if any(e["id"] in live for e in edges):
            require(last is not None and last["request_id"]==f+"-G03" and
                    q["request_id"]==f+"-D-AUTH","EDGE_ID_RETIRED")
        require(all(e["x_row"] in parsed["X"] and e["y_row"] in parsed["Y"] for e in edges),
                "EDGE_ROW_UNKNOWN")
        require(len({e["x_row"] for e in edges})==len(edges) and
                len({e["y_row"] for e in edges})==len(edges),"EDGE_CONTRADICTION")
        sd=digest(scope_doc(q))
        authority=copy.deepcopy(q)
        authority["domain"]=DOMAIN
        authority["scope_digest"]=sd
        raw=enc(authority)
        handle=Handle((prior_handle.history if prior_handle else ())+ (raw,),_CAPABILITY)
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

def reusable(cache,slot,key):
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
    return sha256(payload).hexdigest()==ah and cache._ledger.get(ah)==payload

def evaluate_current(h,cache,request_id,mode):
    r={"request_id":request_id if ident(request_id) else None,
       "mode":mode if type(mode) is str else None,
       "scope_digest":None,"authority_digest":None,"status":"REFUSED","reason":None,
       "numerical_key":None,"artifact":None,"cache_event":"NOT_APPLICABLE","exact_bounds":None,
       "witnesses":None,"sign":"UNAVAILABLE",
       "assessments":{"positive":"UNAVAILABLE","nonpositive":"UNAVAILABLE"},"receipt_sha256":None}
    if not trusted(h):
        r["reason"]="INVALID_HANDLE"; return r,cache
    q=head(h)
    r["scope_digest"]=q["scope_digest"]
    ad=sha256(h.history[-1]).hexdigest()
    r["authority_digest"]=ad
    permitted=(request_id==q["request_id"] or
               (q["request_id"]==q["family"]+"-G02" and request_id==q["family"]+"-D-CACHE"))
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
    if had_slot and reusable(cache,slot,key):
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
        sign=positive_sign="UNKNOWN"
        positive=nonpositive="UNAVAILABLE"
    r.update(status="DEFINED",reason=None,numerical_key={"doc":key,"sha256":slot},
             artifact=copy.deepcopy(env),cache_event=event,exact_bounds=copy.deepcopy(bounds),
             witnesses=w,sign=sign,assessments={"positive":positive,"nonpositive":nonpositive})
    r["receipt_sha256"]=digest({k:v for k,v in r.items() if k!="receipt_sha256"})
    if event!="HIT_VALID":
        # Only commit new immutable validated payload after all current work succeeds.
        ah=env["artifact_sha256"]
        cache._ledger[ah]=enc(env["artifact"])
        cache.slots[slot]=copy.deepcopy(env)
    return r,cache
