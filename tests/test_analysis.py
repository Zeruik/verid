"""End-to-end worker, integrity, precision and denial tests using synthetic data."""

from __future__ import annotations

import hashlib
import json
import os
import random
import statistics
import subprocess
import sys
import unittest
from fractions import Fraction
from pathlib import Path
from unittest.mock import patch

from verid import analysis
from verid.analysis import AnalysisError, analysis_sources, code_digest, run_analysis
from verid.isolation import child_environment

ROOT = Path(__file__).absolute().parent.parent
HEADER = ["sample_id", "group", "value", "batch"]


def sample():
    table = [HEADER.copy()]
    for name, offset in (("control", 0), ("treatment", 2)):
        for i, n in enumerate([8, 9, 10, 10, 11, 12], 1):
            sample_id = f"{name[0].upper()}{i:02}"
            table.append([sample_id, name, str(n + offset), "A" if i <= 3 else "B"])
    return table


def encoded(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False,
                      separators=(",", ":")).encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def worker(code, *, env=None, args=(), payload=b""):
    return subprocess.run(
        [sys.executable, "-I", "-B", "-S", "-X", "utf8", "-c", code, str(ROOT), *args],
        env=child_environment() if env is None else env,
        input=payload, capture_output=True, close_fds=True, timeout=10,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


class AuthorizationTests(unittest.TestCase):
    def test_approval_requires_literal_true_before_any_process(self):
        with patch.object(subprocess, "run") as start:
            for value in (False, None, 1, "true", [], {}):
                with self.subTest(value=value), self.assertRaises(AnalysisError) as cm:
                    run_analysis(sample(), approved=value)
                self.assertEqual(cm.exception.code, "approval_required")
            with self.assertRaises(AnalysisError):
                run_analysis(sample())
            start.assert_not_called()

    def test_malformed_shape_rejected_before_process(self):
        with patch.object(subprocess, "run") as start:
            for table in ([], [HEADER], None, [[], [], []], [["bad"] * 4] + sample()[1:],
                          [HEADER, ["a"] * 4, [None] * 4],
                          [HEADER, ["a" * 65] * 4, ["b"] * 4],
                          [HEADER, ["\ud800"] * 4, ["b"] * 4],
                          [HEADER] + [sample()[1]] * 10_001):
                with self.subTest(size=len(table or [])), self.assertRaises(AnalysisError):
                    run_analysis(table, approved=True)
            start.assert_not_called()

    def test_input_byte_limit_before_process(self):
        # Unicode strings may fit character limits while exceeding the byte cap.
        table = [HEADER] + [["量" * 64] * 4] * 6000
        with patch.object(subprocess, "run") as start, self.assertRaises(AnalysisError) as cm:
            run_analysis(table, approved=True)
        self.assertEqual(cm.exception.code, "input_too_large")
        start.assert_not_called()

    def test_worker_refuses_an_absent_grant_and_drift(self):
        raw = encoded(sample())
        for args, error in [
            ((), "approval_required"),
            (("--approved", "0" * 64, sha(raw)), "code_mismatch"),
            (("--approved", code_digest(), "0" * 64), "input_mismatch"),
        ]:
            result = worker(analysis._BOOTSTRAP, args=args, payload=raw)
            self.assertEqual(result.returncode, 0)
            self.assertEqual(json.loads(result.stdout), {"error": error, "row": None})

    def test_abnormal_exit_and_pipe_errors_do_not_expose_details(self):
        marker = "synthetic-diagnostic-must-stay-local"
        failures = [
            {"return_value": subprocess.CompletedProcess([], 1, b"", marker.encode())},
            {"return_value": subprocess.CompletedProcess([], 0, b"{}", marker.encode())},
            {"side_effect": OSError(marker)},
            {"side_effect": subprocess.TimeoutExpired(marker, 10)},
        ]
        for case in failures:
            with patch.object(subprocess, "run", **case), self.assertRaises(AnalysisError) as cm:
                run_analysis(sample(), approved=True)
            self.assertNotIn(marker, str(cm.exception))
            self.assertIn(cm.exception.code, ("worker_failed", "timeout"))

    def test_deadline_stops_a_real_worker(self):
        with patch.object(analysis, "TIMEOUT", 0.001), self.assertRaises(AnalysisError) as cm:
            run_analysis(sample(), approved=True)
        self.assertEqual(cm.exception.code, "timeout")
        self.assertEqual(run_analysis(sample(), approved=True)["metrics"]["difference"], 2)


class IsolationTests(unittest.TestCase):
    def test_disposable_child_denies_io_and_has_no_parent_environment(self):
        code = """
import sys, json, os, socket, ctypes, subprocess
sys.path.append(sys.argv[1])
from verid.isolation import lockdown
info = lockdown()
checks = []
for op in (lambda: open('absent-file', 'rb'), lambda: os.listdir('.'),
           lambda: socket.socket(), lambda: ctypes.create_string_buffer(12),
           lambda: sys.audit('subprocess.Popen', '', (), None, None),
           lambda: sys.audit('exec', None)):
    try:
        op()
    except PermissionError:
        checks.append('denied')
    except Exception:
        checks.append('unexpected')
    else:
        checks.append('allowed')
print(json.dumps([info, checks, len(os.environ), sys.stdin.buffer.read().decode()]))
"""
        with patch.dict(os.environ, {"VERID_SYNTHETIC_CANARY": "local-only"}):
            result = worker(code, payload=b"private-pipe")
        self.assertEqual(result.returncode, 0)
        info, checks, variables, content = json.loads(result.stdout)
        self.assertEqual(checks, ["denied"] * 6)
        self.assertEqual(variables, 0)
        self.assertEqual(content, "private-pipe")
        self.assertEqual(info["network"], "socket-probes-denied")
        self.assertEqual(info["source_read"], "denied")
        self.assertEqual(info["memory_bytes"], 256 * 1024 * 1024)
        self.assertEqual(info["cpu_seconds"], 5)
        self.assertEqual(info["platform"], sys.platform)
        self.assertNotIn("local-only", str(result))
        self.assertNotIn(str(ROOT), json.dumps(info, ensure_ascii=False))

    def test_unexpected_environment_fails_closed(self):
        env = dict(child_environment(), VERID_SYNTHETIC_CANARY="block-me")
        result = worker(analysis._BOOTSTRAP, env=env, payload=b"ignored",
                        args=("--approved", code_digest(), "0" * 64))
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout), {"error": "isolation_unavailable", "row": None})
        self.assertNotIn(b"block-me", result.stdout + result.stderr)

    def test_unavailable_os_restrictions_fail_before_reading_input(self):
        script = """
import sys
sys.path.append(sys.argv[1])
from verid.worker import main
from verid import isolation
def unavailable(*args):
    raise OSError('synthetic failure')
isolation._windows = isolation._linux = unavailable
sys.exit(main(*sys.argv[2:]))
"""
        result = worker(script, args=("--approved", code_digest(), "0" * 64), payload=b"ignored")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout), {"error": "isolation_unavailable", "row": None})
        self.assertNotIn(b"synthetic failure", result.stdout + result.stderr)


