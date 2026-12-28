"""Synthetic column disclosure tests. No network or external documents."""
import json
import unittest
from pathlib import Path
from unittest.mock import patch

from verid import fixtures
from verid.column import construct, inspect_column, check_original
from verid.ledger import Problem, canonical, sha
from verid.service import initialize, perform
from .test_ledger import workspace
from .test_service import upload


class Column(unittest.TestCase):
    def test_custom_spreadsheet_and_tampering(self):
        with workspace() as temp:
            database = Path(temp) / "study.db"
            study = initialize(database, empty=True)
            rows = [(str(i), "private-sentinel", str(i - 2), "ignored") for i in range(12)]
            with patch.object(fixtures, "_HEADERS", ("code", "secret", "length", "site")), \
                    patch.object(fixtures, "_ROWS", rows):
                original = fixtures._workbook()
            state = perform(database, "state", {})
            state = perform(database, "import", dict(study=study, revision=state["revision"],
                            files=[upload("secret.xlsx", original, unit="cm")]))["state"]
            args = dict(study=study, revision=state["revision"], file=state["files"][0]["id"],
                        column=3, unit="cm", consent=True, claimed="3.5")
            before = database.read_bytes()
            for change in (dict(consent=False), dict(column=0), dict(column=True), dict(column=2),
                           dict(unit="m"), dict(revision=1), dict(claimed="NaN")):
                with self.assertRaises(Problem):
                    perform(database, "column", {**args, **change}, readonly=True)
            package = perform(database, "column", args, readonly=True)
            checked = inspect_column(**package)
            self.assertEqual(checked["result"]["mean"], "7/2")
            self.assertEqual(checked["claim"]["status"], "match")
            self.assertNotRegex(package["raw"], r"secret|sentinel|length|ignored|xlsx")
            check_original(checked, ".xlsx", original)
            with self.assertRaisesRegex(Problem, "source_mismatch"):
                check_original(checked, ".xlsx", original + b"x")
            # Even a self-consistent replacement of the values fails original binding.
            other = construct(sha(original), 1, 3, "cm", ["1"] * 12, "1")
            raw = canonical(other)
            with self.assertRaisesRegex(Problem, "projection_mismatch"):
                check_original(inspect_column(raw.decode(), sha(raw)), ".xlsx", original)
            with self.assertRaisesRegex(Problem, "column_digest"):
                inspect_column(package["raw"], "0" * 64)
            for mutate in (lambda d: d["projection"]["values"].pop(),
                           lambda d: d["result"].update(mean="0"),
                           lambda d: d["claim"].update(status="conflict"),
                           lambda d: d.update(path="private"),
                           lambda d: d["projection"]["scope"].update(first_row=1),
                           lambda d: d.pop("result")):
                doc = json.loads(package["raw"])
                mutate(doc)
                raw = canonical(doc)
                with self.assertRaises(Problem):
                    inspect_column(raw.decode(), sha(raw))
            duplicate = '{"claim":null,' + package["raw"][1:]
            with self.assertRaises(Problem):
                inspect_column(duplicate, sha(duplicate.encode()))
            self.assertEqual(before, database.read_bytes())

    def test_exact_and_bounds(self):
        for values in ([], ["1"]*257, ["1", ""], ["1e2"], ["=1"], [True], [" 5"], ["0.1234567891"]):
            with self.assertRaises(Problem):
                construct("a"*64, 1, 1, "g", values, "1")
        doc = construct("b"*64, 2, 1, "g", ["0.1", "0.2"], "0.15")
        self.assertEqual(doc["result"]["mean"], "3/20")
        self.assertEqual(doc["claim"]["status"], "match")
