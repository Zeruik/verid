# Two-statistic provenance / 两项统计的依赖清单

Verid 0.1.17 · Profile 1. Back up before upgrading. The 0.1.16 reader rejects 0.1.17 study ZIPs. / 升级前备份。0.1.16 拒读 0.1.17 研究 ZIP，回退程序不会降级数据。

## Local walkthrough / 本地操作

Save the following synthetic UTF-8 CSV with LF endings and a final newline. Import it as synthetic in a new local study. On column 2 choose cm and save two claims using **Record** after each calculation. Claim mean 20 and population variance 3. Reopen read-only. In the graph select either Z node, choose **Two-statistic manifest** and explicitly select the other claim.

将下表保存为 UTF-8 合成 CSV，使用 LF，末行换行。导入空研究，在第二列选 cm，分别记录均值 20 与总体方差 3。只读重开，在证据图选择一项 Z 声明，点“两项依赖清单”，明确选择另一项。仅接受当前同一合成 CSV/XLSX、同一列及单位、两种不同算法、两项均有效。冲突可保留。撤销、换版或预览后研究发生变更时，需重新审查。

```csv
site,length,notes
A,18,omit-A
B,20,omit-B
C,22,omit-C
```

The sender can check (18 + 20 + 22) / 3 = 20 cm. The squared deviations give (4 + 0 + 4) / 3 = 8/3 cm², contradicting 3. With sample variance the divisor would be 2. The manifest alone cannot reconstruct those rows.

发送方可用原件核对均值 20 cm，总体方差为 (4 + 0 + 4) / 3 = 8/3 cm²，与声明 3 冲突。样本方差的分母则是 2。接收方不能从清单恢复这些行。

| Selection / 选择 | Recipient sees / 接收方可见 |
|---|---|
| Default / 默认 | Synthetic source type, two versioned methods, document IDs and edges / 合成来源类型、算法版本、文档内标识及依赖 |
| Source / 来源 | Adds original byte SHA-256, file version and one-based column / 另含原件字节摘要、文件版本和列序号 |
| Numbers / 数值 | Adds n, declared unit, powers, divisors, exact fractions, statements and verdicts / 另含行数、声明单位、幂、分母、精确值、声明及判定 |
| Both / 两项都选 | Union of these fields / 合并上述字段 |

Approve local parsing and preview. Inspect the exact bytes and retain the **manifest** SHA-256 separately. Cancel to save nothing. Confirm again to recheck and save locally. Changing choices clears approval. No automatic sharing. The optional **original** hash covers the entire file including excluded columns. Neither hash authenticates a person or proves permission. Even methods or aggregates may identify a study. Revocation cannot recall a saved copy.

批准本地读取并检查明文预览，另行保管**清单摘要**。取消不下载，再次批准后重新核对并本地另存。修改选择清除授权。无自动分享。可选的**原件摘要**覆盖整份文件，包括未选列。清单不嵌入行值、文件名、路径、备注或审批历史。精确数值可能透露个体数据，小样本、算法和摘要可关联。下载无法召回。完整测量包仍为明文且包含原件。

## Independent reader / 独立读取

Copy just the trusted reader and selected manifest to a local Python 3.11+ environment. No Verid installation, database, remote contexts, registry or network required. Replace DIGEST with the separately trusted lowercase manifest SHA-256. Omit the flag for structural review only.

只需可信读取脚本和所选清单。将 DIGEST 替换为通过独立可信途径取得的小写清单摘要。省略该选项时仅核结构与内部一致性。

```text
python -I -B verid/lineage_reader.py verid-lineage.jsonld --expect-sha256 DIGEST
```

Exit 0 reports nine directed edges and disclosed fields. Exit 1 rejects unreadable, unsupported or inconsistent profiles. Exit 2 indicates digest mismatch. A consistent rewrite with a replacement hash can pass without a trusted anchor. A file hash alone cannot resolve version authority, the accuracy of a declared unit or current consent. Independent replay needs separate permission, original data and method details.

退出码 0 列出九条有向关系及可见字段，1 表示不可读、不支持或内部不一致，2 表示摘要不符。没有可信外部摘要，重写内容后同步重算摘要可能通过。读取器不能证明签发、单位正确、科学真实性或当前授权。独立复算需要另获授权的原件和方法资料。

