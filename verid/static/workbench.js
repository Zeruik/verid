import {ui,h,t,date,short,num,item,picked,active,synthetic,labelMetric,unitLabel,conflict,title,studyName,fileIcon,
  icon,btn,tool,idAttr,badge,count,noWrite,statusLabel} from './ui.js';

export function shell(){
  const s=ui.state;
  const tabs=[['review','review',t('审查台','Review')],['files','folder',t('材料库','Sources')],
    ['graph','graph',t('证据图','Evidence graph')],['runs','activity',t('运行记录','Runs')],
    ['audit','clock',t('审计历史','History')]];
  const origins=new Set(active().map(f=>f.origin));
  const origin=origins.size===1 ? (origins.has('synthetic')?t('合成研究','Synthetic study'):t('公开许可材料','Licensed sources')) :
    (origins.size?t('多种来源','Mixed sources'):t('空白研究','Empty study'));
  const role=s.readonly?t('只读','Read-only'):t('仅本机','Local only');
  return `<a href="#main" class="skip">${t('跳至内容','Skip to content')}</a>
    <header class="top"><div class="top-inner">
      <button type="button" class="wordmark" data-action="about"><img width="37" height="37" src="/brand/mark-dark.svg" alt="">Verid</button>
      <nav aria-label="${t('主要页面','Main') }">${tabs.map(([name,ico,text])=>
        `<button data-action="tab" data-tab="${name}" ${ui.tab===name?'aria-current="page"':''}>${icon(ico,17)}${text}</button>`).join('')}</nav>
      <div class="utilities"><span class="local">${icon('lock',15)}${role}</span>
      ${btn('lang',t('EN','中'),'','icon-btn language','aria-label="'+t('Switch to English','切换到中文')+'"')}
      ${tool('theme',t('切换主题','Change theme'),ui.theme==='light'?'moon':'sun')}
      ${tool('about',t('使用说明与关于','Help and about'),'help')}</div>
    </div></header>
    <main id="main" tabindex="-1"><div class="headline">
      <div class="project"><div class="eyebrow"><span class="sigil"></span>${origin}<span class="sep">/</span>
        ${t('项目','Project')} ${String(s.study.id).padStart(3,'0')}</div>
        <h1><button type="button" data-action="studies" title="${t('切换项目','Switch study')}">${studyName(s.study)}${icon('down',21)}</button></h1></div>
      <div class="actions">
        ${s.readonly?'':btn('import',t('导入材料','Import'),'upload','outline')}
        ${btn('export',t('导出证据包','Export'),'download','outline')}
        ${s.readonly?'':btn('run',t('复算数据','Recompute'),'run','primary',synthetic().length?'':'disabled')}
      </div></div>
      <div id="content"></div>
      <footer class="foot"><span>Verid ${h(s.version)} · TechABJ</span><span>${t('本地存储','On this device')} · ${t('修订','Revision')} ${s.revision}
        ${tool('reload',t('刷新项目','Refresh study'),'refresh')}</span></footer>
    </main>`;
}

function claimRow(c){
  const file=item(ui.state.files,c.source_id);
  return `<button class="claim-row ${c.id===ui.claim?'selected':''}" data-action="pick" data-id="${c.id}" aria-pressed="${c.id===ui.claim}">
      <span class="doc-tile ${file.kind}">${icon(fileIcon(file),20)}</span>
      <span class="claim-name"><strong>${title(c)}</strong>
      <small>${h(c.source_name)} · ${h(c.locator)}${c.review!=='open'?' · '+statusLabel(c.review):''}</small></span>
      <span class="claim-check">${badge(c.status)}<small>${h(c.value)} ${icon('arrow',13)} ${num(c.observed)}</small></span>
    </button>`;
}

function gaps(){
  const s=ui.state, missing=count(s.requirements,'missing');
  return `<section class="panel dependencies"><div class="panel-heading"><h2>${t('材料核验','Source checks')}</h2>
    ${tool('require',t('登记所需材料','Add required source'),'plus',!active().length?'disabled':noWrite())}</div>
    ${!s.requirements.length&&!s.mirrors.length?`<p class="muted pad">${t('未登记材料依赖。','No required sources registered.')}</p>`:''}
    ${s.requirements.map(r=>`<button class="item-line" data-action="requirement" data-id="${r.id}">
      ${icon(r.file?'link':'alert',19)}<span><strong>${h(r.name)}</strong>
      <small>${h(item(s.files,r.source_id)?.name)} · ${t('原始记录','Original record')}</small></span>${badge(r.status)}</button>`).join('')}
    ${s.mirrors.map(m=>`<button class="item-line" data-action="diff" data-left="${m.left_id}" data-right="${m.right_id}">
      ${icon('compare',19)}<span><strong>${t('表格逐格比对','Cell comparison')}</strong>
      <small>${h(m.left)} ↔ ${h(m.right)}</small></span>${badge(m.status)}</button>`).join('')}
    ${missing?`<div class="caution">${icon('alert',15)}${t('仍有原件缺失，不能完成证据核验。','Missing originals keep this review open.')}</div>`:''}</section>`;
}

