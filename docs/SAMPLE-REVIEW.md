# Synthetic sample and chart review / 合成样本与图表核验

Use the 0.1.18 CLI. The published 0.1.17 executable lacks this command. No archive migration. Return to the original program for earlier archives and retain separate chart files. The command reads local plaintext, including linkable labels, positions and digests. Use only invented material. No upload, automatic approval, identity check or scientific verdict.

请使用 0.1.18 命令行。已发布的 0.1.17 不含该命令。无需迁移研究档案。可用旧程序读取原档，另存图表材料。本地明文中的标签、位置和摘要可关联。仅使用虚构材料，不上传，不自动批准，也不判定身份或研究真实性。

## First exercise · Four tiles / 初次练习 · 四片色砖

From the source checkout containing this lesson, use an interactive terminal and Python 3.11+.
The original release download predates this helper. It runs the unchanged 0.1.18 CLI.
This interactive source lesson was verified on Linux x86-64 with CPython 3.12.16; Windows, installed packages and ARM have not been tested for this lesson.
在含本练习的源码根目录，用 Python 3.11+ 和交互终端运行。原发行包未附此脚本，练习调用原版 0.1.18 命令行。
本练习已在 Linux x86-64 / CPython 3.12.16 实测，尚未对 Windows、安装包和 ARM 实测。

    python -IBS -X utf8 tools/sample-lesson.py

The first line names a new local `tiles-*` folder. Open it alongside the terminal.
Press Enter without typing to stop at any prompt. Earlier files remain. Rerunning creates another folder.
首行是新建的本地目录名。请同时打开该目录。任一步直接回车即可停止，已有文件保留，重跑另建目录。

1. **READ** · Inspect the five invented rows first. Only Y rows count. T2 is the sole B/Red tile and is excluded.
   先看五行虚构记录，只纳入 Y。唯一的 B/Red 色砖 T2 被排除。输入 READ 仅确认读取练习材料。
2. **KEEP** · Compare `raw.csv`, `kept.csv` and `revised/tiles.md`. Expect T1, T3, T4, T5 and the integer 4 at line 1, column 4. Row pairs count the header as row 1. Confirm only after checking `preview.json`.
   原始 5 条，筛选、纳入、稿件各为 4。核对以上编号和稿件第 1 行第 4 列的整数。行对从含表头的第 1 行起算。预览无回执，确认后查看 `sample.json`。
3. **PLOT** · Select the fixed tray × ink grid. A/Blue, A/Red, B/Blue and B/Red must give 2, 1, 1, 0 with denominator 4 each.
   选择固定的托盘与颜色交叉表。核对 `cells.json`、`table.csv` 和 `chart.svg`。四格分别为 2、1、1、0，分母都是 4。B/Red 是已声明的零频格，不能省略。
4. **CHECK** · Confirm only if the table and chart agree. Compare `proof.json` with `replay.json`. Both must say aligned with the same plot receipt. Then the lesson deliberately substitutes the sample receipt. Expect `wrong.json` to show hold, plot_pin_mismatch and null receipt.
   表图一致才确认。图表回执与重开回执应一致。最后故意错用样本回执，子命令应退出 2 并暂停，无新回执。练习识别这一预期错误后正常退出 0。

Check each `*.run.json` for CLI arguments and exit code, and `*.stderr` for errors. Both previews exit 0 without receipts.
The local `lesson.zip` includes the invented inputs, outputs and pins together. These controls check consistency only. Keep real pins independently.
每次调用的参数与退出码见 `*.run.json`，标准错误另存。两次预览均退出 0 且无回执。练习包明文共存材料和摘要，不能独立证明来源。
The fictional reviewer-only terms confer no rights. The prompts apply only to this exercise. Manual review remains required.
虚构的审稿范围声明不授予权利。提示仅用于本练习，仍须人工核实。脚本不接收外部文件。

## Optional regression test / 可选回归测试

From a source checkout / 在源码根目录运行

    python -B -X utf8 -m unittest tests.test_sample_cli
    python -IBS -X utf8 launch.py sample-review --help

The test creates a new temporary directory and demonstrates the arguments in tests/test_sample_cli.py. Seven synthetic pots yield six included records. The manuscript count is at line 1, column 4. The ordered cells Left/Gloss, Left/Matt, Right/Gloss and Right/Matt have counts 1, 2, 2 and 1. The fixture supplies both version inventories, comment mapping, current index, notes and independently selected binding arguments. A temporary test pin is a consistency control only.

测试在新临时目录生成两版清单、意见映射、来源索引、注记和关联参数。完整参数见 tests/test_sample_cli.py。7 件合成陶器纳入 6 件，稿件数字位于第 1 行第 4 列。左亮、左哑、右亮、右哑分别为 1、2、2、1。临时示例自取的摘要只能检查一致性。

## Review steps / 核验步骤

1. Select the two UTF-8 CSVs, key and inclusion rule. Use --approve and --approve-tables with --preview. Check the complete integer at --claim-at LINE COLUMN (one-based), denominator, omissions and row pairs. Recheck with --expect-preview PIN replacing --preview. Save the entire aligned JSON and retain its receipt separately.
   选择两张 UTF-8 表、键和筛选规则。预览并核对完整整数、分母、遗漏和行对。用已审预览摘要替换预览选项，另存完整结果并分开保管回执摘要。
2. Replace --expect-preview PIN with --against SAMPLE.json --expect-receipt PIN. Append --approve-plot --plot-group rack --plot-level Left --plot-level Right --plot-by finish --by-level Gloss --by-level Matt --plot-preview. For a single axis omit the second column and its levels. Review declared zero cells, up to 20 cells in all. An empty or unlisted included category stops declared-mode verification.
   以筛选回执重开，另行批准图表。单轴省略第二列和第二轴名单。显式名单保留零频格，共至多 20 格。纳入行空值或名单外类别会暂停。
3. Save decoded table_csv and chart_svg separately as UTF-8 LF with the final newline. Replace --plot-preview with --plot-table FILE --plot-svg FILE. To compare the resulting full JSON on a later run add --plot-proof FILE --expect-plot PIN. A sample receipt and a plot receipt are distinct. Without both plot evidence options the command only rebuilds the chart files for comparison.
   将解码后的表和图分别另存，保留末尾换行。用文件对替换图表预览。再核历史图表时同时提供图表回执文件和独立摘要。两项均省略时仅重建比对文件。两类回执不可混用。
4. Require exit 0, technical aligned and a nonempty receipt. A preview has no receipt. A hold may include an expected report. Keep originals and review blockers. Formatting changes alone can invalidate the exact byte check.
   仅退出码 0、状态 aligned 且有回执时技术核对通过。暂停时可能显示预期报告。保留原件并检查原因。仅改排版也会影响字节核验。
