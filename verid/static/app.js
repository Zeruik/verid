import {$,ui,h,t,num,item,picked,btn,icon,errorMessage,statusLabel} from './ui.js';
import {shell,review,distribution,citation} from './workbench.js';
import {files,previewContent,graph,runs,audit} from './panels.js';
import {show,close,openDialog,difference,runMeta,reviewChanges,updateInfo,recoveryPlan,recoveryReceipt} from './dialogs.js';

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
async function api(op,payload={},binary=false,signal=undefined,onHeaders=undefined){
  if(!key)fail('unauthorized');
  const sid=ui.state?.study.id;
  let response;
  try{
    response=await fetch('/api/'+op,{method:'POST',signal,credentials:'omit',cache:'no-store',
      headers:{'Content-Type':'application/json','X-Verid-Key':key},
      body:JSON.stringify({study:sid,revision:ui.state?.revision,...payload})});
  }catch{fail('network');}
  onHeaders?.();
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
  if(ui.busy){if(action==='close')cancelLineage();return;}
  const ds=el.dataset,id=ds.id?Number(ds.id):null;
  if(action==='close'){close();return;}
  if(action==='open-lineage'){
    show(t('核对依赖清单','Inspect dependency manifest'),`
      <p>${t('仅限合成清单。明文可关联，旧下载无法召回。此步骤不读取原件，不生成复算回执。','Synthetic manifests only. Plaintext is linkable and cannot be recalled. No original read or replay receipt here.')}</p>
      <p>${t('本页仅保留最近五次等待阶段，刷新即清空。取消或超时不保证本地服务已停止。','Last five waits in this page only, cleared on reload. Cancellation or timeout cannot confirm service termination.')}</p>
      ${waitHistory()}
      <label>JSON-LD / Verid JSON<input type="file" name="manifest" required accept=".jsonld,.json"></label>
      <label>${t('另行取得的清单 SHA-256','Separately trusted manifest SHA-256')}<input required autocomplete="off" name="digest" pattern="[a-fA-F0-9]{64}" maxlength="64"></label>
      <label class="agree"><input type="checkbox" required name="approve">${t('批准本地只读核对清单','Approve local read-only inspection')}</label>`,
      'inspect-lineage',t('只读核对','Inspect'));return;
  }
  if(action==='open-brief'){
    show(t('核对精简记录','Check minimal record'),`
      <label>${t('精简记录','Minimal record')} JSON<input type="file" required name="brief" accept=".json"></label>
      <label>SHA-256<input name="digest" required maxlength="64" pattern="[a-fA-F0-9]{64}"></label>
      <label>${t('可选记录 B · 比较重复披露','Optional record B · compare disclosures')}<input type="file" name="second" accept=".json"></label>
      <label>B · SHA-256<input name="secondHash" maxlength="64" pattern="[a-fA-F0-9]{64}"></label>
      <p>${t('仅有记录时只核对格式与独立摘要。可另选获授权的未加密完整测量包，核对所选结果是否相符。','Record alone checks format and a separate digest. Optionally replay a separately authorized unencrypted package to compare disclosed flags.')}</p>
      <label>${t('可选完整包','Optional full package')}<input type="file" name="package" accept=".json"></label>
      <label>${t('完整包独立摘要','Separate package SHA-256')}<input name="packageHash" maxlength="64" pattern="[a-fA-F0-9]{64}"></label>
      <label class="agree"><input type="checkbox" name="originals">${t('有权在本机复算完整合成原件、未选列和校准','Authorize local replay of full synthetic originals, unused columns and calibration')}</label>
      <label class="agree"><input type="checkbox" required name="approve">${t('批准在本机核对所选精简记录','Approve local inspection of selected records')}</label>`,
      'inspect-brief',t('核对','Check'));return;
  }
  if(action==='open-tree'){
    show(t('审阅修订分支','Review revision branches'),`
      <p>${t('选择同一棵树的关系文件，另填各文件独立保管的摘要，顺序不限。摘要可关联。','Choose links from one tree and supply their independently kept hashes in any order. Hashes are linkable.')}</p>
      <label>${t('关系文件','Links')} · 1–32 JSON<input required multiple type="file" name="links" accept=".json"></label>
      <label>SHA-256 · ${t('每行一个','one per line')}<textarea name="anchors" rows="4" maxlength="2400" required></textarea></label>
      <label>${t('完整测量包，可选 · 最多 8 份，合计 6 MiB','Optional measurement packages · up to 8, total 6 MiB')}<input multiple type="file" name="packages" accept=".json"></label>
      <label class="agree"><input type="checkbox" name="originals">${t('批准复算所选未加密合成包，含未选列、元数据和校准','Replay selected unencrypted synthetic packages including unused columns, metadata and calibration')}</label>
      <label class="agree"><input required type="checkbox" name="approve">${t('仅在本机核对所选关系和事件','Inspect selected links and events locally')}</label>`,
      'inspect-tree',t('查看分支','View branches'),true);return;
  }
  if(action==='open-link'){
    show(t('核对报告关系','Inspect a report link'),`
      <p>${t('仅核对摘要不能复算。两份完整包可选，未加密，含未选列。','A digest alone cannot replay results. Optional unencrypted packages include unused columns.')}</p>
      <label>${t('关系文件','Link file')} JSON<input required type="file" name="link" accept=".json"></label>
      <label>SHA-256<input name="digest" required maxlength="64" pattern="[a-fA-F0-9]{64}"></label>
      <label>${t('父包','Parent')}<input type="file" name="parent" accept=".json"></label>
      <label>${t('新包','Child')}<input type="file" name="child" accept=".json"></label>
      <label class="agree"><input type="checkbox" name="originals">${t('允许复算所选完整包的所有合成原件和校准','Allow replay of all selected synthetic originals and checks')}</label>
      <label class="agree"><input type="checkbox" name="approve" required>${t('批准本地核对关系文件','Approve local link inspection')}</label>`,
      'inspect-link',t('核对','Inspect'));return;
  }
  if(action==='open-lab'){
    show(t('复验私有测量包','Verify private measurement package'),`
      <p class="warning">${t('包含两份完整合成原件和校准记录。核对独立摘要并确认两份原件的使用权。只读复算，无法查询当前撤销状态。','Includes two full synthetic originals and calibration records. Confirm permission and a separate digest. Read-only replay cannot establish current withdrawal.')}</p>
      <label>JSON · ≤ 3 MiB<input required type="file" name="package" accept=".json"></label>
      <label>SHA-256<input name="digest" required maxlength="64" pattern="[a-fA-F0-9]{64}"></label>
      <label class="agree"><input type="checkbox" required name="approve">${t('批准本地读取两份合成原件、校准和单位换算','Approve both synthetic originals, calibration and conversion locally')}</label>`,
      'inspect-lab',t('独立复验','Recompute'));return;
  }
  if(action==='renew'){
    const saved=approvedPreviews.get(el.form);
    if(!saved?.result)fail('consent_required');
    const {result:r,request}=saved;
    const pick=(x,i)=>{
      const eligible=ui.state.statistics.filter(s=>s.file===x.active&&s.enabled&&s.packet.result.recipe===x.recipe&&
        s.packet.projection.scope.unit===x.unit&&s.packet.projection.scope.column===x.column);
      return `<label>${i?t('右侧当前声明','Right current claim'):t('左侧当前声明','Left current claim')} · F${x.active} · C${x.column} · ${h(x.unit)}
        <select name="${i?'right':'left'}" required><option value="">${eligible.length?t('请选择','Choose'):t('需先在当前原件记录同列同方法声明','Record a matching claim on the current file first')}</option>
        ${eligible.map(z=>`<option value="${z.id}">Z${z.id} · ${h(z.packet.claim.stated)} · ${statusLabel(z.status)}</option>`).join('')}</select></label>`;
    };
    show(t('复核当前版本','Review current versions'),`
      <p>${t('锁定旧包及其左右顺序。沿用键列、统计列、方法和声明单位，分别选择当前有效声明。','Keep prior side order, keys, columns, recipe and declared units. Choose both current claims.')}</p>
      ${r.sides.map(pick).join('')}
      <p>${t('当前校准文件','Current calibration')} F${request.calibration_file} · ${t('旧包摘要','Prior digest')} <code>${h(request.prior_package)}</code></p>
      <label class="agree"><input required type="checkbox" name="consent">${t('批准本地复核旧包与当前两份完整合成原件、校准版本和统计声明，仅预览','Approve local preview of old evidence, both complete current synthetic originals, calibration versions and claims')}</label>`,
      'renew',t('复算并预览','Recompute and preview'),true);
    approvedPreviews.set($('#dialog-form'),{study:request.study,revision:request.revision,key_column:request.key_column,
      calibration_file:request.calibration_file,approve_calibrations:true,include_originals:true,approve_renewal:true,
      baseline:{left:request.left,right:request.right,digest:request.prior_package,conversion:request.confirm_conversion||null},lab:'preview'});return;
  }
  if(action==='prepare-lab'||action==='prepare-brief'){
    const minimal=action==='prepare-brief';
    const saved=approvedPreviews.get(el.form);
    if(!saved?.raw)fail('consent_required');
    const doc=JSON.parse(saved.raw);
    show(t('加入校准依据','Add calibration evidence'),`
      ${minimal?`<h3>${t('只选择允许披露的问题，至少一项','Select at least one question to disclose')}</h3>
        ${Object.entries(briefFields()).map(([key,title])=>`<label class="agree"><input type="checkbox" name="${key}">${title}</label>`).join('')}
        <p>${t('完整原件只用于本地核对。精简文件不含来源摘要，单独拿到它无法复算。','Originals remain local. Minimal records exclude source hashes and cannot replay alone.')}</p>`:''}
      <p class="warning">${t('私有包会包含两份完整原件，包括未选列和元数据，未加密。只使用可披露的合成材料。','This unencrypted package includes both full originals, unselected columns and metadata. Use only synthetic materials cleared for disclosure.')}</p>
      <p>${t('按左、右顺序各填一行。测量日和有效期用 YYYY-MM-DD，容差与读数同单位。以下仅为列名和绑定前缀，请从校准记录补齐。','One row per side, left first. Use YYYY-MM-DD and the reading unit for tolerance. Complete these prefixes from calibration evidence.')}</p>
      <pre id="calibration-schema">side,source_sha256,version,unit,measured,valid_from,valid_through,standard,reading,tolerance
${doc.sources.map((s,i)=>[i?'right':'left',s.sha256,s.version,doc.claims[i].unit,''].join(',')).join('\n')}</pre>
      <label>${t('校准记录','Calibration')} · CSV<input type="file" required name="calibration" accept=".csv"></label>
      <label class="agree"><input required type="checkbox" name="approve">${minimal?t('授权本地核对两份合成原件和校准记录，不保存完整包','Check both synthetic originals and calibration locally without saving a full package'):t('有权在本地打包这两份完整合成原件和校准记录','I can package both full synthetic originals and calibration locally')}</label>`,
      'prepare-lab',t('核对并预览','Check and preview'),true);
    approvedPreviews.set($('#dialog-form'),{...saved,minimal});return;
  }
  if(action==='recovery'){
    ui.busy=true;
    try{
      const plan=await api('recovery');
      recoveryPlan(plan);
      approvedPreviews.set($('#dialog-form'),{plan});
    }finally{ui.busy=false;}
    return;
  }
  if(action==='copy-full'||action==='copy-prefix'){
    const plan=approvedPreviews.get($('#dialog-form'))?.plan;
    if(!plan||ui.state.readonly)fail('consent_required');
    const mode=action==='copy-full'?'full':'prefix';
    recoveryPlan(plan,mode);
    approvedPreviews.set($('#dialog-form'),{plan,mode});return;
  }
  if(action==='demo'){
    ui.busy=true;el.disabled=true;const original=el.textContent;
    el.textContent=t('正在导入…','Loading…');
    try{
      const result=await api('create',{demo:true,name:'Two-group measurements'});
      selectStudy(result.state);render({top:true});
      notify(t('已新建合成案例。请先检查声明，再授权复算。','New synthetic study. Inspect claims before approving a run.'));
    }finally{ui.busy=false;if(el.isConnected){el.disabled=false;el.textContent=original;}}
    return;
  }
  if(action==='record-stat'){
    const preview=approvedPreviews.get($('#dialog-form'));
    if(!preview?.request||preview.raw!==$('#column-json').textContent||preview.digest!==$('#slice-hash').textContent)fail('consent_required');
    const {projection:p,result:r,claim:c}=JSON.parse(preview.raw);
    show(t('记录到本地证据图','Record in local graph'),`
      <h3>${statLine(r,c,p.scope.unit)}</h3>${statTrace(r,p.scope.unit)}
      <p>F${preview.request.file} · v${p.scope.version} · ${t('列','Column')} ${p.scope.column} · ${t('行','Rows')} ${p.scope.first_row}–${p.scope.last_row}</p>
      <div class="hash">SHA-256<code id="record-hash">${h(preview.digest)}</code></div>
      <p class="warning">${t('追加所选数值与声明，撤销仍保留历史，完整研究导出包含这些记录。旧版无法读取新事件，0.1.6 可能提示 study_corrupt。请先取消，前往审计历史的「全库备份与回退」创建备份。','Values and claim remain in history and full exports after withdrawal. Older releases cannot read new events. 0.1.6 may report study_corrupt. Cancel to back up first under Event history → Backup and rollback.')}</p>
      <label class="agree"><input required type="checkbox" name="persist">${t('授权核对本地原件并记录此声明，不下载','Authorize local source verification and recording without downloading')}</label>`,
      'save-stat',t('确认记录','Record'));
    approvedPreviews.set($('#dialog-form'),preview);return;
  }
  if(action==='toggle-stat'){
    const stat=item(ui.state.statistics,id);
    show(stat.enabled?t('撤销声明','Withdraw claim'):t('恢复声明','Restore claim'),`
      <p>Z${id} · ${t('保留原始版本和所有操作。','The original version and all actions remain in history.')}</p>
      <input type="hidden" name="stat" value="${id}">
      <label>${t('理由','Reason')}<input name="reason" required maxlength="300"></label>`,
      'toggle-stat',t('确认','Confirm'));return;
  }
  if(action==='reconcile'){
    const {statistics:records,files,study,revision}=ui.state;
    const s=item(records,id),f=item(files,s.file);
    const candidates=records.filter(x=>x.current_file!==s.current_file);
    const {header}=await read(s.file);
    if(!el.isConnected||ui.state.revision!==revision||$('#modal').open)return;
    const label=x=>{
      const src=item(files,x.file),p=x.packet.projection.scope;
      return `Z${x.id} · F${src.id} v${src.version} · ${h(src.name)} · C${p.column} · ${h(statistics()[x.packet.result.recipe])} · ${h(p.unit)}
        ${x.enabled?'':t('已撤销','Withdrawn')} ${src.active?'':t('旧版','Earlier version')}`;
    };
    show(t('跨来源逐行核对','Check rows across sources'),`
      <p>${label(s)} · ${h(header[s.packet.projection.scope.column-1])}</p>
      <label>${t('另一个来源的声明','Claim on a different source')}
        <select required name="right"><option value="">${t('请选择','Choose')}</option>
        ${candidates.map(x=>`<option value="${x.id}">${label(x)}</option>`).join('')}</select></label>
      <label>${t('左表稳定键','Stable key in the left table')}
        <select required name="matchKey"><option value="">${t('请选择','Choose')}</option>
        ${header.map((v,i)=>i+1===s.packet.projection.scope.column?'':`<option value="${i+1}">C${i+1} · ${h(v)}</option>`).join('')}</select></label>
      <p>${t('按唯一同名表头找右表键列，精确匹配非空键。复算两份锁定原件的全部行。同名测量列及方法须一致。不同物理单位需另行确认换算。','The right key must have the same unique header. Match exact nonempty keys. Recompute all rows of both pinned originals. Measurement headers and methods must agree. Physical conversion requires separate approval.')}</p>
      <label>${t('可选 · 校准 CSV 版本链（仅查看）','Optional · Calibration CSV history (view only)')}
        <select name="calFile"><option value="">${t('不读取校准文件','Skip calibration')}</option>
        ${files.filter(v=>v.active&&v.kind==='csv'&&v.origin==='synthetic'&&v.id!==s.current_file).map(v=>
          `<option value="${v.id}">F${v.id} v${v.version} · ${h(v.name)}</option>`).join('')}</select></label>
      <section id="cal-options" hidden>
        <p>${t('选独立导入的校准 CSV。核对本研究下同名的全部版本（最多 16 版）。不会改写原件或生成下载。','Choose a separately imported calibration CSV. Check all same-name versions in this study (up to 16). No edits or downloads.')}</p>
        <label>${t('可选 · 旧完整测量包 SHA-256','Optional · Prior full measurement package SHA-256')}
          <input name="priorPackage" autocomplete="off" pattern="[a-fA-F0-9]{64}" maxlength="64"></label>
        <label class="agree"><input type="checkbox" name="calConsent">${t('另行批准本地核对这些合成校准版本','Also approve local review of these synthetic calibration versions')}</label>
      </section>
      <label>${t('可选 · 旧双来源差异报告 SHA-256（不要填整包摘要）','Optional · Previous comparison SHA-256 (not the full package digest)')}
        <input name="priorReview" pattern="[a-fA-F0-9]{64}" maxlength="64" autocomplete="off"></label>
      <label class="agree"><input required name="consent" type="checkbox">${t('我有权核对这两份合成原件，批准仅在本地读取','I may check both synthetic originals and approve this local read')}</label>`,
      'reconcile',t('核对两份原件','Check both originals'),true);
    approvedPreviews.set($('#dialog-form'),{left:id,revision,study:study.id});return;
  }
  if(action==='impact'){
    const s=item(ui.state.statistics,id),f=item(ui.state.files,s.current_file);
    const unit=s.packet.projection.scope.unit,revision=ui.state.revision;
    const choices=s.alternatives.map(n=>item(ui.state.files,n));
    const selected=choices.find(x=>x.id===f.id)||choices.at(-1);
    const {header}=await read(s.file);
    if(!el.isConnected||ui.state.revision!==revision||$('#modal').open)return;
    show(t('换版影响试算','Source change impact'),`
      <p>Z${id} · ${t('锁定原件','Pinned original')} F${s.file} · v${item(ui.state.files,s.file).version}</p>
      <p id="impact-method">C${s.packet.projection.scope.column} · ${h(header[s.packet.projection.scope.column-1])} · ${h(statistics()[s.packet.result.recipe])} · ${h(s.packet.result.unit_power===2?statUnit(unit):unit)}</p>
      <p>${t('请核对两版记录的测量单位和键的含义。锁定文件单位','Check both units and key definitions. Pinned file unit')} · ${h(item(ui.state.files,s.file).unit)}</p>
      <label>${t('只读对照版本（不切换活动文件）','Compare without switching active file')}
        <select autofocus name="target">${choices.map(x=>`<option value="${x.id}" ${x.id===selected.id?'selected':''}>F${x.id} · v${x.version} · ${h(x.unit)} ${x.id===f.id?t('（活动）','(active)'):''}</option>`).join('')}</select></label>
      <p>${t('全库完整性核验后，仅重解析本研究选定的两个合成原件。按相同列位置和唯一表头比较，新增行计入试算。未改变声明或分享数据。','Check ledger integrity, then reparse only the two synthetic originals in this study. Compare the same column position and unique header, including additional rows. No edits or sharing.')}</p>
      <label>${t('可选 · 我选择以下列作为两版稳定键','Optional · Use this column as a stable key across versions')}
        <select name="pairKey"><option value="">${t('仅按位置，不配对','Positions only, no pairing')}</option>
        ${header.map((v,i)=>i+1===s.packet.projection.scope.column?'':`<option value="${i+1}">C${i+1} · ${h(v)}</option>`).join('')}</select></label>
      <p>${t('按解析后的文本精确匹配。两版键须唯一且非空。统计覆盖各版全部行，含未配对的行。配对后可比较移除、更新和加入的六种假设顺序。','Exact parsed text only. Keys must be unique and nonempty in each version. Statistics include all rows, even unmatched ones. Pairing allows six hypothetical orders of removal, update and addition.')}</p>
      ${sharedSelection(s)}
      <label id="unit-assumption" class="agree" ${selected.unit==='unknown'?'':'hidden'}><input type="checkbox" name="assume">${t('当前文件单位未知，允许假设沿用','Unit unknown. Allow assuming')} ${h(unit)}</label>
      <label class="agree"><input required type="checkbox" name="consent">${t('批准本次只读对照','Approve this read-only comparison')}</label>`,
      'impact',t('只读试算','Compare'));
    approvedPreviews.set($('#dialog-form'),{stat:id,current:f.id,revision,study:ui.state.study.id});return;
  }
  if(action==='lineage'){
    const s=item(ui.state.statistics,id);
    const peers=ui.state.statistics.filter(x=>x.enabled&&x.file===s.file&&x.current_file===s.file&&
      x.packet.result.recipe!==s.packet.result.recipe&&x.packet.result.input_sha256===s.packet.result.input_sha256);
    const others=ui.state.statistics.filter(x=>x.enabled&&x.file===x.current_file&&x.file!==s.file);
    show(t('统计依赖清单','Statistical provenance'),`
      <strong>A · ${t('共享一列的两项声明','Two claims sharing one column')}</strong>
      <p>Z${id} · ${h(s.packet.result.recipe)} · F${s.file} v${s.packet.projection.scope.version}</p>
      <p>${t('仅限同一当前合成列、相同单位、不同算法的有效声明。默认只含合成来源类型、方法、关系和本次清单标识。','Active claims on the same current synthetic column and unit with different methods only. Defaults to synthetic source type, methods, relationships and document-scoped IDs.')}</p>
      ${peers.length?`<label>${t('第二项声明','Second claim')}<select name="peer" required><option value="">—</option>${peers.map(x=>`<option value="${x.id}">Z${x.id} · ${h(x.packet.result.recipe)} · ${h(x.packet.claim.stated)}</option>`).join('')}</select></label>
      <label class="agree"><input type="checkbox" name="source">${t('附原件 SHA-256、版本和列序号','Include original SHA-256, version and column index')}</label>
      <label class="agree"><input type="checkbox" name="numbers">${t('附行数、声明单位、幂、分母、精确结果、声明值和判定','Include count, declared unit, powers, divisors, exact results, stated values and verdicts')}</label>
      ${others.length?`<label>${t('可选 B · 同单位另一原件的一项声明，不配对样本','Optional B · one claim on another original with the same unit. No sample pairing.')}
      <select name="extra"><option value="">—</option>${others.map(x=>`<option value="${x.id}">Z${x.id} · F${x.file} · ${h(x.packet.result.recipe)} · C${x.packet.projection.scope.column} · ${h(x.packet.projection.scope.unit)} · ${h(x.packet.claim.stated)}</option>`).join('')}</select></label>
      <fieldset hidden id="extra-scope"><legend>B</legend>
      <p>${t('可选 · 填两表样本键列号，仅本机核对同名列的唯一键集合。不填则关系未知。不会按行号或数值推断身份。','Optional local check of unique key sets with matching headers. Leave both blank for unknown. Rows and values never establish identity.')}</p>
      <label>A · ${t('键列号','Key column')}<input name="keyA" type="number" min="1" max="1024"></label>
      <label>B · ${t('键列号','Key column')}<input name="keyB" type="number" min="1" max="1024"></label>
      <label class="agree"><input type="checkbox" name="sourceB">${t('附 B 原件摘要、版本和列号','Include B digest, version and column')}</label>
      <label class="agree"><input type="checkbox" name="numbersB">${t('附 B 精确值、行数、单位、分母、声明及判定','Include B values, count, unit, divisor, claim and verdict')}</label>
      <label class="agree"><input type="checkbox" name="approveB">${t('另行批准读取并复算 B','Separately approve reading and replaying B')}</label></fieldset>`:''}
      <label class="agree"><input required type="checkbox" name="consent">${t('批准本地读取 A 并复算以预览明文清单','Approve local original read and replay for plaintext preview')}</label>`:t('请先在同一列记录另一种统计量。','Record another statistic on this column first.')}`,
      peers.length?'lineage':'',peers.length?t('复算并预览','Replay and preview'):'',true);
    const form=$('#dialog-form');
    approvedPreviews.set(form,{anchor:id,revision:ui.state.revision,study:ui.state.study.id});
    form.addEventListener('input',e=>{
      impactChecks.delete(form);
      if(e.target.name==='extra'){
        $('#extra-scope').hidden=!e.target.value;
        form.elements.approveB.required=!!e.target.value;
        form.elements.keyA.value=form.elements.keyB.value='';
        form.elements.sourceB.checked=form.elements.numbersB.checked=false;
      }
      if(!['consent','approveB'].includes(e.target.name)&&form.elements.approveB)form.elements.approveB.checked=false;
      if(e.target.name!=='consent'&&form.elements.consent)form.elements.consent.checked=false;
    });
    return;
  }
  if(action==='recheck-stat'){
    const stat=item(ui.state.statistics,id);
    show(t('复算记录版本','Recompute recorded version'),`
      <p>Z${id} · F${stat.file} · v${stat.packet.projection.scope.version}</p>
      <input type="hidden" name="stat" value="${id}">
      <label class="agree"><input required type="checkbox" name="consent">${t('允许读取此合成原件，隔离解析并复算。','Allow isolated parsing and recomputation of this synthetic original.')}</label>`,
      'recheck-stat',t('只读复算','Recompute read-only'));return;
  }
  if(action==='column'){
    const f=item(ui.state.files,id),revision=ui.state.revision;
    const {header,total}=await read(id);
    if(!el.isConnected||ui.state.revision!==revision||$('#modal').open)return;
    const units=f.unit==='unknown'?['1','%','ms','s','mm','cm','m','g','kg','count']:[f.unit];
    show(t('核对一列的统计量','Review a column statistic'),`
      <p>${h(f.name)} · v${f.version} · ${total} ${t('行，全部参与计算，不跳过缺失值。','rows. Every row is used. Missing values are rejected.')}</p>
      <input type="hidden" name="file" value="${id}">
      <label>${t('数值列','Measurement column')}<select autofocus required name="column"><option value="">—</option>
      ${header.map((v,i)=>`<option value="${i+1}">${i+1} · ${h(v)}</option>`).join('')}</select></label>
      <label>${t('单位','Unit')}<select required name="unit">${units.length>1?'<option value="">—</option>':''}
      ${units.map(u=>`<option>${h(u)}</option>`).join('')}</select></label>
      <label>${t('统计方法','Statistic')}<select name="recipe">
        ${Object.entries(statistics()).map(([key,label])=>`<option value="${key}">${label}</option>`).join('')}
      </select></label>
      <label>${t('声明值','Claimed value')}<input required name="claimed" maxlength="70" aria-describedby="claim-hint"></label>
      <small id="claim-hint" aria-live="polite">${t('均值使用原单位，输入十进制数。','Mean in the input unit. Enter a decimal.')}</small>
      <p>${t('最多 256 行。请勿选择身份编号。只在本机预览，不写入研究。','Up to 256 rows. Avoid identifiers. Local preview only. No study writes.')}</p>
      <label class="agree"><input type="checkbox" required name="consent">${t('我有权使用这列合成数据','I have permission to use this synthetic column')}</label>`,
      'column',t('预览披露范围','Preview disclosure'));return;
  }
  if(action==='open-impact'){
    show(t('复验差异报告','Verify comparison report'),`
      <p>${t('先选择报告并填入另行取得的可信摘要。本步只在浏览器检查报告，不读取原件。','Select a report and enter a trusted digest obtained separately. This step checks only the report in your browser.')}</p>
      <p class="warning">${t('报告中的精确值、配对行号和原件摘要可能关联到研究。请勿当作匿名材料转发。','Exact values, paired rows and file digests may identify a study. Do not treat reports as anonymous.')}</p>
      <label>${t('差异报告','Comparison report')} · JSON<input type="file" required name="reportFile" accept=".json"></label>
      <label>SHA-256<input name="digest" required maxlength="64" pattern="[a-fA-F0-9]{64}"></label>`,
      'preview-received',t('核对报告摘要','Check report digest'));return;
  }
  if(action==='open-column'||action==='compare-column'){
    const previous=action==='compare-column'?approvedPreviews.get($('#dialog-form')):null;
    show(t('复验列统计量','Verify a column statistic'),`
      <p>${t('请另行取得可信摘要。只在本机复算，不导入或合并。','Obtain the digest separately. Local calculation only. No import or merge.')}</p>
      <label>JSON<input type="file" name="sliceFile" required></label>
      <label>SHA-256<input name="digest" required pattern="[a-fA-F0-9]{64}" maxlength="64"></label>`,
      'inspect-column',t('只读复验','Verify read-only'));
    if(previous)approvedPreviews.set($('#dialog-form'),previous);
    return;
  }
  if(action==='open-slice'){
    show(t('复验单条合成声明','Check one synthetic claim'),`
      <p>${t('仅限内置案例。请从另一可信渠道取得摘要。匹配后交给本机服务只读复算，不写入当前研究。','Built-in examples only. Obtain the digest separately. Matching files go to the local service for a read-only calculation. No merge.')}</p>
      <label>JSON<input type="file" name="sliceFile" required></label>
      <label>SHA-256<input name="digest" required pattern="[a-fA-F0-9]{64}" maxlength="64"></label>`,
      'inspect-slice',t('核对并复算','Check and calculate'));return;
  }
  if(action==='slice'){
    const result=await api('slice',{claim:id,consent:true});
    if(!el.isConnected||$('#modal').open)return;
    const doc=JSON.parse(result.raw);
    show(t('确认单条声明范围','Review one claim'),`
      <p>C${id} · ${h(doc.metric)} · ${h(doc.value)} → ${h(doc.computed)} · ${h(doc.status)}</p>
      <p>${t('包含两份完整合成原件、声明值、版本、运行编号和依赖摘要。原件可能提及其他数值。排除批注、其他原件和脚本正文。标识可关联，不能保证匿名。','Two complete synthetic files, claim values, revision, run IDs and dependency digests. Files may mention other values. No notes, other files or script bodies. IDs can be linked. No anonymity guarantee.')}</p>
      <ul>${Object.keys(doc.files).map(n=>`<li>${h(n)}</li>`).join('')}</ul>
      <p>${t('另行保存此摘要，供收件人在审计历史中复验。','Keep this digest separately for verification in History.')}</p>
      <div class="hash">SHA-256<code id="slice-hash">${h(result.digest)}</code></div>
      <label class="agree"><input type="checkbox" name="approve" required>${t('授权保存以上文件和依赖','Approve saving these files and dependencies')}</label>`,
      'save-slice',t('本地下载','Save locally'),true);
    approvedPreviews.set($('#dialog-form'),result);return;
  }
  if(action==='receipt'){
    show(t('查看核验回执','Open receipt'),`<p>${t('选择 verify --receipt 的 JSON 或 --attempt 的 JSONL 记录。仅在浏览器中查看，不上传文件、不写库、不重放。','Choose JSON from verify --receipt or JSONL from --attempt. Local viewing only. No upload, database writes or replay.')}</p>
      <label>${t('回执','Receipt')} · JSON / JSONL<input type="file" name="receiptFile" required></label>
      <label>${t('可选：对照另一次尝试（两份均需 JSONL）','Optional second attempt (both must be JSONL)')}<input type="file" name="attemptB"></label>
      <label>${t('可选：核对证据包摘要','Optional archive for digest comparison')} · ZIP<input type="file" name="archiveFile"></label>`,
      'receipt',t('查看','Inspect'));return;
  }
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

function encodeBytes(buf){
  let raw='';
  for(let i=0;i<buf.length;i+=24576)raw+=String.fromCharCode(...buf.subarray(i,i+24576));
  return btoa(raw);
}
async function uploads(form,data){
  const files=Array.from(form.elements.uploads.files);
  if(!files.length)fail('invalid_upload');
  if(files.length>8||files.some(f=>f.size>4194304)||files.reduce((a,f)=>a+f.size,0)>8388608)fail('upload_limit');
  const result=[];
  for(const f of files){
    const buf=new Uint8Array(await f.arrayBuffer());
    result.push({name:f.name,data:encodeBytes(buf),origin:data.origin,unit:data.unit,consent:data.consent==='on',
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
async function readAttempt(raw){
  const lines=raw.split('\n'),tail=lines.pop();
  const valid=ok=>{if(!ok)throw Error('invalid attempt');};
  const parse=line=>{
    const row=JSON.parse(line);
    valid(row&&typeof row==='object'&&JSON.stringify(row)===line);
    return row;
  };
  const digest=s=>typeof s==='string'&&/^[0-9a-f]{64}$/.test(s);
  const timing=n=>Number.isSafeInteger(n)&&n>=0;
  const header=parse(lines.shift());
  const bound=header.format==='verid-attempt/2';
  valid((bound||header.format==='verid-attempt/1')&&digest(header.expected)&&
    ['inspect','compatible','strict'].includes(header.mode)&&
    [header.version,header.python,header.platform].every(v=>typeof v==='string'&&/^[\w.\-]{1,36}$/.test(v)));
  const steps=[],charts=[],numbers=new Set(),originals=new Set();
  const next={
    read:['identity'],identity:['container'],container:['manifest'],manifest:['ledger'],ledger:['graph'],
    graph:['original','numeric','render'],original:['parse','original','numeric','render'],
    parse:['original','numeric','render'],numeric:['numeric','chart','render'],chart:['numeric','render'],
    render:['compatibility'],compatibility:['replay'],replay:['replay']
  };
  let observed=null,end=null;
  for(const line of lines){
    const row=parse(line);
    valid(!end);
    if('end' in row){
      if(bound){
        const suffix=',"commit_sha256":"'+row.commit_sha256+'"}\n';
        if(!digest(row.commit_sha256)||!raw.endsWith(suffix))throw Error('commit');
        const bytes=new TextEncoder().encode(raw.slice(0,-suffix.length));
        const hash=await crypto.subtle.digest('SHA-256',bytes);
        const hex=Array.from(new Uint8Array(hash),v=>v.toString(16).padStart(2,'0')).join('');
        if(hex!==row.commit_sha256)throw Error('commit');
      }else valid(!('commit_sha256' in row));
      valid(row.end===steps.length&&steps.length&&timing(row.last_ms)&&!tail);
      valid(row.observed===observed||(steps.at(-1).phase==='identity'&&digest(row.observed)));
      observed=row.observed;
      if(row.status==='ok'){
        const replay=steps.filter(s=>s.phase==='replay').map(s=>s.id);
        valid(observed===header.expected&&['compatibility','replay'].includes(steps.at(-1).phase)&&
          JSON.stringify(replay)===JSON.stringify(row.replayed)&&Array.isArray(row.skipped));
        const skipped=new Set(row.skipped);
        valid(skipped.size===row.skipped.length&&row.skipped.every(n=>charts.includes(n))&&
          (header.mode==='compatible'||!skipped.size));
        const required=header.mode==='inspect'?[]:charts.filter(n=>!skipped.has(n));
        valid(JSON.stringify(required)===JSON.stringify(replay));
      }else valid(row.replayed===null&&row.skipped===null);
      end=row;
      continue;
    }
    valid(row.step===steps.length+1&&row.step<=2048);
    if(!steps.length)valid(row.phase==='read'&&row.prior_ms===null);
    else{
      valid(timing(row.prior_ms));
      Object.assign(steps.at(-1),{ms:row.prior_ms,status:'ok'});
    }
    if(row.phase==='container'){
      valid(!observed&&row.step===3&&steps.at(-1).phase==='identity'&&row.observed===header.expected);
      observed=row.observed;
    }else valid(row.observed===null);
    valid(row.step<3||observed!==null);
    valid(typeof row.phase==='string'&&Object.hasOwn(next,row.phase)&&(!steps.length||next[steps.at(-1).phase].includes(row.phase)));
    if(['original','parse','numeric','chart','replay'].includes(row.phase)){
      valid(Number.isSafeInteger(row.item)&&row.item>0);
      if(row.phase==='parse'||row.phase==='chart')valid(row.item===steps.at(-1).id);
      if(row.phase==='original'||row.phase==='numeric'){
        const seen=row.phase==='original'?originals:numbers;
        valid(!seen.has(row.item));seen.add(row.item);
      }
      if(row.phase==='chart')charts.push(row.item);
      if(row.phase==='replay')valid(header.mode!=='inspect'&&charts.includes(row.item));
    }else valid(row.item===null);
    const step={phase:row.phase};
    if(row.item!==null)step.id=row.item;
    steps.push(step);
  }
  if(!steps.length)steps.push({phase:'pending'});
  const status=end?end.status:'incomplete';
  valid(typeof status==='string'&&/^[a-z][a-z0-9_]{0,63}$/.test(status)&&(!end||status!=='incomplete'));
  Object.assign(steps.at(-1),{ms:end?end.last_ms:null,status});
  return {format:'verid-check/1',archive_sha256:observed,steps,status,header,end};
}

async function inspectReceipt(form){
  const phases=new Map([
    ['read',t('读取文件','Read file')],['identity',t('包摘要','Archive digest')],
    ['container',t('归档结构','ZIP structure')],['manifest',t('清单','Manifest')],
    ['ledger',t('审计链','Ledger')],['graph',t('证据图','Evidence graph')],
    ['original',t('原件','Original')],['parse',t('隔离解析','Isolated parsing')],
    ['numeric',t('数值','Numbers')],['chart',t('图表','Chart')],
    ['render',t('报告重建','Report rebuild')],['compatibility',t('配方兼容性','Recipe compatibility')],
    ['replay',t('隔离复算','Isolated replay')]
  ]);
  const file=form.elements.receiptFile.files[0],archive=form.elements.archiveFile.files[0];
  const second=form.elements.attemptB.files[0];
  const current=()=>form.isConnected&&$('#modal').open&&file===form.elements.receiptFile.files[0]&&
    archive===form.elements.archiveFile.files[0]&&second===form.elements.attemptB.files[0];
  if(!file||file.size>512*1024||archive?.size>66*1024*1024)throw Error('limit');
  const raw=await file.text(),attempt=raw.startsWith('{"format":"verid-attempt/');
  if(second&&(!attempt||second.size>512*1024))throw Error('pair');
  const other=second?await second.text():null;
  const b=second?await readAttempt(other):null;
  const doc=attempt?await readAttempt(raw):JSON.parse(raw),r=doc.receipt??doc,steps=r.steps;
  const incomplete=attempt&&!r.end;
  if(incomplete&&steps.length===1&&steps[0].phase==='pending'){
    phases.set('pending',t('尚无阶段记录','No phase recorded'));
  }
  if(r.format!=='verid-check/1'||!Array.isArray(steps)||!steps.length||steps.length>2048||
     typeof r.status!=='string'||!/^[a-z][a-z0-9_]{0,63}$/.test(r.status)||
     !(r.archive_sha256===null||(typeof r.archive_sha256==='string'&&/^[0-9a-f]{64}$/.test(r.archive_sha256)))||
     steps.some((s,i)=>!phases.has(s.phase)||(!(incomplete&&i===steps.length-1)&&(!Number.isSafeInteger(s.ms)||s.ms<0))||
       ('id' in s&&(!Number.isSafeInteger(s.id)||s.id<1))||s.status!==(i===steps.length-1?r.status:'ok')))throw Error('invalid');
  const last=steps.at(-1),label=s=>phases.get(s.phase)+(s.id?' · #'+s.id:'');
  let hex=null;
  if(archive){
    const hash=await crypto.subtle.digest('SHA-256',await archive.arrayBuffer());
    hex=Array.from(new Uint8Array(hash),v=>v.toString(16).padStart(2,'0')).join('');
  }
  const matchFor=x=>!archive?'':!x.archive_sha256?t('回执无摘要，无法比对。','No recorded digest to compare.'):
    hex===x.archive_sha256?t('原包摘要相同','Archive digest matches'):t('原包摘要不符，请重新选择。','Archive digest mismatch. Check your selection.');
  const match=matchFor(r);
  if(!current())return;
  const title=incomplete?t('缺少结束记录，结果未知','Missing final record · outcome unknown'):
    r.status==='ok'?t('记录的步骤已完成','Recorded steps completed'):
    r.status==='cancelled'?t('已取消','Cancelled'):t('核验失败','Verification failed');
  const commitment=x=>!x.end?t('缺少完整提交。可能仍在运行、写入失败或文件截断。请核对退出码，保留原记录。','No complete commit. Check for a live process, write failure or truncation. Keep this record and check the exit code.'):
    x.end.commit_sha256?t('结束记录与阶段摘要核对一致。','Commit digest matches recorded steps.'):
    t('旧版记录无提交摘要，仅供参考。','Legacy record without commit digest. Reference only.');
  const overview=x=>{
    const stop=x.steps.at(-1);
    const mode={inspect:t('仅核验','Inspect only'),strict:t('严格复算','Strict replay'),compatible:t('兼容复算','Compatible replay')}[x.header.mode];
    const outcome=!x.end?t('未结束，结果未知','Unfinished, outcome unknown'):
      x.status==='cancelled'?t('取消','Cancelled'):x.status!=='ok'?t('失败','Failed'):
      x.end.skipped.length?t('有跳过项','Some runs skipped'):x.end.replayed.length?t('已复算','Replayed'):t('未复算','No replay');
    const prior=x.steps.filter(s=>s.phase==='replay'&&s.status==='ok').map(s=>s.id);
    return `<p>${mode} · <strong>${outcome}</strong> · <code>${h(x.status)}</code></p>
      <p>${label(stop)} · ${stop.ms===null?'—':stop.ms+' ms'}</p>
      <p>${t('记录已完成的复算','Recorded completed replays')} · ${prior.join(', ')||'—'}</p>
      ${x.end?.skipped?.length?`<p>${t('跳过','Skipped')} · ${x.end.skipped.join(', ')}</p>`:''}
      ${x.status==='replay_timeout'||x.status==='parser_timeout'?`<p>${t('已超时。检查本机资源，确认进程已停止后再决定是否重新授权。','Timed out. Check resources and confirm the process has stopped before considering a new approval.')}</p>`:''}
      ${x.status==='archive_access_denied'?`<p>${t('读取被拒。确认文件权限和占用情况。','Read denied. Check permissions and file use.')}</p>`:''}`;
  };
  if(b){
    const relation=raw===other?t('两份记录字节相同，不能判定为两次尝试。','Identical records cannot establish two attempts.'):
      r.header.expected!==b.header.expected?t('预期摘要不同，请分别核对版本。','Expected digests differ. Check versions separately.'):
      !r.archive_sha256||!b.archive_sha256?t('缺少实测摘要，无法确认读取了同一原包。','Missing observed digest. Same input unknown.'):
      r.archive_sha256!==b.archive_sha256||r.archive_sha256!==r.header.expected?
        t('记录的实测摘要与预期不一致。','Observed and expected digests disagree.'):
        t('两次记录的实测摘要与预期一致。','Both observed digests match the expected digest.');
    show(t('对照两份尝试记录','Compare two attempts'),`<section id="attempt-pair">
      <p class="warning" role="status">${relation}</p>
      ${[r,b].map((x,i)=>`<article><h3>${i?'B':'A'} · Verid ${h(x.header.version)} · ${h(x.header.platform)}</h3>
        ${overview(x)}<p>${commitment(x)}</p>${archive?`<p>${matchFor(x)}</p>`:''}
        <details><summary>${t('摘要和步骤','Digests and steps')}</summary>
          <p class="hash">${t('预期','Expected')}<code>${h(x.header.expected)}</code></p>
          <p class="hash">${t('实测','Observed')}<code>${h(x.archive_sha256||'—')}</code></p>
          <ol>${x.steps.map(s=>`<li>${label(s)} · ${s.ms===null?'—':s.ms+' ms'} · ${h(s.status)}</li>`).join('')}</ol>
        </details></article>`).join('')}
      <p>${t('A、B 仅为选择顺序。记录未经认证，不能证明当前权限或研究真实性。不会自动执行。确认旧进程停止后，新尝试须重新授权并另存，可能重复执行。','A and B reflect selection order only. Unsigned records cannot prove permission or validity. No automatic execution. Confirm the earlier process has stopped. Authorize any new attempt separately and use a fresh file. Work may repeat.')}</p>
      ${btn('receipt',t('重新选择文件','Choose files again'),'','outline')}</section>`);
    return;
  }
  show(title,`<p role="status"><strong>${label(last)}</strong> · <code>${h(r.status)}</code></p>
    <p class="warning">${t('外部回执未经认证。仅显示记录的步骤，不能证明研究真实。','Unverified receipt. Only recorded steps are shown. Research validity is not established.')}</p>
    ${attempt?`<section id="attempt-detail">
      <p>${commitment(r)}</p>
      <p>Verid ${h(r.header.version)} · ${h(r.header.platform)} · Python ${h(r.header.python)} · ${h(r.header.mode)}</p>
      <p class="hash">${t('事先提供的摘要','Expected digest')}<code>${h(r.header.expected)}</code></p>
      <p>${r.archive_sha256===null?t('未记录实测摘要，不能认定原包。','No observed digest. Archive identity unknown.'):
        r.header.expected===r.archive_sha256?t('记录中的两个摘要一致。','Recorded digests agree.'):
        t('实测摘要与事先提供的摘要不一致，请先核对版本。','Observed and expected digests differ. Check versions first.')}</p>
      <p>${incomplete?t('最后一项仅表示进入该阶段。任务可能仍在运行。先确认原进程已停止，再核对摘要和已执行步骤，另存新记录。','Last step started, outcome unknown. Check for an active process, verify the digest and review prior work before a new attempt.'):
        r.status==='ok'?t('已复算事件','Replayed events')+' · '+(r.end.replayed.join(', ')||'—')+' · '+t('跳过','Skipped')+' · '+(r.end.skipped.join(', ')||'—'):
        t('保留失败记录。按阶段检查文件占用、摘要或运行环境，再决定是否重新授权。','Keep this failure. Check file access, digest or runtime before authorizing another attempt.')}</p>
      <p>${t('不会自动续跑。重新授权会从头核验，可能重复执行。','No automatic resume. A new approval starts over and may repeat work.')}</p>
    </section>`:''}
    ${match?`<p class="warning">${match}</p>`:''}
    <div class="hash">SHA-256<code>${h(r.archive_sha256||'—')}</code></div>
    ${btn('receipt',t('重新选择文件','Choose files again'),'','outline')}
    <ol>${steps.map(s=>`<li>${label(s)} · ${s.ms===null?'—':s.ms+' ms'} · ${h(s.status)}</li>`).join('')}</ol>`);
}

function statistics(){
  return {
    'arithmetic-mean/exact-1':t('算术均值','Arithmetic mean'),
    'sample-variance/exact-1':t('样本方差（除以 n − 1）','Sample variance (divide by n − 1)'),
    'population-variance/exact-1':t('总体方差（除以 n）','Population variance (divide by n)')
  };
}
function statUnit(unit){
  return unit==='1'?'1':unit==='%'?t('百分点²','percentage points²'):unit+'²';
}
function statLine(result,claim,unit){
  const variance=result.variance!==undefined;
  const symbol=variance?statUnit(unit):unit;
  return `${h(claim.stated)} → ${h(result.variance??result.mean)} ${h(symbol)} · ${claim.status==='conflict'?t('数值冲突','Conflict'):t('相符','Match')}`;
}
function statTrace(r,unit){
  const name=statistics()[r.recipe];
  return `<p><strong>${name}</strong> · <code>${h(r.recipe)}</code></p>`+
    (r.variance===undefined?'':`<p>n = ${r.n} · ${t('均值','Mean')} = ${h(r.center)} ${h(unit)}<br>
      ${t('离均差平方和 ÷ 分母','Sum of squared deviations ÷ divisor')}<br>
      (${h(r.sum_squares)}) ÷ ${r.divisor} = ${h(r.variance)} ${h(statUnit(unit))}</p>`);
}

function briefFields(){
  return {
    rows_differ:t('键集合或配对读数有差异','Key sets or paired readings differ'),
    statistic_differs:t('换算后的统计量有差异','Aligned statistics differ'),
    calibration_warning:t('存在超期或超差校准','A calibration is outside its window or tolerance')
  };
}
function recipientScope(result){
  const {flags:a,second_flags:b,scope:s}=result;
  const describe=(flags,key)=>!(key in flags)?t('未披露','Withheld'):flags[key]?t('是','Yes'):t('否','No');
  const mark=k=>s.conflicts.includes(k)?t('回答不同','Disagree'):
    s.added.includes(k)?t('新增披露','Added'):s.overlap.includes(k)?t('重复披露','Repeated'):
    k in a?t('仅 A','A only'):t('均未披露','Neither');
  return `<section id="brief-scope">
    <h3>${t('可见清单','Disclosure inventory')} · ${s.visible.length} / 3</h3>
    <p>${t('每份仅含格式和所选判断。依据另行提供的摘要核对字节，摘要来源须自行确认。','Format and selected answers only. Bytes match supplied digests. Confirm their source independently.')}</p>
    <table id="brief-inventory">
      <thead><tr><th>${t('问题','Question')}</th><th>A · ${s.sizes[0]} B</th>${b?`<th>B · ${s.sizes[1]} B</th><th>${t('对照','Comparison')}</th>`:''}</tr></thead>
      <tbody>${Object.entries(briefFields()).map(([k,title])=>`<tr><th scope="row">${title}</th><td>${describe(a,k)}</td>${b?`<td>${describe(b,k)}</td><td>${mark(k)}</td>`:''}</tr>`).join('')}</tbody>
    </table>
    ${b?`<p>${s.identical_bytes?t('两份字节相同，不能证明同源。','Identical bytes do not prove common origin.'):t('B 新增披露','Additional flags in B')+' · '+s.added.length}</p>`:''}
    ${s.conflicts.length?`<p class="warning">${t('两份回答不同，可能来自不同研究或版本。请分开核对，不能合成一个结论。','Answers differ. Versions or studies may differ. Inspect separately without merging conclusions.')}</p>`:''}
    <p>${t('精简记录不含原件、未选列、隐藏备注、路径、作者、键、行号、精确数值、来源摘要和历史。未披露不等于否。','No originals, extra columns, hidden notes, paths, authors, keys, row numbers, exact values, source hashes or history in the minimal record. Withheld does not mean no.')}</p>
    <p class="warning">${t('仅 26 种记录。摘要、文件名、重复披露和外部精确统计可能关联研究。无法确认同源、身份、权限或科学真实性。当前撤回状态未知。','Only 26 records are possible. Digests, filenames, repeated disclosures and external statistics may link studies. Origin, identity, rights, validity and current withdrawal are unknown.')}</p>
  </section>`;
}

function briefScope(flags){
  return `<section id="brief-scope"><h3>${t('接收者可见范围','Recipient view')}</h3>
    ${Object.entries(briefFields()).map(([key,title])=>`<p>${title} · <strong>${key in flags?(flags[key]?t('是','Yes'):t('否','No')):t('未披露','Withheld')}</strong></p>`).join('')}
    <p>${t('不含原件、未选列、元数据、路径、键、精确值、日期、样本量、来源摘要或历史。无法单独复算。','No originals, unused columns, metadata, paths, keys, exact values, dates, counts, source hashes or history. No standalone replay.')}</p>
    <p class="warning">${t('仅有 26 种记录，摘要也可能暴露所选结果。不保证匿名。无法证明同源、身份、科学真实性或当前授权。下载后不能召回。','Only 26 records are possible. Even a digest can disclose flags. No anonymity guarantee or proof of origin, identity, validity or current rights. Downloads cannot be recalled.')}</p></section>`;
}
function briefPreview(summary,request){
  const filename='verid-brief-'+crypto.randomUUID()+'.json';
  show(t('精简记录 · 保存前审核','Minimal record · review before saving'),`
    ${briefScope(JSON.parse(summary.raw).flags)}
    <pre id="brief-json">${h(summary.raw)}</pre>
    <div class="hash">SHA-256<code id="brief-digest">${h(summary.digest)}</code></div>
    <code id="brief-name">${filename}</code>
    <label class="agree"><input type="checkbox" name="approve" required>${t('仅批准另存以上 JSON，不导出原件','Save only this JSON locally without originals')}</label>`,
    'save-brief',t('另存精简记录','Save minimal record'),true);
  approvedPreviews.set($('#dialog-form'),{request,filename,...summary});
}

function packageScope(s){
  const unit=x=>h(x.power===2?statUnit(x.unit):x.unit);
  return `<section id="lab-scope">
    <h3>${t('完整测量包 · 未加密','Full measurement package · Unencrypted')} · ${s.size} B</h3>
    <p class="warning">${t('两份原件均可完整取出，含未选列和元数据。应用不会另存本机路径或文件名，但原件内的路径、姓名和批注会原样保留。请先检查原件。','Both originals can be extracted in full, including unused columns and metadata. No separate local paths or filenames are added. Embedded paths, names and comments remain. Inspect originals first.')}</p>
    ${s.inventory.map((x,i)=>`<article>
      <strong>${i?t('右原件','Right original'):t('左原件','Left original')} · ${h(x.kind.toUpperCase())} v${x.version} · ${x.size} B</strong>
      <p>${t('键列','Key')} C${x.key} · ${t('统计列','Statistic')} C${x.column} · n=${x.n} · ${h(x.value)} ${unit(x)}</p>
      <div class="hash">SHA-256<code>${h(x.sha256)}</code></div></article>`).join('')}
    <p>${t('另含完整校准 CSV、声明、解析器摘要、公式、行号配对和精确差值。','Also includes calibration CSV, claims, parser hashes, formulas, paired row numbers and exact differences.')}</p>
    <p>${t('已配对','Pairs')} ${s.pairs} · ${t('数值不同','Unequal')} ${s.differences} · Δ = ${h(s.delta)} ${unit(s.inventory[0])}</p>
    <div class="hash">${t('内嵌差异报告','Embedded comparison')} SHA-256<code>${h(s.review_sha256)}</code></div>
    <p>${t('摘要可关联相同内容，不提供保密或匿名保证。请单独核对整包摘要。撤销无法召回下载。','Digests can link identical content and provide no confidentiality or anonymity. Check the full package digest separately. Withdrawal cannot recall copies.')}</p>
  </section>`;
}

function calibrationView(summary){
  const names={left:t('左原件','Left source'),right:t('右原件','Right source'),
    left_claim:t('左统计','Left statistic'),right_claim:t('右统计','Right statistic'),
    calibration:t('校准记录','Calibration'),left_check:t('左校准检查','Left check'),right_check:t('右校准检查','Right check'),
    scale:t('单位规则','Scale'),difference:t('统计差','Statistic delta'),pairs:t('键配对','Key pairs'),row_differences:t('行差','Row deltas')};
  return `<section id="calibration-result">
    <h3>${t('校准依据','Calibration evidence')}</h3>
    ${summary.checks.map(x=>`<article>
      <strong>${names[x.side]} · CSV #${x.line} · ${x.measured} · ${x.start} — ${x.end}</strong>
      <p>${t('读数 − 标准值','Reading − standard')} · ${x.reading} − ${x.reference} = ${x.residual} ${h(x.unit)} · ±${x.tolerance}</p>
      ${x.issues.includes('outside_window')?`<p class="warning">${t('测量日超出校准有效期。查找覆盖当日的记录后重新打包。','Date outside calibration window. Rebuild with a record covering that day.')}</p>`:''}
      ${x.issues.includes('outside_tolerance')?`<p class="warning">${t('超出容差。复查标准值与读数，不要直接修正原始数据。','Outside tolerance. Review the reference and reading. Do not overwrite observations.')}</p>`:''}
      ${!x.issues.length?t('日期与容差相符','Date and tolerance match'):''}</article>`).join('')}
    <p>${t('校准未认证，不自动校正数据。','Calibration is unauthenticated. No corrections applied.')}</p>
    <details><summary>${t('证据图与公式','Evidence graph and formula')}</summary>
      <p>${h(summary.protocol.formula)} · ${h(summary.protocol.difference)}</p>
      ${summary.protocol.edges.map(([a,b])=>`<div>${names[a]} → ${names[b]}</div>`).join('')}
      <div class="hash">CSV SHA-256<code>${h(summary.calibration_sha256)}</code></div></details>
    <div class="hash">${t('完整测量包','Full measurement package')} SHA-256<code id="lab-digest">${h(summary.digest)}</code></div></section>`;
}

function calibrationHistory(x){
  const log=x.calibrations;
  const status={calibration_binding:t('原件、顺序、版本或单位不符','Source, order, version or unit mismatch'),
    calibration_missing:t('缺少校准依据','Missing calibration'),calibration_invalid:t('格式无效','Invalid format'),
    warning:t('需复核','Review needed'),within_limits:t('日期及容差相符','Within date and tolerance limits')};
  const matches=log.prior_matches.map(id=>'F'+id).join(', ');
  const actions={'file.added':t('导入','Import'),'file.selected':t('切换','Switch'),'stat.saved':t('保存声明','Save claim'),
    'stat.withdrawn':t('撤回','Withdraw'),'stat.restored':t('恢复','Restore')};
  return `<section id="cal-history">
    <h3>${t('校准版本与依赖','Calibration versions and dependencies')}</h3>
    <p>${t('当前校准文件','Current calibration')} F${log.active} · ${status[log.status]}</p>
    ${log.compared?`<p>${t('重建字节匹配旧整包摘要','Rebuilt bytes matching prior package digest')} · ${matches||t('无匹配','No match')}</p>`:''}
    ${log.baseline?`<p>${t('测量日比对基准（匹配旧包，或首份绑定相符的记录）','Date baseline (matched package or first bound record)')} · F${log.baseline}</p>`:''}
    ${!x.joint||log.measurement_date_changed||log.status!=='within_limits'||log.compared&&!log.prior_matches.includes(log.active)?
      `<p class="warning">${t('请重新审核来源、声明与校准依据。旧报告不能直接沿用。','Review sources, claims and calibration again before reuse.')}</p>`:''}
    ${log.records.map(v=>`<article><strong>F${v.file} v${v.version} · ${status[v.status]}</strong>
      ${(v.checks||[]).map(z=>`<p>${z.side==='left'?t('左','Left'):t('右','Right')} · ${z.measured} · [${z.start}, ${z.end}] · ${h(z.residual)} ${h(z.unit)} (±${h(z.tolerance)})
      ${v.changed_dates.includes(z.side)?`<strong class="warning">${t('测量日已变更，须核对原始日期','Measurement date changed. Verify the original date.')}</strong>`:''}
      ${z.issues.includes('outside_window')?t('测量日不在有效期内','Measurement outside validity window'):''}
      ${z.issues.includes('outside_tolerance')?t('超出容差','Outside tolerance'):''}</p>`).join('')}
      <details><summary>CSV SHA-256</summary><code>${h(v.sha256)}</code></details></article>`).join('')}
    <h4>${t('本库区间，结束事件不计入 · 最近 40 条 / 共','Local intervals, end excluded · Latest 40 / total')} ${log.intervals.length}</h4>
    ${log.intervals.slice(-40).reverse().map(i=>`<p>#${i.start} → ${i.stop?'#'+i.stop:t('当前','Now')} · ${h(i.at)} · ${actions[i.kind]}
      · ${i.joint?t('双声明与原件在用','Both claims and originals active'):t('依赖未同时在用','Inactive dependencies')}
      · ${i.file?'F'+i.file:''} ${status[i.status]}</p>`).join('')}
    <p>${t('按每版填报的测量日核对，不据导入时间推断校准生效或出具时间。不认证证书，不校正观测。','Uses each declared measurement date. Import time cannot establish certificate validity or issue date. No authentication or correction.')}</p>
  </section>`;
}

function renewalPreview(summary,request){
  const b=summary.baseline,d=summary.changes;
  const check=z=>h(z.measured+' · ['+z.start+', '+z.end+'] · '+z.residual+' '+z.unit+' ±'+z.tolerance);
  const filename='verid-reviewed-'+crypto.randomUUID()+'.json';
  show(t('重新审核并另存','Review and save separately'),`
    <section id="renewal-diff">
      <h3>${t('旧包 → 当前复算','Previous → current')} · #${b.through}</h3>
      <div class="hash">${t('旧整包','Previous package')} SHA-256<code>${h(b.digest)}</code></div>
      <p>${t('旧声明及来源','Previous claims and sources')} · ${b.joint?t('仍同时在用','Still jointly active'):t('仅历史适用','Historical only')}
        · ${t('校准文件','Calibration')} ${b.files.map(f=>'F'+f).join(', ')} → F${b.calibration}</p>
      ${d.sides.map((s,i)=>`<article>
        <strong>${i?t('右侧','Right'):t('左侧','Left')} · v${s.before_version} → v${s.after_version} · ${s.bytes_changed?t('原件已改变','Original changed'):t('原件字节相同','Same original bytes')}${b.withdrawn[i]?t(' · 旧声明已撤回',' · Old claim withdrawn'):''}</strong>
        <p>${t('声明','Claim')} ${h(s.before_stated)} → ${h(s.after_stated)} · ${statusLabel(s.before_verdict)} → ${statusLabel(s.after_verdict)}</p>
        <p>${t('复算','Result')} ${h(s.before_value)} → ${h(s.after_value)} · Δ ${h(s.value_change)} ${h(summary.inventory[i].power===2?statUnit(s.after_check.unit):s.after_check.unit)}</p>
        <p>${s.check_changed?t('校准字段改变','Calibration fields changed'):t('校准字段相同','Same calibration fields')} · ${check(s.before_check)} → ${check(s.after_check)}</p>
        ${s.before_check.measured!==s.after_check.measured?`<p class="warning">${t('测量日已变更，请核对原始日期','Measurement date changed. Check original dates.')}</p>`:''}
        <details><summary>${t('旧原件摘要','Prior original digest')}</summary><code>${h(s.before_sha256)}</code></details>
      </article>`).join('')}
      <p>${t('配对行差异数','Unequal pairs')} ${d.before_unequal} → ${d.after_unequal}</p>
      <strong>${t('统计差','Statistic delta')} ${h(d.before_delta)} → ${h(d.after_delta)} · ${t('变化量','Change')} ${h(d.delta_change)}</strong>
      <p>${t('仅比较两次配对的统计结果，未确认跨版本样本身份、科学真实性或当前权限。新包不含旧包或审核历史。','Compares paired statistics only. Identity across versions, validity and permission are unverified. The new package excludes prior files and review history.')}</p>
    </section>
    ${packageScope(summary)}${calibrationView(summary)}
    <p>${t('另存为新文件，保留旧包及两份独立摘要','Save separately. Retain both files and independent digests.')}</p>
    <code id="renewal-name">${filename}</code>
    <label>${t('可选关系文件 · 摘要可关联，另行预览','Optional link · linkable digests, separate preview')}
      <select name="linkMode"><option value="">${t('不生成','None')}</option>
      <option value="minimal">${t('最小记录 · 包、报告、校准和来源摘要及版本','Minimal · package, report, calibration and source hashes and versions')}</option>
      <option value="local">${t('私有索引 · 另含本地修订号、声明和撤回恢复事件','Private · also includes local revision, claim and withdrawal/restore events')}</option></select></label>
    <label class="agree"><input required type="checkbox" name="changes">${t('已重新审核版本、校准、声明和数值差异','I reviewed versions, calibration, claims and numeric changes')}</label>
    <label class="agree"><input required type="checkbox" name="fullScope">${t('批准完整原件、未选列与元数据的未加密副本','Approve unencrypted originals, unused columns and metadata')}</label>
    <label class="agree"><input required type="checkbox" name="approve">${t('批准仅在本机另存新包','Approve a separate local download')}</label>`,
    'download-lab',t('另存新包','Save new package'),true);
  approvedPreviews.set($('#dialog-form'),{request:{...request,reviewed_changes:true,renewal_digest:summary.renewal_digest},digest:summary.digest,filename});
}

function treeView(tree){
  const rows=tree.rows, labels=new Map(rows.map((r,i)=>[r.node.package,'R'+(i+1)]));
  const history=(snap,role)=>{
    if(!snap)return '';
    return snap[role+'_claims'].map((claim,i)=>{
      if(!claim.toggles.length)return '';
      const events=claim.toggles.map((id,j)=>'#'+id+' '+(j%2?t('恢复','restored'):t('撤回','withdrawn'))).join(' → ');
      return `<p>${role==='parent'?t('父包','Parent'):t('子包','Child')} · ${i?t('右','Right'):t('左','Left')} #${claim.saved} · ${events}</p>`;
    }).join('');
  };
  function branch(r){
    const n=r.node, e=r.incoming, snap=e?.snapshot, kids=rows.filter(x=>x.incoming?.parent===n.package);
    const peers=rows.filter(x=>e&&x!==r&&x.incoming?.parent===e.parent&&x.node.report===n.report&&
      x.node.calibration!==n.calibration).map(x=>labels.get(x.node.package));
    const issues=(r.warnings||[]).flatMap((side,i)=>side.map(x=>
      (i?t('右侧','Right · '):t('左侧','Left · '))+(x==='outside_window'?t('校准超期','Outside window'):t('超出容差','Outside tolerance'))));
    const status=r.replayed?`Δ = ${h(r.delta)} ${h(r.unit)} · ${t('已复算','Replayed')} ${issues.length?'<strong class="tree-warning">'+issues.join(' · ')+'</strong>':''}`:t('缺包，未复算','Missing · not replayed');
    return `<li><article>
      <h3>${e?labels.get(e.parent)+' → ':''}${labels.get(n.package)} · ${h(n.package.slice(0,12))} ${kids.length>1?t(' · 分支 ',' · Branches ')+kids.length:''}</h3>
      <p>${t('左右来源','Sources')} v${n.sources[0].version} / v${n.sources[1].version} · ${status}</p>
      ${peers.length?`<p>${t('报告摘要一致，校准摘要不同','Same report digest, different calibration digest')} · ${peers.join(', ')}</p>`:''}
      ${e?`<p>${r.delta_change===null?t('父子包未齐，无法比较','Need both packages to compare'):t('相对父包的变化量 ','Change from parent ')+h(r.delta_change)+' '+h(r.unit)}</p>
      <small>${snap?t('本地记录截至 #','Local record through #')+snap.through:t('最小记录，无事件','Minimal · no events')}</small>
      ${history(snap,'parent')}${history(snap,'child')}`:''}
      <details><summary>${t('完整摘要与本地记录','Full hashes and local record')}</summary><pre>${h(JSON.stringify({node:n,incoming:e},null,2))}</pre></details>
    </article>${kids.length?`<ul>${kids.map(branch).join('')}</ul>`:''}</li>`;
  }
  show(t('修订分支','Revision branches'),`<section id="tree-result">
    <h3>${t('分叉点','Forks')} ${tree.forks} · ${t('已复算','Replayed')} ${tree.replayed} / ${rows.length}</h3>
    <p>${t('仅显示所选关系。按摘要排列，同一包在不同关系中的本地事件可不同。编号不代表签发顺序。无法证明历史完整、当前权限或科学真实性。','Selected edges only, sorted by hash. Local events can differ by edge. Labels do not imply issue order. History, current rights and validity remain unverified.')}</p>
    <ul>${branch(rows[0])}</ul></section>`,'','',true);
}

function linkView(result){
  const doc=result.record, edge=doc.edge||doc;
  const row=(role,title)=>{
    const node=edge[role],claims=doc[role+'_claims'];
    return `<article><h3>${title} · ${result.replayed.includes(role)?t('已复算','Replayed'):t('缺包，未复算','Missing · not replayed')}</h3>
      <div class="hash">SHA-256<code>${h(node.package)}</code></div>
      ${node.sources.map((s,i)=>`<p>${i?t('右','Right'):t('左','Left')} v${s.version} · ${h(s.sha256.slice(0,12))}
      ${claims?` · #${claims[i].saved} ${claims[i].toggles.map((id,k)=>`#${id} ${k%2?t('恢复','Restored'):t('撤回','Withdrawn')}`).join(' ')}`:''}</p>`).join('')}</article>`;
  };
  show(t('关系核对','Link inspection'),`<section id="link-result">
    <p>${doc.edge?t('本地事件快照，未独立核实 · 截至 #','Unverified local event snapshot through #')+doc.through:t('最小记录，无本地事件','Minimal record without local events')}</p>
    ${row('parent',t('父包','Parent'))}${row('child',t('新包','Child'))}
    <strong>${result.changes? t('统计差变化量 ','Change in delta ')+h(result.changes.delta_change):t('缺少完整包，无法比较数值。请另获授权后选择两包。','Cannot compare. Obtain permission and select both packages.')}</strong>
    <p>${t('摘要可关联。未核实签发、共同来源、当前撤回状态、权限或科学真实性。','Linkable digests. Issuance, common origin, current status, rights and validity remain unknown.')}</p>
    <details><summary>JSON</summary><pre>${h(JSON.stringify(doc,null,2))}</pre></details></section>`);
}

function linkPreview(link){
  const filename='verid-link-'+crypto.randomUUID()+'.json';
  show(t('单独保管关系文件','Keep the link separately'),`
    <p>${t('已请求新包下载。取消此步不保存关系文件。摘要可关联，另存下方 SHA-256。事件仅为当时的本地记录，不能证明签发或当前授权。','Package download requested. Cancel to skip the link. Keep this digest separately. Linkable records cannot establish issuance or current rights.')}</p>
    <div class="hash">SHA-256<code id="link-digest">${h(link.digest)}</code></div>
    <code id="link-name">${filename}</code><pre id="link-json">${h(link.raw)}</pre>
    <label class="agree"><input type="checkbox" name="approve" required>${t('核对以上全部字段，批准单独保存在本机','Approve these fields for a separate local file')}</label>`,
    'save-link',t('另存关系文件','Save link separately'),true);
  approvedPreviews.set($('#dialog-form'),{...link,filename});
}

function pairHistory(r){
  const x=r.history;
  const times=new Map(x.changes.map(e=>[e.event,e.at]));
  const eventNames={'file.added':t('导入','Imported'),'file.selected':t('切换','Selected'),
    'stat.saved':t('声明保存','Claim saved'),'stat.withdrawn':t('声明撤回','Withdrawn'),'stat.restored':t('声明恢复','Restored')};
  const comparison={same_content:t('与旧报告内容一致','Same content as prior report'),
    different_content:t('与旧报告内容不符。请核对两条声明的顺序、版本、键和报告摘要。','Different content. Check claim order, versions, key and report digest.'),
    unavailable:t('尚不能比对摘要。先解决配对或换算问题。','Digest unavailable. Resolve pairing or conversion first.')};
  return `<section id="pair-history">
    <h3>${t('两份锁定原件的使用记录','Pinned source history')} · #${x.through}</h3>
    ${x.sources.map((v,i)=>`<article>
      <strong>Z${r.sides[i].stat} · F${r.sides[i].file} v${r.sides[i].version} → F${v.active} v${v.version}</strong>
      <p>${t('锁定声明','Pinned claim')} · ${statusLabel(v.pinned_verdict)}
      ${v.withdrawn?t(' · 已撤回，保留历史',' · Withdrawn, history retained'):''}</p>
      ${v.needs_recheck?`<p class="warning">${t('当前原件已切换。旧结果不能沿用，需另行授权复核当前版本。','Source switched. Recheck the current version with separate approval before reusing results.')}</p>`:''}
      <details><summary>${t('当前原件摘要','Current source digest')}</summary><code>${h(v.sha256)}</code></details>
    </article>`).join('')}
    <p>${t('两条声明同时启用且原件在用的区间，结束事件不计入','Both claims enabled and both originals active, end event excluded')}</p>
    <div id="joint-windows">${x.windows.slice(-20).map(w=>'#'+w.start+' → '+(w.stop?'#'+w.stop:t('当前','Now'))).join(' · ')||t('从未同时在用','Never jointly active')}</div>
    ${x.windows.length?`<details><summary>${t('区间时间（本机事件时钟）','Interval times (local ledger clock)')}</summary>
      ${x.windows.slice(-20).map(w=>`<p>#${w.start} · ${h(times.get(w.start))} → ${w.stop?h(times.get(w.stop)):t('当前','Now')}</p>`).join('')}
    </details>`:''}
    ${x.windows.length>20?t('仅列最近 20 段，共 ','Latest 20 of ')+x.windows.length:''}
    <details><summary>${t('变更记录，最近 40 条 / 共','Latest 40 changes / total')} ${x.changes.length}</summary>
      ${x.changes.slice(-40).reverse().map(e=>`<p>#${e.event} · ${h(e.at)} · ${e.side?t('右侧','Right'):t('左侧','Left')} · ${eventNames[e.kind]} · ${t('当时在用','Then active')} F${e.active} v${e.version}</p>`).join('')}
    </details>
    ${comparison[x.prior]?`<p class="${x.prior==='different_content'?'warning':''}">${comparison[x.prior]}</p>`:''}
    ${x.review_digest?`<div class="hash">${t('重建差异报告','Rebuilt comparison')} SHA-256<code>${h(x.review_digest)}</code></div>`:''}
    ${x.calibrations?calibrationHistory(x):''}
    <p>${t('仅本研究的事件记录。区间不能证明签发时间、校准有效性、结论正确或当前授权。撤回不召回旧下载。','Local study events only. Intervals cannot prove issue time, calibration, validity or current permission. Downloads cannot be recalled.')}</p>
  </section>`;
}

function reconciliation(r,request,lab=null){
  const [a,b]=r.sides,m=r.mapping;
  const issue={
    unit:t('单位不同，未换算','Units differ. No conversion'),
    no_overlap:t('两表没有共同键，未换算','No shared keys. No conversion.'),
    unit_conflict:t('同一原件字节对应不同声明单位，需先核实','Identical bytes with conflicting unit declarations'),
    incompatible:t('量纲不兼容，未换算','Incompatible dimensions. No conversion'),
    unsupported:t('仅支持长度、质量和时间换算','Only length, mass and time conversions are supported'),
    unknown:t('单位未知，未换算','Unknown unit. No conversion'),
    recipe:t('统计方法或版本不同','Different methods or versions'),
    header:t('测量列表头不同、为空或不唯一','Measurement headers differ, are empty or ambiguous'),
    key_header:t('键表头缺失、重复或与测量列重合','Missing, duplicate or overlapping key header'),
    duplicate:t('重复键','Duplicate key'),empty:t('空键','Empty key'),ambiguous:t('键拼写有歧义','Ambiguous spelling')
  };
  const remote=r.format==='verid-cross-review/1';
  const c=r.conversion,preview=c&&!c.applied;
  const dimensions={length:t('长度','Length'),time:t('时间','Time'),mass:t('质量','Mass')};
  const scale=c?`<article id="scale">
    <h3>${dimensions[c.dimension]} · ${h(c.source)} → ${h(c.target)}</h3>
    <p>${t('测量列','Measurements')} C${a.column} ← C${b.column} · ${t('键列','Key')} C${r.key_column} → C${r.right_key}
      · ${t('已配对','Paired')} ${m.pairs.length} · ${t('仅左 / 仅右','Left / right only')} ${m.removed.length} / ${m.added.length}</p>
    <p>${t('右表行值','Right row values')} × ${h(c.row_factor)} · ${t('统计量','Statistic')} × ${h(c.statistic_factor)}
       ${b.power===2?t('（方差使用平方系数）','(squared for variance)'):''}</p>
    ${preview?`<label class="agree"><input required name="consent" type="checkbox">${t('确认测量字段、量纲、配对键及声明单位，批准本次换算。原件不变。','I confirm the fields, dimension, key and declared units for this conversion only. Originals remain unchanged.')}</label>`:
      `<p>${t('换算后右表统计量','Scaled right statistic')} · ${h(b.value)} × ${h(c.statistic_factor)} = ${h(c.value)} ${h(a.power===2?statUnit(a.unit):a.unit)}</p>`}
    <details><summary>${t('核对换算依据','Check conversion details')}</summary>
      <p>${h(c.method)}</p>${remote?'':`<div class="hash">SHA-256<code id="scale-digest">${h(c.digest)}</code></div>`}
    </details></article>`:'';
  const details=r.sides.map((x,i)=>`<article>
    <h3>${remote?t('来源','Source')+' '+(i+1):`Z${x.stat} · F${x.file}`} v${x.version} · ${h(x.kind.toUpperCase())} · C${x.column}
      ${x.withdrawn?t('已撤销','Withdrawn'):''} ${x.active!==x.file?t('当前为','Current')+' F'+x.active:''}</h3>
    <p>${h(x.recipe)} · ${h(x.stated)} → ${h(x.value)} ${h(x.power===2?statUnit(x.unit):x.unit)} · ${statusLabel(x.verdict)}
      · n=${x.n} · ${t('分母','Divisor')} ${x.divisor}</p>
    <p>${x.file_unit==='unknown'?t('文件单位未知，仅依据声明。','File unit unknown. Claim unit only.'):t('文件单位','File unit')+' · '+h(x.file_unit)}</p>
    <details><summary>${t('原件和解析器摘要','Source and parser hashes')}</summary>
      <div class="hash">${remote?t('来源','Source')+' '+(i+1):'F'+x.file}<code>${h(x.source_sha256)}</code></div>
      <div class="hash">${t('解析器','Parser')}<code>${h(x.parser_sha256)}</code></div>
    </details></article>`).join('');
  const rows=xs=>xs.join(', ')||'—';
  const outcome=r.blocked?`<p class="warning">${issue[m?.reason||r.blocked]} ${m?.row?'F'+(m.source==='pinned'?a:b).file+' · '+rows([m.first,m.row].filter(Boolean)):''}
    · ${t('未确认行对应关系','Row correspondence unknown')}</p>`:`
    <h3>${t('键列','Key')} C${r.key_column} → C${r.right_key} · ${t('已配对','Paired')} ${m.pairs.length}</h3>
    <p>${t('仅左表行','Left only')} ${rows(m.removed)} · ${t('仅右表行','Right only')} ${rows(m.added)}</p>
    <h3>${t('配对数值不同','Unequal paired values')} · ${r.differences.length}</h3>
    ${r.delta==='0'&&(r.differences.length||m.added.length||m.removed.length)?`<p class="warning">${t('统计值相同，但逐行不一致。','Equal statistics hide row differences.')}</p>`:''}
    <p>${t('左行 → 右行（右减左）','Left → right rows (right minus left)')} · ${h(a.unit)} · ${rows(r.differences.map(([i,j,d])=>i+'→'+j+' ('+h(d)+')'))}</p>
    <details><summary>${t('全部配对行号','All paired rows')}</summary>${rows(m.pairs.map(([i,j])=>i+'→'+j))}</details>`;
  show(t('跨来源核对结果','Cross-source results'),`<section id="${remote?'verified-impact':'reconciled'}">
    ${remote?`<p id="offline-status" class="warning">${t('已按原件重算。当前状态未知，未核对来源库、版本标签或撤销状态。撤销无法召回旧下载。','Rebuilt from originals. Current status unknown. Ledger, version labels and withdrawal unverified. Copies cannot be recalled.')}</p>
      ${lab?'':`<div class="hash">SHA-256<code>${h(r.digest)}</code></div>`}`:''}
    ${r.historical?`<p class="warning">${t('仅历史核对，含已撤销或非当前版本。','Historical only. Withdrawn or superseded input.')}</p>`:''}
    ${r.same_bytes?`<p class="warning">${t('原件字节相同，不能当作独立证据。','Identical bytes cannot count as independent evidence.')}</p>`:''}
    ${lab?packageScope(lab)+calibrationView(lab):''}
    ${r.history?.calibrations?.prior_matches.length?`<p>${btn('renew',t('复核当前版本并另存','Review current versions and save separately'),'','outline')}</p>`:''}
    ${!remote&&!preview&&r.history?pairHistory(r):''}
    ${details}${scale}
    ${r.delta===null?'':`<h3>${t('全列统计差','All-row difference')} Δ = ${h(r.delta)} ${h(a.power===2?statUnit(a.unit):a.unit)}</h3>`}
    ${preview?'':outcome}
    <p>${t('仅核对所选列。单位来自声明，未验证。配对不能证明身份、独立性或科学真实性。行号和差值可关联，未保存或分享。','Selected columns only. Units are declared, unverified. Matching cannot prove identity, independence or scientific validity. Positions and differences are linkable. Nothing saved or shared.')}</p>
  </section>`,preview?'scale':r.review_sha256?'preview-cross':'',
    preview?t('确认换算','Apply conversion'):r.review_sha256?t('预览双来源报告','Preview two-source report'):'',true);
  if(r.review_sha256)approvedPreviews.set($('#dialog-form'),{request,expect:r.review_sha256});
  if(r.history?.calibrations?.prior_matches.length)approvedPreviews.set($('#dialog-form'),{request,result:r});
  if(preview)approvedPreviews.set($('#dialog-form'),{...request,confirm_conversion:c.digest});
}

function sharedSelection(s){
  const others=ui.state.statistics.filter(x=>x.id!==s.id&&x.file===s.file);
  if(!others.length)return '';
  return `<fieldset id="shared-selection"><legend>${t('同一锁定原件 · 可选声明','Same pinned original · optional claims')}</legend>
    <p>${t('仅复算所选声明。复核后可单独预览一条符合条件的声明。单位未知时，只能批准沿用主声明的单位。','Only selected claims are recomputed. After review, preview one eligible claim at a time. Only the primary unit can be assumed.')}</p>
    ${others.map(x=>{
      const {projection:p,result:r,claim:c}=x.packet;
      return `<label class="agree"><input type="checkbox" name="also" value="${x.id}">
        Z${x.id} · C${p.scope.column} · ${h(statistics()[r.recipe])} · ${h(c.stated)} ${h(r.unit_power===2?statUnit(p.scope.unit):p.scope.unit)}
        ${x.enabled?'':t('（已撤销）','(withdrawn)')}</label>`;
    }).join('')}</fieldset>`;
}

function sharedResults(group,why,line,request){
  const eligible=group.results.filter(r=>r.review_sha256);
  const [first]=group.results;
  const cards=group.results.map(r=>{
    const unit=h(r.power===2?statUnit(r.unit):r.unit);
    const effect=r.blocked?why[r.blocked]:r.original.verdict!==r.trial.verdict?
      t('核对结论改变','Verdict changed'):r.delta==='0'?t('统计值不变','Statistic unchanged'):t('统计值改变，核对结论不变','Statistic changed, same verdict');
    return `<article data-stat="${r.stat}">
      <h3>Z${r.stat} · C${r.column} · ${h(statistics()[r.recipe])} · ${h(r.stated)} ${unit}
        ${r.withdrawn?t('（已撤销，仅历史试算）','(withdrawn, historical trial only)'):''}</h3>
      <p>${t('原件','Original')} · ${line(r.original)}</p>
      ${r.blocked?'':`<p>${t('对照','Comparison')} · ${line(r.trial)} · Δ = ${h(r.delta)} ${unit}</p>`}
      <strong>${effect}</strong>
      ${r.review_sha256?`<label class="agree"><input type="radio" name="onlyStat" value="${r.stat}" required>
        ${t('只预览这一条','Preview only this claim')} · Z${r.stat}</label>`:
        `<p>${t('仅限本地复核','Local review only')}</p>`}
      ${r.mapping?.reason?`<p class="warning">${t('键无法用于本声明，未确认行对应关系。','Key unusable for this claim. Row correspondence is unknown.')}</p>`:''}
      ${r.trial&&r.current_unit==='unknown'?`<p>${t('对照单位假设为','Assumed comparison unit')} ${h(r.unit)}</p>`:''}
      ${r.trial||r.mapping||r.invalid_rows?`<details><summary>${t('行号和配对依据','Row positions and pairing')}</summary>
        ${pairing({...r,shared:true})}
        ${r.trial?`<p>${t('按位置变化','Changed by position')} · ${r.changed_rows.join(', ')||'—'}</p>`:''}</details>`:''}
    </article>`;
  }).join('');
  show(t('同源声明换版复核','Review claims sharing a source'),`<section id="shared-results">
    <p>S${group.study} · F${group.pinned} v${first.versions[0]} → F${group.current} v${first.versions[1]} · ${group.results.length} ${t('条已选声明','selected claims')}</p>
    <p class="warning">${t('同一张表，不能当作多份独立证据。逐条计算，未改绑、恢复或分享。精确值和行号可关联，配对不能证明身份或科研真实性。','One shared table cannot count as independent evidence. No edits, reactivation or sharing. Exact results and rows are linkable. Pairing cannot establish identity or scientific validity.')}</p>
    ${cards}</section>`,eligible.length?'preview-selected':'',eligible.length?t('预览单条差异报告','Preview one report'):'',true);
  if(eligible.length)approvedPreviews.set($('#dialog-form'),{eligible,request});
}

function orderDetails(r,unit){
  const check=r.order_check;
  if(!check)return '';
  const labels={remove:t('移除旧行','Remove old-only'),paired:t('更新共同键','Update shared'),add:t('加入新行','Add new-only')};
  return `<details class="order-check"><summary>${t('比较六种顺序','Compare six orders')} · ${check.sensitive.length?t('分项随顺序变化','Order-sensitive terms'):t('本例分项相同','Same terms in this example')}</summary>
    <p>${t('以下是混合两版行的假设步骤，未生成新原件。每条路径从原表出发，总差相同。','Hypothetical mixtures of rows from both versions. No new original is created. Each path starts at the original and has the same total.')}</p>
    <p>${t('起点','Start')} · ${h(r.original.value)} ${unit} · n=${r.original.n} · ${t('分母','divisor')} ${r.original.divisor}</p>
    ${check.paths.map((steps,i)=>`<details><summary>${i+1} · ${steps.map(s=>labels[s.action]).join(' → ')}</summary>
      <ol>${steps.map(s=>`<li>${labels[s.action]} · Δ ${h(s.delta)} ${unit}<br>${t('结果','Result')} ${h(s.value)} · n=${s.n} · ${t('分母','divisor')} ${s.divisor}</li>`).join('')}</ol>
      <p>${t('合计','Total')} · ${h(check.total)} ${unit}</p></details>`).join('')}
  </details>`;
}

function cohortDetails(r){
  const c=r.cohort,bad=r.invalid_rows;
  const sources=r.source_digests?`<details><summary>${t('两版原件摘要 · 原件 → 对照','Source SHA-256 · original → comparison')}</summary>
    ${r.source_digests.map((v,i)=>`<p class="hash">v${r.versions[i]}<code>${h(v)}</code></p>`).join('')}</details>`:'';
  if(bad)return sources+`<p class="warning">${t('对照表空白行号','Blank cells at rows')} · ${bad.blank.join(', ')||'—'}<br>
    ${t('不支持的数值行号','Unsupported numbers at rows')} · ${bad.unsupported.join(', ')||'—'}<br>
    ${t('请核对原列。未补零、删行或计算子集。','Check the source column. No imputation, row removal or subset calculation.')}</p>`;
  if(!c)return sources;
  if(c.reason)return sources+`<p class="warning">${c.reason==='sample'?t('共同键不足两行，无法拆解样本方差。','Sample variance needs two shared keys.'):t('没有共同键，无法拆解差值。','No shared keys. Breakdown unavailable.')}</p>`;
  const unit=h(r.recipe==='arithmetic-mean/exact-1'?r.unit:statUnit(r.unit));
  return sources+`<section class="cohort">
    <h3>${t('全表差值拆解','Full-table difference')} · ${unit}</h3>
    ${r.delta==='0'&&[c.remove,c.paired,c.add].some(v=>v!=='0')?`<p class="warning">${t('总差为零，但各项变化相互抵消。','Nonzero changes offset each other in the total.')}</p>`:''}
    <p>${t('共同键','Shared keys')} · n=${c.n} · ${t('分母','divisor')} ${c.divisor} · ${h(c.pinned)} → ${h(c.current)}</p>
    <ol><li>${t('移除旧版独有行','Remove original-only rows')} · ${h(c.remove)}</li>
    <li>${t('共同键测量值变化','Change readings on shared keys')} · ${h(c.paired)}</li>
    <li>${t('加入新版独有行','Add comparison-only rows')} · ${h(c.add)}</li></ol>
    <p>${t('合计','Total')} · ${h(r.delta)} ${unit}</p>
    ${orderDetails(r,unit)}
    <p>${t('按此顺序计算，换序可能改变各项。仅本地解释，不是因果推断，不替代全表结论。','Order affects the terms. Local explanation only. No causal inference or replacement of full-table results.')}</p>
  </section>`;
}

function pairing(r){
  return pairingRows(r)+cohortDetails(r);
}

function pairingRows(r){
  const m=r.mapping;
  if(!m)return `<p>${t('未配对，不能确认观察身份。','No pairing. Observation identity is unknown.')}</p>`;
  const key='C'+r.key_column;
  if(m.reason){
    const why={
      key_header:t('键列缺失、改名或与数值列重合','Key missing, renamed or also the measurement'),
      empty:t('空键','Empty key'),duplicate:t('重复键','Duplicate key'),
      ambiguous:t('键有空白或近似拼写歧义','Ambiguous whitespace or spelling')
    };
    const where=m.row?` · F${r[m.source]} · ${m.first?m.first+', ':''}${m.row}`:'';
    return `<p class="warning">${key} · ${why[m.reason]}${where} · ${t('无法确认配对，仅可按位置比较。','Cannot pair. Position comparison only.')}</p>`;
  }
  const rows=a=>a.join(', ')||'—',pairs=a=>rows(a.map(([i,j])=>i+'→'+j));
  return `<section ${r.shared?'class="pair-result"':'id="pair-result"'}>
    <h3>${key} · ${t('精确文本配对','Exact text pairs')} (${m.pairs.length})</h3>
    <p>${t('新增行（对照）','Added (comparison)')} ${rows(m.added)} · ${t('移除行（原件）','Removed (original)')} ${rows(m.removed)}</p>
    ${m.changed?`<p>${t('配对数值变化','Changed within pairs')} (${m.changed.length}) · ${pairs(m.changed)}</p>`:''}
    <details><summary>${t('配对行号 · 原件 → 对照','Paired rows · original → comparison')}</summary><p>${pairs(m.pairs)}</p></details>
    <p>${t('键值相同不证明身份。统计按各版全部行计算。','Equal keys cannot prove identity. Statistics use all rows of each version.')}</p>
  </section>`;
}

async function digestHex(bytes){
  const hash=new Uint8Array(await crypto.subtle.digest('SHA-256',bytes));
  return Array.from(hash,b=>b.toString(16).padStart(2,'0')).join('');
}

function impactScope(doc,received){
  // Only validate the reported scope here. The isolated replay still checks both originals.
  const {column,key_column:key,recipe,unit,original,trial,mapping:m,sources}=doc;
  const col=x=>Number.isSafeInteger(x)&&x>=1&&x<=1024;
  const sample=recipe==='sample-variance/exact-1';
  const validMeasure=x=>x&&Number.isSafeInteger(x.n)&&x.n>(sample?1:0)&&x.n<=256&&x.divisor===x.n-Number(sample);
  if(!col(column)||!Object.hasOwn(statistics(),recipe)||typeof recipe!=='string'||
     !['1','%','ms','s','mm','cm','m','g','kg','count'].includes(unit)||
     sources.some(s=>s.kind!==sources[0].kind||!['unknown',unit].includes(s.unit))||
     !validMeasure(original)||!validMeasure(trial))fail('invalid_slice');
  let rows=t('仅按位置，样本对应关系未知。','Positions only. Sample correspondence is unknown.');
  if(key!==null){
    if(!col(key)||key===column||!m||m.reason!==null||![m.pairs,m.removed,m.added].every(Array.isArray)||
       m.pairs.some(p=>!Array.isArray(p)||p.length!==2))fail('invalid_slice');
    for(const [side,n,extra] of [[0,original.n,m.removed],[1,trial.n,m.added]]){
      const all=[...extra,...m.pairs.map(p=>p[side])];
      if(all.length!==n||new Set(all).size!==n||all.some(i=>!Number.isSafeInteger(i)||i<2||i>n+1))fail('invalid_slice');
    }
    const enough=m.pairs.length>=(sample?2:1);
    rows=`${t('键','Key')} C${key} · ${t('共同','Shared')} ${m.pairs.length} · ${t('旧版独有','Original only')} ${m.removed.length} · ${t('新版独有','Comparison only')} ${m.added.length}
      <details><summary>${t('核对表格行号','Check table rows')}</summary>
      <p>${t('原件 → 对照','Original → comparison')} · ${m.pairs.map(([i,j])=>i+'→'+j).join(', ')||'—'}</p>
      <p>${t('移除','Removed')} · ${m.removed.join(', ')||'—'} · ${t('新增','Added')} · ${m.added.join(', ')||'—'}</p></details>
      <p>${enough?t('六种顺序需用两份原件重建。分项不代表独立因果。','Six orders require both originals. Terms do not establish independent causes.'):
        t('共同键不足，不能拆解。仅比较全表。','Insufficient shared keys. Full tables only.')}</p>`;
  }else if(m!==null)fail('invalid_slice');
  const assumed=sources.some(s=>s.unit==='unknown');
  return `<section class="impact-scope">
    <h3>${received?t('报告所列范围，尚未验证','Reported scope, not yet verified'):t('本次保存范围','Scope of this download')}</h3>
    <p>C${column} · ${h(statistics()[recipe])} · ${h(recipe==='arithmetic-mean/exact-1'?unit:statUnit(unit))}</p>
    ${[original,trial].map((x,i)=>`<p>v${sources[i].version} · ${h(sources[i].unit)} · n=${x.n} · ${t('分母','divisor')} ${x.divisor}</p>`).join('')}
    ${rows}
    <p class="warning">${assumed?t('单位未知，复算沿用报告假设','Unknown unit. Replay assumes the reported unit')+' '+h(unit)+'。 ':''}
    ${t('请对照记录核实键的含义与单位。键值一致不证明样本身份。','Check key meaning and units against your records. Matching keys cannot prove identity.')}</p>
  </section>`;
}

async function previewImpact(form,data){
  const ticket={};
  approvedPreviews.set(form,ticket);
  const valid=()=>form.isConnected&&$('#modal').open&&approvedPreviews.get(form)===ticket;
  let reason=t('报告无法读取或超过 64 KiB。','Unreadable report or larger than 64 KiB.');
  try{
    if(!data.reportFile.size||data.reportFile.size>65536)fail('invalid_slice');
    const bytes=await data.reportFile.arrayBuffer(),expected=data.digest.toLowerCase();
    reason=t('报告摘要不符。请向提供者另行核对 SHA-256。','Report digest mismatch. Verify SHA-256 separately with the provider.');
    if(await digestHex(bytes)!==expected)fail('invalid_slice');
    if(!valid())return;
    reason=t('摘要相符，但报告格式或版本不受支持。未读取原件。','Digest matches but the report format or version is unsupported. No originals read.');
    const raw=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(bytes),doc=JSON.parse(raw);
    const cross=doc.format==='verid-cross-review/1';
    if((!cross&&doc.format!=='verid-impact-review/1')||!Array.isArray(doc.sources)||doc.sources.length!==2||
       doc.sources.some(s=>!['csv','xlsx'].includes(s.kind)||!Number.isSafeInteger(s.version)||s.version<1||
         typeof s.sha256!=='string'||!/^[0-9a-f]{64}$/.test(s.sha256))||
       (!cross&&doc.sources[0].version===doc.sources[1].version))fail('invalid_slice');
    if(cross&&(!Array.isArray(doc.claims)||doc.claims.length!==2||!doc.conversion))fail('invalid_slice');
    if(!cross)reason=t('报告范围不一致，请检查列号、单位、分母及配对行号。未读取原件。','Inconsistent report scope. Check columns, units, divisors and row mapping. No originals read.');
    const inputs=doc.sources.map((s,i)=>`<label>${i+1} · ${i?t('对照原件','Comparison original'):t('锁定原件','Pinned original')} · v${s.version} · ${s.kind.toUpperCase()}
      <span class="hash">SHA-256<code>${s.sha256}</code></span>
      <input type="file" name="${i?'secondSource':'firstSource'}" required accept=".${s.kind}"></label>`).join('');
    show(t('报告摘要相符，尚未复算','Report digest matches · not yet recomputed'),`
      <p id="report-scope">${t('版本标签来自报告。摘要只用于比对字节，不能验证发件人。请逐项核对两份原件的授权。','Version labels come from the report. Digests check bytes only and cannot authenticate the sender. Check permission for each original.')}</p>
      <details><summary>${t('报告 SHA-256','Report SHA-256')}</summary><div class="hash"><code>${expected}</code></div></details>
      ${cross?`<p>${t('报告声明，尚未验证','Unverified report claims')} · ${doc.claims.map(x=>`C${h(x.column)} · ${h(x.recipe)} · ${h(x.unit)}`).join(' ← ')}
        · ${t('键','Key')} C${h(doc.key_column)} → C${h(doc.right_key)}</p>
        <label class="agree"><input required type="checkbox" name="cross">
        ${t('批准按上述字段和键复算两条声明','Approve both claims with these fields and keys')}
        ${doc.conversion.method?` · ${h(doc.conversion.source)} → ${h(doc.conversion.target)} · ${t('行值','Rows')} × ${h(doc.conversion.row_factor)} · ${t('统计量','Statistic')} × ${h(doc.conversion.statistic_factor)}`:''}</label>`:''}
      ${cross?'':impactScope(doc,true)}
      ${inputs}
      <p>${t('两份原件摘要都相符后才交给本机解析器。不会写入研究或对外发送。','Both files must match before local parsing. No study writes or external transfer.')}</p>
      <label class="agree"><input required type="checkbox" name="consent">${t('我有权使用这两份合成原件，批准本次本地复算','I have permission for both synthetic originals and approve this local calculation')}</label>`,
      'inspect-impact',t('只读复验','Verify read-only'));
    impactInputs.set($('#dialog-form'),{doc,raw,expected});
  }catch{
    if(valid())$('#dialog-error').textContent=reason;
  }
}

// Browser observations only. Never persist file identities or infer server completion.
const lineageWaits=[];
function waitHistory(){
  return '<div id="lineage-waits" role="status">'+lineageWaits.map(row=>
    '<p>'+row.map(([stage,ms])=>h(stage)+' '+ms+' ms').join(' → ')+'</p>').join('')+'</div>';
}
function cancelLineage(){
  const form=$('#dialog-form');
  const pending=impactChecks.get(form);
  if(!pending?.stop)return;
  pending.stop('cancel');
  close();
}
async function readLineage(form,data,replay,saved,ticket,valid){
  const started=performance.now(),controller=new AbortController(),events=[];
  lineageWaits.push(events);
  if(lineageWaits.length>5)lineageWaits.shift();
  const mark=stage=>{
    events.push([stage,Math.round(performance.now()-started)]);
    if(form.isConnected)form.querySelector('#lineage-waits').outerHTML=waitHistory();
  };
  const limit=15000;
  let timer,stopped=false;
  const interrupted=new Promise((_,reject)=>{
    ticket.stop=reason=>{
      if(stopped)return;
      stopped=true;
      form.elements.approve.checked=false;
      mark(reason==='timeout'?t('超时，结果未知','Timeout, outcome unknown'):t('已取消等待','Wait cancelled'));
      reject(Error(reason==='timeout'?'lineage_timeout':'cancelled'));
      controller.abort();
    };
    timer=setTimeout(()=>ticket.stop('timeout'),limit);
  });
  const active=()=>{
    if(!stopped&&performance.now()-started>=limit)ticket.stop('timeout');
    return !stopped&&valid();
  };
  async function inspect(){
    const file=replay?data.original:data.manifest;
    const suffix=replay&&file.name.match(/\.(csv|xlsx)$/i)?.[0].toLowerCase();
    if(replay&&(!saved||!suffix||!file.size||file.size>4194304))fail('source_mismatch');
    if(!replay&&(!file.size||file.size>32768))fail('lineage_invalid');
    mark(replay?t('读取原件','Read original'):t('读取清单','Read manifest'));
    const bytes=await file.arrayBuffer();
    if(!active())return;
    mark(t('读取完成','Read complete'));
    const digest=await digestHex(bytes);
    if(!active())return;
    if(digest!==(replay?(saved.groups?saved.groups[data.slot]?.source.sha256:saved.source):data.digest.toLowerCase()))fail(replay?'source_mismatch':'anchor_mismatch');
    const payload=replay?
      {...saved.payload,slot:data.slot,approve_original:true,inputs:[{suffix,data:encodeBytes(new Uint8Array(bytes))}]}:
      {raw:new TextDecoder('utf-8',{ignoreBOM:true}).decode(bytes),digest,consent:true,inputs:[]};
    mark(t('等待本地响应','Await local response'));
    const r=await api('inspect-lineage',payload,false,controller.signal,()=>{
      if(active())mark(t('收到响应头','Headers received'));
    });
    if(!active())return;
    mark(t('已读响应','Response read'));
    return {payload,r};
  }
  try{
    return await Promise.race([inspect(),interrupted]);
  }catch(error){
    if(!stopped)mark(error.message==='network'?t('连接中断，结果未知','Disconnected, outcome unknown'):t('未完成核对','Check incomplete'));
    if(error.message==='cancelled')return;
    throw error;
  }finally{
    clearTimeout(timer);
    delete ticket.stop;
  }
}

const impactInputs=new WeakMap();
const impactChecks=new WeakMap();
async function inspectImpact(form,data){
  const ticket={};
  approvedPreviews.set(form,ticket);
  const valid=()=>form.isConnected&&$('#modal').open&&form.elements.consent.checked&&approvedPreviews.get(form)===ticket;
  const prepared=impactInputs.get(form);
  if(!prepared||!valid())fail('consent_required');
  const {doc,raw,expected}=prepared;
  let reason='';
  try{
    const inputs=[];
    for(const [i,file] of [data.firstSource,data.secondSource].entries()){
      if(!valid())return;
      reason=(i?t('对照原件','Comparison original'):t('锁定原件','Pinned original'))+t('不符，请核对版本、顺序和文件格式。',' mismatch. Check the version, order and format.');
      const suffix=file.name.match(/\.(csv|xlsx)$/i)?.[0].toLowerCase();
      if(!suffix||suffix!=='.'+doc.sources[i].kind||!file.size||file.size>4194304)fail('invalid_slice');
      const buf=new Uint8Array(await file.arrayBuffer());
      if(await digestHex(buf)!==doc.sources[i].sha256)fail('invalid_slice');
      inputs.push({suffix,data:encodeBytes(buf)});
    }
    if(!valid())return;
    reason=t('未能复现报告，请核对解析器版本、配对和统计值。','Could not reproduce the report. Check parser versions, pairing and statistics.');
    const r=await api('inspect-impact',{raw,digest:expected,inputs,consent:true,approve_cross:data.cross==='on'});
    if(!valid())return;
    if(r.format==='verid-cross-review/1')return reconciliation(r);
    const line=(x,i)=>`v${r.versions[i]} · ${h(x.value)} · n=${x.n} · ${t('分母','divisor')} ${x.divisor} · ${statusLabel(x.verdict)}`;
    show(t('离线复算结果','Offline calculation'),`<section id="verified-impact">
      <p>${t('报告与两份原件摘要相符。统计和行号差异已复现。','Report and both original digests match. Statistics and row differences reproduced.')}</p>
      <p id="offline-status" class="warning">${t('当前状态未知。来源库可能已换版或撤销声明，撤销无法召回已下载的报告。引用前请向提供者核对。','Current status unknown. The source may have changed or the claim may have been withdrawn. Withdrawal cannot recall downloads. Ask the provider before citing.')}</p>
      <p>C${r.column} · ${h(r.recipe)} · ${h(r.recipe==='arithmetic-mean/exact-1'?r.unit:statUnit(r.unit))}</p>
      <h3>${t('声明值','Claim')} ${h(r.stated)} · Δ = ${h(r.delta)}</h3>
      <p>${t('锁定原件','Pinned original')} · ${line(r.original,0)}</p>
      <p>${t('对照原件','Comparison original')} · ${line(r.trial,1)}</p>
      ${pairing(r)}
      <p>${t('按位置比较的数值变化行','Changed numeric positions')} · ${r.changed_rows.join(', ')||'—'}</p>
      <p class="warning">${r.source_units.includes('unknown')?t('原件单位未知，沿用报告假设。','Unknown source unit. Report assumption retained. '):''}
      ${t('未核验原库、撤销状态、单位、身份或研究真实性。','Ledger, withdrawal status, units, identity and scientific validity remain unverified.')}</p>
      <div class="hash">SHA-256<code>${expected}</code></div></section>`);
  }catch(e){
    if(valid()){
      form.elements.consent.checked=false;
      $('#dialog-error').textContent=['invalid_slice','source_mismatch'].includes(e.message)?reason:message(e);
      $('#dialog-error').scrollIntoView({block:'nearest'});
    }
  }
}

const approvedPreviews=new WeakMap();
// A change also invalidates any preview still in flight, even if consent is renewed.
document.addEventListener('input',event=>{
  if(event.target.closest('form[data-op="inspect-lineage"],form[data-op="replay-lineage"],form[data-op="inspect-brief"],form[data-op="save-brief"],form[data-op="inspect-tree"],form[data-op="inspect-link"],form[data-op="prepare-lab"],form[data-op="inspect-lab"],form[data-op="download-lab"]')){
    if(event.target.name==='slot'){
      event.target.form.elements.original.value='';
      $('#approved-slot').textContent=event.target.value?' · '+event.target.value:'';
    }
    impactChecks.get(event.target.form)?.stop?.('cancel');
    impactChecks.delete(event.target.form);
    if(event.target.name!=='approve')event.target.form.elements.approve.checked=false;
    const originals=event.target.form.elements.originals;
    if(originals && !['approve','originals'].includes(event.target.name))originals.checked=false;
    $('#dialog-error').textContent='';
  }
  if(event.target.closest('form[data-op="reconcile"],form[data-op="renew"],form[data-op="scale"]')){
    if(event.target.form.dataset.op==='reconcile'){
      const f=event.target.form.elements;
      if(event.target.name==='calFile'){
        $('#cal-options').hidden=!f.calFile.value;f.priorPackage.value='';
        f.calConsent.required=!!f.calFile.value;
      }
      if(!['calConsent','consent'].includes(event.target.name))f.calConsent.checked=false;
    }
    impactChecks.delete(event.target.form);
    if(event.target.name!=='consent')event.target.form.elements.consent.checked=false;
  }
  if(event.target.closest('form[data-op="preview-received"]')){
    approvedPreviews.delete(event.target.form);
    $('#dialog-error').textContent='';
  }
  if(event.target.closest('form[data-op="inspect-impact"]')){
    approvedPreviews.delete(event.target.form);
    if(event.target.name!=='consent')event.target.form.elements.consent.checked=false;
    $('#dialog-error').textContent='';
  }
  if(event.target.closest('form[data-op="impact"],form[data-op="preview-selected"]'))impactChecks.delete(event.target.form);
  if(event.target.closest('form[data-op="impact"]')&&event.target.name!=='consent'){
    const form=event.target.form;
    form.elements.consent.checked=false;
    if(event.target.name==='target'){
      form.elements.assume.checked=false;
      $('#unit-assumption').hidden=item(ui.state.files,Number(event.target.value)).unit!=='unknown';
    }
  }
  const el=event.target,form=el.closest('form[data-op="column"],form[data-op="recheck-stat"]');
  if(!form)return;
  approvedPreviews.delete(form);
  if(el.name!=='consent')form.elements.consent.checked=false;
  if(['unit','recipe'].includes(el.name)){
    const unit=form.elements.unit.value;
    const variance=form.elements.recipe.value!=='arithmetic-mean/exact-1';
    $('#claim-hint').textContent=variance?
      t('输入方差（十进制数或分数，如 8/3），平方单位','Variance as a decimal or fraction such as 8/3. Squared unit')+' · '+(unit?statUnit(unit):'—'):
      t('均值使用原单位，输入十进制数。','Mean in the input unit. Enter a decimal.');
  }
});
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
    if(['inspect-lineage','replay-lineage','inspect-brief','save-brief','inspect-tree','inspect-link','save-link','inspect-lab','prepare-lab','download-lab'].includes(op)){
      if(data.approve!=='on')fail('consent_required');
      const ticket={},saved=approvedPreviews.get(form);
      impactChecks.set(form,ticket);
      const valid=()=>form.isConnected&&$('#modal').open&&form.elements.approve.checked&&impactChecks.get(form)===ticket;
      if(op==='save-link'){
        if(!saved||$('#link-json').textContent!==saved.raw||$('#link-digest').textContent!==saved.digest)fail('link_invalid');
        if(!valid())return;
        download(new Blob([saved.raw],{type:'application/json'}),saved.filename);close();return;
      }
      if(op==='inspect-lineage'||op==='replay-lineage'){
        const replay=op==='replay-lineage';
        const result=await readLineage(form,data,replay,saved,ticket,valid);
        if(!result||!valid())return;
        const {payload,r}=result;
        if(r.groups){
          const options=Object.entries(r.groups).filter(([,g])=>g.source.sha256&&g.column.unit);
          show(t('两表三项 · 只读核对','Two tables, three claims · read only'),`
            ${waitHistory()}<section id="dual-review">
            <p id="manifest-format">${h(r.format)} · ${t('Verid 自有 JSON，0.1.17 不支持。仅批准核对清单。','Custom Verid JSON, unsupported by 0.1.17. Manifest inspection only.')}</p>
            <p>${t('清单摘要相符，尚未从原件复算。样本关系、身份、当前授权和真实性未知。','Digest matched, no original replay yet. Sample relationship, identity, permissions and validity unknown.')}</p>
            ${Object.entries(r.groups).map(([slot,g])=>`<h3>${slot} · ${g.edges.length} ${t('条依赖','edges')}</h3>
              <p>${t('来源','Source')} · ${g.source.sha256?`v${g.source.version} · C${g.column.columnIndex} · <code>${g.source.sha256}</code>`:t('未披露','Withheld')}</p>
              ${Object.values(g.statistics).map(x=>`<p>${h(x.recipe)} · ${g.column.unit?`${h(x.stated)} → ${h(x.exact)} ${h(g.column.unit)}${x.power==='2'?'²':''} · n=${g.column.rows} · ${t('分母','divisor')} ${x.divisor} · ${h(statusLabel(x.verdict))}`:t('数值未披露','Values withheld')}</p>`).join('')}`).join('')}</section>
            <p>${t('仅可逐表复算披露齐全的组。核对另一表请重新打开清单并另行批准。','Replay one fully disclosed group at a time. Reopen and reapprove for the other table.')}</p>
            ${options.length?`<label>${t('选择原件组','Select group')}<select name="slot" required><option value="">—</option>${options.map(([slot])=>`<option value="${slot}">${slot} · v${r.groups[slot].source.version} · C${r.groups[slot].column.columnIndex} · ${r.groups[slot].source.sha256.slice(0,12)}…</option>`).join('')}</select></label>
            <input type="file" required name="original" accept=".csv,.xlsx">
            <label class="agree"><input type="checkbox" name="approve" required>${t('只批准选定组的原件读取和复算','Approve original read and replay for this group only')}<strong id="approved-slot"></strong></label>`:''}`,
            options.length?'replay-lineage':'',options.length?t('复算所选组','Replay selected group'):'',true);
          if(options.length)approvedPreviews.set($('#dialog-form'),{payload,groups:r.groups});
          return;
        }
        const source=!!r.source.sha256,numbers=!!r.column.unit,allow=source&&numbers&&!replay;
        const absent=t('未披露','Withheld');
        show(t('清单核对结果','Manifest review'),`
          ${waitHistory()}<section id="lineage-review">
          <p id="manifest-format">${h(r.format)} · ${r.slot?t('本次仅复算来源组 ','Replayed only group ')+h(r.slot):t('单表两项 · 受限映射','One table, two claims · restricted profile')}</p>
          <p>${t('清单摘要相符，依赖关系已核对','Manifest digest matched and dependencies checked')} · ${r.edges.length}</p>
          <p id="lineage-state">${r.slot?r.slot+' · ':''}${r.original_replay==='one_reproduced'?t('一项数值已从原件复算','One value reproduced from original'):r.original_replay==='both_reproduced'?t('两项数值已从原件复算，冲突仍按声明值判定','Both values reproduced from original. Verdicts compare stated values.'):t('未复算，仅核对清单','Manifest only, no replay')}</p>
          <p>${t('来源','Source')} · ${source?`v${r.source.version} · C${r.column.columnIndex} · <code>${h(r.source.sha256)}</code>`:absent}</p>
          <p>${t('数值','Numbers')} · ${numbers?`n=${r.column.rows} · ${t('声明单位','Declared unit')} ${h(r.column.unit)}`:absent}</p>
          ${Object.values(r.statistics).map(x=>`<p>${h(x.recipe)} ${numbers?`· ${t('声明 → 结果','Stated → result')} ${h(x.stated)} → ${h(x.exact)} ${h(r.column.unit)}${x.power==='2'?'²':''} · ${t('分母','Divisor')} ${x.divisor} · ${h(statusLabel(x.verdict))}`:''}</p>`).join('')}
          <p class="warning">${t('当前版本、撤回与授权状态未知。不能证明单位、身份或科研真实性。版本差异需另核两版原件。','Current version, withdrawal and permission unknown. Unit, identity and scientific truth unverified. Version comparison requires both originals separately.')}</p>
          </section>
          ${allow?`<label>${t('可选 · 另获授权的合成原件','Optional separately authorized synthetic original')}<input type="file" required name="original" accept=".csv,.xlsx"></label>
            <label class="agree"><input type="checkbox" name="approve" required>${t('另行批准读取此原件并复算两项数值','Separately approve reading this original and recomputing both values')}</label>`:replay?'':t('缺少来源或数值，不能从清单补算。','Replay blocked by withheld source or numbers.')}`,
          allow?'replay-lineage':'',allow?t('核对原件并复算','Replay from original'):'',true);
        if(allow)approvedPreviews.set($('#dialog-form'),{payload,source:r.source.sha256});
        return;
      }
      if(op==='inspect-brief'){
        if(!data.brief.size||data.brief.size>512)fail('brief_invalid');
        const payload={digest:data.digest.toLowerCase(),approve_brief:true};
        const bytes=await data.brief.arrayBuffer();
        if(await digestHex(bytes)!==payload.digest)fail('anchor_mismatch');
        if(!valid())return;
        payload.raw=new TextDecoder('utf-8',{ignoreBOM:true}).decode(bytes);
        if(data.second.name||data.secondHash){
          if(!data.second.name||!data.secondHash||data.second.size>512)fail('brief_second');
          const second=await data.second.arrayBuffer();
          payload.second_digest=data.secondHash.toLowerCase();
          if(await digestHex(second)!==payload.second_digest)fail('brief_second');
          if(!valid())return;
          payload.second=new TextDecoder('utf-8',{ignoreBOM:true}).decode(second);
        }
        let result=await api(op,payload);
        if(!valid())return;
        if(data.package.name||data.packageHash||data.originals){
          if(result.scope.conflicts.length)fail('brief_conflict');
          if(!data.package.name||!data.packageHash||data.originals!=='on')fail('consent_required');
          if(data.package.size>3145728)fail('lab_limit');
          payload.package_digest=data.packageHash.toLowerCase();
          const source=await data.package.arrayBuffer();
          if(await digestHex(source)!==payload.package_digest)fail('lab_digest');
          if(!valid())return;
          payload.package=new TextDecoder('utf-8',{ignoreBOM:true}).decode(source);
          payload.approve_lab=true;
          result=await api(op,payload);
        }
        if(valid())show(t('精简记录核对','Minimal record check'),`
          <h3 id="brief-status">${result.replayed?t('另选完整包已复算，披露项一致','Separate package replayed · disclosed flags agree'):t('仅格式与摘要相符，未复算','Format and digest only · no replay')}</h3>
          ${recipientScope(result)}`,'','',true);
        return;
      }
      if(op==='save-brief'){
        if(!saved||$('#brief-json').textContent!==saved.raw||$('#brief-digest').textContent!==saved.digest)fail('consent_required');
        const receipt=await api('reconcile',{...saved.request,lab:'download',approve_brief:true,
          revision:saved.preview_revision,lab_digest:saved.local_anchor,brief_digest:saved.digest});
        if(receipt.raw!==saved.raw||await digestHex(new TextEncoder().encode(receipt.raw))!==saved.digest)fail('brief_mismatch');
        if(!valid())return;
        download(new Blob([saved.raw],{type:'application/json'}),saved.filename);close();return;
      }
      if(op==='inspect-tree'){
        const links=Array.from(form.elements.links.files),packages=Array.from(form.elements.packages.files);
        const anchors=data.anchors.trim().toLowerCase().split(/\s+/);
        if(!links.length||links.length>32||links.length!==anchors.length)fail('tree_count');
        if(packages.length&&data.originals!=='on')fail('consent_required');
        if(packages.length>8||packages.some(f=>f.size>3145728)||packages.reduce((a,f)=>a+f.size,0)>6291456)fail('tree_size');
        const payload={links:[],anchors,approve_link:true,packages:[],approve_lab:false};
        async function read(f){
          const bytes=new Uint8Array(await f.arrayBuffer());
          if(!bytes.length||bytes.some(b=>b>127))fail('link_invalid');
          return new TextDecoder().decode(bytes);
        }
        for(const f of links){
          if(!valid())return;
          if(f.size>32768)fail('link_invalid');
          payload.links.push(await read(f));
        }
        if(!valid())return;
        let tree=await api(op,payload);
        if(packages.length){
          for(const f of packages){
            if(!valid()||!form.elements.originals.checked)return;
            payload.packages.push(await read(f));
          }
          if(!valid()||!form.elements.originals.checked)return;
          tree=await api(op,{...payload,approve_lab:true});
        }
        if(valid())treeView(tree);
        return;
      }
      if(op==='inspect-link'){
        const payload={digest:data.digest.toLowerCase(),approve_link:true,approve_lab:data.originals==='on'};
        for(const name of ['link','parent','child']){
          const f=data[name];
          if(name!=='link'&&!f.name)continue;
          if(name!=='link'&&!payload.approve_lab)fail('consent_required');
          if(f.size>(name==='link'?32768:3*1024*1024))fail('lab_limit');
          if(!valid())return;
          payload[name==='link'?'raw':name]=new TextDecoder('utf-8',{ignoreBOM:true}).decode(await f.arrayBuffer());
        }
        if(!valid())return;
        const result=await api(op,payload);
        if(valid())linkView(result);
        return;
      }
      if(op==='inspect-lab'){
        if(data.package.size>3*1024*1024)fail('lab_limit');
        const bytes=await data.package.arrayBuffer(),digest=data.digest.toLowerCase();
        if(await digestHex(bytes)!==digest)fail('lab_digest');
        if(!valid())return;
        const raw=new TextDecoder('utf-8',{ignoreBOM:true}).decode(bytes);
        const verified=await api(op,{raw,digest,approve_lab:true});
        if(valid())reconciliation(verified.review,null,verified);
        return;
      }
      if(!saved)fail('consent_required');
      if(op==='prepare-lab'){
        if(data.calibration.size>4096)fail('calibration_invalid');
        const calibration=new TextDecoder('utf-8',{ignoreBOM:true}).decode(await data.calibration.arrayBuffer());
        if(!valid())return;
        const request={...saved.request,expect:saved.expect,include_originals:true,calibration};
        if(saved.minimal){
          request.brief_fields=Object.keys(briefFields()).filter(k=>data[k]==='on');
          if(!request.brief_fields.length)fail('brief_fields');
        }
        const summary=await api('reconcile',{...request,lab:'preview'});
        if(saved.minimal){
          if(valid())briefPreview(summary,request);
          return;
        }
        if(!valid())return;
        show(t('私有测量包预览','Private measurement preview'),`
          ${packageScope(summary)}
          ${calibrationView(summary)}
          <label class="agree"><input required type="checkbox" name="fullScope">${t('已核查两份完整原件及未选内容，确认可保存未加密副本','I reviewed both originals including unused content and can save an unencrypted copy')}</label>
          <label class="agree"><input required type="checkbox" name="approve">${t('已审阅校准结果，批准将完整私有包保存到本机','I reviewed the checks and approve this full local download')}</label>`,
          'download-lab',t('下载私有包','Save private package'),true);
        approvedPreviews.set($('#dialog-form'),{request,digest:summary.digest});return;
      }
      if(data.fullScope!=='on'||$('#lab-digest').textContent!==saved.digest)fail('consent_required');
      if(saved.filename&&data.changes!=='on')fail('consent_required');
      const result=await api('reconcile',{...saved.request,lab:'download',approve_lab:true,lab_digest:saved.digest,link_mode:data.linkMode||null});
      if(await digestHex(new TextEncoder().encode(result.raw))!==saved.digest)fail('lab_digest');
      if(!valid()||!form.elements.fullScope.checked||$('#lab-digest').textContent!==saved.digest)return;
      download(new Blob([result.raw],{type:'application/json'}),saved.filename||'verid-measurement.json');
      if(result.link)linkPreview(result.link);else close();return;
    }
    if(op==='preview-cross'||op==='download-cross'){
      const saved=approvedPreviews.get(form),save=op==='download-cross';
      if(!saved||save&&data.approve!=='on')fail('consent_required');
      const {request,expect}=saved;
      const result=await api('reconcile',{...request,expect,[save?'download_review':'preview_review']:true});
      if(!form.isConnected||!$('#modal').open||approvedPreviews.get(form)!==saved)return;
      if(!result.review||result.review_sha256!==expect)fail('revision_changed');
      if(save){
        if(!form.elements.approve.checked||result.review!==saved.raw||$('#impact-json').textContent!==saved.raw||
           $('#impact-hash').textContent!==expect)fail('consent_required');
        approvedPreviews.delete(form);
        download(new Blob([saved.raw],{type:'application/json'}),'verid-cross.json');close();return;
      }
      show(t('双来源报告预览','Two-source preview'),`
        <p>${t('包含两条声明、精确差值、行号、单位与原件摘要，可关联研究。无原件、键值、文件名或批注。撤销无法召回下载。','Both claims, exact deltas, rows, units and hashes are linkable. No originals, key values, filenames or notes. Withdrawal cannot recall a download.')}</p>
        <p>${t('单独传递摘要。接收方需另获两份原件的使用权。','Keep the digest separate. The recipient needs separate permission for both originals.')}</p>
        <div class="hash">SHA-256<code id="impact-hash">${expect}</code></div>
        <pre id="impact-json">${h(result.review)}</pre>
        <p>${btn('prepare-brief',t('只导出所选判断','Export selected flags only'),'','outline')} ${btn('prepare-lab',t('另建私有测量包','Build private measurement package'),'','outline')}</p>
        <label class="agree"><input type="checkbox" name="approve" required>${t('已核对两条声明，批准本次本地下载','I reviewed both claims and approve this local download')}</label>`,
        'download-cross',t('下载 JSON','Download JSON'),true);
      approvedPreviews.set($('#dialog-form'),{request,expect,raw:result.review});return;
    }
    if(op==='preview-impact'||op==='preview-selected'||op==='download-impact'){
      const saved=approvedPreviews.get(form),save=op==='download-impact';
      if(!saved||save&&data.approve!=='on')fail('consent_required');
      const pick=op==='preview-selected'?saved.eligible.find(r=>String(r.stat)===data.onlyStat):null;
      if(op==='preview-selected'&&!pick)fail('consent_required');
      const request=pick?{...saved.request,stat:pick.stat,also:[]}:saved.request;
      const expect=pick?pick.review_sha256:saved.expect;
      const ticket={};
      impactChecks.set(form,ticket);
      const result=await api('impact',{...request,expect,[save?'download_review':'preview_review']:true});
      if(!form.isConnected||!$('#modal').open||approvedPreviews.get(form)!==saved)return;
      if(impactChecks.get(form)!==ticket||pick&&form.elements.onlyStat.value!==data.onlyStat)return;
      if(!result.review||result.review_sha256!==expect||result.stat!==request.stat)fail('revision_changed');
      if(save){
        if(!form.elements.approve.checked||result.review!==saved.raw||$('#impact-json').textContent!==saved.raw||
           $('#impact-hash').textContent!==expect)fail('consent_required');
        approvedPreviews.delete(form);
        download(new Blob([saved.raw],{type:'application/json'}),'verid-impact.json');close();return;
      }
      show(t('核对差异报告','Review comparison report'),`
        <h3 id="preview-claim">Z${result.stat} · C${result.column} · ${h(statistics()[result.recipe])} · Δ = ${h(result.delta)}</h3>
        ${impactScope(JSON.parse(result.review),false)}
        <p>${t('仅含这一条声明。其他同源声明及其冲突或缺失未包含。','One claim only. Other claims, conflicts and missing values are outside this report.')}</p>
        <p>${t('包含精确统计、声明、配对行号、版本、单位和原件摘要，仍可关联。排除原件、键值、表头、路径和批注。仅保存到本机，撤销无法召回副本。','Exact statistics, claim, paired positions, versions, units and source hashes can be linked. No originals, key values, headers, paths or notes. Download locally only. Withdrawal cannot recall copies.')}</p>
        <p>${t('分开保管摘要。离线复验需另行授权两份合成原件。','Keep this digest separately. Offline verification requires both independently authorized synthetic originals.')}</p>
        <div class="hash">SHA-256<code id="impact-hash">${expect}</code></div>
        <pre id="impact-json">${h(result.review)}</pre>
        <label class="agree"><input type="checkbox" name="approve" required>${t('已审阅，授权下载这份报告','I reviewed and approve this download')}</label>`,
        'download-impact',t('下载 JSON','Download JSON'),true);
      approvedPreviews.set($('#dialog-form'),{request,expect,raw:result.review});return;
    }
    if(op==='reconcile'||op==='scale'||op==='renew'){
      const scope=approvedPreviews.get(form),ticket={};
      if(!scope||data.consent!=='on')fail('consent_required');
      impactChecks.set(form,ticket);
      const request=op==='scale'?scope:op==='renew'?{...scope,left:data.left,right:data.right,consent:true}:
        {...scope,right:Number(data.right),key_column:Number(data.matchKey),consent:true,prior_review:data.priorReview||null};
      if(op==='reconcile'&&data.calFile){
        if(data.calConsent!=='on')fail('consent_required');
        Object.assign(request,{calibration_file:Number(data.calFile),approve_calibrations:true,prior_package:data.priorPackage||null});
      }
      if(op==='scale'&&request.confirm_conversion!==$('#scale-digest').textContent)fail('consent_required');
      const r=await api('reconcile',request);
      if(form.isConnected&&$('#modal').open&&impactChecks.get(form)===ticket&&form.elements.consent.checked){
        if(request.baseline&&r.changes)renewalPreview(r,request);
        else reconciliation(r,request);
      }
      return;
    }
    if(op==='lineage'||op==='save-lineage'){
      const saved=approvedPreviews.get(form),saving=op==='save-lineage',ticket={};
      if(!saved||data.consent!=='on')fail('consent_required');
      const request=saving?saved.request:{study:saved.study,revision:saved.revision,consent:true,
        stats:[saved.anchor,Number(data.peer)],fields:['source','numbers'].filter(k=>data[k]==='on')};
      impactChecks.set(form,ticket);
      if(!saving&&data.extra){
        request.stats.push(Number(data.extra));
        request.approve_b=data.approveB==='on';
        if(data.keyA||data.keyB)request.key_columns=[Number(data.keyA),Number(data.keyB)];
        request.fields_b=['source','numbers'].filter(k=>data[k+'B']==='on');
      }
      const dual=request.stats.length===3;
      const r=await api('lineage',request);
      if(!form.isConnected||!$('#modal').open||!form.elements.consent.checked||impactChecks.get(form)!==ticket)return;
      if(saving){
        if(saved.raw!==r.raw||$('#lineage-json').textContent!==r.raw||$('#lineage-digest').textContent!==r.digest)fail('column_digest');
        download(new Blob([r.raw],{type:dual?'application/json':'application/ld+json'}),dual?'verid-two-tables.json':'verid-lineage.jsonld');
        approvedPreviews.delete(form);close();return;
      }
      show(t('本地另存前核对','Review before saving locally'),`
        ${dual?`<p id="dual-keys">${r.key_check==='equal_set'?t('本机核对通过，唯一键集合相同。不能证明样本身份。','Unique key sets match locally. Sample identity remains unproven.'):t('未核对样本键，关系未知。','Sample keys not checked. Relationship unknown.')} ${t('清单不含键或核对结果。0.1.17 无法打开此自有格式。','Keys and key checks are excluded. Verid 0.1.17 cannot read this custom format.')}</p>`:''}
        <p>Z${request.stats.join(' + Z')} · ${dual?'Verid JSON · A (2) + B (1)':'JSON-LD / PROV-O'} · ${t('Verid 受限映射，未认证','restricted Verid profile, uncertified')}</p>
        <p>${t('不含原件、行值、路径或审批历史。明文可关联，无法召回。不能独立复算或证明身份、真实性及当前授权。','No originals, row values, paths or approval history. Plaintext, linkable and not recallable. No independent replay, identity, truth or current permission proof.')}</p>
        <p>${t('另行可信传递清单 SHA-256','Keep manifest SHA-256 on a separate trusted channel')}</p>
        <code id="lineage-digest">${r.digest}</code><pre id="lineage-json">${h(r.raw)}</pre>
        <label class="agree"><input required type="checkbox" name="consent">${t('批准再次核对并仅本地另存上述内容','Approve recheck and local save of these exact contents')}</label>`,
        'save-lineage',t('另存清单','Save manifest'),true);
      approvedPreviews.set($('#dialog-form'),{raw:r.raw,request:{...request,token:r.token,token_b:r.token_b,expect:r.digest}});return;
    }
    if(op==='impact'){
      const req=approvedPreviews.get(form);
      if(!req||data.consent!=='on')fail('consent_required');
      const also=new FormData(form).getAll('also').map(Number);
      const request={...req,also,target:Number(data.target),consent:true,key_column:data.pairKey?Number(data.pairKey):null,assume_unit:data.assume==='on'};
      const ticket={};
      impactChecks.set(form,ticket);
      const r=await api(op,request);
      if(!form.isConnected||!$('#modal').open||!form.elements.consent.checked||impactChecks.get(form)!==ticket)return;
      const why={
        header:t('所选列的表头改变、为空或不唯一','Column header changed, empty or ambiguous'),
        unit:t('单位不符，未自动换算','Units differ. No automatic conversion'),
        unknown:t('当前单位未知，未授权假设','No approval to assume missing units'),
        number:t('当前列含非数值或不支持的数字','Unsupported numeric values'),
        missing:t('缺列，或行数减少且没有有效键','Missing column or fewer rows without a valid key'),
        sample:t('样本方差至少需要两行','Sample variance needs at least two rows'),
        limit:t('超过 256 行限制','More than 256 data rows'),
        origin:t('只允许合成文件','Only synthetic files allowed')
      };
      const line=x=>`${h(x.value)} · n=${x.n} · ${t('分母','divisor')} ${x.divisor} · ${statusLabel(x.verdict)}`;
      if(r.format==='verid-shared-impact/1')return sharedResults(r,why,line,request);
      show(t('换版影响试算','Source change impact'),`<section id="impact-result">
        <p>S${r.study} · Z${r.stat} · C${r.column} · ${h(r.recipe)} · ${h(r.power===2?statUnit(r.unit):r.unit)}</p>
        <h3>${t('声明值','Claim')} ${h(r.stated)} · ${r.withdrawn?t('已撤销，仍保留历史','Withdrawn, history retained'):t('未撤销','Not withdrawn')}</h3>
        <p>F${r.pinned} v${r.versions[0]} · ${t('原件','Original')} · ${line(r.original)}</p>
        <p>F${r.current} v${r.versions[1]} · ${t('对照文件单位','Comparison file unit')} ${h(r.current_unit)}</p>
        ${pairing(r)}
        ${r.blocked?`<p class="warning">${why[r.blocked]}</p>`:`
          <h3>${t('假设使用对照版本','Trial with selected version')} · ${line(r.trial)}</h3>
          <p>Δ = ${h(r.delta)}${r.mapping?.pairs?'':` · ${t('新增位置','Extra positions')} ${r.extra_positions}`}</p>
          <p>${t('按位置比较的数值变化行','Changed numeric positions')} (${r.changed_rows.length}) · ${r.changed_rows.join(', ')||'—'}</p>
          ${r.current_unit==='unknown'?`<p>${t('试算假设沿用原单位','Trial assumes the original unit')}</p>`:''}`}
        <p class="warning">${t('不能确认样本身份或研究真实性。未改绑、恢复或导出声明。','No proof of sample identity or validity. No rebinding, restoration or export.')}</p></section>`,
        r.review_sha256?'preview-impact':'',r.review_sha256?t('预览差异报告','Preview report'):'');
      if(r.review_sha256)approvedPreviews.set($('#dialog-form'),{request,expect:r.review_sha256});
      return;
    }
    if(op==='recovery'){
      const {plan,mode}=approvedPreviews.get(form)||{};
      if(!plan||!mode||data.approve!=='on')fail('consent_required');
      approvedPreviews.delete(form);
      const receipt=await api(op,{mode,head:plan.current.head,consent:true,approve:mode});
      recoveryReceipt(receipt);return;
    }
    if(op==='save-stat'){
      const preview=approvedPreviews.get(form);
      if(!preview?.request||preview.digest!==$('#record-hash').textContent||data.persist!=='on')fail('consent_required');
      const saved=await api(op,{...preview.request,digest:preview.digest,persist:true});
      ui.state=saved.state;ui.node='z'+saved.outcome.stat;ui.tab='graph';
      close();render({top:true});notify(t('已记录统计声明','Statistical claim recorded'));return;
    }
    if(op==='toggle-stat'){
      data.stat=Number(data.stat);data.enabled=!item(ui.state.statistics,data.stat).enabled;
    }
    if(op==='column'||op==='recheck-stat'){
      const request={};
      approvedPreviews.set(form,request);
      const recording=op==='column';
      const payload=recording?{file:data.file,column:Number(data.column),unit:data.unit,recipe:data.recipe,claimed:data.claimed,consent:data.consent==='on'}:
        {stat:Number(data.stat),consent:data.consent==='on'};
      const result=await api(op,payload);
      if(!form.isConnected||approvedPreviews.get(form)!==request||!form.elements.consent.checked)return;
      const {projection:p,claim:c,result:r}=JSON.parse(result.raw);
      const canDownload=recording||['match','conflict'].includes(result.status);
      show(recording?t('确认统计包','Review statistic disclosure'):t('原件与记录逐行一致','Original matches every recorded row'),`
        ${recording?'':`<p>${statusLabel(result.status)} · ${t('复算仅针对锁定版本，不能证明研究真实。','Only the recorded version was checked. Scientific validity remains unproven.')}</p>`}
        <h3>${statLine(r,c,p.scope.unit)}</h3>
        ${statTrace(r,p.scope.unit)}
        <p>${t('精确值、列号、版本、原件摘要可关联。无文件名、表头和其他列。不能保证匿名。撤回声明不会召回已下载的评审包。','Exact values, column position, version and source digest can be linked. No filename, headings or other columns. No anonymity guarantee. Withdrawing a claim cannot recall a downloaded packet.')}</p>
        ${recording&&!ui.state.readonly?btn('record-stat',t('记录到本地证据图…','Record in local graph…'),'link','outline'):''}
        <p>${canDownload?t('以下是完整下载内容','Complete download contents'):t('历史记录只读，不单独导出','Historical record. Separate download unavailable.')}</p>
        <p>v${p.scope.version} · ${t('列','Column')} ${p.scope.column} · ${t('行','Rows')} ${p.scope.first_row}–${p.scope.last_row} · n = ${p.values.length}</p>
        <pre id="column-json">${h(result.raw)}</pre>
        <div class="hash">SHA-256<code id="slice-hash">${h(result.digest)}</code></div>
        ${canDownload?`<label class="agree"><input required type="checkbox" name="approve">${t('已逐项核对，同意本地下载','I reviewed the fields and approve local download')}</label>`:''}`,
        canDownload?'save-column':'',canDownload?t('本地下载','Save locally'):'',true);
      if(canDownload)approvedPreviews.set($('#dialog-form'),{...result,request:recording?payload:null,
        filename:r.variance===undefined?'verid-mean.json':'verid-variance.json'});
      return;
    }
    if(op==='save-slice'||op==='save-column'){
      const result=approvedPreviews.get(form);
      if(!result||data.approve!=='on'||result.digest!==$('#slice-hash').textContent)fail('consent_required');
      if(op==='save-column'&&result.raw!==$('#column-json').textContent)fail('consent_required');
      download(new Blob([result.raw],{type:'application/json'}),op==='save-column'?result.filename:'verid-claim.json');
      approvedPreviews.delete(form);close();return;
    }
    if(op==='preview-received')return await previewImpact(form,data);
    if(op==='inspect-impact')return await inspectImpact(form,data);
    if(op==='inspect-slice'||op==='inspect-column'){
      let reason=t('无法读取文件，请确认下载完成后重新选择。','Cannot read the file. Finish downloading and choose it again.');
      try{
        const file=data.sliceFile,digest=data.digest.toLowerCase();
        if(!file.size||file.size>(op==='inspect-column'?8192:16384))fail('invalid_slice');
        const bytes=await file.arrayBuffer();
        const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),b=>b.toString(16).padStart(2,'0')).join('');
        reason=t('摘要不符，请核对文件和单独取得的 SHA-256。','Digest mismatch. Check the file and the separately obtained SHA-256.');
        if(hash!==digest||!form.isConnected)fail('invalid_slice');
        reason=t('依赖或配方不匹配，请检查声明包版本与原件。','Check the claim format, original files and installed recipe.');
        const doc=await api(op,{raw:new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(bytes),digest});
        if(!form.isConnected)return;
        if(op==='inspect-column'){
          const prior=approvedPreviews.get(form),s=doc.scope;
          const identical=prior?.digest===digest;
          const overlap=prior&&prior.scope.source_sha256===s.source_sha256&&prior.scope.column===s.column;
          const comparison=!prior?'':identical?t('同一快照','Identical snapshot'):!overlap?
            t('来源或列不同，分开核对','Different source or column. Keep separate.'):
            prior.result.input_sha256!==doc.result.input_sha256?t('来源重叠，但版本、单位或数值不同','Overlapping source with different version, unit or values'):
            prior.result.recipe!==doc.result.recipe?t('相同输入，统计方法不同，不能直接判定声明矛盾','Same input, different statistics. No direct contradiction can be inferred.'):
            prior.stated_exact===doc.stated_exact?t('相同输入与方法，声明数值等价','Same input and method. Numerically equivalent claims.'):
            t('相同输入，不同声明，数值互相矛盾','Same input and method. The stated values contradict each other.');
          show(t('只读统计复验','Read-only statistic check'),`
            <div id="column-result"><p>${h(doc.format)} · v${s.version} · ${t('列','Column')} ${s.column} · ${s.first_row}–${s.last_row}</p>
            <h3>${statLine(doc.result,doc.claim,s.unit)}</h3>
            ${statTrace(doc.result,s.unit)}
            <p>${t('使用包内精确数值复算。未检查完整原件，无法证明来源、单位或科学结论。','Calculated from the disclosed values. The full source was not checked. Origin, units and conclusions remain unverified.')}</p>
            <div class="hash">SHA-256<code>${h(digest)}</code></div>
            <details><summary>${t('检查所选数值及来源摘要','Inspect values and source digest')}</summary>
              <div class="hash">SHA-256<code>${h(s.source_sha256)}</code></div>
              <div class="hash">${t('列投影','Column projection')}<code>${h(doc.result.input_sha256)}</code></div>
              <div class="hash">${t('运算结果','Calculation result')}<code>${h(doc.claim.result_sha256)}</code></div>
              <pre>${h(doc.values.map((v,i)=>String(s.first_row+i)+' · '+v).join('\n'))}</pre></details>
            ${prior?`<p>${h(comparison)}</p><div class="hash">${t('前一份','Previous')} · ${statistics()[prior.result.recipe]} · ${statLine(prior.result,prior.claim,prior.scope.unit)}<code>${h(prior.digest)}</code></div>`:''}
            ${btn('compare-column',t('比较另一份','Compare another'),'','outline')}</div>`);
          approvedPreviews.set($('#dialog-form'),doc);return;
        }
        const o=doc.origin;
        show(t('只读复算完成','Read-only calculation complete'),`
          <div id="slice-result"><p>verid-synthetic-claim/1 · S${o.study} · v${o.revision} · C${o.claim}@${o.version} · R${o.run}</p>
          <h3>${h(doc.metric)} · ${h(doc.value)} → ${h(doc.computed)} · ${doc.status==='conflict'?t('数值冲突 · conflict','Numeric conflict'):t('相符 · match','Numeric match')}</h3>
          <p>F${o.source} · ${h(doc.citation)} → C${o.claim}</p>
          <p>F${o.input} · observations.csv → R${o.run} → ${t('结果和图表','Result and chart')}</p>
          <p>${t('根据本机合成原件重算均值并核对图表。运行环境和原输出仅保留摘要，未重放历史进程。结果不能证明研究真实性。','Means recomputed and chart checked with local fixtures. Environment and original output are digest references only. No historical process replay or proof of scientific validity.')}</p>
          <details><summary>SHA-256</summary><pre>${h(JSON.stringify(doc,null,2))}</pre></details></div>`);
      }catch(e){
        if(form.isConnected)$('#dialog-error').textContent=e.message==='invalid_slice'?reason:(
          e.name==='Error'?message(e):reason);
      }
      return;
    }
    if(op==='receipt'){
      try{await inspectReceipt(form);}
      catch(err){if(!form.isConnected)return;
        $('#dialog-error').textContent=err.message==='commit'?t('结束摘要缺失或不符。保留原记录，核对原始文件和退出码，不能确认结果。','Missing or mismatched commit digest. Keep the original and check the exit code. Outcome unconfirmed.'):t('请检查阶段顺序、复算清单和文件格式。对照需两份 JSONL（JSON/JSONL ≤ 512 KiB，ZIP ≤ 66 MiB）。','Check phase order, replay list and format. Comparison requires two JSONL files (JSON/JSONL ≤ 512 KiB, ZIP ≤ 66 MiB).');}
      return;
    }
    if(op==='summary'){
      const result=await api('summary',{consent:data.consent==='on',mode:data.mode});
      const summary=result.summary,bands=summary.format==='verid-bands/1';
      const raw=JSON.stringify(result,null,2)+'\n';
      let table;
      if(bands){
        const labels={match:t('数值相符','Numeric matches'),conflict:t('数值冲突','Numeric conflicts'),unresolved:t('其余（含单位问题）','Other, including unit issues')};
        table=`<p>${t('区间隐藏了精确数量、人审、总数及缺失材料。0–4 不代表零。','Exact counts, reviews, totals and missing requirements are withheld. 0–4 does not mean zero.')}</p>
          <table><tbody>${Object.entries(labels).map(([k,label])=>`<tr><th>${label}</th><td>${h(summary.bands[k])}</td></tr>`).join('')}</tbody></table>`;
      }else{
        const columns=['open','contested','reviewed'];
        const rows=Object.entries(summary.counts).filter(([,counts])=>columns.some(k=>counts[k]));
        table=`<p class="warning">${t('精确交叉计数可能暴露少量或唯一记录。','Exact counts may reveal small or unique groups.')}</p>
          <p>${t('声明','Claims')} · ${summary.claims} &nbsp; ${t('缺失材料','Missing requirements')} · ${summary.missing_requirements}</p>
          <table><thead><tr><th>${t('核验结果','Check')}</th>${columns.map(k=>`<th>${statusLabel(k)}</th>`).join('')}</tr></thead>
          <tbody>${rows.map(([k,counts])=>`<tr><th>${statusLabel(k)}</th>${columns.map(c=>`<td>${counts[c]}</td>`).join('')}</tr>`).join('')}</tbody></table>`;
      }
      show(bands?t('预览合并区间','Preview grouped ranges'):t('预览精确计数','Preview exact counts'),`
        <div class="table-wrap">${table}</div>
        <p>${t('请另存摘要值。完整性校验无法保证匿名或研究真实。','Keep the digest separately. Integrity checks cannot guarantee anonymity or research validity.')}</p>
        <div class="hash">SHA-256<code id="summary-hash">${h(result.sha256)}</code></div>
        <details><summary>${t("检查全部字段","Inspect all fields")}</summary><pre id="summary-json">${h(raw)}</pre></details>
        <label class="agree"><input type="checkbox" name="approve" required><span>${t('我已检查预览，同意仅保存到本机','I reviewed this preview and approve saving locally')}</span></label>`,
        'save-summary',t('下载 JSON','Download JSON'),true);
      approvedPreviews.set($('#dialog-form'),{raw,bands});
      return;
    }
    if(op==='save-summary'){
      const preview=approvedPreviews.get(form);
      if(data.approve!=='on'||!preview||preview.raw!==$('#summary-json').textContent)fail('consent_required');
      download(new Blob([preview.raw],{type:'application/json'}),preview.bands?'verid-ranges.json':'verid-review.json');
      approvedPreviews.delete(form);close();return;
    }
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
    if(!form.isConnected||!$('#modal').open)return;
    if(op==='inspect-lineage'||op==='replay-lineage')form.elements.approve.checked=false;
    if(op==='lineage'||op==='save-lineage'){
      impactChecks.delete(form);
      approvedPreviews.delete(form);
      form.elements.consent.checked=false;
      form.elements.consent.disabled=true;
      form.dataset.expired='true';
      const preview=form.querySelector('#lineage-json'),digest=form.querySelector('#lineage-digest');
      if(preview)preview.textContent='';
      if(digest)digest.textContent='';
    }
    $('#dialog-error').textContent=message(e)+(form.dataset.expired?
      t(' 已取消本次授权。关闭窗口并刷新后重新选择声明。',' Approval cleared. Close, refresh and select claims again.'):'');
    $('#dialog-error').scrollIntoView({block:'nearest'});
  }finally{
    ui.busy=false;button.disabled=form.dataset.expired==='true';button.textContent=text;form.removeAttribute('aria-busy');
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
$('#modal').addEventListener('cancel',event=>{if(ui.busy){event.preventDefault();cancelLineage();}});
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
