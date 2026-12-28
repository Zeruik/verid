# Platform checks · 平台验证

Verid · TechABJ · zeruik@qq.com

## Evidence by environment / 按环境区分证据

| Environment / 环境 | Evidence and limits / 实测范围与边界 |
| --- | --- |
| Windows x64 | Local standard-user installation, embedded runtime, portable restart and Edge interaction. The Windows Server 2025 CI job exercises the Python application and portable builds. 本机标准用户安装、内置运行时、便携重开与 Edge 操作另有实测。服务器 CI 不覆盖个人桌面集成。 |
| Ubuntu x86-64 under WSL | Local isolated XDG installation, recovery, HTTP, replay and uninstall on a mounted drive. 本机挂载盘实测，无法代表原生文件权限或图形登录。 |
| Ubuntu 24.04 x64 | Hosted Linux core, synthetic research and installed entry. The new headed Chrome step uses Xvfb. Check its own result for the revision under review. 原有 Linux CI 与新增虚拟 X11 窗口测试分别看待，按对应提交核对结果。 |
| Ubuntu 24.04 ARM64 | Separate public-repository job for the native Linux ABI, fixed recipe and user installation. Require a successful run on the target revision before claiming coverage. 独立原生架构验证，工作流定义本身不代表已通过。无图形桌面或 Windows ARM64 结论。 |
| Other targets / 其他目标 | Windows 10, Windows ARM64, native X11 login sessions, Wayland, Debian, Fedora and domestic Linux distributions remain separate acceptance targets. 尚需分别测试系统版本、用户权限、桌面入口、会话启动、字体、DPI、安装恢复和卸载保留。 |

See [release evidence](RELEASE.md), [Linux installation](LINUX.md), [verification](VERIFICATION.md) and [the workflow](../.github/workflows/ci.yml). A previous release's green checks cover only the steps present at that commit. 已发版本的历史结果只对应当时的工作流。

## Ubuntu x64 browser check / 虚拟 X11 窗口

The [Ubuntu image inventory](https://github.com/actions/runner-images/blob/main/images/ubuntu/Ubuntu2404-Readme.md) lists Node.js, Chrome and Xvfb. The job requires Node.js 22+ with WebSocket, Google Chrome, Xvfb, xvfb-run and xauth. It fails if a prerequisite is missing. It uses the existing browser sandbox, a temporary profile and the local Verid server. No WebDriver, additional package installation, user browser profile or change to system settings is needed.

以下命令在具备上述工具的 Ubuntu x64 源码根目录执行。使用已有浏览器及其沙箱。独立临时配置、下载和合成工作区留在忽略目录下，禁止发布私有启动链接和完整浏览器配置。

```sh
VERID_HEADED=1 XDG_SESSION_TYPE=x11 \
VERID_BROWSER="$(command -v google-chrome)" VERID_PYTHON="$(command -v python3)" \
xvfb-run -a -s "-screen 0 1920x1200x24 -nolisten tcp" node tools/browser-test.mjs
```

The browser runs with a window on a virtual X server. Pointer and keyboard actions cover approval, cancellation, evidence navigation, downloads, revisions, failure and restart. This excludes physical displays, compositor behavior, GPU drivers, login autostart and file associations. 虚拟显示下执行真实窗口操作，不能据此声称实机显示、合成器、显卡驱动、登录自启或文件关联已通过。

## Linux ARM64

GitHub lists [ubuntu-24.04-arm as a standard runner](https://docs.github.com/en/actions/reference/runners/github-hosted-runners) and describes [free standard runner use for public repositories](https://docs.github.com/en/billing/concepts/product-billing/github-actions). The separate job is restricted to public repositories. It uses the [Arm image](https://github.com/actions/partner-runner-images/blob/main/images/arm-ubuntu-24-image.md) and its existing Python 3 interpreter. There is no larger-runner fallback or emulation.

[Isolation](../verid/isolation/__init__.py) has separate x86-64 and aarch64 Linux system-call tables. The job requires 64-bit little-endian aarch64 before running the suite, building the tarball, checking the synthetic benchmark, replaying the sample, reading the archive independently and testing both installer scenarios. It must fail if isolation cannot be established.

仅公开仓库启用标准 ARM64 运行器。先核对小端、64 位、aarch64 及 Python 版本，再做隔离执行、已知答案、严格复算、独立读取与安装后入口测试。环境不符或隔离失败时不降级运行。测试输入均为合成资料，检查结果不证明真实科研结论或专用硬件性能。

## Development evidence / 开发实测

[6b5dc28 · all three jobs](https://github.com/Zeruik/verid/actions/runs/52198188736) passed 134 tests per runner. Linux x64 also completed the headed X11 journey. Linux aarch64 passed core and installation checks. Windows desktop installation and recovery were separate local trials. See [status](STATUS.md) and [diagnostics](DIAGNOSTICS.md). 本次覆盖开发分支，不能据此扩大已发布版本的支持范围。
