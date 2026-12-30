"""Public-only per-arm Verid E5.2 finite subject driver; no oracle or expected."""
import copy, hashlib, importlib.util, json, os, stat, sys
from pathlib import Path
MODE="EXACT_CURRENT_MAP_AND_SIGN/v1"
def need(cond):
    if not cond:raise RuntimeError("public driver gate")
def enc(x):
    return json.dumps(x,sort_keys=True,ensure_ascii=True,separators=(",",":"),allow_nan=False).encode("ascii")
def sha(x):return hashlib.sha256(x).hexdigest()
def read(p):
    p=Path(p);need(p.is_absolute() and p.resolve(strict=True)==p)
    st=p.lstat();need(stat.S_ISREG(st.st_mode) and st.st_nlink==1)
    raw=p.read_bytes();need(len(raw)==st.st_size);return raw
def pin(rec):
    raw=read(rec["path"]);need(len(raw)==rec["size"] and sha(raw)==rec["sha256"]);return raw
def custody(l):
    by=pin(l["manifest"]);m=json.loads(by);need(enc(m)+b"\n"==by and m["schema"]=="VERID-E5.2-public-manifest/1")
    raw=pin(l["public"]);p=m["public"];need(p["file"]=="public.json" and p["bytes"]==len(raw) and sha(raw)==p["sha256"])
    d=Path(l["public"]["path"]).parent
    names=set()
    for x in m["raw_sources"]:
        name=x["file"];need(Path(name).name==name and name.endswith(".csv") and name not in names)
        names.add(name);pin({"path":str(d/name),"size":x["bytes"],"sha256":x["sha256"]})
    need(len(names)==32 and set(x.name for x in d.iterdir())==names|{"public.json","public-manifest.json"})
    need(m["groups"]==36 and m["api_calls"]==64 and len(m["ordered_api_inventory"])==64 and len(m["anchor_occurrences"])==64)
    return raw,m
def clone_g(g):
    z=copy.copy(g);z._handles=dict(g._handles);z._created=copy.deepcopy(g._created)
    return z
def clone_cache(arm,cache):
    return cache.clone() if arm=="C" else copy.deepcopy(cache)
def authority_lines(arm,h):
    if h is None:return []
    if arm=="C":return list(h.history)
    seen=set();chain=[]
    while h is not None:
        need(id(h) not in seen);seen.add(id(h))
        chain.append(h.authority_bytes);h=h.parent
    return list(reversed(chain))
def ancestry(arm,h):
    out=[]
    for raw in authority_lines(arm,h):
        need(type(raw) is bytes)
        a=json.loads(raw);need(enc(a)==raw)
        out.append({"id":a["request_id"],"family":a["family"],"sequence":a["sequence"],
                    "authority_sha":sha(raw),"scope_sha":a["scope_digest"]})
    return out
def registry_g(g):
    rows=[]
    for ident,h in g._handles.items():
        need(ident==id(h) and h.family==g.family)
        chain=ancestry("G",h);need(chain[-1]["authority_sha"]==h.authority_digest)
        rows.append({"request_id":h.request_id,"authority_sha":h.authority_digest,
                     "scope_sha":h.scope_digest,"ancestry":chain})
    return sorted(rows,key=enc)
def snapshot(arm,cache,g):
    if arm=="C":return {"slots":cache.snapshot(),"ledger":cache.ledger_snapshot()}
    return {"slots":copy.deepcopy(cache),"created":[[list(k),[v[0].decode("ascii"),v[1]]]
            for k,v in sorted(g._created.items())],"issued_handles":registry_g(g),
            "evaluation_number":g._next_evaluation_number}
def digest_doc(doc):
    return {"sha256":sha(enc(doc)),"value":doc}
def state(arm,h,cache,g):
    return digest_doc({"ancestry":ancestry(arm,h),"cache":snapshot(arm,cache,g)})
def saved_state(arm,saved):
    return digest_doc({rid:{"state":state(arm,h,ca,g),"evaluation":ev,"admission":ad}
            for rid,(h,ca,g,ev,ad) in sorted(saved.items())})
