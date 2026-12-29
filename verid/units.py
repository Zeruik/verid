"""Exact unit conversion and within-source checks for reported contrasts.

The caller chooses the measured unit and supplies the result's exact Fraction.
Group sizes always use 'count'. No unit or rounding rule is inferred from text.
"""

from __future__ import annotations

import re
import unicodedata
from fractions import Fraction
from typing import NamedTuple

# Scale of one unit in its reference unit. Counts are deliberately distinct
# from dimensionless ratios. Percentages refer to absolute points in contrasts.
_SCALE = {
    "1": ("ratio", Fraction(1)),
    "%": ("ratio", Fraction(1, 100)),
    "ms": ("time", Fraction(1, 1000)),
    "s": ("time", Fraction(1)),
    "mm": ("length", Fraction(1, 1000)),
    "cm": ("length", Fraction(1, 100)),
    "m": ("length", Fraction(1)),
    "g": ("mass", Fraction(1, 1000)),
    "kg": ("mass", Fraction(1)),
    "count": ("count", Fraction(1)),
}
UNITS = (*_SCALE, "unknown")
_METRICS = ("control_mean", "treatment_mean", "difference")
_MAX_CLAIMS = 250
_MAX_MAGNITUDE = 10**12
_MAX_BITS = 432
_DECIMAL = re.compile(r"[+-]?(?:[0-9]{1,13}(?:\.[0-9]{0,12})?|\.[0-9]{1,12})")


class UnitError(ValueError):
    """A bounded diagnostic. Never echo arbitrary input into a review."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def _unit(text: str) -> str:
    if type(text) is not str or len(text) > 7 or text not in UNITS:
        raise UnitError("invalid_unit")
    return text


def _number(text: str, *, tolerance=False) -> Fraction:
    # Bound syntax before numeric parsing, in particular fractions and exponents.
    error = "invalid_tolerance" if tolerance else "invalid_number"
    if type(text) is not str or len(text) > 27 or not _DECIMAL.fullmatch(text):
        raise UnitError(error)
    value = Fraction(text)
    if abs(value) > _MAX_MAGNITUDE or (tolerance and value < 0):
        raise UnitError(error)
    return value


def _observed(value: Fraction) -> Fraction:
    # Permit exact integer counts, never booleans, binary floats or decimal text.
    if type(value) is int and value.bit_length() <= _MAX_BITS:
        value = Fraction(value)
    if (type(value) is not Fraction or value.numerator.bit_length() > _MAX_BITS
            or value.denominator.bit_length() > _MAX_BITS or abs(value) > _MAX_MAGNITUDE):
        raise UnitError("invalid_observation")
    return value


def _status(*units: str) -> str:
    if "unknown" in units:
        return "unknown"
    if len({_SCALE[u][0] for u in units}) != 1:
        return "incompatible"
    return "same" if len(set(units)) == 1 else "converted"


def _convert(value: Fraction, source: str, target: str) -> Fraction:
    return value * _SCALE[source][1] / _SCALE[target][1]


def physical_scale(source: str, target: str):
    """Exact multiplicative scale for physical measurements, excluding ratios and counts."""
    status = _status(_unit(source), _unit(target))
    if status in ("unknown", "incompatible"):
        return status, None
    dimension = _SCALE[source][0]
    if dimension not in ("length", "mass", "time"):
        return "unsupported", None
    return dimension, _convert(Fraction(1), source, target)


def compare(value: Fraction, source_unit: str, claim_unit: str,
            asserted: str, tolerance: str) -> dict:
    """Compare one observation in the claim's unit with an inclusive absolute tolerance."""
    source, target = _unit(source_unit), _unit(claim_unit)
    measured = _observed(value)
    stated, limit = _number(asserted), _number(tolerance, tolerance=True)
    status = _status(source, target)
    if status in ("unknown", "incompatible"):
        return dict(unit_status=status, observed=None, observed_exact=None, matches=None)
    result = _convert(measured, source, target)
    return dict(unit_status=status, observed=float(result), observed_exact=str(result),
                matches=abs(result - stated) <= limit)


class _Claim(NamedTuple):
    id: int
    dataset: str
    unit: str
    value: Fraction
    tolerance: Fraction


def _identifier(key) -> int:
    if type(key) is not int or not 1 <= key < 2**53:
        raise UnitError("invalid_claim")
    return key


def _dataset(name) -> str:
    if (type(name) is not str or not 1 <= len(name) <= 130 or name != name.strip()
            or any(unicodedata.category(ch).startswith("C") or ch in "/\\" for ch in name)):
        raise UnitError("invalid_claim")
    return unicodedata.normalize("NFC", name)


def _check_group(source_id: int, group: dict[str, list[_Claim]]) -> dict:
    # Never take a Cartesian product, even if repeated values appear identical.
    rows = [c for key in _METRICS for c in sorted(group[key], key=lambda c: c.id)]
    out = dict(source_id=source_id, dataset=rows[0].dataset, claim_ids=[c.id for c in rows],
               status="ambiguous", unit="unknown", expected=None, expected_exact=None,
               difference=None, difference_exact=None, tolerance=None, tolerance_exact=None)
    if len(rows) != 3:
        return out
    control, treatment, reported = rows
    target = reported.unit
    out.update(unit=target, difference=float(reported.value), difference_exact=str(reported.value))
    status = _status(control.unit, treatment.unit, target)
    if status in ("unknown", "incompatible"):
        out["status"] = status
        return out
    expected = (_convert(treatment.value, treatment.unit, target)
                - _convert(control.value, control.unit, target))
    # Each stated number represents [value - tolerance, value + tolerance].
    # The two possible difference intervals overlap iff this inequality holds.
    limit = sum(_convert(c.tolerance, c.unit, target) for c in rows)
    match = abs(expected - reported.value) <= limit
    out.update(status="match" if match else "conflict",
               expected=float(expected), expected_exact=str(expected),
               tolerance=float(limit), tolerance_exact=str(limit))
    return out


def consistency(claims: list[dict]) -> list[dict]:
    """Check complete current triples per source version and logical dataset.

    This calculation uses only the three assertions. A match says nothing
    about whether the underlying observations reproduce those assertions.
    """
    if type(claims) is not list:
        raise UnitError("invalid_claim")
    if len(claims) > _MAX_CLAIMS:
        raise UnitError("claim_limit")
    seen = set()
    grouped = {}
    for item in claims:
        if type(item) is not dict or type(item.get("source_current")) is not bool:
            raise UnitError("invalid_claim")
        if not item["source_current"]:
            continue
        metric = item.get("metric")
        if type(metric) is not str or len(metric) > 16:
            raise UnitError("invalid_claim")
        if metric in ("control_n", "treatment_n"):
            continue
        if metric not in _METRICS:
            raise UnitError("invalid_claim")
        cid = _identifier(item.get("id"))
        if cid in seen:
            raise UnitError("duplicate_claim_id")
        seen.add(cid)
        source_id = _identifier(item.get("source_id"))
        name = _dataset(item.get("dataset"))
        row = _Claim(cid, name, _unit(item.get("unit")), _number(item.get("value")),
                     _number(item.get("tolerance"), tolerance=True))
        group = grouped.setdefault((source_id, name.casefold()), {})
        group.setdefault(metric, []).append(row)
    return [_check_group(key[0], group) for key, group in sorted(grouped.items())
            if len(group) == len(_METRICS)]