## Recipient workspace / 接收方工作区

From Audit, choose **Inspect two-statistic manifest**. Select the manifest and enter its independently obtained SHA-256. Approve inspection only. The standalone reader above remains a single standard-library file. The old tools/check-lineage.py command also works inside the source tree.

在审计历史选择“核对两项依赖清单”，选择文件并另填可信清单摘要。首次批准只读清单。独立读取可单独复制 verid/lineage_reader.py，旧命令在完整源码树中仍可用。

- “Withheld” means the sender omitted a field group. “Unknown” concerns the current state of a study outside the manifest. A match or conflict here is a recorded assessment. An internally consistent rewrite with a replacement digest can mislead a recipient who has no trusted digest.
- “未披露”表示清单不含该组字段。“未知”表示无法从下载文件判断当前状态。核对清单后看到的判定仍来自清单。没有可信外部摘要时，内容和摘要同时被替换可能无法察觉。
- Only when both groups are present, choose a separately authorized synthetic CSV/XLSX. Approve again to verify its entire byte digest and recompute both statistics with the local parser. Changing the selection clears approval. A differing note alone changes identity. Reproducing a conflict leaves it a conflict. The unit is declared, never inferred from a file.
- 只有两组均披露时才可另选已获授权的合成原件。重新批准后核对全文件摘要并用当前解析器复算两项统计。更换选择清除批准。即使只有备注不同也会拒绝。复算成功可能仍与声明冲突，单位仅来自声明。
- This read-only inspection cannot determine pairing or changes across versions. Use the [two-version workflow](REVIEW-WALKTHROUGH.md) with both originals for that. It creates no ZIP verification attempt, approval event or success receipt and never turns a prior incomplete attempt into a success.
- 当前只读核对不处理跨版本配对或变化，需另选两版原件进入版本差异流程。不会写入 ZIP 复算尝试、审批事件或成功回执，也不会改变此前未完成的尝试。

## Mapping and limits / 映射与限制

