import {eventLabels,ui,h,t,date,short,size,num,item,picked,active,labelMetric,unitLabel,title,fileIcon,icon,btn,tool,
  idAttr,badge,noWrite,statusLabel,errorMessage} from './ui.js';

export function files(){
  const s=ui.state;
  const selected=item(s.files,ui.file)||active()[0];
  ui.file=selected?.id;
  const list=[...s.files].sort((a,b)=>a.name.localeCompare(b.name)||b.version-a.version);
  const count=active().filter(f=>f.table_sha256).length;
  const heading=`<div class="panel-heading"><h2>${t('原始材料','Originals')} <small>${s.files.length}</small></h2>
    ${btn('mirror',t('关联副本','Link tables'),'compare','quiet compact',count>=2?noWrite():'disabled')}</div>`;
  if(!selected)return `<div class="panel empty">${icon('folder',46)}<h2>${t('尚无材料','No sources yet')}</h2>
    <p>CSV · XLSX · PNG · PDF · DOCX</p>${btn('import',t('导入获许可的材料','Import permitted sources'),'upload','primary',noWrite())}</div>`;
  const others=s.files.filter(f=>f.id!==selected.id&&f.name.toLowerCase()===selected.name.toLowerCase());
  const prev=others.find(f=>f.active)||others.at(-1);
  return `<div class="split"><aside class="panel side">${heading}
    ${list.map(f=>`<button class="pick-file ${f.id===ui.file?'selected':''}" data-action="source" data-id="${f.id}" aria-pressed="${f.id===ui.file}">
      <span class="doc-tile ${f.kind}">${icon(fileIcon(f),20)}</span><span><strong>${h(f.name)}</strong>
      <small>v${f.version} · ${size(f.size)} · ${f.active?t('当前版本','Current'):t('历史版本','Historical')}</small></span>${icon('right',16)}</button>`).join('')}</aside>
    <section class="panel detail"><div class="section-head"><div><div class="eyebrow">F${selected.id} · ${h(selected.kind.toUpperCase())} · v${selected.version}</div>
      <h2>${h(selected.name)} ${badge(selected.origin)}</h2></div>
      ${tool('download',t('另存原件','Save original'),'download',idAttr(selected.id))}</div>
      <p class="subtle">${selected.table_sha256?unitLabel(selected.unit)+' · ':''}${h(selected.source)} · ${selected.origin==='synthetic'?t('声明为合成材料','Declared synthetic'):h(selected.license)+' · '+t('许可由导入者声明，真实性未独立核实','License declared, authenticity unverified')}</p>
      <div class="hash">SHA-256 <code>${h(selected.objects.original)}</code></div>
      <div class="actions wrap">
      ${prev?btn('diff',t('比较版本','Compare versions'),'compare','outline compact','data-left="'+prev.id+'" data-right="'+selected.id+'"'):''}
      ${!selected.active?btn('select',t('恢复为当前版本','Make current'),'undo','outline compact',idAttr(selected.id)+noWrite()):''}
      ${selected.active?btn('claim',t('引用此版本','Cite version'),'link','outline compact',idAttr(selected.id)+noWrite()):''}
      ${selected.active&&selected.table_sha256&&selected.origin==='synthetic'?btn('column',t('核对均值或方差','Check mean or variance'),'','outline compact',idAttr(selected.id)):''}
      ${selected.active&&selected.table_sha256&&selected.origin==='synthetic'?btn('run',t('复算此表','Run table'),'run','primary compact',idAttr(selected.id)+noWrite()):''}
      </div><div id="preview" class="preview" aria-live="polite">${t('读取预览…','Loading preview…')}</div>
      <details><summary>${t('解析信息与关联','Metadata and references')}</summary>
        <dl class="facts">${Object.entries(selected.metadata).map(([k,v])=>`<dt>${h(k)}</dt><dd>${h(v)}</dd>`).join('')}
          <dt>${t('解析器','Parser')}</dt><dd><code>${h(selected.parser_sha256)}</code></dd>
          ${selected.table_sha256?`<dt>${t('表格摘要','Table digest')}</dt><dd><code>${h(selected.table_sha256)}</code></dd>`:''}</dl>
        ${(s.statistics||[]).filter(x=>x.file===selected.id).map(x=>btn('node','Z'+x.id+' · '+statusLabel(x.status),'link','text','data-id="z'+x.id+'"')).join(' ')}
        ${s.claims.filter(c=>c.source_id===selected.id||c.data_id===selected.id).map(c=>btn('openclaim','C'+c.id+' · '+title(c),'link','text',idAttr(c.id))).join(' ')}
      </details></section></div>`;
}

