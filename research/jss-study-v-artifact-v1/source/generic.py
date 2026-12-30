# Prospective independent conventional G reference for Verid E5.2 RevB.
# Source only. No main, fixture, expected outputs, oracle, execution or native I/O.
import copy
import hashlib
import json
import re
from dataclasses import dataclass
from fractions import Fraction

DOMAIN = "population_covariance_cm2_complete_bijection/v1"
PROFILE = "population_covariance_gt_zero/v1"
MODE = "EXACT_CURRENT_MAP_AND_SIGN/v1"
ANCHOR_KEYS = {"project","source","file","revision","column","unit","raw_ascii","sha256"}
REF_KEYS = {a+"_"+k for a in ("x","y") for k in ("source","file","revision","sha256")}
COHORT_KEYS = {"id","kind","cardinality"} | REF_KEYS
EDGE_KEYS = {"id","kind","cohort_id","x_row","y_row"} | REF_KEYS
REQUEST_KEYS = {"request_id","family","sequence","parent_request_id","profile","anchors","cohort","edges"}
ARTIFACT_KEYS = {"schema","key","key_sha256","exact_bounds","origin_request_id",
                 "origin_authority_digest","validation"}
ENVELOPE_KEYS = {"binding_key_sha256","artifact","artifact_sha256"}

class Refuse(Exception):
    pass

def check(ok, reason):
    if not ok:
        raise Refuse(reason)

def exact(obj, keys):
    return type(obj) is dict and set(obj) == keys

def ident(x):
    return type(x) is str and 1 <= len(x) <= 128 and all(33 <= ord(c) <= 126 for c in x)

def sha_text(x):
    return type(x) is str and len(x) == 64 and all(c in "0123456789abcdef" for c in x)

def integer(x, minimum=0):
    return type(x) is int and x >= minimum

def enc(o):
    return json.dumps(o, sort_keys=True, ensure_ascii=True, separators=(",",":"),
                      allow_nan=False).encode("ascii")

def sha(b):
    return hashlib.sha256(b).hexdigest()

def obj_sha(o):
    return sha(enc(o))

def frac_text(x):
    # Python Fraction string format is canonical reduced n/d or integer.
    return str(x)

RATIONAL = re.compile(r"(?:0|-?[1-9][0-9]*)(?:/[1-9][0-9]*)?\Z", re.ASCII)

def parse_fraction(s):
    if type(s) is not str or RATIONAL.fullmatch(s) is None:
        raise ValueError("noncanonical rational")
    f = Fraction(s)
    if frac_text(f) != s:
        raise ValueError("noncanonical rational")
    return f

def parse_rows(raw):
    if type(raw) is not str:
        raise ValueError("not string")
    raw.encode("ascii")
    parts = raw.split("\n")
    if not parts or parts[0] != "row,value" or parts[-1] != "":
        raise ValueError("header or LF")
    rows = {}
    for line in parts[1:-1]:
        fields = line.split(",")
        if len(fields) != 2 or not ident(fields[0]) or fields[0] in rows:
            raise ValueError("row")
        rows[fields[0]] = parse_fraction(fields[1])
    return rows

def refs(anchors):
    return {axis.lower()+"_"+k: anchors[axis][k]
            for axis in ("X","Y") for k in ("source","file","revision","sha256")}

def reference_types(d):
    for a in ("x","y"):
        if not ident(d[a+"_source"]) or not ident(d[a+"_file"]):
            return False
        if not integer(d[a+"_revision"],1) or not sha_text(d[a+"_sha256"]):
            return False
    return True

def anchor_schema(a):
    return (exact(a, ANCHOR_KEYS) and all(ident(a[k]) for k in ("project","source","file"))
            and integer(a["revision"],1) and integer(a["column"],1) and a["column"]==2
            and type(a["unit"]) is str and a["unit"]=="cm" and type(a["raw_ascii"]) is str
            and sha_text(a["sha256"]))

