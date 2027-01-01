# Verification receipts · 核验回执

Available from Verid 0.1.1. The published 0.1.0 CLI predates these flags.
0.1.1 起提供下列选项，已发布的 0.1.0 不支持。

```text
python -I -B -X utf8 launch.py verify sample.zip --receipt --expect-sha256 <trusted-64-hex-digest>
```

Replace the placeholder with a separately obtained digest. Add `--replay` only after approving isolated execution of the built-in recipe. No archived script runs. Without replay, a successful receipt covers the checks actually listed. A digest identifies bytes. It cannot authenticate the author, validate licenses or prove a research conclusion.

把占位符换成从可信独立渠道获得的摘要。需要隔离复算时明确加上 `--replay`。只运行内置配方，绝不执行证据包中的脚本。成功仅表示所列检查通过。摘要只能标识字节，不能证明作者身份、研究真实性或授权范围。

A successful JSON result includes `receipt`. On a handled verification failure, exit 2 returns the receipt itself on stderr. Timings use elapsed milliseconds per step. File and run IDs are local event numbers. A missing receipt after external termination is inconclusive. Never publish raw logs. Even a digest can link a receipt to a known study.

成功时从结果的 `receipt` 读取，核验中已处理的失败返回退出码 2，回执单独写到标准错误。耗时为各阶段经过的毫秒数。ID 对应本研究的事件。外部终止可能没有回执，不能据此判定成功。不要公开原始日志，摘要也可能关联已知研究。

| Phase | Diagnostic boundary / 判断范围 |
| --- | --- |
| read | Missing, denied, failed I/O or file replacement. 文件缺失、权限、读取错误或读取期间被替换。 |
| identity → manifest | Expected SHA-256 before ZIP decoding, then container and member checks. 先比对整包，再检查容器与成员。 |
| ledger → graph → original → parse | Event chain, references, original hashes, parser timeout, spawn or rejection. 解析器异常退出和隔离不可用可能共用 parser_unavailable，无法据此判断子进程具体退出码。 |
| numeric → chart → render | Rebuild numbers, chart bytes and report independently before replay. 数值、图表与报告重建先于重放。 |
| compatibility → replay | Recipe check, approved runs and output digest. 核对配方、授权执行和结果摘要。部分兼容模式需核对跳过列表。 |

## Investigation / 调查记录

The historical exit 2 lost its message because the Windows launcher merged streams and the former harness kept only stderr. That explains the missing evidence. The original cause remains open. The 10-second limit applies per worker. Total elapsed time cannot identify a timeout.

原故障包 SHA-256 为 `da2148b0cccd39c3991ab04e1890fcb932291ceed94e83e38bfcd6ff134ac213`，与公开演示包不同。开发源码以 Windows 内置解释器重读该合成包，读取 58 ms，整包摘要 120 ms，图表 5 ms，报告 7 ms，执行 #14 重放 582 ms，通过。另一次公开样本在 Windows 首次解析耗时 7062 ms。以上是单次观测，无法用来推断原故障原因或一般性能。没有提高超时、静默重试或放宽隔离。

The integrity tests substitute known, fixed child processes for timeout and nonzero exit. Spawn errors, denied access, I/O failures, isolation failure and changed report output are injected. Missing files, same-byte path replacement and wrong digests exercise the reader. No fault switch exists in production. Keep these results separate from observed failures in the field.

测试用固定子进程制造超时及非零退出，注入启动失败、读权限拒绝、I/O 错误、隔离失败和报告差异，另测真实缺失文件、同字节文件替换及错误摘要。没有执行附件或加入生产故障开关。故障注入无法证明原事件根因。

## Local viewer / 本地查看

Open **Event history → Open receipt** and select the JSON from one invocation. Use UTF-8. A successful run emits a result containing a receipt on stdout. For a handled failure use stderr alone. An interrupt caught during verification returns 130 and a cancelled receipt where available. A hard process kill can leave no receipt. The viewer reads up to 512 KiB of JSON. Optionally choose a ZIP up to 66 MiB to compare its SHA-256 in the browser. Selecting files again does not trigger a server request or rerun the recipe. A match only links the supplied bytes to a stated digest. A receipt is editable and unsigned.

