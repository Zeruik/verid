# Interchange · 证据交换

A Verid ZIP captures one study at a selected revision. Verify the intact ZIP with a trusted installation, then read `START.txt`. Never execute code from an archive. The primary contract is `verid-evidence/1`, versioned separately from the ledger and the application. Verid assigns relative paths to originals. Uploaded names remain metadata.

先用可信安装核验完整 ZIP，再读 `START.txt`。每个包只含一项研究在指定修订时的快照。交换契约 `verid-evidence/1`、数据库与软件各自管理版本。原件路径由系统编号生成，上传时的文件名只保存在元数据中。切勿执行包内代码。

| File | Purpose and boundary / 范围 |
| --- | --- |
| manifest.json | SHA-256 and size of every other member. Check the whole ZIP against a separately obtained digest. 摘要不能替代外部签名。 |
| events.json | Selected study only. Retains sequence and previous hash anchors. Gaps may represent another study. 不导出其他项目的正文。 |
| evidence.json | Rebuilt state with cited versions, claims, units, notes, failed and completed runs, checks and a typed graph. 关系记录区分“拟核对”“已核对”和“不可比”。 |
| originals, previews | Exact file bytes and restricted parsed views. Only the former is the original. 文本预览可能不完整。 |
| sources, runs | Code snapshots by digest, per-run environment, exact and displayed numbers, sensitivity and chart. 导入附件没有执行权限。 |
| report.html | Offline HTML with local links to originals by ID, previews, runs and metadata. 原始声明、现值、单位、精确结果和复核意见分列或分段显示。 |
| ro-crate-metadata.json | JSON-LD mapping to a Dataset, File, SoftwareApplication, Person role and CreateAction with inputs, output files and times. 声明直接引用来源，比较节点另列。 |
| provenance.provn | PROV-N subset for entity, activity, agent, usage, generation, association and derivation. No user free text is interpolated into the syntax. |

## Reproduce the checks · 复验

From a trusted source checkout, choose a fresh data directory and ZIP name for each new study. The first command runs the built-in synthetic analysis once. The last two commands authorize analysis of synthetic fixtures with installed code. On Windows, `py -3.12` can replace `python`. On Linux, use `python3`.

在可信源码根目录运行，重新生成时请用新的数据目录和输出路径。首条命令授权内建合成案例，最后两条分别执行受信任代码重放与合成测试。仅想查看现有包时，先运行不带重放参数的核验命令。

```sh
python -B -m verid sample --approve --data-dir .work/interchange/demo-db .work/interchange/demo.zip
python -B -m verid verify .work/interchange/demo.zip
python -I -B tools/interop_check.py .work/interchange/demo.zip
python -B -m verid verify .work/interchange/demo.zip --replay
python -B -m unittest tests.test_interchange -v
```

`tools/interop_check.py` uses only the Python standard library. It reads one generated ZIP in memory, checks its inventory and digests, then compares the native graph, flattened crate references, a restricted PROV-N grammar and the local links and cells in the static report. It never imports Verid or archive code, extracts members, resolves contexts or fetches URLs. Success prints counts and the ZIP digest. Failure returns a nonzero exit status and a check code. Treat this as a second reader for generated examples. Use the trusted application to validate incoming packages and recheck the arithmetic.

独立读取器只核对本项目导出子集，成功时返回节点数、关系数和整包摘要，失败时返回非零退出码和检查项。它没有完整解析 JSON-LD 或 PROV-N，也未做第三方在线验证。收件前须经可信渠道取得整包摘要并核对。包内摘要无法证明发布者身份、来源真实性或原件许可。

## Mapping · 关系与边界

