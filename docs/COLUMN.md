# Column statistics · 列统计复验

## Record and reopen · 记录与重开

Before writing the first statistical event, back up the workspace. Older applications cannot read the new events. For a portable checkout use the commands below. Replace DATA with the workspace directory, BEFORE.db with a new backup filename and RECOVERED with a new, empty directory. Keep backups private. They contain **all** studies in that workspace. Restoring a snapshot does not include later work.

写入首条统计事件前请备份整个工作区。下列便携版命令中 DATA 是工作区目录，BEFORE.db 是新备份文件，RECOVERED 是另一个空目录。备份含工作区内所有研究，妥善保管。恢复旧快照不含后续写入。

```sh
python3 -I -B launch.py backup BEFORE.db --data-dir DATA
python3 -I -B launch.py restore BEFORE.db --data-dir RECOVERED
python3 -I -B launch.py check --data-dir RECOVERED
```

On Windows substitute `py -3.12` for `python3` or use the installed Verid.exe directly with absolute paths. If 0.1.6 reports `study_corrupt` after rollback, leave the file intact. Verify with 0.1.7 before diagnosing damage. Roll back only against the restored pre-recording copy. Switching program versions alone does not revert events.

Windows 可用 py -3.12 或直接调用安装版 Verid.exe，指定绝对路径。回退后 0.1.6 可能报告 study_corrupt。保留原库，用 0.1.7 复查，不能仅凭旧版提示判定损坏。旧版只打开从记录前备份恢复的副本。切换程序版本不会撤销历史事件。

1. Import the synthetic example below, select **Check mean or variance**, and approve the preview. Choose **Record in local graph** and explicitly approve rereading the original. Downloading a packet is a separate action. 导入下方合成案例，核对均值或方差，预览后选择**记录到本地证据图**，另行批准原件核对。下载和入库相互独立。
2. Open a Z record on the review page or graph. F identifies an original version, X its ordered column, Y the calculation and Z the checked claim. The stored packet preserves all selected values. Recompute reads the pinned original through the isolated parser. 从审查台或证据图打开 Z 记录，按 F 原件、X 有序列、Y 运算、Z 声明追溯。重算使用锁定版本的原件。
3. Record 4 and 8/3 as two population variance claims on the same file and column. The graph shows their contradiction. Withdraw with a reason, then restore. Equivalent values and different methods are not contradictions. 同一总体方差分别声明 4 与 8/3，查看矛盾关系。填写理由撤销并恢复。相同数值的不同写法或不同算法不判为矛盾。
4. Import a shorter version under the same filename. Missing rows or columns are flagged. Other replacements show a source change. Historical checks never rebind to a replacement. Restore the previous version to make it current again. 同名换版后，缺少原行或列标记缺失，其他替换标记来源变化。恢复旧版才能重新激活对应声明。
5. In read-only mode choose **Recompute from original** and separately approve the packet download. Inspect in another workspace using the independently obtained digest. The packet omits filenames, other columns, review reasons and withdrawal history. It is a snapshot and cannot report later withdrawals. 已撤销或过期的声明不能单独下载。已下载的包不会自动撤回。完整研究导出仍含原件、已撤销记录和操作理由。

Up to 64 saved records per study, including withdrawals. Non-withdrawn column records enter the review summary as open. RO-Crate and PROV-N are checked as Verid subsets. Internal consistency does not authenticate data, permissions, scientific design or conclusions.

每项研究最多 64 条，含撤销记录。未撤销的列声明在摘要中计入待复核。RO-Crate 与 PROV-N 仅核对 Verid 使用的子集。数值核对无法证明来源、授权、研究设计或结论真实。

## Scope · 适用范围

Use only an authorized synthetic table. This profile accepts an active CSV or a supported single-sheet XLSX with a unique header row. Pick one column and a known unit. Every data row is included (1–256). Cells and mean claims must be plain decimal numbers with at most ten integer digits and nine fractional digits. No blank cells, formulas, exponent notation, implicit rounding, row filters, OCR or extraction from prose. Other columns may contain text within the existing import limits.

仅使用获准的合成表格。选择当前版本的 CSV 或支持的单表 XLSX，首行表头须唯一。选一列并明确单位，所有数据行均参与计算（1–256 行）。选中列和均值声明仅接受普通十进制数，最多十位整数、九位小数。不跳过缺失值，不解析公式或科学记数法，不筛选行，不从图片或正文提取。3/20 表示精确分数 0.15，判断相等不做舍入。

## Try it · 试用

Save this synthetic CSV and import it into an empty workspace with permission. Import writes the sender's local study. Subsequent preview, export and verification work in read-only mode. 保存下面的合成 CSV，显式批准后导入空白工作区。首次导入写入发送方本地研究，后续预览、导出及复验均可只读运行。

```csv
station,reading,private_note
A,2.5,omit-A
B,4.5,omit-B
C,8,omit-C
```

1. **Sources → Check mean or variance**. Choose column 2 and unit 1, claim 4, approve preview. The exact mean is 5. 在**材料库 → 核对均值或方差**选择第 2 列，单位 1，输入声明 4，批准本机预览。复算结果为 5，与声明冲突。
2. Check every value and field. Cancel or approve a local download. Record SHA-256 separately. 核对完整 JSON，取消或批准本地保存。通过独立可信渠道取得摘要，不要依赖和包一起收到的摘要。
3. In another workspace use **History → Verify mean or variance**. Choose the JSON and enter the digest. Compare a second package to distinguish duplicate content, overlapping sources and changed claims. 在另一工作区用**审计历史 → 复验均值或方差**，选文件并输入摘要。可再选一份比较。结果在弹窗中分开显示，不写入接收库，不按本地编号合并。

## Two denominators · 两种方差

Create a second synthetic file and choose column 2, unit cm. Enter the claim in cm². Keep all three observations. Save each preview separately and compare in History. 导入另一个合成文件，选第 2 列，单位 cm，声明用 cm²。分别保存，在审计历史中比较。

```csv
row,length
A,18
B,20
C,22
```

