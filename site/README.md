# Verid · 项目网站 / Project website

TechABJ · [zeruik@qq.com](mailto:zeruik@qq.com)

## 本机预览 / Local preview

在可信的项目源码根目录中使用 CPython 3.11+。构建只用标准库，不需要网络或应用数据库。直接打开生成目录中的 `index.html` 或 `en.html`，保留同级静态文件及 `assets` 目录。

Use CPython 3.11+ at the root of a trusted source checkout. The standard-library build runs offline and never opens a study database. Open `index.html` or `en.html` in the output directory, keeping the sibling files and `assets` folder together.

```sh
python -I -B -X utf8 site/build.py
python -I -B -X utf8 site/build.py --check
```

默认预览目录为 `.work/site/public/`。将下列两条命令用于发行构建。构建动作只写本地文件。手动核对两张官方应用截图中的版本、案例与隐私后，再考虑发布 `dist/site/` 的内容。

The private preview lives in `.work/site/public/`. For a release, build and verify a separate local copy. The build does not deploy anything. Visually inspect the version, synthetic case and privacy of both official screenshots before distributing the contents of `dist/site/`.

```sh
python -I -B -X utf8 site/build.py --dist
python -I -B -X utf8 site/build.py --dist --check
```

## 来源与范围 / Sources and scope

- [模板 / Template](index.in.html) · [双语文案 / Bilingual text](text.json) · [样式 / Styles](style.css) · [交互 / Interactions](site.js)
- [合成原件 / Synthetic fixtures](../verid/fixtures.py) · [中文截图 / Chinese screenshot](../docs/images/review.png) · [英文截图 / English screenshot](../docs/images/review-en.png) · [标识 / Identity](../docs/BRAND.md)
- [应用复算方法 / Application calculation](../docs/ANALYSIS.md) · [预览限制 / Preview limits](../docs/FORMATS.md)

网页示意图只对内置的 12 条合成观测做算术演示。选择排除记录不会改写 CSV。下载的 `verid-synthetic.zip` 仅含五份输入原件。要获得运行记录、摘要和历史，请在应用中核对输入、授权复算并导出证据包。此页无文件导入、云端分析、遥测或外部字体。GitHub 与邮箱链接由访客主动打开。

The illustration performs arithmetic on twelve fixed synthetic readings. Omitting a row leaves the CSV unchanged. The ZIP on this page contains the five original inputs only. For a record of the run, digests and review history, inspect the inputs, approve a run and export an evidence bundle in the app. The page has no uploads, cloud analysis, analytics or external fonts. GitHub and email links open only on request.

## 复验 / Repeat the checks

1. 在中英文页面分别用键盘排除 C01、C06 并复位，差值应为 1.6、2.4 和 2。报告标注始终为 3。
   Omit C01, omit C06 and restore all rows using the keyboard. Expect 1.6, 2.4 and 2 in either language. The reported value stays at 3.
2. 打开截图和图表原件，核对处理组标注为 13。下载 ZIP 后逐一比对同名文件。校准文件有意缺失。
   Open the screenshot and original figure. The treatment label reads 13. Compare the ZIP members to the five individual files. The calibration record is deliberately absent.
3. 切换 Windows 和 Linux，展开离线 wheel 步骤。禁用页面脚本后两个系统的命令都应可读。
   Switch platforms and expand the wheel instructions. Both sets of commands remain readable with scripting disabled.
4. 在窄屏和宽屏分别检查布局，确认页面资源仅从同目录读取。
   Inspect narrow and wide windows and confirm the page loads its resources locally.

`--check` 逐字节比对已有构建，不写入文件。版本、数据、截图格式、资源链接或输出内容不一致时先查明原因。若输出目录另有文件，构建会停止并保留这些文件。

`--check` compares an existing build byte for byte without writing it. Investigate any version, data, screenshot, link or output mismatch. The builder stops if it finds unrelated files in the destination.
