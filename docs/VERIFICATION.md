# Verid · Verification / 验证记录

## 0.1.1

[Receipt checks and limitations / 回执核验与限制](DIAGNOSTICS.md) · [Index measurements / 索引测量](PERFORMANCE.md). See the release for commit-specific results. 发行页记录对应提交的验收结果。

## 0.1.0 · Historical record / 历史记录

## Evidence boundaries

The built-in records are synthetic. Agreement checks compare reproducible quantities and indicate specific missing or inconsistent evidence. They do not establish the truth of an experiment. The benchmark covers only explicitly constructed cases. See [known-answer methodology](BENCHMARK.md).

全部样本均为合成材料。实测结论仅适用于记录的环境和案例，不能用通过数量推断真实研究错误率。

## Observations during development

- Windows x64, CPython 3.12.10 and 3.14.7, and Ubuntu in WSL x86-64, CPython 3.12.3, reproduced the fixed input. Six observations per group yielded **10, 12, 2**. A missing calibration record remains open.
- The initial Windows Edge run covered explicit consent, cancellation, inspection of document, image and table, graph navigation to the contributing row, contradictory claims, revision and undo, upload rejection, duplicate import, a changed input, a failed run, ZIP download and recovery. The second launch restored the selected study and its history. Actual phone hardware was not used.
- The first isolated Windows embedded CPython 3.14.11 smoke check created a fresh study, ran the approved calculation, produced a ZIP, reconstructed the report and replayed the result. The upstream Python package is signed. The Verid executable is unsigned.
- 未验证 macOS、移动设备、ARM64、Windows 10、独立原生 Linux 桌面、离线物理断网和显卡性能。未执行个人账户下的快捷方式、自启动及文件关联注册。

## Regression and inspection · 2026-12-28

The source regression run used CPython 3.12.10 on Windows x64 and 3.12.3 on Ubuntu x86-64 in WSL. Windows passed 130 of 131 checks and skipped symbolic-link creation under the standard account. Ubuntu passed all 131. The same fixed benchmark JSON reproduced SHA-256 `b02c2ced577d9098b095911eb1fd556423823dffc95e826e9623f634c6383369`. This is a synthetic correctness fixture. See [timing method](PERFORMANCE.md) for measured latency and memory.

- Run `python -B -X utf8 -W error -m unittest discover` from the trusted source root. The suite creates synthetic workspaces. One Windows regression formerly sent a body after deliberately rejected headers. The corrected header-only probe passed three successive runs.
- Run `node tools/browser-test.mjs` with Node 22 and Edge on Windows. The test uses a fresh profile. It checks two languages, themes, six viewport widths, consent, source navigation, raw and chart downloads, revision comparison, historical export, unit conversion and mismatch, incremental check, restart and read-only access.
- The offline HTML reader was exercised with networking disabled in the browser. In a 390 CSS pixel viewport the table used to break file names across lines. The new 768 pixel table scrolls inside its focusable region. ArrowRight moved the view to the final column without overflowing the page.
- A full check covers stored objects and ledger integrity. Incremental verification checks a recorded anchor, later events, their object references and affected study structure. The regression deliberately damaged an older object. A zero-addition check did not inspect it, while full verification and export rejected the damaged store.
- See [interchange](INTERCHANGE.md), [Windows](WINDOWS.md) and [Linux](LINUX.md) for independent checks. The product, study and checksums have no publisher signature. Validate the release digest through a trusted channel before use.

Windows 标准账户下创建符号链接的测试跳过，Ubuntu WSL 完成该项。增量检查没有覆盖未被新事件引用的旧对象。已实测旧对象损坏时全量校验和导出都会拒绝。报告在浏览器离线模拟下通过键盘横滚与链接核查。未作物理断网、系统重启或第三方认证。
