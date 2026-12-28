// Start with an empty database. Only bundled synthetic material is loaded.
import {run} from './browser.mjs';
import {readFile,writeFile,readdir,unlink} from 'node:fs/promises';
import {join} from 'node:path';
import {execFileSync} from 'node:child_process';
import assert from 'node:assert/strict';
process.env.VERID_EMPTY='1';
await run(async({find,until,click,press,type,text,expression,downloads,folder,screenshot,python,flags,restart,viewport,apiCount,data})=>{
  const act=(a,scope='')=>click(scope+' [data-action="'+a+'"]');
  const gone=()=>until(()=>expression('!document.querySelector("dialog[open]")'),'closed dialog');
  const confirm=async()=>{await click('#confirm');await gone();};
  const cancel=async()=>{await press('Escape',27);await gone();};
  await find('[data-action=demo]');await act('demo');await find('.evidence-basis');await find('.dotplot');
  assert.match(await text('.evidence-basis'),/尚未证明/);
  await act('note');await click('[name=review]');await press('End',35);await press('Enter',13);
  await type('[name=reason]','Synthetic reviewer Sentinel-8827 only.');await confirm();
  assert.match(await text('.evidence-basis'),/仅人审/);
  await act('run','.headline');await cancel();assert.match(await text('.evidence-basis'),/仅人审/);
  await act('run','.headline');await confirm();await find('.mean');
  assert.match(await text('.evidence-basis'),/已复算/);
  assert.equal(await text('.measurements .ink-red'),'2');
  assert.match(await text('.dependencies'),/calibration.csv/);
  await act('trace');await find('.trace-guide');
  assert.match(await text('.trace-guide'),/声明 3.*复算 2/);
  await viewport(390,840);
  assert.ok(await expression('document.documentElement.scrollWidth<=document.documentElement.clientWidth+1'));
  await viewport(1440,1000);await screenshot('trace-guide');
  for(const prefix of ['f','a','e','r','o','p']){
    await click('.trace-guide [data-id^="'+prefix+'"]');
    await find('.node-list .selected');
    assert.equal(await expression('document.querySelector(".node-list .selected").dataset.id[0]'),prefix);
    await click('.node-list [data-id^="c"]');await find('.trace-guide');
  }
  await act('openclaim','.section-head');await act('lang');
  await find('.dotplot');await act('note');await click('[name=review]');await press('End',35);await press('Enter',13);
  await type('[name=reason]','Synthetic author Sentinel-8827, EXIF-GPS-0000, /example/unique.png');await confirm();
  await find('.latest-note .reviewed');await find('.dotplot');
  const db=join(data,'verid.sqlite3'),baseline=await readFile(db);
  const preview=async exact=>{
    await act('export','.headline');await act('summary','dialog');
    assert.equal(await expression('document.querySelector("[name=mode]").value'),'bands');
    if(exact){await click('[name=mode]');await press('End',35);await press('Enter',13);}
    await click('.agree input');await click('#confirm');await find('#summary-hash');
    assert.equal(await expression('document.querySelector("[name=approve]").checked'),false);
  };
  await preview(false);await click('#confirm');await find('#summary-hash');await cancel();
  assert.deepEqual(await readdir(downloads),[]);
  for(const exact of [false,true]){
    await preview(exact);
    const digest=await text('#summary-hash'),calls=apiCount();
    await screenshot(exact?'summary-exact':'summary-ranges');
    await click('[name=approve]');await confirm();
    const path=join(downloads,exact?'verid-review.json':'verid-ranges.json');
    const raw=await until(()=>readFile(path,'utf8').catch(()=>null),'summary download');
    assert.equal(apiCount(),calls);
    assert.doesNotMatch(raw,/Sentinel|EXIF|unique|author|analysis.py|csv|docx|TechABJ|http|@|Two-group/i);
    const doc=JSON.parse(raw);
    if(exact){
      assert.equal(doc.summary.counts.conflict.reviewed,1);assert.equal(doc.summary.counts.conflict.open,2);
      assert.equal(doc.summary.missing_requirements,1);
    }else{
      assert.deepEqual(doc.summary,{format:'verid-bands/1',bands:{match:'0-4',conflict:'0-4',unresolved:'0-4'}});
    }
    const verify=p=>execFileSync(python,[...flags,'-I','-S','-B','-X','utf8','tools/check-summary.py',p,'--expect-sha256',digest],{windowsHide:true,stdio:'pipe'});
    assert.match(verify(path).toString(),/PASS.*No anonymity/);
    const broken=join(folder,'modified.json');
    if(exact)doc.summary.claims=6;else doc.summary.bands.conflict='5-9';
    await writeFile(broken,JSON.stringify(doc));assert.throws(()=>verify(broken));
    await writeFile(broken,'{"summary":null,'+raw.slice(1));assert.throws(()=>verify(broken));
    // Delete only this session's verified synthetic download.
    await unlink(path);assert.deepEqual(await readdir(downloads),[]);
    assert.ok((await readFile(db)).equals(baseline));
  }
  assert.ok((await readFile(db)).equals(baseline));
  await restart(true);await find('.mean');
  assert.match(await text('.latest-note'),/Sentinel-8827/);
  console.log('PASS empty workspace, one-click study, human-only, cancel, recompute, six dependencies, approval, deletion, original DB intact, rejection and recovery');
});