def same(a,b):return enc(a)==enc(b)
def check_eval_custody(arm,prior,supplied,returned,res):
    p=prior["value"];a=supplied["value"];b=returned["value"]
    need(a["ancestry"]==p["ancestry"]==b["ancestry"])
    pc,ac,bc=p["cache"],a["cache"],b["cache"]
    need(same(ac["slots"],pc["slots"]))
    event=res["cache_event"]
    need(event in ("MISS_BUILD","FALLBACK_REBUILD","HIT_VALID","NOT_APPLICABLE"))
    build=event in ("MISS_BUILD","FALLBACK_REBUILD")
    expected_slots=copy.deepcopy(pc["slots"])
    if build:
        slot=res["numerical_key"]["sha256"];env=res["artifact"]
        need(env["binding_key_sha256"]==slot)
        need((slot in expected_slots)==(event=="FALLBACK_REBUILD"))
        expected_slots[slot]=env
    need(same(bc["slots"],expected_slots))
    if arm=="C":
        need(same(ac["ledger"],pc["ledger"]))
        expected=copy.deepcopy(pc["ledger"])
        if build:
            ak=env["artifact_sha256"];payload=enc(env["artifact"]).decode("ascii")
            need(sha(payload.encode("ascii"))==ak and ak not in expected)
            expected[ak]=payload
        need(same(bc["ledger"],expected))
    else:
        need(ac["issued_handles"]==pc["issued_handles"]==bc["issued_handles"])
        need(ac["evaluation_number"]==bc["evaluation_number"]==pc["evaluation_number"]+1)
        need(same(ac["created"],bc["created"]))
        expected=copy.deepcopy(pc["created"])
        if build:
            art=env["artifact"];ak=env["artifact_sha256"];payload=enc(art).decode("ascii")
            need(sha(payload.encode("ascii"))==ak)
            key=[ak,art["origin_request_id"],art["origin_authority_digest"]]
            need(all(row[0]!=key for row in expected))
            expected.append([key,[payload,pc["evaluation_number"]]])
            expected.sort(key=lambda row:row[0])
        need(same(bc["created"],expected))
def inventory(public,m):
    need(set(public)=={"version","domain","families"} and
         public["version"]=="VERID-E5.2-CORRECTNESS-PUBLIC/1" and
         public["domain"]=="population_covariance_cm2_complete_bijection/v1")
    need([x["family"] for x in public["families"]]==list("ABCD"))
    rows=[]
    for fdoc in public["families"]:
        f=fdoc["family"];need(set(fdoc)=={"family","main","diagnostics"})
        need(len(fdoc["main"])==7 and len(fdoc["diagnostics"])==2)
        for i,dto in enumerate(fdoc["main"]):
            rid=f+"-G"+str(i).zfill(2)
            need(dto["family"]==f and dto["request_id"]==rid and dto["sequence"]==i)
            need(dto["parent_request_id"]==(None if i==0 else f+"-G"+str(i-1).zfill(2)))
            rows.extend([{"family":f,"group":rid,"api":"admit_snapshot"},
                         {"family":f,"group":rid,"api":"evaluate_current","mode":MODE}])
        for dg,k,base in zip(fdoc["diagnostics"],("D_AUTH","D_CACHE"),("G03","G02")):
            rid=f+("-D-AUTH" if k=="D_AUTH" else "-D-CACHE")
            need(dg["family"]==f and dg["kind"]==k and dg["request_id"]==rid and
                 dg["base_request_id"]==f+"-"+base)
            if k=="D_AUTH":
                need(set(dg)=={"family","kind","request_id","base_request_id","authority_append"})
                dt=dg["authority_append"]
                need(dt["family"]==f and dt["request_id"]==rid and
                     dt["parent_request_id"]==dg["base_request_id"] and dt["sequence"]==4)
                rows.append({"family":f,"group":rid,"api":"admit_snapshot"})
            else:
                need(set(dg)=={"family","kind","request_id","base_request_id","cache_fault"})
                need(dg["cache_fault"]=={"kind":"WRONG_NUMERIC_ARTIFACT_KEY_BINDING",
                     "source":"own_saved_current_numeric_artifact","replacement_binding_digest":"0"*64})
                rows.append({"family":f,"group":rid,"api":"evaluate_current","mode":MODE})
    need(len(rows)==64 and rows==m["ordered_api_inventory"])
    return rows
