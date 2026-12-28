# Column mean · 列均值复验

## Scope · 适用范围

Use only an authorized synthetic table. This profile accepts an active CSV or a supported single-sheet XLSX with a unique header row. Pick one column and a known unit. Every data row is included (1–256). Cells and the claim must be plain decimal numbers with at most ten integer digits and nine fractional digits. No blank cells, formulas, exponent notation, implicit rounding, row filters, OCR or extraction from prose. Other columns may contain text within the existing import limits.

仅使用获准的合成表格。选择当前版本的 CSV 或支持的单表 XLSX，首行表头须唯一。选一列并明确单位，所有数据行均参与计算（1–256 行）。选中列和声明仅接受普通十进制数，最多十位整数、九位小数。不跳过缺失值，不解析公式或科学记数法，不筛选行，不从图片或正文提取。3/20 表示精确分数 0.15，判断相等不做舍入。

## Try it · 试用

Save this synthetic CSV and import it into an empty workspace with permission. Import writes the sender's local study. Subsequent preview, export and verification work in read-only mode. 保存下面的合成 CSV，显式批准后导入空白工作区。首次导入写入发送方本地研究，后续预览、导出及复验均可只读运行。

```csv
station,reading,private_note
A,2.5,omit-A
B,4.5,omit-B
C,8,omit-C
```

1. **Sources → Check column mean**. Choose column 2 and unit 1, claim 4, approve preview. The exact mean is 5. 在**材料库 → 核对列均值**选择第 2 列，单位 1，输入声明 4，批准本机预览。复算结果为 5，与声明冲突。
2. Check every value and field. Cancel or approve a local download. Record SHA-256 separately. 核对完整 JSON，取消或批准本地保存。通过独立可信渠道取得摘要，不要依赖和包一起收到的摘要。
3. In another workspace use **History → Verify column mean**. Choose the JSON and enter the digest. Compare a second package to distinguish duplicate content, overlapping sources and changed claims. 在另一工作区用**审计历史 → 复验列均值**，选文件并输入摘要。可再选一份比较。结果在弹窗中分开显示，不写入接收库，不按本地编号合并。

## Offline CLI · 离线命令行

From a trusted checkout or portable package replace DIGEST with the 64 hexadecimal digits. Use python3 on Linux or py -3.12 on Windows. 在可信源码或便携包目录运行，DIGEST 换为独立取得的摘要。Windows 可用 py -3.12。安装版 Verid.exe 可直接调用 check-mean，文件使用绝对路径。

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
