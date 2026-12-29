import {eventLabels,$,ui,h,t,date,short,num,item,picked,active,synthetic,labelMetric,unitLabel,title,studyName,fileIcon,icon,btn,tool,idAttr,badge,noWrite,statusLabel} from './ui.js';

export function close(){
  const modal=$('#modal');
  modal.close();
  modal.replaceChildren();
}
export function show(heading,content,op='',submit='',wide=false){
  const modal=$('#modal');
  modal.className=wide?'wide':'';
  modal.innerHTML=`<form id="dialog-form" data-op="${h(op)}">
    <div class="dialog-head"><h2 id="dialog-title">${heading}</h2>${tool('close',t('关闭','Close'),'close')}</div>
    <div class="dialog-content">${content}<p id="dialog-error" role="alert"></p></div>
    <div class="dialog-buttons">${btn('close',submit?t('取消','Cancel'):t('关闭','Close'),'','outline')}
      ${submit?`<button type="submit" class="btn primary" id="confirm">${submit}</button>`:''}</div></form>`;
  if(!modal.open)modal.showModal();
  const first=$('[autofocus]',modal);
  if(first)first.focus();
}
const option=(value,caption,current='')=>`<option value="${h(value)}" ${String(current)===String(value)?'selected':''}>${caption}</option>`;
const options=(files,id)=>files.map(f=>option(f.id,h(f.name)+' · v'+f.version,id)).join('');
const field=(key,text,v='',attrs='')=>`<label>${text}<input name="${key}" value="${h(v)}" required ${attrs}></label>`;
const units=(value='unknown')=>select('unit',t('数值单位','Measurement unit'),
  ['unknown','1','%','ms','s','mm','cm','m','g','kg','count'].map(u=>option(u,unitLabel(u),value)).join(''));
