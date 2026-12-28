# Verid · Local performance study / 本地性能实测

## Reproduce the workload / 复现实验

Run from a trusted checkout using CPython 3.11 or later. The first command creates one synthetic study, approves exactly one analysis of the generated observations, preserves the database and saves a timing report. The second command starts a fresh read-only server on the same database, performs no new analysis, and checks the retained baseline. A third command isolates the effect of the preview cache. Choose new labels before repeating the experiment. The tool refuses to overwrite either a workspace or a report.

在可信源码根目录执行。第一条命令创建合成案例，授权一次复算，保留工作区及基准报告。第二条仅重读同一数据库，验证优化前后的证据一致性。第三条在同一进程内交替开关预览缓存。重复实验请换用新标识。Windows 可将 `python3` 替换为 `py -3.12`。

```sh
python3 -I -B -S -X utf8 tools/profile_study.py --approve --keep sample --save before
python3 -I -B -S -X utf8 tools/profile_study.py --reuse sample --against before --save after
python3 -I -B -S -X utf8 tools/profile_study.py --reuse sample --pair-cache --save paired
```

- All workspaces and JSON results are restricted to `.work/performance/`. Labels contain 1–32 lowercase ASCII letters, digits, hyphens or underscores and start with a letter or digit. No data file argument is accepted. Omit `--keep` to discard the generated workspace. Omit `--save` to print only aggregate timings, counts, platform information and digests.
- Use `--rows` in multiples of ten from 120 through 5,000, `--claims` from 5 through 200 and `--samples` from 3 through 31. Retain the same sample count and Python and SQLite versions and OS family when comparing two reports. On reuse, the marker supplies the original sizes and binds the database bytes.
- Exit 0 means the run completed and any requested comparison passed. Exit 1 flags differing evidence digests. Exit 2 indicates invalid options or a failed precondition, integrity check or measurement. A positive elapsed change is slower. A negative change is faster.
- The server binds only to loopback. The test opens no browser, uses a private launch capability in memory, and closes its own server through standard input. The tool does not collect computer names, operating system usernames, user documents or environment dumps. Keep workspace contents and local reports private.

## Fixture / 合成案例

The default table has 4,000 observations alternating control and treatment over eight batches. Each control value cycles through 8, 9, 10, 11 and 12 ms. Its paired treatment value is 2 ms higher. Reference means are 10 ms and 12 ms. The previous CSV differs in exactly one value. A third CSV records 100 statements about means, counts and the difference in milliseconds, seconds or counts. The first statement and then every seventh statement add one to the correct value before unit conversion. This produces **15 expected conflicts** and 85 matches. Repeated metrics in one source deliberately exercise the ambiguous consistency path.

The fixture uses the real isolated parsers, service validation, ledger and authorized analysis. Claim creation and the two reviews per claim use two bulk transactions to bound setup cost. Their timings describe fixture generation. Interactive writes need separate measurements. The full graph has 309 nodes and 565 typed links over 305 events.

默认两组各 2000 行、8 个批次，均值分别为 10 和 12 毫秒。旧版本只改一个单元格。第三份 CSV 记录 100 条报告声明，交替使用毫秒、秒或计数。预设 15 处冲突，85 处相符。每条声明保留两次人工复核事件，合计 305 个事件、309 个图节点、565 条关系。构造批量事件的耗时不能用于推断逐次点击写入的速度。

## Measurement boundaries / 计时边界

1. The setup clock starts at the service call that initializes a new empty database. Imports include encoding, trusted parser startup, storage and the returned state. The single run includes approval checks, the restricted worker, independent arithmetic verification and persistence. The archive verifier rebuilds reports without replay.
2. Launch time spans creation of a new `launch.py serve` process through receipt of the private link for the populated database. This includes startup verification and port binding. The first home and state requests have separate timings. The filesystem cache is left alone.
3. Each HTTP operation has one untimed warm-up, followed by 21 measured rounds by default. Each round rotates the order and sends one request at a time, opening a new local connection. Wall time ends at receipt of the body and connection close. Response hashing and semantic checks run outside the clock. Each of the three 60-row preview positions has its own series. Export ends with ZIP bytes in memory.
4. Projection includes reading events, hashing the trusted recipe and rebuilding the study on one open read-only database transaction. Graph construction alone starts from a materialized state. Both must match the served graph exactly. The history comparison starts immediately before the run and covers the run and 200 reviews.
5. Wall time uses the monotonic performance counter. The median and 95th percentile are the nearest ranks, positions 11 and 20 at 21 samples. The small sample count cannot characterize rare stalls. Time spent in a browser, user interaction, GPU work and disk writes of exported archives are outside the measurement.
6. HTTP CPU samples are deltas for the server process. In-process samples use the harness process CPU clock. Single-step parent CPU excludes child parser and analysis workers. Windows CPU counters may advance in coarse ticks, so a short operation may report zero. Windows memory is peak working set and Linux memory is maximum resident set. Server and harness peaks are separate and cannot be added. Unsupported counters are null.

