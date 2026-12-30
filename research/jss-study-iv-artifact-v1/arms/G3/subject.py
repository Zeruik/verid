"""Independent conventional G3 numerical and dependency components.
Pure finite exact arithmetic. Authority/receipt adapter is separate; no IO.
"""
from bisect import bisect_left
from dataclasses import dataclass
from fractions import Fraction
from collections import defaultdict
from contextlib import contextmanager
from contextvars import ContextVar
from hashlib import sha256
from json import dumps
import re


def exact(value):
    if isinstance(value, bool):
        raise ValueError("not an exact rational")
    if isinstance(value, (str, int, Fraction)):
        return Fraction(value)
    raise ValueError("not an exact rational")


def rank_rows(rows):
    note("RANK_SORT_COPY",items=len(rows))
    return tuple(sorted((exact(value), row_id) for row_id, value in rows.items()))


def reversed_rows(values):
    result=tuple(reversed(values))
    note("RANK_REVERSE_COPY",items=len(result))
    return result


def dot(left, right):
    if len(left) != len(right):
        raise ValueError("unequal residual size")
    return sum((mul(a[0],b[0],"direct_dot") for a, b in zip(left, right)), Fraction(0))


def deleted_adjustment(left, right, i, j):
    """Generic oriented dot node: exact change when deleting ranks i,j.
    Returns delta and number of coefficient products, not measured CPU.
    """
    if len(left) != len(right) or not 0 <= i < len(left) or not 0 <= j < len(right):
        raise ValueError("invalid deletion position")
    a, b = min(i, j), max(i, j)
    old = sum((mul(left[r][0],right[r][0],"old_span") for r in range(a, b+1)), Fraction(0))
    if i <= j:
        new = sum((mul(left[r+1][0],right[r][0],"shifted_span") for r in range(a, b)), Fraction(0))
    else:
        new = sum((mul(left[r][0],right[r+1][0],"shifted_span") for r in range(a, b)), Fraction(0))
    note("RANK_SPAN",left=i,right=j,old_terms=b-a+1,new_terms=b-a)
    return new-old, 2*(b-a)+1, b-a+1


@dataclass(frozen=True)
class RankState:
    n: int
    sum_x: Fraction
    sum_y: Fraction
    matched_dot: Fraction
    left: tuple
    right: tuple
    forward: Fraction
    reverse: Fraction

    @property
    def interval(self):
        if self.n < 1:
            raise ValueError("empty cohort")
        center = mul(self.sum_x,self.sum_y,"centering")/(self.n*self.n)
        return ((self.matched_dot+self.reverse)/self.n-center,
                (self.matched_dot+self.forward)/self.n-center)

    @property
    def sign(self):
        lo, hi = self.interval
        return "YES" if lo > 0 else "NO" if hi <= 0 else "UNKNOWN"


def rebuild_rank(rows_x, rows_y, pairs):
    pairs=tuple(pairs)
    if not rows_x or len(rows_x) != len(rows_y):
        raise ValueError("unequal cohort")
    if len({a for a, b in pairs}) != len(pairs) or len({b for a, b in pairs}) != len(pairs):
        raise ValueError("noninjective relation")
    if any(a not in rows_x or b not in rows_y for a, b in pairs):
        raise ValueError("unknown row")
    left_ids, right_ids = {a for a, b in pairs}, {b for a, b in pairs}
    left = rank_rows({k:v for k,v in rows_x.items() if k not in left_ids})
    right = rank_rows({k:v for k,v in rows_y.items() if k not in right_ids})
    note("RANK_REBUILD_COPY",rows_x=len(rows_x),rows_y=len(rows_y),
         residual_x=len(left),residual_y=len(right),fixed_pairs=len(pairs))
    return RankState(len(rows_x),
                     sum(map(exact, rows_x.values()), Fraction(0)),
                     sum(map(exact, rows_y.values()), Fraction(0)),
                     sum((mul(exact(rows_x[a]),exact(rows_y[b]),"matched_rebuild") for a,b in pairs), Fraction(0)),
                     left, right, dot(left, right), dot(left, reversed_rows(right)))


def locate(sorted_rows, record, present):
    place = bisect_left(sorted_rows, record)
    exists = place < len(sorted_rows) and sorted_rows[place] == record
    if exists != present:
        raise ValueError("rank membership mismatch")
    note("RANK_PROBE",position=place)
    return place


