"""Verid E6 common public-only subject driver; source proposal, not execution.
One selected arm per process. No expected/private oracle, timing or physical/native claim."""
import copy
import hashlib
import json
import os
import runpy
import sys
from datetime import datetime, timezone
from pathlib import Path

RAW_MAN='96fd0bb4e5da6c1c4131000acee507530d9aee977969844530d794873fcb4845'
# Historical canonical public-input identities: unchanged across metadata relocation.
ANCHOR_PIN={'bytes':20555,'sha256':'c786dc4b39f5db8cde7a1e53ad64ad3b55f327ed340bf9f3eb9db725c6e57d3f'}
DTO_PIN={'bytes':1193004,'sha256':'5602a5c67cc56cc242b55576ac4f1eb0d93e539020683501a131ee84225f7682'}
BINDING_SHA='1500538e79fc1408c3291f6a700798d77e87def34702857ddec7483be5fa6020'
HISTORICAL_RUNTIME='ffa91f4fb142089dcfe1b2b874ce8641ef1a6f55c2505b8a81ca687ed7b8e796'
HISTORICAL_VERSION='3.12.16 (main, Dec  8 2026, 22:30:23) [Clang 23.1.3 ]'
HISTORICAL_PREPARATION='ba1407db0e0bfbb4966ecfa57f802fa2a4dde1dc48665bfa0a18159dae8b6746'
HISTORICAL_DRIVER='34608584ddc1d5693d09585f4beb31c5647a95f4d9a704a5facfdf3793e3adf5'
HISTORICAL_MAIN=[{'canonical_sha256': '62f5b26b00dabe353a3d986c8b9509e4f7e7393d1098f56fd79060b6c2d95e78', 'request_id': 'HC-G00'},
 {'canonical_sha256': 'b51bfdb8f96f81dfd157a672f03dff4208c96f85f493036f58a85c4f6c91a72a', 'request_id': 'HC-G01'},
 {'canonical_sha256': 'c9feb7efaa7acc3a9142d1b63c133d7770b54d0d72924634a8eebda9df5c432e', 'request_id': 'HC-G02'},
 {'canonical_sha256': '661316ddb09bd1ec7e5b4e9fb809f12ae10b654bb8bc35f3622068b377bbe120', 'request_id': 'HC-G03'},
 {'canonical_sha256': '8432f7083710384e5f5ae7b000f45ecc0b0b6e30287bf72cacffb8fbc31a7db5', 'request_id': 'HC-G04'},
 {'canonical_sha256': '5798db7452ce73358f0bab1560ea9021be84a47f59848a43212ea96282e45d92', 'request_id': 'HC-G05'},
 {'canonical_sha256': '6391d900f27c286e64d92961e6264406e4ed5c18cdf80a3df3a69b7846859b37', 'request_id': 'HC-G06'},
 {'canonical_sha256': 'ee5f3c282e381b024a2e0b32a43c0f74da2610f4e4d2d5ec2d343b59d1da1dfd', 'request_id': 'HC-G07'},
 {'canonical_sha256': '6a23d6addff560a6f78d707a384a3a003a823ffe956ee263fa703e04a29d0bbf', 'request_id': 'HC-G08'},
 {'canonical_sha256': '7833a2b762fae720101d7b74b227276b158651c984093ebe8c07325f798db6f6', 'request_id': 'HC-G09'}]
HISTORICAL_DIAG=[{'canonical_sha256': 'a16279acfac4237625a0b2ccf745c45b56602c72d2a523f96855526d88760b5b', 'request_id': 'HC-D-AUTH'},
 {'canonical_sha256': '0e40f2b1974c52133ad509b1077ec0c56cd6f885c6b2ca88225471760d3623be', 'request_id': 'HC-D-CACHE'},
 {'canonical_sha256': '7bd0a3560af6895ae0c8762d1188a3a6d01b9edc5335f320d170ccfce0192b57', 'request_id': 'HC-D-OLD'},
 {'canonical_sha256': '89cac472ecc26f4576fa81799108e4e8d0159f8b6d39dd9b68f7cef137585f02',
  'request_id': 'HC-D-NOCOHORT'}]