- [W3C JSON-LD 1.1 expanded form](https://www.w3.org/TR/json-ld11/#expanded-document-form) with absolute IRIs, no context. The versioned Verid namespace ends in /ns/lineage/1#. IDs are UUID URNs with role fragments. They persist across preview, approval and reopening the saved file. Fresh previews use fresh IDs. Joining by role across manifests is invalid.
- [W3C PROV-O](https://www.w3.org/TR/prov-o/) Entity for the synthetic input, shared column, results and assessments. The column wasDerivedFrom the input. Each Activity used the column. Each result wasGeneratedBy its calculation and wasDerivedFrom the column. Each assessment wasDerivedFrom its result. The assessment compares the recorded assertion with the result. No assertion of independent issuance or execution time.
- Verid literals are strings. Exact quantities use reduced rational notation. Percentage variance uses squared percentage points. The local reader accepts only the writer's compact sorted-key JSON up to 32 KiB. Unknown fields, duplicate properties, swapped or missing references and other profiles fail closed. An RDF-equivalent reserialization can fail this byte profile. No RDF canonicalization, external validator or standard certification is implied.
- [RO-Crate 1.1 root dataset](https://www.researchobject.org/ro-crate/specification/1.1/root-data-entity.html) carries publication metadata. This private selection supplies no publication date or license. For full archive conventions see [Interchange](INTERCHANGE.md). Do not add fabricated metadata to make a private manifest appear published.

采用展开式 JSON-LD 和 PROV-O 词汇的 Verid 受限映射。每次新预览生成新标识，文档内角色稳定，不能跨文档按同名角色认定同源。共享列来自合成原件，两次计算分别使用该列，结果关联计算与输入，判定关联对应结果。没有签发或时间证明。读取器只接受特定字节格式，不保证等价重排后仍可通过。未做第三方 RDF 互操作认证。这里不生成 RO-Crate，也不虚构发布日期或许可。

## Explicit graph contract / 显式图核对表

Profile 1 uses the [JSON-LD 1.1 expanded form](https://www.w3.org/TR/json-ld11/#expanded-document-form) and the unqualified [PROV-O starting points](https://www.w3.org/TR/prov-o/#description-starting-point-terms). For a future independent comparison use [JSON-LD 1.1 to RDF](https://www.w3.org/TR/json-ld11-api/#deserialize-json-ld-to-rdf-algorithm) on the supplied bytes. No processor was installed or run for this milestone.

Each subject is `urn:uuid:<document UUIDv4>#<role>`. Preserve the full IRI across tools. The two types are the PROV class below and the application class `https://zeruik.github.io/verid/ns/lineage/1#<role>`. In this table M is one of mean, population or sample, repeated for exactly two different methods. P denotes `http://www.w3.org/ns/prov#`. Read each row from subject to object.

| Subject role | PROV class | Directed predicates and objects | Local string fields |
|---|---|---|---|
| synthetic | Entity | none | source option adds sha256, version |
| column | Entity | P:wasDerivedFrom → synthetic | source adds columnIndex, numbers add unit and rows |
| MCalculation | Activity | P:used → column | recipe, always |
| MResult | Entity | P:wasGeneratedBy → MCalculation and P:wasDerivedFrom → column | numbers add exact, power and divisor |
| MAssessment | Entity | P:wasDerivedFrom → MResult | numbers add stated and verdict |

Expected explicit default graph only, without entailment. Eight subjects, sixteen type statements, nine dependency edges and two recipe literals give 27 triples. Source only gives 30, numbers only 39, both 42. These are **expected counts** derived from the expanded JSON. Compare full triples, including directions, types and literal strings. Counts alone cannot catch a swapped assessment. No blank nodes, named graphs, agents, qualified roles, attribution, time, signatures, license, approval state, or executable formula semantics. A recipe string names a Verid method. A generic processor cannot infer a variance algorithm from it.

待验流程只使用可信、已获授权的本地通用处理器。先检查合成文件字节和独立摘要，在断网且禁用远程文档加载的环境中以内存数据输入。严禁加载上下文、解析网址或读取其他文件。若不能阻断加载，停止验证。对四种选项逐一比对完整三元组集合、原件字节摘要和未披露谓词，记录工具版本与配置。再用交换两项判定目标的反例，确认普通 RDF 解析即使成功，应用约束也必须拒绝。禁止从 RDF 重排结果推定原字节摘要一致。目前仅验证自有受限格式。标识在同一文档内稳定，角色、摘要或计算相同均不能证明跨文档同一观察。

If a second writer changes even an unused note before save, the local revision check refuses the old preview at confirmation. Close, refresh, review the current version and record new claims explicitly. No background monitoring or revocation of earlier downloads.

即使只改未使用的备注，确认保存时也会检查研究版本。若已换版，旧批准、预览与摘要被清除，保存停用。关闭后刷新，核对新版本并重新记录两项声明。没有后台监控，也不能召回旧下载。

## Interrupted recipient checks / 接收方等待中断

Cancel or Escape stops waiting for a manifest inspection or original replay. After 15 seconds the page treats an outstanding result as unknown. This is a local waiting budget, not a server deadline. It cannot force a blocked renderer to repaint or prove that a worker stopped. Check the launcher before explicitly approving a new read. A late reply must not replace the current review. There is no automatic retry.

接收方核对清单或复算原件时，取消或 Esc 可停止本次等待。超过 15 秒未取得完整结果时显示未知。该时限只约束页面等待，浏览器主线程卡住时提示可能延迟。先检查启动窗口和本地服务，再决定是否重新授权。不会自动重试，也不能据此断言服务已停止。

The last five attempts in this page keep only stage labels and elapsed milliseconds in memory. Reopen the dialog in the same page to review them. Reloading clears them. Read completion refers to browser file bytes. Response headers do not establish that the application consumed the reply. Browser automation timeouts are separate. No receipt or ZIP attempt log is created.

同一页面重开对话框可查看最近五次等待，刷新即清空。仅在内存保留阶段名称和本次耗时，不记录文件名、路径、摘要或内容。读取完成指浏览器已读入文件字节。收到响应头仍不能说明页面取得完整结果。自动化命令超时另算。此记录不写 ZIP 尝试日志，不是成功回执。
## Development only · Two inputs and three claims / 开发分支限定的两表三项

After 0.1.17, the graph picker may add one active claim B from another current synthetic table in the same study. A still consists of two distinct methods on one pinned column. Both tables must declare the same input unit and have different byte digests. Each original is parsed once per check. No cross-study joins, conversions, row pairing or pooling. Different bytes do not establish independent samples.

在同一研究的 A 表选一项声明，再选相同列的另一种算法，可加选 B 表的一项有效声明。A 共享一次原件解析，B 单独解析。仅接受两份不同字节的当前合成表，输入单位须一致。不跨研究、不配对样本、不合并总体、不自动换算。字节不同也可能只是备注不同。

Select the two disclosure groups independently for A and B. Approve B and then the complete preview. Review exact plaintext before local save. With no B selected the original single-table format remains available. A dual download is a Verid JSON object with exactly format = verid-two-tables/1, A and B. Each array uses a separate document UUID and the restricted vocabulary above. A has eight nodes and nine edges. B has five nodes and five edges. The wrapper is not a standard JSON-LD document. The 0.1.17 reader cannot inspect this wrapper.

A、B 的摘要和精确值各自默认关闭。批准 B 后再确认预览，核对明文后本地另存。不选 B 仍输出原两项格式。新文件 verid-two-tables.json 为自有封装，A、B 使用互不相同的文档标识。0.1.17 读取器不能打开此封装。审计历史中选择清单，填入独立可信摘要。只对同时披露来源和数值的组开放原件复算。选择一组及其原件并批准，复算另一组需重开清单重新批准。不披露时无法由接收者确认两表单位或身份。当前授权、抽样关系与真实性未知。

Synthetic check / 合成例：A uses the CSV above with mean 20 and population variance 8/3 against 3. For B use the second column below, cm, sample variance stated as 8. The squared deviations sum to 18 so the result is 9 with divisor 2. B 的声明与结果冲突。未选备注不写入清单，但会影响整份文件摘要。清单可关联且下载后不可召回。

```csv
station,span,memo
R,9,omit-one
S,15,omit-two
T,12,omit-three
```

### CSV + XLSX · Local key check / 本机键集合检查

Keep the CSV above. For B, make an ordinary synthetic XLSX with one sheet, columns memo, site, span, other. Put (C,18), (A,22), (B,20) in columns 2–3. Use cm. Record sample variance 8. In the A graph select the two original claims and B. Enter key columns 1 and 2. Review source and numeric disclosures separately for each group. Changing keys clears both approvals. After a workbook revision reselect its current version and record the new claim.

A 仍使用上面的 CSV。B 为单工作表 XLSX，列依次为 memo、site、span、other。第 2、3 列填 (C,18)、(A,22)、(B,20)，单位 cm，声明样本方差 8。在 A 证据图选同列两项及 B，键列分别填 1、2。逐组选择摘要和数值披露，改键后重新批准。若 B 换版，重选当前版本并记录新声明。

The optional check requires matching unique headers, nonempty unambiguous unique keys, identical sets and non-measurement columns. Both blank leaves the relationship unknown. The key columns, key values and check result stay out of the download. Matching sets say nothing about identity or even value agreement by key. A has mean 20 and population variance 8/3. B has sample variance 4. All three sites have different readings across these two tables. Use the separate row comparison for a paired review.

两列键须同名且表头唯一，不得选测量列。空键、重键、易混拼写或集合不一致会阻止本次检查。两列均不填时关系未知。下载不含键列号、键值或检查结果。A 均值 20、总体方差 8/3，B 样本方差 4。两表读数集合相同，但按键逐项对照三处都不同。需核对逐行差异时另用跨来源核对。该自有封装不适用于 0.1.17，未验证通用 RDF 互操作。

### Reopen and switch / 重开与切组

The reader labels the original single-table array verid-lineage/1 using its versioned vocabulary. This is a display label, not a new property in old files. Verid 0.1.17 can read this array but rejects verid-two-tables/1. The latter is a custom JSON wrapper, not an RDF or RO-Crate export. A future version must be rejected even with a matching external digest.

单表旧清单按词汇版本显示为 verid-lineage/1，不改文件。0.1.17 只支持旧清单，拒绝两表封装。重开 verid-two-tables/1 后先看来源组、版号、列号和完整摘要。选择框的摘要前缀仅便于辨认。A 切到 B 会清空已选原件与批准，复算结果只对应当前组。若未披露摘要或数值，该组只能查看清单。关闭后重开需要重新选择和批准。未知版本即使摘要相符也应拒绝。
