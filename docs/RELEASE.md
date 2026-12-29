# Verid · 发布检查表

本表记录 0.1.0 的实际放行范围。每个后续版本重做清单。

- [x] 认证账号的公开显示名为 TechABJ，核对登录名与账号编号。只在该账号新建独立 Verid 仓库。已有同名内容则中止创建。核对根目录、远端与历史三者一致后才能认定旧库属于本项目。首版核对结果为无远端、无历史，采用独立仓库名 verid，不迁移、覆盖、删除或改名任何其他项目。
- [x] 署名 TechABJ，公开邮箱 zeruik@qq.com。界面、网站、README、安装包、品牌、版本记录、原创版权一致。保留第三方许可、来源和贡献。不伪造提交或签名。
- [x] 软件、安装包、源代码、附属资料和校验文件使用同一版本。核对许可证、NOTICE、SBOM。
- [x] 仅提交允许清单内文件。扫描作者、路径、敏感值、旧归属、截图、压缩包及提交元数据。不得发布本机状态、临时日志、用户数据、登录信息或签名材料。
- [x] 数值与反例用独立计算核验。原件、引用、修订、复查、失效、反证和缺失项逐一抽查。
- [x] 实际交互验收成功、取消、失败、恢复和边界。真实界面截图无系统隐私。验证导出可读且离线完整，恶意输入不会执行。
- [x] 干净安装及 Windows、独立 Linux 实测。未验平台明确标注。验证构建一致性、安装包 SHA-256 和使用说明。
- [x] 发布前后分别核对远端账号和仓库，回读提交与下载包，校验测试记录和发行说明。发布失败时记录精确阻碍，不把本地成品写作已上线。


## 0.1.0 · 2026-12-28

