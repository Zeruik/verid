"""Fixed Verid analysis recipe. Only bounded, inert table cells are accepted."""

from __future__ import annotations

import hashlib
import json
import re
import sys
from decimal import Decimal
from fractions import Fraction

from .analysis import (MAX_BATCHES, MAX_INPUT, AnalysisError, _canonical,
                       _check_shape, _digest, _flags, code_digest)
from .isolation import lockdown

_SCALE = 1_000_000_000
_NUMBER = re.compile(r"[+-]?(?:[0-9]{1,16}(?:\.[0-9]{0,16})?|\.[0-9]{1,16})(?:[eE][+-]?[0-9]{1,2})?")


def _identifier(value: str) -> bool:
    return bool(value) and value[0].isalnum() and all(
        ch.isalnum() or ch in "._-" for ch in value
    )


def _units(value: str, row: int) -> int:
    if not _NUMBER.fullmatch(value):
        raise AnalysisError("invalid_value", row)
    numerator, denominator = Decimal(value).as_integer_ratio()
    units, remainder = divmod(numerator * _SCALE, denominator)
    if remainder or abs(units) > _SCALE * 1_000_000_000:
        raise AnalysisError("invalid_value", row)
    return units


def _mean(total: int, size: int) -> Fraction:
    return Fraction(total, size * _SCALE)


def _summarize(table: list[list[str]]) -> dict:
    """Integer accumulation and exact contrasts. One pass per sensitivity check."""
    _check_shape(table)
    seen = set()
    records = []
    counts, totals = [0, 0], [0, 0]
    batches = {}
    for row, (sample, group, value, batch) in enumerate(table[1:], 2):
        if not _identifier(sample):
            raise AnalysisError("invalid_id", row)
        if sample in seen:
            raise AnalysisError("duplicate_id", row)
        seen.add(sample)
        if group not in ("control", "treatment"):
            raise AnalysisError("invalid_group", row)
        if not _identifier(batch):
            raise AnalysisError("invalid_batch", row)
        arm = int(group == "treatment")
        units = _units(value, row)
        counts[arm] += 1
        totals[arm] += units
        records.append((row, sample, arm, units))
        sizes, sums = batches.setdefault(batch, ([0, 0], [0, 0]))
        if len(batches) > MAX_BATCHES:
            raise AnalysisError("too_many_batches", row)
        sizes[arm] += 1
        sums[arm] += units
    if not all(counts):
        raise AnalysisError("missing_group")
    means = [_mean(total, n) for total, n in zip(totals, counts)]
    effect = means[1] - means[0]
    metrics = {
        "control_n": counts[0], "treatment_n": counts[1],
        "control_mean": float(means[0]), "treatment_mean": float(means[1]),
        "difference": float(effect),
    }
    exact = {
        "control_mean": str(means[0]), "treatment_mean": str(means[1]),
        "difference": str(effect),
    }
    lower = upper = None
    eligible = 0
    flipped = touches_zero = False
    for row, sample, arm, units in records:
        if counts[arm] == 1:
            continue
        eligible += 1
        remaining = _mean(totals[arm] - units, counts[arm] - 1)
        contrast = remaining - means[0] if arm else means[1] - remaining
        if lower is None or contrast < lower[0]:
            lower = contrast, sample, row
        if upper is None or contrast > upper[0]:
            upper = contrast, sample, row
        flipped |= contrast * effect < 0
        touches_zero |= contrast == 0
    leave = {
        "eligible": eligible, "excluded": len(records) - eligible,
        "sign_flip": flipped, "touches_zero": touches_zero,
    }
    for label, bound in (("min", lower), ("max", upper)):
        leave[label] = float(bound[0]) if bound else None
        leave[label + "_id"] = bound[1] if bound else None
        leave[label + "_row"] = bound[2] if bound else None
        exact["leave_one_out_" + label] = str(bound[0]) if bound else None

    strata = []
    comparable = []
    for batch, (sizes, sums) in sorted(batches.items()):
        contrast = None
        if all(sizes):
            contrast = _mean(sums[1], sizes[1]) - _mean(sums[0], sizes[0])
            comparable.append(contrast)
        strata.append({
            "batch": batch, "control_n": sizes[0], "treatment_n": sizes[1],
            "difference": float(contrast) if contrast is not None else None,
            "difference_exact": str(contrast) if contrast is not None else None,
        })
    balanced = sum(comparable) / len(batches) if len(comparable) == len(batches) else None
    exact["balanced_difference"] = str(balanced) if balanced is not None else None
    sensitivity = {
        "leave_one_out": leave, "batches": strata,
        "balanced_difference": float(balanced) if balanced is not None else None,
        "counterevidence": _flags(counts, effect, leave, comparable, len(batches), balanced),
    }
    return {"metrics": metrics, "sensitivity": sensitivity, "exact": exact}


def _run(grant, source, expected_input):
    if grant != "--approved":
        raise AnalysisError("approval_required")
    if code_digest() != source:
        raise AnalysisError("code_mismatch")
    try:
        environment = lockdown()
    except Exception:
        raise AnalysisError("isolation_unavailable") from None
    payload = sys.stdin.buffer.read(MAX_INPUT + 1)
    if len(payload) > MAX_INPUT:
        raise AnalysisError("input_too_large")
    if hashlib.sha256(payload).hexdigest() != expected_input:
        raise AnalysisError("input_mismatch")
    table = json.loads(payload.decode("utf-8"))
    result = _summarize(table)
    return {
        **result, "environment": environment, "code_sha256": source,
        "input_sha256": expected_input, "output_sha256": _digest(result),
    }


def main(grant=None, source=None, expected_input=None) -> int:
    """Write exactly one canonical JSON document, never file paths or tracebacks."""
    try:
        answer = _run(grant, source, expected_input)
    except AnalysisError as error:
        answer = {"error": error.code, "row": error.row}
    except Exception:
        answer = {"error": "worker_failed", "row": None}
    sys.stdout.buffer.write(_canonical(answer))
    return 0
