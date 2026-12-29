# Verid 0.1.14 · Windows x64

TechABJ · zeruik@qq.com

## 安装及启动

下载 `Verid-Setup-0.1.14-x64.exe`，同时取得可信的 SHA256SUMS。在 PowerShell 用下方命令核对完整安装器，再核对嵌入的 ZIP 摘要是否与独立发行清单的 Windows ZIP 项相同。Verid 自身未签名，摘要无法证明发行者身份。不要忽略系统安全警告。

```powershell
Get-FileHash -Algorithm SHA256 .\Verid-Setup-0.1.14-x64.exe
.\Verid-Setup-0.1.14-x64.exe --verify-setup
```

使用普通账户启动安装程序，选择空的程序目录和独立的研究目录，可选择本地非系统盘。目录不能互相嵌套，拒绝重解析点、共享路径、盘根目录和超过 176 字符的选择。需本机 .NET Framework、受支持的 Windows x64 环境和浏览器。桌面、开始菜单、登录启动与 .verid 关联分别选择，首次均默认关闭。关联仅触发离线核验。不要运行来源不明的包内代码。双击程序目录中的 Verid.exe 后使用本机入口，退出前停止服务。个人链接请勿分享。

保留安装包。关闭程序并备份工作区后，选择同一程序路径即可升级、回退或卸载。更换工作区时复制和验证当前数据库，保留原库。回退切换到上一程序包并继续使用当前工作区，不会恢复旧数据。卸载默认保留研究和未知文件。仅在图形界面另选删除且再次确认后才会尝试移除已验证数据库。程序文件经过修改时可能保留残留文件或拒绝操作。

便携版使用 `Verid-0.1.14-windows-x64.zip`。校验后完整解压到新的可写目录，启动 Verid.exe。默认工作区为旁边的 data 目录。不要直接删除含工作区的便携目录。

## Install, maintain and recover

Compare the installer SHA-256 against an independently trusted copy of the release checksums. The embedded digest printed by the second command above should match the standalone Windows ZIP. Verid is unsigned. Never bypass system warnings. Use a standard user account with .NET Framework, Windows x64 and a local browser. Choose an empty application folder and a separate workspace on a writable local drive. Avoid nested folders, reparse points, network paths and drive roots. Both selected paths are limited to 176 characters. Desktop, Start menu, login launch and verification-only .verid association are opt-in. Keep private links local. Start Verid.exe and stop the service before maintenance.

Keep the installer to update, roll back or uninstall. Back up first. Selecting another workspace copies and verifies the database and retains the original. Rollback keeps the current workspace. Uninstall preserves data by default. Only the GUI offers separately confirmed database removal. Unknown or modified files may remain. The verified portable ZIP can instead be extracted intact into a new writable folder. Its default data folder sits beside Verid.exe. Save it before removing that directory.

### PowerShell · 示例 / Examples

Use your own local paths in place of these examples. CLI setup preserves existing shell choices on upgrade and offers no option to erase research data. The following operations are separate alternatives. Do not run them in sequence.

```powershell
.\Verid-Setup-0.1.14-x64.exe --install "D:\Apps\Verid" "D:\Research\Verid"
& "D:\Apps\Verid\Verid.exe" check
& "D:\Apps\Verid\Verid.exe" backup "D:\Research\snapshot.sqlite3"
.\Verid-Setup-0.1.14-x64.exe --rollback "D:\Apps\Verid"
.\Verid-Setup-0.1.14-x64.exe --uninstall "D:\Apps\Verid"
```

### 中断恢复 / Interrupted activation

遇到 pending 标志时请用相同安装器、操作、路径和选项重试。安装器从内置清单、旧记录摘要和本次选择重建预期记录，逐字节比对后重用校验通过的文件。不要随意删除标志。若临时记录或文件本身残缺、目的库发生分歧，保留现场和原库，先做独立备份，再在新程序目录安装并复核可信副本。中断在指针提交后可能遗留未清理的旧版本。

Retry with the same installer, operation, paths and choices. The pending record must match the candidate generated from trusted installer contents, prior pointer digest and explicit choices. Valid files can be reused. Partial writes, changed files or divergent workspace copies can require manual recovery. Preserve the evidence, back up the database, then use a separate clean program directory and verify a trusted copy. Do not blindly delete pending files. An interruption after the commit can leave an older folder behind.

## 验证边界 / Test scope

开发时发现命令行升级重置可选入口、卸载未安装空目录时误删空目录和激活期间硬中断无法接续的问题。修复后在隔离测试树中使用真实窗体探针及主动退出的子进程验证。未更改办公账户快捷方式、注册表和登录项。

The Windows probe exercises form buttons and process exits after writing the pending record, after staging, and before committing install and rollback pointers. The interrupted child exits with code 86. Tests require unchanged prior pointers and successful same-operation retries, and cover refusal to uninstall an unowned empty directory. The tests use synthetic data and same-version payloads. They do not establish power-loss durability, cross-version compatibility, physical reboot, real shell registration, multi-DPI, ARM64 or Windows 10 support.

```powershell
py -3.12 -B -X utf8 tools/test_windows_install.py --release dist
```

## CLI paths · 开发分支

The 0.1.14 launcher interprets relative arguments from its installed application folder. Use absolute paths on that release, including after rollback. In the development build, explicit CLI commands resolve relative arguments from the calling directory. Installer checks and the graphical launcher still use their application directory. Keep archives and workspace data outside the program folder.

0.1.14 启动器从安装目录解释相对参数。使用该版本或回退到它时，请提供绝对路径。开发版的显式命令行以调用目录解释相对参数。安装器内部检查和图形启动仍使用程序目录。研究档案与工作区应放在程序目录之外。
