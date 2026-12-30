"""PRIVATE prospective portable E6 preparation derivative, never run; original public semantics retained."""
import csv
import hashlib
import io
import json
import os
import re
import runpy
import sys
from datetime import datetime, timezone
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

SOURCE_MANIFEST_SHA='96fd0bb4e5da6c1c4131000acee507530d9aee977969844530d794873fcb4845'
BUILDER_SHA='bfa01a695e8a0fa9a57124237f7a833b69cd5a6c6ef38dd5677fa9b8d63f9179'
BUILDER_BYTES=5842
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
UNIT='degC_anomaly_1961_1990'
PROFILE='population_covariance_gt_zero/v1'
SCHEMA='VERID-E6-PUBLIC/1'
YEARS=tuple(range(1850,2026))
HEADER=['Time','Anomaly (deg C)','Lower confidence limit (2.5%)','Upper confidence limit (97.5%)']
DECIMAL_RE=re.compile(r'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?')
PINS=(
    ('X',1,'v51-north.csv',7045,'e0858baebbb98bbb853adbedb7c15b51174f542cc305f2e482f366f64ae0f91a','5.1.0.0','north'),
    ('Y',1,'v51-south.csv',7056,'0dbae8c861b5c1bde5ce3d140c65ea35e31077f721ab7ab7926e9a6e04561661','5.1.0.0','south'),
    ('X',2,'v52-north.csv',7026,'c935450f9e4b060d3faefe75a39216f0e93d0a28042ba689ac970f8fe1413acc','5.2.0.0','north'),
    ('Y',2,'v52-south.csv',7050,'4b1e684fda50c3a366e82c31f0a531eae86839b2ec2227ea1ed6580600287c6d','5.2.0.0','south'),
)
REF_FIELDS=('source','file','revision','sha256','original_file','original_size','original_sha256')
ANCHOR_FIELDS={'project','source','file','revision','column','unit','raw_ascii','sha256','original_file','original_size','original_sha256'}
MAIN_FIELDS={'request_id','family','sequence','parent_request_id','profile','anchors','cohort','edges'}

def need(ok,msg):
    if not ok:raise ValueError(msg)