const hidden=(key,v)=>`<input type="hidden" name="${key}" value="${h(v)}">`;
const select=(key,text,values)=>`<label>${text}<select required name="${key}">${values}</select></label>`;
const agree=text=>`<label class="agree"><input type="checkbox" name="consent" required><span>${text}</span></label>`;
const reason=caption=>field('reason',caption,'','maxlength="500"');
const source=id=>select('source_id',t('引用原件','Cited version'),options(active(),id));
const locator=value=>field('locator',t('定位，如第 2 段、图 1、C2:C7','Locator, e.g. ¶ 2, Fig. 1 or C2:C7'),value,'maxlength="160"');
const decimal=(key,caption,v='')=>field(key,caption,v,'inputmode="decimal" maxlength="28" autocomplete="off"');
export function openDialog(action,id){
  const s=ui.state, c=item(s.claims,id)||picked(), f=item(s.files,id);
  if(action==='about'){
    show(t('关于 Verid','About Verid'),`
      <div class="about"><img width="52" height="52" src="/brand/icon-64.png" alt=""><span><strong>Verid ${h(s.version)}</strong><small>TechABJ · zeruik@qq.com</small></span></div>
      <p>${t('在本机核查数据、代码、图表与报告声明。示例故意保留错误和缺失的校准记录。','Review data, code, charts and claims locally. The demo deliberately includes conflicts and a missing calibration record.')}</p>
      <ol><li>${t('打开“复算数据”，确认合成表格和本次授权。','Choose Recompute, check the synthetic table and approve one run.')}</li>
      <li>${t('点击冲突项，检查原始段落、图像和测量行。','Inspect flagged claims, source paragraphs, figures and raw measurements.')}</li>
      <li>${t('修订时记录理由，再写复核意见。导出的证据包包含原件与修订历史。','Record a reason for each revision. Add your review and export originals with the complete revision history.')}</li></ol>
      <p class="subtle">${t('默认离线，无模型、遥测或云端同步。仅使用合成或有公开许可的非敏感材料。本机数据库未加密，重启请使用同一数据目录。','Offline by default. No model, telemetry or cloud sync. Use only non-sensitive synthetic or openly licensed sources. Storage is local and unencrypted. Reopen the same directory to resume.')}</p>
      <p>${t('备份与恢复命令','Backup and restore commands')}</p>
      <pre>verid backup review-backup.sqlite3
verid restore review-backup.sqlite3 --data-dir restored</pre>
      <p class="muted">${t('仅恢复可信备份至新目录。Ctrl+C 停止本地服务。','Use only trusted backups and a new directory. Ctrl+C stops the server.')}</p>
      ${btn('check-update',t('手动检查更新…','Check for updates…'),'','outline')}`);
  }else if(action==='check-update'){
    show(t('手动检查更新','Check for updates'),`<p>Verid ${h(s.version)} · ${t('稳定版渠道','Stable channel')}</p>
      <p>${t('授权后，本机将连接 GitHub 查询最新稳定版本。对方可见你的 IP 地址。不发送研究内容、文件、账户凭据或当前版本。不会自动下载或安装。','With your approval this device contacts GitHub for the latest stable release. GitHub sees your IP address. No study, files, credentials or current version are sent. No automatic download or installation.')}</p>
      <div class="hash"><code>https://api.github.com/repos/Zeruik/verid/releases/latest</code></div>
      ${agree(t('同意仅为本次检查联网。','Allow network access for this check only.'))}`,'updates',t('检查一次','Check once'));
  }else if(action==='studies'){
    show(t('切换研究','Switch study'),`<div class="study-picker">${s.studies.map(x=>btn('switch',studyName(x),x.id===s.study.id?'check':'folder','text',idAttr(x.id))).join('')}</div>
      ${s.readonly?'':`<hr><h3>${t('新建研究','New study')}</h3>
        ${field('name',t('研究名称','Name'),'','maxlength="70"')}
        <label class="agree"><input type="checkbox" name="demo"><span>${t('载入双组合成数据和含错报告','Include the synthetic two-group demo with deliberate errors')}</span></label>`}`,
      'create',s.readonly?'':t('创建研究','Create study'));
  }else if(action==='run'){
    const allowed=synthetic();
    show(t('授权一次复算','Approve one analysis'),`<div class="rule"><strong>${t('双组均值差','Two-group contrast')}</strong>
      <p>${t('处理组均值减去对照组均值，同时检查逐一剔除结果与各批次的方向。','Treatment minus control mean, with leave-one-out estimates and batch direction checks.')}</p></div>
      ${select('file',t('合成表格','Synthetic source'),options(allowed,id||c?.data_id))}
      <div id="run-meta"></div>
      <div class="hash">${t('内置代码摘要','Built-in code digest')}<code>${h(s.recipe_sha256)}</code></div>
      <p class="subtle">${t('仅在受限子进程内执行固定配方。无网络、无环境密钥、不运行附件代码。原件保持不变。','Run only the built-in recipe in a restricted child process. No network, environment secrets or attachment code. Originals remain intact.')}</p>
      <details><summary>${t('输入格式','Input format')}</summary><pre>sample_id,group,value,batch
C01,control,8,A
T01,treatment,10,A</pre></details>`,'run',t('授权并复算','Approve and run'));
    runMeta();
  }else if(action==='import'){
    show(t('导入材料','Import sources'),`<p>${t('仅限非敏感的合成材料或有明确公开许可的文件。禁止导入个人、学生或未授权资料。','Only non-sensitive synthetic or openly licensed files. No personal, student or unauthorized materials.')}</p>
      <label class="file-field">CSV · XLSX · PNG · PDF · DOCX
        <input type="file" name="uploads" multiple required accept=".csv,.xlsx,.png,.pdf,.docx">
        <small>${t('每份不超过 4 MiB，最多 8 份，合计不超过 8 MiB。','4 MiB each, up to 8 files and 8 MiB total.')}</small></label>
      <div id="import-list"></div>
      ${select('origin',t('来源类型','Source type'),option('synthetic',t('合成材料','Synthetic'))+option('public',t('公开许可材料，仅预览','Open license, preview only')))}
      ${units()}
      <small>${t('单位适用于本批次所有表格的 value 列。未知单位不会被判定为数值相符。','Applies to all value columns in this batch. Unknown units cannot produce numerical matches.')}</small>
      <div id="public-fields" hidden>${select('license',t('公开许可','License'),['CC0-1.0','CC-BY-4.0','PDDL-1.0'].map(x=>option(x,x)).join(''))}
        <label>${t('公开来源网址，不含参数','Public URL without query parameters')}<input name="source" type="url" maxlength="240" placeholder="https://example.org/data"></label></div>
      <p class="muted">${t('同名新内容会产生新版本，重复内容不重复保存。原始字节留存在本机并随包导出。','Changed contents create a version. Identical reimports are skipped. Original bytes stay local and are included in exports.')}</p>
      ${agree(t('我确认有权使用这些材料，且其中不含隐私或密钥。','I have permission to use these files and they contain no private data or secrets.'))}`,'import',t('校验并导入','Check and import'));
  }else if(action==='summary'){
    show(t('选择摘要粒度','Choose summary detail'),`
      ${s.statistics?.length?`<p>${t('未撤销的列统计计入待复核。','Non-withdrawn column assertions count as open.')}</p>`:''}
      ${select('mode',t('导出范围','What to include'),option('bands',t('合并区间（默认）','Grouped ranges (default)'),'bands')+option('exact',t('精确交叉计数（更易关联）','Exact counts (higher risk)'),'bands'))}
      <p>${t('区间模式合并人审状态，不含总数和缺失材料数。0–4 同时表示零和少量，无法判断是否有冲突。','Ranges omit reviews, totals and missing requirements. A range of 0–4 cannot distinguish zero from a few conflicts.')}</p>
      <p class="warning">${t('精确计数可能暴露唯一组合。与其他版本或已知数据比对时，两种模式都可能关联研究。','Exact counts may reveal unique combinations. Comparing versions or known data can identify a study in either mode.')}</p>
      ${agree(t('允许在本机生成预览','Generate a local preview'))}`,'summary',t('预览','Preview'));
  }else if(action==='export'){
    show(t('导出证据包','Export evidence'),`<p><strong>${studyName(s.study)}</strong></p>
      ${btn('summary',t('仅导出脱敏摘要（无原件）','Counts only · no originals'),'shield','outline')}
      ${s.statistics?.length?`<p>${s.statistics.length} ${t('条列统计，含撤销记录、数值及操作理由。','column records including withdrawn claims, values and reasons.')}</p>`:''}
      <p>${s.files.length} ${t('份原件版本','file versions')} · ${s.claims.length} ${t('条声明','claims')} · ${s.runs.length} ${t('次成功复算','completed runs')}</p>
      <p>${t('完整研究 ZIP 包含所选修订时本研究的全部原件版本、批注、代码、环境、已撤回历史和离线报告。仅限获准接收这些材料的人，下载后无法召回。','The full study ZIP includes this study’s original versions, notes, code, environment, withdrawal history and offline report through the chosen revision. Share only with authorized readers. Downloads cannot be recalled.')}</p>
      <p class="warning">${t('下载不会自动公开。分享前请检查文件内容、元数据、来源、批注和许可。','The download stays local. Check file contents, metadata, notes, sources and licenses before sharing.')}</p>
      ${agree(t('我已了解导出内容并同意包含全部原件。','I understand and agree to include all original files.'))}`,'export',t('下载 ZIP','Download ZIP'));
  }else if(action==='claim'){
    const keys=['difference','control_mean','treatment_mean','control_n','treatment_n'];
    const table=synthetic()[0]||active().find(f=>f.table_sha256);
    show(t('新增可核验声明','New checkable claim'),`${field('title',t('简短标题','Title'),'','maxlength="100" autofocus')}
      ${source(f?.id)}${locator('')}
      ${field('dataset',t('核对表格文件名，可登记缺失文件','Table filename, including a missing one'),table?.name||'','maxlength="130"')}
      ${select('metric',t('度量','Metric'),keys.map(k=>option(k,labelMetric(k))).join(''))}
      ${units()}
      <div class="fields">${decimal('value',t('声明值','Claimed value'))}${decimal('tolerance',t('绝对容差','Absolute tolerance'),'0')}</div>
      <small>${t('数值须来自实际可定位的原件。系统不自动解读图像。','Transcribe a value from a specific source. Images are not read automatically.')}</small>`,'claim',t('保存声明','Add claim'));
  }else if(action==='revise'){
    show(t('修订声明','Revise claim'),`${hidden('claim',c.id)}<p><strong>${title(c)}</strong></p>
      <div class="rule">${t('原始标注','Original')} ${h(c.original)} · ${t('当前','Current')} ${h(c.value)} · ${t('复算','Computed')} ${num(c.observed)}</div>
      ${decimal('value',t('修订值','New value'),c.value)}${source(c.source_id)}${locator(c.locator)}
      ${field('dataset',t('核对表格文件名','Table filename'),c.dataset,'maxlength="130"')}
      ${c.metric.endsWith('_n')?'':'<div class="fields">'+units(c.unit)+decimal('tolerance',t('绝对容差','Absolute tolerance'),c.tolerance)+'</div>'}
      ${reason(t('修订理由','Reason for revision'))}
      <p class="muted">${t('原件和历史版本会保留。修订不会替你改写报告。','The original document and all earlier assertions will be retained.')}</p>`,
      'revise',t('保存新版本','Save new revision'));
  }else if(action==='note'){
    show(t('批注与人工复核','Review and annotate'),`${hidden('claim',c.id)}
      <p><strong>${title(c)}</strong> ${badge(c.status)}</p>
      ${select('review',t('人工状态','Human review'),['open','contested','reviewed'].map(k=>option(k,statusLabel(k),c.review)).join(''))}
      ${reason(t('复核意见','Review note'))}
      <small>${t('人工状态不改变数值判断。引用、数据或运行变化后需复核。','Human review never changes numerical results. A new source, input or run requires fresh review.')}</small>`,'review',t('保存复核','Save review'));
  }else if(action==='history'){
    const changes=[...c.history,...c.notes].sort((a,b)=>b.id-a.id);
    show(t('声明历史','Claim history'),`<p><strong>${title(c)}</strong></p>
      ${changes.map(v=>`<div class="rule"><small>#${v.id} · ${date(v.at)}</small><p>${v.review?badge(v.review):h(v.value)+' ± '+h(v.tolerance)+' · '+unitLabel(v.unit)+' · '+h(v.locator)+' · '+h(v.dataset)}
        ${v.current===false?' · '+t('原审查范围','Earlier scope'):''}</p>${h(v.reason||t('最初标注','Original annotation'))}</div>`).join('')}
      ${c.undo_stack.length>0&&!s.readonly?btn('undo',t('撤销上次修订','Undo last revision'),'undo','outline',idAttr(c.id)):''}`);
  }else if(action==='undo'){
    show(t('撤销上次修订','Undo last revision'),`${hidden('claim',c.id)}<p>${h(c.value)} → ${h(item(c.history,c.undo_stack.at(-1)).value)}</p>
      ${reason(t('撤销理由','Reason for undo'))}<small>${t('撤销会新增一条记录，保留此前版本。','Undo appends a record and preserves earlier versions.')}</small>`,'undo',t('撤销修订','Undo revision'));
  }else if(action==='select'){
    show(t('恢复原件版本','Restore source version'),`${hidden('file',f.id)}
      <p>${h(f.name)} · v${f.version}</p>${field('reason',t('恢复理由','Reason for restoring'),'','maxlength="300"')}
      <small>${t('所有版本都会保留。仅选择该版本已有且代码一致的计算结果。','All versions are retained. Only runs for this version and the current code can be used.')}</small>`,'select',t('恢复版本','Restore version'));
  }else if(action==='require'){
    show(t('登记所需材料','Add required source'),`${source()}${field('name',t('需要的文件名','Required filename'),'','maxlength="130"')}
       ${field('reason',t('要求与定位','Requirement and locator'),'','maxlength="300"')}`,'require',t('保存依赖','Add requirement'));
  }else if(action==='requirement'){
    const r=item(s.requirements,id),doc=item(s.files,r.source_id);
    show(t('材料依赖','Required source'),`<h3>${h(r.name)} ${badge(r.status)}</h3>
      <p>${h(r.reason)}</p>${btn('source',h(doc.name)+' · v'+doc.version,'file','text',idAttr(doc.id))}
      <p class="muted">${t('文件名相符仅代表找到同名材料。仍须核对来源、内容和时间。','A matching filename indicates presence only. Inspect provenance, contents and dates.')}</p>
      ${r.file?btn('source',t('查看记录','Inspect file'),'folder','outline',idAttr(r.file)):btn('import',t('导入实际材料','Import source'),'upload','outline',noWrite())}`);
  }else if(action==='mirror'){
    const list=active().filter(f=>f.table_sha256);
    show(t('关联表格副本','Link two tables'),`${select('left',t('表格 A','Table A'),options(list,list[0].id))}
      ${select('right',t('表格 B','Table B'),options(list,list[1].id))}
      <p>${t('逐格比较解析文本，包含表头和行序。原始文件摘要分开保留。','Compare parsed text, including headers and row order. File digests remain separate.')}</p>`,
      'mirror',t('关联并比对','Link and compare'));
  }
}

