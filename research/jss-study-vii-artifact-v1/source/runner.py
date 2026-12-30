"""Run once after independent source/pin review. Full finite synthetic results."""
import collections, hashlib, importlib.util, json, os, pathlib, sys, time
P = pathlib.Path
def enc(v):
    return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False)
def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def load(name, p):
    spec = importlib.util.spec_from_file_location(name,p)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.solve
def category(v,n,x,y):
    if v is None:return "infeasible"
    a=n*v[0]-sum(x)*sum(y); b=n*v[1]-sum(x)*sum(y)
    if a>0:return "strict_positive"
    if b<0:return "strict_negative"
    if a==b==0:return "exact_zero"
    return "touch_or_cross_zero"
def validate(v,rows,x,y):
    if v is None:return
    n=len(rows)
    if len(v)!=4 or type(v[0]) is not int or type(v[1]) is not int or v[0]>v[1]:
        raise ValueError("invalid return shape")
    for score, witness in [(v[0],v[2]),(v[1],v[3])]:
        if tuple(sorted(witness))!=tuple(range(n)) or not all(rows[i]&(1<<j) for i,j in enumerate(witness)):
            raise ValueError("invalid assignment witness")
        if sum(x[i]*y[j] for i,j in enumerate(witness))!=score:
            raise ValueError("incorrect witness objective")
def main():
    root=P(sys.argv[1]).resolve(strict=True)
    lock=P(sys.argv[2]).resolve(strict=True)
    out=P(sys.argv[3]).absolute()
    if out.exists():raise RuntimeError("out already exists")
    expected_lock=sys.argv[4]
    if digest(lock)!=expected_lock:raise RuntimeError("externally pinned lock mismatch")
    lk=json.loads(lock.read_text())
    def verify_inputs():
        if digest(lock)!=expected_lock:raise RuntimeError("lock changed")
        exe=P(sys.executable).resolve(strict=True)
        if digest(exe)!=lk["executable_sha256"] or exe.stat().st_size!=lk["executable_bytes"] or sys.version!=lk["python"]:
            raise RuntimeError("runtime pin mismatch")
        if set(lk["files"])!={"candidate.py","reference.py","oracle.py","protocol.json","runner.py"}:raise RuntimeError("input inventory mismatch")
        for name, rec in lk["files"].items():
            p=root/name
            if p.is_symlink() or not p.is_file() or p.stat().st_nlink!=1 or digest(p)!=rec["sha256"] or p.stat().st_size!=rec["bytes"]:
                raise RuntimeError("input pin mismatch: "+name)
    verify_inputs()
    out.mkdir(mode=0o700)
    start=time.monotonic()
    (out/"start.json").write_text(enc({"lock_sha256":digest(lock),"python":sys.version,"protocol":digest(root/"protocol.json")})+"\n")
    failures=0; calls=0; transitions=0; monotone_fail=0; scope_stats={}; byte_count=0; total_raw_bytes=0
    current={"pattern":None,"mask":None,"arm":None,"returned_prefix":[]}
    def write_raw(f, row, *, result=False):
        nonlocal byte_count,total_raw_bytes
        s=enc(row)+"\n"
        count=len(s.encode("ascii"))
        if total_raw_bytes+count>249*1024*1024:raise RuntimeError("combined raw cap")
        f.write(s); f.flush()
        total_raw_bytes+=count
        if result:byte_count+=count
    try:
        protocol=json.loads((root/"protocol.json").read_text()); n=protocol["n"]
        subjects=[load(k,root/(k+".py")) for k in ("candidate","reference","oracle")]
        with (out/"results.jsonl").open("x",encoding="ascii") as f,(out/"mismatches.jsonl").open("x",encoding="ascii") as mf:
            for pattern in protocol["patterns"]:
                name=pattern["name"]; x=tuple(pattern["x"]); y=tuple(pattern["y"]); stats=collections.Counter()
                values=[]
                for mask in range(1<<(n*n)):
                    rows=tuple((mask>>(n*i))&((1<<n)-1) for i in range(n))
                    answers=[]
                    current={"pattern":name,"mask":mask,"arm":None,"returned_prefix":answers}
                    for arm, fn in zip(("candidate","reference","oracle"),subjects):
                        current["arm"]=arm
                        answers.append(fn(rows,x,y))
                    calls+=1
                    current["arm"]="validate"
                    try:
                        for value in answers: validate(value,rows,x,y)
                    except Exception as exc:
                        write_raw(mf,{"pattern":name,"mask":mask,"answers":answers,"error":str(exc)})
                        raise
                    same=answers[0]==answers[1]==answers[2]
                    if not same: failures+=1
                    cat=category(answers[2],n,x,y); stats[cat]+=1
                    value=answers[2]; values.append(value)
                    row={"pattern":name,"mask":mask,"candidate":answers[0],"reference":answers[1],"oracle":value,"equal":same,"status":cat}
                    current["arm"]="record"
                    write_raw(f,row,result=True)
                    if not same:write_raw(mf,row)
                full=values[-1]; fullcat=category(full,n,x,y)
                for mask, v in enumerate(values):
                    if v is not None:
                        cat=category(v,n,x,y)
                        if fullcat=="touch_or_cross_zero" and cat in ("strict_positive","strict_negative","exact_zero"):
                            stats["resolved_from_relaxed_ambiguous"]+=1
                    for bit in range(n*n):
                        if mask&(1<<bit):continue
                        current={"pattern":name,"mask":mask,"arm":"monotonicity","added_bit":bit,"returned_prefix":[]}
                        w=values[mask | (1<<bit)]; transitions+=1
                        if v is None:
                            if w is not None:stats["infeasible_to_feasible"]+=1
                            continue
                        stats["both_feasible_transitions"]+=1
                        if w is None or w[0]>v[0] or w[1]<v[1]:
                            monotone_fail+=1
                            write_raw(mf,{"pattern":name,"smaller":mask,"larger":mask|(1<<bit),"error":"monotonicity","small":v,"large":w})
                scope_stats[name]={"counts":dict(stats),"relaxed_full_result":full,"relaxed_status":fullcat}
        verify_inputs()
        end={"combined_raw_bytes":total_raw_bytes,"status":"COMPLETE" if failures==monotone_fail==0 else "COMPLETE_WITH_MISMATCHES","cases":calls,"mismatches":failures,"transitions":transitions,"monotonicity_failures":monotone_fail,"patterns":scope_stats,"results_sha256":digest(out/"results.jsonl"),"mismatches_sha256":digest(out/"mismatches.jsonl"),"result_bytes":byte_count,"elapsed_seconds_diagnostic":time.monotonic()-start}
        (out/"completion.json").write_text(enc(end)+"\n"); print(enc(end))
        return 1 if failures or monotone_fail else 0
    except BaseException as e:
        (out/"STOP.json").write_text(enc({"status":"STOP","cases":calls,"mismatches":failures,"transitions":transitions,"exception_type":type(e).__name__,"detail":str(e),"current":current,"combined_raw_bytes":total_raw_bytes})+"\n")
        raise
if __name__=="__main__":raise SystemExit(main())
