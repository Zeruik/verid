import {run} from './browser.mjs';
await run(async({find,click,screenshot,viewport,wait,text})=>{
  await find('.dotplot');
  await screenshot('start',true);
  await click('.headline [data-action=run]');
  await click('#confirm');
  await find('.mean');
  console.log(await text('.claims'));
  await wait(4300);await screenshot('review',true);
  await click('[data-action=lang]');await find('.mean');
  await screenshot('review-en',true);
  await viewport(390,844);await screenshot('mobile',true);
  await viewport(1360,960);await click('[data-action=theme]');await find('.mean');
  await screenshot('night',true);
});