| Method / 方法 | Claim / 声明 | Recomputed / 复算 | Check / 核验 |
| --- | --- | --- | --- |
| Sample / 样本 | 4 | 8 ÷ (3 − 1) = 4 | Match / 相符 |
| Population / 总体 | 4 | 8 ÷ 3 = 8/3 | Conflict / 冲突 |
| Population / 总体 | 8/3 | 8/3 | Match / 相符 |
| Population / 总体 | 16/6 | 8/3 | Equivalent / 等值 |

The exact mean is 20 cm. The squared deviations are 4, 0 and 4 cm². Choose the denominator that fits the research design. Verid does not infer it. A single observation has population variance zero and undefined sample variance. No missing observations are dropped. Percent inputs use squared percentage points. Ratios remain dimensionless.

精确均值为 20 cm，离均差平方为 4、0、4 cm²。研究者须根据研究设计选择分母。单条观测的总体方差为零，样本方差无定义。缺失值拒绝，百分数按百分点的平方计算，无量纲比值仍为无量纲。

The profile `verid-column-variance/1` records `sample-variance/exact-1` or `population-variance/exact-1`, n, the exact center, sum of squared deviations, divisor, squared unit and variance. Only these fixed recipes run. Each result binds the ordered column projection and each claim binds its result. A method change stays separate. Equivalent fractions are identified using exact arithmetic. Variance claims accept a decimal or fraction with up to 44 integer digits, 18 decimal places or 24 positive denominator digits. No rounded tolerance is applied.

新版方差包记录算法版本、行数、精确均值、离均差平方和、分母、单位幂和方差。只运行内置算法。原件摘要、版本、列、行、单位与有序数值绑定运算结果，声明引用结果摘要。不同方法分开比较，相同方法用精确分数识别等价写法。方差声明可用十进制或分数，整数部分或分子最多 44 位，小数部分最多 18 位，正整数分母最多 24 位。无舍入容差。外部包只读。只有从本地已导入的原件创建声明并单独批准，才会写入研究图和审查历史。

```sh
python3 -I -B launch.py check-stat verid-variance.json --expect-sha256 DIGEST --source-table length.csv
```

Replace DIGEST with the independent SHA-256. Omit the optional original to check only the packet. The command also accepts legacy mean packets. The older check-mean command rejects variance. 用单独取得的摘要替换 DIGEST。未另行授权原件时省略 --source-table 及文件名。check-stat 兼容旧均值包，check-mean 只接受均值。

## Offline CLI · 离线命令行

From a trusted checkout or portable package replace DIGEST with the 64 hexadecimal digits. Use python3 on Linux or py -3.12 on Windows. 在可信源码或便携包目录运行，DIGEST 换为独立取得的摘要。Windows 可用 py -3.12。安装版 Verid.exe 可直接调用 check-stat 或 check-mean，文件使用绝对路径。

```sh
python3 -I -B launch.py check-mean verid-mean.json --expect-sha256 DIGEST
python3 -I -B launch.py check-mean verid-mean.json --expect-sha256 DIGEST --source-table local.csv
```

The first command verifies the packet and computes the exact mean. The second requires separate permission to read a local original. It also checks the original bytes and all selected cells using the isolated parser. Only then is source_checked true. Exit 0 means the check completed. A numeric conflict still returns 0 with status conflict. Invalid packets return 2. 仅第二条命令额外核对独立获准的原件字节、列和所有行。检查成功不代表数值一致，请看 claim.status。无效包返回 2。

## Trust boundary · 信任边界

The canonical JSON profile verid-column-mean/1 links the complete ordered projection to arithmetic-mean/exact-1 by SHA-256, then links the claim to that result. Byte comparison rejects duplicate keys, unrecognized fields and inconsistent dependencies. The outer digest identifies the snapshot. Source version and units are sender assertions. A coherent replacement with a new digest can pass a packet-only check. It cannot demonstrate the original measurements, authorship, permission or validity of a conclusion.

包内含精确值、原件摘要、版本、位置和单位。列投影、精确均值和声明由摘要串联。原件文件、路径、名称、表头、其他列和批注不随包导出。数值可能本身就是身份编号，原件摘要可关联同一文件，区间摘要也不保证匿名。版本和单位由发送方声明。重新制作的自洽包可以通过包内检查，因此需要独立摘要，必要时另行核对原件。没有自动发送、外部模型、跨库编辑或合并。

Changing the column, unit or stated value clears consent, including during a pending preview. Review again before saving. Uncheck approval or cancel to leave without a download.

更改列、单位或声明值会撤销预览授权，已发出的预览响应也会失效。请重新核对，取消勾选保存许可或关闭预览即可放弃下载。

## 换版影响试算 / Source change impact

在同一研究里记录合成 CSV 或 XLSX 的统计声明，再导入同名新版本。在证据图选中原 Z 节点，点击「换版影响试算」。核对当前 F 编号，按次授权。即使已撤销，原声明仍可核对。结果不会恢复声明、改绑来源或创建下载。以下编号仅为示例。

Record a synthetic CSV or XLSX statistic, then import a replacement under the same name in that study. Select the original Z node in the graph and choose **Source change impact**. Check the active F number before approving. Withdrawn records stay withdrawn. No rebinding, writes or downloads. Example IDs only:

```
python -I -B launch.py impact --data-dir DATA --study 1 --stat 3 --current 9 --approve
```

新文件单位未知时默认阻止试算。仅在有依据时勾选沿用原单位或加 `--assume-unit`。单位冲突、表头改变、缺列或无效数字不自动修复。全库完整性检查通过后，重读本研究两份原件，要求解析器摘要及表格摘要分别匹配留档。只比较同位置同名唯一列，最多 256 个数据行。新增位置参与试算。变化按行号列出，无法判断样本身份，换序也可能改变行值。例：18、20、22 换序总体方差仍为 8/3；将 22 改为 24 则为 56/9，差 32/9。

Unknown units block calculation unless explicitly assumed with the checkbox or `--assume-unit`. Conflicting units, renamed columns, missing columns and invalid numbers block trials. After a ledger integrity check, both originals must reproduce their recorded parser and table digests. The same unique header at the same index is required. All rows including additions count, up to 256. Changed numeric positions cannot establish sample identity. Reordering 18, 20, 22 preserves population variance 8/3. Replacing 22 with 24 gives 56/9, a difference of 32/9.

