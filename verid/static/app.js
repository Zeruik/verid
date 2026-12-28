import {$,ui,h,t,num,item,picked,btn,icon,errorMessage} from './ui.js';
import {shell,review,distribution,citation} from './workbench.js';
import {files,previewContent,graph,runs,audit} from './panels.js';
import {show,close,openDialog,difference,runMeta,reviewChanges,updateInfo} from './dialogs.js';

const fragment=location.hash.slice(1);
const key=/^[a-zA-Z0-9_-]{43}$/.test(fragment)?fragment:sessionStorage.getItem('capability');
if(fragment)history.replaceState(null,'',location.pathname);
if(key)sessionStorage.setItem('capability',key);
let noticeTimer=0;
function notify(text,bad=false){
  clearTimeout(noticeTimer);
  const n=$('#notice');
  n.textContent=text;
  n.className='notice visible'+(bad?' bad':'');
  noticeTimer=setTimeout(()=>{n.className='notice';n.textContent='';},bad?8500:3900);
}
function fail(code){throw new Error(code);}
function message(e){return errorMessage(e.message||'internal_error');}
async function api(op,payload={},binary=false){
  if(!key)fail('unauthorized');
  const sid=ui.state?.study.id;
  let response;
  try{
    response=await fetch('/api/'+op,{method:'POST',credentials:'omit',cache:'no-store',
      headers:{'Content-Type':'application/json','X-Verid-Key':key},
      body:JSON.stringify({study:sid,revision:ui.state?.revision,...payload})});
  }catch{fail('network');}
  if(!response.ok){
    const body=await response.json().catch(()=>({error:'internal_error'}));
    fail(body.error||'internal_error');
  }
  return binary?response.blob():response.json();
}
function download(blob,name){
  const a=document.createElement('a'),url=URL.createObjectURL(blob);
  a.href=url;a.download=name;a.rel='noopener';
  document.body.append(a);a.click();a.remove();
  setTimeout(()=>URL.revokeObjectURL(url),30000);
}
function temporaryURL(blob){
  const url=URL.createObjectURL(blob);ui.imageURLs.add(url);return url;
}
async function read(file,offset=0){
  const id=file+'-'+offset;
  if(!ui.cache.has(id)){
    if(ui.cache.size>18)ui.cache.clear();
    ui.cache.set(id,await api('preview',{file,offset}));
  }
  return ui.cache.get(id);
}
function selectStudy(state){
  ui.state=state;
  sessionStorage.setItem('study',String(state.study.id));
  Object.assign(ui,{tab:'review',claim:null,file:null,row:null,run:null,node:null,offset:0,auditOffset:0,filter:'all'});
  ui.cache.clear();
}
async function hydrate(epoch){
  if(ui.tab==='review'){
    const c=item(ui.state.claims,ui.claim);
    if(!c)return;
    const file=item(ui.state.files,c.source_id);
    const parsed=await read(c.source_id);
    if(ui.epoch!==epoch)return;
    if(file.kind!=='png')citation(c,parsed);
    else{
      const image=await api('image',{file:file.id},true);
      if(ui.epoch!==epoch)return;
      const img=document.createElement('img');
      img.src=temporaryURL(image);img.alt=file.name;img.className='figure-thumb';
      const b=document.createElement('button');b.type='button';b.dataset.action='source';
      b.dataset.id=String(file.id);b.className='figure-button';b.append(img);
      $('#citation-text').replaceChildren(b);
    }
    if(c.data_id){
      const table=await read(c.data_id);
      if(ui.epoch!==epoch)return;
      $('#distribution').innerHTML=distribution(table,item(ui.state.runs,c.run_id));
    }
  }else if(ui.tab==='files'&&ui.file){
    const p=await read(ui.file,ui.offset);
    if(ui.epoch!==epoch)return;
    const image=p.kind==='png'?await api('image',{file:ui.file},true):null;
    if(ui.epoch!==epoch)return;
    $('#preview').innerHTML=previewContent(p,image?temporaryURL(image):null);
    $('.highlight')?.scrollIntoView({block:'nearest'});
  }else if(ui.tab==='runs'&&ui.run&&$('#chart')){
    const blob=await api('chart',{run:ui.run},true);
    if(ui.epoch===epoch)$('#chart').src=temporaryURL(blob);
  }
}
function render({top=false,focus=''}={}){
  const epoch=++ui.epoch;
  for(const url of ui.imageURLs)URL.revokeObjectURL(url);
  ui.imageURLs.clear();
  document.documentElement.lang=ui.lang==='zh'?'zh-CN':'en';
  document.documentElement.dataset.theme=ui.theme;
  document.title='Verid · '+t('证据审查','Evidence review');
  $('#app').innerHTML=shell();
  $('#content').innerHTML=({review,files,graph,runs,audit})[ui.tab]();
  if(top)window.scrollTo(0,0);
  if(focus)$(focus)?.focus({preventScroll:true});
  hydrate(epoch).catch(e=>{if(epoch===ui.epoch)notify(message(e),true);});
}