def cohort_schema(c):
    return (exact(c, COHORT_KEYS) and ident(c["id"])
            and c["kind"]=="DECLARED_COMPLETE_BIJECTION"
            and integer(c["cardinality"],1) and reference_types(c))

def edge_schema(e):
    return (exact(e, EDGE_KEYS) and ident(e["id"]) and ident(e["cohort_id"])
            and ident(e["x_row"]) and ident(e["y_row"])
            and e["kind"]=="DECLARED_CERTIFIED_PAIR" and reference_types(e))

def request_schema(r):
    if not exact(r, REQUEST_KEYS):
        return False
    return (ident(r["request_id"]) and r["family"] in ("A","B","C","D") and
            integer(r["sequence"]) and (r["parent_request_id"] is None or ident(r["parent_request_id"]))
            and type(r["profile"]) is str and exact(r["anchors"],{"X","Y"})
            and (r["cohort"] is None or type(r["cohort"]) is dict)
            and type(r["edges"]) is list)

@dataclass(frozen=True, eq=False)
class Handle:
    # Only G-issued objects registered by identity are valid. Authority canonical
    # bytes and parent are immutable; no external reference to mutable request.
    authority_bytes: bytes
    scope_digest: str
    authority_digest: str
    request_id: str
    family: str
    sequence: int
    parent: object

    def authority(self):
        return json.loads(self.authority_bytes)

def ancestry(h):
    while h is not None:
        yield h
        h = h.parent

def public_label(r, name):
    if type(r) is not dict:
        return None
    x = r.get(name)
    return x if type(x) is str else None

def refused_admission(req, why):
    return {"request_id":public_label(req,"request_id"),"status":"REFUSED",
            "reason":why,"scope_digest":None,"authority_digest":None,
            "parent_request_id":public_label(req,"parent_request_id"),"authority":None}

def unavailable_assessments():
    return {"positive":"UNAVAILABLE","nonpositive":"UNAVAILABLE"}

def evaluate_result(request_id, mode, scope, auth, status, reason,
                    numerical_key=None, artifact=None, event="NOT_APPLICABLE",
                    bounds=None,witnesses=None,sign="UNAVAILABLE",assessments=None):
    body = {"request_id":request_id if type(request_id) is str else None,
            "mode":mode if type(mode) is str else None,
            "scope_digest":scope,"authority_digest":auth,"status":status,"reason":reason,
            "numerical_key":numerical_key,"artifact":artifact,"cache_event":event,
            "exact_bounds":bounds,"witnesses":witnesses,"sign":sign,
            "assessments":unavailable_assessments() if assessments is None else assessments}
    body["receipt_sha256"] = None if status=="REFUSED" else obj_sha(body)
    return body