`verid-source-impact/1` 输出请先检查 `blocked`，受阻时 `trial` 为空。输出有精确值、编号和位置，可关联，不保证匿名或科学真实性。
Check `blocked` before using the CLI result. A blocked comparison returns a null trial. Exact values, IDs and positions can be linkable. Keep results private. Arithmetic agreement cannot establish scientific validity.

### 可选稳定键 / Optional stable key

默认只比较位置。若两份原件有可靠的观察编号，可在「换版影响试算」中选择该列，再确认授权。CLI 可在上例追加 `--key-column 1` 指定第 1 列。未知单位仍须独立确认。选择只用于本次，不修改图、不下载、不公开键值。

The default compares positions only. If both originals have a stable observation ID, select that column in **Source change impact** before approval, or append `--key-column 1` to the CLI example for column 1. Unknown units require separate confirmation. The choice applies once. The graph stays intact and the comparison returns no key values.

- 只按相同列号、相同表头的解析文本精确配对。不可使用测量列。两版分别要求非空、唯一。首尾空白、制表换行、大小写或 NFKC 近似冲突导致整组无法配对。不会自动把文本 001 当作 1。XLSX 显示格式不能替代实际存储的键。
- Match exact parsed text at the same column and header, excluding the measurement. Empty or duplicate keys in either version, surrounding whitespace, tabs, line breaks or conflicting case/NFKC variants invalidate the entire mapping. Text 001 differs from 1. Spreadsheet display formats cannot recover a lost identifier.
- 先看 `blocked`。未尝试配对时 `mapping` 为空。若 `mapping.reason` 非空，仅允许原有位置比较。有效时 `pairs` 和 `changed` 是原行号到现行号的配对与数值变化，`removed` 用原行号，`added` 用现行号。表头计第 1 行。行数减少时仅有效键允许整列试算，样本方差至少两行。统计包含未配对行。
- Check `blocked` first. A null `mapping` means no attempt. A non-null `mapping.reason` prevents pairing. Otherwise `pairs` and `changed` list original/current row numbers for all matches and numeric changes respectively. `removed` uses original positions and `added` current positions. The header is row 1. Fewer rows require a valid key. Sample variance needs at least two observations. Both statistics cover their own full columns, including unmatched rows.

相同键可能被复用，键变化也可能造成表面增删。配对无法证明真实身份或因果。行号、分数和编号仍可关联。
Keys may be reused or renamed. Apparent additions and removals depend on that assumption. Pairing cannot establish identity or causality. Row numbers, fractions and IDs can still be linkable.

## 选择版本与离线复验 / Select versions and reproduce offline

1. 在图中选择统计声明 Z，确定其锁定原件。在「换版影响试算」选择同研究、同文件的另一版，包括非活动版本。核对 F 编号、版本、列和单位。CLI 的 `--current` 仍要求真实活动 F 编号，可加 `--target 4` 指定历史 F4。
2. 选键或保留位置比较。未知单位每次单独确认，单位冲突不换算。核对差值、分母和行号。已撤销、试算受阻或选键失败时不提供下载。
3. 点「预览差异报告」，逐项检查 JSON。另存显示的 SHA-256。只有再次批准才下载。JSON 不含原件、键值、表头、备注、路径、研究编号；含两份原件与解析器的摘要、版本、列、单位、精确结果和行号，仍可关联。已下载的副本无法召回。

Select a Z node to pin the first version, then compare another version of the same file in that study. The active source stays unchanged. The CLI accepts an optional historical `--target 4` alongside the actual active ID in `--current`. Confirm the key and any unknown unit separately. Check the denominators, differences and row numbers. Withdrawn claims, blocked trials and failed key selection cannot be downloaded. Preview the JSON and keep the displayed digest separately before explicitly approving a local download. The report omits originals, key values, headers, notes, paths and study IDs. Source and parser digests, versions, columns, units, exact results and row positions can be linked. Withdrawal cannot recall downloaded reports.

```
python -I -B launch.py check-impact verid-impact.json original.csv comparison.csv --expect-sha256 DIGEST --approve
```

使用另行授权的两份合成原件（也支持 XLSX），顺序为锁定版、对照版。无需数据库。命令检查报告字节、原件摘要和解析器版本，重新计算行配对与全列统计。摘要不能验证发布者身份。版本标签、单位、稳定键假设、撤销状态与真实科研结论须另查。
Supply two separately authorized synthetic originals in order (also supports XLSX). No database is needed. This verifies report bytes, source hashes, parser version, pairing and arithmetic. It cannot authenticate the publisher or verify version labels, units, identity assumptions, later withdrawal or scientific validity.

## 接收方界面 / Receiving a report

已发行的 0.1.9 可使用上面的命令行。0.1.10 还可在空白只读工作区进入“审计历史 → 复验差异报告”。选择 JSON（最多 64 KiB），填入另行取得的 SHA-256，先点击“核对报告摘要”。核对两个预期摘要及报告所列版本后，再按顺序选择锁定原件和对照原件（合成 CSV 或 XLSX，每份最多 4 MiB）。检查授权再复验。重新选文件或修改摘要后须再次批准。报告数值相符不能验证最新撤销状态、身份或科学真实性。

Use the CLI above in 0.1.9. Version 0.1.10 also supports **Event history → Verify comparison report** in a blank read-only workspace. Select the JSON (64 KiB maximum), enter its separately obtained SHA-256, then choose **Check report digest**. Check the two expected hashes and reported versions before selecting the pinned and comparison synthetic originals in order (CSV or XLSX, up to 4 MiB each). Changing any selection requires fresh approval. The check does not import files or establish current withdrawal status, identity or scientific validity.

- 摘要相符只说明字节匹配。遇到版本不支持或解析器不匹配，请与提供者核对可信软件版本。重建失败时检查原件、运算和行配对。不要改写报告以消除提示。
- 来源库换版或撤销无法召回旧下载。即使旧副本复算通过，引用前仍需核实最新状态。报告含精确统计、配对行号和原件摘要，可能关联到研究。
- A digest match covers bytes only. Confirm unsupported report or parser versions with the provider. If reconstruction fails, check the inputs, calculation and paired rows.
- Later changes or withdrawal cannot recall previous downloads. Confirm current status before citing a reproduced snapshot. Exact results, paired positions and digests can link reports to a study.

