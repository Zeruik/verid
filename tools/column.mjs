import {run} from './browser.mjs';
import {readFile,writeFile,readdir,rename} from 'node:fs/promises';
import {join} from 'node:path';
import {execFileSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';

process.env.VERID_EMPTY='1';
const incoming=process.argv.slice(2),sent=[];
await run(async({completedDownload,folder,find,until,click,press,type,attach,text,expression,downloads,
                 screenshot,data,restart,python,flags,apiCount})=>{
  const act=name=>click('[data-action="'+name+'"]');
  const db=join(data,'verid.sqlite3');
  const close=async()=>{
    await press('Escape',27);
    await until(()=>expression('!document.querySelector("dialog[open]")'),'close');
  };
  await find('[data-action=demo]');
  if(incoming.length){
    await restart(true);
    const before=await readFile(db);
    await click('nav [data-tab=audit]');
    for(let i=0;i<incoming.length;i+=2){
      await act(i?'compare-column':'open-column');
      await attach([incoming[i]],'[name=sliceFile]');
      await type('[name=digest]',incoming[i+1]);await click('#confirm');
      await find('#column-result');
      const result=await text('#column-result');
      assert.match(result,i===4?/来源或列不同/:i?/相同输入，不同声明/:/4 → 5 .*数值冲突/);
      const cli=process.env.VERID_EXE?[process.env.VERID_EXE]:[python,...flags,'-B','-I','-X','utf8',process.env.VERID_LAUNCHER||'launch.py'];
      const args=['check-mean',incoming[i],'--expect-sha256',incoming[i+1]];
      const r=JSON.parse(execFileSync(cli[0],[...cli.slice(1),...args],{windowsHide:true}));
      assert.equal(r.source_checked,false);assert.ok(!('values' in r));
      assert.equal(r.result.mean,i===4?'20':'5');assert.equal(r.claim.status,i?'match':'conflict');
    }
    await screenshot('compare-means');await close();
    assert.deepEqual(await readFile(db),before);
    console.log('PASS receiver read-only UI, overlap and CLI');return;
  }
  const source=join(folder,'sentinel-lab.csv');
  const raw='station,reading,private_note,temperature\nA,2.5,Sentinel-A,18\nB,4.5,Sentinel-B,20\nC,8,Sentinel-C,22\n';
  await writeFile(source,raw);
  await click('.headline [data-action=import]');await attach([source]);
  await click('.agree input');await click('#confirm');await find('#preview table');
  await restart(true);await click('nav [data-tab=files]');await find('#preview table');
  const before=await readFile(db);
  for(const value of ['cancel','4','5','20']){
    const column=value==='20'?4:2;
    await act('column');
    const focus=async name=>{
      for(let i=0;i<8;i++){
        if(await expression('document.activeElement.name')===name)return;
        await press('Tab',9);
      }
      assert.fail('Keyboard focus missing: '+name);
    };
    const select=async(name,index)=>{
      await focus(name);
      await press('Home',36);
      for(let i=0;i<index;i++)await press('ArrowDown',40);
      assert.equal(await expression('document.querySelector("[name='+name+']").selectedIndex'),index,name);
    };
    const submit=async(column,claim)=>{
      const fields=await expression('Array.from(["column","unit","claimed"],n=>document.querySelector("[name="+n+"]").value)');
      assert.deepEqual(fields,[column,'1',claim]);
      await click('#confirm');
      await until(()=>expression('!document.querySelector("#confirm")?.disabled && (!!document.querySelector("#column-json") || !!document.querySelector("#dialog-error")?.textContent)'),'preview or rejection');
      return text('#dialog-error');
    };
    await select('column',value==='cancel'?1:column);
    await select('unit',1);
    const claim=value==='cancel'?'4':value;
    await type('[name=claimed]',claim);await click('[name=consent]');
    if(value==='cancel'){
      assert.match(await submit('1',claim),/所选列/);
      const renew=async()=>{
        assert.ok(await expression('document.querySelector("[name=consent]").validity.valueMissing'));
        await click('[name=consent]');
      };
      await select('column',2);
      await renew();
      await select('unit',2);await renew();
      await select('unit',1);await renew();
      await type('[name=claimed]','bad');await renew();
      assert.match(await submit('2','bad'),/声明值/);
      await type('[name=claimed]',claim);await renew();
    }
    assert.equal(await submit(String(column),claim),'');
    await find('#column-json');
    const preview=await text('#column-json'),hash=await text('#slice-hash');
    assert.doesNotMatch(preview,/sentinel|private_note|station|reading|temperature|csv|\\|@/i);
    const projection=JSON.parse(preview).projection;
    assert.equal(projection.scope.column,column);
    assert.deepEqual(projection.values,column===4?['18','20','22']:['2.5','4.5','8']);
    assert.ok(await expression('document.querySelector("[name=approve]").validity.valueMissing'));
    if(value==='cancel'){
      const count=apiCount();
      await click('[name=approve]');await click('[name=approve]');await click('#confirm');
      assert.ok(await expression('document.querySelector("[name=approve]").validity.valueMissing'));
      assert.equal(apiCount(),count);
      await close();assert.deepEqual(await readdir(downloads),[]);continue;
    }
    const count=apiCount();
    await click('[name=approve]');await click('#confirm');await completedDownload('verid-mean.json');
    const path=join(folder,'mean-'+value+'.json');
    await rename(join(downloads,'verid-mean.json'),path);
    assert.equal(await readFile(path,'utf8'),preview);assert.equal(apiCount(),count);
    sent.push(path,hash);
  }
  assert.equal(await readFile(source,'utf8'),raw);assert.deepEqual(await readFile(db),before);
  console.log('PASS sender columns 2 and 4, wrong column and claim recovery, consent reset, withdrawal, no unselected fields, original DB intact');
});
if(sent.length){
  for(let i=0;i<sent.length;i+=2)assert.equal(createHash('sha256').update(await readFile(sent[i])).digest('hex'),sent[i+1]);
  execFileSync(process.execPath,[fileURLToPath(import.meta.url),...sent],{stdio:'inherit'});
}
