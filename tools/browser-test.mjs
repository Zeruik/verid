// Local user journey with real pointer, keyboard, download and file input events.
import {execFileSync} from 'node:child_process';
import {run} from './browser.mjs';
import {readFile,readdir,writeFile} from 'node:fs/promises';
import {join} from 'node:path';
import assert from 'node:assert/strict';

await run(async({until,find,click,press,type,attach,screenshot,viewport,text,expression:evalPage,
                 folder,downloads,restart,wait,messages,send,python,flags,apiCount,data})=>{
  const visible=sel=>evalPage('!!document.querySelector('+JSON.stringify(sel)+')');
  const gone=sel=>until(async()=>!(await visible(sel)),'closed '+sel);
  const modal='dialog[open]';
  const act=(key,within='')=>click((within?within+' ':'')+'[data-action="'+key+'"]');
  const tab=name=>click('nav [data-tab="'+name+'"]');
  const idle=async()=>{await gone('.notice.visible');await wait(220);};
  const confirm=async()=>{await click('#confirm');await gone(modal);};
  const sizeCheck=async label=>{
    const metrics=await evalPage('({width:document.documentElement.clientWidth,scroll:document.documentElement.scrollWidth})');
    assert.ok(metrics.scroll<=metrics.width+1,label+' overflows '+JSON.stringify(metrics));
  };
  const downloaded=async ending=>{
    const filename=await until(async()=>(await readdir(downloads)).find(x=>x.endsWith(ending)),'download '+ending);
    return readFile(join(downloads,filename));
  };
  const choose=async(s,index)=>{
    await click(s);await press('Home',36);
    for(let i=0;i<index;i++)await press('ArrowDown',40);
    await press('Enter',13);
  };
  const getRows=()=>evalPage('Array.from(document.querySelectorAll(".claim-row .badge"),n=>n.innerText)');
  const sample='sample_id,group,value,batch\nC01,control,8,A\nC02,control,9,A\nC03,control,10,A\nC04,control,10,B\nC05,control,11,B\nC06,control,12,B\nT01,treatment,10,A\nT02,treatment,11,A\nT03,treatment,12,A\nT04,treatment,12,B\nT05,treatment,13,B\nT06,treatment,14,B\n';
  const bad=join(folder,'avoid.csv'),changed=join(folder,'observations.csv'),invalid=join(folder,'invalid.csv');
  await writeFile(bad,'name,value\na,=1+1\n');
  await writeFile(changed,sample.replace('T06,treatment,14','T06,treatment,20'));
  await writeFile(invalid,'sample_id,group,value,batch\nC1,control,3,A\nC1,treatment,5,B\n');
  const imported=async file=>{
    await act('import','.headline');await attach([file]);await click('.agree input');await click('#confirm');
    await until(async()=>{
      if(!await visible(modal))return true;
      const error=await evalPage('document.querySelector("#dialog-error")?.textContent');
      if(error)throw new Error('Synthetic import failed: '+error);
      return false;
    },'import outcome');await find('#preview table');
  };

  await find('.dotplot');
  assert.equal(await evalPage('location.hash'),'');
  assert.equal((await getRows()).filter(x=>x==='未核实').length,5);
  assert.match(await text('#citation-text'),/difference of 3/);
  await act('run','.headline');await find('#confirm');
  await screenshot('approve');await press('Escape',27);await gone(modal);
  assert.equal(await visible('.mean'),false);
  await act('run','.headline');await confirm();await find('.mean');
  assert.deepEqual(await getRows(),['冲突','冲突','相符','冲突','相符']);
  assert.equal(await text('.measurements .ink-red'),'2');
  assert.match(await text('.dependencies'),/calibration.csv/);
  await idle();await screenshot('review',true);
  console.log('01 consent, cancel, run, discrepancy and missing source');
  await click('[data-filter=conflict]');assert.equal((await getRows()).length,3);
  await click('[data-filter=all]');await click('.claim-row:nth-child(2)');
  await find('.figure-thumb');await click('.figure-button');await find('img.original');
  await screenshot('figure',true);await tab('review');await click('.claim-row:first-child');
  await act('trace');await find('.tracer');await screenshot('graph',true);
  await click('.tracer [data-id="o14"]');await find('.edge [data-id="r14"]');
  await click('.edge [data-id="r14"]');await act('showrun','.section-head');await find('img#chart[src]');
  await screenshot('run',true);await act('chart');
  assert.match((await downloaded('-means.svg')).toString(),/<svg/);
  await click('button[data-row="2"]');await find('tr.highlight');assert.match(await text('tr.highlight'),/C01/);
  await act('download','.detail');
  assert.equal((await downloaded('observations.csv')).toString().replaceAll('\r',''),sample);
  await tab('review');await act('diff');await find('#dialog-title');
  assert.match(await text(modal),/逐格差异\s*0/);await act('close',modal);
  await act('requirement');await act('source',modal);await find('.document');assert.match(await text('.document'),/calibration.csv/);
  await tab('review');await act('source','.citation');await find('.document');
  assert.match(await text('.document'),/difference of 3/);
  console.log('02 figure, graph → run → row, duplicate table, protocol and DOCX');
  await tab('review');await act('lang');await find('.mean');
  assert.match(await text('h1'),/Two-group/);await screenshot('review-en',true);
  await act('theme');await find('.mean');await screenshot('review-dark',true);
  await act('theme');await find('.mean');
  for(const width of [1280,1024,800,768,390,320]){
    await viewport(width,850);await wait(100);await sizeCheck('review at '+width);
    if(width===390)await screenshot('narrow',true);
  }
  await viewport(1440,1000);
  await act('revise');await type('input[name=value]','2');
  await type('input[name=reason]','Checked rows 2 to 13 with the fixed recipe.');
  await confirm();assert.equal((await getRows())[0],'Match');
  assert.match(await text('.warning'),/original annotation/);
  await act('note');await click('[name=review]');await press('End',35);await press('Enter',13);
  await type('[name=reason]','Checked numeric trace. Calibration is still missing.');await confirm();
  await find('.latest-note .reviewed');await act('history');assert.match(await text(modal),/Calibration is still missing/);
  await act('undo',modal);await type('[name=reason]','Demonstrate an auditable undo.');await confirm();
  assert.equal((await getRows())[0],'Conflict');await find('.latest-note .open');
  await tab('audit');await act('check');await find(modal);assert.match(await text(modal),/Ledger verified/);await act('close',modal);
  await act('incremental');await find(modal);assert.match(await text(modal),/0 new events/);await act('close',modal);
  await click('details[data-event="14"] summary');await click('details[data-event="14"] button');
  await find('#confirm');assert.match(await text(modal),/Compare study revisions/);
  const reasons=await text('.revision-events');
  assert.deepEqual(reasons.split(/\n+/).map(line=>line.trim()).filter(Boolean),[
    '#15 · Claim revised · #7','Checked rows 2 to 13 with the fixed recipe.',
    '#16 · Review recorded · #7','Checked numeric trace. Calibration is still missing.',
    '#17 · Claim revised · #7','Demonstrate an auditable undo.'
  ]);
  await screenshot('compare-revisions');await click('.agree input');await confirm();
  const prior=await downloaded('-r14.zip');
  assert.equal(prior.includes(Buffer.from('Calibration is still missing.')),false);
  const fixture=join(folder,'receipt-study.zip'),db=join(data,'verid.sqlite3');
  await writeFile(fixture,prior);
  const baseline=await readFile(db),count=apiCount();
  assert.ok(count>0,'Network instrumentation must observe the initial API calls');
  execFileSync(python,[...flags,'-I','-B','-X','utf8','tools/receipt-cases.py',folder],{windowsHide:true,timeout:60000});
  await act('receipt');await attach([join(folder,'cancelled.json')]);await press('Escape',27);await gone(modal);
  await act('receipt');
  await attach([join(folder,'incomplete.jsonl')]);
  await click('#confirm');await find('#attempt-detail');
  assert.match(await text(modal),/outcome unknown/);
  assert.match(await text('dialog [role=status]'),/Isolated parsing · #2 · incomplete/);
  await act('receipt',modal);
  await attach([join(folder,'incomplete.jsonl')],'input[name=receiptFile]');
  await attach([join(folder,'cancelled.jsonl')],'input[name=attemptB]');
  await click('#confirm');await find('#attempt-pair');
  assert.match(await text('#attempt-pair'),/outcome unknown/);
  assert.match(await text('#attempt-pair'),/cancelled/);
  await act('receipt',modal);
  for(const [code,stage] of [['archive_resource_limit','Read file'],['archive_identity_mismatch','Archive digest'],
    ['bundle_invalid','ZIP structure'],['cancelled','Isolated parsing · #2'],
    ['parser_unavailable','Isolated parsing · #2'],['parser_timeout','Isolated parsing · #2']]){
    await attach([join(folder,code+'.json')]);
    await attach([fixture],'input[name=archiveFile]');await click('#confirm');await find('dialog [role=status]');
    const status=await text('dialog [role=status]');
    assert.ok(status.includes(stage)&&status.includes(code),status);
    if(code==='bundle_invalid')assert.match(await text(modal),/Archive digest mismatch/);
    if(code==='parser_timeout'){
      assert.match(await text(modal),/Archive digest matches/);await screenshot('receipt-timeout');
    }
    await act('receipt',modal);
  }
  await act('close',modal);
  assert.equal(apiCount(),count);assert.ok((await readFile(db)).equals(baseline));
  assert.ok((await readFile(fixture)).equals(prior));
  console.log('Receipt phases, cancellation, retry without API calls, unchanged archive and database');
  await act('about');await act('check-update',modal);
  assert.equal(await evalPage('document.querySelector(".agree input").checked'),false);
  await press('Escape',27);await gone(modal);
  console.log('03 two languages, themes, six widths, review, undo, revision export, update cancellation');
  await tab('review');await act('import','.headline');await attach([bad]);await click('.agree input');await click('#confirm');
  await until(async()=>/Import refused/.test(await text('#dialog-error')),'formula rejection');
  await screenshot('refused');await act('close',modal);
  await imported(changed);await find('[data-action=diff]');
  assert.match(await text('.section-head'),/V2/);
  await act('diff','.detail');await find(modal);assert.match(await text(modal),/Cell differences\s*1/);await act('close',modal);
  await tab('review');assert.ok((await getRows()).every(x=>x==='Outdated'));
  await imported(changed);assert.match(await text('#notice'),/skipped 1/);
  await click('.pick-file[data-id="2"]');await act('select');await type('[name=reason]','Recheck the original observations.');await confirm();
  await tab('review');await find('.mean');assert.equal((await getRows())[0],'Conflict');
  await imported(invalid);await act('run','.detail');await confirm();
  await find('.side .warning');assert.match(await text('.side .warning'),/Duplicate sample ID/);
  console.log('04 formula refusal, version change, stale result, duplicate import, restoration, failed run');
  await tab('review');await act('export');await click('.agree input');await confirm();
  const zip=await downloaded('-r21.zip');assert.equal(zip.subarray(0,2).toString(),'PK');
  assert.equal(zip.includes(Buffer.from('Calibration is still missing.')),true);
  console.log('05 exported earlier and current revisions',prior.length,zip.length);
  await act('claim','.panel-heading');await type('input[name=title]','Rescaled contrast');
  await type('input[name=locator]','C2:C13');await choose('select[name=unit]',2);
  await type('input[name=value]','200');await confirm();await find('.conversion');
  assert.match(await text('.conversion'),/200/);
  assert.equal((await getRows()).at(-1),'Match');
  await act('revise');await choose('select[name=unit]',3);
  await type('input[name=reason]','Verify incompatible dimensions.');await confirm();
  assert.equal((await getRows()).at(-1),'Unit conflict');
  await act('history');await act('undo',modal);await type('input[name=reason]','Restore ratio.');await confirm();
  await find('.conversion');assert.equal((await getRows()).at(-1),'Match');
  await tab('audit');await act('incremental');await find(modal);assert.match(await text(modal),/7 new events/);
  await act('close',modal);await tab('review');
  console.log('06 new claim, exact unit conversion, incompatible dimension and undo');
  await restart();await find('.mean');
  assert.equal((await getRows())[0],'冲突');
  assert.match(await text('.latest-note'),/Calibration is still missing/);
  await act('studies');await type('input[name=name]','Another synthetic study');await confirm();
  await find('.empty');assert.equal(await visible('.claim-row'),false);
  await act('studies');await click('.study-picker [data-id="1"]');await gone(modal);await find('.mean');
  await restart(true);await find('.mean');assert.equal(await visible('.headline [data-action=run]'),false);
  assert.ok(await evalPage('document.querySelector("[data-action=revise]").disabled'));
  await tab('audit');await find('.audit-log');await sizeCheck('audit');
  assert.deepEqual(messages,[]);
  console.log('07 restart, saved review, separate workspace and read-only role');
});
