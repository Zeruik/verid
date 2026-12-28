"""Two isolated studies and a read-only synthetic claim transfer."""
import json
from pathlib import Path
import tempfile
import unittest

from verid.ledger import Problem, canonical, is_link, sha
from verid.service import initialize, perform


class ClaimTransfer(unittest.TestCase):
    def test_import_diagnostics(self):
        import subprocess
        from unittest.mock import patch
        from verid.service import prepare, DEMO_LICENSE

        for fault, code in ((subprocess.TimeoutExpired("parser", 10), "parser_timeout"),
                            (OSError(), "parser_start_failed"),
                            (None, "parser_unavailable")):
            with patch("verid.formats.subprocess.run", side_effect=fault,
                       return_value=subprocess.CompletedProcess([], 1)), self.assertRaisesRegex(Problem, code):
                prepare("data.csv", b"a,b\n1,2\n", DEMO_LICENSE)

    def test_scope_and_rejection(self):
        root = Path(__file__).resolve().parents[1] / ".work"
        self.assertFalse(is_link(root))
        root.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            a, b = (Path(tmp) / f"{name}.db" for name in ("sender", "receiver"))
            sid = initialize(a)
            initialize(b, empty=True)
            state = perform(a, "state", dict(study=sid))
            csv = next(f for f in state["files"] if f["name"] == "observations.csv")
            state = perform(a, "run", dict(study=sid, revision=state["revision"],
                                            file=csv["id"], approved=True))["state"]
            first = state["claims"][0]["id"]
            old = dict(study=sid, revision=state["revision"], claim=first, consent=True)
            state = perform(a, "review", dict(study=sid, revision=state["revision"], claim=first,
                            reason="Sentinel-88 private note", review="contested"))["state"]
            before = a.read_bytes(), b.read_bytes()
            with self.assertRaises(Problem):
                perform(a, "slice", old, readonly=True)
            current = dict(old, revision=state["revision"])
            with self.assertRaises(Problem):
                perform(a, "slice", dict(current, consent=False), readonly=True)
            for c in state["claims"]:
                package = perform(a, "slice", dict(current, claim=c["id"]), readonly=True)
                checked = perform(b, "inspect-slice", package, readonly=True)
                self.assertEqual(checked["status"], c["status"])
                self.assertEqual(checked["computed"], c["observed_exact"])
                self.assertEqual(checked["origin"]["claim"], c["id"])
                self.assertNotIn("Sentinel", package["raw"])
                self.assertEqual(set(json.loads(package["raw"])["files"]),
                                 {c["source_name"], "observations.csv"})
            with self.assertRaises(Problem):
                perform(b, "inspect-slice", dict(package, digest="0"*64), readonly=True)
            for mutate in (lambda d: d["files"].pop("observations.csv"),
                           lambda d: d["files"]["observations.csv"].update(content="AA=="),
                           lambda d: d["relations"].pop(),
                           lambda d: d.update(computed="999"),
                           lambda d: d.update(notes="Sentinel"),
                           lambda d: d["origin"].update(version=1),
                           lambda d: d.update(chart_sha256="0"*64),
                           lambda d: d.update(recipe_sha256="0"*64)):
                doc = json.loads(package["raw"])
                mutate(doc)
                raw = canonical(doc)
                with self.assertRaises(Problem):
                    perform(b, "inspect-slice", dict(raw=raw.decode(), digest=sha(raw)), readonly=True)
            self.assertEqual(before, (a.read_bytes(), b.read_bytes()))
