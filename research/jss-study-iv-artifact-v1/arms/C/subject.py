"""Pure RCD source proposal; no persistence, file access or native authority."""
from dataclasses import dataclass, replace
from contextvars import ContextVar
from functools import wraps
from fractions import Fraction as F
from hashlib import sha256
import json

PROFILE = "population_covariance_gt_zero/v1"
SIGN = "SIGN_WITH_WITNESS"
EXACT = "EXACT_CURRENT_MAP"
UNITS = ("mm", "cm", "m", "ms", "s", "g", "kg")
LIMIT = 256

class EvidenceError(ValueError):
    """Authoritative input/event refusal; never repair using cache."""
    def __init__(self, code):
        self.code = code
        super().__init__(code)

class CacheFault(RuntimeError):
    """Disposable numerical/registry invariant failure."""

class ProofError(ValueError):
    """Malformed or invalid proposed proof; not authoritative evidence error."""
    def __init__(self, code):
        self.code=code
        super().__init__(code)

_TRACE=ContextVar('rcd_telemetry',default=None)

def record(kind,**fields):
    rows=_TRACE.get()
    if rows is not None:
        rows.append({'ordinal':len(rows)+1,'kind':kind,**fields})

def stage(name):
    def deco(fn):
        @wraps(fn)
        def checked(*args,**kwargs):
            record('ENTER',stage=name)
            try:
                value=fn(*args,**kwargs)
            except Exception as exc:
                record('FAIL',stage=name,exception=type(exc).__name__,code=getattr(exc,'code',None))
                raise
            record('EXIT',stage=name)
            return value
        return checked
    return deco

def proof_need(ok,code):
    if not ok:
        raise ProofError(code)

def op(fn,*args):
    rows=[]
    token=_TRACE.set(rows)
    try:
        out=fn(*args)
        return (*out[:-1],{**out[-1],'algorithm_events':tuple(rows)})
    except Exception as exc:
        # Preserve failed prefix, never change authoritative refusal identity.
        exc.rcd_events=tuple(rows)
        raise
    finally:
        _TRACE.reset(token)

def need(condition, code):
    if not condition:
        raise EvidenceError(code)

def cache_need(condition):
    if not condition:
        raise CacheFault("CACHE_INVARIANT")

@stage('key')
def key(o):
    payload=json.dumps(o,sort_keys=True,ensure_ascii=True,separators=(',',':')).encode('ascii')
    record('HASH',bytes=len(payload),canonicalizations=1)
    return sha256(payload).hexdigest()

def fid(s):
    return type(s) is str and 0<len(s)<=128 and all(33<=ord(ch)<=126 for ch in s)

def sha(s):
    return isinstance(s, str) and len(s) == 64 and all(c in "0123456789abcdef" for c in s)

def num(v):
    return type(v) is F and v.numerator.bit_length() <= 432 and v.denominator.bit_length() <= 432

def textnum(v):
    return str(v)

@dataclass(frozen=True)
class Row:
    id: str
    value: F

@dataclass(frozen=True)
class Anchor:
    source: str
    file: str
    revision: int
    digest: str
    column: int
    unit: str
    rows: tuple

    def doc(self):
        return [self.source, self.file, self.revision, self.digest, self.column,
                self.unit, [[r.id, textnum(r.value)] for r in self.rows]]

@dataclass(frozen=True)
class Scope:
    project: str
    x: Anchor
    y: Anchor
    cohort: str | None
    profile: str = PROFILE

    def doc(self):
        return [self.project, self.x.doc(), self.y.doc(), self.cohort, self.profile]

    @property
    def digest(self):
        return key(self.doc())

@dataclass(frozen=True)
class Edge:
    id: str
    scope: str
    x: str
    y: str

    def doc(self):
        return [self.id, self.scope, self.x, self.y]

@dataclass(frozen=True)
class State:
    scope: Scope
    seq: int = 0
    active: tuple = ()
    retired: tuple = ()
    events: tuple = ()
    issued_cohorts: tuple = ()
    issued_files: tuple = ()

    @property
    def digest(self):
        return key([self.scope.doc(), self.seq, [e.doc() for e in self.active],
                    list(self.retired), list(self.events), list(self.issued_cohorts), list(self.issued_files)])

