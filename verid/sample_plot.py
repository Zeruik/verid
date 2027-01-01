"""Optional exact-byte checks for a frequency table and its locally generated SVG."""
from argparse import Action
import re
import unicodedata
from pathlib import Path

from .ledger import canonical, sha
from .submission import decode, require


class _Axis(Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest, None) is not None:
            namespace.repeated_axis = True
        setattr(namespace, self.dest, values)


def options(parser):
    parser.add_argument("--plot-proof", type=Path, help="Read prior aligned plot JSON / 读取已核图表回执")
    parser.add_argument("--expect-plot", help="Separately retained plot pin / 独立保管的图表回执摘要")
    parser.add_argument("--plot-by", action=_Axis, help="Second column for a cross table / 交叉表第二列")
    parser.add_argument("--by-level", action="append", help="Repeat for all second-axis levels / 逐项声明第二轴类别")
    parser.add_argument("--plot-level", action="append", metavar="LABEL",
                        help="Repeat for every allowed category, including zero counts / 逐项声明全部类别，含零频组")
    parser.add_argument("--plot-group", action=_Axis, help="Synthetic category column / 合成类别列")
    parser.add_argument("--approve-plot", action="store_true",
                        help="Allow category labels, row positions and hashes / 同意显示类别、位置、摘要")
    parser.add_argument("--plot-preview", action="store_true", help="Preview CSV and SVG / 预览频数表与图")
    parser.add_argument("--plot-table", type=Path, help="Existing count CSV / 待核对的频数表")
    parser.add_argument("--plot-svg", type=Path, help="Existing chart SVG / 待核对的条形图")


def requested(args):
    return any(getattr(args, key, None) is not None for key in ("plot_proof", "expect_plot", "plot_group", "plot_table", "plot_svg", "plot_level", "plot_by", "by_level")) or (
        getattr(args, "approve_plot", False) or getattr(args, "plot_preview", False))


def validate(args):
    if getattr(args, "plot_proof", None) is not None or getattr(args, "expect_plot", None) is not None:
        require(args.plot_proof and args.expect_plot and not args.plot_preview, "plot_evidence_required")
    require(not getattr(args, "repeated_axis", False), "plot_axis_repeated")
    if getattr(args, "plot_by", None) is not None or getattr(args, "by_level", None) is not None:
        require(args.plot_by and args.plot_level and args.by_level, "plot_axes_incomplete")
        require(args.plot_by != args.plot_group, "plot_axes_same")
        require(len(args.plot_level) * len(args.by_level) <= 20, "plot_group_limit")
    require(args.approve_plot and args.against is not None and args.plot_group, "plot_approval_and_prior")
    require((args.plot_preview and args.plot_table is None and args.plot_svg is None)
            or (not args.plot_preview and args.plot_table is not None and args.plot_svg is not None),
            "plot_pair_required")


def _groups(table, pairs, rule, field, levels=None):
    require(field in table[0] and field not in (rule["key"], rule["field"]), "plot_column")
    key, column = table[0].index(rule["key"]), table[0].index(field)
    groups, spelling = {}, {}

    def label_key(name):
        require(re.fullmatch(r"[A-Za-z0-9\u4e00-\u9fff][A-Za-z0-9_\u4e00-\u9fff-]{0,11}", name),
                "plot_label")
        folded = unicodedata.normalize("NFKC", name).casefold()
        return folded

    if levels is not None:
        require(1 <= len(levels) <= 20, "plot_group_limit")
        require(len({label_key(name) for name in levels}) == len(levels), "plot_domain_ambiguous")
        groups = {name: [] for name in levels}
    for i, j in pairs:
        row = table[i-1]
        name = row[column]
        if levels is not None:
            require(name.strip(), "plot_category_missing")
            require(name in groups, "plot_category_outside")
        else:
            folded = label_key(name)
            require(spelling.setdefault(folded, name) == name, "plot_label_ambiguous")
        groups.setdefault(name, []).append((row[key], i, j))
    require(1 <= len(groups) <= 20, "plot_group_limit")
    result = []
    for name, records in sorted(groups.items()):
        keys = sorted(k for k, _, _ in records)
        binding = sha(canonical(["verid-group-keys/1", rule["key"], field, name, keys]))
        result.append(dict(label=name, count=len(keys), members_sha256=binding,
                           pairs=[[i, j] for _, i, j in records]))
    return result


def _cross(raw, report, rows, args):
    rule = report["rule"]
    cols = _groups(raw, report["pairs"], rule, args.plot_by, args.by_level)
    key = raw[0].index(rule["key"])
    axes = [[field, sorted(levels)] for field, levels in
            ((args.plot_group, args.plot_level), (args.plot_by, args.by_level))]
    cells = []
    for row in rows:
        for col in cols:
            pairset = {tuple(pair) for pair in col["pairs"]}
            pairs = [pair for pair in row["pairs"] if tuple(pair) in pairset]
            keys = sorted(raw[i-1][key] for i, _ in pairs)
            labels = [row["label"], col["label"]]
            mark = sha(canonical(["verid-cell/1", rule["key"], axes, labels, keys]))
            cells.append(dict(label="/".join(labels), levels=labels, count=len(keys),
                              members_sha256=mark, pairs=pairs))
    return axes, cells