每个 HTTP 项目预热一次，再按轮换顺序串行运行 21 次。第 11 和第 20 个有序样本分别作为 p50 与 p95。授权复算、冷进程启动和 ZIP 离线核验只测一次。CPU 时间不包含子进程时会低估完整计算开销。Windows 计时粒度较粗，短操作可能显示零。内存分别取服务进程和测量进程峰值，不能相加。测量未清空文件系统缓存，未测浏览器渲染、GPU 或多人负载。

## Baseline / 初次测量

One workstation, Verid 0.1.0. Windows used CPython 3.12.10 and SQLite 3.49.1. WSL used CPython 3.12.3 and SQLite 3.45.1 on the same host-mounted work volume. Each runtime generated a separate database from identical synthetic records. Compare within each platform. Differences in Python version, file access and background load make cross-platform speed ratios unreliable. Times and CPU means are in milliseconds unless otherwise specified.

同一设备上分别用 Windows 和 WSL 创建相同输入的合成库。两边使用不同版本的解释器和 SQLite，WSL 通过挂载盘读写。请在同一系统内比较前后版本。以下时间及每次调用的平均 CPU 消耗以毫秒计。

| Operation / 操作 | Windows p50 / p95 | WSL p50 / p95 | Windows CPU | WSL CPU |
| --- | ---: | ---: | ---: | ---: |
| HTTP · State / 状态 | 28.25 / 32.95 | 86.68 / 234.09 | 7.44 | 13.63 |
| HTTP · First page / 首页预览 | 29.77 / 33.17 | 126.79 / 178.29 | 12.65 | 15.07 |
| HTTP · Middle / 中页预览 | 29.54 / 32.58 | 125.34 / 221.53 | 10.42 | 15.10 |
| HTTP · Last / 尾页预览 | 30.76 / 32.08 | 100.45 / 247.69 | 11.16 | 14.80 |
| HTTP · CSV difference / 文件对比 | 33.62 / 35.53 | 123.09 / 222.52 | 13.39 | 18.35 |
| HTTP · History / 历史 | 30.68 / 33.82 | 104.40 / 169.59 | 14.88 | 14.80 |
| HTTP · Ledger / 账本核验 | 28.43 / 33.89 | 155.93 / 222.92 | 8.93 | 16.45 |
| HTTP · ZIP / 导出 | 48.75 / 62.59 | 412.35 / 671.47 | 30.51 | 55.53 |
| Projection / 研究投影 | 6.82 / 8.98 | 24.10 / 74.82 | 5.95 | 7.40 |
| Graph only / 构图 | 0.38 / 0.58 | 0.39 / 0.42 | 0.74 | 0.38 |

| Single observation / 单次观测 | Windows | WSL |
| --- | ---: | ---: |
| Empty database / 空库初始化 | 4.95 | 88.64 |
| Import previous CSV / 导入旧版 | 180.38 | 261.74 |
| Import current CSV and statements / 导入新版及声明表 | 313.14 | 319.72 |
| Bulk creation of 100 claims / 录入声明 | 9.14 | 134.11 |
| Approved run / 授权复算 | 204.52 | 519.17 |
| Bulk creation of 200 notes / 录入复核 | 20.92 | 127.56 |
| Launch to private link / 启动至私有链接 | 183.60 | 870.73 |
| First GET / 首个页面请求 | 13.81 | 5.95 |
| First state / 首次读取状态 | 42.77 | 108.34 |
| Verify ZIP without replay / 离线核验导出包 | 514.33 | 387.21 |
| Server CPU before stop, ms / 服务累计 CPU | 2609.38 | 3761.01 |
| Server peak / 服务峰值 (MiB) | 37.70 | 34.79 |
| Harness peak / 测量进程峰值 (MiB) | 41.46 | 39.10 |

