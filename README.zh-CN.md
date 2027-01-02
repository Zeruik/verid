[English](README.md)

![Verid 个人项目 TechABJ](docs/images/brand.svg)

# Verid 0.1.18

[下载当前正式版 v0.1.18](https://github.com/Zeruik/verid/releases/tag/v0.1.18)。下文文件名与该版本一致。[上一版 v0.1.17](https://github.com/Zeruik/verid/releases/tag/v0.1.17) 仍可下载，适用于旧档读取及程序回退；程序回退不会降级数据。

0.1.18 命令行 · [核验合成样本计数与图表](docs/SAMPLE-REVIEW.md)。0.1.17 不包含该命令。

**0.1.17** · [两项声明的本地核对](docs/LINEAGE.md)。分别选择来源和数值，在审计历史另行授权原件复算。明文可关联，仅支持自有受限映射，第三方 RDF 互操作未验。

[从两版表格到差异报告与复算记录](docs/REVIEW-WALKTHROUGH.md)。展开六种顺序，核对分母。按需记录 ZIP 核验过程，缺少完整结束行时结果未知。

[精简测量审阅](docs/COLUMN.md#minimal-measurement-review) 可选择披露哪些判断，不附原件。0.1.14 尚未包含此功能，摘要也应保密。

[离线核对一至两份精简记录](docs/COLUMN.md)。先看第二次导出会额外透露什么，再决定是否提供。独立 Python 检查器无需安装 Verid。完整复算须另行授权明文完整包。记录与摘要均可能被关联。

[审阅修订分支](docs/COLUMN.md#revision-branches--审阅修订分支) · 重审时关系记录默认关闭。可选最小关系或私有事件快照，另存新包后再核对并批准关系文件。审查页选择 AB 和 AC 查看同父修订，添加 CD 查看下一代，另填独立保管的关系摘要。只有另行授权完整包才复算，更换文件需要重新授权。环路、版本冲突、断链会阻止拼接。本地事件不能证明签发、历史完整或当前授权。

[核对旧包并重新审核测量修订](docs/COLUMN.md#renewal)。

[私有测量包](docs/COLUMN.md)包含两份完整合成原件、未选列和元数据、校准 CSV 及派生结果。

**下载前**请核对两份完整原件，包括未选列和元数据。确认范围后，再批准本地保存。JSON 未加密，会保留原件内的路径。摘要和精确结果可能关联研究。离线复算无法证明当前许可、校准真实性或科学结论。撤销声明不能召回下载。

**升级前**请独立备份。回退只切换程序。0.1.14 可逐份复算 v1 测量包，无法读取精简记录和新版研究档案。回退后请用绝对路径并保留新版读取器及原件。

在证据图中[按键核对两份来源](docs/COLUMN.md)。均值相同也可能存在测量错配。核对两条锁定声明和物理单位后再批准换算，方差使用平方系数。仅两条当前有效声明可预览并授权下载本地 JSON。接收方需另行取得摘要和两份合成原件的使用权，明确批准后复算。精确值和行号可关联研究。复算不证明身份、科研真实性或当前授权，撤销无法召回旧副本。

在证据图中[对照同一张表的多条声明](docs/COLUMN.md)，逐项检查冲突、缺值和已撤销历史。只选一条符合条件的声明，审阅 JSON 后批准下载。在另一工作区通过「审计历史 → 复验差异报告」，使用另行取得的摘要和两份获授权的合成原件复算。精确值与行号可关联研究，复算不能确认当前授权、撤销状态、身份或科学真实性。

[对照同一声明的两个来源版本](docs/COLUMN.md)。可选稳定键，区分增删、重排和配对值变化。单独批准后下载差异报告，用 `check-impact` 和两份另行授权的合成原件复验。键相同不能证明样本身份，精确结果仍可关联。

[核验备份、查看缺失事件和重建独立历史副本](docs/RECOVERY.md)

[在证据图记录统计声明](docs/COLUMN.md)。重开后可以追溯原件版本和行号，重新复算。矛盾声明并列显示，撤销保留历史。

**写入前先备份。** 0.1.6 及更早版本无法读取 0.1.7 引入的统计事件。回退时请将写入前的备份恢复到新目录。完整研究包包含所有原件和撤销记录。

[跨工作区复验合成 CSV 或 XLSX 数值列的均值、样本方差与总体方差](docs/COLUMN.md)。保存前核对全部披露值，命令行可另行核对获准原件。

[跨工作区只读复验一条合成声明](docs/CLAIM-TRANSFER.md)。包含两份完整合成原件，不合并数据库，不保证匿名。

[从空白研究开始，追溯合成案例并离线校验本地摘要](docs/SUMMARY.md)。默认导出区间，精确计数需主动选择。分享前请评估小样本和跨版本关联风险，两种模式都不保证匿名。

[核验回执](docs/DIAGNOSTICS.md) · 运行 `python -I -B launch.py verify study.zip --receipt`，在审计历史中打开输出的 JSON 查看耗时与失败位置。只有明确同意隔离复算时才添加 `--replay`。查看回执不会运行附件，回执未签名。

[下载 v0.1.18](https://github.com/Zeruik/verid/releases/tag/v0.1.18) · [Windows 安装参考（文件名为 0.1.17）](docs/WINDOWS.md) · [Linux 安装](docs/LINUX.md)

在本机从研究声明追溯到原件、数据行、计算代码、环境和运行结果。每次获授权的复算都有编号、精确分数及摘要。修订保留原件和旧意见。**数字相符不能证明研究真实。**

![Verid 核对报告差值 3 与实算差值 2](docs/images/review.png)

## 第一次使用

Windows x64 或 Linux x86-64 环境可用 CPython 3.11 及以上版本。源码版和通用便携版无需安装额外的 Python 包，无需模型密钥、账号或联网。将可信版本解压到可写目录后启动。

```powershell
py -3.12 -I -B -X utf8 launch.py serve
```

```sh
python3 -I -B launch.py serve
```

1. 打开“复算数据”，核对合成表格 `observations.csv` 的摘要，授权本次计算。取消不会写入结果。
2. 查看五条声明。六条对照组记录均值 **10**，六条处理组记录均值 **12**，差值 **2**。报告却写成 **3**，报告与原图还把处理组均值标为 **13**。图表数字来自样例标注，未做 OCR。
3. 单击引用、原始表或证据图，沿关系查看文件、行号和运行编号。表格副本内容一致，协议要求的 `calibration.csv` 仍缺失。每次剔除一条记录，差值范围为 1.6 至 2.4。该范围衡量单条观测的影响，不能当作置信区间。
4. 通过“修订声明”输入新值和理由，再写复核意见。原始文档不会被改写。“记录”里可撤销修订。数据或代码变动后可能需要重算。
5. 点击“导出证据包”。包内包含当前研究的原件、批注和历史版本。可信包解压后可在本地阅读 `report.html`。使用独立安装的 Verid 核验原 ZIP，不要执行收到的包内代码。

```powershell
py -3.12 -I -B -X utf8 launch.py verify study.zip
py -3.12 -I -B -X utf8 launch.py verify study.zip --replay
```

## 安装与恢复

- **Windows x64**　运行 `Verid-Setup-0.1.18-x64.exe`，分别选择程序目录和可写的研究工作区。保留安装器用于升级、回退和卸载。Windows 便携包内置 Python，解压后双击 `Verid.exe`。应用未签名，打开前请核对发布的 SHA-256。
- **Linux**　解压 Linux 包，运行 `python3 -I -B packaging/linux/install.py install`。仅安装在当前用户目录，桌面入口和登录启动均为可选。
- **Wheel**　在干净虚拟环境中运行 `python -m pip install --no-index --no-deps verid_evidence-0.1.18-py3-none-any.whl`，再运行 `python -I -m verid serve`。
- **无桌面**　在启动命令后加 `--no-open`，请勿分享打印的本机专用链接。Ctrl+C 停止服务。重新打开相同数据目录可继续复核。源码入口默认使用当前工作目录下的 `.local/verid`，换目录时请明确指定 `--data-dir`。
- **只读**　对已有工作区加 `--read-only`。只读用户仍然可以查看和导出整个工作区内的研究。

```powershell
py -3.12 -I -B -X utf8 launch.py check
py -3.12 -I -B -X utf8 launch.py backup study-backup.sqlite3
py -3.12 -I -B -X utf8 launch.py restore study-backup.sqlite3 --data-dir restored
py -3.12 -I -B -X utf8 launch.py serve --data-dir restored
```

只把可信本地备份恢复到新的目录。现有数据库不会被覆盖。备份覆盖工作区内所有研究，证据包只包含选中的研究，用于审阅和核验。

## 下载与安装入口

[0.1.18 发行页](https://github.com/Zeruik/verid/releases/tag/v0.1.18)提供合成研究包 `verid-0.1.18-study.zip` 和固定案例测试结果 `benchmark.json`。使用上文的核验命令时，将 `study.zip` 换成实际文件名。将下载文件的 SHA-256 与从可信渠道取得的 `SHA256SUMS` 对照。校验值本身不能证明发布者身份。

- 通用包 `verid-0.1.18-portable.zip` 需要本机的 64 位 CPython，可用上文的 `launch.py` 命令启动。
- Windows 便携包 `Verid-0.1.18-windows-x64.zip` 包含 Python。工作区位于程序旁的 `data` 子目录，更换程序目录前请备份。
- Linux 包 `verid-0.1.18-linux.tar.gz` 解压后，进入 `verid-0.1.18`，先运行 `python3 -I -B packaging/linux/install.py verify`，再按上文安装。运行 `python3 -I -B "${XDG_DATA_HOME:-$HOME/.local/share}/verid/install.py" serve`，在本机打开终端显示的链接。详见 [Linux 安装与数据管理](docs/LINUX.md)。

## 比较修订与增量核验

在“审计历史”展开较早的记录，点击“与当前修订比较”，查看原件、声明、复核范围及统计关系的变化。导出旧修订时只包含截至该事件的原件和批注，工作区不回退。两个时间点均按当前配方的兼容规则判断。

以下示例使用新工作区的第一个合成研究，假设已完成一次复算。请按实际情况替换研究编号和该研究的事件编号，并使用新的输出文件名。

```powershell
py -3.12 -I -B -X utf8 launch.py compare --study 1 --at-revision 13
py -3.12 -I -B -X utf8 launch.py export --study 1 --at-revision 13 --include-originals earlier.zip
```

先点“检查本地库”，编辑后可点“核验新增记录”。增量核验仅检查上次起点、整个工作区的新增事件及其引用对象。没有新事件的旧对象也可能损坏，重要操作前请做全量检查。每次导出仍会全库核验。

从“关于 Verid”选择“手动检查更新”，只在单次同意后向 GitHub 请求公开版本信息。GitHub 可以看到连接 IP，应用不发送文件、凭据或研究数据。新版本需手动下载和核验，升级前先备份并停止程序。参见[更新说明](docs/UPDATES.md)、[版本记录](CHANGELOG.md)、[0.1.18 构建说明](docs/BUILD.md)和[性能测量](docs/PERFORMANCE.md)。

早期 Windows x64 和 WSL 内 Ubuntu x86-64 的升级演练限于同版。针对 [9a2d7dc](https://github.com/Zeruik/verid/commit/9a2d7dccc25ef0d9733e040a32c974c5befb4062)，托管 Windows x64 环境已验证安装、从稳定版 0.1.17 升级到 0.1.18 候选、回退及卸载后保留工作区。Ubuntu x64 在虚拟 X11 验证了浏览器页面，Ubuntu ARM64 覆盖核心与安装入口。实体桌面会话、Wayland、Windows 10、ARM64 图形界面及断电恢复未验。[该次 CI](https://github.com/Zeruik/verid/actions/runs/53218866351) 未保留下载包。Verid 二进制文件未签名。

## 使用边界

只使用非敏感的合成材料或有明确公开许可的文件，禁止导入学生或私人资料。本地数据库未加密。服务只绑定回环地址，使用每次启动生成的专用凭证，无遥测和远程模型。操作系统和浏览器需要可信。

CSV、XLSX、PNG、DOCX、PDF 支持[受限子集](docs/FORMATS.md)。单个文件最大 4 MiB，每批最多 8 份、合计 8 MiB，证据包上限为 64 MiB。预览文本无执行权限。仅声明为合成的表格可以运行[固定算法](docs/ANALYSIS.md)。公开许可资料仅供审阅。上传的代码、公式和宏均不会运行。

value 列需要声明数值单位才能核对可比性，样本量独立计数。详见[量纲](docs/UNITS.md)、[已知答案基准](docs/BENCHMARK.md)、[交换规范](docs/INTERCHANGE.md)和[验证记录](docs/VERIFICATION.md)。单用户本地工具无法识别所有伪造或替代研究者判断。

## 归属

Verid 原创部分 © 2026 TechABJ · [zeruik@qq.com](mailto:zeruik@qq.com)。参见 [LICENSE](LICENSE)、[NOTICE](NOTICE) 和[软件物料清单](SBOM.json)。第三方材料保留原作者和对应许可。
