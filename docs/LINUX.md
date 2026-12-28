# Verid · Linux user installation / Linux 用户安装

## Install an extracted release / 安装已解压的发行包

Use the Linux release from a trusted source. Check its published archive SHA-256 independently before extracting or running anything. Install as your own user with 64-bit CPython 3.11 or newer. No administrator privileges, package manager, network downloads, shell profile edits or additional Python packages are required. The installer does not extract archives.

先通过可信渠道核对发行压缩包的校验值。以下命令在已解压、包含 `manifest.json` 的发行包根目录执行。以普通用户身份运行，无需管理员权限。请勿把研究证据包当成软件安装包。

```sh
python3 -I -B packaging/linux/install.py verify
python3 -I -B packaging/linux/install.py install
manager="${XDG_DATA_HOME:-$HOME/.local/share}/verid/install.py"
python3 -I -B "$manager" status
python3 -I -B "$manager" serve
```

By default the server listens on loopback, chooses a free port and prints a private link. Open the link on the same computer and keep the terminal running. Never publish the link or copy it into diagnostics. Stop the foreground server with Ctrl+C. The installer keeps an installation lock while its server is running. Stop that instance before changing or removing the program.

默认仅监听本机回环地址，随机选端口，在终端输出私有链接。请在本机打开链接，保留终端，使用 Ctrl+C 结束服务。不要公开或记录链接。升级、回滚或卸载前请先停止正在使用该安装目录的服务。

| Command or option | Effect |
| --- | --- |
| `serve --open` | Request opening the default browser. Without this option the process stays headless. |
| `serve --empty` | Start with a blank study if the database is new. Existing records remain intact. |
| `serve --read-only` | Open an existing database for viewing and export. |
| `serve --port 8765` | Request a specific local port. Zero selects a free one. |
| `status` | Verify installed builds and managed entries. Return JSON with build digests and registration flags. |
| `recover` | Finish a pending installation transaction using the last committed receipt. |

## Optional desktop integration / 可选桌面集成

Both entries are off initially. Run the following commands only if those integrations are wanted. A repeat install of the same manifest updates the requested preferences. The menu entry and the login entry open the local interface in a browser with a terminal for stopping it. Support depends on the desktop environment. No file or URL handler is registered.

首次安装默认关闭菜单入口和登录自启。需要时才执行相应命令。登录自启会启动本地服务并尝试打开浏览器。没有注册文件或网址关联。

```sh
python3 -I -B packaging/linux/install.py install --desktop
python3 -I -B packaging/linux/install.py install --autostart
python3 -I -B packaging/linux/install.py install --no-desktop --no-autostart
```