- [源码与标签](https://github.com/Zeruik/verid/tree/v0.1.0) · 165444fe9a43f20b5b4b5ac2d2c675442ab158e7 · [发行页](https://github.com/Zeruik/verid/releases/tag/v0.1.0) · [校验清单](https://github.com/Zeruik/verid/releases/download/v0.1.0/SHA256SUMS)
- [构建验证](https://github.com/Zeruik/verid/actions/runs/52195629436) 使用 Windows Server 2025 和 Ubuntu 24.04。两项工作均成功，Ubuntu 实测安装归档及用户入口。办公本和 WSL 各生成的 wheel、便携源码 ZIP 和 Linux tar.gz 逐字节相同。未在 CI 打包 Windows 原生安装器。
- [站点部署](https://github.com/Zeruik/verid/actions/runs/52195815226) 完成。[中文](https://zeruik.github.io/verid/) 与 [English](https://zeruik.github.io/verid/en.html) 初次访问返回 404，部署后均返回 200，HTML 与本地文件字节一致。手动授权一次更新查询返回 current 0.1.0。
- GitHub 连接器与本地认证接口核对 Zeruik、TechABJ 和一致的账户编号。创建前未发现同名仓库。仅操作新建独立仓库。提交作者和提交者均为 TechABJ，公开邮箱 zeruik@qq.com。原创部分使用 MIT，嵌入版运行时保留上游许可及 SPDX。
- 发布前扫描 112 份暂存文件、安装器嵌入载荷、38 份锁定运行时文件、7 个发行资产与 14 个站点文件。发布后重新匿名下载 7 份资产和清单，全部与本地逐字节相同。已安装的 Windows 入口对下载的合成包严格重放成功。Ubuntu WSL 也重放同摘要样例并独立读取 26 个 ZIP 成员、17 个证据节点、25 条边、42 个 RO-Crate 节点、24 条 PROV 关系和 23 个报告链接。
- Windows 安装器 SHA-256 为 `b8d03aac5930a9c584c000bd594009242414d2972a516f8529d560ab015631aa`。安装器未签名。合成样例 SHA-256 为 `cda9415449afe5062fd4a14134bd956b00f3389d874209bc412a02bd756a02fe`。摘要未作独立数字签名，不能证明身份或科研真实性。
- [已知问题与待验范围](STATUS.md) · [Windows](WINDOWS.md) · [Linux](LINUX.md) · [局限](VERIFICATION.md)

### Release readback

Both GitHub jobs passed. All eight published files including SHA256SUMS matched local bytes on download. The installed Windows app replayed run 14 from the published synthetic archive. The measured results reproduce three disputed claims and one missing calibration record. This is a bounded synthetic exercise. No claim of external certification or publisher signing is made.

## 下一正式版本放行门槛 · 开发中

- [ ] 使用真实候选安装器重复旧正式版升级。先核对旧包固定摘要，拒绝同版、降级及同目录。运行 `py -3.12 -I -B -X utf8 tools/test_windows_install.py --release .work/candidate --previous .work/baseline --upgrade-from 0.1.3`。安装、迁移、回退、再次切换逐一核对入口版本与审计链头，旧归档严格复算。临时变更版本号的演练不替代正式候选验收。
- [ ] 相同提交的 Linux 安装包、Windows 安装包、便携包及源码运行回执与界面验收。历史报告、原件、配方和环境兼容性分别核验。检查取消、错误阶段、重选零 API 请求、只读恢复。
- [ ] 核对候选版本、双语帮助与截图、官网、变更记录、许可证、NOTICE、SBOM、隐私与包扫描、可重复构建、校验和及签名声明。仅在候选全部过关后发布新版本。

## 0.1.8 · 恢复与误操作保护

候选 cbaa69e 已完成双研究合成验收、Windows 安装与 Ubuntu WSL 升级回退，两个 Linux x64 安装入口在虚拟 X11 中通过。独立复验将 7 条事件恢复到空白目录，再尝试往同一目录恢复 3 条事件的旧版历史副本，返回 destination_exists，完整库逐字节未变。错误摘要在目标创建前被拒绝。首次用相对路径调用 Windows 启动器返回 database_missing，改用绝对路径后通过。

0.1.6 读取含统计事件的完整库仍可能报告 study_corrupt。保留原库，优先用记录前备份另行恢复。历史副本缺少截断点后的所有研究变更。未签名。ARM64 仅验 Linux 核心及安装入口。Wayland、ARM 图形桌面、物理断电未验。历史间歇性故障根因未明。

## 0.1.9 · 换版与独立复验

对照版可以不是活动版，不切换原件，不新增事件。用 0.1.8 正式包的独立合成工作区验证升级回退，核对包清单和事件头。安装包未签名。原间歇失败根因、Wayland、ARM 图形桌面、实体断电仍待核验。

## 0.1.10 · V32 · 同源复核与单条重放

以 0.1.9 为上一版本。检查独立工作区、单条授权、旧档复算、升级、回退与再升级。保留原库及私有备份。未签名，Linux ARM64 仅覆盖核心及安装入口。Wayland、ARM 图形桌面、实体断电未验，历史间歇性故障根因未明。

## 0.1.11 · V35 · 双来源离线复验

旧版 0.1.10 只支持原换版报告。验证新读者重放旧归档，以及跨来源报告在两份授权原件和独立摘要下重放。区分合成反例与真实发行版本差异。未签名，Linux ARM64 仅覆盖核心和安装入口。Wayland、ARM 图形桌面、实体断电未验，早期间歇故障根因未明。

## 0.1.12 · V37 · 私有测量包放行检查

先保留写入前独立备份。程序回退不改写数据，0.1.11 无 check-lab，不能读取 0.1.12 导出的新研究归档。保留新原件和新版读取器。Windows 和 Ubuntu 实测升级与回退。完整测量包未加密，含可提取原件，不能自动公开。历史偶发原因未知，未签名，未测 Wayland、ARM 桌面及实体断电。

Keep a separate pre-upgrade backup. Switching programs does not roll back data. 0.1.11 lacks check-lab and rejects new 0.1.12 study archives. Preserve the new files and their reader. Full measurement packages are unencrypted and contain recoverable originals.

### 0.1.13 · 兼容与验收边界

升级前单独备份。0.1.12 能逐份复算本次实测的两份 v1 测量包，不支持联合比较，拒绝0.1.13 新研究归档。回退程序未回退数据，保留新版读取器。完整包未加密，含未选列、校准与精确结果。不要公开私有包。未签名，历史偶发原因未知。

Back up before upgrading. In the Ubuntu test 0.1.12 replayed both v1 measurement packages individually but rejected the new study archive. Retain the newer reader for comparisons and new archives. Rollback switches programs only. Full packages expose both originals, including unselected columns. Unsigned. Wayland, ARM desktop and physical power loss remain untested. The earlier intermittent failure remains unexplained.

### V45 · 0.1.14

**Before upgrading** back up separately. Rollback switches programs only. Version 0.1.13 replays individual v1 measurement packages but lacks link and tree inspection and rejects new 0.1.14 study archives. Retain the newer reader and originals.

**升级前**请独立备份。回退只切换程序。0.1.13 可逐份复算 v1 测量包，不支持关系和分支审阅，也无法读取 0.1.14 新研究归档。请保留新版读取器和原件。

Unsigned. Unencrypted packages and hashes are linkable. Historical intermittent failure unexplained. Wayland, ARM desktop and physical power loss untested. 完整包未加密，摘要可关联。不公开私有包。
