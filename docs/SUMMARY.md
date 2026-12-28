# Teaching review · 合成案例与计数摘要

Development branch only. 仅开发分支提供，0.1.1 正式包不包含此功能。

1. Start a new, empty workspace with `python -I -B launch.py serve --empty --data-dir .work/classroom`. Select **Load synthetic study**. Five bundled files and five annotations open in a separate study. No external ZIP, class roster or student record is required. No analysis runs on import.
2. On the first claim, record a human review before recomputing. Review is tied to the current evidence. The separate approval dialog starts the fixed isolated calculation. A fresh run changes the review scope.
3. Follow **Trace evidence**. Compare the original report at paragraph 2 with the CSV, code, environment, run, metrics and generated chart. The report claims 3, while the computed difference is 2. Two claims agree and three conflict. The protocol still lacks a calibration table. Agreement does not establish research validity.
4. Choose **Export → Counts only · no originals**. Choose the detail level. Approve a local preview, inspect the table and JSON, then separately approve the local download. Cancel to discard the preview. No summary is sent. Keep the displayed digest separately. The full ZIP is a different export and includes originals, notes and metadata.

1. 使用上方命令和新的空目录启动。在空白审查台点击「一键导入合成案例」。五份内置合成原件和五条声明会导入独立研究，保留原工作区，不执行分析或导入外部脚本。
2. 在第一条声明上先记录人工复核。仅人审不能替代计算。明确授权后，隔离进程运行固定配方。运行改变复核范围，旧批注保留且不自动沿用人审结论。
3. 点击「追溯证据」。报告第 2 段声称组间差为 3，按 CSV 复算为 2。在证据图中检查原件、脚本、环境、运行、数值和输出图。三条声明冲突，两条相符，校准表仍缺失。相符不能证明研究真实。
4. 在「导出证据包」中选择「仅导出脱敏摘要（无原件）」。选择粒度，授权本地预览，检查表格和字段，再单独勾选批准下载。取消即放弃本次预览。不会自动发送。另行保存显示的摘要值。分享前注意小样本计数仍可能识别研究。完整 ZIP 含原件与批注，不能当作脱敏摘要。

## Choose what to disclose / 选择披露范围

**Grouped ranges (default)** · `verid-ranges.json` combines human decisions and groups claims as numeric matches, numeric conflicts or other (including unit issues, outdated and missing evidence). Each group is reported as 0–4, 5–9, 10–19 or 20+. Zero and a rare event look the same. No margins, exact totals, missing requirement counts, raw hashes or digest of the detailed table are exported.

**合并区间（默认）** · 不区分人审状态，按数值相符、数值冲突、其余三类显示。其余包括单位不明、单位冲突、旧结果、缺失及未复算。四档为 0–4、5–9、10–19、20 及以上。无法判断是否恰好没有冲突。省略总数、缺失材料数、明细表摘要与原始哈希，避免通过合计反推。

**Exact counts (opt-in)** · `verid-review.json` retains the eight-by-three cross table and totals. In the synthetic exercise an individual review on one conflict creates a unique cell. Choose this mode only when the recipient is allowed to see those counts. Comparing exports over time or with other data may reveal changes in either mode. Neither provides a formal anonymity guarantee.

**精确交叉计数（主动选择）** · 保留八种核验状态与三种人审状态的交叉表、声明总数和缺失材料数。在合成案例中，只签收一条冲突会形成唯一组合。仅对获准查看这些计数的接收者选择此模式。跨版本差分或已知背景可能重新关联两种摘要，不能保证匿名。两个模式的哈希仅覆盖实际披露的摘要。

## Independent check / 独立校验

Use a trusted copy of the standalone checker with Python 3.11+. Replace DIGEST with the value received separately from the person who previewed the export.

```sh
python -I -S -B -X utf8 tools/check-summary.py verid-ranges.json --expect-sha256 DIGEST
```

The checker needs no application, network, study, keys or package installation. Use the corresponding filename for exact counts. It checks fixed fields, allowed ranges or the exact cross table and claim total, and SHA-256 of the UTF-8 summary object encoded with sorted keys and no whitespace. Formatting outside that canonical form is not protected. It cannot verify the identity of the reviewer or recalculate source measurements.

独立检查器只需可信脚本和 Python 标准库，使用单独可信渠道收到的摘要值替换 DIGEST。精确模式替换文件名。检查固定字段、允许的区间或精确交叉表及合计，并核对规范化摘要对象的 SHA-256。JSON 空白格式不受保护。文件内自带的摘要不能替代另行核对。该校验无法确认作者身份或重算原件中的数值。