def enc(o):
    return json.dumps(o,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode('ascii')

def framed(o):return enc(o)+b'\n'
def sha(b):return hashlib.sha256(b).hexdigest()
def pin(b):return dict(bytes=len(b),sha256=sha(b))
def same(a,b):return enc(a)==enc(b)

def ordinary_dir(p):
    need(p.is_absolute() and p.is_dir() and p.resolve()==p and not p.is_symlink(),'ordinary directory')

def rb(p):
    need(p.is_absolute() and p.is_file() and not p.is_symlink() and p.resolve()==p and p.stat().st_nlink==1,'ordinary single-link file')
    return p.read_bytes()

def exclusive(out,leaf,data):
    need(type(leaf) is str and Path(leaf).name==leaf and leaf not in ('','.','..'),'output basename')
    path=out/leaf
    with path.open('xb') as f:f.write(data);f.flush();os.fsync(f.fileno())
    need(rb(path)==data,'output readback pin')
    return pin(data)

def strict_json(raw):
    def pairs(xs):
        d={}
        for k,v in xs:
            need(k not in d,'duplicate JSON key');d[k]=v
        return d
    def bad(_):raise ValueError('noninteger/nonfinite JSON')
    o=json.loads(raw.decode('ascii'),object_pairs_hook=pairs,parse_float=bad,parse_constant=bad)
    need(framed(o)==raw,'canonical JSON framing')
    return o

def rational_lexeme(s):
    # No float, no context-dependent rounding, no confidence or open-year value parsing.
    need(type(s) is str and s.isascii() and len(s)<=64 and DECIMAL_RE.fullmatch(s) is not None,'closed-year decimal lexical')
    d=Decimal(s)
    need(d.is_finite() and type(d.as_tuple().exponent) is int and abs(d.as_tuple().exponent)<=64 and abs(d.adjusted())<=64,
         'closed-year decimal exponent/finite bound')
    q=Fraction(d)
    return str(q.numerator) if q.denominator==1 else str(q.numerator)+'/'+str(q.denominator)

def normalize(raw,p):
    axis,rev,leaf,size,digest,version,hemi=p
    need(type(raw) is bytes and len(raw)==size and sha(raw)==digest,'original file pin')
    source=raw.decode('utf-8-sig',errors='strict')
    reader=csv.reader(io.StringIO(source,newline=''),strict=True)
    rows=list(reader)
    need(len(rows)==178 and rows[0]==HEADER,'official literal header and row count')
    role='NH' if axis=='X' else 'SH'
    lines=['row,value']
    for y,row in zip(range(1850,2027),rows[1:]):
        need(len(row)==4 and row[0]==str(y),'official row framing/year')
        if y==2026:
            # Framing/year only, do not inspect numeric lexemes in this row.
            continue
        v=rational_lexeme(row[1])
        lines.append(role+'-'+str(y)+','+v)
    need(len(lines)==177,'exact 176 closed years')
    raw_ascii='\n'.join(lines)+'\n'
    a=dict(project='HC-E6',source='HC-'+role,file='HC-'+role+'-v'+('51' if rev==1 else '52'),
       revision=rev,column=2,unit=UNIT,raw_ascii=raw_ascii,sha256=sha(raw_ascii.encode('ascii')),
       original_file=leaf,original_size=size,original_sha256=digest)
    need(set(a)==ANCHOR_FIELDS,'exact Anchor schema')
    b=dict(version=version,hemisphere=hemi,raw_file=leaf,raw_size=size,raw_sha256=digest,
       original_column='Anomaly (deg C)',year_field='Time',unit=UNIT,closed_year_first=1850,closed_year_last=2025,
       derived_anchor_source=a['source'],derived_anchor_file=a['file'],derived_anchor_revision=rev,derived_raw_sha256=a['sha256'])
    return a,b

def refs_for(anchors):
    return {axis.lower()+'_'+k:anchors[axis][k] for axis in ('X','Y') for k in REF_FIELDS}

def exact_snapshot(actual,rid,seq,parent,rev,years,anchors,cohort=True):
    # Validate public input shape and ordering independently of builder, never adjudicate outcomes.
    need(type(actual) is dict and set(actual)==MAIN_FIELDS,'public SnapshotRequest fields')
    need(actual['request_id']==rid and actual['family']=='HC' and type(actual['sequence']) is int and actual['sequence']==seq and
         actual['parent_request_id']==parent and actual['profile']==PROFILE,'public snapshot identity')
    expected={axis:anchors[(axis,rev)] for axis in ('X','Y')}
    need(same(actual['anchors'],expected),'public anchors exact')
    rr=refs_for(expected)
    cid='HC-C'+('51' if rev==1 else '52')
    expected_cohort=dict(id=cid,kind='DECLARED_COMPLETE_BIJECTION',cardinality=176,**rr) if cohort else None
    need(same(actual['cohort'],expected_cohort),'public cohort identity')
    expected_edges=[dict(id=rid+'-Y'+str(y),kind='DECLARED_CERTIFIED_PAIR',cohort_id=cid,
                         x_row='NH-'+str(y),y_row='SH-'+str(y),**rr) for y in years]
    need(same(actual['edges'],expected_edges),'public ordered certified pairs')

def check_dto(dto,anchors,bindings):
    need(type(dto) is dict and set(dto)=={'schema','source_manifest_sha256','source_bindings','main','diagnostics','branch_reads'},
         'six public keys')
    need(dto['schema']==SCHEMA and dto['source_manifest_sha256']==SOURCE_MANIFEST_SHA and
         same(dto['source_bindings'],bindings) and dto['branch_reads']==[],'public envelope and bindings')
    main= dto['main']; diags=dto['diagnostics']
    need(type(main) is list and len(main)==10 and type(diags) is list and len(diags)==4,'public groups')
    ranges=(YEARS,YEARS[4:],tuple(y for y in YEARS if y%2==1),(),YEARS)
    for j,m in enumerate(main):
        rid='HC-G'+str(j).zfill(2)
        exact_snapshot(m,rid,j,None if j==0 else 'HC-G'+str(j-1).zfill(2),1 if j<5 else 2,ranges[j%5],anchors)
    # D-AUTH is intentional contradictory public request; only verify exact request and edges.
    import copy
    bad=copy.deepcopy(main[1])
    bad.update(request_id='HC-D-AUTH',sequence=2,parent_request_id='HC-G01')
    bad['edges'].insert(0,dict(id='HC-D-AUTH-E1',kind='DECLARED_CERTIFIED_PAIR',cohort_id='HC-C51',
      x_row='NH-1854',y_row='SH-1850',**refs_for(bad['anchors'])))
    need(same(diags[0],dict(request_id='HC-D-AUTH',kind='AUTHORITY_APPEND',base_request_id='HC-G01',authority_append=bad)),
         'public D-AUTH binding')
    need(same(diags[1],dict(request_id='HC-D-CACHE',kind='WRONG_NUMERIC_ARTIFACT_KEY_BINDING',base_request_id='HC-G06',
       cache_fault=dict(kind='WRONG_NUMERIC_ARTIFACT_KEY_BINDING',source='own_saved_current_numeric_artifact',replacement_binding_digest='0'*64))),
       'public D-CACHE binding')
    for i,rid,kind,rev,years,cohort in ((2,'HC-D-OLD','AUTHORITY_APPEND',1,YEARS,True),
                                          (3,'HC-D-NOCOHORT','AUTHORITY_APPEND_AND_EVALUATE',2,(),False)):
        d=diags[i]
        need(type(d) is dict and set(d)=={'request_id','kind','base_request_id','authority_append'} and
             d['request_id']==rid and d['kind']==kind and d['base_request_id']=='HC-G09','public diagnostic wrapper')
        exact_snapshot(d['authority_append'],rid,10,'HC-G09',rev,years,anchors,cohort)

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

def preflight(base,external_sha):
    lp=under(base,'locks/preparation.json');lockbytes=rb(lp)
    need(sha(lockbytes)==external_sha,'external portable preparation lock pin')
    lk=strict_json(lockbytes)
    need(type(lk) is dict and set(lk)=={'schema','scope','historical_source_sha256','raw_manifest','investigator_receipt','raw_files','sources','runtime','output_root'}
       and lk['schema']=='VERID-E6-portable-preparation-lock/1' and lk['scope']=='PUBLIC_DERIVATION_ONLY_NO_SUBJECT_OR_ORACLE'
       and lk['historical_source_sha256']==HISTORICAL_PREPARATION and lk['output_root']=='runs/preparation','exact portable lock schema and scope')
    out=under(base,lk['output_root']);ordinary_dir(out.parent)
    need(not out.exists(),'fresh disjoint scratch preparation output')
    exe,runtime=runtime_pin(base,lk['runtime'])
    need(type(lk['sources']) is dict and set(lk['sources'])=={'generator','builder'},'separate public source lock')
    source_bytes={'generator':pinned(base,lk['sources']['generator'],'portable/preparation.py'),
                  'builder':pinned(base,lk['sources']['builder'],'original/sources/request-builder.py',dict(bytes=BUILDER_BYTES,sha256=BUILDER_SHA))}
    need(Path(__file__).resolve()==under(base,'portable/preparation.py'),'selected reviewed generator path')
    manifest=pinned(base,lk['raw_manifest'],'original/locks/acquisition-manifest.json',dict(bytes=3686,sha256=SOURCE_MANIFEST_SHA))
    new_receipt=pinned(base,lk['investigator_receipt'],'inputs/investigator-acquisition.json')
    expected=[dict(path='inputs/'+leaf,bytes=size,sha256=digest) for axis,rev,leaf,size,digest,version,hemi in PINS]
    need(same(lk['raw_files'],expected),'raw pins exact order and shape')
    verify_investigator_receipt(manifest,new_receipt,expected,strict_json)
    originals={}
    for row,p in zip(expected,PINS):
        originals[(p[0],p[1])]=pinned(base,row,row['path'])
    return lk,lockbytes,out,exe,runtime,source_bytes,manifest,new_receipt,originals

def main():
    need(len(sys.argv)==3 and sys.flags.isolated and sys.flags.dont_write_bytecode and sys.flags.no_site,
         'exact isolated flags and arguments: canonical root and externally frozen lock SHA')
    base=canonical_root(sys.argv[1]);lp=under(base,'locks/preparation.json')
    lk,lb,out,exe,rt,sources,manifest,new_receipt,originals=preflight(base,sys.argv[2])
    out.mkdir(mode=0o700,exist_ok=False)
    artifacts={};phase='start'
    try:
        artifacts['start.json']=exclusive(out,'start.json',framed(dict(schema='VERID-E6-portable-preparation-start/1',
            scope=lk['scope'],source_freeze_sha256=sha(lb),original_manifest_sha256=SOURCE_MANIFEST_SHA,investigator_receipt_sha256=sha(new_receipt),
            historical_source_sha256=HISTORICAL_PREPARATION,subject_executions=0,oracle_executions=0)))
        phase='closed_year_normalization'
        anchors={};bindings=[]
        for p in PINS:
            a,b=normalize(originals[(p[0],p[1])],p);anchors[(p[0],p[1])]=a;bindings.append(b)
        # Separate public derivation artifact, not an extra DTO key or private result.
        derivation=[dict(axis=axis,revision=rev,anchor=anchors[(axis,rev)]) for axis,rev,_,_,_,_,_ in PINS]
        anchor_bytes=framed(derivation)
        need(pin(anchor_bytes)==ANCHOR_PIN,'historical exact derived anchors')
        artifacts['derived-anchors.json']=exclusive(out,'derived-anchors.json',anchor_bytes)
        phase='reviewed_public_builder'
        # Actual approved builder imported only after source/runtime/all raw file locks verified.
        # No C/G/reference/oracle import, no outcomes or subject calls.
        api=runpy.run_path(str(under(base,lk['sources']['builder']['path'])),run_name='e6_public_request_builder_only')
        dto_bytes=api['public_bytes'](anchors)
        need(type(dto_bytes) is bytes,'builder byte interface')
        dto=strict_json(dto_bytes)
        check_dto(dto,anchors,bindings)
        need(pin(dto_bytes)==DTO_PIN and sha(enc(bindings))==BINDING_SHA,'historical canonical DTO and source-binding identity')
        artifacts['public-dto.json']=exclusive(out,'public-dto.json',dto_bytes)
        phase='postflight'
        need(rb(lp)==lb and rb(exe)==rt and rb(under(base,lk['raw_manifest']['path']))==manifest and rb(under(base,lk['investigator_receipt']['path']))==new_receipt,'postflight source/runtime/acquisition manifest')
        for k,p in lk['sources'].items():need(rb(under(base,p['path']))==sources[k],'postflight public source')
        for p in PINS:need(rb(under(base,'inputs/'+p[2]))==originals[(p[0],p[1])],'postflight official raw file')
        need({p.name for p in out.iterdir()}==set(artifacts),'output inventory before manifest')
        refs=[]
        for p,b in zip(PINS,bindings):
            axis,rev=p[:2];a=anchors[(axis,rev)]
            refs.append(dict(axis=axis,revision=rev,original_file=a['original_file'],original_bytes=a['original_size'],
                original_sha256=a['original_sha256'],derived_ascii_bytes=len(a['raw_ascii'].encode('ascii')),
                derived_ascii_sha256=a['sha256'],anchor_canonical_sha256=sha(enc(a)),
                binding_canonical_sha256=sha(enc(b)),closed_year_rows=176,open_year_raw_only=2026))
        planned=dict(main_groups=10,diagnostic_groups=4,admissions_per_arm=13,evaluations_per_arm=12,
                     calls_per_arm=25,matched_call_pairs=25,arm_level_calls_two_arms=50,
                     optional_branch_reads=0,subject_executions=0,oracle_executions=0)
        group_hashes=[dict(request_id=m['request_id'],canonical_sha256=sha(enc(m))) for m in dto['main']]
        diag_hashes=[dict(request_id=d['request_id'],canonical_sha256=sha(enc(d))) for d in dto['diagnostics']]
        need(same(refs,HISTORICAL_DERIVED) and same(group_hashes,HISTORICAL_MAIN) and same(diag_hashes,HISTORICAL_DIAG),'all historical derived and 14 public request identities')
        receipt=dict(schema='VERID-E6-portable-preparation-manifest/1',scope=lk['scope'],source_freeze_sha256=sha(lb),
                     historical_source_sha256=HISTORICAL_PREPARATION,investigator_receipt=lk['investigator_receipt'],
                     original_manifest_sha256=SOURCE_MANIFEST_SHA,source_bindings_canonical_sha256=sha(enc(bindings)),
                     sources=lk['sources'],runtime=lk['runtime'],derived=refs,main_request_hashes=group_hashes,
                     diagnostic_wrapper_hashes=diag_hashes,planned_not_executed=planned,files=artifacts)
        mp=exclusive(out,'public-manifest.json',framed(receipt))
        need({p.name for p in out.iterdir()}==set(artifacts)|{'public-manifest.json'},'final exact public output inventory')
        # Public hashes/counts only; no values or expected outcomes on stdout.
        sys.stdout.buffer.write(framed(dict(status='PUBLIC_PREPARATION_COMPLETE_UNADJUDICATED',
            public_dto_sha256=artifacts['public-dto.json']['sha256'],public_manifest_sha256=mp['sha256'],
            source_freeze_sha256=sha(lb),planned_not_executed=planned)))
        return 0
    except Exception as e:
        try:exclusive(out,'STOP.json',framed(dict(status='STOP',phase=phase,error_type=type(e).__name__,
                     completed_output_pins=artifacts,subject_executions=0,oracle_executions=0)))
        except Exception:pass
        sys.stderr.write('E6_PUBLIC_PREPARATION_STOP '+phase+'\n')
        return 1

if __name__=='__main__':
    try:raise SystemExit(main())
    except Exception:
        sys.stderr.write('E6_PUBLIC_PREPARATION_PREFLIGHT_STOP\n')
        raise SystemExit(1)