class IntegrityTests(unittest.TestCase):
    def test_independent_source_and_result_digests(self):
        table = sample()
        original = encoded(table)
        output = run_analysis(table, approved=True)
        self.assertEqual(encoded(table), original)
        self.assertEqual(output["input_sha256"], sha(original))
        self.assertEqual(output["input_sha256"],
                         "a4b190d5fe91bec9689d711a59464339cdb34696de4a12bc7deb840c08937e79")
        content = {k: output[k] for k in ("exact", "metrics", "sensitivity")}
        self.assertEqual(output["output_sha256"], sha(encoded(content)))
        self.assertEqual(output["output_sha256"],
                         "761bd7a55413be47d192ca0149b65e5645e1c996f67f656a008efc648f5fc85f")
        sources = analysis_sources()
        self.assertEqual(set(sources), {"verid/analysis.py", "verid/worker.py",
                                        "verid/isolation/__init__.py"})
        for name, data in sources.items():
            self.assertEqual((ROOT / name).read_bytes(), data)
        manifest = {k: sha(v) for k, v in sources.items()}
        self.assertEqual(code_digest(), sha(encoded(manifest)))
        self.assertEqual(output["code_sha256"], code_digest())

    def test_determinism_and_different_textual_encodings(self):
        table = sample()
        first = run_analysis(table, approved=True)
        self.assertEqual(run_analysis(table, approved=True), first)
        table[1][2] = "8.0"
        second = run_analysis(table, approved=True)
        self.assertNotEqual(second["input_sha256"], first["input_sha256"])
        self.assertEqual(second["output_sha256"], first["output_sha256"])
        table[1][2] = "8.1"
        third = run_analysis(table, approved=True)
        self.assertNotEqual(third["input_sha256"], second["input_sha256"])
        self.assertNotEqual(third["output_sha256"], second["output_sha256"])

    def test_tampered_or_noncanonical_results_rejected(self):
        original = run_analysis(sample(), approved=True)
        source, data = original["code_sha256"], original["input_sha256"]
        changed_metrics = dict(original["metrics"], difference=3)
        tampered = dict(original, metrics=changed_metrics)
        body = {k: tampered[k] for k in ("metrics", "exact", "sensitivity")}
        forged = dict(tampered, output_sha256=sha(encoded(body)))
        unsafe = dict(original, environment=dict(original["environment"], audit_guard="disabled"))
        for raw in (b"?", b'{"x": NaN}', b"[]" * 200000, encoded(original) + b"\n",
                    encoded(dict(original, code_sha256="0" * 64)), encoded(unsafe),
                    encoded(tampered), encoded(forged)):
            with self.assertRaises(AnalysisError) as cm:
                analysis._validated(raw, source, data, sample())
            self.assertEqual(cm.exception.code, "invalid_output")


    def test_forged_sensitivity_fields_are_rejected_even_with_a_new_digest(self):
        original = run_analysis(sample(), approved=True)
        for obj, field, value in [
            ("leave", "min_row", 4), ("leave", "sign_flip", True),
            ("leave", "touches_zero", True), ("exact", "difference", "2e0"),
            ("sensitivity", "counterevidence", ["opposing_batch"]),
            ("sensitivity", "balanced_difference", -9.5),
            ("environment", "unexpected", "unwanted metadata"),
        ]:
            forged = json.loads(encoded(original))
            part = forged["sensitivity"]["leave_one_out"] if obj == "leave" else forged[obj]
            part[field] = value
            body = {k: forged[k] for k in ("metrics", "exact", "sensitivity")}
            forged["output_sha256"] = sha(encoded(body))
            with self.subTest(field=field), self.assertRaises(AnalysisError) as cm:
                analysis._validated(encoded(forged), original["code_sha256"],
                                    original["input_sha256"], sample())
            self.assertEqual(cm.exception.code, "invalid_output")


