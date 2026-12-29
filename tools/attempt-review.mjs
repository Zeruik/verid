import {run} from './browser.mjs';
import assert from 'node:assert/strict';
import {readFile,writeFile} from 'node:fs/promises';
import {resolve,join} from 'node:path';
await run(async({data,folder,find,click,attach,text,until,screenshot,restart,apiCount,viewport,expression})=>{
 assert.match(process.argv[2],/^attempt-[a-f0-9]{32}$/);
 const root=resolve('.work',process.argv[2]),zip=join(root,'study.zip'),db=join(data,'verid.sqlite3');
 await restart(true);
 await click('nav [data-tab="audit"]');
 await find('[data-action=receipt]');
 const before=await readFile(db),original=await readFile(zip),count=apiCount();
 const source=await readFile(join(root,'renewed.jsonl'),'utf8');
 const sync=await readFile(join(root,'sync.jsonl'));
 await writeFile(join(folder,'cut.jsonl'),source.slice(0,-1));
 const mixed=source.replace(/"prior_ms":\d+/,m=>m+'0').replace('"prior_ms":00','"prior_ms":1');
 assert.notEqual(mixed,source);
 await writeFile(join(folder,'mixed.jsonl'),mixed);
 await click('[data-action=receipt]');
 for(const name of ['sync','stop','inspect','cut','timeout']){
  await attach([join(name==='cut'?folder:root,name+'.jsonl')],'input[name=receiptFile]');
  await attach([join(root,'renewed.jsonl')],'input[name=attemptB]');
  await attach([zip],'input[name=archiveFile]');
  await click('#confirm');await find('#attempt-pair');
  const a=await text('#attempt-pair article:first-of-type'),b=await text('#attempt-pair article:last-of-type');
  assert.match(a,name==='inspect'?/未复算/:name==='timeout'?/replay_timeout/:/缺少完整提交/);
  assert.match(b,/结束记录与阶段摘要核对一致/);assert.match(b,/已复算/);assert.match(b,/#14/);
  if(name==='sync')await screenshot('sync-renewed');
  await click('dialog [data-action=receipt]');
 }
 await attach([join(folder,'mixed.jsonl')],'input[name=receiptFile]');
 await click('#confirm');
 await until(async()=>/结束摘要缺失或不符/.test(await text('#dialog-error')),'edited record refused');
 assert.equal(apiCount(),count);assert.deepEqual(await readFile(db),before);
 assert.deepEqual(await readFile(zip),original);assert.deepEqual(await readFile(join(root,'sync.jsonl')),sync);
 assert.equal(await readFile(join(root,'renewed.jsonl'),'utf8'),source);
 console.log('PASS sync, stop, inspect, cut, timeout vs renewed, edited digest refused, no API or byte changes');
});