export function runMeta(){
  const f=item(ui.state.files,$('select[name=file]').value);
  if(f)$('#run-meta').innerHTML=`<p class="subtle">${f.rows} ${t('条记录','records')} · ${h(f.kind.toUpperCase())} · v${f.version} · ${unitLabel(f.unit)}</p>
    <div class="hash">${t('原始文件摘要','Original digest')}<code>${h(f.objects.original)}</code></div>`;
}

export function difference(diff){
  const a=diff.before,b=diff.after;
  show(t('比对原件','Compare sources'),`<div class="hash">${h(a.name)} · v${a.version}<code>${h(a.objects.original)}</code></div>
    <div class="hash">${h(b.name)} · v${b.version}<code>${h(b.objects.original)}</code></div>
    <p>${diff.same_bytes?t('原始字节相同','Identical bytes'):t('原始字节不同','Different bytes')} ·
      ${diff.tabular?t('逐格差异','Cell differences'):t('预览文本差异','Preview text differences')} <strong>${diff.changed}</strong></p>
    ${!diff.tabular?`<p class="muted">${t('预览不等于完整原件，无法据此判断所有图像和格式差异。','Text previews do not capture all visual or formatting differences.')}</p>`:''}
    ${diff.examples.length?`<div class="table-wrap"><table><thead><tr><th>${t('行','Row')}</th><th>${t('列','Col')}</th><th>A</th><th>B</th></tr></thead><tbody>
      ${diff.examples.map(ex=>`<tr><td>${ex.row}</td><td>${ex.column}</td><td>${h(ex.before??'—')}</td><td>${h(ex.after??'—')}</td></tr>`).join('')}</tbody></table></div>`:''}
    ${diff.changed>40?`<p>${t('仅显示前 40 处。','Showing the first 40 changes.')}</p>`:''}`,'','',true);
}