@dataclass(frozen=True)
class Event:
    id: str
    action: str
    edge: Edge | None = None
    scope: Scope | None = None

    @property
    def digest(self):
        return key([self.id, self.action, self.edge.doc() if self.edge else None,
                    self.scope.doc() if self.scope else None])

@stage('validate_anchor')
def validate_anchor(a):
    need(type(a) is Anchor, "ANCHOR_TYPE")
    need(fid(a.source) and fid(a.file) and sha(a.digest), "ANCHOR_IDENTITY")
    need(type(a.revision) is int and a.revision >= 1 and
         type(a.column) is int and 1 <= a.column <= 64, "ANCHOR_VERSION_COLUMN")
    need(isinstance(a.unit, str) and len(a.unit) <= 7, "ANCHOR_UNIT")
    need(type(a.rows) is tuple and len(a.rows) <= LIMIT, "ANCHOR_ROWS_LIMIT")
    record("ANCHOR_CHECK",rows=len(a.rows))
    need(all(type(r) is Row and fid(r.id) and num(r.value) for r in a.rows),
         "ROW_ID_OR_VALUE")
    need(len({r.id for r in a.rows}) == len(a.rows), "ROW_DUPLICATE")

@stage('availability')
def availability(s):
    need(type(s) is Scope,"SCOPE_TYPE")
    validate_anchor(s.x)
    validate_anchor(s.y)
    need(fid(s.project) and s.x.source != s.y.source and s.x.file != s.y.file,
         "SCOPE_IDENTITY")
    need(s.profile == PROFILE, "PROFILE_UNSUPPORTED")
    if s.cohort is None:
        return "COHORT_UNAVAILABLE"
    need(fid(s.cohort), "COHORT_IDENTITY")
    if not s.x.rows or len(s.x.rows) != len(s.y.rows):
        return "COHORT_SHAPE_UNAVAILABLE"
    if s.x.unit not in UNITS or s.x.unit != s.y.unit:
        return "UNIT_UNAVAILABLE"
    return None

@stage('validate_state')
def validate_state(st):
    need(type(st) is State and type(st.scope) is Scope, "STATE_TYPE")
    reason = availability(st.scope)
    need(type(st.seq) is int and st.seq >= 0 and type(st.events) is tuple
         and st.seq == len(st.events), "STATE_SEQUENCE")
    need(all(type(p) is tuple and len(p) == 2 and fid(p[0]) and sha(p[1])
             for p in st.events), "EVENT_HISTORY")
    need(len({p[0] for p in st.events}) == len(st.events), "EVENT_HISTORY_DUPLICATE")
    need(type(st.active) is tuple and type(st.retired) is tuple, "STATE_COLLECTION")
    need(type(st.issued_cohorts) is tuple and all(fid(v) for v in st.issued_cohorts) and
         st.issued_cohorts==tuple(sorted(set(st.issued_cohorts))), "COHORT_HISTORY")
    need(type(st.issued_files) is tuple and all(fid(v) for v in st.issued_files) and
         st.issued_files==tuple(sorted(set(st.issued_files))), "FILE_HISTORY")
    need({st.scope.x.file,st.scope.y.file}.issubset(st.issued_files) and
         (st.scope.cohort is None or st.scope.cohort in st.issued_cohorts), "SCOPE_HISTORY")
    need(all(fid(p) for p in st.retired) and st.retired == tuple(sorted(set(st.retired))),
         "RETIRED_IDENTITY")
    X = {r.id for r in st.scope.x.rows}
    Y = {r.id for r in st.scope.y.rows}
    need(all(type(e) is Edge and fid(e.id) and sha(e.scope) and fid(e.x) and fid(e.y)
             for e in st.active), "EDGE_TYPE")
    record("AUTHORITY_COLLECTIONS",active=len(st.active),retired=len(st.retired),events=len(st.events),
           issued_files=len(st.issued_files),issued_cohorts=len(st.issued_cohorts),rows=len(X)+len(Y))
    need(list(st.active) == sorted(st.active, key=lambda e: e.id), "ACTIVE_ORDER")
    need(len({e.id for e in st.active}) == len(st.active) and
         not set(st.retired).intersection(e.id for e in st.active), "EDGE_IDENTITY")
    need(not reason or not st.active, "UNAVAILABLE_ACTIVE_EDGES")
    for e in st.active:
        need(fid(e.id) and e.scope == st.scope.digest, "EDGE_SCOPE")
        need(e.x in X and e.y in Y, "EDGE_ROW_UNKNOWN")
    need(len({e.x for e in st.active}) == len(st.active) and
         len({e.y for e in st.active}) == len(st.active), "EDGE_CONTRADICTION")
    return reason

