import dataclasses as dc
import hashlib,importlib.util,json,sys
from fractions import Fraction
from pathlib import Path

PUBLIC='E5.1-PURE-PUBLIC/2'
ORDER=(('A',14),('B',4),('C',4),('D',2))
EXACT='EXACT_CURRENT_MAP'
SIGN='SIGN_WITH_WITNESS'
def need(ok,reason):
    if not ok:raise RuntimeError(reason)
def enc(x):return json.dumps(x,sort_keys=True,ensure_ascii=True,separators=(',',':'),allow_nan=False).encode('ascii')
def sha(b):return hashlib.sha256(b).hexdigest()
def load(b):
    x=json.loads(b);need(enc(x)+b'\n'==b,'canonical LF JSON');return x
def dto(x):
    if type(x) is Fraction:return str(x)
    if x is None or type(x) in (str,int,bool):return x
    if type(x) in (list,tuple):return [dto(v) for v in x]
    if type(x) is dict:
        need(all(type(k) is str for k in x),'DTO keys');return {k:dto(v) for k,v in x.items()}
    if dc.is_dataclass(x) and not isinstance(x,type):return {f.name:dto(getattr(x,f.name)) for f in dc.fields(x)}
    raise RuntimeError('unsupported synthetic DTO')
def emit(x):sys.stdout.buffer.write(enc(dto(x))+b'\n');sys.stdout.buffer.flush()
def mod(name,p):
    spec=importlib.util.spec_from_file_location(name,p)
    need(spec is not None and spec.loader is not None,'module spec')
    m=importlib.util.module_from_spec(spec);sys.modules[name]=m;spec.loader.exec_module(m);return m
def anchor(m,a):
    source,file,rev,digest,column,unit,rows=a
    return m.Anchor(source,file,rev,digest,column,unit,tuple(m.Row(k,Fraction(v)) for k,v in rows))
def scope(m,s):
    project,x,y,cohort,profile=s
    return m.Scope(project,anchor(m,x),anchor(m,y),cohort,profile)
def edge(m,e,st=None):
    id,s,x,y=e
    if s=='CURRENT_SCOPE':need(st is not None,'literal proof scope');s=st.scope.digest
    return m.Edge(id,s,x,y)
def event(m,e,st):
    id,act,ed,sc=e
    return m.Event(id,act,None if ed is None else edge(m,ed,st),None if sc is None else scope(m,sc))
def proof(m,p):
    s,sup,interval,low,high,decision=p
    need(s!='CURRENT_SCOPE','explicit proof scope')
    return m.Proof(s,tuple(edge(m,e) for e in sup),tuple(Fraction(v) for v in interval),tuple(tuple(v) for v in low),tuple(tuple(v) for v in high),decision)
def strec(st,malformed=False):
    row={'doc':dto(st)}
    try:row['digest']=st.digest
    except Exception as e:
        if not malformed:raise
        row['digest']=None
        row['digest_error']={'type':type(e).__name__,'message':str(e)}
    return row
def prec(p):return None if p is None else {'doc':dto(p),'digest':p.digest}
def err(e):return {'type':type(e).__name__,'code':getattr(e,'code',None),'message':str(e),'algorithm_events':dto(getattr(e,'rcd_events',()))}
def pins(root,lock):
    need(set(lock)=={'version','arm','files'} and lock['version']=='E5.1-PURE-SUBJECT/1' and lock['arm'] in ('C','G3'),'subject lock')
    files=lock['files'];need(set(files)=={'driver.py','subject.py','adapter.py','public.json'},'exact files')
    need(set(p.name for p in root.iterdir())==set(files)|{'subject_lock.json','home','tmp'},'root inventory')
    for name in ('home','tmp'):
        p=root/name;need(p.is_dir() and not p.is_symlink() and not list(p.iterdir()),'empty local dir')
    out={}
    for name,v in files.items():
        p=root/name;need(p.is_file() and not p.is_symlink() and set(v)=={'bytes','sha256'},'regular pin')
        b=p.read_bytes();need(len(b)==v['bytes'] and sha(b)==v['sha256'],'file hash');out[name]=b
    return out