export function reviewChanges(diff){
  const a=diff.before,b=diff.after;
  const events=ui.state.audit.slice(Math.max(a.events,b.events-40),b.events);
  const aligned=ui.state.audit[a.events-1]?.digest===a.event_digest &&
    ui.state.audit[b.events-1]?.digest===b.event_digest;
  const labels={events:t('事件','Events'),files:t('原件版本','File versions'),claims:t('常规声明','Other claims'),statistics:t('列统计','Column assertions'),
    runs:t('成功复算','Runs'),failures:t('失败','Failed'),conflicts:t('冲突','Conflicts'),
    missing:t('缺失','Missing'),reviewed:t('人工复核','Reviewed')};
  const changed=(group,name,render)=>diff[group].length?`<h3>${name} · ${diff[group].length}</h3>
    ${diff[group].slice(0,40).map(({before,after})=>`<div class="rule">
      <strong>${h((after||before).title??(after||before).name??(after||before).left??'Δ')}</strong>
      <p>${before?render(before):'—'} → ${after?render(after):'—'}</p></div>`).join('')}
    ${diff[group].length>40?t('仅显示前 40 项。','First 40 shown.'):''}`:'';
  const claim=x=>`C${x.id} · ${h(x.value)} ± ${h(x.tolerance)} ${unitLabel(x.unit)} · ${badge(x.status)} ${badge(x.review)}
    <br><small>#${x.revision} / F${x.source_id} · ${h(x.locator)} / ${h(x.dataset)} ${x.data_id?'F'+x.data_id:''} ${x.run_id?'R'+x.run_id:''}
    ${x.current_note?' · #'+x.current_note:''}</small>`;
  show(t('比较研究版本','Compare study revisions'),`<p><strong>#${a.revision} → #${b.revision}</strong>
    · ${(b.events-a.events)} ${t('条新增记录','new events')}</p>
    <div class="table-wrap"><table><thead><tr>${Object.values(labels).map(name=>`<th>${name}</th>`).join('')}</tr></thead>
    <tbody><tr>${Object.keys(labels).map(k=>`<td>${a[k]} → ${b[k]}</td>`).join('')}</tr></tbody></table></div>
    ${!aligned?`<p role="alert">${t('历史已变化，请刷新后查看过程。','History changed. Refresh to see the event sequence.')}</p>`:events.length?`
      <h3>${t('期间操作与理由','Actions and reasons')}</h3>
      ${b.events-a.events>40?t('仅显示最后 40 条。','Last 40 shown.'):''}
      <ol class="revision-events">${events.map(e=>`<li><strong>#${e.id} · ${t(...eventLabels[e.kind])}</strong>
        ${e.related?' · #'+h(e.related):''}<p>${h(e.summary)}</p></li>`).join('')}</ol>`:''}
    ${changed('files',t('当前原件','Active originals'),x=>`F${x.id} · v${x.version} · ${unitLabel(x.unit)} · ${h(x.license)} · ${short(x.sha256)}`)}
    ${changed('claims',t('声明与复核','Claims and reviews'),claim)}
    ${changed('statistics',t('列统计声明','Column assertions'),x=>'Z'+x.id+' · F'+x.file+' · '+short(x.packet_sha256)+' '+badge(x.status))}
    ${changed('requirements',t('所需材料','Requirements'),x=>badge(x.status))}
    ${changed('mirrors',t('关联副本','Linked tables'),x=>h(x.right)+' '+badge(x.status))}
    ${changed('consistency',t('统计关系','Statistical identity'),x=>x.claim_ids.map(i=>'C'+i).join(', ')+' '+badge(x.status))}
    <div class="hash">#${a.revision} · ${t('事件摘要','Event digest')}<code>${h(a.event_digest)}</code></div>
    <p class="muted">${t('两个版本均按当前配方兼容性重新判断，未运行任何分析。此操作不改写工作区。','Both views use the current recipe compatibility rules. No analyses were run. The workspace is unchanged.')}</p>
    ${hidden('at_revision',a.revision)}
    ${agree(t('导出截至修订 ','Include all originals and notes through revision ')+'#'+a.revision+
        t(' 的全部原件和批注。分享前请检查隐私和许可。','. Review privacy and licenses before sharing.'))}`,
    'export',t('导出修订 ','Export revision ')+'#'+a.revision,true);
}

