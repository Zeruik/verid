"""Read-only raw G3 cache adapter for synthetic E5.1 comparison."""
from dataclasses import fields, is_dataclass, replace
from fractions import Fraction
import json


def _order(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)


def _raw(value):
    kind = type(value)
    if value is None:
        return {"type": "NoneType", "value": None}
    if kind in (bool, int, str):
        return {"type": kind.__name__, "value": value}
    if kind is Fraction:
        return {"type": "Fraction", "numerator": value.numerator,
                "denominator": value.denominator}
    if kind in (tuple, list):
        return {"type": kind.__name__, "items": [_raw(x) for x in value]}
    if kind in (set, frozenset):
        return {"type": kind.__name__,
                "items": sorted((_raw(x) for x in value), key=_order)}
    if kind is dict:
        pairs = [[_raw(k), _raw(v)] for k, v in value.items()]
        return {"type": "dict", "items": sorted(pairs, key=_order)}
    if is_dataclass(value) and not isinstance(value, type):
        return {"type": "dataclass", "class": kind.__qualname__,
                "fields": [[f.name, _raw(getattr(value, f.name))]
                           for f in fields(value)]}
    raise TypeError("unsupported raw cache field type: " + kind.__qualname__)


def cache_snapshot(cache):
    return _raw(cache)


def bad_cache_binding(cache):
    return replace(cache, state="0" * 64)
