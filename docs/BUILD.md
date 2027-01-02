# Building Verid 0.1.18 · 构建指南

TechABJ · zeruik@qq.com · [Source / 源码](https://github.com/Zeruik/verid)

Use a clean, trusted source checkout with LF line endings. Run commands at the repository root with a writable `.work` folder and 64-bit CPython 3.11+. The build backend uses only the standard library. No dependency fetch occurs in the build. Use a fresh output folder for each build.

使用可信的干净源码和 LF 换行，在仓库根目录运行，确保 `.work` 可写。需要 64 位 CPython 3.11 或更高版本，构建后端仅使用标准库。每次构建使用新的输出目录。

## Core and Linux · 通用版与 Linux

```sh
python3 -B -X utf8 -m unittest discover
python3 -I -B -X utf8 tools/build.py --output .work/rebuild
python3 -I -B -X utf8 tools/test_linux_install.py
```

The build produces a wheel, portable ZIP, Linux tar.gz and `SHA256SUMS`. The last command runs only on Linux. It uses disposable XDG directories and simulated faults. Separately verify the extracted tar with the [Linux guide](LINUX.md). Verify packages against their own checksum list before use.

构建生成 wheel、通用 ZIP、Linux tar.gz 和校验清单。末行只在 Linux 执行，使用隔离的临时 XDG 目录和故障模拟。实际发行包仍需按 [Linux 指南](LINUX.md)验证。可在构建输出目录运行 `sha256sum -c SHA256SUMS`。

## Windows x64

Use Windows x64 with the .NET Framework 4.x reference assemblies under `Framework64\v4.0.30319` and PowerShell 7 (`pwsh`) with Roslyn. Review [CPython 3.14.11](https://www.python.org/downloads/release/python-31411/) and place these two original artifacts under `.work/vendor/`. Do not unpack them there for the build. The script checks both pinned hashes before packaging.

Windows x64 构建需要 .NET Framework 4.x 程序集、带 Roslyn 的 PowerShell 7 和本机 Python。将下列两个原始文件放入 `.work/vendor/`，无需解压。先核对官方来源和许可，脚本会检查两份文件的 SHA-256。

| Input / 文件 | SHA-256 |
| --- | --- |
| [python-3.14.11-embed-amd64.zip](https://www.python.org/ftp/python/3.14.11/python-3.14.11-embed-amd64.zip) | `52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964` |
| [python-3.14.11-embed-amd64.zip.spdx.json](https://www.python.org/ftp/python/3.14.11/python-3.14.11-embed-amd64.zip.spdx.json) | `7183fc1df472e219e802993ea8d0bd71349e9abda58e4af4cee200f8d4c5b40a` |

For the upgrade check, first verify the [0.1.17 installer](https://github.com/Zeruik/verid/releases/tag/v0.1.17) against its trusted SHA256SUMS and place it in a separate `.work/previous-017` directory. Omitting both upgrade options tests the same version.

跨版测试前，按可信的 0.1.17 校验清单核对该版安装器，将其单独放入 `.work/previous-017`。省略两个升级参数只测同版。

```powershell
py -3.12 -I -B -X utf8 tools/build.py --windows --output .work/rebuild-win
py -3.12 -B -X utf8 tools/test_windows_install.py --release .work/rebuild-win --previous .work/previous-017 --upgrade-from 0.1.17
Get-FileHash .work/rebuild-win/Verid-Setup-0.1.18-x64.exe -Algorithm SHA256
```

The Windows target adds a portable ZIP and setup executable. The setup embeds the ZIP and its SHA-256. Verid binaries are unsigned. Upstream licenses and the Python SPDX inventory stay with the runtime. Compare two builds using the same source and toolchain, including Roslyn, Python and compression library versions. Different compilers can change bytes.

Windows 目标额外生成便携包和内嵌该包及其摘要的安装器。Verid 本身未签名，保留上游运行时许可与 SPDX 清单。比较两次构建时，应固定源码、编译器、Python 和压缩库版本。上游签名不能替代本产品的签名。

## Synthetic verification · 合成样例验收

The following commands approve synthetic runs. Choose unused study and output paths. A fresh study records new timestamps. Check its numbers and relationships independently of ZIP byte identity. For a byte comparison, export the same revision twice with the same software.

以下命令授权运行合成案例，须使用未占用的工作区和文件名。新建案例会产生新的时间戳。分别核对计算值、证据关系和报告可读性。逐字节比较需用相同软件重复导出同一修订。

```sh
python3 -I -B launch.py sample --approve --data-dir .work/example .work/verid-0.1.18-study.zip
python3 -I -B launch.py verify .work/verid-0.1.18-study.zip --replay
python3 -I -B tools/interop_check.py .work/verid-0.1.18-study.zip
python3 -B tools/benchmark.py --approve > .work/benchmark.json
python3 -I -B site/build.py --dist
python3 -I -B site/build.py --dist --check
```

For the interactive test, use Node.js 22 with WebSocket support and Edge on Windows or a local Chromium executable selected with `VERID_BROWSER`. Run `node tools/browser-test.mjs` with a local graphical browser build that supports headless mode. This uses a disposable profile and synthetic inputs. Review screenshots for private data before sharing. Never publish the workspace or a browser profile.

交互测试使用支持 WebSocket 的 Node.js 22 和 Edge，也可用 `VERID_BROWSER` 指定本机 Chromium。执行 `node tools/browser-test.mjs`，使用独立浏览器配置与合成案例。公开截图前逐张核验，不发布工作区或浏览器配置。发布样例和基准文件时，将它们的校验值一并纳入最终清单。

Use a new empty output directory. The release version comes from `pyproject.toml`. For the complete Windows release build use `tools/build.py --windows` in a clean checkout. Put the approved synthetic study and benchmark in dist and build the site. Run `python -I -B tools/release_check.py --dist --finalize` once, then `python -I -B tools/release_check.py --dist`. Finalization checks the original five build hashes before adding the two report hashes. Never mix same-named files across builds.

每次构建使用空目录。完整发行在干净源码中以 `pyproject.toml` 为准，执行 Windows 构建，将获准的合成研究包和基准放入 dist 并生成站点。按上文先执行一次 --finalize，再只用 --dist 复核。五项原始摘要不符时不得重写清单，禁止从其他构建复制同名文件。