@stage('start')
def start(scope):
    need(type(scope) is Scope, "SCOPE_TYPE")
    availability(scope)
    st=State(scope,issued_cohorts=() if scope.cohort is None else (scope.cohort,),
             issued_files=tuple(sorted((scope.x.file,scope.y.file))))
    validate_state(st)
    return st

@stage('advance')
def advance(st, event, expected):
    """Pure accepted-state candidate; no side effect or durable commit."""
    reason = validate_state(st)
    need(expected == st.digest, "STALE_SNAPSHOT")
    need(type(event) is Event and fid(event.id), "EVENT_IDENTITY")
    if event.action in ("add","withdraw"):
        need(event.scope is None and type(event.edge) is Edge, "EVENT_SHAPE")
        need(fid(event.edge.id) and sha(event.edge.scope) and fid(event.edge.x) and
             fid(event.edge.y), "EDGE_DOCUMENT")
    elif event.action=="replace_scope":
        need(event.edge is None and type(event.scope) is Scope,"EVENT_SHAPE")
        availability(event.scope)
    else:
        raise EvidenceError("EVENT_ACTION")
    old = dict(st.events)
    if event.id in old:
        # Recovery of identical committed event requires native archive lookup.
        raise EvidenceError("EVENT_ALREADY_RECORDED" if old[event.id] == event.digest
                            else "EVENT_ID_CONFLICT")
    record("STATE_COPY",active=len(st.active),retired=len(st.retired),events=len(st.events),
           issued_files=len(st.issued_files),issued_cohorts=len(st.issued_cohorts))
    active = {e.id: e for e in st.active}
    retired = set(st.retired)
    scope = st.scope
    issued_cohorts=set(st.issued_cohorts)
    issued_files=set(st.issued_files)
    if event.action == "add":
        need(event.scope is None and type(event.edge) is Edge, "EVENT_SHAPE")
        e = event.edge
        need(reason is None, reason or "SCOPE_UNAVAILABLE")
        need(e.scope == scope.digest, "STALE_EDGE_SCOPE")
        need(fid(e.id) and e.id not in active and e.id not in retired, "EDGE_ID_REUSED")
        need(e.x in {r.id for r in scope.x.rows} and
             e.y in {r.id for r in scope.y.rows}, "EDGE_ROW_UNKNOWN")
        need(not any(p.x == e.x or p.y == e.y for p in active.values()),
             "EDGE_CONTRADICTION")
        active[e.id] = e
    elif event.action == "withdraw":
        need(event.scope is None and type(event.edge) is Edge, "EVENT_SHAPE")
        e = event.edge
        need(e.scope == scope.digest, "STALE_EDGE_SCOPE")
        need(e.id in active, "EDGE_NOT_LIVE")
        need(active[e.id] == e, "EDGE_DOCUMENT_MISMATCH")
        del active[e.id]
        retired.add(e.id)
    elif event.action == "replace_scope":
        need(event.edge is None and type(event.scope) is Scope, "EVENT_SHAPE")
        s = event.scope
        availability(s)
        need(s.project == scope.project and s.profile == scope.profile and
             s.x.source == scope.x.source and s.y.source == scope.y.source,
             "SCOPE_IDENTITY_CHANGE")
        need(s.digest != scope.digest, "NO_SCOPE_CHANGE")
        for a, b in ((scope.x, s.x), (scope.y, s.y)):
            # Exact unchanged observation allowed; a changed observation requires
            # a strictly newer source version and distinct immutable file ID.
            need(a == b or (b.revision > a.revision and b.file not in issued_files),
                 "SOURCE_REVISION_NOT_FRESH")
            if a != b:
                issued_files.add(b.file)
        if s.cohort is not None:
            need(s.cohort not in issued_cohorts, "COHORT_NOT_FRESH")
            issued_cohorts.add(s.cohort)
        retired.update(active)
        active.clear()
        scope = s
    else:
        raise EvidenceError("EVENT_ACTION")
    nxt = State(scope, st.seq + 1, tuple(sorted(active.values(), key=lambda e: e.id)),
                tuple(sorted(retired)),st.events+((event.id,event.digest),),
                tuple(sorted(issued_cohorts)),tuple(sorted(issued_files)))
    validate_state(nxt)
    return nxt

