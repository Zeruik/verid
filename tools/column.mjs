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
    for(let i=0;i<4;i+=2){
      await act(i?'compare-column':'open-column');
      await attach([incoming[i]],'[name=sliceFile]');
      await type('[name=digest]',incoming[i+1]);await click('#confirm');
      await find('#column-result');
      const result=await text('#column-result');
      assert.match(result,i?/相同输入，不同声明/:/4 → 5 .*数值冲突/);
      const cli=process.env.VERID_EXE?[process.env.VERID_EXE]:[python,...flags,'-B','-I','-X','utf8','launch.py'];
      const args=['check-mean',incoming[i],'--expect-sha256',incoming[i+1]];
      const r=JSON.parse(execFileSync(cli[0],[...cli.slice(1),...args],{windowsHide:true}));
      assert.equal(r.source_checked,false);assert.ok(!('values' in r));
      assert.equal(r.result.mean,'5');assert.equal(r.claim.status,i?'match':'conflict');
    }
    await screenshot('compare-means');await close();
    assert.deepEqual(await readFile(db),before);
    console.log('PASS receiver read-only UI, overlap and CLI');return;
  }
  const source=join(folder,'sentinel-lab.csv');
  const raw='station,reading,private_note\nA,2.5,Sentinel-A\nB,4.5,Sentinel-B\nC,8,Sentinel-C\n';
  await writeFile(source,raw);
  await click('.headline [data-action=import]');await attach([source]);
  await click('.agree input');await click('#confirm');await find('#preview table');
  await restart(true);await click('nav [data-tab=files]');await find('#preview table');
  const before=await readFile(db);
  for(const value of ['cancel','4','5']){
    await act('column');await click('[name=column]');await press('Home',36);
    await press('ArrowDown',40);await press('ArrowDown',40);await press('Enter',13);
    await click('[name=unit]');await press('Home',36);await press('ArrowDown',40);await press('Enter',13);
    await type('[name=claimed]',value==='cancel'?'4':value);
    await click('[name=consent]');await click('#confirm');await find('#column-json');
    const preview=await text('#column-json'),hash=await text('#slice-hash');
    assert.doesNotMatch(preview,/sentinel|private_note|station|reading|csv|\\|@/i);
    assert.deepEqual(JSON.parse(preview).projection.values,['2.5','4.5','8']);
    if(value==='cancel'){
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
  console.log('PASS sender consent, cancellation, no unselected fields, original DB intact');
});
if(sent.length){
  for(let i=0;i<4;i+=2)assert.equal(createHash('sha256').update(await readFile(sent[i])).digest('hex'),sent[i+1]);
  execFileSync(process.execPath,[fileURLToPath(import.meta.url),...sent],{stdio:'inherit'});
}