## 同源声明换版复核 / Review claims sharing one table

在统计声明的换版影响试算中，选择对照版本，勾选同一锁定原件的其他声明，按需选键并确认单位，再批准。修改选择会清除批准。按声明查看原值、分母、对照值、差值与冲突，展开核对行号。以下编号只是示例，替换为本地研究中的编号。

In source change impact, choose a comparison version and explicitly select additional claims pinned to the same original. Check the key and unit before approving. Changing the selection clears approval. Inspect each divisor, delta, verdict and row mapping. Substitute local IDs in this example.

```sh
python -I -B launch.py impact --data-dir ./demo --study 1 --stat 3 --current 8 --also 4 --also 5 --also 7 --key-column 1 --approve
```

单位未知时，只有确认能沿用主声明单位才加 `--assume-unit`。配对键不能同时充当该声明的测量列。未配对时不能推断观察身份。共享原件不提供多份独立证据。已撤销项只展示历史试算。多选结果仅供本地查看。可另选一条有效、试算成功且无配对错误的声明，预览并批准下载 verid-impact-review/1。其他声明的冲突与缺失不会随附。终端输出含可关联的精确值和行号。旧下载不能召回。复算不证明授权、身份或研究真实性。

Only add `--assume-unit` if justified for the primary unit. A measured column cannot pair its own observations. Unpaired rows have unknown correspondence. These claims share evidence. Withdrawn claims remain historical. Multi-selection is local only. Select one active claim with a successful calculation and no pairing error for separate preview and approved download in verid-impact-review/1. Conflicts or gaps in other claims are omitted. Terminal output contains linkable values and row positions. Previous downloads cannot be recalled. Recalculation cannot establish permission, identity or scientific validity.

## 两张表的统计量相同，数据也相同吗？ / Equal statistics, different observations

在同一研究分别记录两份不同名称的合成 CSV 或 XLSX 声明。在证据图打开第一条声明，选「跨来源逐行核对」，指定另一条声明和左表的稳定键，核实两份原件的权限后批准。本例中的编号应换成工作区内的实际编号。

Record a statistic on each of two differently named synthetic CSV or XLSX sources in one study. Open the first claim in the graph, choose **Check rows across sources**, then select the second claim and a stable key from the first table. Confirm permission for both originals. Replace the example IDs below.

```sh
python -I -B launch.py reconcile --data-dir ./demo --study 1 --left 3 --right 5 --key-column 1 --approve
```

结果 verid-cross-source/1 只在本地显示。测量列、键列按唯一同名表头识别，允许列序不同。声明单位不同时默认仅显示各自复算，可用的换算需另行确认。方法不同时不换算。空键、重复或近似拼写歧义阻止配对。全列统计差按右减左计算，含未配对记录。逐行差只列数值不同的配对，单边行号另列。旧版或已撤销声明仅供历史核对。精确差值和行号仍可关联，不证明身份、独立性、科学真实性或当前授权。旧下载无法召回。

The local verid-cross-source/1 view requires unique matching measurement and key headers but permits reordered columns. Different methods prevent subtraction. Different units require a separate confirmation where supported. Empty, duplicate or ambiguous keys block pairing. The all-row difference uses right minus left, including unmatched rows. Paired differences list unequal values only. Unmatched positions appear separately. Superseded or withdrawn inputs are historical. Exact deltas and positions are linkable. They establish neither identity, independence, scientific validity nor current permission. Previous downloads cannot be recalled.

## V34 · 跨来源物理单位 / Physical units across sources

在跨来源核对中，若两个声明的单位不同，先核对两份原件的字段、声明、单位、统计方法和键。文件没有单位时，只能依据声明，无法核实就取消。支持长度、质量和时间。右表换算到左表，原始行和均值使用一次系数，方差用平方系数。仅在无重复、空键、歧义且存在配对时显示可确认的规则。两份原件字节相同却声明不同单位时拒绝换算。两边统计包含各自全部记录，行差只计算配对项。

When units differ, inspect both fields, methods, units and the stable key. An unknown file unit leaves only the claim as evidence. Cancel if unsure. Length, mass and time support exact conversion from right to left. Row values and means use the linear factor. Variance uses its square. Unique, nonempty, unambiguous keys with some overlap are required. Identical bytes with different unit declarations block conversion. Each statistic covers its entire column. Row deltas cover matched observations only.

```sh
python -I -B launch.py reconcile --data-dir ./demo --study 1 --left 3 --right 5 --key-column 1 --approve
```

先审阅输出中的 conversion、sides 和 mapping。确认后在原命令末尾加 `--confirm-conversion` 和该次 `conversion.digest` 值。直接执行首条命令不会换算。研究修订或来源变化后须重审。终端含可关联摘要和精确值，不应直接外发。旧下载不能召回。

Review conversion, sides and mapping before appending `--confirm-conversion` and the exact `conversion.digest` to the same command. The initial command performs no conversion. Recheck after any revision. Digests bind the inputs, not the reviewer’s identity, permission or scientific validity. Terminal values and hashes can be linked. Old downloads cannot be recalled.

## 双来源离线复验 / Offline two-source review

在跨来源结果中选择“预览双来源报告”。若任一声明已撤销、锁定的文件已有更新、没有共同键或核对受阻，则只供本地查看。核实两条声明的披露许可后，单独批准下载 verid-cross.json。该文件含量纲、精确值、配对位置、版本标签及原件和解析器摘要，不含原始文件、表头、键值、路径、人员或工作区编号。独立传递可信 SHA-256。

Open **Preview two-source report** after comparison. Withdrawn or superseded claims, blocked comparisons and disjoint keys remain local. Check disclosure rights for both claims before saving verid-cross.json. This snapshot includes units, exact statistics, row positions, version labels and source and parser digests. It excludes files, headers, key values, paths and workspace IDs. Provide SHA-256 separately.