@stage('sortedrows')
def sortedrows(rows):
    material=tuple(rows)
    record("RANK_SORT_COPY",items=len(material))
    return tuple(sorted(material,key=lambda r:(r.value,r.id)))

def product(x,y,role):
    v=x*y
    record("PRODUCT",role=role,operand_bits=(x.numerator.bit_length(),x.denominator.bit_length(),y.numerator.bit_length(),y.denominator.bit_length()))
    return v

@stage('dot')
def dot(a,b):
    return sum((product(x.value,y.value,"full_rank") for x,y in zip(a,b,strict=True)),F(0))

@stage('findrank')
def findrank(a,id):
    for i,r in enumerate(a):
        record("RANK_PROBE",position=i)
        if r.id == id:
            return i
    raise CacheFault("CACHE_RANK_MISSING")

@stage('cut')
def cut(a,b,i,j,d):
    """0-based index specialization of the exact aligned deletion formula."""
    cache_need(len(a)==len(b) and 0<=i<len(a) and 0<=j<len(b))
    lo,hi = min(i,j),max(i,j)
    record("RANK_SPAN",left=i,right=j,old_terms=hi-lo+1,new_terms=hi-lo)
    old=sum((product(a[r].value,b[r].value,"delta_old") for r in range(lo,hi+1)),F(0))
    if i<=j:
        new=sum((product(a[r+1].value,b[r].value,"delta_new") for r in range(i,j)),F(0))
    else:
        new=sum((product(a[r].value,b[r+1].value,"delta_new") for r in range(j,i)),F(0))
    return d-old+new, 2*(hi-lo)+1

@stage('aligned_insert')
def aligned_insert(a,b,i,j,dsmall):
    # a,b are the larger arrays. D_large= D_small - cut(a,b,i,j,0).
    shift,count=cut(a,b,i,j,F(0))
    return dsmall-shift,count

@dataclass(frozen=True)
class Rank:
    scope: str
    state: str
    n: int
    sx: F
    sy: F
    t: F
    a: tuple
    b: tuple
    plus: F
    minus: F

    def interval(self):
        cache_need(self.n>=1)
        offset=self.sx*self.sy/(self.n*self.n)
        return ((self.t+self.minus)/self.n-offset,
                (self.t+self.plus)/self.n-offset)

@stage('rebuild')
def rebuild(st):
    reason=validate_state(st)
    need(reason is None, reason or "SCOPE_UNAVAILABLE")
    x={r.id:r for r in st.scope.x.rows}
    y={r.id:r for r in st.scope.y.rows}
    usedx={e.x for e in st.active}
    usedy={e.y for e in st.active}
    a=sortedrows(r for r in x.values() if r.id not in usedx)
    b=sortedrows(r for r in y.values() if r.id not in usedy)
    return Rank(st.scope.digest,st.digest,len(x),
                sum((r.value for r in x.values()),F(0)),
                sum((r.value for r in y.values()),F(0)),
                sum((product(x[e.x].value,y[e.y].value,"fixed_rebuild") for e in st.active),F(0)),
                a,b,dot(a,b),dot(a,b[::-1]))

