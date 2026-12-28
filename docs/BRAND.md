# Verid · 视觉规范 / Visual identity

![Verid · TechABJ](images/brand.svg)

## 标识 / Mark

双笔 V 表示沿原始记录追踪声明的两条线索。右上圆环如同引文上标，标记回到证据的位置。标识采用 64 单位方格，左侧两笔沿 1∶2 斜率并行。16 像素位图单独调整了留白和环宽。圆环只作为标识的一部分，审查状态另用明确文字说明。

The parallel strokes of the V trace a claim back to its source. The raised amber ring marks a citation point. Both left strokes follow a 1∶2 slope on a 64-unit grid. The 16 px raster has a wider ring and an adjusted counter. Use explicit text for review outcomes.

All application files below live in [`verid/static/brand/`](../verid/static/brand/). 下表的 `N` 可取 16、32、64 或 256。

| 使用场景 / Surface | 矢量或容器 / Vector or container | 位图 / Raster |
| --- | --- | --- |
| 浅色 / Light | [mark.svg](../verid/static/brand/mark.svg) | `mark-N.png` |
| 深色 / Dark | [mark-dark.svg](../verid/static/brand/mark-dark.svg) | `mark-dark-N.png` |
| 标签页与应用 / Tab and app | [favicon.ico](../verid/static/brand/favicon.ico) | `icon-N.png` |
| README | [brand.svg](images/brand.svg) · 1280 × 320 | — |

保持标识为方形，四边各留出至少图宽的 1/8。应用页眉推荐 32–40 像素。横幅与图标均使用原创矢量几何，字标已转为路径，不依赖外部字体。图文并列时装饰图可设 `alt=""`，独立出现时使用 `alt="Verid"`。横幅替代文字用 `Verid · TechABJ`。

Keep the mark square with at least one eighth of its width clear on each side. In a header, start at 32–40 px. The custom lettering in the banner uses paths and needs no downloaded fonts. For a standalone mark use `alt="Verid"`. Use empty alt text beside a visible product name. The banner alt text is `Verid · TechABJ`.

## 色彩与字体 / Color and type

| 色彩 / Color | sRGB | 用法 / Use |
| --- | --- | --- |
| 深靛紫 / Indigo | `#292552` | 纸白上的正文，深底 / Body text on paper, dark surfaces |
| 纸白 / Paper | `#F5F3ED` | 画布，深底文字 / Canvas, reversed text |
| 琥珀金 / Amber | `#E7B86D` | 引用点与深底强调 / Citation point and accents on indigo |

纸白与深靛紫的对比度约 12.78∶1，琥珀金与深靛紫约 7.75∶1。琥珀金与纸白仅约 1.65∶1，浅底上请用深靛紫标注重要信息。拉丁标题可选 Georgia，中文标题可选宋体类系统字体。控件使用系统无衬线，数值启用等宽数字，摘要与哈希使用系统等宽字体。

Paper on indigo measures about 12.78∶1 and amber on indigo 7.75∶1. Amber on paper measures only 1.65∶1. Set essential labels on paper in indigo. For headings choose Georgia or a local CJK serif. Use the system sans serif for controls, tabular figures for measurements and a system monospace for digests.

## 构建与核查 / Build and verify

在仓库根目录使用 Python 3.11+，无需安装依赖。先核查，只有调整标识后才需要重建。横幅是独立编辑的 SVG 源文件，不在重建范围内。

Use Python 3.11+ at the repository root. The check reads the two SVG marks, verifies all twelve PNGs against freshly rasterized pixels and rebuilds the ICO directory in memory to check all four frames. The write command replaces application assets only. The banner is a separate SVG source.

```sh
python tools/brand.py --check
python tools/brand.py --write
```

Windows 原生图标加载器支持包内四个尺寸。某些图标选择器可能取到较小帧。需要精确的 256 像素位图时直接使用 [icon-256.png](../verid/static/brand/icon-256.png)。

For an exact 256 px raster, use [icon-256.png](../verid/static/brand/icon-256.png). The native Windows loader selected all four sizes in testing. The tested `System.Drawing.Icon` constructor picked the 64 px frame when asked for 256 px.
