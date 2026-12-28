"""Public API and integrity checks for the fixed two-group analysis."""

from __future__ import annotations

import hashlib
import importlib.resources
import json
import math
import os
import re
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

from .isolation import child_environment, worker_facts

HEADER = ["sample_id", "group", "value", "batch"]
MAX_ROWS = 10_000
MAX_BATCHES = 256
MAX_INPUT = 4 * 1024 * 1024
TIMEOUT = 10
_SOURCES = ("analysis.py", "worker.py", "isolation/__init__.py")
_OUTPUT_KEYS = ("metrics", "sensitivity", "exact")
# Only the trusted package is added after the interpreter's isolated stdlib paths.
# No data, code from attachments, or shell commands enter this bootstrap.
_BOOTSTRAP = (
    "import sys; sys.path.append(sys.argv[1]); "
    "from verid.worker import main; sys.exit(main(*sys.argv[2:]))"
)
_ERRORS = {
    "approval_required": "Explicit approval is required for this run",
    "invalid_shape": "Expected two to 10,000 records with four text fields",
    "invalid_header": "Expected sample_id,group,value,batch in this order",
    "invalid_id": "Use 1–64 letters, digits, dots, underscores or hyphens, starting with a letter or digit",
    "duplicate_id": "Duplicate sample ID",
    "invalid_batch": "Invalid batch ID",
    "too_many_batches": "The table exceeds 256 batches",
    "invalid_group": "Group must be control or treatment",
    "missing_group": "Both control and treatment groups are required",
    "invalid_value": "Expected a finite number within ±1 billion, up to 9 decimal places",
    "input_too_large": "The encoded table exceeds 4 MiB",
    "invalid_input": "Invalid text or input encoding",
    "input_mismatch": "Input verification failed",
    "source_unavailable": "Analysis source is unavailable",
    "code_mismatch": "Analysis code changed during startup",
    "isolation_unavailable": "Required worker restrictions could not be established",
    "worker_failed": "The isolated analysis did not complete",
    "timeout": "The analysis exceeded the wall-clock limit",
    "invalid_output": "The analysis result failed validation",
}


class AnalysisError(ValueError):
    """A bounded, display-safe diagnostic. Row numbers include the header."""

    def __init__(self, code: str, row: int | None = None):
        self.code = code if code in _ERRORS else "worker_failed"
        self.row = row
        where = f" (row {row})" if row is not None else ""
        super().__init__(_ERRORS[self.code] + where)