@stage('delta')
def delta(r,st,nxt,event):
    """Pure numeric delta after independent authoritative event admission."""
    cache_need(r.scope==st.scope.digest and r.state==st.digest)
    cache_need(r.n==len(st.scope.x.rows)==len(st.scope.y.rows) and
               len(r.a)==len(r.b)==r.n-len(st.active))
    cache_need(nxt.scope.digest==st.scope.digest and
               event.action in ("add","withdraw"))
    e=event.edge
    x={v.id:v for v in st.scope.x.rows}
    y={v.id:v for v in st.scope.y.rows}
    u,v=x[e.x],y[e.y]
    if event.action=="add":
        i,j=findrank(r.a,u.id),findrank(r.b,v.id)
        cache_need(r.a[i]==u and r.b[j]==v)
        p,pc=cut(r.a,r.b,i,j,r.plus)
        m,mc=cut(r.a,r.b[::-1],i,len(r.b)-1-j,r.minus)
        a=r.a[:i]+r.a[i+1:]
        b=r.b[:j]+r.b[j+1:]
        record("RANK_DELETE_COPY",a_items=len(a),b_items=len(b))
        out=replace(r,state=nxt.digest,t=r.t+product(u.value,v.value,"fixed_delta"),a=a,b=b,plus=p,minus=m)
    else:
        cache_need(all(w.id!=u.id for w in r.a) and all(w.id!=v.id for w in r.b))
        a=sortedrows(r.a+(u,))
        b=sortedrows(r.b+(v,))
        i,j=findrank(a,u.id),findrank(b,v.id)
        p,pc=aligned_insert(a,b,i,j,r.plus)
        m,mc=aligned_insert(a,b[::-1],i,len(b)-1-j,r.minus)
        out=replace(r,state=nxt.digest,t=r.t-product(u.value,v.value,"fixed_delta"),a=a,b=b,plus=p,minus=m)
    cache_need(len(out.a)==len(out.b)==out.n-len(nxt.active))
    lo,hi=out.interval()
    cache_need(lo<=hi)
    return out, {"aligned_products":pc,"reverse_products":mc,
                 "fixed_products":1,"cache_fallback":0}

def sign(interval):
    lo,hi=interval
    need(lo<=hi,"INVALID_INTERVAL")
    return "YES" if lo>0 else "NO" if hi<=0 else "UNKNOWN"

@stage('full_pairs')
def full_pairs(st, a,b,reverse):
    bb=b[::-1] if reverse else b
    record("WITNESS_CONSTRUCTION",pairs=len(st.active)+len(a))
    return tuple(sorted([(e.x,e.y) for e in st.active] +
                        [(x.id,y.id) for x,y in zip(a,bb,strict=True)]))

@dataclass(frozen=True)
class Proof:
    scope: str
    support: tuple
    interval: tuple
    lower: tuple
    upper: tuple
    decision: str

    @property
    def digest(self):
        return key([self.scope,[e.doc() for e in self.support],
                    [textnum(t) for t in self.interval],self.lower,self.upper,self.decision])

@stage('subset')
def subset(st,support):
    validate_state(st)
    proof_need(type(support) is tuple and all(type(e) is Edge and fid(e.id) and sha(e.scope) and fid(e.x) and fid(e.y) for e in support),"SUPPORT_SHAPE")
    active={e.id:e for e in st.active}
    ids=tuple(e.id for e in support)
    record("SUPPORT_CHECK",support=len(ids),active=len(active))
    proof_need(ids==tuple(sorted(set(ids))),"SUPPORT_IDENTITY")
    proof_need(all(active.get(e.id)==e for e in support),"SUPPORT_NOT_LIVE")
    return replace(st,active=support)

@stage('derive')
def derive(st,support,r=None):
    """Actual arithmetic derivation from live support. No proof authority alone."""
    sub=subset(st,support)
    q=rebuild(sub) if r is None else r
    cache_need(q.state==sub.digest and q.scope==sub.scope.digest)
    interval=q.interval()
    cache_need(interval[0]<=interval[1])
    return Proof(sub.scope.digest,support,interval,
                 full_pairs(sub,q.a,q.b,True),full_pairs(sub,q.a,q.b,False),
                 sign(interval))

@stage('proof_shape')
def proof_shape(p):
    proof_need(type(p) is Proof and sha(p.scope),"PROOF_SHAPE")
    proof_need(type(p.support) is tuple and all(type(e) is Edge and fid(e.id) and sha(e.scope) and fid(e.x) and fid(e.y) for e in p.support),"SUPPORT_SHAPE")
    proof_need(tuple(e.id for e in p.support)==tuple(sorted({e.id for e in p.support})),"SUPPORT_IDENTITY")
    proof_need(type(p.interval) is tuple and len(p.interval)==2 and all(type(v) is F for v in p.interval) and p.interval[0]<=p.interval[1],"PROOF_INTERVAL")
    proof_need(p.decision in ("YES","NO","UNKNOWN"),"PROOF_DECISION")
    for w in (p.lower,p.upper):
        proof_need(type(w) is tuple and all(type(z) is tuple and len(z)==2 and fid(z[0]) and fid(z[1]) for z in w),"WITNESS_SHAPE")

