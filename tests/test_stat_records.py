"""Local statistical ledger. All study bytes below are synthetic."""
import json
import unittest
from pathlib import Path
from unittest.mock import patch

from verid.bundle import verify_bundle
from verid.column import POPULATION, SAMPLE, construct
from verid.ledger import Ledger, Problem, canonical, sha
from verid.service import initialize, perform
from .test_ledger import workspace
from .test_service import assert_closed, upload


class Statistics(unittest.TestCase):
    def setUp(self):
        tmp = workspace()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "study.db"
        self.sid = initialize(self.path, empty=True)
        self.raw = b"site,length\nA,18\nB,20\nC,22\n"
        self.file = self.add(self.raw)
        self.args = dict(consent=True, persist=True, file=self.file, column=2, unit="cm",
                         recipe=POPULATION, claimed="4")

    def state(self):
        return perform(self.path, "state", {}, readonly=True)

    def act(self, op, **data):
        return perform(self.path, op, dict(study=self.sid, revision=self.state()["revision"], **data))

    def add(self, raw):
        return self.act("import", files=[upload("length.csv", raw, unit="cm")])["outcome"]["files"][0]

    def save(self, **changes):
        args = {**self.args, **changes}
        result = self.act("column", **args)
        return self.act("save-stat", **args, digest=result["digest"])["outcome"]["stat"]

    def test_history_and_replay(self):
        a = self.save()
        b = self.save(claimed="8/3")
        self.save(claimed="4", recipe=SAMPLE)
        saved = self.state()
        assert_closed(self, saved["graph"])
        self.assertEqual([s["status"] for s in saved["statistics"]], ["conflict", "match", "match"])
        self.assertEqual([e for e in saved["graph"]["links"] if e["rel"] == "conflicts_with"],
                         [dict(source=f"z{b}", rel="conflicts_with", target=f"z{a}")])
        self.act("toggle-stat", stat=a, enabled=False, reason="withdraw incorrect assertion")
        self.assertEqual(self.state()["statistics"][0]["status"], "withdrawn")
        self.assertEqual(self.act("summary", mode="exact", consent=True)["summary"]["claims"], 2)
        self.assertFalse(any(e["rel"] == "conflicts_with" for e in self.state()["graph"]["links"]))
        self.act("toggle-stat", stat=a, enabled=True, reason="restore for review")
        self.add(self.raw.replace(b"22", b"25"))
        self.assertEqual(self.state()["statistics"][0]["status"], "source_changed")
        self.add(b"site,length\nA,18\n")
        self.assertEqual(self.state()["statistics"][0]["status"], "missing")
        self.assertEqual(self.act("history", at_revision=saved["revision"])["statistics"][0]["after"]["status"],
                         "missing")
        self.assertEqual(self.act("recheck-stat", stat=b, consent=True)["status"], "missing")
        self.act("select", file=self.file, reason="back to pinned input")
        self.assertEqual(self.state()["statistics"][0]["status"], "conflict")
        before = self.path.read_bytes()
        result = perform(self.path, "recheck-stat", dict(study=self.sid, revision=self.state()["revision"],
                         stat=b, consent=True), readonly=True)
        self.assertTrue(result["source_checked"])
        self.assertEqual(json.loads(result["raw"])["result"]["variance"], "8/3")
        self.assertEqual(before, self.path.read_bytes())
        raw = self.act("export", consent=True)
        report = verify_bundle(raw)
        from tools.interop_check import inspect_archive
        inspect_archive(raw)
        summary = self.act("summary", mode="exact", consent=True)["summary"]
        self.assertEqual(summary["counts"]["conflict"]["open"], 1)
        self.assertEqual(summary["claims"], 3)
        self.assertEqual((report["statistics_checked"], report["statistic_conflicts"]), (3, 1))

    def test_workbook_persistence(self):
        from verid import fixtures
        rows = [(str(i), "sentinel", str(i-3), "omitted") for i in range(12)]
        with patch.object(fixtures, "_HEADERS", ("id", "memo", "length", "other")), \
                patch.object(fixtures, "_ROWS", rows):
            raw = fixtures._workbook()
        fid = self.act("import", files=[upload("synthetic.xlsx", raw, unit="cm")])["outcome"]["files"][0]
        sid = self.save(file=fid, column=3, claimed="143/12")
        self.assertEqual(initialize(self.path, readonly=True), self.sid)
        check = self.act("recheck-stat", consent=True, stat=sid)
        self.assertNotRegex(check["raw"], r"sentinel|memo|length|omitted|xlsx")
        self.assertEqual(json.loads(check["raw"])["claim"]["status"], "match")
        self.assertEqual(self.act("raw", file=fid), raw)

    def test_consent_atomicity_and_dependency(self):
        preview = self.act("column", **self.args)
        request = dict(study=self.sid, revision=self.state()["revision"], **self.args, digest=preview["digest"])
        before = self.path.read_bytes()
        for changes in (dict(consent=False), dict(persist=False), dict(claimed="8/3"), dict(recipe=SAMPLE),
                        dict(digest="a"*64)):
            with self.assertRaises(Problem):
                perform(self.path, "save-stat", {**request, **changes})
        with self.assertRaises(Problem):
            perform(self.path, "save-stat", request, readonly=True)
        with patch("verid.service.check_capacity", side_effect=Problem("export_limit")):
            with self.assertRaisesRegex(Problem, "export_limit"):
                perform(self.path, "save-stat", request)
        self.assertEqual(before, self.path.read_bytes())
        self.save()
        with self.assertRaises(Problem):
            perform(self.path, "save-stat", request)
        with self.assertRaisesRegex(Problem, "stat_duplicate"):
            self.save()
        # A self-consistent, fully rehashed packet with the same variance but permuted rows.
        packet = construct(sha(self.raw), 1, 2, "cm", ["22", "20", "18"], "4", POPULATION)
        with Ledger(self.path) as db:
            with db.transaction(write=True):
                db.add(self.sid, "stat.saved", dict(file=self.file, packet=packet, packet_sha256=sha(canonical(packet))))
            with self.assertRaisesRegex(Problem, "projection_mismatch"):
                db.verify()
