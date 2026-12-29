// Rendering primitives. Insert user values only through h() or textContent.
export const $ = (s, root=document) => root.querySelector(s);
export const h = value => String(value ?? '').replace(/[&<>"']/g, c => ({
  '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'
})[c]);
export const ui = {
  lang:sessionStorage.getItem('lang')||'zh',
  theme:sessionStorage.getItem('theme')||'light',
  tab:'review', filter:'all', claim:null, file:null, run:null, node:null, offset:0, auditOffset:0,
  state:null, anchor:null, cache:new Map(), imageURLs:new Set(), epoch:0, busy:false
};
export const t = (zh,en) => ui.lang==='zh' ? zh : en;
export const num = v => {
  if(v===null||v===undefined) return '—';
  const x=Number(v);
  if(!Number.isFinite(x)) return '—';
  if(x && (Math.abs(x)<0.000001 || Math.abs(x)>=1e9))return x.toExponential(4);
  return new Intl.NumberFormat('en-US',{useGrouping:false,maximumFractionDigits:9}).format(x);
};
export const date = v => new Intl.DateTimeFormat(ui.lang==='zh'?'zh-CN':'en-GB',{
  month:'short',day:'numeric',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'
}).format(new Date(v));
export const short = s => h(String(s).slice(0,10));
export const size = n => n < 1024 ? n+' B' : (n/1024).toFixed(1)+' KB';
export const item = (items,id) => items.find(i=>i.id===Number(id));
export const picked = () => item(ui.state.claims,ui.claim) || ui.state.claims[0];
export const active = () => ui.state.files.filter(f=>f.active);
export const synthetic = () => active().filter(f=>f.origin==='synthetic' && f.table_sha256);
export const unitLabel=u=>({unknown:t('单位未注明','Unspecified'),count:t('个数','Count'),'1':t('无量纲','Ratio')})[u]||h(u);
export const conflict=c=>['unit_conflict','conflict'].includes(c.status);
export function labelMetric(key){
  return ({
    difference:t('组间差值','Mean difference'),control_mean:t('对照组均值','Control mean'),
    treatment_mean:t('处理组均值','Treatment mean'),control_n:t('对照组样本量','Control count'),
    treatment_n:t('处理组样本量','Treatment count')
  })[key]||h(key);
}
export function title(c){
  if(c.history[0].method!=='fixture'||ui.lang==='en')return h(c.title);
  return h(({'Reported difference':'报告中的组间差值','Figure · treatment':'图 1 的处理组均值',
    'Reported control':'报告中的对照组均值','Reported treatment':'报告中的处理组均值',
    'Figure · control':'图 1 的对照组均值'})[c.title]||c.title);
}
export const studyName = s => s.demo && s.name==='Two-group measurements' ?
  t('双组测量复核','Two-group measurements') : h(s.name);