The installer uses the [XDG base directories](https://specifications.freedesktop.org/basedir/latest/). Set the same absolute roots on each call and in the graphical login environment. Relative paths and linked directories are refused. Entry generation follows the [desktop command escaping rules](https://specifications.freedesktop.org/desktop-entry/latest/exec-variables.html) and the [per-user login convention](https://specifications.freedesktop.org/autostart/latest/).

| Target | Default when XDG variables are unset |
| --- | --- |
| Program manager | `$HOME/.local/share/verid/install.py` |
| Checked builds | `$HOME/.local/share/verid/releases/<manifest-sha256>/` |
| **Private workspace, preserved on uninstall** | `$HOME/.local/share/verid/workspace/` |
| Receipt and pending transaction | `$HOME/.local/state/verid/` |
| Optional application menu | `$HOME/.local/share/applications/verid.desktop` |
| Optional login entry | `$HOME/.config/autostart/verid.desktop` |

Override the three base directories with `XDG_DATA_HOME`, `XDG_STATE_HOME` and `XDG_CONFIG_HOME`. No system locations are edited. A local filesystem that supports file locks, atomic renames and directory synchronization is required. Use a private, access-controlled home directory. A mounted filesystem can apply its own permission rules.

## Upgrade, rollback and uninstall / 升级、回滚和卸载

Back up the workspace before upgrading. Keep the original installer until the operation is complete. In a newly extracted, independently checked release, run the first two commands. Use the installed manager for status, rollback or removal.

升级前先备份工作区并保留旧安装包。在新发行包根目录使用升级命令。回滚切换当前构建与上一个构建，保留当前桌面偏好和研究数据。程序回滚不会把数据库还原到过去的时间点。

```sh
python3 -I -B packaging/linux/install.py verify
python3 -I -B packaging/linux/install.py upgrade
python3 -I -B "$manager" status
```

To switch the current and previous builds, run `python3 -I -B "$manager" rollback`. If there is no previous build the operation stops with `no_previous_build`. The manager retains verified builds until uninstall, with a maximum of 128 registered digests. A rollback does not reverse changes to a research database or guarantee a future schema downgrade.

To remove program files and registered entries, run `python3 -I -B "$manager" uninstall`. The workspace and unrelated files stay in place. A new install using the same XDG roots can reopen that workspace.

卸载使用 `python3 -I -B "$manager" uninstall`。只移除清单登记且仍然匹配的程序文件及可选入口，保留工作区和无关文件。再次安装并使用相同 XDG 路径即可重新打开工作区。

## Verification and recovery / 核验与恢复

- The source manifest must identify Verid and its version and cover every other file exactly. Duplicate keys, unexpected members, links, unsafe names, missing files and mismatched hashes stop the operation. The package is limited to 2,048 listed files and 64 MiB including its manifest. A local manifest verifies consistency. It cannot authenticate its own origin.
- Installation stages an isolated copy, verifies its hashes, calls its actual launcher with `--version`, and checks the copy again before activation. The hash of the manifest bytes identifies a build. Distinct manifests can carry the same software version.
- The installer writes a recovery journal before it publishes a build directory. The final atomic receipt write commits the switch. Before that point, recovery reconstructs the old entries. After it, recovery completes the committed change. If interrupted, run `python3 -I -B packaging/linux/install.py recover` from a trusted extracted release. The same action runs automatically before another modifying command.
- Changed or foreign files trigger a refusal to overwrite or delete them. Preserve those files and reconcile them with a known good copy. A hard stop before the build directory is published can leave an unregistered `.incoming-*` directory. Recovery leaves that directory alone. A retry stages into a fresh directory. No workspace cleanup command is provided.
- The trusted local account and operating system remain inside the trust boundary. A hostile local account with write privileges can replace both software and its local records. Use the separately verified release when recovery is in doubt.

如果出现 `installation_busy`，先关闭使用本安装目录的服务。如果出现 `recovery_required`，请从可信的解压发行包运行 `python3 -I -B packaging/linux/install.py recover`。若用户修改过菜单入口或程序目录中出现未登记文件，安装器会停止操作，请先保留这些文件并核对来源。

## Local acceptance test / 本地验收

From the source checkout run the following command. The test generates a disposable release tree using the real launcher, application, installer, README files, license, notice and software inventory. It puts its temporary home, XDG locations, cache, database and launch entries under `.work/linux/`. It never launches a graphical session or a desktop entry.

```sh
python3 -I -B tools/test_linux_install.py
```

The test exercises the following behaviors.

- Verify exact membership, checksums and safe paths. Reject missing files, extra files, duplicate manifest keys, hard links, symbolic links and traversal.
- Check default XDG locations and explicit roots containing Unicode, spaces, a percent sign and a dollar sign. Decode the generated desktop command and check every argument. Leave existing entries alone.
- Start the installed launcher and fetch the actual home page over loopback. Reject an unauthenticated API request, approve a synthetic analysis, check the difference, and refuse to uninstall the running server.
- Inject a wrong version response and a failed write. Stop separate child processes immediately after publishing the build directory, before committing the receipt, and during file removal. Reject a malformed recovery journal and exercise retry and manual rollback.
- Uninstall, compare the original database digest, reinstall, reopen the same study read-only and check that a write fails. Preserve unrelated files beside the managed program.

测试使用独立临时目录。所有可写路径都位于仓库的 `.work/linux/` 内。模拟故障只发生在测试进程，发行安装器没有故障开关。两个清单仅 JSON 空白不同，其中的应用文件均为同一份 0.1.0。此测试覆盖构建切换与恢复流程，尚未验证跨版本升级、数据库降级、原生 Linux 桌面点击、实际图形登录自启或其他处理器平台。

### Observed results for 0.1.0 / 0.1.0 实测结果

The acceptance test ran on x86-64 Linux under WSL with CPython 3.12.3. Each completed run included 44 installer command invocations plus two foreground servers. The test used a disposable copy of the working source tree. Final release archives need their own checksum and extraction check.

| Check / 检查 | Observation / 观察结果 |
| --- | --- |
| Homepage / 首页 | HTTP 200 |
| API call without the launch credential / 未授权请求 | HTTP 403 |
| Authorized synthetic analysis / 授权后的合成分析 | Treatment mean minus control mean = 2 |
| Write after read-only restart / 只读重启后写入 | HTTP 403 |
| Cleanup and recovery / 清理与恢复 | Database digest unchanged. The study reopened at the same revision. |

Two process identities passed the same checks. The first used the WSL distribution’s default UID 0. The second dropped supplementary groups and changed its real, effective and saved user and group IDs to 65534 before starting the test. The host-mounted test volume reported mode 0777. Native Linux permission enforcement and graphical login remain unverified. Within each run, both simulated builds used the same 0.1.0 application bytes with distinct manifest encodings. No claim of cross-version compatibility follows from this test.

本轮测试在 x86-64 WSL、CPython 3.12.3 下分别以系统默认身份、降权后身份完成。挂载盘的权限行为与原生 Linux 文件系统有差异。重装后合成研究修订号和数据库摘要均保持不变。打包完成后还需对最终发行包独立核验。