接收方在“审计历史 → 复验差异报告”核对摘要，检查字段和换算规则，按序选择另行授权的两份合成原件。命令行请先审阅 JSON，将下列 DIGEST 替换为独立获取的摘要。0.1.10 无法读取新报告，旧换版报告仍可用。

In **Event history → Verify comparison report**, check the digest, fields and conversion before choosing the authorized left and right sources. For CLI replay, inspect the JSON first and replace DIGEST with the independently obtained hash. Version 0.1.10 cannot read the new format. Existing version-comparison reports remain supported.

```sh
python -I -B launch.py check-impact verid-cross.json clock.csv logger.xlsx --expect-sha256 DIGEST --approve --approve-cross
```

示例左表用秒记录 1.1、1.2、1.3。右表按第三、第一、第二次顺序记录 1300、1130、1200 毫秒。均值相差 1/100 秒，第一条配对行相差 3/100 秒。离线复算不能核验来源库、撤销状态或原始单位的真实性。

For example, compare 1.1, 1.2 and 1.3 seconds against 1300, 1130 and 1200 milliseconds in third, first, second order. The means differ by 1/100 second. The first matched observation differs by 3/100 second. Offline replay does not check the source ledger, withdrawal or actual measurement units.

## 私有测量包 / Private measurement package (0.1.12)

仅限获准披露的合成材料。选同一研究内两份当前原件的同类统计，选择唯一键，核对单位并明确批准换算。在双来源报告预览中选“另建私有测量包”。复制界面给出的表头与左右绑定前缀，为每行补上测量日期、有效期首尾、标准值、读数、非负容差。日期用 YYYY-MM-DD，首尾含当日，后三项用该侧原始单位的十进制数。CSV 限 ASCII 4096 字节，无引号。缺行或绑定错时请找回对应版本的依据。过期和超差保留为警告，不自动校正。核对预览再批准下载。

Use cleared synthetic inputs only. Compare two current same-study statistics with the same recipe. Select the unique key and review any conversion. In the comparison preview choose **Build private measurement package**. Copy the header and both binding prefixes. Append measurement date, inclusive start and end dates (YYYY-MM-DD), standard, reading and nonnegative tolerance in each side’s original unit. Use decimal numbers and unquoted ASCII CSV up to 4096 bytes. Recover missing or mismatched records from the corresponding source version. Expired or out-of-tolerance records remain visible without corrections. Review before approving download.

```text
side,source_sha256,version,unit,measured,valid_from,valid_through,standard,reading,tolerance
left,<SHA256>,1,cm,2026-01-02,2026-01-01,2026-01-03,1,1,0
right,<SHA256>,1,mm,2026-02-01,2026-01-01,2026-01-03,10,12,1
```

**未加密**。与小报告不同，verid-measurement/1 含两个完整原件（每份最多 1 MiB，含未选列、工作簿元数据）、校准 CSV、精确计算、键映射和依赖图。整包限 3 MiB，内容可关联，不能召回。接收方在审计页选“复验私有测量包”，核对另行取得的可信摘要并批准本地读取。离线不能证明当前授权、来源版本、校准真伪、样本身份或科学结论。缺少原库历史，不能用于恢复全库。

**Unencrypted**. Unlike a compact review, verid-measurement/1 embeds both complete files (up to 1 MiB each including unused columns and workbook metadata), calibration CSV, exact calculations, key mapping and dependency graph. The 3 MiB maximum package is linkable and cannot be recalled. In Audit choose **Verify private measurement package**, supply an independently trusted digest and approve local reading. Offline checks cannot establish current authorization, source version history, calibration authenticity, sample identity or scientific validity. This snapshot cannot restore the ledger.

```sh
python -I -B launch.py check-lab verid-measurement.json --expect-sha256 DIGEST --approve
```

Windows 安装版与便携版 Verid.exe 的工作目录为应用目录。调用 check-lab 请使用测量包绝对路径和**完整测量包**摘要。内嵌差异报告与校准 CSV 各自的摘要不能代替它。

With installed or portable Verid.exe use the absolute path to the JSON file. The launcher runs in the application directory. Supply the **full measurement package** digest for check-lab. The embedded comparison and calibration CSV have separate digests.

## 双来源版本轨迹 / Pair history

在证据图选一条已保存的统计声明，进入跨来源核对，选择另一条声明和唯一键。可选填旧双来源差异报告的 SHA-256（测量包内嵌报告的摘要也可，不能填整包或校准摘要）。核对权限后只读复算。换算仍需单独确认。

事件区间从两条声明均启用且所用原件均在用时开始，到任一条件不满足的事件之前结束。恢复后另起区间。序号来自全库，仅列本研究相关变更。界面显示最近 20 段和 40 个变更，本机时间仅供定位。CLI 返回全部区间和相关变更。

```sh
python -I -B launch.py reconcile --data-dir WORKSPACE --study 1 --left 3 --right 5 --key-column 1 --approve --prior-review DIGEST
```

In the graph choose a saved statistic, a second source and a unique key. Optionally supply the old cross-review SHA-256, including the embedded comparison digest from a measurement package. Do not use the full package or calibration digest. Approve both pinned reads and separately approve any conversion. Intervals include the first joint event and exclude the first switch or withdrawal ending that interval. Restoration opens a new interval. The UI shows the last 20 intervals and 40 changes. The CLI lists all relevant events in that study.

新来源需另行授权核查。锁定值的冲突和是否在用分别显示。摘要不同先核对左右顺序、版本、键及计算方法，本次不开放新导出。摘要相同也无法证明签发时间、研究归属、当前授权、校准或科学真实性。原报告与撤回历史不变。完整测量包未加密，含未选列和元数据，不能视为匿名。

Recheck newer sources separately. A pinned claim may conflict even while active. A digest mismatch blocks new export in this comparison. Check side order, versions, key and recipe. Identical content cannot prove issue date, study identity, current permission, calibration or scientific validity. No ledger history is appended to the review. Full measurement packages are unencrypted and linkable, including unused columns and metadata.

## 校准版本时间线 / Calibration history