def invoke(m,ad,group,call,op,st,c,args,main,guard,malformed=False):
    pre=strec(st,malformed);cb=dto(ad.cache_snapshot(c))
    emit({'kind':'request','group':group,'call':call,'op':op,'args':dto(args),'state':pre,'cache':cb})
    def custody():
        post=strec(st,malformed);ca=dto(ad.cache_snapshot(c))
        if enc(dto(pre))!=enc(dto(post)) or enc(cb)!=enc(ca):
            emit({'kind':'custody_failure','group':group,'call':call,'state_before':pre,'state_after':post,'cache_before':cb,'cache_after':ca})
            raise RuntimeError('call input mutated')
        guard()
        return post,ca
    nxt=st;nc=c;work=None;value=None
    try:
        if op=='update':
            ev,expected=args
            nxt,nc,work=m.update(st,c,ev,expected)
            value={'event_digest':ev.digest,'next':strec(nxt)}
        elif op=='evaluate':
            value,nc,work=m.evaluate(st,c,args[0])
            need(type(value) is dict and set(value)=={'mode','scope','status','reason','exact_bounds','proof'},'response shape')
        elif op=='check_proof':value=m.check_proof(st,args[0])
        elif op=='assess':value=m.assess(*args)
        else:raise RuntimeError('operation unsupported')
        observed={**value,'proof':prec(value['proof'])} if op=='evaluate' else value
    except (m.EvidenceError,m.ProofError) as e:
        # First preserve actual refusal/error and ordered prefix. Custody reads
        # follow, so they cannot replace this record if a malformed DTO fails.
        emit({'kind':'response','group':group,'call':call,'op':op,'status':'refused','error':err(e)})
        post,ca=custody()
        emit({'kind':'custody','group':group,'call':call,'state':post,'cache':ca,'unchanged':True})
        if main:raise
        return st,c,None
    except Exception as e:
        emit({'kind':'response','group':group,'call':call,'op':op,'status':'unexpected_error','error':err(e),'work':work})
        try:
            post,ca=custody()
            emit({'kind':'custody_after_error','group':group,'call':call,'state':post,'cache':ca,'unchanged':True})
        except Exception as fault:
            emit({'kind':'custody_error','group':group,'call':call,'error':err(fault)})
        raise
    # Record return before custody checks; failed custody never erases return.
    emit({'kind':'response','group':group,'call':call,'op':op,'status':'returned','value':observed,'work':work})
    emit({'kind':'returned_state','group':group,'call':call,'state':strec(nxt,malformed),'cache':ad.cache_snapshot(nc)})
    post,ca=custody()
    emit({'kind':'custody','group':group,'call':call,'state':post,'cache':ca,'unchanged':True})
    return nxt,nc,value

def save(ad,h,key,st,c):
    need(key not in h,'duplicate snapshot')
    h[key]=(st,c,enc(dto(strec(st))),enc(dto(ad.cache_snapshot(c))))
def unchanged(ad,h):
    for key,(st,c,sb,cb) in h.items():
        actual_state=enc(dto(strec(st)));actual_cache=enc(dto(ad.cache_snapshot(c)))
        if actual_state!=sb or actual_cache!=cb:
            emit({'kind':'custody_failure','saved':key,'state_before':json.loads(sb),'cache_before':json.loads(cb),'state_after':json.loads(actual_state),'cache_after':json.loads(actual_cache)})
            raise RuntimeError('saved snapshot changed')

def state_queries(m,ad,key,st,c,guard):
    st,c,e=invoke(m,ad,'main',key+'-exact','evaluate',st,c,(EXACT,),True,guard)
    if e['proof'] is not None:invoke(m,ad,'main',key+'-exact-proof','check_proof',st,c,(e['proof'],),True,guard)
    st,c,s=invoke(m,ad,'main',key+'-sign','evaluate',st,c,(SIGN,),True,guard)
    if s['proof'] is not None:invoke(m,ad,'main',key+'-sign-proof','check_proof',st,c,(s['proof'],),True,guard)
    invoke(m,ad,'main',key+'-assess-true','assess',st,c,(e['status'],True),True,guard)
    invoke(m,ad,'main',key+'-assess-false','assess',st,c,(e['status'],False),True,guard)
    return st,c

def validate_public(p):
    need(set(p)=={'version','families','proof_inputs'} and p['version']==PUBLIC,'public version')
    need(type(p['families']) is list and len(p['families'])==4 and set(p['proof_inputs'])=={'D04','D07a','D07b'},'public inventory')
    for b,(name,count) in zip(p['families'],ORDER,strict=True):
        need(set(b)=={'id','scope','events'} and b['id']==name and len(b['events'])==count,'family schedule')
        need([e[0] for e in b['events']]==[f'{name}{i:02}' for i in range(1,count+1)],'event IDs')