def _canonical(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def _digest(obj) -> str:
    return hashlib.sha256(_canonical(obj)).hexdigest()


def analysis_sources() -> dict[str, bytes]:
    """Return exact installed source bytes under stable, relative export names."""
    try:
        root = importlib.resources.files("verid")
        return {f"verid/{name}": root.joinpath(name).read_bytes() for name in _SOURCES}
    except (OSError, ImportError, KeyError, TypeError, ValueError):
        raise AnalysisError("source_unavailable") from None


def code_digest() -> str:
    """SHA-256 of canonical JSON mapping export paths to per-file SHA-256 hex."""
    return _digest({k: hashlib.sha256(v).hexdigest() for k, v in analysis_sources().items()})


def _check_shape(table) -> None:
    if type(table) is not list or not 3 <= len(table) <= MAX_ROWS + 1:
        raise AnalysisError("invalid_shape")
    for i, row in enumerate(table, 1):
        if (type(row) is not list or len(row) != len(HEADER)
                or any(type(cell) is not str or len(cell) > 64 for cell in row)):
            raise AnalysisError("invalid_shape", i)
    if table[0] != HEADER:
        raise AnalysisError("invalid_header", 1)


def _flags(counts, effect, leave, comparable, groups, balanced) -> list[str]:
    """Stable codes for review prompts, distinct from numerical agreement."""
    checks = {
        "uneven_group_sizes": counts[0] != counts[1],
        "insufficient_replicates": 1 in counts,
        "no_pooled_difference": effect == 0,
        "leave_one_out_flip": leave["sign_flip"],
        "leave_one_out_zero": leave["touches_zero"] and effect != 0,
        "missing_batch_group": len(comparable) != groups,
        "opposing_batch": any(value * effect < 0 for value in comparable),
        "zero_batch_difference": effect != 0 and 0 in comparable,
        "balanced_direction_flip": balanced is not None and balanced * effect < 0,
    }
    return sorted(k for k, active in checks.items() if active)


def _ratio(value, text) -> Fraction:
    """Bound integer conversion and reject exponents in returned exact ratios."""
    if (type(value) is not float or not math.isfinite(value)
            or type(text) is not str
            or not re.fullmatch(r"-?[0-9]{1,800}(?:/[1-9][0-9]{0,799})?", text)):
        raise AnalysisError("invalid_output")
    ratio = Fraction(text)
    if str(ratio) != text or abs(ratio) > 2_000_000_000 or float(ratio) != value:
        raise AnalysisError("invalid_output")
    return ratio


def _validate_body(obj, table) -> None:
    """Cross-check returned identities, counts and bounds against the granted input."""
    error = AnalysisError("invalid_output")
    metrics, sensitivity, exact = (obj[k] for k in _OUTPUT_KEYS)
    if (set(metrics) != {"control_mean", "treatment_mean", "difference", "control_n", "treatment_n"}
            or set(exact) != {"control_mean", "treatment_mean", "difference",
                              "leave_one_out_min", "leave_one_out_max", "balanced_difference"}
            or set(sensitivity) != {"leave_one_out", "batches", "balanced_difference", "counterevidence"}):
        raise error
    control, treatment, effect = (
        _ratio(metrics[k], exact[k]) for k in ("control_mean", "treatment_mean", "difference")
    )
    if treatment - control != effect:
        raise error
    groups = {}
    for _, group, _, batch in table[1:]:
        sizes = groups.setdefault(batch, [0, 0])
        sizes[int(group == "treatment")] += 1
    counts = [sum(c[i] for c in groups.values()) for i in (0, 1)]
    for k, n in zip(("control_n", "treatment_n"), counts):
        if type(metrics[k]) is not int or metrics[k] != n or n < 1:
            raise error
    leave = sensitivity["leave_one_out"]
    excluded = counts.count(1)
    if (set(leave) != {"min", "max", "min_row", "max_row", "min_id", "max_id",
                       "eligible", "excluded", "sign_flip", "touches_zero"}
            or type(leave["eligible"]) is not int or type(leave["excluded"]) is not int
            or leave["eligible"] != len(table) - 1 - excluded or leave["excluded"] != excluded
            or type(leave["sign_flip"]) is not bool or type(leave["touches_zero"]) is not bool):
        raise error
    bounds = []
    for key in ("min", "max"):
        value, text = leave[key], exact["leave_one_out_" + key]
        sample, row = leave[key + "_id"], leave[key + "_row"]
        if leave["eligible"]:
            if type(row) is not int or not 2 <= row <= len(table) or sample != table[row - 1][0]:
                raise error
            bounds.append(_ratio(value, text))
        elif (value, text, sample, row) != (None, None, None, None):
            raise error
    if bounds != sorted(bounds) or leave["sign_flip"] != any(b * effect < 0 for b in bounds):
        raise error
    if leave["touches_zero"] and (not bounds or not bounds[0] <= 0 <= bounds[1]):
        raise error
    if 0 in bounds and not leave["touches_zero"]:
        raise error
    batches = sensitivity["batches"]
    if type(batches) is not list or len(batches) != len(groups):
        raise error
    complete = []
    for batch, (name, sizes) in zip(batches, sorted(groups.items())):
        if (set(batch) != {"batch", "control_n", "treatment_n", "difference", "difference_exact"}
                or batch["batch"] != name or type(batch["control_n"]) is not int
                or type(batch["treatment_n"]) is not int
                or [batch["control_n"], batch["treatment_n"]] != sizes):
            raise error
        if all(sizes):
            complete.append(_ratio(batch["difference"], batch["difference_exact"]))
        elif batch["difference"] is not None or batch["difference_exact"] is not None:
            raise error
    balanced, text = sensitivity["balanced_difference"], exact["balanced_difference"]
    if len(complete) == len(groups):
        balanced = _ratio(balanced, text)
        if balanced != sum(complete) / len(groups):
            raise error
    elif balanced is not None or text is not None:
        raise error
    flags = sensitivity["counterevidence"]
    if flags != _flags(counts, effect, leave, complete, len(groups), balanced):
        raise error


def _validated(raw: bytes, source: str, data: str, table: list[list[str]]) -> dict:
    """Check the typed worker envelope before a result can enter the evidence log."""
    error = AnalysisError("invalid_output")
    try:
        if len(raw) > 256 * 1024:
            raise error
        obj = json.loads(raw.decode("utf-8"))
        if _canonical(obj) != raw or type(obj) is not dict:
            raise error
        if set(obj) == {"error", "row"}:
            row = obj["row"]
            if (type(obj["error"]) is not str or obj["error"] not in _ERRORS
                    or (row is not None and (type(row) is not int or not 1 <= row <= len(table)))):
                raise error
            raise AnalysisError(obj["error"], row)
        if set(obj) != {*_OUTPUT_KEYS, "environment", "code_sha256", "input_sha256", "output_sha256"}:
            raise error
        if obj["code_sha256"] != source or obj["input_sha256"] != data:
            raise error
        if obj["output_sha256"] != _digest({k: obj[k] for k in _OUTPUT_KEYS}):
            raise error
        if _canonical(obj["environment"]) != _canonical(worker_facts()):
            raise error
        _validate_body(obj, table)
        return obj
    except AnalysisError:
        raise
    except (ValueError, KeyError, TypeError, ArithmeticError, RecursionError):
        raise error from None


def run_analysis(table: list[list[str]], *, approved: bool = False) -> dict:
    """Compute an approved synthetic contrast in one disposable, restricted worker."""
    if approved is not True:
        raise AnalysisError("approval_required")
    _check_shape(table)
    try:
        payload = _canonical(table)
    except (UnicodeError, ValueError):
        raise AnalysisError("invalid_input") from None
    if len(payload) > MAX_INPUT:
        raise AnalysisError("input_too_large")
    source = code_digest()
    data = hashlib.sha256(payload).hexdigest()
    root = Path(__file__).absolute().parent.parent
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        result = subprocess.run(
            [sys.executable, "-I", "-B", "-S", "-X", "utf8", "-c", _BOOTSTRAP,
             os.fspath(root), "--approved", source, data],
            cwd=root if root.is_dir() else root.parent,
            input=payload, capture_output=True, timeout=TIMEOUT,
            close_fds=True, env=child_environment(), creationflags=flags,
        )
    except subprocess.TimeoutExpired:
        raise AnalysisError("timeout") from None
    except (OSError, KeyError, ValueError, subprocess.SubprocessError):
        raise AnalysisError("worker_failed") from None
    if result.returncode or result.stderr:
        raise AnalysisError("worker_failed")
    return _validated(result.stdout, source, data, table)