HISTORICAL_DERIVED=[{'anchor_canonical_sha256': '294662f7e88a1069f9db64bf3756bf30aea66c6c62cba7606c609ee0163cd83e',
  'axis': 'X',
  'binding_canonical_sha256': '8c906953605451d639c90151fad1874b3729424a83053c1b8ab518725c6fad21',
  'closed_year_rows': 176,
  'derived_ascii_bytes': 4548,
  'derived_ascii_sha256': 'e7d25ea69245a9f0f8ed2fde7eb516defb0a8d93b3b809f63e98f98c2ee75070',
  'open_year_raw_only': 2026,
  'original_bytes': 7045,
  'original_file': 'v51-north.csv',
  'original_sha256': 'e0858baebbb98bbb853adbedb7c15b51174f542cc305f2e482f366f64ae0f91a',
  'revision': 1},
 {'anchor_canonical_sha256': '984ca441cab8fb856266e27b7324f55d53877ee1522610ed9d17c3b16691da06',
  'axis': 'Y',
  'binding_canonical_sha256': 'a2704ede0f4803dba48312ece762dc3daa7bc13b53533fd1fd1589d1415836f6',
  'closed_year_rows': 176,
  'derived_ascii_bytes': 4582,
  'derived_ascii_sha256': '1df774d45d7191bd4d343856496fe1cf9f09361bd903dc3cbff01bc42ba0a245',
  'open_year_raw_only': 2026,
  'original_bytes': 7056,
  'original_file': 'v51-south.csv',
  'original_sha256': '0dbae8c861b5c1bde5ce3d140c65ea35e31077f721ab7ab7926e9a6e04561661',
  'revision': 1},
 {'anchor_canonical_sha256': 'f655f03a6052c63852d626b3044f9c2077d0be2394533537785fd96db889cf63',
  'axis': 'X',
  'binding_canonical_sha256': '1ae0e6efa0da4e85bfcfbcfec999d339c34a56895cb83d7157ce4008df7c9dd0',
  'closed_year_rows': 176,
  'derived_ascii_bytes': 4575,
  'derived_ascii_sha256': '8aa5f549bffccdf03dd90f625f16ab27e959ff1f5eaf84e85d38dd71bbb3ec27',
  'open_year_raw_only': 2026,
  'original_bytes': 7026,
  'original_file': 'v52-north.csv',
  'original_sha256': 'c935450f9e4b060d3faefe75a39216f0e93d0a28042ba689ac970f8fe1413acc',
  'revision': 2},
 {'anchor_canonical_sha256': 'b1e36194e48ca8855f8fa9f937d5757306623b98e70dc85911f62682ac674e3b',
  'axis': 'Y',
  'binding_canonical_sha256': 'cb54ecc90c76eb8257a5ab93938e0ec56eacc909cbe1a0ec3a3a5ce149803674',
  'closed_year_rows': 176,
  'derived_ascii_bytes': 4636,
  'derived_ascii_sha256': '85dbe0408c1c73440257acf614c1c1fda8cb1e00b48597a776c839d6534ceb6a',
  'open_year_raw_only': 2026,
  'original_bytes': 7050,
  'original_file': 'v52-south.csv',
  'original_sha256': '4b1e684fda50c3a366e82c31f0a531eae86839b2ec2227ea1ed6580600287c6d',
  'revision': 2}]
PORTABLE_PREPARATION_SHA='21c86693503e9350c60c8dbc21008a22e37751a3b16bdb55880634f6b158563a'
PORTABLE_PREPARATION_BYTES=23936
BUILDER_PIN={'bytes':5842,'sha256':'bfa01a695e8a0fa9a57124237f7a833b69cd5a6c6ef38dd5677fa9b8d63f9179'}
SUBJECTS={'C':(26452,'dfef11e5cf1935710bc14f1509ac2e22d926f6e36f9785fbe6b545ad7b7e22c5'),
          'G':(27043,'a4254304ab3016fde27a89635040a04a7945cdd1d23d49a113c5f3b091f91d7e')}
PINS=(
('v51-north.csv',7045,'e0858baebbb98bbb853adbedb7c15b51174f542cc305f2e482f366f64ae0f91a'),
('v51-south.csv',7056,'0dbae8c861b5c1bde5ce3d140c65ea35e31077f721ab7ab7926e9a6e04561661'),
('v52-north.csv',7026,'c935450f9e4b060d3faefe75a39216f0e93d0a28042ba689ac970f8fe1413acc'),
('v52-south.csv',7050,'4b1e684fda50c3a366e82c31f0a531eae86839b2ec2227ea1ed6580600287c6d'))
MODE='EXACT_CURRENT_MAP_AND_SIGN/v1'
SCOPE='PUBLIC_ONLY_E6_SUBJECT_CORRECTNESS'
MAIN_IDS=['HC-G'+str(i).zfill(2) for i in range(10)]
DIAG_IDS=['HC-D-AUTH','HC-D-CACHE','HC-D-OLD','HC-D-NOCOHORT']

def need(ok,msg):
    if not ok:raise ValueError(msg)
