"""Independent answer checks and a genuine, approved service replay."""
from __future__ import annotations

import csv
from fractions import Fraction
from hashlib import sha256
import io
import json
from pathlib import Path
import subprocess
import sys
import unittest

from tools import benchmark as bench
from verid.ledger import Problem


def read_csv(data):
    return list(csv.DictReader(io.StringIO(data.decode("ascii"))))


def means(records):
    """Recompute directly after physically dropping rows. No service or recipe helpers."""
    control = [Fraction(row["value"]) for row in records if row["group"] == "control"]
    treatment = [Fraction(row["value"]) for row in records if row["group"] == "treatment"]
    if not control or not treatment:
        return None
    a, b = sum(control) / len(control), sum(treatment) / len(treatment)
    return str(a), str(b), str(b - a)


class CorpusTests(unittest.TestCase):
    def test_known_answers_by_deletion_and_recomputation(self):
        files = bench.corpus()
        self.assertEqual(len(files), 8)
        self.assertEqual(files, bench.corpus())
        exercised = set()
        for case in bench.CASES:
            with self.subTest(dataset=case.name):
                records = read_csv(files[case.name])
                self.assertEqual(means(records), (case.control_mean, case.treatment_mean, case.difference))
                contrasts = []
                for index, record in enumerate(records):
                    remaining = means(records[:index] + records[index + 1:])
                    if remaining:
                        contrasts.append((Fraction(remaining[2]), record["sample_id"]))
                # The fixed tie convention uses the first source row attaining each bound.
                for select, expected in ((min, case.loo_min), (max, case.loo_max)):
                    value, key = select(contrasts, key=lambda row: row[0])
                    self.assertEqual((str(value), key), expected)
                deltas = []
                for batch in sorted({record["batch"] for record in records}):
                    arms = means([record for record in records if record["batch"] == batch])
                    deltas.append(arms[2] if arms else None)
                self.assertEqual(tuple(deltas), case.by_batch)
                average = None if None in deltas else str(sum(map(Fraction, deltas)) / len(deltas))
                self.assertEqual(average, case.balanced)
                exercised.update(case.flags)
        self.assertEqual(exercised, bench.FLAGS)

    def test_source_has_no_answers_and_planted_labels_are_reproducible(self):
        files = bench.corpus()
        source = read_csv(files[bench.SOURCE])
        self.assertEqual(len(source), len(bench.CLAIMS) + len(bench.REQUIREMENTS))
        self.assertEqual(len({row["record"] for row in source}), len(source))
        self.assertTrue(all("expected" not in row and "status" not in row for row in source))
        for spec, row in zip(bench.CLAIMS, source[:len(bench.CLAIMS)], strict=True):
            self.assertEqual(row["record"], spec.key)
            self.assertEqual(row["kind"], "claim")
            if row["dataset"] not in files:
                self.assertEqual(spec.expected, "missing")
                continue
            records = read_csv(files[row["dataset"]])
            control, treatment, difference = means(records)
            answer = dict(control_mean=control, treatment_mean=treatment, difference=difference,
                          control_n=sum(r["group"] == "control" for r in records),
                          treatment_n=sum(r["group"] == "treatment" for r in records))
            error = abs(Fraction(answer[row["metric"]]) - Fraction(row["reported"]))
            self.assertEqual(spec.expected, "conflict" if error > Fraction(row["tolerance"]) else "match")
        for key, name, expected in bench.REQUIREMENTS:
            self.assertEqual(expected, "present" if name in files else "missing")
            self.assertIn(key, {row["record"] for row in source if row["kind"] == "requirement"})

    def test_scoring_does_not_hide_false_or_unscored_outcomes(self):
        self.assertEqual(bench.classify(True, True), "TP")
        self.assertEqual(bench.classify(True, False), "FN")
        self.assertEqual(bench.classify(False, True), "FP")
        self.assertEqual(bench.classify(False, False), "TN")
        self.assertEqual(bench.classify(True, None), "unscored")
        self.assertEqual(bench.classify(False, None), "unscored")

    def test_explicit_approval_is_required(self):
        for value in (False, None, 1, "true"):
            with self.assertRaisesRegex(Problem, "consent_required"):
                bench.run_benchmark(approved=value)
        for flags in ([], ["--appr"]):
            result = subprocess.run([sys.executable, "-B", "tools/benchmark.py", *flags],
                                    cwd=bench.ROOT, capture_output=True, timeout=15)
            self.assertEqual(result.returncode, 2)
            self.assertIn(b"--approve", result.stderr)
            self.assertEqual(result.stdout, b"")