export function review(){
  const s=ui.state;
  const filters=[['all',t('全部','All'),s.claims.length],['conflict',t('冲突','Conflicts'),s.claims.filter(conflict).length],
    ['match',t('相符','Matches'),count(s.claims,'match')],['open',t('待复核','Open'),s.claims.filter(c=>c.review==='open').length]];
  const list=s.claims.filter(c=>ui.filter==='all'||(ui.filter==='open'?c.review==='open':ui.filter==='conflict'?conflict(c):c.status===ui.filter));
  if(!list.some(c=>c.id===ui.claim))ui.claim=list[0]?.id??null;
  const c=item(s.claims,ui.claim);
  const records=s.statistics?.length?`<section class="panel">
    <div class="panel-heading"><h2>${t('列统计声明','Column assertions')} · ${s.statistics.length}</h2></div>
    <div class="node-list">${s.statistics.slice().reverse().map(x=>{
      const {projection:p,result:r,claim:c}=x.packet;
      const name=r.variance===undefined?t('均值','Mean'):r.divisor===r.n?t('总体方差','Population variance'):t('样本方差','Sample variance');
      return `<button class="node-item" data-action="node" data-id="z${x.id}">
        ${icon('graph')}<span><small>Z${x.id} · F${x.file} v${p.scope.version} · ${name}</small>
        <strong>${h(c.stated)} → ${h(r.variance??r.mean)}</strong></span>${badge(x.status)}</button>`;
    }).join('')}</div></section>`:'';
  const queue=`<div class="queue">${s.claims.length?records:''}<section class="panel">
    <div class="panel-heading"><h2>${t('声明清单','Claims')}</h2>
      ${btn('claim',t('新增声明','New claim'),'plus','quiet compact',active().length?noWrite():'disabled')}</div>
    <div class="filters" role="group" aria-label="${t('筛选声明','Filter claims')}">
    ${filters.map(([key,text,n])=>`<button data-action="filter" data-filter="${key}" aria-pressed="${key===ui.filter}">${text} <span>${n}</span></button>`).join('')}</div>
    <div class="claims">${list.length?list.map(claimRow).join(''):`<p class="muted pad">${t('此筛选条件下没有声明。','No claims in this filter.')}</p>`}</div>
  </section>${gaps()}</div>`;
  let content='';
  if(c)content=inspector(c);
  else if(records&&!s.claims.length)content=records;
  else if(!s.claims.length)content=`<section class="panel empty">${icon('stack',40)}<h2>${t('开始一项审查','Start a review')}</h2>
      <p>${t('导入获许可的原件，选择一个来源和待核验的数字，再指定用于复算的表格。','Import permitted originals, cite a number and choose a table to check it against.')}</p>
      <div class="actions">${btn('demo',t('一键导入合成案例','Load synthetic study'),'folder','outline',noWrite())}${active().length?btn('claim',t('新增声明','New claim'),'plus','primary',noWrite()):btn('import',t('导入材料','Import sources'),'upload','primary',noWrite())}</div></section>`;
  else content=`<section class="panel empty">${icon('review',40)}<h2>${t('没有符合条件的声明','No claims here')}</h2>
    ${btn('filter',t('查看全部','Show all'),'refresh','outline','data-filter="all"')}</section>`;
  return `<div class="review-grid">${queue}<div id="inspector">${content}</div></div>`;
}