class NumericalTests(unittest.TestCase):
    def test_sample_and_leave_one_out_bounds(self):
        result = run_analysis(sample(), approved=True)
        self.assertEqual(result["metrics"], {
            "control_mean": 10.0, "treatment_mean": 12.0, "difference": 2.0,
            "control_n": 6, "treatment_n": 6,
        })
        self.assertEqual(result["exact"]["leave_one_out_min"], "8/5")
        self.assertEqual(result["exact"]["leave_one_out_max"], "12/5")
        sensitivity = result["sensitivity"]
        self.assertEqual(sensitivity["counterevidence"], [])
        self.assertEqual([b["difference"] for b in sensitivity["batches"]], [2, 2])
        self.assertEqual(sensitivity["leave_one_out"], {
            "eligible": 12, "excluded": 0, "min": 1.6, "max": 2.4,
            "min_id": "C01", "min_row": 2, "max_id": "C06", "max_row": 7,
            "sign_flip": False, "touches_zero": False,
        })

    def test_rounding_never_changes_the_contrast(self):
        table = [HEADER, ["甲-1", "control", "999999999.999999999", "批次1"],
                 ["乙-1", "treatment", "1e9", "批次1"]]
        result = run_analysis(table, approved=True)
        self.assertEqual(result["metrics"]["difference"], 1e-9)
        self.assertEqual(result["exact"]["difference"], "1/1000000000")
        self.assertEqual(result["sensitivity"]["leave_one_out"]["eligible"], 0)
        self.assertIsNone(result["sensitivity"]["leave_one_out"]["min"])
        self.assertIn("insufficient_replicates", result["sensitivity"]["counterevidence"])

    def test_against_independent_naive_enumeration(self):
        rng = random.Random(177)
        for size in (5, 17, 75):
            rows = [[f"S{i}", "control" if i % 2 else "treatment",
                     f"{rng.randint(-500, 500) / 1000:.3f}", str(i % 3)]
                    for i in range(size)]

            def contrast(data):
                controls = [Fraction(r[2]) for r in data if r[1] == "control"]
                treatment = [Fraction(r[2]) for r in data if r[1] == "treatment"]
                return statistics.mean(treatment) - statistics.mean(controls)

            result = run_analysis([HEADER, *rows], approved=True)
            naive = [contrast(rows[:i] + rows[i + 1:]) for i in range(len(rows))]
            self.assertEqual(Fraction(result["exact"]["difference"]), contrast(rows))
            self.assertEqual(Fraction(result["exact"]["leave_one_out_min"]), min(naive))
            self.assertEqual(Fraction(result["exact"]["leave_one_out_max"]), max(naive))
            self.assertEqual(result["sensitivity"]["leave_one_out"]["min_row"], naive.index(min(naive)) + 2)
            self.assertEqual(result["sensitivity"]["leave_one_out"]["max_row"], naive.index(max(naive)) + 2)

    def test_opposing_batch_effect_reveals_a_pooled_reversal(self):
        # In each batch, treatment is lower by one. The pooled difference is +4.
        rows = [HEADER]
        for name, batch, value, n in [
            ("control", "A", "1", 3), ("treatment", "A", "0", 1),
            ("control", "B", "11", 1), ("treatment", "B", "10", 3),
        ]:
            for _ in range(n):
                rows.append([str(len(rows)), name, value, batch])
        result = run_analysis(rows, approved=True)
        self.assertEqual(result["metrics"]["difference"], 4)
        self.assertEqual(result["sensitivity"]["balanced_difference"], -1)
        self.assertIn("opposing_batch", result["sensitivity"]["counterevidence"])
        self.assertIn("balanced_direction_flip", result["sensitivity"]["counterevidence"])

    def test_outlier_and_incomplete_batch_are_explicit(self):
        table = [HEADER, ["C1", "control", "1", "A"], ["C2", "control", "1", "A"],
                 ["T1", "treatment", "0", "A"], ["T2", "treatment", "3", "B"]]
        result = run_analysis(table, approved=True)
        sensitivity = result["sensitivity"]
        self.assertTrue(sensitivity["leave_one_out"]["sign_flip"])
        self.assertIsNone(sensitivity["balanced_difference"])
        self.assertIsNone(sensitivity["batches"][1]["difference"])
        self.assertIn("missing_batch_group", sensitivity["counterevidence"])
        self.assertIn("leave_one_out_flip", sensitivity["counterevidence"])

    def test_zero_is_distinct_from_reversal_or_missing(self):
        table = [HEADER, ["a", "control", "-1", "A"], ["b", "control", "0", "A"],
                 ["c", "treatment", "0", "A"]]
        result = run_analysis(table, approved=True)
        sensitivity = result["sensitivity"]
        self.assertFalse(sensitivity["leave_one_out"]["sign_flip"])
        self.assertTrue(sensitivity["leave_one_out"]["touches_zero"])
        self.assertIn("leave_one_out_zero", sensitivity["counterevidence"])
        self.assertIn("uneven_group_sizes", sensitivity["counterevidence"])
        table[1][2] = "0"
        result = run_analysis(table, approved=True)
        self.assertEqual(result["sensitivity"]["balanced_difference"], 0)
        self.assertIn("no_pooled_difference", result["sensitivity"]["counterevidence"])

    def test_invalid_cells_and_duplicate_ids_report_a_safe_row(self):
        for column, value, error in [
            (0, "C02", "duplicate_id"), (0, "../other", "invalid_id"),
            (1, "placebo", "invalid_group"), (3, "=2+2", "invalid_batch"),
            *[(2, v, "invalid_value") for v in
              ("", "=1+1", "NaN", "inf", "-Infinity", "1e-10", "1e99", "0.1 ", "1,000")],
        ]:
            table = sample()
            table[1][column] = value
            with self.subTest(value=value), self.assertRaises(AnalysisError) as cm:
                run_analysis(table, approved=True)
            # Duplicates become detectable on the second occurrence.
            row = 3 if error == "duplicate_id" else 2
            self.assertEqual((cm.exception.code, cm.exception.row), (error, row))

    def test_missing_group_and_batch_overflow(self):
        rows = sample()[:7]
        with self.assertRaises(AnalysisError) as cm:
            run_analysis(rows, approved=True)
        self.assertEqual(cm.exception.code, "missing_group")
        rows = [HEADER] + [[str(i), "treatment" if i else "control", "1", str(i)] for i in range(257)]
        with self.assertRaises(AnalysisError) as cm:
            run_analysis(rows, approved=True)
        self.assertEqual((cm.exception.code, cm.exception.row), ("too_many_batches", 258))

    def test_largest_supported_table(self):
        table = [HEADER] + [[f"S{i}", "treatment" if i % 2 else "control",
                             str(i % 2), str(i % 3)] for i in range(10_000)]
        result = run_analysis(table, approved=True)
        self.assertEqual(result["exact"]["difference"], "1")
        self.assertEqual(result["sensitivity"]["leave_one_out"]["eligible"], 10_000)


if __name__ == "__main__":
    unittest.main()