export function updateInfo(result){
  const labels={
    available:t('有新的稳定版本。请手动下载并核对校验值。','A newer stable release is available. Download manually and verify the checksums.'),
    current:t('已是最新稳定版。','You have the latest stable release.'),
    ahead:t('本机版本高于公开稳定版。','This build is newer than the public stable release.'),
    disabled:t('未授权联网。','No network access authorized.'),
    not_found:t('暂未找到公开的稳定版本。','No public stable release was found.'),
    offline:t('未能连接 GitHub。请稍后自行重试。','Could not reach GitHub. Try again later.'),
    certificate_error:t('证书验证失败。请勿继续下载。','Certificate verification failed. Do not download.'),
    rate_limited:t('已达到 GitHub 请求上限。稍后再试。','GitHub rate limit reached. Try again later.'),
    unsupported:t('版本格式不受支持。','Unsupported version format.'),
    invalid_response:t('响应未通过核验。','The response did not pass validation.'),
    unavailable:t('暂时无法检查版本。','Release check currently unavailable.')
  };
  show(t('稳定版检查','Stable release check'),`<p role="status">${labels[result.status]||labels.unavailable}</p>
    <p>${t('本机','Local')} · ${h(ui.state.version)}${result.latest?' / GitHub · '+h(result.latest):''}</p>
    ${result.url?`<div class="hash"><code>${h(result.url)}</code></div>`:''}
    <p class="muted">${t('不会自动下载、安装或再次检查。','No automatic downloads, installations or further checks.')}</p>`);
}