按上面的测量包格式准备双行校准 CSV。把它作为单独的合成来源导入同一研究。替换时从其他目录选取同名修订文件，保留旧原件。文件页可以明确切回某版。选两条统计声明、唯一键和当前校准文件，另行批准读取同名合成 CSV 的所有版本。最多 16 版，每份校准记录限 ASCII 4096 字节。可填旧**完整测量包**摘要，按所选左右顺序、键和记录重建匹配。确认换算时必须保留同一组参数。

Import the two-row calibration CSV described above as its own synthetic source in the same study. Keep old files and import same-name replacements from separate folders. To switch back, make an earlier revision current in Files. Choose two recorded claims, a unique key and the active calibration file. Approve all synthetic CSV versions with that name (up to 16, each ASCII up to 4096 bytes). Optionally supply the **full measurement package** digest. Keep the same arguments when confirming conversion.

```sh
python -I -B launch.py reconcile --data-dir WORKSPACE --study 1 --left 3 --right 5 --key-column 1 --approve --calibration-file 9 --approve-calibrations --prior-package DIGEST
```

若返回换算预览，核对规则后再加 `--confirm-conversion SHA256`。示例编号应换成本库编号。时间线模式只读，不下载。核对结果在 `history.calibrations`，区间末端不包含结束事件。首次导入前显示缺失，声明撤回或来源切换后应分别检查依赖状态和锁定版本的校准状态。测量日有效期含首尾，容差含等号。日期变化基准优先取旧包匹配记录，否则取首份绑定相符的记录。无匹配时核对来源字节、版本、单位、键、校准换行和左右顺序。相同字节可匹配多版，不能推断报告生成时刻。

Replace example IDs with local ones. For a conversion preview inspect the rule before adding `--confirm-conversion SHA256`. This read-only mode has no download. In `history.calibrations`, intervals exclude the end event. Missing evidence before import, withdrawal and changed sources must be read separately from the pinned calibration checks. Validity dates and tolerances include both endpoints. Date changes use the first prior-package match, otherwise the first correctly bound record. If no match, check original bytes, versions, units, key, line endings and side order. Identical copies can match multiple revisions. The ledger cannot establish issuance time.

校准依据由用户选择，不自动推断来源或证书真伪。完整包未加密、可关联，下载后不能召回。离线复算不证明当前授权或科学真实性。Calibration selection is manual. No certificate authentication, automatic correction or sharing. Full packages are unencrypted, linkable and cannot be recalled. Replay cannot establish current permission or scientific validity.

## Renewal

**重新审核**　在同一研究的统计图中选择旧声明对、稳定键及相应校准历史。先用单包复验核对旧文件与另存的摘要，再按摘要重建历史版本。核对撤回记录、有效期和容差后选择重审，按原方向选择两条启用的后续声明与新版校准表。确认键、单位和换算，逐侧查看原件摘要、数值、声明与校准变化。撤回或再次启用之后请重新预览。校准检查依据所填测量日期，不会校正数据。

分别批准差异和完整包范围后才会下载独立文件。取消不产生新包。保留旧包和两份独立摘要，浏览器另存时不要手动覆盖。完整包未加密，原表包括未选列、校准记录和精确结果均可关联。审批仅对本次操作有效，下载后不能召回。两个包各自使用旧格式，不含签名、审批历史或父包指针。

**Review a revision** · Verify the original file against a separately retained digest first. In one study, select the historical claims, keys and calibration history, reconstruct the prior digest and inspect withdrawals and check failures. Review active successors in the same order with the revised calibration. Confirm conversion and compare source hashes, values, claims and checks. Preview again after any status change. Checks use supplied measurement dates and never correct readings.

Approve differences and full contents separately. Cancel to leave both the study and prior file untouched. Save under a fresh name and retain both hashes separately. Each unencrypted v1 package includes both originals with unselected columns, checks and exact results. It is linkable and cannot be recalled. Approval is local to this operation. Neither package embeds a signature, approval log or parent link.

```
python launch.py check-lab new.json --expect-sha256 NEW_HASH --approve --previous old.json --previous-sha256 OLD_HASH --approve-previous
```

离线命令逐包重算，按列位置、格式、方法和单位比较。请另核对字段含义与样本身份。Offline comparison checks positions, formats, methods and units after separate replays. Confirm field meaning independently. No proof of common lineage, sample identity, current permission or scientific validity. 程序回退不保证归档降级。Retain the newer reader for new study archives.

## Report links · 独立关系记录

Protocol v1. One directed edge per file. Keep these files apart from the two unmodified v1 packages. To follow multiple edges match the entire child package SHA-256 to the next parent. A fork is possible. No claim of completeness, authorship or time ordering beyond local event numbers.

重审另存前自愿选择关系记录，默认关闭。另存新包后单独预览、确认，取消不保存关系文件。每个文件只描述一条有向关系，按完整包摘要串联，允许分叉。不得据此断言历史完整。请另存关系文件的独立 SHA-256。

* verid-report-link/1 · Parent and child package digests in order, canonical report and calibration digests, ordered source hashes and file versions. No values, original bytes, names, paths, user identities, dates or local events. 摘要可关联，无法匿名。
* verid-local-link/1 · Includes that edge plus the study revision, ordered claim event numbers, withdrawals and restorations at that point. Keep private. 仅反映本地记录，不能核实当前权限、签发或真实性。无签名，不修改研究事件。

Canonical UTF-8 JSON with sorted keys and no whitespace. Verify using an independently retained digest. Missing packages yield partial results. Only supplied and authorized packages are replayed. Both are required for numeric comparison. Local history is a snapshot assertion, never reconstructed from an offline pair. A substituted edge and matching substituted digest cannot establish origin.

审查页可只读检查关系文件。只有摘要时不复算，只有一包时仅复算该包。提供两包才显示变化量。若父包缺失，向授权保管人核对独立摘要和原文件，不用新包补造。完整包未加密，含未选列，下载后无法召回。

```
python launch.py check-link link.json --expect-sha256 LINK_HASH --approve
python launch.py check-link link.json --expect-sha256 LINK_HASH --approve --parent old.json --child new.json --approve-originals
```

### Ordered links / 按顺序核对多次修订

```
python launch.py check-chain --approve --edge first.json FIRST_HASH --edge second.json SECOND_HASH
```