class G:
    """Independent generic content-keyed exact numeric cache, per family.

    admit_snapshot returns (public result, new handle or None).
    evaluate_current returns (public result, new logical cache mapping).
    Caller supplies disposable logical cache. No mutation to caller's input,
    handles, ancestor data, or prior saved caches. All Python I/O is in driver.
    """
    def __init__(self,family):
        if family not in ("A","B","C","D"):
            raise ValueError("family")
        self.family = family
        self._handles = {}   # id -> issued immutable Handle
        self._created = {}   # immutable artifact identity -> exact fresh artifact bytes
        self._next_evaluation_number = 0

    def valid_handle(self,h):
        return type(h) is Handle and self._handles.get(id(h)) is h and h.family == self.family

    def validate(self, prior, r):
        # Validation categories are ordered as public RevB. No category
        # mutates any state. For an edge collection each category completes
        # before entering the next.
        check(request_schema(r),"REQUEST_SCHEMA")
        family = r["family"]
        check(family == self.family,"REQUEST_SCHEMA")
        allowed_ids={family+"-G"+str(j).zfill(2) for j in range(7)} | {family+"-D-AUTH"}
        check(r["request_id"] in allowed_ids,"REQUEST_SCHEMA")
        if prior is None:
            check(r["parent_request_id"] is None,"PARENT_MISMATCH")
            check(r["sequence"]==0,"SEQUENCE_MISMATCH")
        else:
            check(self.valid_handle(prior) and r["parent_request_id"]==prior.request_id,
                  "PARENT_MISMATCH")
            check(r["sequence"]==prior.sequence+1,"SEQUENCE_MISMATCH")
        required_seq=4 if r["request_id"]==family+"-D-AUTH" else int(r["request_id"][-2:])
        check(r["sequence"]==required_seq,"SEQUENCE_MISMATCH")
        check(r["profile"]==PROFILE,"PROFILE_MISMATCH")
        anc = [h.authority() for h in ancestry(prior)]
        prev = anc[0] if anc else None

        a = r["anchors"]
        rows = {}
        for axis in ("X","Y"):
            v = a[axis]
            check(anchor_schema(v),"ANCHOR_SCHEMA")
            check(v["project"]==family+"-P" and v["source"]==family+"-"+axis,"SOURCE_IDENTITY")
            try:
                raw = v["raw_ascii"].encode("ascii")
            except UnicodeError:
                raise Refuse("SOURCE_LEXICAL_INVALID") from None
            check(sha(raw)==v["sha256"],"SOURCE_DIGEST_MISMATCH")
            try:
                rows[axis]=parse_rows(v["raw_ascii"])
            except (ValueError,UnicodeError,ZeroDivisionError):
                raise Refuse("SOURCE_LEXICAL_INVALID") from None
            old = prev["anchors"][axis] if prev is not None else None
            if old is not None and v!=old:
                check(v["revision"]>old["revision"],"SOURCE_REVISION_NOT_FRESH")
                check(all(old_doc["anchors"][axis]["file"]!=v["file"] for old_doc in anc),
                      "SOURCE_FILE_REUSED")
        n = len(rows["X"])
        check(n in (4,5,6) and n==len(rows["Y"]),"COHORT_CARDINALITY_MISMATCH")
        c = r["cohort"]
        if c is None:
            check(not r["edges"],"COHORT_EDGE_INCOMPATIBLE")
            return
        check(cohort_schema(c),"COHORT_SCHEMA")
        current_refs = refs(a)
        check(all(c[k]==v for k,v in current_refs.items()),"COHORT_BINDING_MISMATCH")
        check(c["cardinality"]==n,"COHORT_CARDINALITY_MISMATCH")
        prior_c = prev["cohort"] if prev is not None else None
        if c!=prior_c:
            check(all(doc["cohort"] is None or doc["cohort"]["id"]!=c["id"]
                      for doc in anc),"COHORT_ID_REUSED")

        edges = r["edges"]
        check(all(edge_schema(e) for e in edges),"EDGE_SCHEMA")
        ids = [e["id"] for e in edges]
        check(all(ids[i-1]<=ids[i] for i in range(1,len(ids))),"EDGE_ORDER_INVALID")
        check(all(e["cohort_id"]==c["id"] and all(e[k]==v for k,v in current_refs.items())
                  for e in edges),"EDGE_SCOPE_MISMATCH")
        check(len(set(ids))==len(ids),"EDGE_ID_DUPLICATE")
        old_live = {e["id"]:e for e in (prev["edges"] if prev else [])}
        used = {e["id"] for doc in anc for e in doc["edges"]}
        # Only exact live scope on the prescribed copied G03 diagnostic branch
        # permits retaining the original active edge documents.
        copied_branch = (prev is not None and r["request_id"]==family+"-D-AUTH"
                         and r["parent_request_id"]==family+"-G03" and r["sequence"]==4
                         and a==prev["anchors"] and c==prev["cohort"])
        check(all(e["id"] not in used or (copied_branch and e["id"] in old_live)
                  for e in edges),"EDGE_ID_RETIRED")
        check(all(e["id"] not in old_live or e==old_live[e["id"]] for e in edges),
              "EDGE_DOCUMENT_MISMATCH")
        check(all(e["x_row"] in rows["X"] and e["y_row"] in rows["Y"] for e in edges),
              "EDGE_ROW_UNKNOWN")
        xs,ys=[e["x_row"] for e in edges],[e["y_row"] for e in edges]
        check(len(set(xs))==len(xs) and len(set(ys))==len(ys),"EDGE_CONTRADICTION")

    def admit_snapshot(self, prior_handle, snapshot):
        try:
            self.validate(prior_handle,snapshot)
        except Refuse as e:
            return refused_admission(snapshot,str(e)),None
        # Canonical public identity contains entire current request, not a subset.
        # Only after validation does the independent branch acquire immutable handle.
        scope = {"domain":DOMAIN,"profile":snapshot["profile"],
                 "anchors":snapshot["anchors"],"cohort":snapshot["cohort"]}
        scope_digest=obj_sha(scope)
        authority=dict(copy.deepcopy(snapshot),domain=DOMAIN,scope_digest=scope_digest)
        b=enc(authority)
        ad=sha(b)
        h=Handle(b,scope_digest,ad,snapshot["request_id"],self.family,
                 snapshot["sequence"],prior_handle)
        self._handles[id(h)]=h
        payload={"request_id":h.request_id,"status":"ADMITTED","reason":None,
                 "scope_digest":scope_digest,"authority_digest":ad,
                 "parent_request_id":snapshot["parent_request_id"],
                 "authority":json.loads(b)}
        return payload,h

    @staticmethod
    def current_numeric(authority):
        # Re-derive current values, active certified relation and complete
        # residual multiplicity. No cache lookup before this qualifying step.
        x=parse_rows(authority["anchors"]["X"]["raw_ascii"])
        y=parse_rows(authority["anchors"]["Y"]["raw_ascii"])
        certified=[(e["x_row"],e["y_row"]) for e in authority["edges"]]
        sx=sum(x.values(),Fraction(0))
        sy=sum(y.values(),Fraction(0))
        t=sum((x[i]*y[j] for i,j in certified),Fraction(0))
        used_x={i for i,j in certified}
        used_y={j for i,j in certified}
        residual_x=sorted(((v,i) for i,v in x.items() if i not in used_x))
        residual_y=sorted(((v,j) for j,v in y.items() if j not in used_y))
        kdoc=[DOMAIN,len(x),frac_text(sx),frac_text(sy),frac_text(t),
              [frac_text(v) for v,i in residual_x],
              [frac_text(v) for v,j in residual_y]]
        # Standard rearrangement inequality, valid for the stipulated complete
        # residual bijection. Numeric artifacts never store labeled witnesses.
        # Equal values choose ordinary row-ID ordering; any optimal tie allowed.
        return x,y,certified,residual_x,residual_y,kdoc

    @staticmethod
    def extremal_witnesses(certified, rx, ry):
        lower=certified+[(xi,yj) for (_,xi),(_,yj) in zip(rx,reversed(ry))]
        upper=certified+[(xi,yj) for (_,xi),(_,yj) in zip(rx,ry)]
        return {"lower":[list(t) for t in sorted(lower)],
                "upper":[list(t) for t in sorted(upper)]}

    @staticmethod
    def check_and_covariance(witness,x,y,certified):
        if type(witness) is not list or len(witness)!=len(x):
            raise RuntimeError("invalid complete witness")
        pairs=[tuple(p) for p in witness]
        if (set(i for i,j in pairs)!=set(x) or set(j for i,j in pairs)!=set(y)
                or len(set(pairs))!=len(x) or not set(certified).issubset(pairs)
                or list(pairs)!=sorted(pairs)):
            raise RuntimeError("invalid current witness")
        # Direct centered covariance as actual current validation; no float.
        n=len(x)
        mx=sum(x.values(),Fraction(0))/n
        my=sum(y.values(),Fraction(0))/n
        return sum(((x[i]-mx)*(y[j]-my) for i,j in pairs),Fraction(0))/n

    @staticmethod
    def exact_extrema(rx,ry,kdoc):
        # Full exact bound computation on miss, using sorted-residual
        # rearrangement; does not rely on any oracle enumerator.
        _,n,sx,sy,t,_,_=kdoc
        sxf,syf,tf=map(parse_fraction,(sx,sy,t))
        lo=tf+sum((v*w for (v,_),(w,_) in zip(rx,reversed(ry))),Fraction(0))
        hi=tf+sum((v*w for (v,_),(w,_) in zip(rx,ry)),Fraction(0))
        center=sxf*syf/(n*n)
        return [frac_text(lo/n-center),frac_text(hi/n-center)]

    @staticmethod
    def prior_origins(handle):
        return {h.authority_digest:h for h in ancestry(handle)}

    def valid_artifact(self, env, kd, ks, h):
        # Slot was looked up by complete current key; still validate outer
        # binding, exact inner content, immutable payload digest, actual prior
        # origin event and scope lineage. No repair during validation.
        if not exact(env,ENVELOPE_KEYS) or env["binding_key_sha256"]!=ks:
            return False
        a=env["artifact"]
        if not exact(a,ARTIFACT_KEYS):
            return False
        if (a["schema"]!="NUMERIC-EXTREMA/1" or a["validation"]!="FULL_EXACT_EXTREMA"
                or a["key"]!=kd or a["key_sha256"]!=ks
                or not sha_text(env["artifact_sha256"])
                or not ident(a["origin_request_id"])
                or not sha_text(a["origin_authority_digest"])):
            return False
        try:
            b=enc(a)
            if sha(b)!=env["artifact_sha256"] or obj_sha(a["key"])!=ks:
                return False
            bounds=a["exact_bounds"]
            if type(bounds) is not list or len(bounds)!=2:
                return False
            if parse_fraction(bounds[0])>parse_fraction(bounds[1]):
                return False
        except (ValueError,TypeError,UnicodeError,ZeroDivisionError):
            return False
        # Match a real earlier fresh creation by this family, on the current
        # branch ancestry; keep the current and original request identities.
        ad=a["origin_authority_digest"]; rid=a["origin_request_id"]
        prior_h=self.prior_origins(h).get(ad)
        if prior_h is None:
            return False
        compatible_id=rid==prior_h.request_id or (
            rid==self.family+"-D-CACHE" and prior_h.request_id==self.family+"-G02")
        if not compatible_id:
            return False
        record=self._created.get((env["artifact_sha256"],rid,ad))
        return record is not None and record[0]==b

    def evaluate_current(self, admitted_handle, disposable_cache, request_id, mode):
        # Explicit refusal precedence. The supplied cache is not touched on
        # refused/unavailable paths. No numerical result for missing cohort.
        if not self.valid_handle(admitted_handle):
            return evaluate_result(request_id,mode,None,None,"REFUSED","INVALID_HANDLE"),disposable_cache
        h=admitted_handle
        diagnostic_id=(request_id==self.family+"-D-CACHE" and h.request_id==self.family+"-G02")
        if not(type(request_id) is str and (request_id==h.request_id or diagnostic_id)):
            return evaluate_result(request_id,mode,h.scope_digest,h.authority_digest,
                                   "REFUSED","REQUEST_ID_MISMATCH"),disposable_cache
        if type(mode) is not str or mode!=MODE:
            return evaluate_result(request_id,mode,h.scope_digest,h.authority_digest,
                                   "REFUSED","SERVICE_UNSUPPORTED"),disposable_cache
        authority=h.authority()
        # Full authority qualification is not skipped on a cache hit. The
        # original canonical request is independently requalified on current
        # branch ancestor before any numerical access.
        r={k:authority[k] for k in REQUEST_KEYS}
        self.validate(h.parent,r)
        if obj_sha({"domain":DOMAIN,"profile":r["profile"],"anchors":r["anchors"],
                    "cohort":r["cohort"]})!=h.scope_digest or sha(h.authority_bytes)!=h.authority_digest:
            raise RuntimeError("immutable authority identity inconsistent")
        if authority["cohort"] is None:
            out=evaluate_result(request_id,mode,h.scope_digest,h.authority_digest,
                                "UNAVAILABLE","COHORT_UNAVAILABLE")
            self._next_evaluation_number+=1
            return out,disposable_cache

        if type(disposable_cache) is not dict:
            raise RuntimeError("invalid logical cache mapping; block must stop")
        x,y,certified,rx,ry,kdoc=self.current_numeric(authority)
        ks=obj_sha(kdoc)
        present=ks in disposable_cache
        old=disposable_cache.get(ks)
        if diagnostic_id and not present:
            raise RuntimeError("diagnostic slot missing; not manufacturing corruption")
        valid=present and self.valid_artifact(old,kdoc,ks,h)
        pending_created=None
        if valid:
            env=old
            bounds=old["artifact"]["exact_bounds"]
            event="HIT_VALID"
        else:
            bounds=self.exact_extrema(rx,ry,kdoc)
            a={"schema":"NUMERIC-EXTREMA/1","key":kdoc,"key_sha256":ks,
               "exact_bounds":bounds,"origin_request_id":request_id,
               "origin_authority_digest":h.authority_digest,"validation":"FULL_EXACT_EXTREMA"}
            b=enc(a)
            art_hash=sha(b)
            env={"binding_key_sha256":ks,"artifact":a,"artifact_sha256":art_hash}
            event="FALLBACK_REBUILD" if present else "MISS_BUILD"
            pending_created=((art_hash,request_id,h.authority_digest),b)

        witness=self.extremal_witnesses(certified,rx,ry)
        computed=[frac_text(self.check_and_covariance(witness[n],x,y,certified))
                  for n in ("lower","upper")]
        if computed!=bounds:
            # An inconsistency is a failed attempt, not invented typed result.
            raise RuntimeError("fresh current witnesses disagree with qualified bounds")
        lo,hi=map(parse_fraction,bounds)
        if lo>0:
            sign,assess="YES",{"positive":"CONFIRMED","nonpositive":"CONFLICT"}
        elif hi<=0:
            sign,assess="NO",{"positive":"CONFLICT","nonpositive":"CONFIRMED"}
        else:
            sign,assess="UNKNOWN",unavailable_assessments()
        # Functional logical mapping: copy only on insertion/replacement of
        # selected slot; never edit an existing envelope. Deep-copy boundary
        # objects to avoid external mutation of private created record or result.
        cache=dict(disposable_cache)
        if not valid:
            cache[ks]=copy.deepcopy(env)
        out=evaluate_result(request_id,mode,h.scope_digest,h.authority_digest,
                            "DEFINED",None,{"doc":copy.deepcopy(kdoc),"sha256":ks},
                            copy.deepcopy(env),event,list(bounds),witness,sign,assess)
        # Register exact successfully computed/validated immutable creation
        # event only after complete evaluation and receipt construction.
        if pending_created is not None:
            key,b=pending_created
            self._created[key]=(b,self._next_evaluation_number)
        self._next_evaluation_number+=1
        return out,cache

# Driver obligations (not executed here):
# - G(family) fresh for each family/arm, exact public main/diag order, retain
#   immutable own snapshots/caches; deepcopy disposable cache before diagnostics.
# - D_AUTH call admit_snapshot(saved_G03_handle, copied_authority_append).
# - D_CACHE copy own saved G02 cache, select qualifying K slot independently,
#   change only binding_key_sha256 to literal zeros, no slot insertion/movement;
#   log full before/after. Then evaluate_current(saved_G02_handle, mutated_cache,
#   F-D-CACHE, MODE). Do not manufacture a missing entry.
# - Capture actual result/handle/cache/origin/state and receipts, check ancestry
#   custody and exact external oracle, halt on unexpected internal failure.
# - No speed, work, RSS, benchmark or scored result claimed in this proposal.