The baseline code digest was `520c6e38b65a05b921678b6b2c7e02408a14626340ce1cdbbe16b30390f6d07d`. The tool computes SHA-256 over canonical JSON mapping the project-relative names of the launcher, workload tool, top-level Verid Python modules and worker isolation module to SHA-256 of their source bytes. Changing these files during a run aborts the measurement. An overlapping WSL repeat hit that guard and was discarded.

## First revision / 第一轮优化

Preview and file comparison now project the file events. Export reuses the verified object bytes in its read transaction. The table below measures those changes together using the original database on each platform. No analysis ran during either comparison. The measured source digest was `7b26f963c3e120bc2159f28602773dcec4447c28fc822cb02db2c6c3df16acdb`.

预览和文件对比改为只投影文件事件，导出在同一读取事务内复用已核验的对象内容。下表使用各平台原库，测量这两处修改合并后的表现。复测均未重新执行分析。

| Operation / 操作 | Windows p50 / p95 | WSL p50 / p95 | Windows CPU | WSL CPU |
| --- | ---: | ---: | ---: | ---: |
| HTTP · State / 状态 | 19.93 / 35.26 | 83.21 / 125.01 | 13.39 | 13.02 |
| HTTP · First page / 首页预览 | 20.27 / 26.57 | 95.61 / 150.65 | 4.46 | 7.26 |
| HTTP · Middle / 中页预览 | 14.99 / 21.74 | 91.86 / 121.47 | 2.23 | 7.14 |
| HTTP · Last / 尾页预览 | 15.30 / 27.36 | 86.56 / 230.34 | 7.44 | 7.03 |
| HTTP · CSV difference / 文件对比 | 8.46 / 30.16 | 107.27 / 205.63 | 7.44 | 11.37 |
| HTTP · History / 历史 | 26.51 / 40.77 | 83.23 / 141.15 | 14.88 | 14.97 |
| HTTP · Ledger / 账本核验 | 23.72 / 31.88 | 129.42 / 221.33 | 10.42 | 16.58 |
| HTTP · ZIP / 导出 | 48.22 / 65.05 | 164.09 / 217.94 | 30.51 | 35.45 |
| Projection / 研究投影 | 9.79 / 13.05 | 15.12 / 20.74 | 8.18 | 7.21 |
| Graph only / 构图 | 0.47 / 0.75 | 0.34 / 0.40 | 1.49 | 0.35 |

| Single observation / 单次观测 | Windows | WSL |
| --- | ---: | ---: |
| Launch to private link / 启动至私有链接 | 164.55 | 798.99 |
| First GET / 首个页面请求 | 3.08 | 5.78 |
| First state / 首次读取状态 | 41.02 | 145.33 |
| Verify ZIP without replay / 离线核验导出包 | 679.68 | 362.01 |
| Server CPU before stop, ms / 服务累计 CPU | 2140.63 | 2624.03 |
| Server peak / 服务峰值 (MiB) | 37.78 | 34.00 |
| Harness peak / 测量进程峰值 (MiB) | 42.01 | 39.35 |

WSL median export time fell from 412.35 to 164.09 ms. Its mean server CPU time fell from 55.53 to 35.45 ms. The Windows median for the middle preview fell from 29.54 to 14.99 ms. Windows export stayed close to the original result, with p95 rising from 62.59 to 65.05 ms. A separate repeat on unchanged Windows code shifted HTTP p95 by −3.14% to +13.20% depending on the endpoint. The observed ranges do not establish a confidence interval. WSL tail latency and the first state request still varied substantially.

WSL 导出中位耗时和服务平均 CPU 时间都下降。Windows 中页预览耗时也下降，导出没有观察到可靠改善。Windows 原代码重复运行一轮，各接口 p95 变化范围约为 −3% 至 +13%。单次测量差异应结合环境波动判断，尤其是挂载盘上的尾部延迟。

## Second revision / 第二轮优化

The server consolidated file metadata checks and added a per-session cache of parsed previews. A hit still reads and verifies the stored preview bytes. The current limits are four entries, 1 MiB of encoded content and 50,000 table cells combined. Views copy the requested page. Analysis and archive generation bypass this cache. The measured source digest was `d749c3fbbdde61464f5470d26617f97fec2dee06c1d12227f2e2f8b20f5b4392`.