export function previewContent(p,url){
  let body='';
  if(p.header){
    body=`<div class="table-wrap"><table><thead><tr><th>#</th>${p.header.map(v=>`<th>${h(v)}</th>`).join('')}</tr></thead>
      <tbody>${p.rows.map((row,i)=>`<tr ${ui.row===p.offset+i+2?'class="highlight"':''}><th>${p.offset+i+2}</th>
      ${row.map(v=>`<td>${h(v)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>
      <div class="page-buttons">${tool('previous',t('上一页','Previous page'),'left',p.offset?'':'disabled')}
      <span>${p.total?p.offset+1:0} – ${p.offset+p.rows.length} / ${p.total} ${t('条记录，表头为第 1 行','records, header in row 1')}</span>
      ${tool('next',t('下一页','Next page'),'right',p.offset+p.rows.length<p.total?'':'disabled')}</div>`;
  }else if(url){
    body=`<img src="${h(url)}" class="original" alt="${h(p.file.name)}"><p class="muted">${t('仅显示通过校验的原图。图中数值需人工核对。','Validated image preview. Inspect labels manually.')}</p>`;
  }else{
    body=`<div class="document">${p.text.split('\n').map((line,i)=>`<p><small>¶ ${i+1}</small>${h(line)}</p>`).join('')}</div>
      <p class="muted">${t('受限纯文本预览，可能省略格式、图形或部分内容。','Restricted text preview. Layout, images or some content may be missing.')}</p>`;
  }
  return body+p.warnings.map(w=>`<p class="warning">${h(w)}</p>`).join('');
}

const relations={
  conflicts_with:['声明矛盾','conflicts with'],
  checks:['交叉核对','checks'],incomparable:['无法比较','incomparable'],used:['使用原件','used'],intended_input:['待核对','intended input'],previously_required:['历史依赖','previously required'],executed:['执行代码','executed'],ran_in:['运行环境','ran in'],
  generated_by:['生成自','generated by'],derived_from:['派生自','derived from'],
  cites:['引用','cites'],tested_against:['核对数据','tested against'],requires:['需要','requires'],
  agrees_with:['数值相符','agrees with'],contradicted_by:['与其冲突','contradicted by'],
  reviews:['复核','reviews'],located:['找到材料','located'],same_table:['内容相同','same table'],
  different_table:['内容不同','different tables']
};
const kinds={projection:['有序列','Ordered column'],calculation:['统计运算','Calculation'],assertion:['统计声明','Statistical claim'],
  statistic:['统计关系','Identity'],file:['原件','File'],run:['运行','Run'],code:['代码','Code'],environment:['环境','Environment'],
  result:['输出','Result'],chart:['输出图','Chart'],claim:['声明','Claim'],review:['复核','Review'],
  requirement:['依赖','Requirement'],gap:['缺口','Gap']};
const icons={projection:'table',calculation:'compare',assertion:'review',statistic:'compare',claim:'review',file:'file',run:'run',environment:'lock',code:'code',result:'table',chart:'image',
  review:'note',gap:'alert',requirement:'link'};
function nodeName(n){
  return n.kind==='claim'?title(item(ui.state.claims,n.id.slice(1))):h(n.title);
}
function nodeButton(n){
  return `<button class="node-item ${n.id===ui.node?'selected':''}" data-action="node" data-id="${h(n.id)}">
    ${icon(icons[n.kind])}<span><small>${h(n.id.toUpperCase())} · ${t(...kinds[n.kind])}</small><strong>${nodeName(n)}</strong></span>
    ${n.status?badge(n.status):''}</button>`;
}
// Responses replace the entire graph. Never carry an index into a new snapshot.
const indexes=new WeakMap();
export function evidenceIndex(g){
  if(indexes.has(g))return indexes.get(g);
  const nodes=new Map(),edges=new Map();
  for(const n of g.nodes){nodes.set(n.id,n);edges.set(n.id,[]);}
  for(const link of g.links){
    edges.get(link.source).push(link);
    if(link.target!==link.source)edges.get(link.target).push(link);
  }
  const index={nodes,edges};
  indexes.set(g,index);
  return index;
}
function statDetail(stat,nodes,traceButton){
  const {projection:p,result:r,claim:c}=stat.packet;
  const f=item(ui.state.files,stat.file),id=stat.id;
  const unit=r.variance===undefined||p.scope.unit==='1'?p.scope.unit:
    p.scope.unit==='%'?t('百分点²','percentage points²'):p.scope.unit+'²';
  const unavailable=stat.status==='missing'||stat.status==='source_changed';
  const current=item(ui.state.files,stat.current_file);
  return `<div class="trace-guide" id="recorded-stat">
    <div class="tracer">${['f'+stat.file,'x'+id,'y'+id,'z'+id].map(k=>traceButton(nodes.get(k))).join('')}</div>
    <h3>Z${id} · ${h(c.stated)} → ${h(r.variance??r.mean)} ${h(unit)} ${badge(stat.status)}</h3>
    <p>${h(f.name)} · v${f.version} · ${t('列','Column')} ${p.scope.column} · ${t('行','Rows')} ${p.scope.first_row}–${p.scope.last_row} · ${h(p.scope.unit)}</p>
    <p>${h(r.recipe)} · n = ${p.values.length}
    ${r.variance===undefined?'':`<br>${t('均值','Mean')} ${h(r.center)} · ${t('离均差平方和 ÷ 分母','Squared deviations ÷ divisor')} (${h(r.sum_squares)}) ÷ ${r.divisor}`}</p>
    ${current.id!==f.id?`<p class="warning">${stat.status==='missing'?t('当前版本缺少所需行或列。','Required rows or column missing.'):''}
      ${t('当前版本','Current version')} v${current.version} · ${t('仅按原记录版本复算，未改绑。','Recompute only the recorded version. No rebinding.')}</p>`:''}
    <details><summary>${t('记录的原始行与列值','Recorded rows and values')}</summary>
      <pre>${h(p.values.map((v,i)=>(i+p.scope.first_row)+' · '+v).join('\n'))}</pre></details>
    <p class="muted">${t('重读锁定版本的本地原件。复算不证明来源、单位或结论真实。','Reread the pinned local original. Recalculation cannot prove provenance, units or conclusions.')}</p>
    ${ui.state.statistics.some(x=>x.current_file!==stat.current_file)?btn('reconcile',t('跨来源逐行核对','Check rows across sources'),'','outline',idAttr(id)):''}
    ${stat.alternatives?.length?btn('impact',t('换版影响试算','Source change impact'),'','outline',idAttr(id)):''}
    ${stat.enabled&&!unavailable?btn('lineage',t('依赖清单 · 2 或 3 项','Dependency manifest · 2 or 3'),'','outline',idAttr(id)):''}
    ${btn('recheck-stat',t('核对原件并复算','Recompute from original'),'run','outline',idAttr(id))}
    ${btn('toggle-stat',stat.enabled?t('撤销声明','Withdraw'):t('恢复声明','Restore'),'undo','outline',idAttr(id)+noWrite())}
    ${unavailable||!stat.enabled?`<small>${t('仅当前有效声明可单独导出。','Only active, current statements can be downloaded separately.')}</small>`:''}
  </div>`;
}
export function graph(){
  const s=ui.state,g=s.graph,{nodes,edges}=evidenceIndex(g);
  if(!nodes.size)return `<section class="panel empty"><h2>${t('尚无证据关系','No evidence relationships yet')}</h2>${btn('import',t('导入材料','Import'),'upload','primary',noWrite())}</section>`;
  const focus=nodes.get(ui.node)||nodes.get('c'+picked()?.id)||g.nodes[0];
  ui.node=focus.id;
  const id=Number(focus.id.slice(1)),near=edges.get(focus.id);
  const action=focus.kind==='claim'?'openclaim':focus.kind==='file'?'source':
    ['run','code','result','chart','environment'].includes(focus.kind)?'showrun':focus.kind==='requirement'?'requirement':'';
  const stat=['projection','calculation','assertion'].includes(focus.kind)?item(s.statistics,id):null;
  const trace=focus.kind==='claim'?item(s.claims,id):null;
  const sequence=trace&&trace.run_id ? ['f'+trace.data_id,'a'+trace.run_id,'e'+trace.run_id,'r'+trace.run_id,'o'+trace.run_id,'p'+trace.run_id,focus.id] : [];
  const traceNodes=sequence.map(k=>nodes.get(k));
  const traceButton=n=>`<button data-action="node" data-id="${h(n.id)}" title="${nodeName(n)}">${icon(icons[n.kind],24)}<small>${n.id.toUpperCase()} · ${t(...kinds[n.kind])}</small><strong>${nodeName(n)}</strong></button>`;
  return `<div class="split"><aside class="panel side"><div class="panel-heading"><h2>${t('证据节点','Nodes')} <small>${nodes.size}</small></h2>
    <small>${g.links.length} ${t('条关系','links')}</small></div>
    <div class="node-list">${g.nodes.map(n=>nodeButton(n)).join('')}</div></aside>
    <section class="panel detail"><div class="section-head"><div><div class="eyebrow">${h(focus.id.toUpperCase())} · ${t(...kinds[focus.kind])}</div>
      <h2>${nodeName(focus)} ${focus.status?badge(focus.status):''}</h2></div>
      ${action?btn(action,t('查看','Inspect'),'external','outline compact',idAttr(id)):''}</div>
      ${focus.sha256?`<div class="hash">SHA-256 <code>${h(focus.sha256)}</code></div>`:''}
      ${stat?statDetail(stat,nodes,traceButton):''}
      ${sequence.length?`<div class="trace-guide">
        <p>${t('本次复算使用的原件、脚本、环境和运行记录','Input, script, environment and run')}</p>
        <div class="tracer">${traceNodes.slice(0,4).map(traceButton).join('')}</div>
        <p>${t('结果生成图表，声明按结果核对。原文声明并非由该图生成。','The result feeds the chart and checks the claim. The chart did not generate the original claim.')}</p>
        <div class="tracer">${traceNodes.slice(4).map(traceButton).join('')}</div>
        <p>${h(trace.source_name)} · ${h(trace.locator)} · ${t('声明','Claim')} ${h(trace.value)} · ${t('复算','Computed')} ${num(trace.observed)} ${badge(trace.status)}</p>
        ${s.study.demo&&trace.method==='fixture'&&trace.revision===trace.id?btn('slice',t('导出此合成声明及依赖','Export this synthetic claim and dependencies'),'','outline',idAttr(id)):''}
      </div>`:''}
      <h3>${t('直接证据关系','Direct relationships')}</h3>
      <p class="muted">${t('箭头从关系的主体指向对象。点击任一节点继续追溯。','Arrows run from subject to object. Follow either node to continue.')}</p>
      <div class="relations">${near.map(e=>`<div class="edge">${nodeButton(nodes.get(e.source))}
        <span class="edge-label">${t(...relations[e.rel])}${icon('arrow',24)}</span>${nodeButton(nodes.get(e.target))}</div>`).join('')||`<p>${t('此节点还没有关联。','This node has no links yet.')}</p>`}</div>
      ${trace?`<div class="caution">${icon('link',16)}${t('数值相符只表示本次比较通过，不能证明原始材料真实。','Numerical agreement does not establish authenticity.')}</div>`:''}
    </section></div>`;
}

export function runs(){
  const s=ui.state;
  const selected=item(s.runs,ui.run)||s.runs.at(-1);
  const failed=s.failures.slice().reverse().map(r=>`<div class="warning">R${r.id} · ${h(r.name)}<br>${h(errorMessage(r.error))} ${r.row?' · '+t('行','row')+' '+r.row:''}</div>`).join('');
  if(!selected)return `<div class="panel empty">${icon('activity',45)}<h2>${t('暂无成功运行','No completed runs')}</h2>
    <p>${t('查看预览无需计算。运行前需要逐次授权。','Previewing files does not start analysis. Each run requires approval.')}</p>
    ${btn('run',t('选择数据','Choose data'),'run','primary',synthetic().length?noWrite():'disabled')}${failed}</div>`;
  ui.run=selected.id;
  const r=selected,res=r.result,m=res.metrics,sens=res.sensitivity,loo=sens.leave_one_out;
  return `<div class="split"><aside class="panel side"><div class="panel-heading"><h2>${t('运行记录','Runs')} <small>${s.runs.length}</small></h2></div>
    ${s.runs.slice().reverse().map(k=>`<button class="pick-file ${k.id===r.id?'selected':''}" data-action="showrun" data-id="${k.id}">
      ${icon('activity')}<span><strong>R${k.id} · ${h(k.name)}</strong><small>${date(k.ended)} · ${k.latest?t('当前','Current'):t('历史','Historical')}</small></span></button>`).join('')}
    ${failed}</aside>
    <section class="panel detail"><div class="section-head"><div><div class="eyebrow">R${r.id} · ${t('合成数据','Synthetic input')}</div>
    <h2>${t('双组均值比较','Two-group contrast')}</h2></div>
    ${btn('chart',t('导出图表','Save chart'),'download','outline compact',idAttr(r.id))}</div>
    <div class="subtle">${btn('source','F'+r.file+' · '+h(r.name),'table','text',idAttr(r.file))} · ${date(r.ended)}</div>
    ${!r.latest?`<p class="warning">${t('历史运行，当前数据或代码可能不同。','Historical run. Data or code may have changed.')}</p>`:''}
    <img id="chart" class="chart" alt="${t('复算得到的组均值','Recomputed group means')}">
    <p>${unitLabel(item(s.files,r.file).unit)} · ${t('精确差值','Exact difference')} <strong>${h(res.exact.difference)}</strong> · n = ${m.control_n} + ${m.treatment_n} · ${t('独立算术校验通过','Independent arithmetic check passed')}</p>
    <h3>${t('反证与稳健性','Counterevidence and sensitivity')}</h3>
    <p>${t('每次剔除一条观测，余下记录的差值范围','Difference after omitting one observation at a time')}
      ${[["min",loo.min],["max",loo.max]].map(([k,v])=>v==null?'—':btn('source',num(v)+' ('+h(loo[k+'_id'])+')','link','text',idAttr(r.file)+' data-row="'+loo[k+'_row']+'"')).join(' – ')}
      · ${loo.eligible} ${t('次有效','eligible')} · ${loo.excluded} ${t('次不可算','excluded')}</p>
    <div class="table-wrap"><table><thead><tr><th>${t('批次','Batch')}</th><th>${t('对照组 n','Control n')}</th><th>${t('处理组 n','Treatment n')}</th><th>${t('均值差','Difference')}</th></tr></thead>
    <tbody>${sens.batches.map(b=>`<tr><td>${h(b.batch)}</td><td>${b.control_n}</td><td>${b.treatment_n}</td><td>${h(b.difference_exact??'—')}</td></tr>`).join('')}</tbody></table></div>
    <p>${t('按批次等权的差值','Equal-weight batch difference')} · ${num(sens.balanced_difference)}</p>
    ${sens.counterevidence.length?`<p class="warning">${h(sens.counterevidence.join(' · '))}</p>`:
      `<p class="muted">${t('本配方未检出方向逆转。敏感性检查不等于置信区间或因果检验。','No reversal flagged by this recipe. This is not a confidence interval or a causal test.')}</p>`}
    <details open><summary>${t('代码、环境与摘要','Code, environment and digests')}</summary><dl class="facts">
    <dt>${t('开始','Start')}</dt><dd>${h(r.started)}</dd><dt>${t('结束','End')}</dt><dd>${h(r.ended)}</dd>
    ${Object.entries(res.environment).map(([k,v])=>`<dt>${h(k)}</dt><dd>${h(v)}</dd>`).join('')}
    ${Object.entries({original:r.raw_sha256,table:res.input_sha256,code:res.code_sha256,output:res.output_sha256,chart:r.objects.chart,...Object.fromEntries(Object.entries(r.objects).filter(([k])=>k.startsWith('source/')))}).map(([k,v])=>`<dt>${h(k)}</dt><dd><code>${h(v)}</code></dd>`).join('')}</dl></details>
    </section></div>`;
}

export function audit(){
  const s=ui.state,start=ui.auditOffset;
  const entries=s.audit.slice(Math.max(0,s.audit.length-start-60),s.audit.length-start).reverse();
  return `<section class="panel detail"><div class="section-head"><div><div class="eyebrow">${t('仅本项目','Current study')}</div><h2>${t('审计历史','Event history')}</h2></div>
    <div class="actions">${ui.anchor?btn('incremental',t('核验新增记录','Check additions'),'','outline'):''}
    ${btn('recovery',t('全库备份与回退','Backup and rollback'),'','outline')}
    ${btn('open-lineage',t('核对依赖清单','Inspect dependency manifest'),'','outline')}
    ${btn('open-brief',t('核对精简记录','Check minimal record'),'','outline')}
    ${btn('open-tree',t('审阅修订分支','Review revision branches'),'','outline')}
    ${btn('open-link',t('核对报告关系','Inspect report link'),'','outline')}
    ${btn('open-lab',t('复验私有测量包','Verify private measurement package'),'','outline')}
    ${btn('open-impact',t('复验差异报告','Verify comparison report'),'','outline')}
    ${btn('open-column',t('复验均值或方差','Verify mean or variance'),'','outline')}
    ${btn('open-slice',t('复验合成声明','Check synthetic claim'),'','outline')}
    ${btn('receipt',t('查看核验回执','Open receipt'),'','outline')}
    ${btn('check',t('检查本地库','Check ledger'),'shield','outline')}</div></div>
    ${ui.anchor?`<p class="muted">${t('本次会话上次全库核验','Last full check in this session')} · #${ui.anchor.after} · ${short(ui.anchor.head)}</p>`:''}
    <p class="muted">${t('顺序号在本地库内连续。这里仅显示本项目事件，编号可有间隔。摘要用于发现损坏，不等同于数字签名。','Sequence numbers span the local database. This study may have gaps. Digests detect damage, and are not signatures.')}</p>
    ${s.audit.length>60?`<div class="section-head">
      ${btn('more-recent',t('较新记录','More recent'),'','text',start?'':'disabled')}
      <small>${start+1}–${start+entries.length} / ${s.audit.length}</small>
      ${btn('older',t('较早记录','Older'),'','text',start+60<s.audit.length?'':'disabled')}</div>`:''}
    <div class="audit-log">${entries.map(e=>`<details data-event="${e.id}"><summary><span class="event-no">#${e.id}</span>
    <strong>${t(...eventLabels[e.kind])}</strong><span class="event-name">${h(e.summary)}</span><small>${date(e.at)}</small></summary>
    <dl class="facts"><dt>UTC</dt><dd>${h(e.at)}</dd><dt>${t('角色','Actor')}</dt><dd>${h(e.actor)}</dd>
    <dt>SHA-256</dt><dd><code>${h(e.digest)}</code></dd><dt>${t('前一摘要','Previous')}</dt><dd><code>${h(e.prev)}</code></dd></dl>
    ${e.id!==s.revision?btn('compare-revision',t('与当前修订比较','Compare with current'),'','outline',idAttr(e.id)):''}
    </details>`).join('')}</div>
    </section>`;
}