在审计历史点「查看核验回执」，选取单次核验输出的 UTF-8 JSON。成功时选标准输出，失败时单独选标准错误。核验中捕获中断会返回 130，尽可能记录取消的阶段。强制结束不保证留下回执。可选原包在浏览器内比对摘要。重新选取不会调用服务或重放。回执本身可编辑、未签名，摘要相同不等于作者身份可信。

Browser acceptance uses a locally exported synthetic study. The child process exits with code 19 or exceeds its controlled deadline. Cancellation and exhausted file descriptors are injected. ZIP truncation and digest mismatch change test inputs only. The test checks the rendered phase, event ID when present, source bytes and database bytes, and verifies that no API calls occurred during viewing. No study code is executed.

浏览器验收使用本地导出的合成案例。异常退出和超时由固定测试子进程触发，取消及文件描述符耗尽由测试注入。截断和摘要不符仅作用于测试输入。查看前后比对库与原包字节，并监测 API 调用次数。

## V36 · Windows sharing / 文件占用

Run `py -3.12 -I -B -X utf8 tools/replay_probe.py RELEASE_DIR` from the project on Windows with the pinned public 0.1.11 installer and study ZIP in a project-local folder. The probe installs privately, opens an exclusive handle on a fresh sample copy, runs one receipt-bearing verification, releases the handle, compares the digest and makes one explicit second attempt. Separate stdout, stderr and stream sizes and hashes stay in the printed private work directory. Never use a real study. A successful run uninstalls that private program.

本次受控独占读得到退出码 2，只有 read 阶段，archive_access_denied，未进入计算。释放占用后原 ZIP 摘要相同，复算事件 14 成功。历史偶发失败没有同等凭据，仍未归因。先检查失败步骤和原件摘要，保留双流，再决定能否手动重试。不要按退出码推定根因或自动重复执行。安装测试为支持回执的旧版及新构建请求回执。

### V37 · 0.1.12 candidate

Windows x64 安装副本对 0.1.11 合成归档副本做独占读试验。只读阶段失败，退出 2，archive_access_denied。释放句柄后核对 ZIP 摘要再手动重放事件 14 成功。没有自动重试或原件写入。此受控触发不解决历史原因未知的退出。

## V51 · Interrupted attempts / 中断后的核验记录

Available in 0.1.17. The published 0.1.15 binary has no `--attempt` option. Use synthetic evidence in a private directory. Replace SHA with a trusted 64-character SHA-256. Choose a new name per invocation. The first command checks without replay. Run the second only after explicitly approving a fresh replay.

0.1.17 起提供。已发行 0.1.15 不含此选项。请在私有目录用合成档案，将 SHA 替换为独立取得的 64 位十六进制摘要。每次使用新文件名。第一条不重放，第二条仅在明确批准重新执行后运行。

```sh
python -I -B launch.py verify sample.zip --expect-sha256 SHA --attempt inspect.jsonl --receipt
python -I -B launch.py verify sample.zip --expect-sha256 SHA --attempt replay-01.jsonl --receipt --replay
```

Open **Event history → Open receipt** and select the JSONL file. Optionally compare a ZIP in the browser. A complete line records entry before work starts. The next line gives elapsed milliseconds for the preceding step. Only a newline-terminated end record closes the attempt. A missing end, including a partially written last line, leaves the outcome unknown. The process may still be running. A replay marker alone cannot tell if a worker started or completed. Never assume it is safe to repeat work. Confirm the previous process has stopped and inspect its exit code and separate output streams. Preserve the old file, resolve the cause and verify the trusted digest before choosing another filename. There is no automatic resume or retry. A new attempt starts from the beginning.

进入 **审计历史 → 查看核验回执**，打开 JSONL，可选 ZIP 仅在浏览器内比对。每个阶段开始前记录进入标记，下一行记录上一步用时。只有以换行结束的终止记录才表示本次有结果。若缺失、末行仅写入一部分或进程仍在运行，结果未知。仅有 replay 标记无法证明工作进程是否已启动或完成。确认旧进程已停，核对退出码和双流，保留旧文件，检查摘要及以下原因后再决定是否另存新记录。新尝试从头开始，不自动重试，不跳过已记录的计算。