Provide 1–32 independently anchored files, oldest first. Each child must match the next parent across all node fields. An error suffix identifies the first mismatched edge, counting from one. Repeated package bytes are flagged. Branches can be inspected separately. This command does not read packages or check the local event sequence against a database. For arithmetic, run check-link on each pair with authorized packages.

按顺序指定最多 32 份关系文件和独立摘要。相邻两条必须完整匹配中间节点的全部字段，错链编号从 1 开始。重复出现同一包会提示，分叉请分别核对。不会自动读取原件或历史库。每个关系文件限 32 KiB，本地索引过长时选最小记录。私有索引仅含所选声明保存、撤回和恢复事件号，按事件先后交替记录，不含个人、理由或时间戳。更换索引和摘要、遗漏整段历史或伪造本地事件无法仅凭离线记录排除。

### Revision branches / 审阅修订分支

In Audit, choose **Review revision branches**. Select one link per relationship and paste one independently kept SHA-256 per line. Order does not matter. Start without packages. A shared parent can have multiple children. Repeated report digests with distinct calibration digests are visible even without measurements. No numerical replay or calibration verdict is possible from those hashes. A root means only that its parent is absent from this selection.

在审查页选择“审阅修订分支”，每条关系选一份文件，另填各自独立保管的 SHA-256，顺序不限。先不选完整包。首节点只表示所选记录中没有它的上游。R 编号按本次选择和摘要排序，可能变化，复核请展开完整摘要。相同报告摘要与不同校准摘要可以同时成立。摘要可关联，不能证明来源、样本身份、签发或历史完整性。

To recompute, separately authorize selected unencrypted synthetic packages (including unused cells and metadata). Only edges with both packages have a numeric change. Local claim events are unverified snapshots attached to individual links. The same claim may be restored in one snapshot and withdrawn in another. No database is opened for graph verification. Preserve the originals. Nothing is saved, merged or sent outside the local session by the viewer.

需复算时另行选包并批准读取。完整包未加密，含未选列与元数据。仅相邻两包齐全时计算变化。撤回和恢复仅表示每条关系所附本地快照，不代表当前授权。审阅不会保存、合并或删除历史。若重复、断开、环路、版本冲突或多父合流，停止拼接。补齐关系或按路径分别核对，勿删原件。最多 32 条关系，8 个完整包，每份 3 MiB，合计 6 MiB。

```
python launch.py check-tree --approve --edge AB.json HASH_AB --edge AC.json HASH_AC --edge CD.json HASH_CD
python launch.py check-tree --approve --edge AB.json HASH_AB --edge AC.json HASH_AC --edge CD.json HASH_CD --package A.json --package B.json --package C.json --package D.json --approve-originals
```

The CLI matches the set of hashes to the set of files. It does not authenticate individual filenames. In the synthetic example A → B and A → C both change the variance difference by −32/9 cm². Only B is outside its left calibration window. C → D changes it by 50/9 cm². With A absent only C → D can be compared. An older 0.1.13 reader replays the individual v1 files but has no tree command.

## Minimal measurement review

**Sender** · In an active two-source comparison, review the mapping and conversion and open the report preview. Choose **Export selected flags only**, select at least one question and approve local processing of the two synthetic originals and bound calibration CSV. Inspect the entire JSON before approving a separate download. Cancel to create no record. No full package download is required. Keep originals and calibration locally. If needed, separately approve a private full package and retain its independent SHA-256.

**发送方**　在当前两来源核对中确认键和换算，进入双来源报告预览，选择「只导出所选判断」。默认全不选。选择至少一项并批准本地核对合成原件与校准 CSV。逐字核对 JSON 后单独批准另存。可取消，不必先下载完整包。原件和校准留在本地。需要完整复算时另行授权保存完整包和独立摘要。

| Field | True means | 未选时 |
| --- | --- | --- |
| rows_differ | Key sets differ or at least one paired reading differs after alignment / 键集合或换算后的配对值有差异 | 不披露 |
| statistic_differs | Exact aligned statistics differ / 换算后的统计量不相等 | 不披露 |
| calibration_warning | At least one check outside its window or tolerance / 至少一侧超期或超差 | 不披露 |

**Recipient** · Audit → Check minimal record. Use the separately retained record digest. With only the record, Verid checks canonical bytes and schema. An omitted flag is unknown. To compare flags, select a separately authorized complete package and supply its own digest. Any file or digest replacement requires renewed approval. Even a match cannot establish which package produced the record. An old download cannot be recalled or establish current consent.

**接收方**　在审查页选择「核对精简记录」，提供独立保管的记录摘要。仅有记录时只核对格式和摘要，未披露不表示否。另选获授权的完整包并输入完整包摘要才能重算比对。更换文件或摘要须重新确认。相同判断可能来自不同包，无法据此核实身份、来源、签发、科学真实性或当前权限。旧下载无法召回。

```
python launch.py check-brief brief.json --expect-sha256 BRIEF_HASH --approve
python launch.py check-brief brief.json --expect-sha256 BRIEF_HASH --approve --package local.json --package-sha256 FULL_HASH --approve-originals
```

The record contains only a format marker and selected booleans. No original bytes, metadata, source hashes, identifiers, keys, rows, values, units, dates, history or local paths. No anonymous or encrypted mode. Only 26 possible records exist. Treat the digest as sensitive too. Multiple exports can expose more in combination. Private v1 packages retain all original content, including unused columns and embedded paths. No automatic sharing. The 0.1.14 reader understands the full package only.

记录只含格式标记及所选布尔值，不带原件、元数据、来源摘要、标识、键、行、数值、单位、日期、历史或本地路径。仅 26 种组合，摘要同样敏感，多次披露可以拼接。两种文件均未加密，不保证匿名。完整包可提取全部未选列和嵌入路径，不自动共享。0.1.14 可逐包复算原有完整包，无法读取精简记录。

## Recipient inventory · 接收者可见清单

In **Check minimal record**, choose A and optionally B. Obtain each expected SHA-256 through an independently trusted channel. Approve local inspection. Read each question across both columns. A blank disclosure (withheld) tells you nothing about the answer. Disagreements may reflect different studies or revisions. Check them separately. Even all three matching answers cannot identify a report. Two different calibration windows can yield identical flags.

