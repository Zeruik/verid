# Column statistics · 列统计复验

## Scope · 适用范围

Use only an authorized synthetic table. This profile accepts an active CSV or a supported single-sheet XLSX with a unique header row. Pick one column and a known unit. Every data row is included (1–256). Cells and mean claims must be plain decimal numbers with at most ten integer digits and nine fractional digits. No blank cells, formulas, exponent notation, implicit rounding, row filters, OCR or extraction from prose. Other columns may contain text within the existing import limits.

仅使用获准的合成表格。选择当前版本的 CSV 或支持的单表 XLSX，首行表头须唯一。选一列并明确单位，所有数据行均参与计算（1–256 行）。选中列和均值声明仅接受普通十进制数，最多十位整数、九位小数。不跳过缺失值，不解析公式或科学记数法，不筛选行，不从图片或正文提取。3/20 表示精确分数 0.15，判断相等不做舍入。

## Try it · 试用

Save this synthetic CSV and import it into an empty workspace with permission. Import writes the sender's local study. Subsequent preview, export and verification work in read-only mode. 保存下面的合成 CSV，显式批准后导入空白工作区。首次导入写入发送方本地研究，后续预览、导出及复验均可只读运行。

```csv
station,reading,private_note
A,2.5,omit-A
B,4.5,omit-B
C,8,omit-C
```

1. **Sources → Check mean or variance**. Choose column 2 and unit 1, claim 4, approve preview. The exact mean is 5. 在**材料库 → 核对均值或方差**选择第 2 列，单位 1，输入声明 4，批准本机预览。复算结果为 5，与声明冲突。
2. Check every value and field. Cancel or approve a local download. Record SHA-256 separately. 核对完整 JSON，取消或批准本地保存。通过独立可信渠道取得摘要，不要依赖和包一起收到的摘要。
3. In another workspace use **History → Verify mean or variance**. Choose the JSON and enter the digest. Compare a second package to distinguish duplicate content, overlapping sources and changed claims. 在另一工作区用**审计历史 → 复验均值或方差**，选文件并输入摘要。可再选一份比较。结果在弹窗中分开显示，不写入接收库，不按本地编号合并。

## Two denominators · 两种方差

Create a second synthetic file and choose column 2, unit cm. Enter the claim in cm². Keep all three observations. Save each preview separately and compare in History. 导入另一个合成文件，选第 2 列，单位 cm，声明用 cm²。分别保存，在审计历史中比较。

```csv
row,length
A,18
B,20
C,22
```

| Method / 方法 | Claim / 声明 | Recomputed / 复算 | Check / 核验 |
| --- | --- | --- | --- |
| Sample / 样本 | 4 | 8 ÷ (3 − 1) = 4 | Match / 相符 |
| Population / 总体 | 4 | 8 ÷ 3 = 8/3 | Conflict / 冲突 |
| Population / 总体 | 8/3 | 8/3 | Match / 相符 |
| Population / 总体 | 16/6 | 8/3 | Equivalent / 等值 |

The exact mean is 20 cm. The squared deviations are 4, 0 and 4 cm². Choose the denominator that fits the research design. Verid does not infer it. A single observation has population variance zero and undefined sample variance. No missing observations are dropped. Percent inputs use squared percentage points. Ratios remain dimensionless.

精确均值为 20 cm，离均差平方为 4、0、4 cm²。研究者须根据研究设计选择分母。单条观测的总体方差为零，样本方差无定义。缺失值拒绝，百分数按百分点的平方计算，无量纲比值仍为无量纲。

The profile `verid-column-variance/1` records `sample-variance/exact-1` or `population-variance/exact-1`, n, the exact center, sum of squared deviations, divisor, squared unit and variance. Only these fixed recipes run. Each result binds the ordered column projection and each claim binds its result. A method change stays separate. Equivalent fractions are identified using exact arithmetic. Variance claims accept a decimal or fraction with up to 44 integer digits, 18 decimal places or 24 positive denominator digits. No rounded tolerance is applied.

新版方差包记录算法版本、行数、精确均值、离均差平方和、分母、单位幂和方差。只运行内置算法。原件摘要、版本、列、行、单位与有序数值绑定运算结果，声明引用结果摘要。不同方法分开比较，相同方法用精确分数识别等价写法。方差声明可用十进制或分数，整数部分或分子最多 44 位，小数部分最多 18 位，正整数分母最多 24 位。无舍入容差。可携带包只读，不写入研究图或审查历史。

```sh
python3 -I -B launch.py check-stat verid-variance.json --expect-sha256 DIGEST --source-table length.csv
```

Replace DIGEST with the independent SHA-256. Omit the optional original to check only the packet. The command also accepts legacy mean packets. The older check-mean command rejects variance. 用单独取得的摘要替换 DIGEST。未另行授权原件时省略 --source-table 及文件名。check-stat 兼容旧均值包，check-mean 只接受均值。

## Offline CLI · 离线命令行

From a trusted checkout or portable package replace DIGEST with the 64 hexadecimal digits. Use python3 on Linux or py -3.12 on Windows. 在可信源码或便携包目录运行，DIGEST 换为独立取得的摘要。Windows 可用 py -3.12。安装版 Verid.exe 可直接调用 check-stat 或 check-mean，文件使用绝对路径。

```sh
python3 -I -B launch.py check-mean verid-mean.json --expect-sha256 DIGEST
python3 -I -B launch.py check-mean verid-mean.json --expect-sha256 DIGEST --source-table local.csv
```

The first command verifies the packet and computes the exact mean. The second requires separate permission to read a local original. It also checks the original bytes and all selected cells using the isolated parser. Only then is source_checked true. Exit 0 means the check completed. A numeric conflict still returns 0 with status conflict. Invalid packets return 2. 仅第二条命令额外核对独立获准的原件字节、列和所有行。检查成功不代表数值一致，请看 claim.status。无效包返回 2。

## Trust boundary · 信任边界

The canonical JSON profile verid-column-mean/1 links the complete ordered projection to arithmetic-mean/exact-1 by SHA-256, then links the claim to that result. Byte comparison rejects duplicate keys, unrecognized fields and inconsistent dependencies. The outer digest identifies the snapshot. Source version and units are sender assertions. A coherent replacement with a new digest can pass a packet-only check. It cannot demonstrate the original measurements, authorship, permission or validity of a conclusion.

包内含精确值、原件摘要、版本、位置和单位。列投影、精确均值和声明由摘要串联。原件文件、路径、名称、表头、其他列和批注不随包导出。数值可能本身就是身份编号，原件摘要可关联同一文件，区间摘要也不保证匿名。版本和单位由发送方声明。重新制作的自洽包可以通过包内检查，因此需要独立摘要，必要时另行核对原件。没有自动发送、外部模型、跨库编辑或合并。

Changing the column, unit or stated value clears consent, including during a pending preview. Review again before saving. Uncheck approval or cancel to leave without a download.

更改列、单位或声明值会撤销预览授权，已发出的预览响应也会失效。请重新核对，取消勾选保存许可或关闭预览即可放弃下载。
