# 两版测量表的独立复核 / Independent review of two table versions

Verid 0.1.16 练习。仅使用下列虚构数据，在空白研究中操作。已发布的 0.1.15 没有六序拆解或尝试记录。
Verid 0.1.16 walkthrough. Use an empty study and the invented measurements below. The released 0.1.15 predates the six-order view and attempt logs.

## 1 · 准备原件 / Prepare the originals

把两段分别存为 UTF-8 纯文本，文件名均为 draw.csv，放入不同目录。不要覆盖旧文件。此次假设 site 是稳定站点编号，length 的实验单位是 cm，notes 不参与统计。真实核验时要另查采集记录，不能凭表头推断。
Save the two UTF-8 files with the same filename in separate directories. In this example only, site identifies a station across visits and length is in cm. Check these assumptions against a field log before comparing. Ignore notes.

**v1/draw.csv**

```csv
site,length,notes
A,18,omit-A
B,20,omit-B
C,22,omit-C
```

**v2/draw.csv**

```csv
site,length,notes
C,30,omit-C
A,18,omit-A
D,24,omit-D
```

## 2 · 固定声明 / Pin the claim

1. 在材料库导入 v1，标为合成。选择「核对均值或方差」→ C2 length → cm → 总体方差，输入 8/3。预览所选列并核对离均差平方和 8，分母 3。选择「记录到本地证据图」并确认。只有想保留此声明时才记录。
   Import v1 as synthetic. Choose **Check mean or variance**, column 2, cm, population variance and claim 8/3. Verify the sum of squared deviations is 8 and divisor is 3. Use **Record in local graph** only if you intend to append this claim.
2. 将 v2 导入同一研究。打开证据图中的 Z 声明 →「换版影响试算」。核对锁定原件、版本及统计方法，选 v2 和 C1 site。若文件单位未知，只有在实验记录支持时才勾选沿用 cm。换选版本或键后重新确认。若无法确认键，保留仅按位置比较。
   Import v2 in the same study. Open the Z claim in the graph and choose **Source change impact**. Check the pinned version and method. Select v2 and key C1. Only assume cm if justified. Confirm again after changing versions or keys. Leave the key unset if correspondence is uncertain.
3. 核对共同键 A、C 对应行 2→3、4→2，旧版独有 B 在第 3 行，新版独有 D 在第 4 行。展开两份原件的 SHA-256。发现配错就取消，重新检查本地原件。唯一但含义错误的键仍可能产生貌似合理的对应。
   Check the two pairs and the removed and added rows against the originals. Row numbers include the header. Check both source hashes. Cancel if the pairing is wrong. Unique keys may still be semantically wrong.

## 3 · 手算与反例 / Independent calculations

对 n 个观测，先求平均值。各值减均值、平方、求和，再除以 n 得总体方差。样本方差除以 n−1。也可把所有无序两两差的平方相加，再除以 n 乘以相应分母。
For n values, divide the sum of squared deviations from the mean by n for population variance or n−1 for sample variance. Independently sum squared differences over all unordered pairs and divide by n times that divisor.

| 路径 / Order | 数列 / Values | 总体方差 / Population variance (cm²) | 步差 / Increment |
|---|---|---:|---:|
| 原版 / Start | 18, 20, 22 | 8/3 | — |
| 移除 B / Remove B | 18, 22 | 4 | 4/3 |
| 更新 C / Update C | 18, 30 | 36 | 32 |
| 加入 D / Add D | 18, 30, 24 | 24 | −12 |

- **换序 / Order.** 展开六种顺序。先加 D，再更新 C，最后移除 B，方差依次为 5、21、24。更新差值从 32 变为 16，总差仍为 64/3。两条路径的中间表均为算术假设，不能推断独立因果。
  Adding D first changes the update increment from 32 to 16. All six paths have the same total, 64/3. Intermediate tables are hypothetical and provide no independent causal effects.
- **抵消 / Cancellation.** 另存对照版为 C=20、A=18、D=22。两版总体方差都为 8/3，但默认三步是 4/3、−3、5/3。
  Keep the original intact. For a new comparison with these three readings the steps cancel exactly, even though C changed.
- **分母 / Divisor.** 用原版另记样本方差 4，对照版只保留 A 和 D。两张全表可算，唯一共同键 A 使共同组分母为 0，不能展示拆解。重复键不得配对。留空测量值会阻止整列试算。
  Record sample variance 4 on v1 in a fresh exercise. With just A and D in v2 both full samples are valid. One shared key gives a zero sample divisor, so no breakdown is defined. Do not pair duplicate keys or impute missing measurements.

## 4 · 授权保存与只读复验 / Save and reopen read-only

「预览差异报告」中核对范围、行号和 JSON。确认后只下载选中的一条声明报告。单独保存可信 SHA-256。在空白只读工作区打开「审计历史 → 复验差异报告」。先选 JSON 并输入摘要，核对报告自述的列、单位假设、分母及配对。仅在另有权限时，按 v1、v2 顺序选择两份原件并批准复算。
Preview the scope and JSON, then explicitly approve one local download. Keep its trusted SHA-256 separately. In **Event history → Verify comparison report**, select the saved JSON and enter that digest. Review its unverified claims before choosing either file. Authorize both originals separately from report access. Select v1 first, v2 second.

在包含 launch.py 的目录执行下列命令，用单独保存的摘要替换 DIGEST。
From the directory containing launch.py, replace DIGEST with the independently retained report digest and adjust the file paths.

```text
python -I -B launch.py check-impact verid-impact.json v1/draw.csv v2/draw.csv --expect-sha256 DIGEST --approve
```

核对 originals_checked 为 true、delta 为 64/3 和 order_check.paths 六条结果。current_status 仍为 unknown。报告不含原件或键值，精确结果、行号和摘要可关联。完整包未加密，撤回不能召回既有副本。
Expect both originals checked and six paths. Current permission, withdrawal, identity and scientific validity remain unknown. Exact numbers, positions and hashes are linkable. Full packages are unencrypted. Withdrawal cannot recall existing copies.

## 5 · 中断后 / After interruption

上述 JSON 用 check-impact 复验。只有另行核验完整研究 ZIP 时，才用 [核验回执与尝试记录](DIAGNOSTICS.md) 中的 verify --attempt。缺少完整提交时保留未知，检查退出码、文件占用和进程状态。先仅核验，重新授权后另选新记录名复算。审计历史 → 查看核验回执可对照两次尝试。后一次成功不能改写第一次结果。

Use check-impact for this JSON. For a separate study ZIP, follow [attempt diagnostics](DIAGNOSTICS.md). If a final commit is missing, preserve the unknown result. Check the process and file access before inspecting without replay. A fresh replay requires a new approval and output filename. Compare the logs under **Open receipt**. Later success never resolves an earlier unknown outcome.