在“核对精简记录”中选择 A 和可选的 B，分别填入经独立可信渠道取得的 SHA-256，再批准本地核对。按行查看两份回答。未披露不能推断为否。回答不同可能涉及不同研究或版本，请分别核对。即使三项完全相符，也不能识别具体报告，例如调整校准有效期后全部判断都可能保持不变。

Replace SHA_A, SHA_B and SHA_P with actual digests. Omit `--compare-brief B.json SHA_B` for one record. The first command needs only Python and a trusted copy of the checker. It reports conflicts in JSON even on successful inspection. The last command requires separate authorization for every original in P. It refuses conflicting records and requires all disclosed answers to match the replay.

将 SHA_A、SHA_B、SHA_P 换成实际摘要。仅查一份时去掉 `--compare-brief B.json SHA_B`。首条只需 Python 和可信来源的检查脚本。成功读入后仍要检查 JSON 的 conflicts 字段。末条要求有权使用 P 内全部原件，回答互相冲突时拒绝合并复算，每一项都必须与实际复算相符。

```sh
python -I -S -B tools/check-brief.py A.json --expect-sha256 SHA_A --approve --compare-brief B.json SHA_B
python -I -B launch.py check-brief A.json --expect-sha256 SHA_A --approve --compare-brief B.json SHA_B
python -I -B launch.py check-brief A.json --expect-sha256 SHA_A --approve --compare-brief B.json SHA_B --package P.json --package-sha256 SHA_P --approve-originals
```

Keep console output, filenames and digests private. A supplied digest checks bytes only. Its source, current permission, scientific validity and shared origin remain unverified. File replacement clears approval in the UI. Withdrawal cannot recall downloads. No automatic transmission. Device encryption protects offline storage only while locked. For transfer consider a separately managed, vetted recipient-encrypted container. Verid implements neither protection and both JSON formats are plaintext.

终端结果、文件名、摘要与外部精确统计均可能关联研究。所给摘要仅核对字节，来源、当前权限、科学真实性及是否同源均未证实。换文件后需重新勾选。撤回不能召回既有下载。程序不自动发送。设备加密仅在锁定时保护离线存储，传递时可独立评估由接收方管理、经过审查的加密容器。Verid 未实现这些保护，两种 JSON 都是明文。

### 共同键与样本更替 / Shared keys and turnover (development)

选择换版影响试算的对照版本和稳定键，核实单位后授权。检查原件摘要、列号、键配对行号与全表统计。只有两版均可复算且键配对有效时才解释差值。先在原版仅保留共同键，再换成对照版共同键数值，最后加入对照版独有行。每一步按声明的原方法重新计算，后一值减前一值。共同键的均值和总体方差分母为 n，样本方差为 n−1。共同键为零或样本方差只有一个共同键时不拆解。无效数值阻止整列试算，空白与不支持的数字按解析后的表格行号显示。NA 仅说明不符合数字规则，具体含义须研究者核实。不会补零、删行后出结论或采用公式缓存。

With an explicitly chosen key, inspect the version hashes and pairs first. The local `cohort` result follows one ordered path from the full original to its shared rows, then the comparison's shared rows and finally the full comparison. The three signed differences `remove`, `paired`, `add` sum exactly to the full delta. Their allocation depends on order. These are descriptive changes. Equal keys cannot establish identity or causality. Check `blocked`, `mapping.reason` and `cohort.reason` before interpreting terms. Blank cells and unsupported tokens block calculation, with parsed row positions in `invalid_rows`. A numeric sentinel such as −999 cannot be inferred to represent missingness. Check the data dictionary separately.

合成例以 cm 为假设单位。原版 A=18、B=20、C=22，对照 C=30、A=18、D=24。总体方差依次为 8/3、4、36、24 cm²，全表差 64/3 cm²。若对照改为 C=20、A=18、D=22，三段分别为 4/3、−3、5/3，总差为零。配对键和单位的真实含义仍需核实。数值型缺失码可能被当作数字。

The v1 report bytes and disclosure scope are unchanged. The breakdown is recomputed locally by `check-impact` with both approved originals. The report alone cannot establish the intermediate values. Opening or cancelling a trial does not change the active source. An earlier download survives withdrawal. Hashes and exact statistics are linkable. No automatic upload. To exercise the synthetic two-workspace flow on Windows set `$env:VERID_IMPACT='cohort'` in a temporary shell and run `node tools/stat-ledger.mjs`.

### 换序复核 / Checking order sensitivity

在「全表差值拆解」展开「比较六种顺序」。主视图保留移除旧版独有行、更新共同键、加入新版独有行的顺序。每条路径都从旧版完整表开始，每步只做一个操作。所有中间行集均为数学假设，不写回文件或证据图。只有共同键足够计算时才展示六条路径。即使某个其他顺序暂时有足够行，仍不为共同键不足的声明选择性展示结果。

For valid paired trials, inspect `order_check.paths` in the local CLI result. Each step gives its action, row count, divisor, resulting value and signed change from the preceding state. Compare the same named action across all six permutations. `sensitive` lists actions whose increments differ. The sum telescopes to the full delta on every path. Even means can be order-sensitive when denominators change. The six orders concern three grouped operations, not permutations of individual observations. No path establishes independent causal effects, real identities or correct units.

| 顺序 / Order | 第一步 / First | 第二步 / Second | 第三步 / Third | 总差 / Total |
|---|---:|---:|---:|---:|
| 移除 → 更新 → 加入 / remove → update → add | 4/3 | 32 | −12 | 64/3 |
| 加入 → 更新 → 移除 / add → update → remove | 7/3 | 16 | 3 | 64/3 |

上例总体方差的第二条路径依次为 8/3、5、21、24，分母为 3、4、4、3。总差为零的另一例中，更新步骤从 −3 变为 −3/4。分项不随顺序变化也不能证明底层记录未变，仍应检查行号。离线复验必须另行批准两份原件。旧版报告不包含这些中间量。

To check independently, sum squared pairwise differences over ordered pairs and divide by twice the row count times the variance divisor. The tests use this alternative identity for synthetic CSV and XLSX. The report alone carries no path values.