def main():
    need(len(sys.argv)==4 and sys.flags.isolated==1 and sys.flags.no_site==1 and sys.dont_write_bytecode and sys.flags.optimize==0)
    lp=Path(sys.argv[1]);lr=read(lp);need(sha(lr)==sys.argv[2])
    l=json.loads(lr);need(l["schema"]=="VERID-E5.2-subject-public-plan/1")
    arm=sys.argv[3];need(arm in ("C","G"))
    need(Path(sys.executable).resolve()==Path(l["runtime"]["path"]))
    pin(l["runtime"]);pin(l["sources"][arm]);raw,m=custody(l);public=json.loads(raw)
    need(enc(public)+b"\n"==raw)
    ordered=inventory(public,m) # entire public plan checked before subject import
    o=Path(l["output"]);need(o.is_absolute() and o.resolve(strict=True)==o)
    d=o/arm;need(not d.exists() and not d.is_symlink());os.umask(0o077);d.mkdir(mode=0o700,parents=False,exist_ok=False)
    spec=importlib.util.spec_from_file_location("verid_subject",l["sources"][arm]["path"])
    need(spec is not None and spec.loader is not None)
    mod=importlib.util.module_from_spec(spec);sys.modules[spec.name]=mod;spec.loader.exec_module(mod)
    count=0
    with (d/"starts.jsonl").open("xb") as starts,(d/"calls.jsonl").open("xb") as calls, (d/"custody.jsonl").open("xb") as rawcust,(d/"failures.jsonl").open("xb") as failures,(d/"mutations.jsonl").open("xb") as mutations:
        def write(fp,doc):
            fp.write(enc(doc)+b"\n");fp.flush()
        def start(op,f,rid,mode,base,request,pre):
            nonlocal count
            row={"family":f,"group":rid,"api":op}
            if mode is not None:row["mode"]=mode
            need(count<64 and ordered[count]==row)
            count+=1
            write(starts,{"ordinal":count,"operation":op,"family":f,"request_id":rid,
                          "mode":mode,"base_request_id":base,"request":request,"before":pre})
        def result(op,f,rid,res):
            write(calls,{"operation":op,"request_id":rid,"result":res})
        def finish(op,rid,meta):
            write(rawcust,{"ordinal":count,"operation":op,"request_id":rid,"custody":meta})
        def fail(exc,post):
            write(failures,{"ordinal":count,"exception_type":type(exc).__name__,
                            "message":str(exc),"after":post})
        for family in public["families"]:
            f=family["family"];g=None if arm=="C" else mod.G(f)
            cache=mod.Cache() if arm=="C" else {}; h=None;saved={}
            def admit(prior,dto,ctx):
                return mod.admit_snapshot(prior,copy.deepcopy(dto)) if arm=="C" else ctx.admit_snapshot(prior,copy.deepcopy(dto))
            def evaluate(handle,ca,rid,ctx):
                return mod.evaluate_current(handle,ca,rid,MODE) if arm=="C" else ctx.evaluate_current(handle,ca,rid,MODE)
            def audit():
                return {"main":state(arm,h,cache,g),"saved":saved_state(arm,saved)}
            def invoke(op,rid,mode,base,request,pre,action,post,checks):
                start(op,f,rid,mode,base,request,pre)
                try:
                    res,obj=action()
                    result(op,f,rid,res) # real returned result before any custody assertion
                    meta=post(res,obj)
                    finish(op,rid,meta)
                    checks(res,obj,meta)
                    return res,obj
                except Exception as exc:
                    # Preserve observed prefix; a failed observer is not a fabricated result.
                    try: now=audit()
                    except Exception: now=None
                    fail(exc,now)
                    raise
            for dto in family["main"]:
                rid=dto["request_id"];before=audit();old_h=h
                def post_ad(res,new_h):
                    return {"before":before,"after":audit(),"prior_ancestry":ancestry(arm,old_h),
                            "issued_ancestry":ancestry(arm,new_h)}
                def check_ad(res,new_h,meta):
                    need(new_h is not None and res["request_id"]==rid and res["status"]=="ADMITTED")
                    chain=meta["issued_ancestry"]
                    need(chain[:-1]==before["main"]["value"]["ancestry"] and chain[-1]["id"]==rid)
                    need(chain[-1]["authority_sha"]==res["authority_digest"])
                    need(same(meta["after"]["saved"],before["saved"]))
                    old=before["main"]["value"]["cache"];new=meta["after"]["main"]["value"]["cache"]
                    if arm=="G":
                        need(same({k:v for k,v in old.items() if k!="issued_handles"},
                                  {k:v for k,v in new.items() if k!="issued_handles"}))
                        need(len(new["issued_handles"])==len(old["issued_handles"])+1)
                        need(all(x in new["issued_handles"] for x in old["issued_handles"]))
                    else:need(same(old,new))
                    need(meta["prior_ancestry"]==before["main"]["value"]["ancestry"])
                ar,h=invoke("admit_snapshot",rid,None,dto["parent_request_id"],dto,before,
                            lambda:admit(old_h,dto,g),post_ad,check_ad)
                before=audit()
                working_cache=clone_cache(arm,cache)
                need(same(state(arm,h,working_cache,g),before["main"]))
                def post_ev(res,nc):
                    return {"before":before,"after":audit(),"working_argument_after":state(arm,h,working_cache,g),
                            "returned":state(arm,h,nc,g)}
                def check_ev(res,nc,meta):
                    need(res["request_id"]==rid and res["mode"]==MODE and
                         res["status"] in ("DEFINED","UNAVAILABLE") and
                         res["authority_digest"]==ar["authority_digest"])
                    need(same(meta["after"]["saved"],before["saved"]))
                    check_eval_custody(arm,before["main"],meta["after"]["main"],meta["returned"],res)
                    need(same(meta["working_argument_after"],meta["returned"] if arm=="C" else meta["after"]["main"]))
                ev,cache=invoke("evaluate_current",rid,MODE,rid,{"request_id":rid,"mode":MODE},before,
                                lambda:evaluate(h,working_cache,rid,g),post_ev,check_ev)
                saved[rid]=(h,clone_cache(arm,cache),None if arm=="C" else clone_g(g),copy.deepcopy(ev),copy.deepcopy(ar))
            main_before=audit()
            for diag in family["diagnostics"]:
                rid=diag["request_id"];baseid=diag["base_request_id"];bh,bc,bg,bev,bar=saved[baseid]
                branch_cache=clone_cache(arm,bc);branch_g=None if arm=="C" else clone_g(bg)
                base=state(arm,bh,branch_cache,branch_g)
                need(same(base,saved_state(arm,saved)["value"][baseid]["state"]))
                if diag["kind"]=="D_AUTH":
                    pre={"main_and_saved":audit(),"branch":base}
                    def pa(res,nh):
                        return {"before":pre,"after":audit(),"branch_after":state(arm,bh,branch_cache,branch_g),
                                "issued_ancestry":ancestry(arm,nh)}
                    def ca(res,nh,meta):
                        need(nh is None and res["request_id"]==rid and res["status"]=="REFUSED" and
                             res["reason"]=="EDGE_CONTRADICTION")
                        need(same(meta["after"],main_before) and same(meta["branch_after"],base))
                    invoke("admit_snapshot",rid,None,baseid,diag["authority_append"],pre,
                           lambda:admit(bh,diag["authority_append"],branch_g),pa,ca)
                else:
                    slots=branch_cache.slots if arm=="C" else branch_cache
                    slot=bev["numerical_key"]["sha256"]
                    need(slot in slots and slots[slot]["binding_key_sha256"]==slot)
                    slots[slot]["binding_key_sha256"]="0"*64
                    fault=state(arm,bh,branch_cache,branch_g)
                    only=copy.deepcopy(base["value"])
                    only["cache"]["slots"][slot]["binding_key_sha256"]="0"*64
                    write(mutations,{"next_ordinal":count+1,"family":f,"request_id":rid,"base_request_id":baseid,
                                     "selected_slot":slot,"before":base,"after":fault,"main_and_saved":audit()})
                    need(same(fault,digest_doc(only)) and same(audit(),main_before))
                    pre={"main_and_saved":audit(),"branch_before":base,"branch_faulted":fault,"selected_slot":slot}
                    working_branch=clone_cache(arm,branch_cache)
                    need(same(state(arm,bh,working_branch,branch_g),fault))
                    def pe(res,nc):
                        return {"before":pre,"after":audit(),"branch_supplied_after":state(arm,bh,branch_cache,branch_g),
                                "branch_working_argument_after":state(arm,bh,working_branch,branch_g),
                                "branch_returned":state(arm,bh,nc,branch_g)}
                    def ce(res,nc,meta):
                        # This enforces only custody, not the private mathematical oracle.
                        result_cache=meta["branch_returned"]["value"]["cache"]
                        prior=fault["value"]["cache"]
                        need(same(meta["after"],main_before))
                        need(res["request_id"]==rid and res["mode"]==MODE and
                             res["status"]=="DEFINED" and res["authority_digest"]==bar["authority_digest"])
                        need(res["cache_event"]=="FALLBACK_REBUILD" and
                             res["numerical_key"]["sha256"]==slot and
                             result_cache["slots"][slot]["binding_key_sha256"]==slot)
                        check_eval_custody(arm,fault,meta["branch_supplied_after"],
                                           meta["branch_returned"],res)
                        need(same(meta["branch_working_argument_after"],meta["branch_returned"] if arm=="C" else meta["branch_supplied_after"]))
                    invoke("evaluate_current",rid,MODE,baseid,
                           {"request_id":rid,"mode":MODE,"cache_fault":diag["cache_fault"]},pre,
                           lambda:evaluate(bh,working_branch,rid,branch_g),pe,ce)
            need(same(audit(),main_before))
    need(count==64)
    pin(l["sources"][arm]);pin(l["runtime"]);need(custody(l)[0]==raw and read(lp)==lr)
    print(json.dumps({"status":"SUBJECT_PROCEDURE_COMPLETE","arm":arm,"calls":count},sort_keys=True))
if __name__=="__main__":main()