def generic_pair_add(state, x, y):
    """x and y are exact (value, immutable row ID) keys, already authorized."""
    x = (exact(x[0]), x[1])
    y = (exact(y[0]), y[1])
    i, j = locate(state.left, x, True), locate(state.right, y, True)
    k = len(state.left)
    forward, cp, sp = deleted_adjustment(state.left, state.right, i, j)
    reverse, cm, sm = deleted_adjustment(state.left, reversed_rows(state.right), i, k-1-j)
    next_state = RankState(state.n, state.sum_x, state.sum_y,
                           state.matched_dot+mul(x[0],y[0],"fixed_add"),
                           state.left[:i]+state.left[i+1:],
                           state.right[:j]+state.right[j+1:],
                           state.forward+forward, state.reverse+reverse)
    note("RANK_DELETE_COPY",a_items=len(next_state.left),b_items=len(next_state.right))
    return next_state, {"forward_products":cp,"reverse_products":cm,
                        "forward_span":sp,"reverse_span":sm,"matched_products":1}


def generic_pair_remove(state, x, y):
    """Reverse the oriented deletion delta on larger post-insertion arrays."""
    x = (exact(x[0]), x[1])
    y = (exact(y[0]), y[1])
    i, j = locate(state.left, x, False), locate(state.right, y, False)
    left = state.left[:i]+(x,)+state.left[i:]
    right = state.right[:j]+(y,)+state.right[j:]
    forward, cp, sp = deleted_adjustment(left, right, i, j)
    reverse, cm, sm = deleted_adjustment(left, reversed_rows(right), i, len(right)-1-j)
    next_state = RankState(state.n, state.sum_x, state.sum_y,
                           state.matched_dot-mul(x[0],y[0],"fixed_remove"), left, right,
                           state.forward-forward, state.reverse-reverse)
    note("RANK_INSERT_COPY",a_items=len(left),b_items=len(right))
    return next_state, {"forward_products":cp,"reverse_products":cm,
                        "forward_span":sp,"reverse_span":sm,"matched_products":1}


def witness(state, pairs, high):
    aligned_y = state.right if high else reversed_rows(state.right)
    fixed=tuple(pairs)
    remaining=tuple((x[1],y[1]) for x,y in zip(state.left,aligned_y))
    result=tuple(sorted(fixed+remaining))
    note("WITNESS_REPRESENTATION_COPY",orientation="high" if high else "low",
         fixed_pairs=len(fixed),residual_pairs=len(remaining),output_pairs=len(result))
    return result


# Generic trace instrumentation: describes actual explicit operations, not time.
_trace = ContextVar("g3_trace", default=None)
def note(kind, **fields):
    stream = _trace.get()
    if stream is not None:
        stream.append({"ordinal":len(stream)+1,"kind":kind,**fields})

def mul(a,b,role):
    a,b=exact(a),exact(b)
    note("PRODUCT",role=role,operand_bits=(a.numerator.bit_length(),
         a.denominator.bit_length(),b.numerator.bit_length(),b.denominator.bit_length()))
    return a*b

@contextmanager
def phase(name):
    note("ENTER",stage=name)
    try:
        yield
    except Exception as exc:
        note("FAIL",stage=name,exception=type(exc).__name__,code=getattr(exc,"code",None))
        raise
    else:
        note("EXIT",stage=name)