@stage('check_proof')
def check_proof(st,p):
    """Authority validation errors propagate; only malformed proof is ProofError."""
    validate_state(st)
    proof_shape(p)
    proof_need(p.scope==st.scope.digest,"PROOF_SCOPE")
    sub=subset(st,p.support)
    q=rebuild(sub)
    expected=q.interval()
    proof_need(p.interval==expected and p.decision==sign(expected),"PROOF_BOUND")
    x={r.id:r.value for r in st.scope.x.rows}
    y={r.id:r.value for r in st.scope.y.rows}
    for w,target in ((p.lower,expected[0]),(p.upper,expected[1])):
        record("WITNESS_CHECK",pairs=len(w))
        proof_need(len(w)==len(x),"WITNESS_SHAPE")
        proof_need({i for i,j in w}==set(x) and {j for i,j in w}==set(y),"WITNESS_BIJECTION")
        proof_need(set((e.x,e.y) for e in p.support).issubset(w),"WITNESS_NOT_COMPATIBLE")
        observed=sum((product(x[i],y[j],"verify_witness") for i,j in w),F(0))/len(x)-sum(x.values(),F(0))*sum(y.values(),F(0))/(len(x)**2)
        proof_need(observed==target,"WITNESS_ENDPOINT")
    return p.digest

@dataclass(frozen=True)
class Registry:
    """Immutable compact current proof index; historical persistence not here."""
    proofs: tuple=()                # (digest, Proof)
    eligible: tuple=()              # (support size, ordered IDs, digest), sorted
    reverse: tuple=()               # (edge ID, tuple of affected digests)
    missing: tuple=()               # (proof digest, tuple of retired support IDs)

    @stage('registry.register')
    def register(self,st,p):
        proof_shape(p)
        d=p.digest
        record("REGISTRY_COPY",proofs=len(self.proofs),reverse=len(self.reverse),missing=len(self.missing),eligible=len(self.eligible))
        proof=dict(self.proofs)
        if d in proof:
            cache_need(proof[d]==p and dict(self.missing).get(d)==())
            # Conservative development: full validation on reuse, too.
            check_proof(st,p)
            return self
        cache_need(check_proof(st,p)==d)
        proof[d]=p
        rev=dict(self.reverse)
        missing=dict(self.missing)
        missing[d]=()
        for e in p.support:
            record("REVERSE_INDEX_INSERT",old_size=len(rev.get(e.id,())))
            rev[e.id]=tuple(sorted(set(rev.get(e.id,()))|{d}))
        elig=set(self.eligible)
        if p.decision!="UNKNOWN":
            elig.add((len(p.support),tuple(e.id for e in p.support),d))
        return Registry(tuple(sorted(proof.items())),tuple(sorted(elig)),
                        tuple(sorted(rev.items())),tuple(sorted(missing.items())))

    @stage('registry.retire')
    def retire(self,id):
        record("REGISTRY_RETIRE_COPY",proofs=len(self.proofs),reverse=len(self.reverse),missing=len(self.missing),eligible=len(self.eligible))
        rev=dict(self.reverse)
        m=dict(self.missing)
        elig=set(self.eligible)
        for d in rev.get(id,()):
            record("RETIRE_VISIT")
            cache_need(d in m and id not in m[d])
            m[d]=tuple(sorted(m[d]+(id,)))
            p=dict(self.proofs)[d]
            elig.discard((len(p.support),tuple(e.id for e in p.support),d))
        return replace(self,eligible=tuple(sorted(elig)),missing=tuple(sorted(m.items())))

    @stage('registry.choose')
    def choose(self,st):
        record("REGISTRY_QUERY_COPY",active=len(st.active),proofs=len(self.proofs),missing=len(self.missing),eligible=len(self.eligible))
        active={e.id:e for e in st.active}
        proofs=dict(self.proofs)
        missing=dict(self.missing)
        if not self.eligible:
            return None
        size,ids,d=self.eligible[0]
        cache_need(d in proofs and missing.get(d)==())
        p=proofs[d]
        cache_need((len(p.support),tuple(e.id for e in p.support),p.digest)==(size,ids,d))
        cache_need(p.scope==st.scope.digest and p.decision!="UNKNOWN")
        cache_need(all(active.get(e.id)==e for e in p.support))
        try:
            check_proof(st,p)
        except ProofError as exc:
            raise CacheFault("CACHE_PROOF_INVALID") from exc
        return p