def run(m,ad,p):
    h={}
    guard=lambda:unchanged(ad,h)
    for family in p['families']:
        name=family['id'];key=name+'00'
        emit({'kind':'start_request','group':name,'call':key,'scope':family['scope']})
        sc=scope(m,family['scope']);scope_before=enc(dto(sc))
        st=None;before=None
        guard()
        try:
            st=m.start(sc)
            before=strec(st)
            emit({'kind':'start_state_before_fresh','group':name,'call':key,'state':before,'scope_input_after':dto(sc)})
            need(enc(dto(sc))==scope_before,'start mutated scope')
            guard()
            c=m.fresh(st)
            emit({'kind':'start_response','group':name,'call':key,'state':strec(st),'cache':ad.cache_snapshot(c),'scope_input_after':dto(sc)})
            need(enc(dto(strec(st)))==enc(dto(before)) and enc(dto(sc))==scope_before,'fresh mutated authority')
            guard()
        except Exception as e:
            emit({'kind':'start_error','group':name,'call':key,'error':err(e)})
            try:
                need(enc(dto(sc))==scope_before,'scope input mutated')
                if before is not None:need(enc(dto(strec(st)))==enc(dto(before)),'fresh mutated authority')
                guard()
                emit({'kind':'start_custody_after_error','group':name,'call':key,'scope_unchanged':True,'saved_unchanged':True,'started_state':strec(st) if st is not None else None})
            except Exception as fault:
                emit({'kind':'start_custody_error','group':name,'call':key,'error':err(fault)})
            raise
        st,c=state_queries(m,ad,key,st,c,guard);save(ad,h,key,st,c)
        for raw in family['events']:
            key=raw[0];ev=event(m,raw,st)
            st,c,_=invoke(m,ad,'main',key+'-update','update',st,c,(ev,st.digest),True,guard)
            st,c=state_queries(m,ad,key,st,c,guard);save(ad,h,key,st,c)
        unchanged(ad,h)
    need(len(h)==28,'main state inventory')
    diag=[]
    def call(id,key,op,args,*,cache_fault=False,authority_fault=False):
        st,c,_,_=h[key];source=strec(st)
        if cache_fault:
            before=dto(ad.cache_snapshot(c));c=ad.bad_cache_binding(c)
            emit({'kind':'mutation','call':id,'saved':key,'axis':'cache_state_binding','before':before,'after':ad.cache_snapshot(c)})
        if authority_fault:
            ed=m.Edge('A-BAD',st.scope.digest,'x1','y2')
            st=dc.replace(st,active=tuple(sorted(st.active+(ed,),key=lambda v:v.id)))
            emit({'kind':'mutation','call':id,'saved':key,'axis':'authority_duplicate_endpoint','before':source,'after':strec(st,True)})
        guard()
        invoke(m,ad,'diagnostic',id,op,st,c,args,False,guard,malformed=authority_fault)
        diag.append(id);unchanged(ad,h)
    def add_or_withdraw(id,key,action,edgeid,x,y,expectedkey=None):
        st=h[key][0];tok=h[expectedkey][0].digest if expectedkey else st.digest
        call(id,key,'update',(m.Event(id,action,m.Edge(edgeid,st.scope.digest,x,y)),tok))
    add_or_withdraw('D01','A04','add','A-BAD','x1','y2')
    add_or_withdraw('D02','A08','add','A-L','x1','y1')
    add_or_withdraw('D03','A05','withdraw','A-N','x3','y3')
    old=proof(m,p['proof_inputs']['D04'])
    call('D04a','A12','check_proof',(old,));call('D04b','A11','check_proof',(old,));call('D04c','A11','evaluate',(EXACT,))
    call('D07a','B00','check_proof',(proof(m,p['proof_inputs']['D07a']),));call('D07b','B00','check_proof',(proof(m,p['proof_inputs']['D07b']),))
    call('D08a','A02','evaluate',(EXACT,),cache_fault=True);call('D08b','A14','evaluate',(EXACT,),cache_fault=True)
    call('D09','A04','evaluate',(EXACT,),authority_fault=True)
    add_or_withdraw('D10','A03','add','A-NEW','x3','y3','A02')
    call('D11','A02','evaluate',(EXACT,))
    need(diag==['D01','D02','D03','D04a','D04b','D04c','D07a','D07b','D08a','D08b','D09','D10','D11'],'diagnostic inventory')
    emit({'kind':'inventory','main_states':len(h),'diagnostic_calls':diag,'saved_snapshots_unchanged':True})

def main():
    need(sys.flags.isolated and sys.flags.dont_write_bytecode and sys.flags.no_site and not sys.flags.optimize,'runtime flags')
    need(len(sys.argv)==2,'one lock SHA')
    root=Path(__file__).resolve().parent;lp=root/'subject_lock.json';need(lp.is_file() and not lp.is_symlink(),'lock regular')
    lb=lp.read_bytes();need(sha(lb)==sys.argv[1],'lock hash')
    lock=load(lb);material=pins(root,lock);p=load(material['public.json']);validate_public(p)
    emit({'kind':'begin','arm':lock['arm'],'lock_sha256':sha(lb),'public_sha256':sha(material['public.json'])})
    m=mod('subject',root/'subject.py');ad=mod('adapter',root/'adapter.py');run(m,ad,p)
    pins(root,lock);need(lp.read_bytes()==lb,'lock unchanged')
    emit({'kind':'complete','arm':lock['arm'],'lock_sha256':sha(lb),'public_sha256':sha(material['public.json'])})
if __name__=='__main__':main()
