"""Exact comparisons and independent checks on synthetic statements only."""

import copy
import itertools
import json
import math
import unittest
from fractions import Fraction

from verid.units import UNITS, UnitError, compare, consistency


def triple(*, source=5, dataset="observations.csv", first=1, units=("s", "s", "s"),
           values=("10", "12", "2"), tolerances=("0", "0", "0")):
    metrics = ("control_mean", "treatment_mean", "difference")
    return [
        {"source_id": source, "dataset": dataset, "source_current": True, "id": first + i,
         "unit": units[i], "metric": m, "value": values[i], "tolerance": tolerances[i]}
        for i, m in enumerate(metrics)
    ]


class CompareTests(unittest.TestCase):
    def test_all_pairs_against_integer_base_ticks(self):
        # This reference uses the smallest named unit in each family.
        scales = {
            "1": ("ratio", 100), "%": ("ratio", 1),
            "ms": ("time", 1), "s": ("time", 1000),
            "mm": ("length", 1), "cm": ("length", 10), "m": ("length", 1000),
            "g": ("mass", 1), "kg": ("mass", 1000), "count": ("count", 1),
        }
        self.assertEqual(UNITS, (*scales, "unknown"))
        for a, b in itertools.product(UNITS, repeat=2):
            with self.subTest(source=a, target=b):
                result = compare(Fraction(11, 7), a, b, "0", "0")
                self.assertEqual(set(result), {"unit_status", "observed", "observed_exact", "matches"})
                if "unknown" in (a, b):
                    status = "unknown"
                elif scales[a][0] != scales[b][0]:
                    status = "incompatible"
                else:
                    status = "same" if a == b else "converted"
                self.assertEqual(result["unit_status"], status)
                if status in ("unknown", "incompatible"):
                    self.assertIsNone(result["observed"])
                    self.assertIsNone(result["observed_exact"])
                    self.assertIsNone(result["matches"])
                else:
                    expected = Fraction(11 * scales[a][1], 7 * scales[b][1])
                    self.assertEqual(result["observed"], float(expected))
                    self.assertEqual(result["observed_exact"], str(expected))
                    self.assertIs(result["matches"], False)
                json.dumps(result, allow_nan=False)

    def test_decimal_boundary_is_exact_and_inclusive(self):
        for target, limit, matches in (("1999", "1", True), ("1999", ".999999999999", False),
                                       ("2001", "1", True), ("2001.000000000001", "1", False)):
            result = compare(Fraction(2), "s", "ms", target, limit)
            self.assertEqual(result["observed_exact"], "2000")
            self.assertIs(result["matches"], matches)
        thirds = compare(Fraction(1, 3), "1", "%", "33.333333333333", "0")
        self.assertEqual(thirds["observed_exact"], "100/3")
        self.assertIs(thirds["matches"], False)
        self.assertTrue(compare(Fraction(1, 3), "1", "%", "33.333333333333", "0.000000000001")["matches"])

    def test_matching_never_uses_a_rounded_display(self):
        almost_one = Fraction(10**25 + 1, 10**25)
        result = compare(almost_one, "m", "m", "1", "0")
        self.assertEqual(result["observed"], 1.0)
        self.assertNotEqual(result["observed_exact"], "1")
        self.assertFalse(result["matches"])

    def test_signed_and_count_values(self):
        self.assertTrue(compare(Fraction(-3, 20), "1", "%", "-15.", "-0")["matches"])
        self.assertTrue(compare(Fraction(25), "%", "1", "+.25", "0.0")["matches"])
        self.assertTrue(compare(6, "count", "count", "6", "0")["matches"])
        self.assertIsNone(compare(6, "count", "1", "6", "0")["matches"])
        self.assertIsNone(compare(0, "unknown", "unknown", "0", "0")["matches"])

    def test_malformed_numbers_and_nonfinite_input_rejected(self):
        for text in ("1e300", "1e-1", "-nan", "NaN", "inf", "1/2", "0.0000000000001",
                     "1000000000001", "1 ", " 2", "3\n", "２", "1,000", "=3", "1_000",
                     "x" * 10_000, 1.2, None, False, [], {}):
            with self.subTest(text=str(text)[:24]), self.assertRaises(UnitError) as cm:
                compare(Fraction(1), "unknown", "s", text, "0")
            self.assertEqual(cm.exception.code, "invalid_number")
            with self.assertRaises(UnitError) as cm:
                compare(Fraction(1), "s", "s", "1", text)
            self.assertEqual(cm.exception.code, "invalid_tolerance")
        with self.assertRaises(UnitError):
            compare(1, "s", "s", "1", "-0.01")

    def test_invalid_unit_and_observation_fail_without_echoing_data(self):
        for invalid in (None, "", "SEC", "S", "kg ", " m", "㎏", "kg/s", "private-marker", [], 1):
            with self.assertRaises(UnitError) as cm:
                compare(1, "s", invalid, "1", "0")
            self.assertEqual(str(cm.exception), "invalid_unit")
        for invalid in (True, 1.0, math.nan, math.inf, "1", None, {}, 10**12 + 1,
                        Fraction(1, 1 << 500), Fraction((1 << 500) + 1, 1 << 500)):
            with self.assertRaises(UnitError) as cm:
                compare(invalid, "1", "1", "1", "0")
            self.assertEqual(cm.exception.code, "invalid_observation")