@dataclass(frozen=True)
class Cache:
    state: str
    rank: Rank | None
    registry: Registry

@stage('validate_cache')
def validate_cache(st,c):
    """Authority already validated; check only disposable representation here."""
    cache_need(type(c) is Cache and sha(c.state) and c.state==st.digest and type(c.registry) is Registry)
    z=c.registry
    cache_need(all(type(v) is tuple for v in (z.proofs,z.eligible,z.reverse,z.missing)))
    # Shape before hashing, comparing or creating dictionaries; all malformed
    # cache documents become typed CacheFault, not authority EvidenceError.
    cache_need(all(type(t) is tuple and len(t)==2 and sha(t[0]) and type(t[1]) is Proof for t in z.proofs))
    cache_need(all(type(t) is tuple and len(t)==2 and fid(t[0]) and type(t[1]) is tuple and all(sha(d) for d in t[1]) for t in z.reverse))
    cache_need(all(type(t) is tuple and len(t)==2 and sha(t[0]) and type(t[1]) is tuple and all(fid(i) for i in t[1]) for t in z.missing))
    cache_need(all(type(t) is tuple and len(t)==3 and type(t[0]) is int and type(t[1]) is tuple and all(fid(i) for i in t[1]) and sha(t[2]) for t in z.eligible))
    for table in (z.proofs,z.reverse,z.missing):
        cache_need(tuple(t[0] for t in table)==tuple(sorted({t[0] for t in table})))
    pmap=dict(z.proofs); rev=dict(z.reverse); absent=dict(z.missing)
    active={e.id:e for e in st.active}; retired=set(st.retired)
    cache_need(set(absent)==set(pmap))
    exp_rev={}; eligible=[]
    record("CACHE_REGISTRY_VALIDATE",proofs=len(pmap),eligible=len(z.eligible),reverse=len(rev),active=len(active))
    for d,p in pmap.items():
        try: proof_shape(p)
        except ProofError as exc: raise CacheFault("CACHE_PROOF_SHAPE") from exc
        cache_need(d==p.digest and p.scope==st.scope.digest)
        exp_missing=[]
        for e in p.support:
            record("CACHE_SUPPORT_VISIT")
            cache_need(e.scope==st.scope.digest)
            exp_rev.setdefault(e.id,set()).add(d)
            if e.id in active: cache_need(active[e.id]==e)
            else:
                cache_need(e.id in retired)
                exp_missing.append(e.id)
        cache_need(absent[d]==tuple(sorted(exp_missing)))
        if not exp_missing and p.decision!="UNKNOWN":
            eligible.append((len(p.support),tuple(e.id for e in p.support),d))
    cache_need(rev=={i:tuple(sorted(ds)) for i,ds in exp_rev.items()} and z.eligible==tuple(sorted(eligible)))
    unavailable=availability(st.scope)
    if unavailable:
        cache_need(c.rank is None and not z.proofs)
        return
    r=c.rank
    cache_need(type(r) is Rank and r.scope==st.scope.digest and r.state==st.digest and type(r.n) is int and r.n==len(st.scope.x.rows) and all(type(v) is F for v in (r.sx,r.sy,r.t,r.plus,r.minus)))
    cache_need(type(r.a) is tuple and type(r.b) is tuple and all(type(v) is Row and fid(v.id) and num(v.value) for v in r.a+r.b))
    usedx={e.x for e in st.active}; usedy={e.y for e in st.active}
    cache_need(r.a==sortedrows(v for v in st.scope.x.rows if v.id not in usedx) and r.b==sortedrows(v for v in st.scope.y.rows if v.id not in usedy))
    cache_need(r.interval()[0]<=r.interval()[1])
    # Numeric aggregate corruption can pass a shape check. New/read proof
    # validates exact endpoints independently before any result is returned.

@stage('fresh')
def fresh(st):
    reason=validate_state(st)
    return Cache(st.digest, None if reason else rebuild(st), Registry())