def canonical_hash(doc):
    b=dumps(doc,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode("ascii")
    note("HASH",bytes=len(b),canonicalizations=1)
    return sha256(b).hexdigest()

PROFILE="population_covariance_gt_zero/v1"
UNITS=frozenset(("mm","cm","m","ms","s","g","kg"))
MODES=frozenset(("SIGN_WITH_WITNESS","EXACT_CURRENT_MAP"))
SIGNS=frozenset(("YES","NO","UNKNOWN","UNAVAILABLE"))
HEX=re.compile(r"[0-9a-f]{64}\Z")
class EvidenceError(ValueError):
    def __init__(self,code):
        super().__init__(code)
        self.code=code
class ProofError(ValueError):
    def __init__(self,code):
        super().__init__(code)
        self.code=code
class CacheFault(RuntimeError):
    pass

def ok(test,code,cls=EvidenceError):
    if not test:
        raise cls(code)
def ident(x):
    return type(x) is str and 1<=len(x)<=128 and all(33<=ord(c)<=126 for c in x)
def digest_text(x):
    return type(x) is str and HEX.fullmatch(x) is not None

@dataclass(frozen=True)
class Row:
    id:str
    value:Fraction
    def doc(self):return [self.id,str(self.value)]

@dataclass(frozen=True)
class Anchor:
    source:str
    file:str
    revision:int
    digest:str
    column:int
    unit:str
    rows:tuple
    def doc(self):
        return [self.source,self.file,self.revision,self.digest,self.column,self.unit,
                [r.doc() for r in self.rows]]

@dataclass(frozen=True)
class Scope:
    project:str
    x:Anchor
    y:Anchor
    cohort:str|None
    profile:str=PROFILE
    def doc(self):return [self.project,self.x.doc(),self.y.doc(),self.cohort,self.profile]
    @property
    def digest(self):return canonical_hash(self.doc())

@dataclass(frozen=True)
class Edge:
    id:str
    scope:str
    x:str
    y:str
    def doc(self):return [self.id,self.scope,self.x,self.y]

@dataclass(frozen=True)
class Event:
    id:str
    action:str
    edge:Edge|None=None
    scope:Scope|None=None
    def doc(self):
        return [self.id,self.action,None if self.edge is None else self.edge.doc(),
                None if self.scope is None else self.scope.doc()]
    @property
    def digest(self):return canonical_hash(self.doc())

@dataclass(frozen=True)
class State:
    scope:Scope
    seq:int=0
    active:tuple=()
    retired:tuple=()
    events:tuple=()
    issued_cohorts:tuple=()
    issued_files:tuple=()
    def doc(self):
        return [self.scope.doc(),self.seq,[e.doc() for e in self.active],
                list(self.retired),list(self.events),list(self.issued_cohorts),list(self.issued_files)]
    @property
    def digest(self):return canonical_hash(self.doc())

@dataclass(frozen=True)
class Proof:
    scope:str
    support:tuple
    interval:tuple
    lower:tuple
    upper:tuple
    decision:str
    def doc(self):
        return [self.scope,[e.doc() for e in self.support],
                [str(q) for q in self.interval],self.lower,self.upper,self.decision]
    @property
    def digest(self):return canonical_hash(self.doc())

def validate_anchor(a):
    ok(type(a) is Anchor,"ANCHOR_TYPE")
    ok(ident(a.source) and ident(a.file) and digest_text(a.digest),"ANCHOR_IDENTITY")
    ok(type(a.revision) is int and a.revision>=1 and type(a.column) is int and 1<=a.column<=64,"ANCHOR_VERSION_COLUMN")
    ok(type(a.unit) is str and len(a.unit)<=7,"ANCHOR_UNIT")
    ok(type(a.rows) is tuple and len(a.rows)<=256,"ANCHOR_ROWS_LIMIT")
    note("ANCHOR_CHECK",rows=len(a.rows))
    for r in a.rows:
        ok(type(r) is Row and ident(r.id) and type(r.value) is Fraction
           and r.value.numerator.bit_length()<=432 and r.value.denominator.bit_length()<=432,"ROW_ID_OR_VALUE")
    ok(len({r.id for r in a.rows})==len(a.rows),"ROW_DUPLICATE")

def validate_scope(s):
    ok(type(s) is Scope,"SCOPE_TYPE")
    ok(ident(s.project),"SCOPE_IDENTITY")
    validate_anchor(s.x);validate_anchor(s.y)
    ok(s.x.source!=s.y.source and s.x.file!=s.y.file,"SCOPE_IDENTITY")
    ok(s.profile==PROFILE,"PROFILE_UNSUPPORTED")
    ok(s.cohort is None or ident(s.cohort),"COHORT_IDENTITY")
    if s.cohort is None:return "COHORT_UNAVAILABLE"
    if not s.x.rows or len(s.x.rows)!=len(s.y.rows):return "COHORT_SHAPE_UNAVAILABLE"
    if s.x.unit!=s.y.unit or s.x.unit not in UNITS:return "UNIT_UNAVAILABLE"
    return None

def edge_shape(e):
    return type(e) is Edge and ident(e.id) and digest_text(e.scope) and ident(e.x) and ident(e.y)
def sorted_ids(xs):
    return type(xs) is tuple and all(ident(x) for x in xs) and tuple(sorted(set(xs)))==xs
def rows(s):
    return ({r.id:r.value for r in s.x.rows},{r.id:r.value for r in s.y.rows})
def pairs(edges):
    return tuple((e.x,e.y) for e in edges)

def validate_state(st):
    ok(type(st) is State,"STATE_TYPE")
    unavailable=validate_scope(st.scope)
    ok(type(st.seq) is int and st.seq>=0,"STATE_SEQUENCE")
    ok(type(st.events) is tuple and all(type(e) is tuple and len(e)==2 and ident(e[0])
        and digest_text(e[1]) for e in st.events),"EVENT_HISTORY")
    ok(st.seq==len(st.events),"STATE_SEQUENCE")
    ok(len({e[0] for e in st.events})==len(st.events),"EVENT_HISTORY_DUPLICATE")
    ok(all(type(c) is tuple for c in (st.active,st.retired,st.issued_cohorts,st.issued_files)),"STATE_COLLECTION")
    ok(sorted_ids(st.issued_cohorts),"COHORT_HISTORY")
    ok(sorted_ids(st.issued_files),"FILE_HISTORY")
    ok(st.scope.x.file in st.issued_files and st.scope.y.file in st.issued_files
        and (st.scope.cohort is None or st.scope.cohort in st.issued_cohorts),"SCOPE_HISTORY")
    ok(sorted_ids(st.retired),"RETIRED_IDENTITY")
    ok(all(type(e) is Edge for e in st.active),"EDGE_TYPE")
    ok(all(edge_shape(e) for e in st.active),"EDGE_IDENTITY")
    ids=tuple(e.id for e in st.active)
    ok(ids==tuple(sorted(ids)),"ACTIVE_ORDER")
    ok(len(set(ids))==len(ids) and not set(ids).intersection(st.retired),"EDGE_IDENTITY")
    ok(unavailable is None or not st.active,"UNAVAILABLE_ACTIVE_EDGES")
    scope=st.scope.digest
    ok(all(e.scope==scope for e in st.active),"EDGE_SCOPE")
    rx,ry=rows(st.scope)
    ok(all(e.x in rx and e.y in ry for e in st.active),"EDGE_ROW_UNKNOWN")
    ok(len({e.x for e in st.active})==len(st.active)
       and len({e.y for e in st.active})==len(st.active),"EDGE_CONTRADICTION")
    note("AUTHORITY_COLLECTIONS",active=len(st.active),retired=len(st.retired),
         events=len(st.events),issued_files=len(st.issued_files),
         issued_cohorts=len(st.issued_cohorts),rows=len(rx)+len(ry))
    return unavailable

def start(scope):
    validate_scope(scope)
    return State(scope,issued_cohorts=() if scope.cohort is None else (scope.cohort,),
                 issued_files=tuple(sorted((scope.x.file,scope.y.file))))

def advance(st,event,expected):
    unavailable=validate_state(st)
    ok(expected==st.digest,"STALE_SNAPSHOT")
    ok(type(event) is Event and ident(event.id),"EVENT_IDENTITY")
    if event.action in ("add","withdraw"):
        ok(event.edge is not None and event.scope is None,"EVENT_SHAPE")
        ok(edge_shape(event.edge),"EDGE_DOCUMENT")
    elif event.action=="replace_scope":
        ok(event.scope is not None and event.edge is None,"EVENT_SHAPE")
        validate_scope(event.scope)
    else:
        raise EvidenceError("EVENT_ACTION")
    eid=event.digest
    old_events=dict(st.events)
    if event.id in old_events:
        raise EvidenceError("EVENT_ALREADY_RECORDED" if old_events[event.id]==eid else "EVENT_ID_CONFLICT")
    active=dict((e.id,e) for e in st.active)
    retired=set(st.retired)
    cohorts=set(st.issued_cohorts)
    files=set(st.issued_files)
    scope=st.scope
    if event.action=="add":
        ok(unavailable is None,unavailable or "COHORT_UNAVAILABLE")
        e=event.edge
        ok(e.scope==scope.digest,"STALE_EDGE_SCOPE")
        ok(e.id not in active and e.id not in retired,"EDGE_ID_REUSED")
        rx,ry=rows(scope)
        ok(e.x in rx and e.y in ry,"EDGE_ROW_UNKNOWN")
        ok(all(v.x!=e.x and v.y!=e.y for v in active.values()),"EDGE_CONTRADICTION")
        active[e.id]=e
    elif event.action=="withdraw":
        e=event.edge
        ok(e.scope==scope.digest,"STALE_EDGE_SCOPE")
        ok(e.id in active,"EDGE_NOT_LIVE")
        ok(active[e.id]==e,"EDGE_DOCUMENT_MISMATCH")
        del active[e.id]
        retired.add(e.id)
    else:
        s=event.scope
        ok(s.project==scope.project and s.profile==scope.profile and
           s.x.source==scope.x.source and s.y.source==scope.y.source,"SCOPE_IDENTITY_CHANGE")
        ok(s!=scope,"NO_SCOPE_CHANGE")
        for old,new in ((scope.x,s.x),(scope.y,s.y)):
            if new!=old:
                ok(new.revision>old.revision and new.file not in files,"SOURCE_REVISION_NOT_FRESH")
        ok(s.cohort is None or s.cohort not in cohorts,"COHORT_NOT_FRESH")
        retired.update(active)
        active.clear()
        files.update((s.x.file,s.y.file))
        if s.cohort is not None:cohorts.add(s.cohort)
        scope=s
    next_state=State(scope,st.seq+1,tuple(sorted(active.values(),key=lambda e:e.id)),
                     tuple(sorted(retired)),st.events+((event.id,eid),),
                     tuple(sorted(cohorts)),tuple(sorted(files)))
    note("STATE_COPY",active=len(active),retired=len(retired),events=len(next_state.events),
         issued_files=len(files),issued_cohorts=len(cohorts))
    return next_state

def witness_shape(w):
    return type(w) is tuple and all(type(p) is tuple and len(p)==2 and ident(p[0]) and ident(p[1]) for p in w)
def check_proof(st,p):
    unavailable=validate_state(st)
    ok(type(p) is Proof and digest_text(p.scope),"PROOF_SHAPE",ProofError)
    ok(type(p.support) is tuple and all(edge_shape(e) for e in p.support),"SUPPORT_SHAPE",ProofError)
    ids=tuple(e.id for e in p.support)
    ok(ids==tuple(sorted(ids)) and len(set(ids))==len(ids),"SUPPORT_IDENTITY",ProofError)
    ok(type(p.interval) is tuple and len(p.interval)==2 and all(type(q) is Fraction for q in p.interval)
        and p.interval[0]<=p.interval[1],"PROOF_INTERVAL",ProofError)
    ok(p.decision in ("YES","NO","UNKNOWN"),"PROOF_DECISION",ProofError)
    ok(witness_shape(p.lower) and witness_shape(p.upper),"WITNESS_SHAPE",ProofError)
    ok(unavailable is None and p.scope==st.scope.digest,"PROOF_SCOPE",ProofError)
    active={e.id:e for e in st.active}
    note("SUPPORT_CHECK",support=len(p.support),active=len(active))
    ok(all(e.id in active and active[e.id]==e for e in p.support),"SUPPORT_NOT_LIVE",ProofError)
    rx,ry=rows(st.scope)
    sp=pairs(p.support)
    exact_state=rebuild_rank(rx,ry,sp)
    bounds=exact_state.interval
    ok(bounds==p.interval,"PROOF_BOUND",ProofError)
    lo,hi=bounds
    status="YES" if lo>0 else "NO" if hi<=0 else "UNKNOWN"
    ok(status==p.decision,"PROOF_DECISION",ProofError)
    for w,end in ((p.lower,p.interval[0]),(p.upper,p.interval[1])):
        note("WITNESS_CHECK",pairs=len(w))
        ok(len(w)==len(rx) and {a for a,b in w}==set(rx) and {b for a,b in w}==set(ry),
            "WITNESS_BIJECTION",ProofError)
        ok(set(sp).issubset(w),"WITNESS_NOT_COMPATIBLE",ProofError)
        n=len(rx)
        mx=exact_state.sum_x/n;my=exact_state.sum_y/n
        actual=sum((mul(rx[a]-mx,ry[b]-my,"witness_check") for a,b in w),Fraction(0))/n
        ok(actual==end,"WITNESS_ENDPOINT",ProofError)
    return p.digest

def assess(sign_status,expected_positive):
    ok(type(expected_positive) is bool,"CLAIM_ASSERTION_TYPE")
    ok(type(sign_status) is str and sign_status in SIGNS,"SIGN_STATUS")
    if sign_status in ("UNKNOWN","UNAVAILABLE"):return "UNAVAILABLE"
    return "CONFIRMED" if (sign_status=="YES")==expected_positive else "CONFLICT"

# This generic persistent dependency index is not a specialized proof
# representation. The authority gate independently checks exact live docs.
@dataclass(frozen=True)
class Registry:
    proofs:dict
    reverse:dict
    invalid:dict
    eligible:frozenset
    supports:dict
    @staticmethod
    def blank():return Registry({}, {}, {}, frozenset(), {})
    def register(self,p):
        key=p.digest
        if key in self.proofs:
            if self.proofs[key]!=p:raise CacheFault("proof digest collision")
            return self
        proofs=dict(self.proofs);proofs[key]=p
        reverse=dict(self.reverse)
        invalid=dict(self.invalid);invalid[key]=frozenset()
        eligible=set(self.eligible)
        if p.decision!="UNKNOWN":eligible.add(key)
        supports=dict(self.supports)
        support_key=tuple(e.id for e in p.support)
        supports[support_key]=supports.get(support_key,frozenset())|{key}
        for e in p.support:
            old=reverse.get(e.id,frozenset())
            note("REVERSE_INDEX_INSERT",old_size=len(old))
            reverse[e.id]=old|{key}
        note("REGISTRY_COPY",proofs=len(proofs),reverse=len(reverse),invalid=len(invalid),eligible=len(eligible),supports=len(supports))
        return Registry(proofs,reverse,invalid,frozenset(eligible),supports)
    def retire(self,edge_id):
        invalid=dict(self.invalid)
        eligible=set(self.eligible)
        for key in sorted(self.reverse.get(edge_id,())):
            note("RETIRE_VISIT",node=key)
            previous=invalid[key]
            if edge_id in previous:raise CacheFault("dependency already retired")
            if not previous:eligible.discard(key)
            invalid[key]=previous|{edge_id}
        note("REGISTRY_RETIRE_COPY",invalid=len(invalid),eligible=len(eligible))
        return Registry(self.proofs,self.reverse,invalid,frozenset(eligible),self.supports)
    def check(self,st):
        if type(self.proofs) is not dict or type(self.reverse) is not dict or type(self.invalid) is not dict or type(self.eligible) is not frozenset or type(self.supports) is not dict:
            raise CacheFault("bad registry shape")
        scope=st.scope.digest
        active={e.id:e for e in st.active}
        retired=set(st.retired)
        reverse=defaultdict(set)
        supports=defaultdict(set)
        eligible=set()
        if set(self.invalid)!=set(self.proofs):raise CacheFault("registry node inventory")
        note("CACHE_REGISTRY_VALIDATE",proofs=len(self.proofs),reverse=len(self.reverse),
             invalid=len(self.invalid),eligible=len(self.eligible))
        for key,p in self.proofs.items():
            if type(p) is not Proof or key!=p.digest or p.scope!=scope:
                raise CacheFault("proof cache identity")
            if type(p.support) is not tuple or any(not edge_shape(e) or e.scope!=scope for e in p.support):
                raise CacheFault("proof dependency shape")
            ids=[e.id for e in p.support]
            if ids!=sorted(set(ids)):raise CacheFault("unordered or duplicate proof dependency")
            if (type(p.interval) is not tuple or len(p.interval)!=2 or any(type(q) is not Fraction for q in p.interval)
                or p.interval[0]>p.interval[1] or p.decision not in ("YES","NO","UNKNOWN")
                or not witness_shape(p.lower) or not witness_shape(p.upper)):
                raise CacheFault("malformed proof memo")
            supports[tuple(sorted(ids))].add(key)
            missing=set()
            for e in p.support:
                note("CACHE_SUPPORT_VISIT",node=key)
                reverse[e.id].add(key)
                if e.id in active:
                    if active[e.id]!=e:raise CacheFault("live document mismatch")
                elif e.id in retired:missing.add(e.id)
                else:raise CacheFault("unknown cache dependency")
            if self.invalid[key]!=frozenset(missing):raise CacheFault("missing dependency mismatch")
            if not missing and p.decision in ("YES","NO"):eligible.add(key)
        if self.reverse!={k:frozenset(v) for k,v in reverse.items()} or self.eligible!=frozenset(eligible) or self.supports!={k:frozenset(v) for k,v in supports.items()}:
            raise CacheFault("reverse index mismatch")
    def select(self,st):
        note("REGISTRY_QUERY_COPY",eligible=len(self.eligible))
        if not self.eligible:return None
        chosen=min(self.eligible,key=lambda key:(len(self.proofs[key].support),tuple(e.id for e in self.proofs[key].support),key))
        p=self.proofs[chosen]
        try:check_proof(st,p)
        except ProofError as exc:raise CacheFault("eligible proof did not validate") from exc
        return p
    def exact_match(self,st):
        ids=tuple(e.id for e in st.active)
        keys=self.supports.get(ids,frozenset())
        note("REGISTRY_QUERY_COPY",exact_support_matches=len(keys))
        if not keys:return None
        p=self.proofs[min(keys)]
        try:check_proof(st,p)
        except ProofError as exc:raise CacheFault("memo proof did not validate") from exc
        return p

def rank_doc(r):
    return [r.n,str(r.sum_x),str(r.sum_y),str(r.matched_dot),
            [[str(v),i] for v,i in r.left],[[str(v),i] for v,i in r.right],
            str(r.forward),str(r.reverse)]
def rank_fingerprint(r):
    return canonical_hash(None if r is None else rank_doc(r))

@dataclass(frozen=True)
class Cache:
    state:str
    rank:RankState|None
    registry:Registry
    rank_seal:str

def make_cache(st,rank,registry):
    return Cache(st.digest,rank,registry,rank_fingerprint(rank))
def fresh(st):
    unavailable=validate_state(st)
    rank=None
    if unavailable is None:
        rx,ry=rows(st.scope)
        rank=rebuild_rank(rx,ry,pairs(st.active))
    return make_cache(st,rank,Registry.blank())
def is_fraction_value(q):
    return (type(q) is Fraction and type(q.numerator) is int and
            type(q.denominator) is int and q.denominator>0)

def checked_rank_shape(st,r):
    # This is a kind/identity/partition check on an already validated authority,
    # not a second complete arithmetic rebuild or evidence authentication.
    if type(r) is not RankState or type(r.n) is not int or r.n<1 or r.n!=len(st.scope.x.rows):
        raise CacheFault("rank state shape")
    if not all(is_fraction_value(q) for q in
        (r.sum_x,r.sum_y,r.matched_dot,r.forward,r.reverse)):
        raise CacheFault("rank scalar shape")
    k=r.n-len(st.active)
    if type(r.left) is not tuple or type(r.right) is not tuple or len(r.left)!=k or len(r.right)!=k:
        raise CacheFault("rank residual shape")
    rx,ry=rows(st.scope)
    used_x={e.x for e in st.active};used_y={e.y for e in st.active}
    for residue,source,used in ((r.left,rx,used_x),(r.right,ry,used_y)):
        seen=set();previous=None
        for rec in residue:
            if type(rec) is not tuple or len(rec)!=2 or not is_fraction_value(rec[0]) or not ident(rec[1]):
                raise CacheFault("rank residual row shape")
            value,row_id=rec
            if row_id in seen or row_id in used or row_id not in source or source[row_id]!=value:
                raise CacheFault("rank residual row identity")
            if previous is not None and not previous<rec:
                raise CacheFault("rank residual order")
            seen.add(row_id);previous=rec
        if seen!=set(source).difference(used):
            raise CacheFault("rank residual partition")
    note("CACHE_RANK_VALIDATE",n=r.n,active=len(st.active),a_items=k,b_items=k)

def checked_cache(st,c,unavailable):
    try:
        if type(c) is not Cache or not digest_text(c.state) or c.state!=st.digest:
            raise CacheFault("cache state mismatch")
        if unavailable is not None:
            if c.rank is not None or c.registry!=Registry.blank():
                raise CacheFault("unavailable cache shape")
        else:
            checked_rank_shape(st,c.rank)
        if not digest_text(c.rank_seal) or c.rank_seal!=rank_fingerprint(c.rank):
            raise CacheFault("rank checksum mismatch")
        if type(c.registry) is not Registry:
            raise CacheFault("registry type")
        c.registry.check(st)
        return c
    except (CacheFault,EvidenceError):raise
    except (AttributeError,TypeError,ValueError,KeyError,IndexError) as exc:
        raise CacheFault("malformed cache") from exc

def fallback(st):
    note("CACHE_FALLBACK",policy="drop_transient_registry_rebuild_current")
    return fresh(st)

def make_proof(st,edges,arithmetic=None):
    rx,ry=rows(st.scope)
    support=tuple(sorted(edges,key=lambda e:e.id))
    sp=pairs(support)
    r=arithmetic if arithmetic is not None else rebuild_rank(rx,ry,sp)
    low=witness(r,sp,False)
    high=witness(r,sp,True)
    note("WITNESS_CONSTRUCTION",pairs=len(low)+len(high))
    bounds=r.interval
    lo,hi=bounds
    sign="YES" if lo>0 else "NO" if hi<=0 else "UNKNOWN"
    p=Proof(st.scope.digest,support,bounds,low,high,sign)
    check_proof(st,p)
    return p

def full_map_proof(st,cache,allow_cache_fault):
    p=cache.registry.exact_match(st)
    if p is not None:
        if p.interval!=cache.rank.interval or p.support!=st.active:
            raise CacheFault("exact memo does not match current validated map")
        return p,cache
    try:
        p=make_proof(st,st.active,cache.rank)
    except ProofError as exc:
        if not allow_cache_fault:raise
        raise CacheFault("cached full-map proof did not validate") from exc
    return p,make_cache(st,cache.rank,cache.registry.register(p))

def traced(operation):
    events=[]
    token=_trace.set(events)
    try:
        answer,cache,work=operation()
        return answer,cache,{**work,"algorithm_events":tuple(events)}
    except Exception as exc:
        try:exc.rcd_events=tuple(events)
        except AttributeError:pass
        raise
    finally:
        _trace.reset(token)

def update(st,c,event,expected):
    def perform():
        with phase("authority"):
            nxt=advance(st,event,expected)
            unavailable=validate_scope(st.scope)
        work={"aligned_products":0,"reverse_products":0,"fixed_products":0,"cache_fallback":0}
        with phase("cache"):
            try:
                cache=checked_cache(st,c,unavailable)
            except CacheFault:
                cache=fallback(st)
                work.update(cache_fallback=1,scope_rebuild=1)
        with phase("accepted_transition"):
            if event.action=="replace_scope":
                out=fresh(nxt)
                work["scope_rebuild"]=1
            else:
                e=event.edge
                rx,ry=rows(st.scope)
                x,y=(rx[e.x],e.x),(ry[e.y],e.y)
                if event.action=="add":
                    rank,stats=generic_pair_add(cache.rank,x,y)
                    singleton=make_proof(nxt,(e,))
                    registry=cache.registry.register(singleton)
                else:
                    rank,stats=generic_pair_remove(cache.rank,x,y)
                    registry=cache.registry.retire(e.id)
                work.update(aligned_products=stats["forward_products"],
                            reverse_products=stats["reverse_products"],fixed_products=stats["matched_products"])
                out=make_cache(nxt,rank,registry)
        return nxt,out,work
    return traced(perform)

def evaluate(st,c,mode):
    def perform():
        with phase("authority"):
            unavailable=validate_state(st)
            ok(type(mode) is str and mode in MODES,"MODE_UNSUPPORTED")
        work={"cache_fallback":0}
        with phase("cache"):
            try:
                cache=checked_cache(st,c,unavailable)
            except CacheFault:
                cache=fallback(st)
                work.update(cache_fallback=1,scope_rebuild=1)
        def report(status,reason,exact_bounds=None,proof=None):
            return {"mode":mode,"scope":st.scope.digest,"status":status,"reason":reason,
                    "exact_bounds":exact_bounds,"proof":proof}
        if unavailable is not None:return report("UNAVAILABLE",unavailable),cache,work
        with phase("proof_service"):
            def obtain(current):
                if mode=="EXACT_CURRENT_MAP":
                    return full_map_proof(st,current,not bool(work["cache_fallback"]))
                p=current.registry.select(st)
                return (p,current) if p is not None else full_map_proof(st,current,not bool(work["cache_fallback"]))
            try:
                p,cache=obtain(cache)
            except CacheFault:
                if work["cache_fallback"]:raise
                cache=fallback(st)
                work.update(cache_fallback=1,scope_rebuild=1)
                p,cache=obtain(cache)
            if mode=="EXACT_CURRENT_MAP":
                return report(p.decision,"EXACT_CURRENT_MAP",p.interval,p),cache,work
            if p.decision=="UNKNOWN":
                return report("UNKNOWN","RELATION_INDETERMINATE"),cache,work
            return report(p.decision,"SIGN_IDENTIFIED",None,p),cache,work
    return traced(perform)