class ConsistencyTests(unittest.TestCase):
    def test_agreement_is_internal_even_if_an_observation_disagrees(self):
        # The synthetic report states 10, 13 and 3. Its independent raw result is 2.
        report = triple(units=("1", "1", "1"), values=("10", "13", "3"))
        result, = consistency(report)
        self.assertEqual(result["status"], "match")
        self.assertEqual(result["expected_exact"], "3")
        self.assertFalse(compare(Fraction(2), "1", "1", report[2]["value"], "0")["matches"])
        report[2]["value"] = "2"
        self.assertEqual(consistency(report)[0]["status"], "conflict")

    def test_converted_tolerances_cover_the_closed_boundary(self):
        report = triple(units=("s", "ms", "ms"), values=("0.9", "1100", "202.25"),
                        tolerances=("0.001", "1", "0.25"))
        before = copy.deepcopy(report)
        result, = consistency(report)
        self.assertEqual(report, before)
        self.assertEqual(result, {
            "status": "match", "source_id": 5, "dataset": "observations.csv",
            "claim_ids": [1, 2, 3], "unit": "ms", "expected": 200.0, "expected_exact": "200",
            "difference": 202.25, "difference_exact": "809/4",
            "tolerance": 2.25, "tolerance_exact": "9/4",
        })
        report[2]["value"] = "202.250000000001"
        self.assertEqual(consistency(report)[0]["status"], "conflict")
        report[2]["value"] = "197.75"
        self.assertEqual(consistency(report)[0]["status"], "match")

    def test_percentage_points_and_negative_direction(self):
        report = triple(units=("%", "1", "%"), values=("40", ".25", "-15"))
        result, = consistency(report)
        self.assertEqual((result["status"], result["expected_exact"]), ("match", "-15"))
        report[2]["value"] = "-37.5"  # Relative change is a different quantity.
        self.assertEqual(consistency(report)[0]["status"], "conflict")
        ratio, = consistency(triple(units=("%", "%", "1"), values=("40", "25", "-.15")))
        self.assertEqual((ratio["status"], ratio["expected_exact"]), ("match", "-3/20"))

    def test_mixed_lengths_and_masses(self):
        for units, values in [(("mm", "cm", "m"), ("1", "2", "0.019")),
                              (("kg", "g", "g"), ("1", "900", "-100"))]:
            result, = consistency(triple(units=units, values=values))
            self.assertEqual(result["status"], "match")

    def test_no_implicit_rounding_and_no_binary_float_drift(self):
        self.assertEqual(consistency(triple(values=("0.07", "0.09", "0.02")))[0]["status"], "match")
        self.assertEqual(consistency(triple(values=("1.0", "1.04", "0.0")))[0]["status"], "conflict")
        self.assertEqual(consistency(triple(values=("1.0", "1.04", "0.0"),
                                            tolerances=(".05", "0", ".05")))[0]["status"], "match")

    def test_unknown_and_incompatible_are_inconclusive(self):
        for units, status in [(("m", "kg", "m"), "incompatible"),
                              (("count", "1", "1"), "incompatible"),
                              (("unknown", "s", "s"), "unknown"),
                              (("s", "s", "unknown"), "unknown"),
                              (("unknown", "unknown", "unknown"), "unknown")]:
            row, = consistency(triple(units=units))
            self.assertEqual(row["status"], status)
            self.assertEqual(row["unit"], units[-1])
            self.assertEqual(row["difference_exact"], "2")
            for k in ("expected", "expected_exact", "tolerance", "tolerance_exact"):
                self.assertIsNone(row[k])

    def test_only_current_complete_groups_and_no_cross_source_pairing(self):
        self.assertEqual(consistency([]), [])
        rows = triple()
        rows[2]["source_current"] = False
        self.assertEqual(consistency(rows), [])
        rows[2].update(source_current=True, source_id=6)
        self.assertEqual(consistency(rows), [])
        rows[2].update(source_id=5, dataset="other.csv")
        self.assertEqual(consistency(rows), [])
        rows[2].update(dataset="OBSERVATIONS.csv")
        rows.extend([dict(rows[0], id=4, source_current=False),
                     dict(rows[0], id=5, metric="control_n", unit="count"),
                     dict(rows[1], id=6, metric="treatment_n", unit="count")])
        self.assertEqual(consistency(rows)[0]["claim_ids"], [1, 2, 3])

    def test_duplicate_metrics_are_not_paired_even_when_identical(self):
        for index in range(3):
            rows = triple()
            rows.append(dict(rows[index], id=4))
            result, = consistency(rows)
            self.assertEqual(result["status"], "ambiguous")
            self.assertEqual(set(result["claim_ids"]), {1, 2, 3, 4})
            self.assertEqual(result["unit"], "unknown")
            for k in ("expected", "expected_exact", "difference", "difference_exact",
                      "tolerance", "tolerance_exact"):
                self.assertIsNone(result[k])

    def test_stable_order_and_group_bounds(self):
        rows = triple(first=31, source=8) + triple(first=4, source=4, dataset="b.csv")
        rows += triple(first=11, source=4, dataset="a.csv")
        result = consistency(rows)
        self.assertEqual(result, consistency(rows[::-1]))
        self.assertEqual([r["claim_ids"] for r in result], [[11, 12, 13], [4, 5, 6], [31, 32, 33]])
        json.dumps(result, allow_nan=False)
        rows = [dict(triple()[i % 3], id=i + 1) for i in range(250)]
        ambiguous, = consistency(rows)
        self.assertEqual((ambiguous["status"], len(ambiguous["claim_ids"])), ("ambiguous", 250))
        with self.assertRaises(UnitError) as cm:
            consistency(rows + [dict(rows[0], id=251)])
        self.assertEqual(cm.exception.code, "claim_limit")

    def test_bad_claim_fields_rejected(self):
        for key, value in (("id", 0), ("id", True), ("id", 2), ("source_id", 2**53),
                           ("source_current", 1), ("dataset", "../path.csv"),
                           ("dataset", "\x00"), ("dataset", "f" * 132),
                           ("metric", "other"), ("unit", "hours"),
                           ("value", "5e42"), ("tolerance", "1/2")):
            rows = triple()
            rows[0][key] = value
            with self.subTest(field=key), self.assertRaises(UnitError):
                consistency(rows)

    def test_maximum_input_remains_finite_after_scaling(self):
        rows = triple(units=("m", "m", "mm"),
                      values=("-1000000000000", "1000000000000", "0"))
        result, = consistency(rows)
        self.assertEqual(result["expected_exact"], "2000000000000000")
        self.assertTrue(math.isfinite(result["expected"]))
        self.assertEqual(result["status"], "conflict")


if __name__ == "__main__":
    unittest.main()
