import {run} from './browser.mjs';
import {readFile,writeFile,mkdir,readdir} from 'node:fs/promises';
import {join,resolve} from 'node:path';
import {execFileSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';

process.env.VERID_EMPTY='1';
const incoming=process.argv.slice(2),out=[];
await run(async({completedDownload,folder,find,until,click,press,type,attach,text,expression,
                 downloads,screenshot,data,restart,python,flags,apiCount,viewport})=>{
  const act=name=>click('[data-action="'+name+'"]');
  const tab=name=>click('nav [data-tab="'+name+'"]');
  const db=join(data,'verid.sqlite3');
  const confirm=()=>click('#confirm');
  const close=async()=>{
    await press('Escape',27);
    await until(()=>expression('!document.querySelector("dialog[open]")'),'closed');
  };
  await find('[data-action=demo]');
  async function compatibility(path,source,legacy){
    const bytes=await readFile(path,'utf8'),doc=JSON.parse(bytes);
    const old=legacy||join(folder,'single.jsonld'),unknown=join(folder,'unknown.json');
    if(!legacy)await writeFile(old,JSON.stringify(doc.A));
    await writeFile(unknown,bytes.replace('verid-two-tables/1','verid-two-tables/99'));
    const inspect=async file=>{
      const digest=createHash('sha256').update(await readFile(file)).digest('hex');
      await act('open-lineage');await attach([file],'[name=manifest]');await type('[name=digest]',digest);
      await click('[name=approve]');await confirm();
    };
    await inspect(old);await find('#lineage-review');
    assert.match(await text('#manifest-format'),/verid-lineage\/1/);await close();
    await inspect(unknown);await until(async()=>Boolean(await text('#dialog-error')),'unsupported version');
    assert.match(await text('#dialog-error'),/版本不支持/);
    assert.equal(await expression('!!document.querySelector("dialog [name=original]")'),false);await close();
    await inspect(path);await find('#dual-review');
    assert.match(await text('#manifest-format'),/verid-two-tables\/1.*0\.1\.17/);
    const choose=async i=>{
      for(let j=0;j<10&&await expression('document.activeElement.name')!=='slot';j++)await press('Tab',9);
      assert.equal(await expression('document.activeElement.name'),'slot');
      await press('Home',36);
      for(let j=0;j<i;j++)await press('ArrowDown',40);

    };
    await choose(1);await attach([source],'[name=original]');await click('[name=approve]');
    assert.match(await text('#approved-slot'),/· A/);
    await choose(2);
    assert.equal(await expression('document.querySelector("[name=original]").files.length'),0);
    assert.equal(await expression('document.querySelector("[name=approve]").checked'),false);
    await close();await inspect(path);await find('#dual-review');
    assert.equal(await expression('document.querySelector("[name=slot]").value'),'');
    assert.equal(await expression('document.querySelector("[name=approve]").checked'),false);
    await close();assert.equal(await readFile(path,'utf8'),bytes);
    console.log('PASS single v1, dual v1, unknown wrapper rejected, A to B clears input and approval, reopen empty');
  }
  if(incoming[0]==='compat'){
    await restart(true);await tab('audit');
    const frozen=await readFile(db);
    await compatibility(...incoming.slice(1).map(x=>resolve(x)));
    assert.deepEqual(await readFile(db),frozen);assert.deepEqual(await readdir(downloads),[]);return;
  }
  if(process.env.VERID_IMPACT==='branches'){
    await restart(true);await tab('audit');
    const before=await readFile(db);
    const fixture=join(folder,'branch');
    await mkdir(fixture);
    execFileSync(python,[...flags,'-B','-X','utf8','-c',`
import sys
from pathlib import Path
from tests.test_stat_records import Statistics
case=Statistics()
case.setUp()
try:
    for name, raw in case.branch_case().items():
        (Path(sys.argv[1])/(name+'.json')).write_bytes(raw)
finally:
    case.doCleanups()
`,fixture],{windowsHide:true});
    const path=name=>join(fixture,name+'.json');
    const original=await Promise.all(['A','B','C','D','AB','AC','CD'].map(x=>readFile(path(x))));
    for(const name of ['AC','CD']){
      const doc=JSON.parse(await readFile(path(name)));
      await writeFile(path(name+'-min'),JSON.stringify(doc.edge));
    }
    const back=JSON.parse(original[4]);
    [back.parent,back.child]=[back.child,back.parent];
    await writeFile(path('BA'),JSON.stringify(back));
    const wrong=JSON.parse(original[5]);
    wrong.edge.parent.sources[0].version=9;
    await writeFile(path('bad'),JSON.stringify(wrong));
    const set=async(edges,packages)=>{
      await attach(edges.map(path),'[name=links]');
      const hashes=await Promise.all(edges.map(async name=>createHash('sha256').update(await readFile(path(name))).digest('hex')));
      await type('[name=anchors]',hashes.reverse().join('\n'));
      if(packages.length)await attach(packages.map(path),'[name=packages]');
    };
    const send=async()=>{await click('[name=approve]');await confirm();};
    await act('open-tree');
    const all=['CD','AB','AC'];
    await set(['AB','AC-min','CD-min'],[]);await send();await find('#tree-result');
    assert.match(await text('#tree-result'),/报告摘要一致，校准摘要不同/);
    assert.doesNotMatch(await text('#tree-result'),/#10 撤回|已复算 4|校准超期/);
    assert.match(await text('#tree-result'),/已复算 0 \/ 4/);await close();
    await act('open-tree');await set(['AB','CD'],[]);await send();
    await until(async()=>/缺少连接/.test(await text('#dialog-error')),'missing edge');
    await set(['AB','BA'],[]);await send();
    await until(async()=>/环路/.test(await text('#dialog-error')),'cycle');
    await set(['AB','bad','CD'],[]);await send();
    await until(async()=>/来源版本或摘要冲突/.test(await text('#dialog-error')),'bad version');
    await set(all,['D','C','B']);await click('[name=originals]');await send();await find('#tree-result');
    assert.match(await text('#tree-result'),/已复算 3 \/ 4/);
    assert.match(await text('#tree-result'),/父子包未齐/);await close();
    await act('open-tree');await set(all,['C']);
    await click('[name=originals]');
    await attach(['C','A','D','B'].map(path),'[name=packages]');
    const calls=apiCount();await send();
    await until(async()=>/明确授权/.test(await text('#dialog-error')),'renew package consent');
    assert.equal(apiCount(),calls);
    assert.equal(await expression('document.querySelector("[name=originals]").checked'),false);
    await click('[name=originals]');await send();await find('#tree-result');
    const body=await text('#tree-result');
    assert.match(body,/分叉点 1 · 已复算 4 \/ 4/);
    assert.match(body,/#10 撤回 → #11 恢复/);assert.match(body,/#13 撤回/);
    assert.match(body,/变化量 50\/9 cm²/);assert.match(body,/左侧校准超期/);
    assert.equal(await expression('document.querySelectorAll("#tree-result > ul > li > ul > li").length'),2);
    await screenshot('branches');
    await viewport(390,800);
    assert.ok(await expression('document.querySelector(".dialog-content").scrollWidth<=document.querySelector(".dialog-content").clientWidth'));
    await close();assert.deepEqual(await readFile(db),before);
    assert.deepEqual(await Promise.all(['A','B','C','D','AB','AC','CD'].map(x=>readFile(path(x)))),original);
    assert.deepEqual(await readdir(downloads),[]);
    console.log('PASS fork, missing, conflicting, retry, partial and full replay, retained files');return;
  }
  if(incoming[2]==='lineage'){
    const manifest=resolve(incoming[0]),hash=incoming[1],original=resolve(incoming[3]);
    await restart(true);await tab('audit');
    const frozen=await readFile(db),before=await readFile(original);
    const other=join(folder,'same-values.csv');
    await writeFile(other,before.toString().replace('omit-B','other-note'));
    console.log('Recipient: inspect manifest');
    const pick=async()=>{
      await act('open-lineage');await attach([manifest],'[name=manifest]');await type('[name=digest]',hash);
      assert.equal(await expression('document.querySelector("dialog [name=approve]").checked'),false);
    };
    const send=async()=>{await click('[name=approve]');await confirm();};
    const trace=async()=>{
      const stages=await text('#lineage-waits');
      assert.doesNotMatch(stages,/csv|jsonld|[a-f0-9]{16}|[/\\]|omit-|8\/3|draw|site|length/i);
      console.log('Browser waits',stages);
      return stages;
    };
    await pick();
    const prior=apiCount();
    // Hold only the selected test file read. Release after the modal closes.
    await expression(`(()=>{
      const file=document.querySelector('[name=manifest]').files[0];
      const read=file.arrayBuffer.bind(file);
      file.arrayBuffer=()=>new Promise(resolve=>{window.finishRead=()=>resolve(read());});
    })()`);
    await send();await until(()=>expression('typeof finishRead==="function"'),'file read entered');
    await click('dialog .dialog-buttons [data-action=close]');
    await until(()=>expression('!document.querySelector("dialog[open]")'),'cancel pending read');
    await expression('finishRead();delete window.finishRead');
    await pick();
    assert.match(await trace(),/已取消等待/);assert.equal(apiCount(),prior);
    await send();await find('#lineage-review');
    await attach([original],'[name=original]');
    // Delay delivery to the application AFTER the real service returned both results.
    await expression(`(()=>{
      const json=Response.prototype.json;
      Response.prototype.json=async function(){
        if(!this.url.endsWith('/api/inspect-lineage'))return json.call(this);
        Response.prototype.json=json;
        const body=await json.call(this);
        if(body.original_replay!=='both_reproduced')throw Error('unexpected replay');
        return new Promise(resolve=>{window.deliverLate=()=>resolve(body);});
      };
    })()`);
    const beforeWait=apiCount();
    await send();
    await until(()=>expression('typeof deliverLate==="function"'),'verified response withheld in test browser');
    await until(async()=>(await text('#dialog-error')).includes('结果未知'),'application deadline');
    assert.match(await trace(),/读取原件.*读取完成.*等待本地响应.*收到响应头.*结果未知/);
    assert.equal(await expression('document.querySelector("dialog [name=approve]").checked'),false);
    assert.equal(apiCount(),beforeWait+1);
    await close();await pick();
    await expression('deliverLate();delete window.deliverLate');
    assert.match(await trace(),/结果未知/);
    assert.equal(await expression('!!document.querySelector("#lineage-review")'),false);
    assert.equal(apiCount(),beforeWait+1);
    await send();await find('#lineage-review');
    assert.match(await text('#lineage-review'),/未复算[\s\S]*8\/3[\s\S]*未知/);
    console.log('Recipient: check mismatched source');
    await attach([other],'[name=original]');await send();
    await until(async()=>Boolean(await text('#dialog-error')),'wrong original refused');
    assert.match(await text('#dialog-error'),/不匹配/);
    const checked=()=>expression('document.querySelector("dialog [name=approve]").checked');
    assert.equal(await checked(),false);
    await click('[name=approve]');await attach([original],'[name=original]');assert.equal(await checked(),false);
    console.log('Recipient: authorized replay');
    await send();await until(async()=>(await text('#lineage-state')).includes('已从原件'),'two-value replay');
    assert.match(await text('#lineage-review'),/8\/3[\s\S]*冲突/);
    const history=await trace();
    assert.match(history,/结果未知[\s\S]*读取原件.*读取完成.*等待本地响应.*收到响应头.*已读响应/);
    await close();await restart(true);
    assert.deepEqual(await readFile(db),frozen);assert.deepEqual(await readFile(original),before);
    assert.deepEqual(await readdir(downloads),[]);
    console.log('PASS blank recipient, same values wrong original refused, reapproved both replayed, no writes');return;
  }
  if(incoming.length===7&&incoming[2]==='brief'){
    await restart(true);await tab('audit');
    const [brief,anchor,,full,digest,second,secondHash]=incoming,before=await readFile(db);
    const open=async()=>{
      await act('open-brief');await attach([brief],'[name=brief]');await type('[name=digest]',anchor);
    };
    const send=async()=>{await click('[name=approve]');await confirm();};
    await open();await send();await find('#brief-status');
    assert.match(await text('#brief-status'),/未复算/);
    assert.match(await text('#brief-scope'),/未披露/);await close();
    const wrong=join(folder,'wrong.json'),body=(await readFile(brief,'utf8')).replace('true','false');
    await writeFile(wrong,body);
    const compare=async(path,hash)=>{
      await attach([path],'[name=second]');await type('[name=secondHash]',hash);
    };
    await open();await compare(second,anchor);await send();
    await until(async()=>/记录 B/.test(await text('#dialog-error')),'second digest mismatch');
    await type('[name=secondHash]',secondHash);await send();await find('#brief-inventory');
    assert.match(await text('#brief-scope'),/新增披露 · 1/);
    assert.match(await text('#brief-inventory'),/重复披露/);
    await screenshot('recipient-inventory');await viewport(390,800);
    assert.ok(await expression('document.querySelector(".dialog-content").scrollWidth<=document.querySelector(".dialog-content").clientWidth'));
    await close();await viewport(1440,1000);
    await open();await compare(wrong,createHash('sha256').update(body).digest('hex'));await send();
    await find('#brief-inventory');assert.match(await text('#brief-inventory'),/回答不同/);await close();
    await open();await attach([full],'[name=package]');await type('[name=packageHash]',digest);
    await click('[name=originals]');await click('[name=approve]');
    await attach([wrong],'[name=brief]');
    for(const name of ['originals','approve'])
      assert.equal(await expression('document.querySelector("[name='+name+']").checked'),false);
    await type('[name=digest]',createHash('sha256').update(body).digest('hex'));
    await click('[name=originals]');await send();
    await until(async()=>/复算结果与精简记录不一致/.test(await text('#dialog-error')),'contradiction');
    await attach([brief],'[name=brief]');await type('[name=digest]',anchor);
    await click('[name=originals]');await compare(second,secondHash);
    assert.equal(await expression('document.querySelector("[name=originals]").checked'),false);
    await click('[name=originals]');await send();await find('#brief-status');
    assert.match(await text('#brief-status'),/披露项一致/);
    assert.match(await text('.dialog-content'),/当前撤回状态未知/);
    await screenshot('brief-read');assert.deepEqual(await readFile(db),before);
    assert.deepEqual(await readdir(downloads),[]);
    console.log('PASS standalone flags, consent reset, contradiction, replay after withdrawal, no edits');return;
  }
  if(incoming.length===7&&incoming[2]==='lab'){
    await restart(true);
    const before=await readFile(db);
    await tab('audit');await act('open-lab');
    await attach([incoming[0]],'[name=package]');await type('[name=digest]',incoming[1]);
    await click('[name=approve]');await confirm();await find('#verified-impact');
    assert.match(await text('#verified-impact'),/Δ = 1\/10/);
    assert.match(await text('#calibration-result'),/超出容差/);
    assert.equal(await text('#lab-digest'),incoming[1]);await close();await act('open-lab');
    await attach([incoming[3]],'[name=package]');await type('[name=digest]',incoming[4]);
    await click('[name=approve]');await confirm();await find('#verified-impact');
    assert.match(await text('#verified-impact'),/Δ = 2\/5/);
    assert.equal(await text('#lab-digest'),incoming[4]);await close();
    const link=async(parent,child)=>{
      await act('open-link');await attach([incoming[5]],'[name=link]');await type('[name=digest]',incoming[6]);
      if(parent)await attach([parent],'[name=parent]');
      if(child)await attach([child],'[name=child]');
      if(parent||child)await click('[name=originals]');
      await click('[name=approve]');await confirm();
    };
    await link(null,incoming[3]);await find('#link-result');
    assert.match(await text('#link-result'),/父包 · 缺包/);await close();
    await link(incoming[3],incoming[0]);
    await until(async()=>/父包摘要不符/.test(await text('#dialog-error')),'wrong parent refused');await close();
    await link(incoming[0],incoming[3]);await find('#link-result');
    assert.match(await text('#link-result'),/变化量 3\/10/);
    assert.match(await text('#link-result'),/#10 撤回 #11 恢复 #17 撤回/);
    console.log('PASS partial replay, reversed edge rejected, local history and exact replay');
    assert.deepEqual(await readFile(db),before);
    console.log('PASS new read-only recipient replay and calibration warnings');return;
  }
  if(incoming.length===4){
    await restart(true);
    const before=await readFile(db),[report,digest,original,comparison]=incoming;
    await tab('audit');await act('open-impact');
    const count=apiCount();
    const snapshot=await readFile(report,'utf8');
    const loadReport=async(path,hash)=>{
      await attach([path],'[name=reportFile]');await type('[name=digest]',hash);await confirm();
    };
    const cross=process.env.VERID_IMPACT==='exchange';
    const originals=async()=>{
      if(cross)await click('[name=cross]');
      await attach([original],'[name=firstSource]');await attach([comparison],'[name=secondSource]');
    };
    const refuse=async pattern=>{
      await until(async()=>pattern.test(await text('#dialog-error')),'specific rejection');
    };
    assert.match(await text('dialog'),/匿名/);
    await loadReport(report,'0'.repeat(64));await refuse(/摘要不符/);
    const altered=async(name,modify)=>{
      const doc=JSON.parse(snapshot);modify(doc);
      const raw=JSON.stringify(doc),path=join(folder,name+'.json');
      await writeFile(path,raw);await loadReport(path,createHash('sha256').update(raw).digest('hex'));
    };
    await altered('future',doc=>doc.format='verid-impact-review/99');await refuse(/版本不受支持/);
    assert.equal(await expression('!!document.querySelector("[name=firstSource]")'),false);
    if(process.env.VERID_IMPACT==='cohort'){
      for(const [key,change] of [
        ['bad-divisor',d=>d.trial.divisor=0],
        ['wrong-key',d=>d.key_column=d.column],
        ['double-row',d=>d.mapping.added[0]=d.mapping.pairs[0][1]],
        ['wrong-unit',d=>d.sources[1].unit='ms']
      ]){
        await altered(key,change);await refuse(/报告范围不一致/);
        assert.equal(await expression('!!document.querySelector("[name=firstSource]")'),false);
        assert.equal(apiCount(),count);
      }
    }
    await loadReport(report,digest);await find('#report-scope');
    if(process.env.VERID_IMPACT==='cohort'){
      await click('.impact-scope summary');
      assert.match(await text('.impact-scope'),/尚未验证[\s\S]*总体方差[\s\S]*分母 3[\s\S]*共同 2[\s\S]*2→3, 4→2[\s\S]*单位未知/);
      assert.equal(apiCount(),count);await screenshot('before-originals');
    }
    assert.match(await text('dialog'),cross?/尚未复算[\s\S]*ms → s[\s\S]*v1[\s\S]*v1/:/尚未复算[\s\S]*v1[\s\S]*v2/);
    if(cross)await click('[name=cross]');
    await attach([original],'[name=firstSource]');await attach([original],'[name=secondSource]');
    await click('[name=consent]');await confirm();await refuse(/对照原件不符/);
    assert.equal(await expression('document.querySelector("[name=consent]").checked'),false);
    await click('[name=consent]');await attach([comparison],'[name=secondSource]');
    assert.equal(await expression('document.querySelector("[name=consent]").checked'),false);
    await click('[name=consent]');await close();assert.equal(apiCount(),count);
    for(const [name,change,why] of [
      ['parser',doc=>doc.sources[0].parser='0'.repeat(64),/未解析原件/],
      ['wrong-delta',doc=>doc.delta='0',/无法从两份原件重建报告/]
    ]){
      await act('open-impact');await altered(name,change);await find('#report-scope');await originals();
      await click('[name=consent]');await confirm();await refuse(why);await close();
    }
    await act('open-impact');await loadReport(report,digest);await find('#report-scope');await originals();
    await click('[name=consent]');await confirm();await find('#verified-impact');
    const result=await text('#verified-impact');
    if(cross){
      assert.match(result,/1210 × 1\/1000 = 121\/100 s[\s\S]*Δ = 1\/100 s[\s\S]*2→3 \(3\/100\)/);
    }else if(process.env.VERID_IMPACT==='shared'){
      assert.match(result,/7\/2[\s\S]*17\/2[\s\S]*2→3, 5→2[\s\S]*单位未知[\s\S]*撤销状态/);
    }else if(process.env.VERID_IMPACT==='cohort'){
      assert.match(result,/分项随顺序变化/);
      await click('.order-check > summary');await click('.order-check > details:last-of-type > summary');
      assert.match(await text('.order-check > details:last-of-type'),/Δ 16/);
      assert.match(result,/64\/3[\s\S]*4 → 36[\s\S]*4\/3[\s\S]*32[\s\S]*-12/);
    }else assert.match(result,/80\/9[\s\S]*104\/9[\s\S]*4→2[\s\S]*单位未知[\s\S]*撤销状态/);
    assert.ok(result.includes(digest));assert.doesNotMatch(result,/draw\.csv|omit-/);
    assert.match(await text('#offline-status'),/当前状态未知.*撤销无法召回/);
    assert.equal(apiCount(),count+3);
    assert.equal(await readFile(report,'utf8'),snapshot);
    await screenshot('verified-impact');await close();
    assert.deepEqual(await readFile(db),before);
    assert.deepEqual(await readdir(downloads),[]);
    console.log('PASS receive comparison in empty read-only study, digest mismatch, wrong original, consent reset, cancel before transfer, two rejected rehashed reports, unchanged historical copy and unknown withdrawal state');return;
  }
  if(incoming.length){
    await restart(true);
    const before=await readFile(db);
    await tab('audit');await act('open-column');
    await attach([incoming[0]],'[name=sliceFile]');
    await type('[name=digest]',incoming[1]);await confirm();
    await find('#column-result');
    assert.match(await text('#column-result'),/4 → 8\/3 cm² · 数值冲突/);
    await click('#column-result summary');
    assert.match(await text('#column-result'),/4 · 22/);
    await close();
    assert.deepEqual(await readFile(db),before);
    console.log('PASS independent receiving workspace with no study edits');return;
  }
  const source=join(folder,'draw.csv'),other=join(folder,'second');
  const raw='site,length,notes\nA,18,omit-A\nB,20,omit-B\nC,22,omit-C\n';
  await writeFile(source,raw);await mkdir(other);
  await writeFile(join(other,'draw.csv'),'site,length,notes\nA,18,omit-A\n');
  const upload=async path=>{
    await click('.headline [data-action=import]');await attach([path]);
    await click('.agree input');await confirm();await find('#preview table');
  };
  const select=async(name,i)=>{
    // The impact picker waits for the pinned header before opening.
    await find('dialog[open] select[name="'+name+'"]');
    for(let j=0;j<9;j++){
      if(await expression('document.activeElement.name')===name)break;
      await press('Tab',9);
    }
    assert.equal(await expression('document.activeElement.name'),name);
    await press('Home',36);
    for(let k=0;k<i;k++)await press('ArrowDown',40);
    assert.equal(await expression('document.activeElement.selectedIndex'),i);
  };
  const record=async(claim,cancel=false,column=2,recipe=2,unit=6)=>{
    const existingDownloads=await readdir(downloads);
    await act('column');await select('column',column);await select('unit',unit);await select('recipe',recipe);
    await type('[name=claimed]',claim);await click('[name=consent]');await confirm();
    await find('#column-json');
    const hash=await text('#slice-hash');
    await act('record-stat');await find('#record-hash');
    assert.equal(await text('#record-hash'),hash);
    await click('[name=persist]');
    if(cancel){await close();return;}
    await confirm();await find('#recorded-stat');
    assert.deepEqual(await readdir(downloads),existingDownloads);
    return hash;
  };
  const inspect=async id=>{
    await tab('graph');await click('.node-list [data-id="z'+id+'"]');await find('#recorded-stat');
  };
  const toggle=async reason=>{
    await act('toggle-stat');await type('[name=reason]',reason);await confirm();
    await until(()=>expression('!document.querySelector("dialog[open]")'),'transition');
  };
  const cli=process.env.VERID_EXE?[process.env.VERID_EXE]:[python,...flags,'-B','-I','-X','utf8',process.env.VERID_LAUNCHER||'launch.py'];
  const command=(...args)=>JSON.parse(execFileSync(cli[0],[...cli.slice(1),...args],{windowsHide:true,timeout:90000,stdio:'pipe'}));
  if(process.env.VERID_IMPACT==='timeline'){
    const third=join(folder,'third');await mkdir(third);
    const tables=[];
    for(const [dir,a,b] of [[folder,[2,4,6],[2,4,6]],[other,[2,4,7],[2,5,6]],[third,[3,4,5],[2,5,8]]]){
      for(const [name,values,order] of [['meter',a,[0,1,2]],['replica',b,[2,0,1]]]){
        const path=join(dir,name+'.csv');
        const bytes='plot,height\n'+order.map(i=>'P'+i+','+values[i]+'\n').join('');
        await writeFile(path,bytes);tables.push([path,bytes]);
      }
    }
    const compare=async(id,index,digest)=>{
      await inspect(id);await act('reconcile');await select('right',index);await select('matchKey',1);
      if(digest)await type('[name=priorReview]',digest);
      await click('[name=consent]');await confirm();await find('#pair-history');
      return text('#pair-history');
    };
    const read=(left,right,...rest)=>command('reconcile','--data-dir',data,'--study','1',
      '--left',String(left),'--right',String(right),'--key-column','1','--approve',...rest);
    await upload(tables[0][0]);await record('4',false,2,0);
    await tab('files');await upload(tables[1][0]);await record('4',false,2,0);
    assert.match(await compare(3,1),/#5 → 当前/);
    await confirm();await find('#impact-json');
    const digest=await text('#impact-hash');
    await click('[name=approve]');await confirm();await completedDownload('verid-cross.json');
    const packet=join(downloads,'verid-cross.json'),original=await readFile(packet);
    assert.equal(createHash('sha256').update(original).digest('hex'),digest);
    for(let i=2;i<6;i++){
      await tab('files');await upload(tables[i][0]);
      await until(()=>expression('!document.querySelector("dialog[open]")'),'revision');
      if(i>=4)await record('4',false,2,0);
    }
    await inspect(5);await toggle('old only');
    const before=await readFile(db);
    await restart(true);
    const old=await compare(3,1,digest);
    assert.match(old,/#5 → #6/);assert.match(old,/已撤回/);assert.match(old,/与旧报告内容一致/);
    assert.equal(old.match(/当前原件已切换/g).length,2);await close();
    const changed=await compare(9,2,digest);
    assert.match(changed,/冲突/);assert.match(changed,/与旧报告内容不符/);
    assert.match(await text('#reconciled'),/Δ = 1 /);await close();
    const prior=read(3,5,'--prior-review',digest),next=read(9,11,'--prior-review',digest);
    assert.deepEqual(prior.history.windows,[{start:5,stop:6}]);
    assert.deepEqual(prior.history.sources.map(x=>[x.version,x.needs_recheck,x.withdrawn]),[[3,true,false],[3,true,true]]);
    assert.deepEqual([next.delta,next.history.prior,next.history.joint,next.sides[1].verdict],['1','different_content',true,'conflict']);
    assert.equal(next.review_sha256,undefined);
    const replay=command('check-impact',packet,tables[0][0],tables[1][0],'--expect-sha256',digest,'--approve','--approve-cross');
    assert.deepEqual([replay.delta,replay.current_status],['0','unknown']);
    assert.deepEqual(await readFile(db),before);assert.deepEqual(await readFile(packet),original);
    for(const [path,bytes] of tables)assert.equal(await readFile(path,'utf8'),bytes);
    assert.deepEqual(await readdir(downloads),['verid-cross.json']);
    console.log('PASS two revisions per source, historical withdrawal, current conflict, immutable old report',digest);return;
  }
  if(['lab','brief'].includes(process.env.VERID_IMPACT)){
    const left=join(folder,'scale.csv'),right=join(folder,'gauge.csv'),cal=join(folder,'checks.csv');
    await writeFile(left,'order,gap,note\nA,1,synthetic-path/plot\nB,2,unused\nC,3,unused\n');
    await writeFile(right,'order,gap\nC,30\nA,13\nB,20\n');
    await upload(left);await record('2',false,2,0,6);
    await tab('files');await upload(right);await record('21',false,2,0,5);
    const frozen=await readFile(db);
    await inspect(3);
    const prepare=async(action='prepare-lab')=>{
      await act('reconcile');await select('right',1);await select('matchKey',1);
      await click('[name=consent]');await confirm();await find('#scale');
      await click('[name=consent]');await confirm();
      await until(async()=>/Δ = 1\/10/.test(await text('#reconciled')),'comparison');
      await confirm();await find('#impact-json');
      assert.doesNotMatch(await text('#impact-json'),/synthetic-path|scale\.csv|gauge\.csv/);
      await act(action);await find('#calibration-schema');
    };
    await prepare();
    const [header,a,b]=(await text('#calibration-schema')).split('\n');
    const csv=[header,a+'2026-01-02,2026-01-01,2026-01-03,1,1,0',
      b+'2026-02-01,2026-01-01,2026-01-03,10,12,1'].join('\n');
    const wrong=join(folder,'wrong.csv');
    await writeFile(wrong,csv.replace('right,','left,'));
    await writeFile(cal,csv);
    await attach([wrong],'[name=calibration]');await click('[name=approve]');await confirm();
    await until(async()=>/绑定不匹配/.test(await text('#dialog-error')),'binding');
    const preview=async()=>{
      await attach([cal],'[name=calibration]');
      assert.equal(await expression('document.querySelector("[name=approve]").checked'),false);
      await click('[name=approve]');await confirm();await find('#lab-digest');
      assert.match(await text('#calibration-result'),/超出校准有效期/);
    };
    await preview();
    const scope=await text('#lab-scope');
    assert.match(scope,/未加密/);assert.match(scope,/未选列/);assert.match(scope,/Δ = 1\/10/);
    assert.doesNotMatch(scope,/synthetic-path|scale\.csv|gauge\.csv/);
    for(const source of [left,right]){
      const bytes=await readFile(source);
      assert.ok(scope.includes(createHash('sha256').update(bytes).digest('hex')));
      assert.ok(scope.includes(bytes.length+' B'));
    }
    const count=apiCount();
    await click('[name=approve]');await confirm();assert.equal(apiCount(),count);
    await click('[name=fullScope]');await click('[name=approve]');await click('[name=fullScope]');
    assert.equal(await expression('document.querySelector("[name=approve]").checked'),false);
    await close();assert.deepEqual(await readdir(downloads),[]);
    await prepare();await preview();await click('[name=fullScope]');
    const digest=await text('#lab-digest');
    await click('[name=approve]');await confirm();await completedDownload('verid-measurement.json');
    assert.deepEqual(await readFile(db),frozen);
    const file=join(downloads,'verid-measurement.json');
    const raw=await readFile(file,'utf8'),doc=JSON.parse(raw);
    assert.doesNotMatch(raw,/scale\.csv|gauge\.csv|checks\.csv|synthetic-path/);
    assert.ok(!raw.includes(folder)&&!raw.includes(JSON.stringify(folder).slice(1,-1)));
    for(const [i,path] of [left,right].entries())
      assert.deepEqual(Buffer.from(doc.originals[i],'base64'),await readFile(path));
    assert.match(Buffer.from(doc.originals[0],'base64').toString(),/synthetic-path/);
    if(process.env.VERID_IMPACT==='brief'){
      const briefPreview=async(second=false)=>{
        await prepare('prepare-brief');
        await attach([cal],'[name=calibration]');
        await click('[name=approve]');await confirm();
        await until(async()=>/至少选择/.test(await text('#dialog-error')),'no automatic flags');
        await click('[name=rows_differ]');await click(second?'[name=statistic_differs]':'[name=calibration_warning]');
        assert.equal(await expression('document.querySelector("[name=approve]").checked'),false);
        await click('[name=approve]');await confirm();await find('#brief-json');
        assert.equal(await text('#brief-json'),second?
          '{"flags":{"rows_differ":true,"statistic_differs":true},"format":"verid-measurement-brief/1"}':
          '{"flags":{"calibration_warning":true,"rows_differ":true},"format":"verid-measurement-brief/1"}');
      };
      await briefPreview();await close();
      assert.deepEqual(await readdir(downloads),['verid-measurement.json']);
      await briefPreview();await screenshot('brief-review');
      const name=await text('#brief-name'),anchor=await text('#brief-digest'),shown=await text('#brief-json');
      await click('[name=approve]');await confirm();await completedDownload(name);
      const brief=join(downloads,name);
      assert.equal(await readFile(brief,'utf8'),shown);
      assert.deepEqual(await readFile(db),frozen);
      const args=['check-brief',brief,'--expect-sha256',anchor,'--approve'];
      assert.equal(command(...args).replayed,false);
      await briefPreview(true);
      const nextName=await text('#brief-name'),nextHash=await text('#brief-digest');
      await click('[name=approve]');await confirm();await completedDownload(nextName);
      const second=join(downloads,nextName);
      assert.equal(createHash('sha256').update(await readFile(second)).digest('hex'),nextHash);
      assert.deepEqual(command(...args,'--compare-brief',second,nextHash).scope.added,['statistic_differs']);
      await inspect(5);await toggle('withdrawn after brief');
      const result=command(...args,'--package',file,'--package-sha256',digest,'--approve-originals');
      assert.equal(result.replayed,true);assert.equal(result.current_status,'unknown');
      assert.equal(await readFile(file,'utf8'),raw);assert.equal(await readFile(brief,'utf8'),shown);
      assert.equal(await readFile(cal,'utf8'),csv);
      for(const [i,path] of [left,right].entries())assert.deepEqual(Buffer.from(doc.originals[i],'base64'),await readFile(path));
      out.push(brief,anchor,'brief',file,digest,second,nextHash);
      console.log('PASS minimal preview cancel, exact export, withdrawal, full bytes retained',anchor);return;
    }
    const series=[csv,csv.replace('right,','left,'),csv.split('\n').slice(0,2).join('\n'),
      csv.replace('2026-02-01','2026-01-03').replace('10,12,1','10,11,1')];
    const paths=[cal];
    for(const [i,content] of series.entries()){
      if(i){
        const dir=join(folder,'revision'+i);await mkdir(dir);
        paths.push(join(dir,'checks.csv'));await writeFile(paths[i],content);
      }
      await tab('files');await upload(paths[i]);
      await until(()=>expression('!document.querySelector("dialog[open]")'),'calibration import');
    }
    await inspect(5);await toggle('withdrawn after download');
    await inspect(5);await toggle('reinstated for independent check');
    const frozenHistory=await readFile(db);
    await restart(true);await inspect(3);await act('reconcile');
    await select('right',1);await select('matchKey',1);
    const index=await expression('Array.from(document.querySelector("[name=calFile]").options).findIndex(x=>x.value==="9")');
    assert.ok(index>0);await select('calFile',index);
    await click('[name=calConsent]');await type('[name=priorPackage]',digest);
    assert.equal(await expression('document.querySelector("[name=calConsent]").checked'),false);
    const n=apiCount();await click('[name=consent]');await confirm();assert.equal(apiCount(),n);
    await click('[name=calConsent]');await click('[name=consent]');await confirm();await find('#scale');
    await click('[name=consent]');await confirm();await find('#cal-history');
    const view=await text('#cal-history');
    for(const term of ['F6 v1','F7 v2','F8 v3','F9 v4','测量日不在有效期内','超出容差','缺少校准依据',
      '版本或单位不符','日期及容差相符','撤回','恢复','旧报告不能直接沿用','测量日已变更'])
      assert.ok(view.includes(term),term);
    assert.match(view,/旧整包摘要 · F6/);
    assert.match(await text('#reconciled'),/Δ = 1\/10/);
    await close();
    const historyArgs=['reconcile','--data-dir',data,'--study','1','--left','3','--right','5','--key-column','1',
      '--approve','--calibration-file','9','--prior-package',digest];
    assert.throws(()=>command(...historyArgs),e=>e.status===2);
    const full=[...historyArgs,'--approve-calibrations'];
    const trace=command(...full,'--confirm-conversion',command(...full).conversion.digest);
    const timeline=trace.history.calibrations;
    assert.deepEqual(timeline.prior_matches,[6]);
    assert.deepEqual([timeline.baseline,timeline.measurement_date_changed,timeline.records[3].changed_dates],[6,true,['right']]);
    assert.deepEqual(timeline.records.map(v=>v.status),['warning','calibration_binding','calibration_missing','within_limits']);
    assert.deepEqual(timeline.intervals.slice(-3).map(v=>v.joint),[true,false,true]);
    assert.equal(trace.review_sha256,undefined);
    for(const [i,path] of paths.entries())assert.equal(await readFile(path,'utf8'),series[i]);
    assert.equal(await readFile(file,'utf8'),raw);
    assert.deepEqual(await readFile(db),frozenHistory);
    assert.deepEqual(await readdir(downloads),['verid-measurement.json']);
    console.log('PASS four calibration revisions, approved digest reconstruction, withdrawal and restoration');
    const before=await readFile(db),args=['check-lab',file,'--expect-sha256',digest];
    assert.throws(()=>command(...args),e=>e.status===2);
    const result=command(...args,'--approve');
    assert.deepEqual([result.review.delta,result.current_status,result.checks[1].issues],
      ['1/10','unknown',['outside_window','outside_tolerance']]);
    assert.deepEqual(await readFile(db),before);
    await restart();
    const revisedLeft=join(other,'scale.csv'),revisedRight=join(other,'gauge.csv'),freshCal=join(other,'checks.csv');
    const changed=['order,gap,note\nC,3.5,unused\nA,0.5,unused\nB,2,unused\n','order,gap\nC,36\nA,15\nB,21\n'];
    const hashOf=x=>createHash('sha256').update(x).digest('hex');
    const freshCSV=[header,'left,'+hashOf(changed[0])+',2,cm,2026-01-02,2026-01-01,2026-01-03,1,1,0',
      'right,'+hashOf(changed[1])+',2,mm,2026-02-01,2026-01-01,2026-02-03,10,11,1'].join('\n');
    for(const [i,path] of [revisedLeft,revisedRight,freshCal].entries()){
      await writeFile(path,i<2?changed[i]:freshCSV);
      await tab('files');await upload(path);
      await until(()=>expression('!document.querySelector("dialog[open]")'),'revision');
      if(i<2)await record(i?'24':'2',false,2,0,i?5:6);
    }
    await inspect(5);await toggle('prior claim withdrawn');
    await restart(true);
    const snapshot=await readFile(db);
    const renew=async()=>{
      await inspect(3);await act('reconcile');await select('right',1);await select('matchKey',1);
      const pos=await expression('Array.from(document.querySelector("[name=calFile]").options).findIndex(x=>x.value==="16")');
      assert.ok(pos>0);await select('calFile',pos);await type('[name=priorPackage]',digest);
      await click('[name=calConsent]');await click('[name=consent]');await confirm();await find('#scale');
      await click('[name=consent]');await confirm();await find('#cal-history');
      assert.match(await text('#pair-history'),/旧声明|已撤回/);
      await act('renew');await select('left',1);await select('right',1);
      await click('[name=consent]');await confirm();await find('#scale');
      await click('[name=consent]');await confirm();await find('#renewal-diff');
      const view=await text('#renewal-diff');
      assert.match(view,/旧声明已撤回/);assert.match(view,/1\/10 → 2\/5 · 变化量 3\/10/);
      assert.match(view,/原件已改变/);assert.match(view,/校准字段改变/);
    };
    await renew();await click('[name=fullScope]');await click('[name=approve]');
    const count2=apiCount();await confirm();assert.equal(apiCount(),count2);await close();
    assert.deepEqual(await readdir(downloads),['verid-measurement.json']);
    await renew();
    const newName=await text('#renewal-name'),newDigest=await text('#lab-digest');
    assert.equal(await expression('document.querySelector("[name=linkMode]").value'),'');
    await select('linkMode',2);
    assert.match(newName,/^verid-reviewed-[0-9a-f-]+\.json$/);
    await click('[name=changes]');await click('[name=fullScope]');await click('[name=approve]');
    await confirm();await completedDownload(newName);
    const newer=join(downloads,newName);
    assert.equal(hashOf(await readFile(newer)),newDigest);
    const compare=['check-lab',newer,'--approve','--expect-sha256',newDigest,'--previous',file,'--previous-sha256',digest];
    assert.throws(()=>command(...compare),e=>e.status===2);
    const both=command(...compare,'--approve-previous');
    assert.deepEqual([both.changes.delta_change,both.changes.sides[0].value_change,both.changes.sides[0].bytes_changed],['3/10','0',true]);
    assert.equal(await readFile(file,'utf8'),raw);assert.deepEqual(await readFile(db),snapshot);
    for(const [i,path] of [revisedLeft,revisedRight,freshCal].entries())
      assert.equal(await readFile(path,'utf8'),i<2?changed[i]:freshCSV);
    for(const [i,path] of [left,right].entries())assert.deepEqual(await readFile(path),Buffer.from(doc.originals[i],'base64'));
    assert.equal(await readFile(cal,'utf8'),csv);
    await find('#link-name');
    const linkName=await text('#link-name'),linkDigest=await text('#link-digest');
    const linkPath=join(downloads,linkName);
    assert.equal((await readdir(downloads)).length,2);
    await click('[name=approve]');await confirm();await completedDownload(linkName);
    assert.equal(hashOf(await readFile(linkPath)),linkDigest);
    const check=['check-link',linkPath,'--expect-sha256',linkDigest,'--approve'];
    assert.deepEqual(command(...check).missing,['parent','child']);
    assert.equal(command(...check,'--parent',file,'--child',newer,'--approve-originals').changes.delta_change,'3/10');
    assert.deepEqual(await readFile(db),snapshot);
    out.push(file,digest,'lab',newer,newDigest,linkPath,linkDigest);
    console.log('PASS approved revision, cancel, save separately, exact comparison',digest,newDigest);return;
  }
  if(process.env.VERID_IMPACT==='exchange'){
    const left=join(folder,'clock.csv'),right=join(folder,'logger.xlsx');
    await writeFile(left,'trial,duration\nT1,1.1\nT2,1.2\nT3,1.3\n');
    execFileSync(python,[...flags,'-B','-X','utf8','-c',[
      'from pathlib import Path','import sys','from verid import fixtures',
      'fixtures._HEADERS=("memo","trial","duration","other")',
      'fixtures._ROWS=[("not-shared",k,str(v),"omit") for k,v in [("T3",1300),("T1",1130),("T2",1200)]]',
      'Path(sys.argv[1]).write_bytes(fixtures._workbook())'
    ].join('\n'),right],{windowsHide:true});
    await upload(left);await record('1.2',false,2,0,4);
    await tab('files');await upload(right);await record('1200',false,3,0,3);
    const frozen=await readFile(db);
    await inspect(3);
    const review=async()=>{
      await act('reconcile');await select('right',1);await select('matchKey',1);
      await click('[name=consent]');await confirm();await find('#scale');
      assert.match(await text('#scale'),/时间 · ms → s/);
      await click('[name=consent]');await confirm();
      await until(async()=>/Δ = 1\/100/.test(await text('#reconciled')),'scaled mean');
      await confirm();await find('#impact-json');
    };
    await review();await click('[name=approve]');await close();
    assert.deepEqual(await readdir(downloads),[]);
    await review();
    const digest=await text('#impact-hash'),json=await text('#impact-json');
    assert.doesNotMatch(json,/clock|logger|T1|not-shared|study|revision|duration|trial|withdrawn/);
    await click('[name=approve]');await confirm();await completedDownload('verid-cross.json');
    const report=join(downloads,'verid-cross.json');
    assert.equal(await readFile(report,'utf8'),json);
    assert.deepEqual(await readFile(db),frozen);
    await inspect(5);await toggle('previous copy');
    const before=await readFile(db),args=['check-impact',report,left,right,'--approve','--expect-sha256',digest];
    assert.throws(()=>command(...args),e=>e.status===2);
    const r=command(...args,'--approve-cross');
    assert.deepEqual([r.current_status,r.delta,r.differences],['unknown','1/100',[[2,3,'3/100']]]);
    assert.deepEqual(await readFile(db),before);
    out.push(report,digest,left,right);
    console.log('PASS approved seconds/ms exchange, cancelled preview, later withdrawal and independent CLI');return;
  }
  if(process.env.VERID_IMPACT==='scale'){
    const csv=join(folder,'strips.csv'),xlsx=join(folder,'caliper.xlsx');
    await writeFile(csv,'strip,length\nP,1\nQ,2\nR,3\n');
    execFileSync(python,[...flags,'-B','-X','utf8','-c',[
      'from pathlib import Path','import sys','from verid import fixtures',
      'fixtures._HEADERS=("memo","strip","length","other")',
      'fixtures._ROWS=[("omit",k,str(v),"omit") for k,v in [("R",30),("P",12),("Q",20)]]',
      'Path(sys.argv[1]).write_bytes(fixtures._workbook())'
    ].join('\n'),xlsx],{windowsHide:true});
    await upload(csv);await record('2/3');
    await tab('files');await upload(xlsx);await record('200/3',false,3,2,5);
    const args=['reconcile','--data-dir',data,'--study','1','--left','3','--right','5','--key-column','1','--approve'];
    const preview=async()=>{
      await act('reconcile');await select('right',1);await select('matchKey',1);
      await click('[name=consent]');await confirm();await find('#scale');
      const view=await text('#reconciled');
      assert.match(view,/文件单位未知[\s\S]*200\/3 → 488\/9 mm² · 冲突[\s\S]*长度 · mm → cm[\s\S]*× 1\/10 · 统计量 × 1\/100/);
      assert.doesNotMatch(view,/Δ =/);
      assert.equal(await expression('document.querySelector("[name=consent]").checked'),false);
      await click('#scale summary');
      return text('#scale-digest');
    };
    await inspect(3);
    const initial=await preview(),n=apiCount();
    await click('[name=consent]');await close();assert.equal(apiCount(),n);
    assert.equal(command(...args).conversion.digest,initial);
    await inspect(5);await toggle('recheck instrument');
    const frozen=await readFile(db);
    await restart(true);await inspect(3);
    const digest=await preview();
    assert.notEqual(digest,initial);
    assert.throws(()=>command(...args,'--confirm-conversion',initial),e=>e.status===2);
    await click('[name=consent]');await confirm();
    await until(async()=>/Δ =/.test(await text('#reconciled')),'scaled comparison');
    assert.match(await text('#reconciled'),/仅历史核对[\s\S]*488\/9 × 1\/100 = 122\/225 cm²[\s\S]*Δ = -28\/225 cm²[\s\S]*2→3 \(1\/5\)/);
    await screenshot('scaled');await close();
    const r=command(...args,'--confirm-conversion',digest);
    assert.deepEqual([r.conversion.applied,r.delta,r.differences],[true,'-28/225',[[2,3,'1/5']]]);
    assert.deepEqual(await readFile(db),frozen);assert.deepEqual(await readdir(downloads),[]);
    console.log('PASS cm and mm, squared factors, cancelled preview, withdrawal, stale consent, exact GUI/CLI');return;
  }
  if(process.env.VERID_IMPACT==='cross'){
    const csv=join(folder,'field.csv'),xlsx=join(folder,'office.xlsx'),later=join(other,'field.csv');
    await writeFile(csv,'gauge,height\nA,12\nB,15\nC,18\nD,21\n');
    await writeFile(later,'gauge,height\nA,12\nB,15\nC,18\nD,24\n');
    execFileSync(python,[...flags,'-B','-X','utf8','-c',[
      'from pathlib import Path','import sys','from verid import fixtures',
      'fixtures._HEADERS=("memo","gauge","height","other")',
      'fixtures._ROWS=[("private-marker",k,str(v),"omit") for k,v in [("C",18),("A",15),("D",21),("B",12)]]',
      'Path(sys.argv[1]).write_bytes(fixtures._workbook())'
    ].join('\n'),xlsx],{windowsHide:true});
    await upload(csv);await record('45/4');
    await tab('files');await upload(xlsx);await record('45/4',false,3);
    const compare=async cancel=>{
      await act('reconcile');await select('right',1);await click('[name=consent]');await select('matchKey',1);
      assert.equal(await expression('document.querySelector("[name=consent]").checked'),false);
      if(cancel){const n=apiCount();await close();assert.equal(apiCount(),n);return;}
      await click('[name=consent]');await confirm();await find('#reconciled');
      const view=await text('#reconciled');
      assert.match(view,/Δ = 0[\s\S]*C1 → C2[\s\S]*统计值相同，但逐行不一致[\s\S]*2→3 \(3\), 3→5 \(-3\)/);
      assert.doesNotMatch(view,/private-marker|omit/);
      return view;
    };
    const args=['reconcile','--data-dir',data,'--study','1','--left','3','--right','5','--key-column','1','--approve'];
    await inspect(3);await compare(true);
    assert.doesNotMatch(await compare(false),/仅历史核对/);await close();
    const first=command(...args);
    assert.deepEqual(first.differences,[[2,3,'3'],[3,5,'-3']]);
    await inspect(5);await toggle('superseded copy');
    await tab('files');await upload(later);
    await until(()=>expression('!document.querySelector("dialog[open]")'),'later source');
    const frozen=await readFile(db);
    await restart(true);await inspect(3);
    assert.match(await compare(false),/仅历史核对[\s\S]*当前为 F7[\s\S]*已撤销/);
    await screenshot('cross-source');await close();
    const last=command(...args);
    assert.equal(last.historical,true);assert.deepEqual(last.differences,first.differences);
    assert.deepEqual(await readFile(db),frozen);assert.deepEqual(await readdir(downloads),[]);
    console.log('PASS cross-source CSV/XLSX equal variance, swapped measurements, historical reopen, no downloads');return;
  }
  if(process.env.VERID_IMPACT==='dual'){
    const first=join(folder,'repeat.xlsx'),second=join(other,'repeat.xlsx');
    execFileSync(python,[...flags,'-B','-X','utf8','-c',[
      'from pathlib import Path','import sys','from verid import fixtures',
      'fixtures._HEADERS=("memo","site","span","other")',
      'for i,target in enumerate(sys.argv[1:]):',
      '    fixtures._ROWS=[("omit-"+str(i),key,str(v),"note") for key,v in [("C",18),("A",22),("B",20)]]',
      '    Path(target).write_bytes(fixtures._workbook())'
    ].join('\n'),first,second],{windowsHide:true});
    const before=await readFile(first),body=await readFile(second);
    await upload(source);await record('20',false,2,0);await tab('files');await record('3',false,2,2);
    await tab('files');await upload(first);await record('8',false,3,1);
    await restart(true);await inspect(3);
    let frozen=await readFile(db);
    const preview=async full=>{
      await act('lineage');await select('peer',1);await select('extra',1);
      await click('[name=source]');await click('[name=numbers]');
      if(full){
        await click('[name=sourceB]');await click('[name=numbersB]');
        await click('[name=approveB]');await click('[name=consent]');
        await type('[name=keyA]','1');await type('[name=keyB]','2');
        assert.equal(await expression('document.querySelector("[name=approveB]").checked||document.querySelector("[name=consent]").checked'),false);
      }
      await click('[name=approveB]');await click('[name=consent]');await confirm();await find('#lineage-json');
      const doc=JSON.parse(await text('#lineage-json'));
      assert.match(await text('#dual-keys'),full?/唯一键集合相同/:/关系未知/);
      assert.equal(doc.A.length,8);assert.equal(doc.B.length,5);
      assert.doesNotMatch(JSON.stringify(doc),/draw\.csv|repeat\.csv|omit-|site|station|memo/);
      if(!full)assert.doesNotMatch(JSON.stringify(doc.B),/sha256|verdict|divisor|#exact/);
    };
    await preview(false);await close();assert.deepEqual(await readdir(downloads),[]);
    assert.deepEqual(await readFile(db),frozen);
    await preview(true);await click('[name=consent]');
    // Change only a note through the ordinary import service on this disposable study.
    execFileSync(python,[...flags,'-B','-X','utf8','-c',[
      'import sys','from pathlib import Path','from tests.test_service import upload','from verid.service import perform',
      'db,src=map(Path,sys.argv[1:])',
      'rev=perform(db,"state",dict(study=1),readonly=True)["revision"]',
      'perform(db,"import",dict(study=1,revision=rev,files=[upload(src.name,src.read_bytes(),unit="cm")]))'
    ].join('\n'),db,second],{windowsHide:true,timeout:30000});
    frozen=await readFile(db);await confirm();await until(async()=>Boolean(await text('#dialog-error')),'XLSX revision blocked');
    assert.match(await text('#dialog-error'),/已取消本次授权/);
    assert.equal(await text('#lineage-json'),'');assert.deepEqual(await readdir(downloads),[]);
    assert.deepEqual(await readFile(db),frozen);await close();
    await restart();await tab('files');await click('.pick-file[data-id="7"]');await find('#preview table');
    assert.match(await text('.detail .eyebrow'),/^F7 · XLSX · V2$/i);
    await record('8',false,3,1,0);
    await restart(true);await inspect(3);frozen=await readFile(db);
    await preview(true);const hash=await text('#lineage-digest');
    await click('[name=consent]');await confirm();await completedDownload('verid-two-tables.json');
    const path=join(downloads,'verid-two-tables.json');
    assert.equal(createHash('sha256').update(await readFile(path)).digest('hex'),hash);
    await restart(true);await tab('audit');
    await compatibility(path,source);
    for(const [i,file] of [[1,source],[2,second]]){
      await act('open-lineage');await attach([path],'[name=manifest]');await type('[name=digest]',hash);
      await click('[name=approve]');await confirm();await find('#dual-review');
      assert.match(await text('#dual-review'),/20 → 20[\s\S]*3 → 8\/3[\s\S]*8 → 4/);
      await select('slot',i);
      if(i===2){
        await attach([first],'[name=original]');await click('[name=approve]');await confirm();
        await until(async()=>Boolean(await text('#dialog-error')),'reject swapped originals');
        assert.match(await text('#dialog-error'),/不匹配/);
      }
      await attach([file],'[name=original]');await click('[name=approve]');await confirm();await find('#lineage-state');
      assert.match(await text('#lineage-state'),i===1?/A · 两项/:/B · 一项/);
      assert.match(await text('#manifest-format'),i===1?/verid-two-tables\/1.*A$/:/verid-two-tables\/1.*B$/);await close();
    }
    assert.deepEqual(await readFile(db),frozen);assert.equal(await readFile(source,'utf8'),raw);
    assert.deepEqual(await readFile(first),before);assert.deepEqual(await readFile(second),body);
    console.log('PASS CSV mean 20, population 8/3, XLSX sample 4, keys, renewed approval, stale original refused',hash);return;
  }
  if(process.env.VERID_IMPACT==='lineage-switch'){
    await upload(source);await record('20',false,2,0);
    await tab('files');await record('3',false,2,2);
    await restart(true);await inspect(3);
    const preview=async mode=>{
      await act('lineage');await select('peer',1);
      if(mode)await click('[name='+mode+']');
      await click('[name=consent]');await confirm();await find('#lineage-json');
      const body=await text('#lineage-json');
      assert.doesNotMatch(body,/omit-|draw\.csv|notes|local synthetic|site|length|originLabel|private-marker/);
      return body;
    };
    const old=await preview('numbers');
    assert.match(old,/8\/3/);assert.doesNotMatch(old,/sha256|columnIndex/);
    await click('[name=consent]');
    // A second authorized writer changes only a notes cell in this ephemeral synthetic study.
    const revised=join(other,'draw.csv'),next=raw.replace('omit-C','private-marker');
    await writeFile(revised,next);
    execFileSync(python,[...flags,'-B','-X','utf8','-c',[
      'import sys','from pathlib import Path','from tests.test_service import upload','from verid.service import perform',
      'db,src=map(Path,sys.argv[1:])',
      'rev=perform(db,"state",dict(study=1),readonly=True)["revision"]',
      'perform(db,"import",dict(study=1,revision=rev,files=[upload(src.name,src.read_bytes(),unit="cm")]))'
    ].join('\n'),db,revised],{windowsHide:true,timeout:30000});
    const updated=await readFile(db);
    await confirm();await until(async()=>Boolean(await text('#dialog-error')),'revision refusal');
    assert.match(await text('#dialog-error'),/已修改|changed/);
    assert.deepEqual(await readdir(downloads),[]);
    assert.deepEqual(await readFile(db),updated);
    assert.equal(await expression('document.querySelector("dialog [name=consent]").checked'),false,'stale approval survived replacement');
    assert.equal(await expression('document.querySelector("#confirm").disabled'),true);
    assert.equal(await text('#lineage-json'),'');assert.equal(await text('#lineage-digest'),'');
    await close();await restart();await inspect(3);
    assert.equal(await expression('!!document.querySelector("[data-action=lineage]")'),false);
    // The replacement declares cm, so it has one locked unit option.
    await tab('files');await record('20',false,2,0,0);
    await tab('files');await record('3',false,2,2,0);
    await restart(true);await inspect(6);
    const frozen=await readFile(db);
    const minimal=await preview('');
    assert.doesNotMatch(minimal,/sha256|columnIndex|verdict|8\/3|divisor|rows|unit|#exact/);
    await close();assert.deepEqual(await readdir(downloads),[]);
    const body=await preview('source'),hash=await text('#lineage-digest');
    assert.ok(body.includes(createHash('sha256').update(next).digest('hex')));
    assert.ok(!body.includes(createHash('sha256').update(raw).digest('hex')));
    assert.doesNotMatch(body,/verdict|8\/3|divisor|rows|unit|#exact/);
    await click('[name=consent]');await confirm();await completedDownload('verid-lineage.jsonld');
    await restart(true);await inspect(6);
    const saved=await readFile(join(downloads,'verid-lineage.jsonld'));
    assert.equal(saved.toString(),body);assert.equal(createHash('sha256').update(saved).digest('hex'),hash);
    assert.deepEqual(await readFile(db),frozen);
    assert.equal(await readFile(source,'utf8'),raw);assert.equal(await readFile(revised,'utf8'),next);
    console.log('PASS changed notes invalidate old consent, new source only, unchanged read-only reopen',hash);return;
  }
  if(process.env.VERID_IMPACT==='lineage'){
    await upload(source);await record('20',false,2,0);
    await tab('files');await record('3',false,2,2);
    await restart(true);await inspect(3);
    const frozen=await readFile(db);
    await act('lineage');await select('peer',1);await click('[name=consent]');await confirm();
    await find('#lineage-json');
    assert.doesNotMatch(await text('#lineage-json'),/sha256|exact"|verdict|omit-|draw.csv/);
    await close();assert.deepEqual(await readdir(downloads),[]);
    await act('lineage');await select('peer',1);await click('[name=consent]');await click('[name=source]');
    assert.equal(await expression('document.querySelector("dialog [name=consent]").checked'),false);
    await click('[name=numbers]');await click('[name=consent]');await confirm();await find('#lineage-json');
    const view=await text('#lineage-json'),hash=await text('#lineage-digest');
    assert.ok(view.includes(createHash('sha256').update(raw).digest('hex')));
    assert.match(view,/8\/3/);assert.match(view,/conflict/);assert.doesNotMatch(view,/omit-|draw.csv|notes/);
    await screenshot('lineage');await click('[name=consent]');await confirm();
    await completedDownload('verid-lineage.jsonld');
    const result=await readFile(join(downloads,'verid-lineage.jsonld'));
    assert.equal(result.toString(),view);assert.equal(createHash('sha256').update(result).digest('hex'),hash);
    assert.equal(await readFile(source,'utf8'),raw);assert.deepEqual(await readFile(db),frozen);
    out.push(join(downloads,'verid-lineage.jsonld'),hash,'lineage',source);
    console.log('PASS lineage preview cancel, renewed approval, exact local download, unchanged DB and original',hash);return;
  }
  if(process.env.VERID_IMPACT==='shared'){
    const original=join(folder,'survey.csv'),comparison=join(other,'survey.csv');
    await writeFile(original,'station,span,depth\nP,2,7\nQ,4,8\nR,6,9\nS,8,10\n');
    await writeFile(comparison,'station,span,depth\nS,9,10\nP,1,7\nR,6,NA\nQ,4,8\n');
    await upload(original);
    await record('5',false,2,0);
    await tab('files');await record('5',false,2,2);
    await tab('files');await record('20/3',false,2,1);
    await toggle('history only');
    await tab('files');await record('8.5',false,3,0);
    await tab('files');await upload(comparison);
    await until(()=>expression('!document.querySelector("dialog[open]")'),'second version');
    const before=await readFile(db);
    await restart(true);await inspect(3);
    await act('impact');await find('#shared-selection');
    const count=apiCount();
    assert.equal(await expression('document.querySelectorAll("[name=also]:checked").length'),0);
    await click('[name=consent]');await click('[name=also][value="4"]');
    assert.equal(await expression('document.querySelector("[name=consent]").checked'),false);
    await close();assert.equal(apiCount(),count); // cancelling never starts a trial
    await act('impact');await select('pairKey',1);
    for(const id of [4,5,7])await click('[name=also][value="'+id+'"]');
    await click('[name=assume]');await click('[name=consent]');await confirm();
    await find('#shared-results');
    const card=i=>'#shared-results [data-stat="'+i+'"]';
    assert.match(await text(card(3)),/算术均值[\s\S]*Δ = 0[\s\S]*统计值不变/);
    assert.match(await text(card(4)),/总体方差[\s\S]*17\/2[\s\S]*Δ = 7\/2[\s\S]*核对结论改变/);
    assert.match(await text(card(5)),/已撤销[\s\S]*34\/3[\s\S]*分母 3/);
    assert.match(await text(card(7)),/非数值/);
    assert.deepEqual(await expression('Array.from(document.querySelectorAll("[name=onlyStat]"),x=>[x.value,x.checked])'),[['3',false],['4',false]]);
    await click(card(3)+' summary');assert.match(await text(card(3)),/2→3, 5→2/);
    await click(card(7)+' summary');assert.match(await text(card(7)),/数值行号 · 4/);
    await screenshot('shared-source');
    await click('[name=onlyStat][value="3"]');await confirm();await find('#impact-json');
    assert.match(await text('#preview-claim'),/Z3 .*Δ = 0/);
    await click('[name=approve]');await close();assert.deepEqual(await readdir(downloads),[]);
    await act('impact');await select('pairKey',2);
    assert.equal(await expression('document.activeElement.value'),'3');
    await click('[name=also][value="7"]');
    await click('[name=assume]');await click('[name=consent]');await confirm();
    await find('#shared-results');
    assert.match(await text(card(7)),/键无法用于本声明/);
    assert.doesNotMatch(await text(card(3)),/键无法用于本声明/);
    await close();
    const args=['impact','--data-dir',data,'--study','1','--stat','3','--current','8','--approve','--key-column','1','--assume-unit'];
    const r=command(...args,'--also','4','--also','5','--also','7');
    assert.deepEqual(r.results.map(x=>x.trial?.value??x.blocked),['5','17/2','34/3','number']);
    assert.equal(r.results[2].withdrawn,true);
    assert.equal(command(...args,'--also','4').results.length,2);
    assert.deepEqual(await readFile(db),before);assert.deepEqual(await readdir(downloads),[]);
    await act('impact');await select('pairKey',1);
    for(const id of [4,5,7])await click('[name=also][value="'+id+'"]');
    await click('[name=assume]');await click('[name=consent]');await confirm();await find('#shared-results');
    await click('[name=onlyStat][value="4"]');await confirm();await find('#impact-json');
    assert.match(await text('#preview-claim'),/Z4 .*Δ = 7\/2/);
    const digest=await text('#impact-hash'),json=await text('#impact-json');
    assert.equal(digest,r.results[1].review_sha256);
    assert.doesNotMatch(json,/station|survey|depth|span|history only|study|revision|arithmetic-mean|sample-variance|withdrawn/);
    await click('[name=approve]');await confirm();await completedDownload('verid-impact.json');
    const report=join(downloads,'verid-impact.json');
    assert.equal(await readFile(report,'utf8'),json);
    const result=command('check-impact',report,original,comparison,'--expect-sha256',digest,'--approve');
    assert.deepEqual([result.delta,result.current_status,result.ledger_checked],['7/2','unknown',false]);
    assert.deepEqual(await readFile(db),before);assert.deepEqual(await readdir(downloads),['verid-impact.json']);
    out.push(report,digest,original,comparison);
    console.log('PASS shared table: unchanged mean, two variance methods, withdrawn history, blocked depth, explicit subset');return;
  }
  if(process.env.VERID_IMPACT==='workbook'){
    const a=join(folder,'review.xlsx'),b=join(other,'review.xlsx');
    execFileSync(python,[...flags,'-B','-X','utf8','-c',[
      'from pathlib import Path','import sys','from verid import fixtures',
      'fixtures._HEADERS=("id","memo","length","other")',
      'for target, rows in zip(sys.argv[1:], [[("001",10),("1",14),("K",18)],[("K",18),("001",10),("1",14),("N",22)]]):',
      '    fixtures._ROWS=[(k,"omit",str(v),"note") for k,v in rows]',
      '    Path(target).write_bytes(fixtures._workbook())'
    ].join('\n'),a,b],{windowsHide:true});
    await upload(a);await record('16',false,3,1);await tab('files');await upload(b);
    await until(()=>expression('!document.querySelector("dialog[open]")'),'workbook imported');
    await inspect(3);
    const frozen=await readFile(db);
    await act('impact');await select('pairKey',1);await click('[name=assume]');
    await click('[name=consent]');await confirm();await find('#pair-result summary');
    await click('#pair-result summary');
    assert.match(await text('#impact-result'),/配对数值变化 \(0\)[\s\S]*2→3, 3→4, 4→2[\s\S]*80\/3 · n=4 · 分母 3[\s\S]*Δ = 32\/3/);
    await screenshot('key-workbook');await close();
    const r=command('impact','--data-dir',data,'--study','1','--stat','3','--current','4','--approve','--assume-unit','--key-column','1');
    assert.deepEqual([r.trial.value,r.mapping.added,r.mapping.removed,r.mapping.changed],['80/3',[5],[],[]]);
    assert.deepEqual(await readFile(db),frozen);assert.deepEqual(await readdir(downloads),[]);
    console.log('PASS XLSX exact text keys, reorder plus addition, sample denominator and CLI');return;
  }
  await upload(source);
  const recovery=async()=>{
    await tab('audit');await act('recovery');await find('#recovery-plan');
  };
  const approveCopy=async mode=>{
    await act('copy-'+mode);await click('[name=approve]');await confirm();
  };
  const receipt=async(head)=>{
    await find('#copy-result');
    const file=join(data,await text('#copy-folder'));
    assert.equal(await text('#copy-head'),head);
    assert.equal(await text('#copy-digest'),createHash('sha256').update(await readFile(file)).digest('hex'));
    await close();return file;
  };
  const switchTo=async id=>{
    await act('studies');await click('.study-picker [data-id="'+id+'"]');
    await until(()=>expression('!document.querySelector("dialog[open]")'),'study switched');
  };
  if(['review','cohort'].includes(process.env.VERID_IMPACT)){
    const cohort=process.env.VERID_IMPACT==='cohort';
    await record('8/3');
    const revised=join(other,'draw.csv'),wrong=join(folder,'third','draw.csv');
    await mkdir(join(folder,'third'));
    await writeFile(revised,cohort?'site,length,notes\nC,30,omit-C\nA,18,omit-A\nD,24,omit-D\n':
      'site,length,notes\nC,26,omit-C\nA,18,omit-A\nB,20,omit-B\n');
    await writeFile(wrong,cohort?'site,length,notes\nA,,omit-A\nB,NA,omit-B\nC,22,omit-C\n':
      'site,length,notes\nA,12,omit-A\nA,20,omit-B\nC,22,omit-C\n');
    for(const path of [revised,wrong]){
      await tab('files');await upload(path);
      await until(()=>expression('!document.querySelector("dialog[open]")'),'version imported');
    }
    await inspect(3);
    const before=await readFile(db);
    const compareVersion=async index=>{
      await act('impact');await select('target',index);await select('pairKey',1);
      await click('[name=assume]');await click('[name=consent]');await confirm();await find('#impact-result');
    };
    if(cohort){
      await act('impact');await find('#impact-method');assert.match(await text('#impact-method'),/C2 · length · 总体方差/);
      await click('[name=assume]');await click('[name=consent]');
      await select('target',0);
      assert.ok(await expression('!document.querySelector("[name=consent]").checked&&!document.querySelector("[name=assume]").checked'));
      await click('[name=consent]');await select('pairKey',1);
      assert.ok(await expression('!document.querySelector("[name=consent]").checked'));
      await close();assert.deepEqual(await readFile(db),before);
    }
    await compareVersion(1);assert.match(await text('#impact-result'),cohort?/空白行号 · 2[\s\S]*数值行号 · 3/:/重复键/);
    assert.equal(await expression('!!document.querySelector("#confirm")'),false);await close();
    const preview=async()=>{
      await compareVersion(0);
      assert.match(await text('#impact-result'),cohort?/4→2[\s\S]*4 → 36[\s\S]*4\/3[\s\S]*32[\s\S]*-12[\s\S]*64\/3/:/F4 v2[\s\S]*4→2[\s\S]*104\/9[\s\S]*80\/9/);
      if(cohort){
        await click('.order-check > summary');
        await click('.order-check > details:last-of-type > summary');
        assert.match(await text('.order-check > details:last-of-type'),/Δ 7\/3[\s\S]*分母 4[\s\S]*Δ 16[\s\S]*Δ 3[\s\S]*64\/3/);
      }
      await confirm();await find('#impact-json');
      if(cohort)assert.match(await text('.impact-scope'),/本次保存范围[\s\S]*共同 2 · 旧版独有 1 · 新版独有 1/);
    };
    await preview();await click('[name=approve]');await close();
    assert.deepEqual(await readdir(downloads),[]);
    await preview();
    const digest=await text('#impact-hash'),json=await text('#impact-json');
    assert.doesNotMatch(json,/omit-|site|length|draw.csv|"A"|study|revision/);
    await click('[name=approve]');await confirm();await completedDownload('verid-impact.json');
    const report=join(downloads,'verid-impact.json');
    assert.equal(await readFile(report,'utf8'),json);
    const verify=['check-impact',report,source,revised,'--expect-sha256',digest,'--approve'];
    const result=command(...verify);
    if(cohort){
      assert.deepEqual([result.cohort.remove,result.cohort.paired,result.cohort.add],['4/3','32','-12']);
      assert.doesNotMatch(json,/cohort|order_check/);
      assert.equal(result.order_check.paths.length,6);
    }
    assert.equal(result.delta,cohort?'64/3':'80/9');assert.deepEqual(result.mapping.changed,[[4,2]]);
    assert.throws(()=>command(...verify.slice(0,2),source,wrong,...verify.slice(4)),e=>e.status===2);
    assert.deepEqual(await readFile(db),before);
    await toggle('retire after review');await compareVersion(0);
    assert.match(await text('#impact-result'),/已撤销/);
    assert.equal(await expression('!!document.querySelector("#confirm")'),false);
    await screenshot('withdrawn-review');await close();
    assert.deepEqual(await readdir(downloads),['verid-impact.json']);
    out.push(report,digest,source,revised);
    console.log('PASS historical selection,',cohort?'blank and unsupported cells, cohort split':'ambiguous keys',
      'cancel, explicit download, offline replay, withdrawal');return;
  }
  if(['1','keys'].includes(process.env.VERID_IMPACT)){
    await record('8/3');await toggle('withdraw for review');
    await act('studies');await type('[name=name]','B synthetic');await confirm();
    await until(async()=>/B synthetic/.test(await text('h1')),'second study ready');
    await tab('files');await upload(source);await record('8/3');await switchTo(1);
    const replace=async rawText=>{
      await tab('files');const p=join(other,'draw.csv');await writeFile(p,rawText);
      await upload(p);await until(()=>expression('!document.querySelector("dialog[open]")'),'import done');
      await inspect(3);
    };
    const compare=async assume=>{
      await act('impact');if(assume)await click('[name=assume]');
      await click('[name=consent]');await confirm();await find('#impact-result');
      return text('#impact-result');
    };
    const args=['impact','--data-dir',data,'--study','1','--stat','3','--current'];
    if(process.env.VERID_IMPACT==='keys'){
      const pair=async(assume=true)=>{
        await act('impact');await select('pairKey',1);
        if(assume)await click('[name=assume]');
        await click('[name=consent]');await confirm();await find('#impact-result');
        return text('#impact-result');
      };
      const keyed=(fid)=>command(...args,String(fid),'--approve','--key-column','1','--assume-unit');
      await replace('site,length,notes\nC,18,x\nB,20,y\nA,22,z\n');
      const first=await readFile(db);
      await act('impact');await click('[name=consent]');await select('pairKey',1);
      assert.equal(await expression('document.querySelector("[name=consent]").checked'),false);
      await close();
      assert.match(await pair(false),/未授权假设/);await close();
      assert.match(await compare(true),/未配对[\s\S]*按位置比较的数值变化行 \(0\)/);await close();
      assert.match(await pair(),/配对数值变化 \(2\) · 2→4, 4→2[\s\S]*Δ = 0/);await close();
      assert.deepEqual(keyed(8).mapping.changed,[[2,4],[4,2]]);
      assert.deepEqual(await readFile(db),first);
      await replace('site,length,notes\nA,18,x\nA,20,y\nC,22,z\n');
      assert.match(await pair(),/重复键 · F9 · 2, 3[\s\S]*无法确认配对/);await close();
      await replace('site,length,notes\nA,18,x\n,20,y\nC,21,z\n');
      assert.match(await pair(),/空键 · F10 · 3[\s\S]*无法确认配对/);await close();
      await replace('site,length,notes\nC,22,x\nD,26,y\n');
      const frozen=await readFile(db);
      await restart(true);await inspect(3);
      assert.match(await compare(true),/行数减少且没有有效键/);await close();
      assert.match(await pair(),/已撤销[\s\S]*新增行（对照） 3 · 移除行（原件） 2, 3[\s\S]*Δ = 4\/3/);
      await click('#pair-result summary');assert.match(await text('#pair-result'),/4→2/);
      await screenshot('key-mapping');await close();
      const r=keyed(11);
      assert.deepEqual([r.withdrawn,r.trial.value,r.trial.n,r.mapping.pairs],[true,'4',2,[[4,2]]]);
      assert.throws(()=>keyed(6),e=>e.status!==0&&/revision_changed/.test(String(e.stdout)+String(e.stderr)));
      await switchTo(5);await inspect(7);await find('#recorded-stat .match');
      assert.deepEqual(await readFile(db),frozen);assert.deepEqual(await readdir(downloads),[]);
      console.log('PASS optional key, consent reset, same variance changed pairs, duplicate, empty, add/remove, read-only and study isolation');return;
    }
    await replace('site,length,notes\nC,22,omit-C\nB,20,omit-B\nA,18,omit-A\n');
    const first=await readFile(db);
    await act('impact');await click('[name=consent]');await close();
    assert.match(await compare(false),/未授权假设/);await close();
    assert.match(await compare(true),/Δ = 0[\s\S]*2, 4/);await close();
    assert.equal(command(...args,'8','--approve','--assume-unit').delta,'0');
    assert.deepEqual(await readFile(db),first);
    await replace(raw.replace('22','24'));
    const frozen=await readFile(db);
    await restart(true);await inspect(3);
    assert.match(await compare(true),/已撤销[\s\S]*56\/9[\s\S]*32\/9[\s\S]*\(1\) · 4/);
    await screenshot('source-impact');await close();
    const r=command(...args,'9','--approve','--assume-unit');
    assert.deepEqual([r.withdrawn,r.original.value,r.trial.value,r.delta,r.changed_rows],[true,'8/3','56/9','32/9',[4]]);
    assert.throws(()=>command(...args,'6','--approve','--assume-unit'),e=>e.status!==0&&/revision_changed/.test(String(e.stdout)+String(e.stderr)));
    await switchTo(5);await inspect(7);await find('#recorded-stat .match');
    assert.equal(await expression('!!document.querySelector("[data-action=impact]")'),false);
    assert.deepEqual(await readFile(db),frozen);assert.deepEqual(await readdir(downloads),[]);
    console.log('PASS shared input, withdrawn claim, unchanged variance, changed variance, scoped read-only CLI and UI');return;
  }
  await act('studies');await type('[name=name]','B synthetic');await confirm();
  await until(async()=>/B synthetic/.test(await text('h1')),'second study ready');
  await switchTo(1);
  const imported=await readFile(db);
  const before=command('check','--data-dir',data);
  await recovery();
  assert.match(await text('#reader-boundary'),/未见 0.1.6 未知事件/);
  await act('copy-full');await click('[name=approve]');await click('[name=approve]');
  assert.equal(await expression('document.querySelector("[name=approve]").checked'),false);
  await close();assert.deepEqual(await readdir(data),['verid.sqlite3']);
  await recovery();await approveCopy('full');
  const backup=await receipt(before.head);
  const immutable=await readFile(backup);
  await recovery();await approveCopy('full');
  await until(async()=>/未覆盖/.test(await text('#dialog-error')),'duplicate blocked');
  await close();
  assert.deepEqual(await readFile(backup),immutable);
  assert.deepEqual(await readFile(db),imported);
  console.log('PASS full recovery copy, revoked approval, duplicate refused');
  await tab('files');await find('#preview table');
  await record('4',true);assert.deepEqual(await readFile(db),imported);
  const digest=await record('4');
  assert.match(await text('#recorded-stat'),/4 → 8\/3 cm²/);
  await tab('files');await find('#preview table');await record('8/3');
  assert.match(await text('.relations'),/声明矛盾/);
  await switchTo(3);
  const bPath=join(other,'B.csv');
  await writeFile(bPath,'batch,value\nunique-b-only,97\n');
  await upload(bPath);await switchTo(1);
  await inspect(5);
  await toggle('withdraw for review');await find('#recorded-stat .withdrawn');
  assert.doesNotMatch(await text('.relations'),/声明矛盾/);
  await recovery();
  assert.match(await text('#global-cutoff'),/其他研究/);
  await click('#study-losses summary');
  assert.match(await text('#study-losses [data-study="3"]'),/1 个文件版本/);
  const withdrawnHead=command('check','--data-dir',data);
  const withdrawnBytes=await readFile(db);
  await screenshot('other-study-omitted');
  await approveCopy('prefix');
  const prefix=await receipt(before.head);
  assert.deepEqual(command('check','--data-dir',join(prefix,'..')),before);
  await recovery();await approveCopy('full');
  const withdrawnCopy=await receipt(withdrawnHead.head);
  const withdrawnRestore=join(folder,'restore-withdrawn');
  command('restore',withdrawnCopy,'--data-dir',withdrawnRestore,'--expect-head',withdrawnHead.head);
  assert.deepEqual(command('check','--data-dir',withdrawnRestore),withdrawnHead);
  assert.deepEqual(await readFile(db),withdrawnBytes);
  await act('export');await find('#dialog-form [name=consent]');
  assert.match(await text('#dialog-form'),/无法召回/);
  await close();
  assert.deepEqual(await readdir(downloads),[]);
  await act('export');await click('#dialog-form [name=consent]');await confirm();
  await completedDownload('verid-study-1-r7.zip');
  assert.equal(command('verify',join(downloads,'verid-study-1-r7.zip')).statistics_checked,2);
  console.log('PASS A withdrawal after B import, restored both scopes, cancelled then exported A');
  await inspect(5);
  await toggle('retain counterexample');await find('#recorded-stat .match');
  await until(()=>expression('!document.querySelector("#notice.visible")'),'notification dismissed');
  await screenshot('retained-statistics');
  await tab('files');await upload(join(other,'draw.csv'));
  await inspect(4);await find('#recorded-stat .missing');
  await act('recheck-stat');await click('[name=consent]');await confirm();await find('#column-json');
  assert.equal(await text('#slice-hash'),digest);
  assert.equal(await expression('document.querySelector("[name=approve]")===null'),true);
  await close();await tab('files');await click('.pick-file[data-id="2"]');await act('select');
  await type('[name=reason]','restore v1');await confirm();
  await until(()=>expression('!document.querySelector("dialog[open]")'),'restore');
  const now=command('check','--data-dir',data);
  const authoritative=await readFile(db);
  await recovery();
  assert.match(await text('#reader-boundary'),/0.1.6 无法读取/);
  await click('#omissions summary');
  assert.match(await text('#omissions'),/F9 v2/);
  await screenshot('recovery-plan');
  await close();
  await recovery();await approveCopy('full');
  const modern=await receipt(now.head);
  const fullRestore=join(folder,'restore-current');
  assert.throws(()=>command('restore',modern,'--data-dir',fullRestore,'--expect-head',before.head),
    e=>e.status===2&&/anchor_mismatch/.test(e.stderr.toString()));
  assert.ok(!(await readdir(folder)).includes('restore-current'));
  command('restore',modern,'--data-dir',fullRestore,'--expect-head',now.head);
  assert.deepEqual(command('check','--data-dir',fullRestore),now);
  assert.deepEqual(await readFile(db),authoritative);
  assert.deepEqual(await readFile(backup),immutable);
  await restart(true);
  await recovery();
  assert.equal(await expression('document.querySelector("[data-action=copy-full]")===null'),true);
  await close();
  console.log('PASS pre-stat prefix and full restored ledger, no source edits, read-only gates');
  await inspect(4);await find('#recorded-stat .conflict');
  const frozen=await readFile(db);
  const restored=join(folder,'restored');
  command('restore',backup,'--data-dir',restored);
  assert.equal(command('check','--data-dir',restored).head,before.head);
  assert.notEqual(command('check','--data-dir',data).head,before.head);
  const full=join(folder,'study.zip');
  command('export',full,'--study','1','--include-originals','--data-dir',data);
  const report=command('verify',full);
  assert.equal(report.statistics_checked,2);assert.equal(report.statistic_conflicts,1);
  console.log('PASS snapshot recovery and complete graph export');
  assert.ok(await expression('document.querySelector("[data-action=toggle-stat]").disabled'));
  await act('recheck-stat');await click('[name=consent]');await confirm();await find('#column-json');
  assert.match(await text('#dialog-form'),/不会召回/);
  const preview=await text('#column-json');
  assert.equal(await text('#slice-hash'),digest);assert.doesNotMatch(preview,/omit|draw|site|notes|length/);
  await click('[name=approve]');await confirm();await completedDownload('verid-variance.json');
  const p=join(downloads,'verid-variance.json');
  assert.equal(await readFile(p,'utf8'),preview);assert.equal(await readFile(source,'utf8'),raw);
  assert.deepEqual(await readFile(db),frozen);out.push(p,digest);
  console.log('PASS preview cancel, persistent conflicts, withdraw/restore, missing rows, pinned source, read-only restart');
});
if(out.length){
  assert.equal(createHash('sha256').update(await readFile(out[0])).digest('hex'),out[1]);
  execFileSync(process.execPath,[fileURLToPath(import.meta.url),...out],{stdio:'inherit'});
}