async function operate(action,el){
  if(ui.busy)return;
  const ds=el.dataset,id=ds.id?Number(ds.id):null;
  if(action==='close'){close();return;}
  if(action==='switch'){
    const state=await api(ui.state.readonly?'state':'focus',{study:id});close();selectStudy(state);render({top:true});return;
  }
  if(action==='tab'){
    ui.tab=ds.tab;render({top:true,focus:'[aria-current="page"]'});return;
  }
  if(action==='reload'){
    ui.state=await api('state');ui.cache.clear();render();notify(t('已刷新','Refreshed'));return;
  }
  if(action==='theme'||action==='lang'){
    if(action==='theme')ui.theme=ui.theme==='light'?'dark':'light';
    else ui.lang=ui.lang==='zh'?'en':'zh';
    sessionStorage.setItem(action,ui[action]);render({focus:'[data-action="'+action+'"]'});return;
  }
  if(action==='filter'){
    ui.filter=ds.filter;render({focus:'.filters [aria-pressed="true"]'});return;
  }
  if(action==='pick'||action==='openclaim'){
    ui.claim=id;ui.tab='review';
    if(action==='openclaim')ui.filter='all';
    render({top:action==='openclaim',focus:'.claim-row.selected'});
    if(window.innerWidth<=790)$('#inspector')?.scrollIntoView({block:'start'});
    return;
  }
  if(action==='source'){
    close();ui.file=id;ui.tab='files';ui.row=ds.row?Number(ds.row):null;
    ui.offset=ui.row?Math.floor((ui.row-2)/60)*60:0;
    render({top:true,focus:'.pick-file.selected'});return;
  }
  if(action==='showrun'){
    ui.run=id;ui.tab='runs';render({top:true,focus:'.pick-file.selected'});return;
  }
  if(action==='node'||action==='trace'){
    ui.node=action==='trace'?'c'+id:ds.id;ui.tab='graph';
    const scrolled=$('.node-list')?.scrollTop??0;
    render({top:action==='trace',focus:'.node-list .selected'});
    $('.node-list').scrollTop=scrolled;
    $('.node-list .selected')?.scrollIntoView({block:'nearest'});
    return;
  }
  if(action==='previous'||action==='next'){
    ui.offset=Math.max(0,ui.offset+(action==='next'?60:-60));ui.row=null;render();return;
  }
  if(action==='download'||action==='chart'){
    if(action==='download')download(await api('raw',{file:id},true),item(ui.state.files,id).name);
    else download(await api('chart',{run:id},true),'verid-R'+id+'-means.svg');
    return;
  }
  if(action==='diff'){
    difference(await api('compare',{left:Number(ds.left),right:Number(ds.right)}));return;
  }
  if(action==='older'||action==='more-recent'){
    ui.auditOffset=Math.max(0,ui.auditOffset+(action==='older'?60:-60));render({top:true});return;
  }
  if(action==='compare-revision'){
    reviewChanges(await api('history',{at_revision:id}));return;
  }
  if(action==='incremental'&&ui.anchor){
    const delta=await api('check',ui.anchor);
    show(t('已核验新增记录','Additions checked'),`<p>#${delta.after} → #${delta.events} · ${delta.added} ${t('条新事件','new events')}</p>
      <p>${delta.touched_studies} ${t('项受影响的研究','studies affected')} · ${delta.referenced_objects} ${t('个新增事件引用的对象','objects referenced by additions')}</p>
      <div class="hash">${t('最新事件摘要','Ledger head')}<code>${h(delta.head)}</code></div>
      <p class="warning">${t('只核验上次全库核验的起点、新事件和新引用。没有重查全部旧原件。导出仍需全库核验。','Checks the previous anchor, appended events and their references. Earlier originals were not all rechecked. Exports always require a full check.')}</p>`);
    return;
  }
  if(action==='check'){
    const check=await api('check');
    ui.anchor={after:check.events,head:check.head};render();
    show(t('本地库核验通过','Ledger verified'),`<p>${check.events} ${t('条事件','events')} · ${check.objects} ${t('个内容对象','objects')} · ${check.studies} ${t('项研究','studies')}</p>
      <div class="hash">${t('最新事件摘要','Ledger head')}<code>${h(check.head)}</code></div>
      <p class="muted">${t('本次检查对象摘要、引用和事件链。不能据此证明研究真实性。','Objects, references and event chain verified. This does not establish research authenticity.')}</p>`);
    return;
  }
  openDialog(action,id);
}

