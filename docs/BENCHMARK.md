# Verid · Synthetic evidence benchmark

[English](#english) · [中文](#中文) · [Corpus and runner](../tools/benchmark.py) · [Independent checks](../tests/test_benchmark.py)

## English

The benchmark asks whether Verid reproduces **a fixed set of planted findings**. Seven observation tables and one separate declaration sheet are generated in memory. Every value is synthetic. The declaration sheet contains reported numbers, tolerances, units and source requirements. The answer key stays outside that sheet.

### Reproduce

Run from the repository root with a supported 64-bit CPython installation.

```sh
python -B tools/benchmark.py --approve --summary
python -B tools/benchmark.py --approve
python -B -m unittest tests.test_benchmark -v
```

The summary and full commands each perform a new complete run. On Windows, `py -3.12` can replace `python`. The CLI requires an explicit `--approve` grant for this invocation. The end-to-end test supplies this grant for its fixed synthetic replay. Nothing is sent to a network service.

1. Open an empty study in a private temporary subdirectory of `.work/benchmark`. Import all eight CSVs with the synthetic license through the application's service API.
2. Read back the declaration sheet and submit every numeric claim using the same manual-entry operation as the workbench. Register the four source requirements. Record each pre-run status.
3. Approve one isolated analysis of each observation table. Verify the ledger, reopen the study read-only and follow the evidence graph from each claim to its source, input and result, or to its missing-data node. Check the run, code, environment and chart edges.
4. Compare the results with fixed rational answers, source locations, known signs and influential samples. Delete the disposable study and emit a single canonical JSON line on stdout. The runner never opens an existing review database.

Exit code 0 indicates all checks passed. Code 1 indicates a completed comparison with discrepancies. Code 2 indicates a rejected or incomplete run. A failed run is never credited as a successful benchmark.

### What is measured

The following counts were observed with Windows CPython 3.12 and 3.14 and Ubuntu under WSL with CPython 3.12. The rows use different denominators. Do not combine them into a single accuracy rate.

| Decision | Positive means | TP | FP | FN | TN | Unscored |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Numeric claim, 39 eligible | Outside the declared absolute tolerance | 16 | 0 | 0 | 23 | 0 |
| Input availability, 41 claims | Referenced raw dataset absent | 2 | 0 | 0 | 39 | 0 |
| Explicit file requirement, 4 records | Named required file absent | 2 | 0 | 0 | 2 | 0 |
| Counterevidence, 7 datasets × 9 flags | A specific review warning applies | 9 | 0 | 0 | 54 | 0 |

TP and TN mean correctly detected positives and negatives. FP and FN mean false alarms and missed positives. Unsupported outcomes appear under `unscored`. The same two absent files occur in both availability checks. Their claims have null numeric results and do not enter the first row.

The corpus exercises deterministic comparison rules. It cannot estimate performance on real research, prove data authenticity, assess statistical significance or test automatic extraction from arbitrary documents. A correct pooled number can coexist with strong counterevidence. Manual entries here are API submissions and do not measure usability.

### Follow individual findings

The full JSON contains the case definitions' expected answers and the application's actual answers, together with file and code hashes. `claim_id`, `source_id`, `data_id` and `run_id` are the IDs from the disposable study. The field `record` is a stable label in `reported.csv`. CSV row numbers include the header. The source cell is column E for a claim and C for a requirement. A null result stays null when the underlying data is missing.

| Record or dataset | Check |
| --- | --- |
| B07 and B08, E8–E9 | A difference of 2 accepts a deviation of exactly 0.000000000001 at that tolerance. Twice the deviation fails. |
| R01 and R02, E12–E13 | The exact answer is 1/3. A report of 0.333333333333 fails at zero tolerance and passes at 0.000000000001. |
| R04 and R05, E15–E16 | The error of 0.33 relative to 1/3 is exactly 1/300. The two tolerances straddle it. R06 also checks inadequate rounding to 0.34. |
| Negative and zero cases | The signed differences are −2 and 0. Sign reversal, a negative zero literal and nonzero deviations near zero are scored independently. |
| `influence.csv` | The pooled difference is 1. Omitting T02 at raw row 5 changes it to −1. Omitting C01 makes it zero. Batch A also has zero difference. |
| S01 and S02, E32–E33 | The pooled means are 7/2 and 15/2. Their difference is +4. Both batch differences are −1, so equal batch weighting reverses the sign. A reported pooled −1 fails even though it describes each batch. |
| `incomplete.csv` | Group sizes are 1 and 2. One removal would empty an arm and is excluded. Neither batch contains both groups, so the balanced difference is unavailable. |
| M01 and M02, E41–E42 | `calibration.csv` and `replication.csv` are deliberately absent. Q01–Q04 at C43–C46 separately test two absent requirements and two present ones. |

The test suite independently deletes each eligible row, recalculates the means and checks the first source row attaining each bound. It also reconstructs the exact numeric labels from the serialized CSVs. There is no random draw. All planted errors are defined by record ID. The report excludes timestamps, computer paths and platform-specific facts. Its hashes change when the covered code or input bytes change.

## 中文

本基准检验一组事先写明答案的合成案例。七张原始数据表与一张独立声明表全部在内存中生成。声明表只包含报告数值、容差、单位和文件要求，判定答案保存在测试代码中。

### 运行和权限

在仓库根目录运行上方命令。`--approve` 仅授权当前这一轮的七次固定合成分析。省略它会拒绝运行。`--summary` 只缩短输出，仍执行完整流程。测试中的端到端用例会为固定案例单次授权。

程序在项目内创建临时空库，通过与工作台相同的服务接口导入八个 CSV，从预览逐行提交手动声明并登记四项原件要求。每份数据均经过独立受限进程计算。随后校验账本，以只读方式重新打开并追踪声明、原件、计算和图表之间的关系。正常结束后清理临时库。标准输出是一行可重复比较的 JSON，不包含电脑路径、时刻或平台标识。

返回码 0 表示全部通过，1 表示完成比较但有差异，2 表示授权被拒或流程未完成。失败的运行不记为通过。

### 判读结果

上表四行分别对应数值冲突、声明引用的原件缺失、显式文件要求缺失和反证提示。TP 是正确检出，FP 是误报，FN 是漏报，TN 是正确排除。`unscored` 单列无法评分的结果。

本次固定样本中，39 条可计算的声明有 16 条冲突、23 条相符。另外两条声明缺少原始数据，其数值结果保留为空。四项原件要求中有两项缺失，指向同样的两份缺失文件。七组数据分别核对九类提示，共有 9 个应提示项和 54 个无需提示项。四类判断的误报、漏报及未评分数分别为零。不同类别使用不同分母，不应相加汇总为总准确率。

### 逐条回查

完整 JSON 中的 `record` 对应声明表行标识，`claim_id` 对应本轮声明编号，`locator` 指向原始单元格。`expected` 是独立预设答案，`observed` 是系统实际复算值。分数保留精确形式。数值声明在 E 列，文件要求在 C 列，表头计入行号。

- B07 与 B08 检查绝对容差的边界。R01 与 R02 检查循环小数 1/3 在零容差和极小容差下的区别。R04 与 R05 的容差分别略低于和略高于精确误差 1/300。
- `influence.csv` 的原始差值为 1，去掉第 5 行 T02 后变为 −1，去掉 C01 后变为 0。
- `simpson.csv` 的合并差值为 +4，两个批次内的差值均为 −1。S01 的合并差值可以复现，同时必须提示分批后方向相反。S02 将批次差值写成合并差值，应判为冲突。
- `incomplete.csv` 两组样本数为 1 和 2。去掉唯一对照会使一组为空，因此排除该次删行。批次内都缺一组，等权差值不可得。
- M01、M02 引用故意缺失的原件。Q01 至 Q04 单独核对文件要求，避免把缺少证据误记成数值错误。

测试另行逐条删除记录并重新求均值，复核影响最大的样本与来源行号。结果仅限此固定合成集，不能外推真实科研材料的误报率，也不能证明数据真实、统计显著、自动提取准确或界面易用。