- The [descriptor and flattened graph](https://www.researchobject.org/ro-crate/specification/1.2/metadata.html) describe a [root dataset](https://www.researchobject.org/ro-crate/specification/1.2/root-data-entity.html) at `./`. Resolve relative IDs against a distinct base for each archive. The snapshot identifier derives from the selected study event digest. Its date uses the UTC date of that revision. The reviewer is a local role. `NOTICE.txt` points to the declared terms for each original.
- Every member except the descriptor has a [File entry](https://www.researchobject.org/ro-crate/specification/1.2/data-entities.html). The manifest covers the descriptor. The descriptor lists the manifest by ID, type and name only, avoiding a checksum cycle. Other file entries include size, media type and [SHA-256](https://schema.org/sha256).
- A claim uses [citation](https://schema.org/citation) for its current source and `about` for the selected dataset if present. A separate comparison uses [isBasedOn](https://schema.org/isBasedOn) for the claim and a current run’s metrics. This preserves conflicting assertions. Missing calibration is a requirement linked to its protocol. No placeholder original is created.
- A successful [CreateAction](https://www.researchobject.org/ro-crate/specification/1.2/provenance.html) links to input, software, local reviewer, time interval, metrics and chart. The metrics cite the input bytes and source files. The chart derives from the metrics. An environment record links back to the action. Failed attempts remain in the native records.
- PROV-N scopes all local names under the snapshot UUID. `v:fN` identifies an original, `v:rN` a run, `v:aN` code, `v:eN` the environment, `v:oN` results and `v:pN` the chart. Each `v:cN` identifies a claim **revision** and its source. Later revisions point to the preceding one using `prov:Revision`. A `v:kN` comparison derives from the current revision and its measured result. The crate keeps a stable claim number within each package.

每个包分别解析相对标识，不能直接合并不同包中同名的 `#claim7`。包内编号和 PROV-N 前缀共同把对象限定在所选快照。声明引用原件，比较项同时关联声明与实测结果，冲突不会被写成推导关系。只有成功运行会生成执行节点。缺原件时保留协议中的要求，不虚构原件。根数据集的 `datePublished` 采用所选修订的 UTC 日期。

## Design references

- The [RO-Crate 1.2 recommendation](https://www.researchobject.org/ro-crate/specification/1.2/) informs the descriptor, root dataset and relative file identifiers. Verid does not fetch JSON-LD contexts during local review.
- The [Process Run profile](https://www.researchobject.org/workflow-run-crate/profiles/process_run_crate/) informs the distinction between software and an observed execution. A fixed analysis call is not a workflow engine. The [Workflow Run profile](https://www.researchobject.org/workflow-run-crate/profiles/workflow_run_crate/) motivates a later explicit workflow mapping. Neither full profile conformance nor certification is claimed.
- [W3C PROV-DM](https://www.w3.org/TR/prov-dm/) and [PROV-N](https://www.w3.org/TR/prov-n/) inform entity, activity, agent and derivation records. Verid retains claim conflicts and human scope separately.
- [DataLad rerun](https://handbook.datalad.org/en/latest/basics/101-109-rerun.html) illustrates how a past operation can be revisited. [ReproZip](https://docs.reprozip.org/en/latest/) motivates capturing runtime dependencies. Verid implements its own fixed-input record and never replays arbitrary package commands.

## Interpretation

`verify` compares archive structure and contents, reconstructs the study graph and report, rechecks current-parser previews, and independently checks the five numeric measures, batches and leave-one-out results. Historical parser IDs are listed separately. `--replay` authorizes strict execution of installed matching code. `--replay-compatible` explicitly allows a subset and reports skipped IDs. No mode imports source from the archive.

这是局部映射，尚未取得第三方规范认证。核验命令会重建审查状态和报告，用独立算术校验五项度量、分批及逐条剔除结果。解析器不匹配时列出历史版本。严格重放要求代码和解析器版本一致；仅重放可兼容项时会列出跳过编号。所有重放均使用本机可信安装。

## Synthetic observations · 实测记录

In the development run, Windows CPython 3.12.10 created a sample ZIP. Ubuntu under WSL with CPython 3.12.3 read that same file with the independent reader and replayed it with the trusted source checkout. A separate study travelled in the reverse direction. Each receiving side reported the producer’s ZIP digest, one replayed run (R14), three conflicts and one missing requirement. The two studies have distinct timestamps and digests. The 11 interchange tests passed on both systems and on Windows CPython 3.14.7.

| Check | Fresh two-group sample | Revised synthetic study |
| --- | ---: | ---: |
| ZIP members / indexed files | 26 / 25 | 29 / 28 |
| Native nodes / edges | 17 / 25 | 24 / 30 |
| Crate nodes | 42 | 47 |
| PROV-N nodes / relations | 22 / 24 | 29 / 36 |
| Claims / revisions / successful runs | 5 / 5 / 1 | 6 / 7 / 2 |
| Report links | 23 | 29 |

这些数字来自开发阶段实际生成的合成包。测试先改动一条声明的出处，再插入一条缺少数据的声明并重算。替换输入后，旧运行保留原始指向，当前比较撤下。此时重导出同一研究第一次运行后的快照，与原 ZIP 逐字节一致。交错写入的另一研究正文未出现在包内。此结果限于同一导出器、同一快照，不能推及不同软件版本。早期开发包与当前报告结构可能不同，请保留其对应的可信核验器。

### Negative controls · 故障复测

- An early export indexed 24 of the 25 non-descriptor members, omitted direct claim citations and reused a local PROV prefix. The current regression cases cover manifest indexing, scope, revision links, empty studies and snapshots before a run.
- With checksums recomputed, changing C7’s source from the actual report to an existing CSV failed both checks. The independent reader returned `crate_claim_citation`. The trusted verifier returned `report_mismatch` when it rebuilt the expected files.
- An initial reader missed a change from 3 to 33 in the crate description. It now checks the revision, locator, metric, number, tolerance, unit and status. The test also mutates the HTML original unit, current claim and exact result separately.
- Additional fixtures reject duplicate or unreachable nodes, missing chart generation, dangling endpoints, an external link, inline event handlers and a weakened report policy. The tests keep deliberately malformed copies in memory.

反例会同步更新清单，避免只测出摘要过期。测试保留了实际发现的错链和数值漂移问题。人工转录、原件真实性与科研结论仍需人工审查。

### Offline walkthrough · 离线阅读

Only for the verified example you generated yourself, preserve relative paths when copying the HTML and linked JSON and PROV-N files into a fresh local directory. Open `report.html` with the browser’s offline mode enabled. Follow C7’s report link to F5, its result to R14 and R14’s input to F2. Open the preview and check 12 data rows starting with C01. The exact difference is 2 in `runs/14/metrics.json`. The footer links to the crate, events, evidence graph and checksums.

Windows Edge 158.0.4370.61 in headless offline emulation at 1280 × 900 followed these links and opened the 42-node metadata graph. In the revised fixture, markup in a claim appeared as literal text. No HTTP(S) or WebSocket requests from the page, script exceptions or browser security errors were observed. The first 390 × 844 layout split filenames across many lines. The updated table used 768 CSS pixels inside a scrolling region with a bilingual hint. Tab focused the region and right-arrow keys reached the last column without page-wide horizontal overflow.

仅针对自己生成且已核验的合成样例，保留链接相对路径后离线打开报告。沿 C7 → F5 和 C7 → R14 → F2 两条路径，分别检查原声明与输入。窄屏用 Tab 聚焦表格，按右方向键查看末列。这是 Windows 浏览器离线模拟，未验证物理断网、手机硬件、Linux 桌面浏览器或其他辅助技术。离线检查器无法替代浏览器安全隔离或第三方标准认证。

Development · [Two-statistic lineage](LINEAGE.md) is a separate opt-in metadata selection. It leaves the full ZIP, RO-Crate and PROV-N unchanged.