export const fileIcon = f => ({csv:'table',xlsx:'table',pdf:'file',docx:'file',png:'image'})[f?.kind]||'file';
const paths={
  review:'M5 4h14v16H5z M8 9l1.5 1.5L12 8 M14 9h2 M8 15l1.5 1.5L12 14 M14 15h2',
  folder:'M3 6q0-2 2-2h5l2 3h7q2 0 2 2v9q0 2-2 2H5q-2 0-2-2z M3 10h18',
  graph:'M9 5H4v5h5z M20 14h-5v5h5z M6.5 10v4a3 3 0 003 3H15 M17 14v-4a3 3 0 00-3-3H9',
  run:'M7 4l12 8-12 8z',
  activity:'M2 12h5l3-8 4 16 3-8h5',
  clock:'M3 10a9 9 0 119 11 9 9 0 01-8-5 M3 5v5h5 M12 7v5l3 2',
  lock:'M6 10h12q1 0 1 1v9H5v-9q0-1 1-1 M8 10V7a4 4 0 018 0v3 M12 14v2',
  sun:'M16 12a4 4 0 11-8 0 4 4 0 118 0 M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5',
  moon:'M20 15A9 9 0 019 4a9 9 0 1011 11Z',
  help:'M21 12a9 9 0 11-18 0 9 9 0 0118 0M9.5 9a2.5 2.5 0 114.1 2c-1.1.8-1.6 1-1.6 2.5M12 17h.01',
  down:'M6 9l6 6 6-6', right:'M9 6l6 6-6 6', left:'M15 6l-6 6 6 6',
  plus:'M12 5v14M5 12h14', close:'M6 6l12 12M6 18L18 6',
  upload:'M4 15v5h16v-5M12 16V4M7 9l5-5 5 5', download:'M4 15v5h16v-5M12 4v12M7 11l5 5 5-5',
  file:'M5 3h9l5 5v13H5zM14 3v6h5M8 12h8M8 16h6',
  image:'M4 4h16v16H4zM4 16l5-5 5 5 2-2 4 4M16.5 8.5a1.5 1.5 0 11-3 0 1.5 1.5 0 113 0',
  table:'M4 4h16v16H4zM4 9h16M4 14h16M10 9v11',
  arrow:'M3 12h17m-6-6 6 6-6 6', external:'M14 4h6v6M20 4L9 15M18 14v6H4V6h6',
  check:'M4 12l5 5L20 6', alert:'M12 3L2 20h20ZM12 9v4m0 3h.01',
  note:'M4 4h16v12H9l-5 4zM8 8h8M8 12h5',
  edit:'M15 5l4 4M4 20l5-1L21 7l-4-4L5 15z',
  undo:'M4 5v6h6M4 11l3-3a8 8 0 11-1 10',
  compare:'M9 6h11l-3-3M20 6l-3 3M15 18H4l3-3M4 18l3 3',
  code:'M8 7l-5 5 5 5M16 7l5 5-5 5M14 4l-4 16',
  stack:'M12 3L2 8l10 5 10-5zM2 12l10 5 10-5M2 16l10 5 10-5',
  shield:'M12 3l8 3v5q0 6-8 10-8-4-8-10V6zM8 12l3 3 5-6',
  dot:'M19 12a7 7 0 11-14 0 7 7 0 0114 0',
  search:'M17 10a7 7 0 11-14 0 7 7 0 0114 0m-2 5 6 6',
  link:'M9 15l6-6M12 6l2-2a4.25 4.25 0 016 6l-3 3M12 18l-2 2a4.25 4.25 0 01-6-6l3-3',
  refresh:'M4 5v5h5M4 10a8 8 0 0115-2M20 19v-5h-5M20 14a8 8 0 01-15 2'
};
export function icon(name,n=18){
  return '<svg class="ic" width="'+n+'" height="'+n+'" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="'+(paths[name]||paths.dot)+'"/></svg>';
}
export function btn(action,text,ico='',kind='',attrs=''){
  return '<button type="button" class="btn '+kind+'" data-action="'+action+'" '+attrs+'>'+(ico?icon(ico):'')+text+'</button>';
}
export function tool(action,text,ico,attrs=''){
  return btn(action,'',ico,'icon-btn','aria-label="'+h(text)+'" title="'+h(text)+'" '+attrs);
}
export const idAttr = v => 'data-id="'+h(v)+'"';
export function statusLabel(k){
  return ({
    ambiguous:t('多条待核','Ambiguous'),unknown:t('单位未明','Unknown unit'),incompatible:t('量纲不符','Incompatible'),
    unit_unknown:t('单位未明','Unknown unit'),unit_conflict:t('单位冲突','Unit conflict'),
    conflict:t('冲突','Conflict'), match:t('相符','Match'), stale:t('待重算','Outdated'),
    withdrawn:t('已撤销','Withdrawn'), source_changed:t('来源已变','Changed source'), missing:t('缺失','Missing'),
    unverified:t('未核实','Unchecked'), present:t('已找到','Located'),
    contested:t('存疑','Contested'), reviewed:t('已复核','Reviewed'),open:t('待复核','Open'),
    synthetic:t('合成','Synthetic'),public:t('公开许可','Open license')
  })[k]||h(k);
}
export const badge = k => '<span class="badge '+h(k)+'"><i></i>'+statusLabel(k)+'</span>';
export const count = (a,key) => a.filter(c=>c.status===key).length;
export const noWrite = () => ui.state.readonly?' disabled':'';
export function errorMessage(code){
  return ({
    unauthorized:t('链接已失效。请从本次启动窗口重新打开专用链接。','Session expired. Open the private link from this launch.'),
    revision_changed:t('其他窗口已修改本项目。请刷新后再操作。','This study changed in another tab. Refresh before continuing.'),
    stat_duplicate:t('已保存此声明，请在证据图查看或恢复。','Already recorded. Inspect or restore it in the graph.'),
    stat_limit:t('每个研究最多保存 64 条列统计声明。','A study can hold 64 column assertions.'),
    lineage_timeout:t('等待超过 15 秒，结果未知。未自动重试。请检查本地服务，确认后重新授权核对。','Wait exceeded 15 seconds. Outcome unknown. No automatic retry. Check the local service before approving a new check.'),
    same_original:t('原件字节相同，不能作为两份不同输入。','Identical original bytes cannot stand for two different inputs.'),
    lineage_key:t('请为两表各选一列非测量键，列名须相同且唯一。','Select a non-measurement key on each table with matching unique headers.'),
    lineage_key_empty:t('样本键存在空值。','A sample key is blank.'),
    lineage_key_duplicate:t('样本键重复，无法一一核对。','Duplicate keys prevent a one-to-one check.'),
    lineage_key_ambiguous:t('键含首尾空格或存在易混写法，未自动归并。','Whitespace or ambiguous keys. No automatic merging.'),
    lineage_key_set:t('两表键集合不同，无法确认完整对应。','Key sets differ. Cannot confirm complete correspondence.'),
    lineage_unit:t('两表须声明相同单位，未进行自动换算。','Declare the same unit for both tables. No automatic conversion.'),
    lineage_invalid:t('清单版本不支持或依赖关系有误。仅接受 Verid 单表第 1 版和两表第 1 版。未读取原件。','Unsupported version or invalid dependencies. Only Verid single-table v1 and two-table v1 are accepted. No original read.'),
    lineage_incomplete:t('复算需另获同时披露来源和数值的清单及对应原件。','Replay requires a manifest disclosing both groups and a separately authorized original.'),
    projection_mismatch:t('列数值或行序与记录原件不符。','Values or row order differ from the recorded original.'),
    read_only:t('当前为只读会话。','This session is read-only.'),
    parser_timeout:t('解析超时，整批未保存。可稍后重试。','Parser timed out. Nothing saved. Retry later.'),
    parser_start_failed:t('无法启动隔离解析器，整批未保存。','Could not start isolated parser. Nothing saved.'),
    review_parser_mismatch:t('本机解析器与报告记录不符，未解析原件。请核对报告及受信任的软件版本。','Local parser differs from the report. No originals were parsed. Check the report and trusted software version.'),
    review_result_mismatch:t('摘要相符，但无法从两份原件重建报告。请核对声明、计算方法和行配对。','Digests match but the report could not be rebuilt. Check the claim, method and row pairs.'),
    source_parser_mismatch:t('原件记录的解析器与本机版本不同。未解析或换算。','Pinned parser differs from this build. No parsing or conversion.'),
    parser_unavailable:t('隔离解析器中断或不可用，整批未保存。','Isolated parser interrupted or unavailable. Nothing saved.'),
    document_rejected:t('文件未通过受限解析。请检查格式、大小、公式和外部链接。整批均未写入。','Import refused. Check file type, size, formulas and external links. Nothing in this batch was saved.'),
    invalid_unit:t('不支持该单位。','Unsupported unit.'),
    invalid_name:t('文件名必须安全且不含路径。','Use a safe filename without a path.'),
    license_required:t('请确认材料来源与许可，公开材料需填写不含参数的 HTTPS 来源。','Confirm provenance. Licensed sources need a public HTTPS URL without query parameters.'),
    invalid_number:t('请填写有效数字。计数必须为非负整数，容差不能为负。','Enter a valid value. Counts must be whole and tolerance nonnegative.'),
    invalid_text:t('文字不能为空，也不能包含换行或隐藏字符。','Enter single-line text without hidden characters.'),
    no_changes:t('本次没有修改。','Nothing changed.'),
    source_mismatch:t('原件与记录不匹配，请按摘要核对源文件及版本，重新取得完整包。','Source mismatch. Check source digests and versions and obtain an intact copy.'),
    lab_digest:t('包摘要不符，请独立核对可信摘要和原包。','Package digest mismatch. Recheck the trusted digest and package separately.'),
    calibration_missing:t('缺少校准记录。请补齐左、右两行。','Missing calibration. Supply both rows, left first.'),
    renewal_scope:t('重审范围不符。请核对同一研究、来源顺序、键列、统计列、单位和方法。','Review scope differs. Check study, source order, keys, columns, units and method.'),
    link_invalid:t('关系记录无效，请核对格式、事件顺序及文件大小。','Invalid link. Check structure, events and size.'),
    link_version:t('不支持此关系或测量包版本。','Unsupported link or measurement version.'),
    link_parent:t('父包摘要不符，请核对旧文件及顺序。','Parent digest mismatch. Check the prior file and order.'),
    link_child:t('新包摘要不符，请核对新文件及顺序。','Child digest mismatch. Check the newer file and order.'),
    brief_second:t('请核对记录 B 和独立摘要。','Check record B and its separate digest.'),
    brief_conflict:t('两份记录回答不同，未读取完整包。请分别核对。','Answers differ. Package not opened. Check each separately.'),
    brief_invalid:t('精简记录格式或字段不符。','Invalid minimal record or fields.'),
    brief_fields:t('请至少选择一个允许披露的问题。','Select at least one question to disclose.'),
    brief_mismatch:t('完整包复算结果与精简记录不一致，请核对版本和来源。','Replay conflicts with this record. Check version and origin.'),
    tree_count:t('请选择 1–32 份关系文件，每份提供一个摘要。','Select 1–32 links with one digest each.'),
    tree_size:t('最多 8 份完整包，每份 3 MiB，合计 6 MiB。','Up to 8 packages, 3 MiB each and 6 MiB total.'),
    tree_conflict:t('同一包的来源版本或摘要冲突，请逐份核对。','Conflicting source versions or hashes for one package. Inspect links individually.'),
    tree_duplicate:t('同一关系重复，请只选一份快照。','Repeated edge. Select one snapshot.'),
    tree_merge:t('同一子包有多个父包，请按路径分开审阅。','Multiple parents. Review the paths separately.'),
    tree_disconnected:t('缺少连接关系或选入无关记录，请补齐或分开审阅。','Missing connection or unrelated links. Supply the missing link or inspect separately.'),
    tree_cycle:t('关系形成环路，无法确定派生方向。','Cycle detected. Cannot establish a tree.'),
    tree_package:t('包重复或不属于所选分支，请核对完整摘要。','Repeated or unrelated package. Check the full hashes.'),
    link_binding:t('来源版本、报告或校准摘要与包内记录不符。','Source version, report or calibration does not match the package.'),
    renewal_anchor:t('无法按所选版本重建旧包，请核对摘要和校准历史。','Cannot rebuild the prior package. Check digest and calibration history.'),
    renewal_unchanged:t('新旧内容相同，保留原包即可。','Content is unchanged. Keep the existing package.'),
    calibration_limit:t('校准链超过 16 版，未做部分核验。','More than 16 calibration versions. No partial checks performed.'),
    calibration_binding:t('校准绑定不匹配。核对左右顺序、原件摘要、版本和单位，请勿改写原件。','Calibration binding mismatch. Check side, source digest, version and unit. Preserve originals.'),
    calibration_invalid:t('核对校准 CSV 表头、日期范围、十进制读数和非负容差。限 ASCII 4096 字节。','Check calibration CSV header, dates, decimal readings and nonnegative tolerance. ASCII up to 4096 bytes.'),
    lab_invalid:t('测量包结构或复算不符。请取得完整的受支持版本。','Invalid or inconsistent measurement package. Request an intact supported copy.'),
    lab_limit:t('每份原件限 1 MiB，整包限 3 MiB。','Limit each original to 1 MiB and package to 3 MiB.'),
    anchor_mismatch:t('上次核验的摘要未在此库匹配。请停止写入，检查可信备份并做全库核验。','Previous anchor does not match. Pause writes, inspect a trusted backup and run a full check.'),
    bad_anchor:t('核验起点无效。请先做全库核验。','Invalid checkpoint. Run a full ledger check first.'),
    unknown_revision:t('此修订不属于当前研究。请刷新历史。','Revision not found in this study. Refresh the history.'),
    no_study:t('找不到研究项目，请刷新。','Study not found. Refresh the page.'),
    invalid_column:t('请检查列、单位、来源版本和包依赖。','Check column, unit, source version and dependencies.'),
    column_number:t('所选列含缺失值或非标准数值。请检查列号，整数最多十位，小数最多九位。','Check the selected column for missing or invalid cells. Use up to ten integer and nine fractional digits.'),
    variance_claim:t('请检查方差声明值，使用十进制数或分数（例如 8/3），分母必须为正整数。','Enter a decimal or fraction such as 8/3 with a positive denominator.'),
    variance_sample_size:t('样本方差至少需要两条观测，当前只有一条。','Sample variance requires at least two observations. Only one was supplied.'),
    column_claim:t('请检查声明值，使用十进制数，整数最多十位，小数最多九位。','Check the claim. Use up to ten integer and nine fractional digits.'),
    column_limit:t('超过 256 行，不会截取部分行。','More than 256 rows. No partial selection.'),
    invalid_slice:t('仅支持未修改且使用内置原件复算的合成声明。','Use an unchanged synthetic claim recomputed with the built-in files.'),
    synthetic_only:t('只允许复算合成数据。','Only synthetic inputs can be analyzed.'),
    table_required:t('请选择表格原件。','Choose a table.'),
    duplicate_name:t('已存在同名材料或相同关系。','Duplicate filename or existing relationship.'),
    recovery_changed:t('全库历史已变化。请关闭窗口并重新预览。','Ledger changed. Close and review again.'),
    recovery_failed:t('未确认副本。检查磁盘空间、权限和硬链接支持。隔离残留目录，不使用 pending.sqlite3。','Copy unconfirmed. Check space, permissions and hard link support. Isolate any partial folder. Do not use pending.sqlite3.'),
    destination_exists:t('目标已存在，未覆盖。请保留现有副本，另用备份命令选择新位置。','Destination exists. Nothing overwritten. Keep the copy and use the backup command for another location.'),
    no_prefix:t('没有可恢复的旧版历史。','No earlier history available.'),
    copy_mismatch:t('副本核验失败。请勿使用。','Copy verification failed. Do not use it.'),
    consent_required:t('本次操作需要明确授权。','This action requires explicit approval.'),
    upload_limit:t('每个文件最大 4 MiB，单批最多 8 个且合计不超过 8 MiB。','Up to eight files, 4 MiB each and 8 MiB total.'),
    export_limit:t('此次操作会使证据包超过 64 MiB，已取消写入。请新建研究保存后续材料。','This would exceed 64 MiB. No changes saved. Start another study for new files.'),
    busy:t('另一个操作正在执行，请稍后再试。','Another operation is in progress. Try again shortly.'),
    network:t('本地服务未响应，请检查启动窗口。','The local server is unavailable. Check the launcher.'),
    invalid_header:t('表头需按顺序为 sample_id,group,value,batch。','Expected sample_id,group,value,batch in that order.'),
    invalid_shape:t('至少需要两条记录和四列文本。','Expected at least two records and four columns.'),
    invalid_value:t('数值不符合配方要求。','Invalid measurement.'),
    duplicate_id:t('样本编号重复。','Duplicate sample ID.'),
    missing_group:t('需要对照组和处理组。','Both control and treatment groups are required.'),
    invalid_group:t('分组必须是 control 或 treatment。','Groups must be control or treatment.'),
    isolation_unavailable:t('未能建立隔离环境，已停止执行。','Worker restrictions unavailable. Run stopped.'),
    worker_failed:t('计算进程未成功，结果未写入。','The analysis worker did not complete.'),
    invalid_upload:t('请选择材料后再导入。','Select a file to import.'),
    internal_error:t('本地操作未完成。请检查数据目录和完整性。','Local operation failed. Check storage and integrity.')
  })[code]||t('操作未完成 · ','Operation failed · ')+String(code);
}

export const eventLabels={
    'stat.saved':['记录列统计','Statistic recorded'],'stat.withdrawn':['撤销列统计','Statistic withdrawn'],
    'stat.restored':['恢复列统计','Statistic restored'],'study.created':['建立项目','Study created'],'file.added':['保存原件','Original added'],
    'file.selected':['切换版本','Version selected'],'claim.added':['新增声明','Claim added'],
    'claim.revised':['修订声明','Claim revised'],'run.completed':['复算完成','Run completed'],
    'run.failed':['复算失败','Run failed'],'requirement.added':['登记所需材料','Dependency added'],
    'review.recorded':['保存复核意见','Review recorded'],'mirror.added':['关联副本','Tables linked']};
