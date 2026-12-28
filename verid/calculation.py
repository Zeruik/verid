"""Independent, exact check of the fixed recipe, plus a zero-referenced SVG chart."""
from __future__ import annotations

import re
from collections import defaultdict
from decimal import Decimal
from statistics import mean
from fractions import Fraction

from .ledger import Problem, canonical, sha
from .review import METRICS, exact_value


def reference(table: list[list[str]]) -> dict:
    if not table or table[0] != ["sample_id", "group", "value", "batch"]:
        raise Problem("bad_table")
    values = {"control": [], "treatment": []}
    seen = set()
    try:
        for row in table[1:]:
            sample, group, text, _ = row
            if (not isinstance(text, str) or not re.fullmatch(
                    r"[+-]?(?:[0-9]{1,16}(?:\.[0-9]{0,16})?|\.[0-9]{1,16})(?:[eE][+-]?[0-9]{1,2})?", text)):
                raise Problem("bad_table")
            val = Decimal(text)
            if (sample in seen or not val.is_finite() or abs(val) > 10**9
                    or (Fraction(val) * 10**9).denominator != 1):
                raise Problem("bad_table")
            seen.add(sample)
            values[group].append(Fraction(val))
        control, treatment = values["control"], values["treatment"]
        a, b = sum(control) / len(control), sum(treatment) / len(treatment)
    except (KeyError, ValueError, ArithmeticError, TypeError) as exc:
        raise Problem("bad_table") from exc
    return dict(control_mean=a, treatment_mean=b, control_n=len(control),
                treatment_n=len(treatment), difference=b-a)


def check_result(table, result):
    if sha(canonical(table)) != result["input_sha256"]:
        raise Problem("input_mismatch", 409)
    payload = {k: result[k] for k in ("exact", "metrics", "sensitivity")}
    if sha(canonical(payload)) != result["output_sha256"]:
        raise Problem("output_mismatch", 409)
    expected = reference(table)
    for key in METRICS:
        if (exact_value(result, key) != expected[key]
                or float(result["metrics"][key]) != float(expected[key])):
            raise Problem("calculation_mismatch", 409)
    _independent_sensitivity(table, expected, result)
    return payload


def _independent_sensitivity(table, m, result):
    """Recalculate batch and deletion checks using rational mean displacements."""
    baseline = m["difference"]
    omitted, by_batch = [], defaultdict(lambda: {"control": [], "treatment": []})
    for row_number, (sample, group, text, batch) in enumerate(table[1:], 2):
        x = Fraction(Decimal(text))
        by_batch[batch][group].append(x)
        n = m[group + "_n"]
        if n > 1:
            delta = (m[group + "_mean"] - x) / (n-1)
            adjusted = baseline + delta if group == "treatment" else baseline - delta
            omitted.append((adjusted, row_number, sample))
    loo = dict(eligible=len(omitted), excluded=len(table)-1-len(omitted),
               sign_flip=any(v*baseline < 0 for v, _, _ in omitted),
               touches_zero=any(v == 0 for v, _, _ in omitted))
    exact = {k: str(m[k]) for k in ("difference", "control_mean", "treatment_mean")}
    for k, choose in (("min", min), ("max", max)):
        value, row, sample = choose(omitted, key=lambda x: x[0], default=(None, None, None))
        loo[k] = float(value) if value is not None else None
        loo[k+"_id"], loo[k+"_row"] = sample, row
        exact["leave_one_out_"+k] = str(value) if value is not None else None
    batches, deltas = [], []
    for name, arms in sorted(by_batch.items()):
        a, b = arms["control"], arms["treatment"]
        contrast = mean(b) - mean(a) if a and b else None
        if contrast is not None:
            deltas.append(contrast)
        batches.append(dict(batch=name, control_n=len(a), treatment_n=len(b),
                            difference=float(contrast) if contrast is not None else None,
                            difference_exact=str(contrast) if contrast is not None else None))
    balanced = mean(deltas) if len(deltas) == len(batches) else None
    exact["balanced_difference"] = str(balanced) if balanced is not None else None
    flags = []
    if m["control_n"] != m["treatment_n"]:
        flags.append("uneven_group_sizes")
    if min(m["control_n"], m["treatment_n"]) == 1:
        flags.append("insufficient_replicates")
    if not baseline:
        flags.append("no_pooled_difference")
    if loo["sign_flip"]:
        flags.append("leave_one_out_flip")
    if baseline and loo["touches_zero"]:
        flags.append("leave_one_out_zero")
    if balanced is None:
        flags.append("missing_batch_group")
    elif baseline * balanced < 0:
        flags.append("balanced_direction_flip")
    if any(x * baseline < 0 for x in deltas):
        flags.append("opposing_batch")
    if baseline and 0 in deltas:
        flags.append("zero_batch_difference")
    check = dict(leave_one_out=loo, batches=batches, counterevidence=sorted(flags),
                 balanced_difference=float(balanced) if balanced is not None else None)
    if canonical(check) != canonical(result["sensitivity"]) or canonical(exact) != canonical(result["exact"]):
        raise Problem("sensitivity_mismatch", 409)


def chart(result):
    m = result["metrics"]
    first, second = m["control_mean"], m["treatment_mean"]
    lo, hi = min(first, second, 0), max(first, second, 0)
    scale = 360 / (hi - lo or 1)
    zero = 142 - lo*scale
    content = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 680 234" role="img" aria-labelledby="t">',
        '<title id="t">Synthetic group means with a zero baseline</title>',
        '<rect width="680" height="234" fill="#f5f3ed"/>',
        '<g font-family="system-ui, sans-serif" fill="#292552">',
        '<text x="24" y="34" font-size="18" font-weight="600">Verid · Recomputed group means</text>',
        f'<line x1="{zero:.3f}" x2="{zero:.3f}" y1="54" y2="171" stroke="#777386"/>',
        f'<text x="{zero:.3f}" y="186" font-size="12" text-anchor="middle">0</text>',
    ]
    for name, value, y, color in (("Control", first, 64, "#292552"), ("Treatment", second, 122, "#bf872d")):
        left = min(zero, zero+value*scale)
        content.extend([
            f'<text x="24" y="{y+23}" font-size="15">{name}</text>',
            f'<rect x="{left:.3f}" y="{y}" width="{abs(value*scale):.3f}" height="32" fill="{color}"/>',
            f'<text x="522" y="{y+23}" font-size="15">{value:.9g}</text>',
        ])
    content.append(f'<text x="24" y="216" font-size="13">SYNTHETIC  /  Treatment − control = {m["difference"]:.9g}  ·  See metrics.json for exact fractions</text></g></svg>')
    return "\n".join(content).encode()