@stage('_update')
def _update(st,c,event,expected):
    """Return pure proposal, disposable cache and work telemetry.

    Must NOT publish before native atomic commit. Caller archives rejects and
    actual work; proof cache update only goes live when commit succeeds.
    """
    nxt=advance(st,event,expected)  # authoritative reject propagates; no mutation
    def step(q):
        validate_cache(st,q)
        if event.action=="replace_scope":
            return fresh(nxt),{"aligned_products":0,"reverse_products":0,
                               "fixed_products":0,"cache_fallback":0,"scope_rebuild":1}
        cache_need(q.rank is not None)
        rank,work=delta(q.rank,st,nxt,event)
        registry=q.registry
        if event.action=="withdraw":
            registry=registry.retire(event.edge.id)
        else:
            single=derive(nxt,(event.edge,))
            try:
                registry=registry.register(nxt,single)
            except ProofError as exc:
                raise CacheFault("CACHE_PROOF_INVALID") from exc
        return Cache(nxt.digest,rank,registry),work
    try:
        result,work=step(c)
    except CacheFault:
        # Only transient cache invariant failures. Revalidate authority first.
        validate_state(st)
        validate_state(nxt)
        record("CACHE_FALLBACK",policy="drop_transient_registry_rebuild_current")
        result=fresh(nxt)
        if event.action=="add":
            single=derive(nxt,(event.edge,))
            result=replace(result,registry=result.registry.register(nxt,single))
        work={"cache_fallback":1,"scope_rebuild":1}
        # Previous attempted work must be recorded by controller; not zero.
    return nxt,result,work

@stage('_evaluate')
def _evaluate(st,c,mode):
    need(mode in (SIGN,EXACT),"MODE_UNSUPPORTED")
    reason=validate_state(st)
    if reason:
        work={"cache_fallback":0}
        try:
            validate_cache(st,c)
        except CacheFault:
            record("CACHE_FALLBACK",policy="drop_transient_registry_rebuild_current")
            c=fresh(st)
            work={"cache_fallback":1,"scope_rebuild":1}
        return {"mode":mode,"scope":st.scope.digest,"status":"UNAVAILABLE",
                "reason":reason,"exact_bounds":None,"proof":None},c,work
    def attempt(q):
        validate_cache(st,q)
        cache_need(q.rank is not None and q.rank.state==st.digest)
        if mode==SIGN:
            p=q.registry.choose(st)
            if p is None:
                p=derive(st,st.active,q.rank)
                try:
                    registry=q.registry.register(st,p)
                except ProofError as exc:
                    raise CacheFault("CACHE_PROOF_INVALID") from exc
                q=replace(q,registry=registry)
            result={"mode":mode,"scope":st.scope.digest,"status":p.decision,
                    "reason":"RELATION_INDETERMINATE" if p.decision=="UNKNOWN" else "SIGN_IDENTIFIED",
                    "exact_bounds":None,"proof":None if p.decision=="UNKNOWN" else p}
            return result,q,{"cache_fallback":0}
        # Exact current-map always derives complete current support and checks
        # both endpoints/witnesses. Same policy applies to generic comparator.
        p=derive(st,st.active,q.rank)
        try:
            registry=q.registry.register(st,p)
        except ProofError as exc:
            raise CacheFault("CACHE_PROOF_INVALID") from exc
        q=replace(q,registry=registry)
        return {"mode":mode,"scope":st.scope.digest,"status":p.decision,
                "reason":"EXACT_CURRENT_MAP","exact_bounds":p.interval,"proof":p},q,{"cache_fallback":0}
    try:
        return attempt(c)
    except CacheFault:
        validate_state(st)
        record("CACHE_FALLBACK",policy="drop_transient_registry_rebuild_current")
        result,q,work=attempt(fresh(st))  # one deterministic fallback
        return result,q,{**work,"cache_fallback":1,"scope_rebuild":1}

def update(st,c,event,expected):
    return op(_update,st,c,event,expected)

def evaluate(st,c,mode):
    return op(_evaluate,st,c,mode)

def assess(sign_status,expected_positive):
    need(type(expected_positive) is bool,"CLAIM_ASSERTION_TYPE")
    need(sign_status in ("YES","NO","UNKNOWN","UNAVAILABLE"),"SIGN_STATUS")
    if sign_status in ("UNKNOWN","UNAVAILABLE"):
        return "UNAVAILABLE"
    return "CONFIRMED" if (sign_status=="YES")==expected_positive else "CONFLICT"