class ServiceBenchmarkTests(unittest.TestCase):
    def test_approved_end_to_end_cli(self):
        # Run exactly once. This invokes the actual eight document workers,
        # seven isolated calculation workers, ledger and read-only projections.
        result = subprocess.run([sys.executable, "-B", "tools/benchmark.py", "--approve"],
                                cwd=bench.ROOT, capture_output=True, timeout=240)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, b"")
        report = json.loads(result.stdout)
        self.assertEqual(result.stdout, (json.dumps(report, ensure_ascii=True, allow_nan=False,
                                                    sort_keys=True, separators=(",", ":")) + "\n").encode("ascii"))
        self.assertEqual(report["origin"], "synthetic")
        self.assertNotIn(str(bench.ROOT), json.dumps(report, ensure_ascii=False))
        self.assertEqual(report["files_sha256"],
                         {k: sha256(v).hexdigest() for k, v in bench.corpus().items()})
        self.assertEqual(report["benchmark_sha256"], sha256(Path(bench.__file__).read_bytes()).hexdigest())
        summary = report["summary"]
        self.assertTrue(summary["passed"])
        self.assertEqual((summary["studies"], summary["files"], summary["runs"]), (1, 8, 7))
        self.assertEqual((summary["claims"], summary["requirements"]), (41, 4))
        for field, tp, tn in (("numeric", 16, 23), ("missing_claim_data", 2, 39),
                              ("missing_requirements", 2, 2), ("counterevidence", 9, 54)):
            self.assertEqual(summary[field], dict(TP=tp, TN=tn, FP=0, FN=0, unscored=0))

        cases = {c["dataset"]: c for c in report["cases"]}
        self.assertEqual(len({c["run_id"] for c in cases.values()}), 7)
        self.assertTrue(all(c["passed"] and c["isolation_checked"] and c["graph_checked"]
                            and c["observed"] == c["expected"] for c in cases.values()))
        self.assertEqual(cases["simpson.csv"]["observed"]["difference"], "4")
        self.assertEqual(cases["simpson.csv"]["batches"]["observed"], {"A": "-1", "B": "-1"})
        self.assertEqual(cases["simpson.csv"]["balanced"]["observed"], "-1")
        self.assertIsNone(cases["incomplete.csv"]["balanced"]["observed"])
        leave = cases["influence.csv"]["leave_one_out"]
        self.assertTrue(leave["sign_flip"] and leave["touches_zero"])
        self.assertEqual((leave["min"]["observed"], leave["min"]["observed_row"],
                          leave["min"]["observed_sample"]), ("-1", 5, "T02"))

        rows = read_csv(bench.corpus()[bench.SOURCE])
        self.assertEqual(len({r["claim_id"] for r in report["claims"]}), len(bench.CLAIMS))
        for index, entry in enumerate(report["claims"], 2):
            row = rows[index - 2]
            self.assertEqual(entry["record"], row["record"])
            self.assertEqual(entry["source_id"], report["source_id"])
            self.assertEqual(entry["locator"], f"{bench.SOURCE} · E{index}")
            self.assertTrue(entry["graph_checked"] and entry["passed"])
            self.assertEqual(entry["observed"], entry["expected"])
            self.assertEqual(entry["observed_status"], entry["expected_status"])
            self.assertEqual(entry["unit"], row["unit"])
            if entry["dataset"] in cases:
                case = cases[entry["dataset"]]
                self.assertEqual(entry["run_id"], case["run_id"])
                self.assertEqual(entry["data_id"], case["file_id"])
                self.assertEqual(entry["observed"], case["observed"][entry["metric"]])
                self.assertEqual(entry["before_run"], "unverified")
            else:
                self.assertEqual(entry["before_run"], "missing")
                self.assertIsNone(entry["numeric"])
                self.assertIsNone(entry["observed"])
                self.assertIsNone(entry["run_id"])
        for index, req in enumerate(report["requirements"], len(bench.CLAIMS) + 2):
            self.assertEqual(req["locator"], f"{bench.SOURCE} · C{index}")
            self.assertEqual(req["record"], rows[index - 2]["record"])
            self.assertTrue(req["graph_checked"] and req["passed"])


if __name__ == "__main__":
    unittest.main()