本轮合并文件元数据检查，并在每次服务会话中保留已解析的表格。缓存命中后仍读取并校验存储字节。最多保留 4 项、合计 1 MiB 编码内容和 5 万个单元格。预览只复制本页，复算和导出始终绕过缓存。

| Operation / 操作 | Windows p50 / p95 | WSL p50 / p95 | Windows CPU | WSL CPU |
| --- | ---: | ---: | ---: | ---: |
| HTTP · State / 状态 | 29.87 / 32.89 | 56.43 / 113.42 | 11.90 | 11.80 |
| HTTP · First page / 首页预览 | 21.94 / 23.72 | 66.12 / 127.61 | 2.98 | 5.26 |
| HTTP · Middle / 中页预览 | 15.34 / 22.56 | 46.63 / 151.26 | 2.98 | 5.15 |
| HTTP · Last / 尾页预览 | 15.61 / 16.14 | 50.21 / 97.87 | 2.98 | 4.94 |
| HTTP · CSV difference / 文件对比 | 17.38 / 18.82 | 70.87 / 293.30 | 5.21 | 8.65 |
| HTTP · History / 历史 | 23.31 / 31.71 | 55.06 / 161.42 | 11.90 | 13.71 |
| HTTP · Ledger / 账本核验 | 28.16 / 30.35 | 106.74 / 173.99 | 10.42 | 15.00 |
| HTTP · ZIP / 导出 | 48.75 / 67.75 | 146.07 / 338.95 | 28.27 | 32.72 |
| Projection / 研究投影 | 6.58 / 7.19 | 16.36 / 28.17 | 6.70 | 7.35 |
| Graph only / 构图 | 0.37 / 0.46 | 0.36 / 0.43 | 0.74 | 0.37 |

| Single observation / 单次观测 | Windows | WSL |
| --- | ---: | ---: |
| Launch to private link / 启动至私有链接 | 168.71 | 1069.01 |
| First GET / 首个页面请求 | 4.54 | 4.81 |
| First state / 首次读取状态 | 56.15 | 95.09 |
| Verify ZIP without replay / 离线核验导出包 | 538.30 | 403.67 |
| Server CPU before stop, ms / 服务累计 CPU | 1843.75 | 2292.42 |
| Server peak / 服务峰值 (MiB) | 38.21 | 35.62 |
| Harness peak / 测量进程峰值 (MiB) | 41.54 | 39.21 |

Compared with the first revision, server peak working set rose by 0.43 MiB on Windows. WSL peak RSS rose by 1.62 MiB. Median WSL middle-page time fell from 91.86 to 46.63 ms, while its p95 rose from 121.47 to 151.26 ms. Windows file comparison had a higher median and a lower p95. The HTTP results include both changes as well as system variation. The direct comparison below examines the cache by itself.

## Cache cost and benefit / 缓存代价与收益

`--pair-cache` runs the same read-only service methods on the same database, with one warm cache and one uncached path. It alternates which path goes first for 21 rounds. Each timed call includes opening the ledger and reading verified objects. The HTTP layer is outside this test. Every result must match its uncached reference exactly. The measured source digest after adding this comparison was `365e285720dcf8d947a929ef8406e1800dff9a13faef2b774ac7b90bd4921079`.

| Direct service / 直接调用 | Windows p50 / p95 | WSL p50 / p95 | Windows CPU | WSL CPU |
| --- | ---: | ---: | ---: | ---: |
| Middle, uncached / 中页无缓存 | 1.65 / 2.29 | 51.79 / 55.79 | 1.49 | 5.00 |
| Middle, warm / 中页有缓存 | 0.99 / 1.39 | 50.78 / 78.16 | 1.49 | 4.44 |
| Compare, uncached / 对比无缓存 | 4.59 / 6.57 | 68.53 / 91.95 | 5.21 | 8.57 |
| Compare, warm / 对比有缓存 | 3.02 / 4.82 | 66.03 / 90.38 | 2.23 | 7.03 |