| Marker | Check / 排查 |
| --- | --- |
| read | Verify file access and release an exclusive handle. 文件路径及独占占用，尚未取得实际摘要。 |
| identity | Compare the claimed and observed digests before trusting a file version. 核对事先摘要和实测摘要，不用错版另算的摘要替代。 |
| parse / replay | Check ID and error code. Only an explicit timeout supports a timeout diagnosis. 按编号及明确错误区分解析、超时和运行异常。 |
| attempt_exists | Keep the previous file. Choose another name only after reviewing the earlier attempt. 旧文件未改写，先查原尝试。 |
| attempt_write_failed | Check storage. Work may already have run even if the final flush failed. 检查存储，同步失败不等于计算失败，不依赖不完整的记录。 |

The optional log is plaintext, unsigned and linkable. It contains digests, local event IDs, version, platform, mode, outcomes and timings. Keep it private. It omits filenames, raw data and child output. Per-step sync adds I/O and may alter timing. It cannot guarantee survival of physical power loss. A missing or damaged header may leave no readable evidence. Only open records from a known source. A successful result does not certify identity, permission or scientific validity.

记录为明文，无签名，可关联，包含摘要、事件编号、版本、平台、模式、状态和耗时。无文件名、原始数据或子进程输出。每阶段同步有额外开销，可能影响时序，未验证断电恢复。头部缺失或损坏时可能无法读回。完整包仍未加密，摘要可关联，撤回无法召回既有副本，复算不能证明身份、权限或科学真实性。

### Historical evidence / 原故障

0.1.0 retained installation metadata and the SHA-256 matched synthetic archive agree on the version. All 14 event numbers, kinds and digests match the retained synthetic database. Creation → files 2–6 → claims 7–11 → requirement 12 → mirror 13 → run 14 completed. The subsequent installed CLI verification exited 2. The 0.1.0 verification path reads the ZIP before any workspace lookup. Its launcher combined both streams into stdout and the original harness reported stderr alone. No contemporaneous worker status, lock trace or stage log was retained. A later successful replay cannot identify the cause.

0.1.0 的安装记录和合成包版本一致。只读比对旧库与归档，事件 1 建研究，2–6 加文件，7–11 录声明，12 加要求，13 加对照，14 完成合成运行。随后安装版独立核验退出 2。旧入口先处理 ZIP，不访问活动研究库。旧启动器合并双流至标准输出，测试只报告标准错误，未保留当时锁、阶段或子进程状态。一次 Windows 开发源码重放成功不证明已修复。

Controlled Windows x64 and Ubuntu WSL x64 source trials used fresh synthetic workspaces. An exclusive database transaction did not block separate archive verification. Exclusive ZIP access on Windows and a missing ZIP on Ubuntu stopped at read. A wrong digest stopped at identity. A test harness exited 91 just before the worker call, leaving no stdout or stderr and an unfinished replay marker for event 14. This was an injected parent exit, not an observed worker crash. Reusing the same log was refused. Reopening the ledger and approving a fresh replay retained the original hashes. These outcomes discriminate potential triggers without reproducing the historical incident.

受控反例仅解释各自触发条件。两端持有合成库排他事务仍能核验独立包。Windows ZIP 独占和 Ubuntu WSL 缺包停在 read，错误摘要停在 identity。测试夹具在调用工作进程前结束父进程，退出 91，双流空，仅留下未结束的 replay 14。未观测到真实子进程崩溃。旧记录拒绝覆盖。重开复核事件头、另行授权重算后，库和 ZIP 摘要不变。

### Comparing two private attempts / 对照两次本地尝试（0.1.17）

In Audit, open a receipt, select attempt A and optionally attempt B (two original JSONL files). A ZIP is optional. Its digest is compared separately with each observed digest in the browser. Expand each record for the recorded steps. A and B indicate selection order only. Identical records cannot establish independent executions. No file is submitted and opening a record never starts a replay.

在审计页打开回执，选 A 和可选的 B。对照需两份原始 JSONL，可加选 ZIP 在浏览器内分别核对实测摘要。展开查看阶段、事件号和耗时。A、B 是选择顺序，内容相同无法证明是两次独立执行。读取被拒时只有预期摘要，不能据此认定读过同一份文件。查看不会上传或执行。

An unfinished phase has unknown outcome. Check file access, available storage and the earlier process before deciding to retry. First use a fresh attempt file without `--replay` to inspect. Approve replay only with another new file and a trusted digest. Exclusive creation protects a single output name. Different names may allow repeated work. A valid inspect result does not indicate a completed replay. Unsigned logs may omit or misrepresent events even when structurally consistent.