function inspector(c){
  const s=ui.state, file=item(s.files,c.source_id), data=item(s.files,c.data_id), run=item(s.runs,c.run_id);
  const revised=c.history.length>1;
  const recent=item(c.notes,c.current_note)||c.notes.at(-1);
  const figure=file.kind==='png';
  const delta=Number(c.observed)-Number(c.value);
  const checked=Boolean(run)&&c.observed!==null;
  const identity=s.consistency.find(x=>x.claim_ids.includes(c.id));
  return `<article class="panel inspector" aria-labelledby="chosen">
    <div class="section-head"><div>
    <div class="eyebrow">C${String(c.id).padStart(2,'0')} &nbsp; / &nbsp; ${figure?t('图表标注','Figure label'):t('来源声明','Source claim')}
    ${revised?' · '+t('已修订','Revised'):''}</div>
    <h2 id="chosen">${title(c)} ${badge(c.status)}</h2></div>
    ${tool('trace',t('追溯证据','Trace evidence'),'graph',idAttr(c.id))}</div>
    <p class="evidence-basis"><strong>${c.run_id?
      (checked?t('已复算','Recomputed'):t('已运行，量纲待核','Run recorded, units unresolved')):
      c.review==='reviewed'?t('仅人审，尚未复算','Human review only, no current run'):
      t('尚未证明','Not established')}</strong> · ${badge(c.review)}
      ${c.run_id?' · R'+c.run_id:''}</p>
    <section class="citation">
      <div class="source-line">${icon(fileIcon(file),16)}
      ${btn('source',h(file.name)+' · '+h(c.locator),'','text',idAttr(file.id))} ${icon('external',14)}
      <small>${c.method==='fixture'?t('样例标注','Fixture annotation'):t('人工标注','Manual annotation')}</small></div>
      <div id="citation-text" class="cite-text">${figure?t('图中数值由标注提供。点击查看原图。','The number comes from an annotation. Inspect the original image.'):t('正在读取原件…','Reading the source…')}</div>
    </section>
    <div class="measurements">
      <div><span>${revised?t('修订值','Revised'):t('声明值','Claimed')}</span><strong>${h(c.value)}</strong>${revised?`<small>${t('原值','Original')} ${h(c.original)}</small>`:''}</div>
      <span class="to">${icon('arrow',24)}</span>
      <div><span>${t('复算值','Computed')}</span><strong class="${checked&&c.matches===false?'ink-red':'ink-main'}">${num(c.observed)}</strong></div>
      <div class="delta"><span>${t('复算值 − 声明值','Computed − claimed')}</span><strong>${checked?(delta>0?'+':'')+num(delta):'—'}</strong></div>
    </div>
    <div class="metric-caption"><span>${labelMetric(c.metric)} · ${unitLabel(c.unit)}${c.metric==='difference'?t(' · 处理组 − 对照组',' · treatment − control'):''}</span>
    <span>${t('容差','Tolerance')} ±${h(c.tolerance)}</span></div>
    ${c.unit_status==='incompatible'||c.unit_status==='unknown'?`<p class="warning">${t('单位不可比较，未作数值判断。','Units cannot be compared. No numerical verdict.')} ${unitLabel(c.data_unit)} → ${unitLabel(c.unit)}</p>`:''}
    ${c.unit_status==='converted'?`<p class="conversion">${t('精确换算','Exact conversion')} · ${unitLabel(c.data_unit)} → ${unitLabel(c.unit)} · ${h(c.observed_exact)}</p>`:''}
    ${c.original_matches===false&&revised?`<p class="warning">${t('修订不改变原件，最初的标注与本次复算仍有冲突。','The original annotation still conflicts. Originals are unchanged.')}</p>`:''}
    ${!c.source_current?`<p class="warning">${t('引用的是历史版本。请核对新原件后重新指定引用。','The cited version is historical. Inspect and relink the source.')}</p>`:''}
    <section class="observations"><div class="source-line">${icon('table',17)}
      ${data?btn('source',h(data.name)+' · v'+data.version,'','text',idAttr(data.id)):h(c.dataset)}
      <small>${data?unitLabel(data.unit)+' · '+data.rows+' '+t('条记录','records'):t('缺失','Missing')}</small></div>
      <div id="distribution" class="plot${data?' awaiting-table':''}"></div>
      ${run?sensitivity(run):`<div class="pending"><span>${icon('lock',16)}${!c.source_current?t('请先核对引用版本。','Review the cited version first.'):c.status==='stale'?t('数据或代码已变，需要重新授权计算。','Data or code changed. Approve a new run.'):t('未复算。授权后才会生成结果。','Unchecked. Approve a run to compute results.')}</span>
      ${c.source_current&&data?.origin==='synthetic'?btn('run',t('授权复算','Review run'),'run','quiet compact',idAttr(data.id)+noWrite()):''}</div>`}
    </section>
    ${identity?`<details class="identity"><summary>${t('同一来源的统计关系','Within-source identity')} ${badge(identity.status)}</summary>
      <p>${t('处理组均值 − 对照组均值','Treatment mean − control mean')} = ${num(identity.expected)} · ${t('声明差值','Reported difference')} ${num(identity.difference)} · ${unitLabel(identity.unit)}</p>
      <p class="muted">${t('这里只核对同一来源的三条声明。即使算式成立，也可能与原始数据冲突。','This check uses three assertions from the same source. A coherent report can still conflict with the observations.')}</p>
      ${identity.claim_ids.map(i=>btn('openclaim','C'+i,'link','text',idAttr(i))).join(' ')}
      </details>`:''}
    <div class="inspector-actions">
      ${btn('history',t('记录','Notes')+' ('+(c.notes.length+c.history.length-1)+')','clock','quiet compact',idAttr(c.id))}
      <div class="actions">${btn('note',t('批注复核','Review'),'note','outline',idAttr(c.id)+noWrite())}
      ${btn('revise',t('修订声明','Revise claim'),'edit','primary',idAttr(c.id)+noWrite())}</div>
    </div>
    ${c.notes.length?`<p class="latest-note">${badge(c.review)} ${h(recent.reason)}${!recent.current?' · '+t('历史意见','Previous review'):''}</p>`:''}
  </article>`;
}

