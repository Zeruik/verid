# Single-claim check · 单条声明复验

Development branch only. 本功能尚未随正式版本发行。

1. Start an empty study and load the built-in synthetic example. Approve the fixed calculation. Open the evidence graph on one original claim. 从空白研究导入内置合成案例，批准复算，在证据图选择一条未改写的原始声明。
2. Choose **Export this synthetic claim and dependencies**. Inspect the two filenames, values and digest. Approve the local download. Send the digest separately over a trusted channel if sharing. 选择**导出此合成声明及依赖**，核对两份原件、数值与摘要。批准后本地保存。如需分享，通过另一可信渠道提供摘要。
3. In another empty workspace use **History → Check synthetic claim**. Select the JSON and enter the digest. The browser checks the file before passing it to the loopback service. 在另一空白工作区，从**审计历史 → 复验合成声明**选择文件并输入摘要。浏览器先检查字节，再交由本机服务只读核算，无数据库合并。
4. For the reported difference expect 3 versus 2. Match the source and run IDs with the sender. Treat the entire file digest as the snapshot key. Never match local IDs across studies alone. 原文差值为 3，复算为 2。按完整文件摘要区分快照，并向发送方核对来源和运行编号。不同库中的同号声明不能视为同一记录。

## Scope · 范围

The canonical JSON profile `verid-synthetic-claim/1` includes a CSV and one citation (DOCX or PNG). Both must match the installed fixtures byte for byte. The reader reconstructs the fixed dependency list, recomputes means using rational arithmetic, regenerates the chart digest and checks the installed recipe digest. It never runs received code. The original output and environment are digest references only. Local IDs and those references are sender assertions bound to the supplied digest. They cannot authenticate a history. A revised claim, changed source or incompatible recipe requires the full review workflow.

只支持内置案例。按字节核对 CSV 和一份引用原件，重建依赖，以有理数复算均值，核对重绘图表摘要和本机配方。原环境及原输出仅保留摘要引用，不执行传入代码。发送方提供的编号与历史摘要无法独立证明来源。已改写声明、更换的原件或不同配方需要完整复核。完整引用文件可能含其他数值。编号、精确值和摘要可关联，区间摘要也不保证匿名。数值复核不证明科研真实性。

Run `python -B -m unittest tests.test_transfer` and `node tools/transfer.mjs` from a trusted source tree. The latter opens two fresh browser profiles and workspaces using the existing browser harness. 只使用合成数据。保留正式版及其原有归档。