async function uploads(form,data){
  const files=Array.from(form.elements.uploads.files);
  if(!files.length)fail('invalid_upload');
  if(files.length>8||files.some(f=>f.size>4194304)||files.reduce((a,f)=>a+f.size,0)>8388608)fail('upload_limit');
  const result=[];
  for(const f of files){
    const buf=new Uint8Array(await f.arrayBuffer());
    let raw='';
    for(let i=0;i<buf.length;i+=24576)raw+=String.fromCharCode(...buf.subarray(i,i+24576));
    result.push({name:f.name,data:btoa(raw),origin:data.origin,unit:data.unit,consent:data.consent==='on',
      license:data.origin==='synthetic'?'synthetic':data.license,
      source:data.origin==='synthetic'?'Reviewer · declared synthetic':data.source});
  }
  return result;
}
function outcome(op,r){
  if(r.failed)return errorMessage(r.code)+(r.row?' · '+t('行','row')+' '+r.row:'');
  if(op==='import')return t('已导入 ','Imported ')+r.added+t(' 份，重复 ',' · skipped ')+r.duplicate;
  return ({
    run:t('复算完成，已更新证据关系','Run completed. Evidence updated.'),
    review:t('复核意见已保存','Review saved'),revise:t('已保存新版本，原件未变','Revision saved. Originals retained.'),
    undo:t('已撤销上次修订','Previous revision restored'),create:t('研究已创建','Study created'),
    claim:t('声明已添加','Claim added'),select:t('当前版本已切换','Active version changed')
  })[op]||t('已保存','Saved');
}
async function submit(form){
  if(ui.busy||!form.getAttribute('data-op'))return;
  const op=form.getAttribute('data-op'),button=$('#confirm'),text=button.textContent;
  const data=Object.fromEntries(new FormData(form));
  for(const key of ['file','source_id','claim','left','right'])if(key in data)data[key]=Number(data[key]);
  if(op==='run')data.approved=true;
  if(op==='create')data.demo=data.demo==='on';
  ui.busy=true;
  $('#dialog-error').textContent='';
  button.disabled=true;button.textContent=t('正在处理…','Working…');
  form.setAttribute('aria-busy','true');
  try{
    if(op==='export'){
      const at_revision=data.at_revision?Number(data.at_revision):ui.state.revision;
      const blob=await api(op,{consent:data.consent==='on',at_revision},true);
      download(blob,'verid-study-'+ui.state.study.id+'-r'+at_revision+'.zip');
      close();notify(t('证据包已生成','Evidence bundle prepared'));return;
    }
    if(op==='updates'){
      const status=await api(op,{consent:data.consent==='on'});updateInfo(status);return;
    }
    const payload=op==='import'?{files:await uploads(form,data)}:data;
    const result=await api(op,payload);
    const r=result.outcome;
    if(op==='create')selectStudy(result.state);
    else ui.state=result.state;
    if(op==='claim'){ui.claim=r.claim;ui.tab='review';ui.filter='all';}
    if(op==='run'){ui.run=r.run;ui.filter='all';if(r.failed)ui.tab='runs';}
    if(op==='import'){ui.tab='files';ui.file=r.files[0];ui.row=null;ui.offset=0;ui.cache.clear();}
    if(op==='revise'||op==='review'||op==='undo')ui.filter='all';
    if(op==='mirror'||op==='require')ui.tab='review';
    close();render({top:['create','import','claim'].includes(op)});
    notify(outcome(op,r),Boolean(r.failed));
  }catch(e){
    $('#dialog-error').textContent=message(e);
    $('#dialog-error').scrollIntoView({block:'nearest'});
  }finally{
    ui.busy=false;button.disabled=false;button.textContent=text;form.removeAttribute('aria-busy');
  }
}

document.addEventListener('click',event=>{
  const el=event.target.closest('button[data-action]');
  if(!el||el.disabled)return;
  operate(el.dataset.action,el).catch(e=>notify(message(e),true));
});
document.addEventListener('submit',event=>{
  event.preventDefault();if(event.target.id==='dialog-form')submit(event.target);
});
$('#modal').addEventListener('cancel',event=>{if(ui.busy)event.preventDefault();});
document.addEventListener('change',event=>{
  const el=event.target;
  if(el.name==='file')runMeta();
  if(el.name==='unit'&&el.closest('[data-op="revise"]')){
    const tolerance=$('input[name=tolerance]');
    if(tolerance&&tolerance.value!=='0'){
      tolerance.value='';
      tolerance.placeholder=t('新单位下的容差','New tolerance');
    }
  }
  if(el.name==='metric'){
    const u=$('select[name=unit]');
    u.disabled=el.value.endsWith('_n');
    if(u.disabled)u.value='count';
    else if(u.value==='count')u.value='unknown';
  }
  if(el.name==='origin'){
    const isPublic=el.value==='public';$('#public-fields').hidden=!isPublic;
    $('input[name=source]').required=isPublic;
  }
  if(el.name==='uploads'){
    const count=el.files.length;
    $('#import-list').textContent=count?t('已选择 ','Selected ')+count+' · '+Array.from(el.files,f=>f.name).join(' / '):'';
  }
});
async function start(){
  try{
    const id=Number(sessionStorage.getItem('study'));
    const state=await api('state',id?{study:id}:{}).catch(e=>{
      if(e.message==='no_study')return api('state',{});throw e;
    });
    selectStudy(state);render();
  }catch(e){
    $('#app').innerHTML=`<main><section class="panel empty"><img width="60" height="60" src="/brand/icon-64.png" alt=""><h1>Verid</h1>
      <p role="alert">${h(message(e))}</p><p>${t('重新启动后，请用新的本机链接打开。','After restarting, open the new private URL.')}</p></section></main>`;
  }
}
start();