For the two 4,000-row tables, Python's allocation tracer measured 2,168,940 bytes retained after loading and 2,168,908 bytes released after clearing on both platforms. Tracing ran in a separate pass after the latency measurements. This is roughly **2.07 MiB of Python allocations**. The encoded budget does not bound parsed object memory. The peak process measurements above also include SQLite, HTTP and ZIP handling. Allocator reuse can keep RSS high after the cache is cleared.

The service-level median improved in both direct comparisons. The WSL middle-page p95 increased. Keep the present limits while testing more sizes and I/O conditions. This case fits in two entries, so it does not predict the cost of evicting entries, a first uncached read or concurrent access.

在同一进程中交替开关缓存，直接调用只读服务接口，每种模式各 21 轮。两端每次响应均与无缓存参考值一致。Windows 中页中位耗时从 1.65 降至 0.99 毫秒，对比从 4.59 降至 3.02 毫秒。WSL 中页从 51.79 降至 50.78 毫秒，但 p95 升高。两张表的 Python 跟踪分配约为 2.07 MiB。编码预算并非实际内存上限。保留现有上限，仍需用更多文件测量淘汰、首次加载和并发访问。

## Evidence checks / 证据核对

The tool checks every measured HTTP response against the warm-up digest and verifies the final ZIP in memory with no replay. Each platform retained exactly the same 19 digests across the baseline and both revisions. These cover the SQLite file, audit head, source CSV, canonical table, analysis code, numerical output, chart, graph, links, claims, canonical state and all eight HTTP responses. The unmodified Windows repeat also matched all 19.

两轮修改在 Windows 及 WSL 分别对照本地基准的 19 项摘要，全部一致。下表列出两平台间也相同的摘要。新建数据库含独立时间戳，完整图还包含各自的 Python 环境，因此跨平台核对关系时单列关系边。完整导出包只在相同数据库和相同审查版本之间比较。

| Same on both platforms / 跨平台相同 | SHA-256 |
| --- | --- |
| Original CSV / 原始 CSV | `a1390e53ceb0bc98e733e9d7ccaf2ea569c94382cfcaf8d1f9f9566bdcd260ef` |
| Normalized input / 规范化输入 | `52f51f76c659b8c9cf585b5ed4e925a64dc51fe952253cf2a0c746a5e1d6d0ce` |
| Analysis code / 受信配方 | `53f42ec0ba228c41248c82a03df3a4e0fd0e41ae89db612ca4c9c1ac46756ea0` |
| Numerical result / 复算输出 | `8526e844413fedc6ef54d334f7e126bb42e607470c3c7748207b211a38ceacfe` |
| Chart / 图表 | `b22c003dbcf512fdd9d599d5ef3e2539e397af5fb2a445e97a1bce9831ed4f4d` |
| Typed links / 关系边 | `ea17c56e6867039b54bfbfb5ff697721f99fdce78cf4c83685e7b3caf9f96602` |

The local CLI also refused ten invalid cases on Windows. These covered missing or conflicting consent, an unsafe label, two out-of-bounds workload sizes, an excessive repeat count, two existing targets, an unknown workspace and an incompatible comparison. The checks did not change retained study data.

These are measurements of the source snapshots recorded here. The profiler was later hardened to reject abbreviated option names and explicitly report a ZIP-only change even if the archive size changes. For each subsequent release, create a new baseline and repeat the comparison. An intentional report edit can change the export digest while leaving the underlying measurements and graph untouched. The tool still returns a difference and names the affected digest.

这些结果对应各次测量时的代码快照。后续版本应重新建立基准并复测。报告内容变动会影响归档摘要，即便数值和关系完全未变，工具也会明确标记导出响应差异。

## Evidence lookup / 证据查询

Run `node tools/graph-index.mjs` with Node 22+. Synthetic directed graphs include parallel edges and self-links. Compare every ordered result to scanning, check a replacement snapshot, and compare serialized input before and after. One warm-up and 40 alternating pairs of 100 lookups report p95 of batch means. Index creation is separate.

Windows Node 22.23.2 单次实验，25 节点、100 边建索引 0.153 ms，扫描与复用索引批均值 p95 为 36.98 与 0.807 µs。500 节点、2000 边分别为 0.461 ms、77.70 与 0.194 µs。仅合成查询，未测页面渲染、真实研究规模、端到端延迟或内存收益。These are synthetic lookup timings only. DOM rendering and end-to-end latency are excluded.
