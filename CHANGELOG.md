# Verid · Changes / 版本记录

## 0.1.18 · 合成图表核对 / Synthetic chart review

离线合成表图回执核对。保留旧版读档。[9a2d7dc 的托管 Windows x64 验收](https://github.com/Zeruik/verid/actions/runs/53218866351/job/164804508214)通过了从 0.1.17 到 0.1.18 候选的升级、回退及卸载保留工作区。
Offline synthetic chart review. Preserve prior archive reads. [Hosted Windows x64 checks for 9a2d7dc](https://github.com/Zeruik/verid/actions/runs/53218866351/job/164804508214) passed upgrade from 0.1.17 to the 0.1.18 candidate, rollback and workspace retention after uninstall.

## 0.1.17 · 两项声明的本地核对 / Local review of two claims

TechABJ · zeruik@qq.com

在证据图选择同一合成列的两项有效声明。默认仅列方法与依赖，原件摘要和精确数值分别选择，确认预览后本地另存。换版会阻止旧批准。接收方在审计历史中只读核对，两组均披露且另行批准原件才复算。等待可取消，超时结果未知，不自动重试。撤回无法召回旧下载。

Select two active claims on one synthetic column. Preview methods and dependencies, separately opt into source identification and exact numbers, then confirm local save. A changed revision blocks the old approval. Recipients can inspect in Audit and separately approve the matching original for replay when both groups are disclosed. Waiting is cancellable. Timeouts remain unknown without automatic retries. Withdrawal cannot recall downloads.

清单为可关联明文。Verid 自有读取器仅支持 JSON-LD / PROV-O 受限映射，未验证第三方 RDF 互操作。哈希及复算不能证明身份、单位、当前权限或科研真实性。升级前备份，程序回退不降级数据。0.1.16 无法读取新版研究 ZIP。历史间歇故障与首次 Edge 超时未归因，受控延迟不解释根因。未签名。Linux 浏览器仅虚拟 X11，ARM64 仅核心及安装入口。未验 Wayland、ARM 桌面或实体断电。

Manifests are plaintext and linkable. The Verid reader handles a restricted JSON-LD / PROV-O mapping. Third-party RDF interoperability is unverified. Hashes and replay cannot establish identity, units, current rights or scientific truth. Back up before upgrading. Program rollback does not downgrade data. 0.1.16 cannot read newer study ZIPs. The historical intermittent failure and initial Edge timeout remain unexplained. Controlled delays do not establish their causes. Unsigned. Linux browser checks use virtual X11. ARM64 covers core and installed entry only. Wayland, ARM desktop and physical power loss remain untested.

## 0.1.16 · 版本差异与复算记录 / Version comparisons and verification attempts

TechABJ · zeruik@qq.com

**中文**

比较合成表格的两个版本。核对原件、单位和稳定键，分别查看共同键、移除行和新增行。均值、样本方差及总体方差可展开六种运算顺序和逐步分母。示例总体方差总差均为 64/3，更新共同键的分项可从 32 变为 16。分项依赖顺序，不能推断独立因果。下载和接收前均能检查报告范围。复验需另行授权两份原件。

研究 ZIP 核验可用 `--attempt` 另存本地尝试。审计历史可对照两份记录。缺少完整结束记录时保留未知，不自动续跑。0.1.0 的历史间歇退出仍未归因。升级前备份，程序回退不降级数据。0.1.15 不支持新尝试记录或 0.1.16 研究 ZIP。

未签名。明文完整包可能含未选列和元数据。摘要与精确值可关联，不能证明身份、授权或科学真实性。撤回无法召回副本。仅使用合成案例。虚拟 X11 不代表实体桌面，ARM64 仅验核心与安装入口。未验 Wayland、ARM 图形或物理断电。

**English**

Review two synthetic table revisions with explicit keys and units. Inspect common and unmatched rows, exact denominators and six operation orders for means and variances. In the example the total remains 64/3 while the shared-reading increment changes from 32 to 16. These order-dependent terms cannot establish causality. Preview the disclosure before download or local replay. Both originals require separate permission.

Use `--attempt` with a fresh local file when checking a study ZIP. Compare two logs in Event history. An incomplete ending remains unknown. No automatic retry. The historical intermittent exit remains unexplained. Back up before upgrading. Rolling back the program leaves data in place. The 0.1.15 reader lacks attempt logs and rejects 0.1.16 study ZIPs.

Unsigned. Full packages are plaintext and may include unused columns and metadata. Digests and exact values are linkable. Verification cannot authenticate identity, permissions or scientific validity. Withdrawal cannot recall downloads. Synthetic cases only. Virtual X11 does not establish physical desktop support. ARM64 covers core and installation entry only. Wayland, ARM GUI and physical power loss remain untested.

## 0.1.15 · 接收者审阅 / Recipient review

TechABJ · zeruik@qq.com

### 中文

研究者可预览并单独批准披露行差、统计量差异和校准警告。接收者可用独立 Python 工具核对一至两份记录的格式、外部摘要和可见范围。两份合成记录分别为 94 和 92 字节，合起来透露全部三项。未披露不能当作否。只有另行取得授权的完整测量包才能重放原件。合成示例换算后均值差为 1/10。

完整包为明文，包含未选列、嵌入路径和元数据。摘要、文件名和重复披露可能关联研究。记录相符无法证明同源、身份、现行许可或科学真实性。撤回无法召回既有下载。默认离线，无自动分享。安装包未签名。

升级试验修复了 0.1.14 研究档案被误拒及 Windows 命令行相对路径查找错误。回退到 0.1.14 后请用绝对路径，保留新版档案及写入前备份。旧程序仍可逐份复算 v1 完整测量包，无法读取精简记录或新版研究档案。程序回退不会将数据降级。

本机 Windows x64 和 Ubuntu WSL x64 使用隔离工作区进行升级、中断恢复、回退、切回、卸载与合成库保全检查。Windows Edge 连接 WSL 服务只验证跨环境访问。官方 Ubuntu x64 测试使用虚拟 X11 下的 Chrome，未验证实体 Linux 桌面。ARM64 仅验证核心和安装入口。未验 Wayland、ARM 桌面与真实断电。历史间歇复算故障仍未归因。

### English

Researchers can preview and approve selected flags for row differences, statistical differences and calibration warnings. A standalone Python tool checks one or two records against separately obtained digests and shows the combined disclosure. The 94-byte and 92-byte synthetic records together expose all three answers. Withheld answers remain unknown. Replay requires a separately authorized full measurement package. The synthetic mean difference after conversion was 1/10.

Full packages are plaintext and include unused columns, embedded paths and metadata. Digests, names and repeated disclosures can link studies. Agreement cannot establish common origin, identity, current permission or scientific validity. Withdrawal cannot recall existing downloads. Offline by default, with no automatic sharing. Installers are unsigned.

The upgrade trial fixes rejection of 0.1.14 study archives and Windows CLI relative paths. Use absolute paths after rolling back to 0.1.14. Retain newer archives and a pre-write backup. The old reader can replay individual v1 measurement packages but cannot read minimal records or the newer study archive. Program rollback does not downgrade data.

Isolated Windows x64 and Ubuntu WSL x64 trials covered upgrade, interrupted installation recovery, rollback, return, uninstall and synthetic database preservation. Windows Edge connected to WSL only tested cross-environment access. CI for the development commit used Chrome on virtual X11 on Ubuntu x64. Physical Linux desktops, Wayland, ARM desktops and actual power loss remain untested. ARM64 coverage was limited to core and installed entry. The historical intermittent replay failure remains unexplained.

## 0.1.14 · Review report branches / 审阅报告分支

During re-review, links are off by default. Choose a minimal link or private event snapshot, save the revised package separately, then approve the link preview. In Audit, select AB and AC for siblings, add CD for the next generation and supply independently retained link hashes. Only authorized packages are replayed. Replacing files clears permission. The viewer refuses cycles, conflicting versions and disconnected histories. Local events cannot prove issuance, completeness or current permission.

重审时关系记录默认关闭。可选最小关系或私有事件快照，另存新包后再核对并批准关系文件。审查页选择 AB 和 AC 查看同父修订，添加 CD 查看下一代，另填独立保管的关系摘要。只有另行授权完整包才复算，更换文件需要重新授权。环路、版本冲突、断链会阻止拼接。本地事件不能证明签发、历史完整或当前授权。

**Before upgrading** back up separately. Rollback switches programs only. Version 0.1.13 replays individual v1 measurement packages but lacks link and tree inspection and rejects new 0.1.14 study archives. Retain the newer reader and originals.

**升级前**请独立备份。回退只切换程序。0.1.13 可逐份复算 v1 测量包，不支持关系和分支审阅，也无法读取 0.1.14 新研究归档。请保留新版读取器和原件。

## 0.1.13 · Review revised measurements / 测量修订重审

Reconstruct an older package against the selected study history. Inspect withdrawals, source revisions, calibration dates and exact differences even when the mean stays the same. Approve changes and full contents separately, save under a new name and replay both files independently with check-lab. Retain both digests separately. Approval history and parent links are not embedded.

按所选研究历史重建旧包，核对声明撤回、原件版本、校准日期与精确差异。即使均值没变，也能看出原件变化。分别批准差异和完整内容，另存新文件，用 check-lab 逐包复算。请独立保留两份摘要，包内不含审批历史和父包链接。

**Before upgrading** back up separately. Program rollback leaves data in place. Version 0.1.12 can replay these v1 measurement files individually but cannot compare them together or read new 0.1.13 study archives. Keep the newer reader and originals.

**升级前**请独立备份。回退程序不会回退数据。0.1.12 能逐份复算这两份 v1 测量包，但不支持联合比较，也无法读取 0.1.13 新研究归档。请保留新版读取器和原件。

## 0.1.12 · Private measurement packages / 私有测量包

[Private measurement packages](docs/COLUMN.md) include two complete synthetic originals, unused cells and metadata, calibration CSV and derived results. Review each version, size, digest, calculation and key before authorizing local download. No extra local paths are attached. Embedded paths remain recoverable. This unencrypted file is linkable. Verify offline with a separately trusted full-package digest. Withdrawal cannot recall a download. Calibration warnings do not alter observations or establish validity.

[私有测量包](docs/COLUMN.md)包含两份完整合成原件、未选列和元数据、校准 CSV 及派生结果。核对版本、大小、摘要、计算和键列后再批准本地保存。应用不附加本机路径，原件内的路径仍能取出。文件未加密且可关联。请用独立取得的整包摘要离线复验。撤销不能召回下载。校准警告不会改写观测，复算不能证明科学真实性。

## 0.1.11 · Cross-source replay / 跨来源复验

[Check two sources by key](docs/COLUMN.md) from the evidence graph. Equal averages can conceal swapped measurements. Inspect both pinned claims and review physical units before approving conversion. Variance uses the squared scale. Preview and approve a local JSON report only for two current, active claims. Recipients need a separate digest, permission for both synthetic originals and explicit approval for replay. Exact values and row positions are linkable. Replay cannot establish identity, scientific validity or current permissions. Withdrawal cannot recall copies.

在证据图中[按键核对两份来源](docs/COLUMN.md)。均值相同也可能存在测量错配。核对两条锁定声明和物理单位后再批准换算，方差使用平方系数。仅两条当前有效声明可预览并授权下载本地 JSON。接收方需另行取得摘要和两份合成原件的使用权，明确批准后复算。精确值和行号可关联研究。复算不证明身份、科研真实性或当前授权，撤销无法召回旧副本。

## 0.1.10 · Shared sources and offline review / 同源复核与离线重放

[Compare several claims on one table](docs/COLUMN.md) in the evidence graph. Inspect conflicts, missing values and withdrawn history locally. Choose one eligible claim, review the exact JSON and approve its download. In a separate workspace use Event history → Verify comparison report with a separately obtained digest and two authorized synthetic originals. Exact values and row positions can link studies. Replay cannot establish current authorization, withdrawal, identity or scientific validity.

在证据图中[对照同一张表的多条声明](docs/COLUMN.md)，逐项检查冲突、缺值和已撤销历史。只选一条符合条件的声明，审阅 JSON 后批准下载。在另一工作区通过「审计历史 → 复验差异报告」，使用另行取得的摘要和两份获授权的合成原件复算。精确值与行号可关联研究，复算不能确认当前授权、撤销状态、身份或科学真实性。

## 0.1.9 · Version comparison / 换版复核

[Compare a recorded statistic across source versions](docs/COLUMN.md). Choose an optional stable key, inspect additions, removals and changed pairs, then approve a local JSON report. Run `check-impact` with both separately authorized synthetic originals. A matching key cannot prove sample identity. Exact results may be linkable.

[对照同一声明的两个来源版本](docs/COLUMN.md)。可选稳定键，区分增删、重排和配对值变化。单独批准后下载差异报告，用 `check-impact` 和两份另行授权的合成原件复验。键相同不能证明样本身份，精确结果仍可关联。

## 0.1.8 · Verified recovery / 可核验恢复

- Inspect omissions by study before creating an earlier ledger copy. Confirm full private backups separately and check the event head with restore --expect-head. Retain the authoritative ledger. See [Recovery](docs/RECOVERY.md).
- 在审计页按研究查看全库回退时缺失的事件和文件版本。私有备份、单条评审包和单项研究 ZIP 分开授权。撤回不会召回已下载内容。完整回退步骤见[恢复说明](docs/RECOVERY.md)。
- 0.1.7 archives remain readable. 0.1.6 cannot read statistical events. Historical copies exclude every later change across the whole ledger. / 0.1.7 研究包保留复验能力。旧版历史副本在第一条不兼容事件前截断，不可用作完整备份。

## 0.1.7

- Record synthetic column assertions against a specific original, recompute after restart, compare conflicting statements, withdraw or restore with a reason. Full exports include the ordered projection, calculation and check in the evidence graph, RO-Crate metadata and PROV-N.
- 在本地证据图中按原件版本保存合成列声明。支持重开复算、矛盾对照、带理由的撤销和恢复。完整导出含有序列、计算及核对关系。旧版回退须恢复写入前备份。

## 0.1.6

- Recompute exact sample and population variance. Trace each row, unit, divisor and result digest. Distinguish method changes, equivalent fractions and competing claims.
- 精确复算样本方差与总体方差。查看各行、平方单位、分母和结果摘要，区分统计方法变动、等值分数与矛盾声明。

## 0.1.5

- Review one numeric column from a synthetic CSV or single-sheet XLSX, then compare or recompute its mean offline. Editing the column, unit or claim revokes preview consent. Column and claim errors have distinct recovery messages.
- 选择合成 CSV 或单表 XLSX 的数值列，预览后可离线复算均值和对照声明。改列、改单位或改声明会撤销预览许可。错列和错误声明分别提示，可在原窗口修正。

## 0.1.4 · Failed X11 acceptance, no binaries / X11 验收失败，未发包

- Preview and transfer one synthetic CSV or XLSX measurement column, compare claims without merging, and optionally verify the original locally. 在本机预览并选择性导出合成表格的一列，跨库只读复算和对照声明，可独立核对原件。

## 0.1.3

- Select a built-in synthetic claim and verify its dependencies and arithmetic in another workspace. 选择一条内置合成声明，跨工作区只读核对依赖和数值。
- Separate missing downloads, digest failures and dependency errors. 区分下载不完整、摘要不符和依赖错误。仅支持未改写的内置声明，原环境和输出保留摘要引用。

## 0.1.2

- Import a synthetic study in one click and trace a conflict through data, script, figure and claim. 一键导入合成案例，沿原数据、脚本、图表和结论追查冲突。
- Preview ranges or explicitly select exact counts. Approve a local download and check it independently offline. 默认预览区间，可主动选择精确计数。逐次批准本地下载，支持独立离线核验。完整性校验不能证明匿名性或研究真实性。
- Retain replay for 0.1.0 and 0.1.1 archives. 保留前两版归档的复算能力。

## 0.1.1

- Inspect verification receipts offline and compare an archive digest. Windows CLI failures now use stderr. 离线查看核验回执、比对归档摘要，Windows 命令行错误写入标准错误流。
- Follow revisions, review notes and undo reasons. Reuse an ordered index per evidence graph. 版本对比可查看修订、复核及撤销理由，证据图按快照建立有序索引。
- Read 0.1.0 archives with strict report and RO-Crate reconstruction. 使用本地实现重建并严格检查旧版报告与交换元数据。
- Unsigned. The cause of one earlier intermittent exit remains unknown. Wayland, ARM desktops and physical power loss are untested. 未签名。一次历史间歇退出原因仍未知，Wayland、ARM 桌面与物理断电未验。

## 0.1.0

- Trace five synthetic source types through a versioned evidence graph. Keep originals, revisions, review notes and undo events together. 五种合成原件可沿证据图追溯，原件、修订、批注和撤销记录均保留。
- Run a fixed, explicitly approved two-group calculation in an isolated worker. Check exact values, units, counts, conflicting claims, missing files, group balance and sensitivity. 授权后在隔离进程复算双组差值，核对数值、量纲、样本量、冲突、缺失、分组平衡和敏感性。
- Compare study revisions and export a chosen snapshot. Read the static report offline or inspect the RO-Crate and PROV-N mappings. 比较修订、导出指定快照，离线阅读报告或检查交换格式的已实现子集。
- Verify the full ledger or additions since a trusted checkpoint. Back up the workspace and restore into a new directory. 支持全库核验、增量核验和恢复到新目录。
- Provide an unsigned Windows x64 installer and portable package, a Linux user installer, a Python wheel and a source-based portable ZIP. Offer manual stable-release checks with single-use consent. 提供未签名 Windows x64 安装器与便携包、Linux 用户级安装器、wheel 和通用便携包。检查稳定版需单次联网同意。

See [verification and limits / 实测边界](docs/VERIFICATION.md) and [known answers / 合成基准](docs/BENCHMARK.md). A match cannot authenticate research. 数值一致不能证明研究真实。

© 2026 TechABJ · zeruik@qq.com