export function recoveryPlan(plan,mode=''){
  const {current:c,prefix:p,kinds,sample,affected}=plan;
  const omitted=p?c.events-p.events:0;
  const label=k=>eventLabels[k]?t(...eventLabels[k]):h(k);
  const details=p?`
    <div class="warning" id="reader-boundary">
      <strong>${t('0.1.6 无法读取当前库。撤销后也有记录。','0.1.6 cannot read this ledger, even after withdrawal.')}</strong>
      <p id="global-cutoff">${t('旧版可读历史副本按全库截断。其他研究在此时间点之后的记录也不会出现在副本中。','The cutoff applies to the entire ledger. Later entries in other studies are also absent from this copy.')}</p>
      <p>${t('旧版副本截止于','Legacy copy ends at')} #${p.events} · ${t('将缺少','Missing')} #${p.events+1}–#${c.events}
      · ${omitted} ${t('条事件，涉及研究数','events across studies')} ${affected}</p>
      <p>${Object.entries(kinds).map(([k,n])=>label(k)+' × '+n).join(' · ')}</p>
    </div>
    <details id="study-losses"><summary>${t('各研究缺失范围','Omissions by study')} · ${affected}</summary>
    <ul>${plan.losses.map(x=>`<li data-study="${x.study}">S${x.study} · ${x.absent?t('整项研究缺失','Whole study absent'):t('缺失部分记录','Some entries absent')} · #${x.first} · ${x.events} ${t('条事件','events')} · ${x.files} ${t('个文件版本','file versions')}</li>`).join('')}</ul></details>
    <details id="omissions"><summary>${t('缺失事件总数','Total omitted events')} ${omitted} · ${sample.length<omitted?t('仅显示前 20 条','Only the first 20 shown'):t('全部列出','All shown')}</summary>
    <ol>${sample.map(e=>`<li>#${e.seq} · S${e.study} · ${label(e.kind)} ${e.file?'F'+e.file:''}${e.version?' v'+e.version:''}${e.stat?'Z'+e.stat:''}</li>`).join('')}</ol>
    <div class="hash">${t('历史摘要','Prefix head')}<code>${h(p.head)}</code></div></details>`
    :`<p id="reader-boundary">${t('未见 0.1.6 未知事件。首次记录列统计前建议备份。','No unknown events for 0.1.6. Back up before recording statistics.')}</p>`;
  const legacy=mode==='prefix';
  const choose=ui.state.readonly?`<p>${t('只读模式仅预览','Preview only in read-only mode')}</p>`:`
    <div class="actions">${btn('copy-full',t('备份当前全库','Back up entire ledger'),'','primary')}
    ${p?.events?btn('copy-prefix',t('重建旧版历史副本','Recover earlier history'),'','outline'):''}</div>`;
  const consent=`<p class="warning">${legacy?
    t('仅重建首条不兼容事件之前的历史与原件。此副本缺少后来所有更改，不能替代完整备份。','Rebuild only earlier events and their originals. All later changes are absent. Keep a full backup separately.'):
    t('复制当前库的全部研究、原件、批注和撤销历史。','Include all studies, originals, notes and withdrawn records.')}</p>
    <label class="agree"><input type="checkbox" required name="approve">
    ${legacy?t('我了解上述缺失，授权创建历史副本','I understand the omissions and authorize a historical copy'):
      t('授权在本地创建完整备份','Authorize a local full backup')}</label>`;
  show(t('全库备份与回退','Backup and rollback'),`
    <section id="recovery-plan"><h3>${t('全库核验通过','Ledger verified')} · #${c.events} · ${c.studies} ${t('项研究','studies')}</h3>
    <div class="hash">${t('当前摘要','Current head')}<code>${h(c.head)}</code></div>
    ${details}
    <p>${t('按 0.1.6 已知事件类型判断，未运行旧程序。请用对应版本独立检查副本。','Based on known 0.1.6 event types. No old reader was run. Check the copy with the intended reader.')}</p>
    <p>${t('只在当前数据目录下新建独立目录，不覆盖或切换原库。副本是未加密的私有数据，同盘副本无法防止磁盘故障。请另存到安全介质。','Creates a new folder inside the data directory. The active ledger stays in place. Keep these unencrypted copies private. A copy on the same disk cannot survive disk failure. Back up to separate secure storage.')}</p>
    ${mode?consent:choose}</section>`,mode?'recovery':'',mode?t('创建并核验副本','Create and verify copy'):'',true);
}

export function recoveryReceipt(r){
  show(t('副本已核验','Copy verified'),`<section id="copy-result">
    <p>${r.mode==='full'?t('完整备份','Full backup'):t('历史副本','Historical copy')} · #${r.check.events} · ${t('缺少事件数','Omitted events')} ${r.omitted}</p>
    <p>${t('相对当前数据目录','Relative to the current data directory')}</p>
    <pre id="copy-folder">${h(r.folder)}/verid.sqlite3</pre>
    <div class="hash">${t('文件 SHA-256','File SHA-256')}<code id="copy-digest">${h(r.sha256)}</code></div>
    <div class="hash">${t('事件摘要','Ledger head')}<code id="copy-head">${h(r.check.head)}</code></div>
    <p>${t('事件摘要核对事件和引用内容。核对整个数据库文件请比对文件 SHA-256。','The head binds events and referenced content. Compare file SHA-256 to check all database bytes.')}</p>
    <p>${t('单独保存摘要。进入数据目录后，用目标版本核对事件数和摘要，再只读启动。','Keep the digests separately. From the data directory, compare the event count and head with the target reader before opening read-only.')}</p>
    <pre>verid check --data-dir ${h(r.folder)}
verid serve --read-only --data-dir ${h(r.folder)}</pre>
    <details><summary>${t('用本程序恢复到新目录','Restore to a fresh folder with this build')}</summary>
    <pre>verid restore ${h(r.folder)}/verid.sqlite3 --data-dir restored-${h(r.folder)} --expect-head ${h(r.check.head)}</pre>
    <p>${t('仅恢复可信本地副本。旧版没有此选项。','Only restore trusted local copies. Earlier releases lack this option.')}</p></details>
    <p>${t('原库仍为权威记录。请勿用副本替换原库。','The original is authoritative. Never replace it with this copy.')}</p>
    </section>`, '', '', true);
}