末行必须有换行。写入结束记录时，先同步主体，成功后才追加右花括号与换行。同步失败时可能已做完计算，记录仍未完成。不要手补断尾。先核实旧进程停止、文件访问和存储状态，再用新文件仅核验。需要复算时另选新文件并显式加 `--replay`。防覆盖仅限同一路径，换名可能重复执行。界面按记录的图表事件、模式和跳过清单核对成功行，无法识别全部伪造或遗漏。明文完整包和可关联的诊断记录均需私下保管。

Run `python -I -B -X utf8 tools/attempt_probe.py --approve` from the source root for one bounded synthetic study in a new local directory. Windows additionally holds the ZIP open exclusively. Both systems inject parent exit 91 before worker invocation, reject a concurrent same-name launch, exercise a real isolated worker with a test-only 1 ms deadline, reopen the study and separate inspection from an approved replay of event 14. Check results.json locally. The deadline is artificial. No historical cause or power-loss durability follows from these checks.

### Committed results / 结束凭据（0.1.17）

New logs use `verid-attempt/2`. The last field of a complete terminal line is `commit_sha256`. Compute SHA-256 over the original file bytes up to but excluding the comma introducing this field. Require the closing brace and LF, the expected phase sequence and the corresponding replay list. This covers the header, timings and terminal outcome. It detects accidental changes, including a mixed ending with a different prefix. Anyone can rewrite the file and recompute this unsigned checksum. It proves neither execution nor storage durability. The viewer labels v1 records as legacy. Older viewers cannot check v2.

新版以原始字节核对从文件头至结束行最后一个字段前的全部内容，不计引入该字段的逗号。必须保留原始换行和顺序。摘要匹配仍需核对模式、实际步骤、退出状态和原包。校验通过的失败记录仍然是失败。旧版记录只供参考。完全相同的前缀不能区分两次独立执行。即使摘要匹配，也不能证明身份、当前权限、科研真实性或物理持久性。明文记录和原包可关联，请勿公开。

Use `python -I -B -X utf8 tools/attempt_probe.py --approve` with synthetic fixtures only. It first injects a failed terminal sync after real computation and checks exit 2. It preserves the incomplete file, exercises a stopped parent and timeout, reopens the ledger, checks without replay and explicitly starts a separate replay. On Windows pass the printed directory name alone to `node tools/attempt-review.mjs attempt-…` for a local browser comparison. The probe issues its test approvals under the initial flag. In normal use, confirm that the earlier process has exited and manually decide whether to approve another replay. Never edit a torn log or infer the earlier result from a later success.

此脚本的一次显式许可包含多次受控合成操作，日常使用不会自动续跑。先保留故障记录和退出码，确认旧进程停止，重开只读核验，再决定是否另行授权复算。原故障退出 2 仍未归因。

## Output interrupted / 输出中断

Save a fresh local attempt before replay. Keep both process exit codes if piping.
保存新尝试记录。使用管道时分别保留 Verid 和接收端的退出码。

    python -IB -X utf8 launch.py verify study.zip --expect-sha256 DIGEST --attempt first.jsonl --receipt --replay

Use your trusted ZIP digest and explicitly approve the built-in recipe first.
After the process exits, open first.jsonl in Event history → Open receipt and compare the ZIP.
Check v2 commitment, mode, replayed and skipped IDs. A complete matching local result
does not acknowledge receipt downstream. Even exit 0 can accompany a partial consumer read.
If delivery failed, keep the log and check the consumer before considering another run.
Missing or torn evidence leaves the outcome unknown. A failed attempt is not success.
For read-only checks omit --replay and use a fresh log. Never append to a previous log.
The same occupied filename refuses execution. Different filenames do not deduplicate requests.

将 DIGEST 替换为另行核实的原包摘要，先明确同意内置复算。
进程退出后在审计历史中打开 first.jsonl，比对原包，核查 v2 提交、模式、复算和跳过的编号。
退出 0 也可能只被下游读取一部分。交付异常先查接收端，勿自动重算。
缺失或截断时结果未知，失败不能标为完成。只读检查去掉 --replay 并另选记录名。
同名记录阻止再次启动，换名不会自动去重。明文记录可关联，请私下保管。
