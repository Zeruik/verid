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