def enc(o):
    return json.dumps(o,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode('ascii')
def line(o):return enc(o)+b'\n'
def sha(b):return hashlib.sha256(b).hexdigest()
def digest(o):return sha(enc(o))
def same(a,b):return enc(a)==enc(b)
def pin(b):return dict(bytes=len(b),sha256=sha(b))
def rb(p):
    need(p.is_absolute() and p.is_file() and not p.is_symlink() and p.resolve()==p and p.stat().st_nlink==1,'ordinary single-link file')
    return p.read_bytes()
def dir_ok(p):
    need(p.is_absolute() and p.is_dir() and p.resolve()==p and not p.is_symlink(),'ordinary directory')
def strict(raw):
    def pairs(xs):
        z={}
        for k,v in xs:need(k not in z,'duplicate key');z[k]=v
        return z
    def bad(_):raise ValueError('noninteger/nonfinite JSON')
    o=json.loads(raw.decode('ascii'),object_pairs_hook=pairs,parse_float=bad,parse_constant=bad)
    need(line(o)==raw,'canonical JSON framing')
    return o
def write_new(path,data):
    with path.open('xb') as f:f.write(data);f.flush();os.fsync(f.fileno())
    need(rb(path)==data,'exclusive readback')
def emit(f,o):
    f.write(line(o));f.flush();os.fsync(f.fileno())
def canonical_root(value):
    root=Path(value)
    need(root.is_absolute() and root.resolve()==root and root.is_dir() and not root.is_symlink(),'ordinary canonical root')
    return root

def under(base,rel):
    # This proposal deliberately uses a fixed POSIX manifest namespace, not caller-chosen paths.
    need(type(rel) is str and rel.isascii() and all(ch.isalnum() or ch in '/._-' for ch in rel),'relative path alphabet')
    pp=Path(rel)
    need(not pp.is_absolute() and pp.as_posix()==rel and bool(pp.parts) and all(x not in ('.','..') for x in pp.parts),'canonical relative path')
    q=base/pp
    need(q.is_relative_to(base) and q.resolve()==q,'no symbolic path or traversal')
    return q

def pinned(base,row,rel,expected=None):
    need(type(row) is dict and set(row)=={'path','bytes','sha256'} and row['path']==rel and
         type(row['bytes']) is int and row['bytes']>=0 and type(row['sha256']) is str and len(row['sha256'])==64,'exact relative pin')
    b=rb(under(base,rel));need(same(row,dict(path=rel,**pin(b))),'relative input pin')
    if expected is not None:need(same(pin(b),expected),'historical exact input pin')
    return b

def runtime_pin(base,row):
    need(type(row) is dict and set(row)=={'path','bytes','sha256','version','mode'} and
         row['path']=='researcher_runtime/python3.12' and row['mode'] in ('historical_exact','alternate_declared'),'runtime selection')
    exe=under(base,row['path']);need(Path(sys.executable).resolve()==exe,'selected runtime executable')
    b=rb(exe);need(same(row,dict(path=row['path'],**pin(b),version=sys.version,mode=row['mode'])),'external runtime pin')
    if row['mode']=='historical_exact':need(pin(b)=={'bytes':13363368,'sha256':HISTORICAL_RUNTIME} and sys.version==HISTORICAL_VERSION,'historical runtime binary/version')
    else:need(sys.version_info[:2]==(3,12),'alternate declared CPython 3.12')
    need(sys.implementation.name=='cpython','CPython implementation')
    return exe,b

def verify_investigator_receipt(raw,receipt,raw_rows,decode):
    # Separate new acquisition declaration. Original historical manifest bytes remain the semantic binding.
    historical=json.loads(raw.decode('utf-8'))
    doc=decode(receipt)
    need(type(doc) is dict and set(doc)=={'schema','files'} and doc['schema']=='VERID-E6-investigator-acquisition/1' and
         type(doc['files']) is list and len(doc['files'])==4,'investigator receipt schema')
    for row,orig,pinrow in zip(doc['files'],historical,raw_rows):
        need(type(row) is dict and set(row)=={'path','bytes','sha256','official_url','final_url','acquired_utc'} and
             row['path']==pinrow['path'] and row['bytes']==pinrow['bytes'] and row['sha256']==pinrow['sha256'] and
             row['official_url']==orig['url'] and row['final_url']==orig['final_url'] and
             type(row['acquired_utc']) is str and len(row['acquired_utc'])>=20,'separate investigator acquisition declaration')
        timestamp=datetime.fromisoformat(row['acquired_utc'].replace('Z','+00:00'))
        need(timestamp.tzinfo is not None and timestamp.utcoffset()==timezone.utc.utcoffset(timestamp) and 'T' in row['acquired_utc'],'declared UTC acquisition timestamp')
    # Acceptance is integrity/declared provenance, not proof of download time, authenticity or rights.

def preflight(base,arm,locksha):
    need(arm in SUBJECTS,'selected arm')
    lp=under(base,'locks/subject-'+arm+'.json');lb=rb(lp);need(sha(lb)==locksha,'external portable subject lock hash')
    lk=strict(lb)
    need(type(lk) is dict and set(lk)=={'schema','scope','arm','historical_source_sha256','driver','subject','runtime','raw_manifest','investigator_receipt','raw_files','preparation_lock','public','output_root'} and
         lk['schema']=='VERID-E6-portable-subject-lock/1' and lk['scope']==SCOPE and lk['arm']==arm and
         lk['historical_source_sha256']==HISTORICAL_DRIVER and lk['output_root']=='runs/subject-'+arm,'exact portable subject lock')
    out=under(base,lk['output_root']);dir_ok(out.parent);need(not out.exists(),'fresh arm-specific output path')
    exe,rt=runtime_pin(base,lk['runtime'])
    driver=under(base,'portable/driver.py');subject=under(base,'original/sources/subject-'+arm+'.py')
    need(Path(__file__).resolve()==driver,'selected driver')
    db=pinned(base,lk['driver'],'portable/driver.py')
    sb=pinned(base,lk['subject'],'original/sources/subject-'+arm+'.py',dict(bytes=SUBJECTS[arm][0],sha256=SUBJECTS[arm][1]))
    rm=pinned(base,lk['raw_manifest'],'original/locks/acquisition-manifest.json',dict(bytes=3686,sha256=RAW_MAN))
    receipt=pinned(base,lk['investigator_receipt'],'inputs/investigator-acquisition.json')
    expected=[dict(path='inputs/'+n,bytes=z,sha256=h) for n,z,h in PINS]
    need(same(lk['raw_files'],expected),'official four pinned files order')
    verify_investigator_receipt(rm,receipt,expected,strict)
    raws={n:pinned(base,row,row['path']) for (n,z,h),row in zip(PINS,expected)}
    prep_bytes=pinned(base,lk['preparation_lock'],'locks/preparation.json');prep=strict(prep_bytes)
    need(type(prep) is dict and set(prep)=={'schema','scope','historical_source_sha256','raw_manifest','investigator_receipt','raw_files','sources','runtime','output_root'} and
         prep['schema']=='VERID-E6-portable-preparation-lock/1' and prep['scope']=='PUBLIC_DERIVATION_ONLY_NO_SUBJECT_OR_ORACLE' and
         prep['historical_source_sha256']==HISTORICAL_PREPARATION and prep['output_root']=='runs/preparation' and
         all(same(prep[key],lk[key]) for key in ('raw_manifest','investigator_receipt','raw_files','runtime')),'same approved preparation inputs and runtime')
    need(type(prep['sources']) is dict and set(prep['sources'])=={'generator','builder'},'exact preparation source roles')
    gen=pinned(base,prep['sources']['generator'],'portable/preparation.py',dict(bytes=PORTABLE_PREPARATION_BYTES,sha256=PORTABLE_PREPARATION_SHA))
    builder=pinned(base,prep['sources']['builder'],'original/sources/request-builder.py',BUILDER_PIN)
    pu=lk['public'];need(type(pu) is dict and set(pu)=={'root','manifest','files'} and pu['root']=='runs/preparation','fresh reviewed public preparation lock')
    pub=under(base,pu['root']);dir_ok(pub)
    pm=pinned(base,pu['manifest'],'runs/preparation/public-manifest.json');pm_obj=strict(pm)
    fields={'schema','scope','source_freeze_sha256','historical_source_sha256','investigator_receipt','original_manifest_sha256','source_bindings_canonical_sha256','sources','runtime','derived','main_request_hashes','diagnostic_wrapper_hashes','planned_not_executed','files'}
    need(type(pm_obj) is dict and set(pm_obj)==fields and pm_obj['schema']=='VERID-E6-portable-preparation-manifest/1' and pm_obj['scope']==prep['scope'] and
         pm_obj['source_freeze_sha256']==sha(prep_bytes) and pm_obj['historical_source_sha256']==HISTORICAL_PREPARATION and pm_obj['original_manifest_sha256']==RAW_MAN and
         same(pm_obj['investigator_receipt'],lk['investigator_receipt']) and same(pm_obj['sources'],prep['sources']) and same(pm_obj['runtime'],lk['runtime']),'fresh reviewed portable manifest binding')
    names=['derived-anchors.json','public-dto.json','start.json']
    need({p.name for p in pub.iterdir()}==set(names)|{'public-manifest.json'} and set(pm_obj['files'])==set(names) and
         [x['path'] for x in pu['files']]==['runs/preparation/'+n for n in names],'public artifact membership/order')
    inputs={}
    for name,p in zip(names,pu['files']):
        b=pinned(base,p,'runs/preparation/'+name);need(same(pm_obj['files'][name],pin(b)),'public manifest member pin');inputs[name]=b
    need(pin(inputs['public-dto.json'])==DTO_PIN and pin(inputs['derived-anchors.json'])==ANCHOR_PIN,'historical exact canonical artifact identities')
    st=strict(inputs['start.json'])
    need(same(st,dict(schema='VERID-E6-portable-preparation-start/1',scope=prep['scope'],source_freeze_sha256=sha(prep_bytes),original_manifest_sha256=RAW_MAN,
                     investigator_receipt_sha256=sha(receipt),historical_source_sha256=HISTORICAL_PREPARATION,subject_executions=0,oracle_executions=0)),'fresh public start metadata')
    planned=dict(main_groups=10,diagnostic_groups=4,admissions_per_arm=13,evaluations_per_arm=12,calls_per_arm=25,matched_call_pairs=25,arm_level_calls_two_arms=50,optional_branch_reads=0,subject_executions=0,oracle_executions=0)
    need(same(pm_obj['planned_not_executed'],planned) and same(pm_obj['derived'],HISTORICAL_DERIVED),'exact planned inventory and historical derived records')
    doc=strict(inputs['public-dto.json']);derived=strict(inputs['derived-anchors.json'])
    need(set(doc)=={'schema','source_manifest_sha256','source_bindings','main','diagnostics','branch_reads'} and
         doc['schema']=='VERID-E6-PUBLIC/1' and doc['source_manifest_sha256']==RAW_MAN and doc['branch_reads']==[],'closed public six-key DTO')
    need([x['request_id'] for x in doc['main']]==MAIN_IDS and [x['request_id'] for x in doc['diagnostics']]==DIAG_IDS,'public request order')
    need([x['kind'] for x in doc['diagnostics']]==['AUTHORITY_APPEND','WRONG_NUMERIC_ARTIFACT_KEY_BINDING','AUTHORITY_APPEND','AUTHORITY_APPEND_AND_EVALUATE'],'public diagnostic operation schedule')
    need([x['base_request_id'] for x in doc['diagnostics']]==['HC-G01','HC-G06','HC-G09','HC-G09'],'public branch bases')
    need(sha(enc(doc['source_bindings']))==pm_obj['source_bindings_canonical_sha256']==BINDING_SHA and
         same([dict(request_id=x['request_id'],canonical_sha256=digest(x)) for x in doc['main']],HISTORICAL_MAIN) and same(pm_obj['main_request_hashes'],HISTORICAL_MAIN) and
         same([dict(request_id=x['request_id'],canonical_sha256=digest(x)) for x in doc['diagnostics']],HISTORICAL_DIAG) and same(pm_obj['diagnostic_wrapper_hashes'],HISTORICAL_DIAG),'historical canonical request and binding identity')
    need([(d['axis'],d['revision']) for d in derived]==[('X',1),('Y',1),('X',2),('Y',2)],'derived anchor inventory')
    post={'locks/preparation.json':prep_bytes,'portable/preparation.py':gen,'original/sources/request-builder.py':builder,
          'inputs/investigator-acquisition.json':receipt,'original/locks/acquisition-manifest.json':rm,'runs/preparation/public-manifest.json':pm}
    post.update({'inputs/'+n:v for n,v in raws.items()});post.update({'runs/preparation/'+n:v for n,v in inputs.items()})
    return lk,lb,out,driver,db,subject,sb,exe,rt,rm,raws,pm,inputs,doc,derived,post

def capture_json(value):
    # No repr, synthetic replacement or reflection on opaque returned objects.
    # If canonical JSON cannot hold actual content, preserve explicit failure/type.
    try:
        raw=enc(value)
        return dict(status='JSON_CAPTURED',actual_type=type(value).__name__,value=json.loads(raw))
    except Exception as e:
        info=dict(status='SERIALIZATION_IMPOSSIBLE',actual_type=type(value).__name__,error_type=type(e).__name__)
        if type(value) in (tuple,list):
            info['items']=[]
            for item in value:
                try:info['items'].append(dict(status='JSON_CAPTURED',actual_type=type(item).__name__,value=json.loads(enc(item))))
                except Exception as item_error:info['items'].append(dict(status='SERIALIZATION_IMPOSSIBLE',actual_type=type(item).__name__,error_type=type(item_error).__name__))
        return info

def capture_observation(fn):
    try:return capture_json(fn())
    except Exception as e:return dict(status='OBSERVATION_FAILED',error_type=type(e).__name__)

class Boundary:
    # Pure observation/adaptation of two public interfaces. No numeric evaluator.
    def __init__(self,arm,api,owner):
        self.arm=arm;self.api=api;self.owner=owner
    def cache_new(self):
        return self.owner.new_cache() if self.arm=='C' else {}
    def cache_clone(self,c):
        return c.clone() if self.arm=='C' else copy.deepcopy(c)
    def slots(self,c):
        return c.slots if self.arm=='C' else c
    def cache_state(self,c):
        if self.arm=='C':
            return dict(slots=c.snapshot(),validation_ledger=c.ledger_snapshot())
        return dict(slots=copy.deepcopy(c),validation_ledger=None)
    def anchors(self):
        d=self.owner._anchors if self.arm=='C' else self.owner._approved_anchors
        return [dict(axis=a,revision=v,anchor=json.loads(d[(a,v)])) for a,v in (('X',1),('Y',1),('X',2),('Y',2))]
    def handle_registry(self):
        return self.owner._issued if self.arm=='C' else self.owner._handles
    def label(self,h):
        if h is None:return None
        for i,(key,obj) in enumerate(self.handle_registry().items()):
            need(key==id(obj),'actual registry object identity')
            if obj is h:return 'H'+str(i).zfill(3)
        raise ValueError('unregistered returned handle')
    def parent(self,h):
        return self.owner._parents[id(h)] if self.arm=='C' else h.parent
    def authority_bytes(self,h):
        return h.history[-1] if self.arm=='C' else h.authority_bytes
    def handle_state(self,h):
        if h is None:return None
        chain=[];seen=set();p=h
        while p is not None:
            label=self.label(p)
            need(label not in seen,'ancestry cycle');seen.add(label)
            data=self.authority_bytes(p)
            need(type(data) is bytes,'authority canonical bytes type')
            actual_fields=None if self.arm=='C' else dict(scope_digest=p.scope_digest,authority_digest=p.authority_digest,
                request_id=p.request_id,family=p.family,sequence=p.sequence)
            chain.append(dict(handle_label=label,authority_ascii=data.decode('ascii'),authority_sha256=sha(data),
                              actual_separate_handle_fields=actual_fields))
            p=self.parent(p)
        chain.reverse()
        if self.arm=='C':
            # Capture actual independently retained canonical tuple as well as parent registry chain.
            raw_history=[dict(authority_ascii=x.decode('ascii'),authority_sha256=sha(x)) for x in h.history]
        else:
            raw_history=None
        return dict(handle_label=self.label(h),parent_handle=self.label(self.parent(h)),ancestry=chain,
                    actual_retained_history=raw_history)
    def registry_state(self):
        reg=self.handle_registry()
        handles=[self.handle_state(h) for k,h in reg.items()]
        if self.arm=='C':
            need(set(reg)==set(self.owner._parents),'C parent registry membership')
            parents=[dict(handle_label=self.label(h),parent_handle=self.label(self.owner._parents[k])) for k,h in reg.items()]
            creations=[]
            for key,items in self.owner._creations.items():
                creations.append(dict(artifact_sha256=key,origins=[dict(handle_label=self.label(h),request_id=rid,
                    canonical_artifact_ascii=b.decode('ascii'),canonical_artifact_sha256=sha(b)) for h,rid,b in items]))
            extra=dict(parent_registry=parents,creation_registry=creations,
                retained_original_pins={n:pin(b) for n,b in self.owner._raw_files.items()},evaluation_number=None)
        else:
            creations=[]
            for (ah,rid,ad),(b,ordinal) in self.owner._created.items():
                creations.append(dict(artifact_sha256=ah,request_id=rid,authority_digest=ad,canonical_artifact_ascii=b.decode('ascii'),
                    canonical_artifact_sha256=sha(b),actual_evaluation_number=ordinal))
            extra=dict(parent_registry=None,creation_registry=creations,retained_original_pins=None,
                       evaluation_number=self.owner._next_evaluation_number)
        return dict(arm=self.arm,issued_handles=handles,approved_anchors=self.anchors(),**extra)
    def capture_malformed_members(self,value):
        # Inspect only actual known public interface objects, not guesses or repr.
        items=value if type(value) in (tuple,list) else [value]
        captured=[]
        for i,item in enumerate(items):
            if any(obj is item for obj in self.handle_registry().values()):
                captured.append(dict(position=i,kind='registered_handle',actual=capture_observation(lambda item=item:self.handle_state(item))))
            elif self.arm=='C' and type(item) is self.api['Cache']:
                captured.append(dict(position=i,kind='actual_C_cache_object',actual=capture_observation(lambda item=item:self.cache_state(item))))
        return captured
    def fault_copy(self,saved,actual_g06_result,descriptor,report_failure):
        copycache=None;slot=None;phase='descriptor'
        try:
            need(same(descriptor,dict(kind='WRONG_NUMERIC_ARTIFACT_KEY_BINDING',source='own_saved_current_numeric_artifact',replacement_binding_digest='0'*64)),
                 'public descriptor shape')
            phase='actual G06 key'
            key=actual_g06_result.get('numerical_key')
            need(type(key) is dict and set(key)=={'doc','sha256'} and digest(key['doc'])==key['sha256'],'actual G06 key identity')
            slot=key['sha256'];original=self.cache_state(saved)
            phase='actual saved slot'
            need(slot in original['slots'],'missing own G06 diagnostic slot')
            env=original['slots'][slot]
            need(type(env) is dict and set(env)=={'binding_key_sha256','artifact','artifact_sha256'} and
                 env['binding_key_sha256']==slot and env['artifact_sha256']==digest(env['artifact']) and
                 same(env,actual_g06_result.get('artifact')),'actual G06 current numerical artifact link')
            phase='clone'
            copycache=self.cache_clone(saved)
            need(same(self.cache_state(copycache),original),'disposable clone equality')
            phase='exact outer binding mutation'
            self.slots(copycache)[slot]['binding_key_sha256']=descriptor['replacement_binding_digest']
            altered=self.cache_state(copycache)
            expected=copy.deepcopy(original);expected['slots'][slot]['binding_key_sha256']=descriptor['replacement_binding_digest']
            need(same(altered,expected) and same(self.cache_state(saved),original),'only outer binding fault, original unchanged')
            return slot,copycache,original,altered
        except Exception as e:
            # Preserve raw available own state on a failed input preparation,
            # with no invocation/evaluation counted or repaired.
            report_failure(dict(phase=phase,error_type=type(e).__name__,error=str(e),actual_selected_slot=slot,
                actual_saved_cache=capture_observation(lambda:self.cache_state(saved)),
                actual_disposable_cache=None if copycache is None else capture_observation(lambda:self.cache_state(copycache)),
                actual_g06_result=capture_json(actual_g06_result),descriptor=capture_json(descriptor),
                registry=capture_observation(self.registry_state)))
            raise

class Study:
    def __init__(self,log,boundary):
        self.log=log;self.b=boundary
        self.saved_h={};self.saved_c={};self.saved_result={};self.protected={}
        self.started=0;self.attempted=0;self.returned=0;self.completed=0
        self.admissions=0;self.evaluations=0
    def save_state(self):
        return {k:dict(handle_sha256=digest(self.b.handle_state(h)),
                   cache_sha256=digest(self.b.cache_state(self.saved_c[k])),
                   observed_result_sha256=digest(self.saved_result[k])) for k,h in self.saved_h.items()}
    def full_saved_capture(self):
        # Each actual handle/cache/result is independently captured; if one
        # lookup fails it must not hide the other available raw components.
        keys=sorted(set(self.saved_h)|set(self.saved_c)|set(self.saved_result))
        return {k:dict(handle=capture_observation(lambda k=k:self.b.handle_state(self.saved_h[k])),
                     cache=capture_observation(lambda k=k:self.b.cache_state(self.saved_c[k])),
                     result=capture_observation(lambda k=k:self.saved_result[k])) for k in keys}
    def check_protected(self):
        try:
            now=self.save_state()
            if same(now,self.protected):return now
        except Exception as e:
            emit(self.log,dict(event='protected_state_capture_failed',error_type=type(e).__name__,
                 prior_protected_hashes=self.protected,actual_saved=self.full_saved_capture(),
                 registry=capture_observation(self.b.registry_state)))
            raise
        emit(self.log,dict(event='protected_state_mismatch',prior_protected_hashes=self.protected,
             actual_hashes=now,actual_saved=self.full_saved_capture(),registry=capture_observation(self.b.registry_state)))
        raise ValueError('protected main handle/cache/result changed')
    def failure_custody(self,i,inspect_after,other=None,kind=None):
        # Best-effort post-state capture without invoking the subject again.
        actual_other=None
        if other is not None:
            actual_other=capture_observation(lambda:self.b.handle_state(other) if kind=='admit' else self.b.cache_state(other))
        emit(self.log,dict(event='failure_custody',index=i,arguments_after=capture_observation(inspect_after),
            returned_other=actual_other,protected_hashes=capture_observation(self.save_state),
            actual_saved=self.full_saved_capture(),registry=capture_observation(self.b.registry_state)))
    def call(self,group,kind,args,fn,inspect_after):
        i=self.started
        try:
            before=self.check_protected()
            registry=self.b.registry_state()
        except Exception as e:
            emit(self.log,dict(event='precall_custody_failure',index=i,group=group,operation=kind,error_type=type(e).__name__,
                 arguments=capture_json(args),actual_saved=self.full_saved_capture(),registry=capture_observation(self.b.registry_state)))
            raise
        # A pre-call custody failure occurs BEFORE counting an invocation.
        # Only a durable call_start is a started call, not necessarily invoked.
        emit(self.log,dict(event='call_start',index=i,group=group,operation=kind,arguments=args,
             protected=before,registry=registry))
        self.started+=1
        try:
            self.attempted+=1
            if kind=='admit':self.admissions+=1
            else:self.evaluations+=1
            returned=fn()
        except Exception as e:
            emit(self.log,dict(event='call_exception',index=i,group=group,operation=kind,error_type=type(e).__name__,error=str(e)))
            self.failure_custody(i,inspect_after)
            raise
        self.returned+=1
        if type(returned) is not tuple or len(returned)!=2:
            emit(self.log,dict(event='unexpected_return_shape',index=i,group=group,operation=kind,
                 actual_return=capture_json(returned),actual_known_members=capture_observation(lambda:self.b.capture_malformed_members(returned))))
            self.failure_custody(i,inspect_after)
            raise ValueError('actual two-part service return')
        result,other=returned
        try:
            enc(result)
        except Exception:
            emit(self.log,dict(event='unexpected_result_content',index=i,group=group,operation=kind,
                 actual_result=capture_json(result),other_type=type(other).__name__))
            self.failure_custody(i,inspect_after,other,kind)
            raise
        # Actual result first; if later object/state inspection fails, retain it.
        emit(self.log,dict(event='call_return',index=i,group=group,operation=kind,result=result))
        try:
            if kind=='admit':
                extra=dict(returned_handle=self.b.handle_state(other),returned_cache=None)
            else:
                extra=dict(returned_handle=None,returned_cache=self.b.cache_state(other))
            emit(self.log,dict(event='call_custody',index=i,group=group,operation=kind,**extra,
                 arguments_after=inspect_after(),protected=self.save_state(),registry=self.b.registry_state()))
            self.check_protected()
        except Exception:
            self.failure_custody(i,inspect_after,other,kind)
            raise
        return result,other
    def admit(self,group,base,q):
        actual_q=copy.deepcopy(q);q_before=enc(actual_q)
        args=dict(prior_handle=self.b.handle_state(base),request=copy.deepcopy(actual_q))
        result,h=self.call(group,'admit',args,lambda:self.b.owner.admit_snapshot(base,actual_q),
              lambda:dict(prior_handle=self.b.handle_state(base),request=copy.deepcopy(actual_q)))
        need(enc(actual_q)==q_before,'actual public admission argument changed')
        # If inconsistent handle/result shape stop structurally, not classify truth.
        need(type(result) is dict and result.get('request_id')==q['request_id'] and
             ((result.get('status')=='ADMITTED' and h is not None) or
              (result.get('status')=='REFUSED' and h is None)),'actual admission return shape')
        self.completed+=1
        return result,h
    def eval(self,group,h,cache,rid):
        before_handle=self.b.handle_state(h)
        args=dict(handle=before_handle,cache=self.b.cache_state(cache),request_id=rid,mode=MODE)
        result,returned_cache=self.call(group,'evaluate',args,lambda:self.b.owner.evaluate_current(h,cache,rid,MODE),
              lambda:dict(handle=self.b.handle_state(h),cache=self.b.cache_state(cache),request_id=rid,mode=MODE))
        need(same(self.b.handle_state(h),before_handle),'actual evaluation handle changed')
        need(type(result) is dict and result.get('request_id')==rid,'actual evaluation return identity')
        self.completed+=1
        return result,returned_cache
    def save_main(self,rid,h,c,result):
        self.saved_h[rid]=h;self.saved_c[rid]=self.b.cache_clone(c);self.saved_result[rid]=copy.deepcopy(result)
        self.protected=self.save_state()
        emit(self.log,dict(event='saved_main',request_id=rid,actual_handle=self.b.handle_state(h),
             actual_cache=self.b.cache_state(self.saved_c[rid]),actual_result=self.saved_result[rid],protected=self.protected))
    def run(self,doc):
        prev=None;cache=self.b.cache_new()
        for rid,q in zip(MAIN_IDS,doc['main']):
            result,h=self.admit(rid,prev,q)
            # A missing actual handle prevents the next service, not a fabricated result.
            need(h is not None,'main admission returned no handle; no forced call count')
            result,c=self.eval(rid,h,self.b.cache_clone(cache),rid)
            self.save_main(rid,h,c,result)
            prev=h;cache=self.saved_c[rid]
        # All branches are disposable and isolated from saved main. Record actual
        # result whether or not semantic output matches normative expectation.
        for d in doc['diagnostics']:
            rid=d['request_id'];base=d['base_request_id'];h=self.saved_h[base];c=self.saved_c[base]
            if rid in ('HC-D-AUTH','HC-D-OLD'):
                result,diag_handle=self.admit(rid,h,d['authority_append'])
                # Protocol has a single admission here. Do not force REFUSED or eval
                # an unexpectedly admitted branch; external evaluator retains result.
            elif rid=='HC-D-CACHE':
                slot,mutated,before,after=self.b.fault_copy(c,self.saved_result[base],d['cache_fault'],
                    lambda details:emit(self.log,dict(event='diagnostic_fault_failure',request_id=rid,base=base,
                        actual_failure=details,actual_saved=self.full_saved_capture())))
                emit(self.log,dict(event='diagnostic_fault',request_id=rid,base=base,descriptor=d['cache_fault'],
                    actual_selected_slot=slot,saved_cache_before=before,disposable_cache_after=after,
                    saved_cache_after=self.b.cache_state(c),protected=self.check_protected()))
                result,returned=self.eval(rid,h,mutated,rid)
            elif rid=='HC-D-NOCOHORT':
                result,diag_handle=self.admit(rid,h,d['authority_append'])
                need(diag_handle is not None,'diagnostic admission returned no handle; no forced evaluation')
                result,returned=self.eval(rid,diag_handle,self.b.cache_clone(c),rid)
            else:raise ValueError('unexpected public diagnostic ID')
            self.check_protected()
        need(self.started==25 and self.attempted==25 and self.returned==25 and self.completed==25 and self.admissions==13 and self.evaluations==12,
             'actual completed planned call inventory')
        return dict(started_calls=self.started,subject_calls=self.attempted,returned_calls=self.returned,completed_calls=self.completed,admissions=self.admissions,evaluations=self.evaluations,
             protected=self.check_protected(),registry=self.b.registry_state())

def main():
    need(len(sys.argv)==4 and sys.flags.isolated and sys.flags.dont_write_bytecode and sys.flags.no_site,
         'isolated flags and arguments: canonical root, arm, externally frozen lock SHA')
    base=canonical_root(sys.argv[1]);arm=sys.argv[2];need(arm in SUBJECTS,'selected arm');lp=under(base,'locks/subject-'+arm+'.json')
    lk,lb,out,driver,db,subject,sb,exe,rt,rm,raws,pm,inputs,doc,derived,post=preflight(base,arm,sys.argv[3])
    arm=lk['arm'];out.mkdir(mode=0o700,exist_ok=False)
    phase='initialization';study=None
    try:
        write_new(out/'start.json',line(dict(schema='VERID-E6-portable-subject-start/1',scope=SCOPE,arm=arm,
            source_freeze_sha256=sha(lb),public_manifest_sha256=sha(pm),public_dto_sha256=DTO_PIN['sha256'],historical_driver_sha256=HISTORICAL_DRIVER,
            original_manifest_sha256=RAW_MAN,source_sha256=sha(sb),runtime_sha256=sha(rt),runtime_mode=lk['runtime']['mode'])))
        with (out/'raw.jsonl').open('xb') as log:
            api=runpy.run_path(str(subject),run_name='e6_selected_public_subject_only')
            owner=api[arm]('HC',dict(raws))
            b=Boundary(arm,api,owner)
            # Common boundary observation: both independently prepared anchors
            # must match exact approved public derived artifact. No extra subject
            # admission/evaluation or asymmetric C.validate_public_envelope invocation.
            need(same(b.anchors(),derived),'actual independently prepared anchor identity')
            emit(log,dict(event='initialized',arm=arm,registry=b.registry_state(),original_pins={n:pin(v) for n,v in raws.items()}))
            study=Study(log,b);phase='service_calls'
            total=study.run(doc)
            emit(log,dict(event='block_complete',arm=arm,**total))
        phase='postflight'
        need(rb(lp)==lb and rb(driver)==db and rb(subject)==sb and rb(exe)==rt,'post source/runtime')
        for rel,v in post.items():need(rb(under(base,rel))==v,'post public source, lock, receipt or artifact')
        raw=rb(out/'raw.jsonl')
        write_new(out/'complete.json',line(dict(schema='VERID-E6-portable-subject-complete/1',status='COMPLETED_UNADJUDICATED',arm=arm,scope=SCOPE,
            source_freeze_sha256=sha(lb),raw_pin=pin(raw),started_calls=total['started_calls'],subject_calls=total['subject_calls'],returned_calls=total['returned_calls'],completed_calls=total['completed_calls'],
            admissions=total['admissions'],evaluations=total['evaluations'],private_oracle_calls=0)))
        need({x.name for x in out.iterdir()}=={'start.json','raw.jsonl','complete.json'},'complete inventory')
        sys.stdout.buffer.write(line(dict(status='COMPLETED_UNADJUDICATED',arm=arm,started_calls=study.started,subject_calls=study.attempted,returned_calls=study.returned,
             completed_calls=study.completed,raw_sha256=sha(raw),raw_bytes=len(raw),private_oracle_calls=0)))
        return 0
    except Exception as e:
        try:write_new(out/'STOP.json',line(dict(status='STOP',phase=phase,arm=arm,error_type=type(e).__name__,
             started_calls=None if study is None else study.started,attempted_calls=None if study is None else study.attempted,
             returned_calls=None if study is None else study.returned,completed_calls=None if study is None else study.completed,
             attempted_admissions=None if study is None else study.admissions,attempted_evaluations=None if study is None else study.evaluations)))
        except Exception:pass
        sys.stderr.write('E6_SUBJECT_STOP '+phase+'\n');return 1
if __name__=='__main__':
    try:raise SystemExit(main())
    except Exception:
        sys.stderr.write('E6_SUBJECT_PREFLIGHT_STOP\n');raise SystemExit(1)