function sensitivity(run){
  const s=run.result.sensitivity,loo=s.leave_one_out;
  return `<div class="sensitivity"><div><strong>${t('逐一剔除后的差值','Leave-one-out range')}</strong>
     <span>${num(loo.min)} – ${num(loo.max)}</span></div>
     ${btn('showrun','R'+run.id+' · '+t('分析与反证','Inspect run'),'code','text',idAttr(run.id))}</div>
     ${s.counterevidence.length?`<p class="warning">${t('发现需复核的敏感性信号','Sensitivity flags to inspect')} · ${h(s.counterevidence.join(' / '))}</p>`:''}`;
}

export function citation(c,parsed){
  const file=item(ui.state.files,c.source_id);
  if(file.kind==='png')return;
  const lines=parsed.text.split('\n');
  const p=c.locator.match(/^¶\s*(\d+)$/u);
  const text=p ? (lines[Number(p[1])-1]||parsed.text) : parsed.text;
  const where=document.getElementById('citation-text');
  if(!where)return;
  const snippet=text.slice(0,220);
  where.textContent=snippet+(text.length>220?'…':'');
  if(c.history[0].method!=='fixture'||c.source_id!==c.history[0].source_id||c.locator!==c.history[0].locator||!p)return;
  const hit=[...snippet.matchAll(/[+-]?\d+(?:\.\d+)?/g)].find(m=>m[0]===c.original);
  if(!hit)return;
  const mark=document.createElement('mark');
  mark.textContent=hit[0];
  where.replaceChildren(snippet.slice(0,hit.index),mark,snippet.slice(hit.index+hit[0].length));
}

export function distribution(table,run){
  if(!table || table.header?.join(',')!=='sample_id,group,value,batch')return '';
  if(table.total>table.rows.length)return `<p class="muted">${t('完整数据超出点图预览限制，复算使用全部记录。','Too many records for a dot plot. The run uses the full table.')}</p>`;
  if(!table.rows.length || table.rows.some(r=>!['control','treatment'].includes(r[1])||!Number.isFinite(Number(r[2]))))return '';
  const values=table.rows.map(r=>Number(r[2]));
  const min=Math.min(...values),max=Math.max(...values),span=max-min||1;
  const left=100,right=528,x=v=>left+(v-min)/span*(right-left);
  const ticks=Array.from({length:5},(_,i)=>min+span*i/4);
  const rows=[['control',t('对照组','Control'),'#57518b'],['treatment',t('处理组','Treatment'),'#bc7b2c']];
  return `<svg viewBox="0 0 604 152" class="dotplot" role="img" aria-label="${t('按组显示的全部原始测量值，菱形为复算均值','Individual measurements by group. Diamonds show recomputed means.')}">
    ${ticks.map(v=>`<line x1="${x(v)}" x2="${x(v)}" y1="10" y2="115" class="gridline"/><text x="${x(v)}" y="139" text-anchor="middle">${num(v)}</text>`).join('')}
    ${rows.map(([name,text,color],i)=>{
      const y=32+i*56,measurements=table.rows.filter(r=>r[1]===name);
      const indices=new Map();
      return `<text x="0" y="${y+5}" class="label">${text}</text>
        <line x1="${left-10}" x2="${right+10}" y1="${y}" y2="${y}" class="axis"/>
        ${measurements.map(r=>{
          const v=Number(r[2]),n=indices.get(v)||0;
          indices.set(v,n+1);
          const total=measurements.filter(k=>Number(k[2])===v).length;
          const dy=(n-(total-1)/2)*Math.min(14,36/Math.max(1,total-1));
          return `<circle cx="${x(v)}" cy="${y+dy}" r="5.6" fill="${color}" class="observation"><title>${h(r[0])} · ${h(r[2])}</title></circle>`;
        }).join('')}
        ${run?`<path d="M${x(run.result.metrics[name+'_mean'])} ${y-6}l6 6-6 6-6-6Z" class="mean"/><text text-anchor="end" x="602" y="${y+5}" class="mean-text">${num(run.result.metrics[name+'_mean'])}</text>`:''}`;
    }).join('')}</svg>
    <div class="legend"><span>● ${t('原始测量值','Observation')}</span>${run?`<span>◆ ${t('复算均值','Mean')}</span>`:''}</div>`;
}