def _render(groups, total, table_pin, cross=False):
    page, start, number = (980, 430, 896) if cross else (760, 210, 676)
    height = 132 + 44*len(groups)
    caption = "First / second category" if cross else "Synthetic counts"
    canvas = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {page} {height}" role="img">',
        f'<title>Included records by category, n = {total}</title>',
        f'<metadata>verid-count-table/1 sha256 {table_pin}</metadata>',
        f'<rect width="{page}" height="{height}" fill="#fbfaf5"/>',
        '<g font-family="sans-serif" fill="#182e37">',
        f'<text x="28" y="37" font-size="21" font-weight="bold">Included records · n = {total}</text>',
        f'<text x="28" y="62" font-size="13">{caption} · full scale equals total included</text>']
    for index, g in enumerate(groups):
        y = 81 + 44*index
        # A declared category may have zero observations. Encode the scale in integer thousandths.
        units = (444000*g["count"] + total//2)//total
        width = f"{units//1000}.{units%1000:03d}"
        canvas.extend([
            f'<text x="28" y="{y+19}" font-size="16">{g["label"]}</text>',
            f'<rect x="{start}" y="{y}" width="444" height="26" fill="#dfe9e6"/>',
            f'<rect x="{start}" y="{y}" width="{width}" height="26" fill="#12665e"/>',
            f'<text x="{number}" y="{y+19}" font-size="16">{g["count"]}</text>'])
    canvas.extend([f'<text x="28" y="{height-16}" font-size="12">Table SHA-256 · {table_pin[:16]}</text>',
                   '</g>', '</svg>'])
    return "\n".join(canvas) + "\n"


def _prior(args, read, expected):
    saved = decode(read(args.plot_proof, 2 * 1024 * 1024))
    report = saved.get("report")
    require(saved.get("format") == "verid-plot-check/1" and type(report) is dict, "plot_envelope")
    version = report.get("format")
    require(version, "plot_format_missing")
    require(version in ("verid-count-plot/1", "verid-count-plot/2", "verid-cross-count/1"),
            "plot_format_unsupported")
    require(saved.get("technical") == "aligned" and saved.get("hold") is False
            and saved.get("manual_review") == "required" and saved.get("blockers") == [],
            "plot_prior_incomplete")
    require(saved.get("receipt") == args.expect_plot == sha(canonical(report)), "plot_pin_mismatch")
    require(version == expected["format"], "plot_granularity_mismatch")
    require(canonical(report) == canonical(expected), "plot_prior_changed")
    require(saved.get("observed") == {k: expected[k + "_sha256"] for k in ("table", "svg")},
            "plot_observation_mismatch")


def check(args, read, raw, sample):
    report = sample["report"]
    levels = getattr(args, "plot_level", None)
    groups = _groups(raw, report["pairs"], report["rule"], args.plot_group, levels)
    axes = None
    if getattr(args, "plot_by", None):
        axes, groups = _cross(raw, report, groups, args)
    total = report["derived_count"]
    require(sum(g["count"] for g in groups) == total == report["manuscript_count"]["value"],
            "plot_total_mismatch")
    if axes:
        mark = sha(canonical(["verid-axes/1", axes]))
        table = "first,second,count,total,members_sha256,sample_receipt,axes_sha256\n" + "".join(
            f'{a},{b},{g["count"]},{total},{g["members_sha256"]},{sample["receipt"]},{mark}\n'
            for g in groups for a, b in [g["levels"]])
    else:
        # Keep observed-only V91 files byte-compatible. Bind even a fully observed domain.
        suffix = ",declared_levels_sha256" if levels else ""
        mark = "," + sha(canonical(["verid-levels/1", sorted(levels)])) if levels else ""
        table = f"group,count,total,members_sha256,sample_receipt{suffix}\n" + "".join(
            f'{g["label"]},{g["count"]},{total},{g["members_sha256"]},{sample["receipt"]}{mark}\n' for g in groups)
    table_pin = sha(table.encode())
    svg = _render(groups, total, table_pin, bool(axes))
    proof = dict(format="verid-count-plot/1", sample=sample["receipt"], column=args.plot_group,
                 denominator=total, groups=groups, table_sha256=table_pin, svg_sha256=sha(svg.encode()))
    if axes:
        proof.update(format="verid-cross-count/1", axes=axes)
    elif levels:
        proof.update(format="verid-count-plot/2", declared_levels=sorted(levels))
    result = dict(format="verid-plot-check/1", report=proof, technical="preview", receipt=None,
                  manual_review="required", blockers=[], hold=False,
                  notice="Private synthetic counts only. Confirm grouping and interpretation manually. / "
                         "私有合成频数。分组依据、图意、权限和科研真实性均须另核。")
    if args.plot_preview:
        return dict(result, table_csv=table, chart_svg=svg)
    if getattr(args, "plot_proof", None) is not None:
        _prior(args, read, proof)
        result["prior_plot"] = "matched_reconstruction"
    observed = {}
    for kind, path in (("table", args.plot_table), ("svg", args.plot_svg)):
        observed[kind] = sha(read(path, 262144))
        if observed[kind] != proof[kind+"_sha256"]:
            result["blockers"].append("plot_"+kind+"_mismatch")
    if result["blockers"]:
        return dict(result, hold=True, technical="hold", observed=observed)
    return dict(result, technical="aligned", observed=observed, receipt=sha(canonical(proof)))
