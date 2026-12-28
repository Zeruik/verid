"""Domain-level regressions for revisions, decisions, provenance, recovery and scope."""
from __future__ import annotations

import base64
import io
import json
import shutil
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from verid import analysis
from verid.bundle import verify_bundle
from verid.fixtures import sample_documents
from verid.ledger import Ledger, Problem, canonical, sha
from verid.service import initialize, perform

from .test_ledger import workspace


def upload(name, contents, **fields):
    item = dict(name=name, consent=True, origin="synthetic", license="synthetic", unit="1",
                source="local synthetic task", data=base64.b64encode(contents).decode("ascii"))
    return {**item, **fields}


def assert_closed(test, graph):
    ids = [node["id"] for node in graph["nodes"]]
    test.assertEqual(len(ids), len(set(ids)))
    for edge in graph["links"]:
        test.assertIn(edge["source"], ids)
        test.assertIn(edge["target"], ids)


class Study(unittest.TestCase):
    """Clone a closed test ledger. No test shares writes or user state."""
    @classmethod
    def setUpClass(cls):
        cls.temp = workspace()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.root = Path(cls.temp.name)
        cls.seed = cls.root / "seed.sqlite3"
        cls.sid = initialize(cls.seed)
        cls.first = perform(cls.seed, "state", {})
        cls.docs = sample_documents()
        cls.k = {f["name"]: f["id"] for f in cls.first["files"]}
        cls.csv, cls.doc = cls.k["observations.csv"], cls.k["report.docx"]
        cls.claim = cls.first["claims"][0]["id"]
        cls.executed = cls.root / "executed.sqlite3"
        shutil.copyfile(cls.seed, cls.executed)
        cls.example = perform(cls.executed, "run", dict(study=cls.sid, revision=cls.first["revision"],
                                                       file=cls.csv, approved=True))
        if "run" not in cls.example["outcome"]:
            raise AssertionError(cls.example["outcome"])
        cls.rid = cls.example["outcome"]["run"]

    def setUp(self):
        self.path = self.root / "current.sqlite3"
        shutil.copyfile(self.executed, self.path)
        self.state = perform(self.path, "state", {})

    def query(self, op, *, readonly=False, **args):
        options = {"study": self.sid, "revision": self.state["revision"], **args}
        return perform(self.path, op, options, readonly=readonly)

    def edit(self, op, **args):
        answer = self.query(op, **args)
        self.state = answer["state"]
        assert_closed(self, self.state["graph"])
        return answer["outcome"]

    def test_count_summary_consent_scope_and_rollback(self):
        import runpy
        checker = runpy.run_path(str(Path(__file__).resolve().parents[1]/"tools/check-summary.py"))["check"]
        for bad in (False, 1, "on"):
            with self.assertRaisesRegex(Problem, "consent_required"):
                self.query("summary", consent=bad)
        with self.assertRaises(Problem):
            self.query("summary", consent=True, revision=0)
        self.edit("review", claim=self.claim, reason="Private synthetic sentinel", review="reviewed")
        before = self.path.read_bytes()
        with patch.object(Ledger, "verify", side_effect=Problem("integrity_error")):
            with self.assertRaisesRegex(Problem, "integrity_error"):
                self.query("summary", consent=True)
        result = self.query("summary", consent=True, readonly=True, mode="exact")
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(result["summary"]["counts"]["conflict"]["reviewed"], 1)
        raw = canonical(result)
        for word in (b"sentinel", b"csv", b"docx", b"TechABJ", b"source_id", b"run_id", b"actor"):
            self.assertNotIn(word, raw)
        self.assertEqual(checker(raw, result["sha256"]), 5)
        with self.assertRaises(ValueError):
            checker(raw, "0"*64)
        for bad in (dict(actor="sentinel"), dict(claims=True), dict(claims=4)):
            altered = {**result["summary"], **bad}
            digest = sha(canonical(altered))
            with self.assertRaises(ValueError):
                checker(canonical(dict(summary=altered, sha256=digest)), digest)
        for bad in (raw+b"x", b'{"summary":null,'+raw[1:], b" "*4097):
            with self.assertRaises(ValueError):
                checker(bad, result["sha256"])

    def test_small_groups_hide_unique_combinations_and_metadata(self):
        import runpy
        from verid.service import review_summary
        check = runpy.run_path(str(Path(__file__).resolve().parents[1]/"tools/check-summary.py"))["check"]
        self.edit("review", claim=self.claim, reason="Synthetic reviewer test", review="reviewed")
        default = self.query("summary", consent=True)
        exact = self.query("summary", consent=True, mode="exact")
        self.assertEqual(exact["summary"]["counts"]["conflict"]["reviewed"], 1)
        self.assertEqual(default["summary"]["bands"], dict(match="0-4", conflict="0-4", unresolved="0-4"))
        self.assertIsNone(check(canonical(default), default["sha256"]))
        self.assertEqual(default, review_summary(dict(claims=[], requirements=[])))
        for mode in (None, "raw", True, []):
            with self.assertRaisesRegex(Problem, "invalid_summary_mode"):
                self.query("summary", consent=True, mode=mode)
        metadata = dict(path="/example/unique.png", author="Synthetic Sentinel", EXIF={"GPS": "0000"})
        self.state["files"][0].update(metadata)
        self.state["claims"][0].update(metadata)
        self.state["study"].update(metadata)
        self.assertEqual(default, review_summary(self.state))
        self.assertEqual(exact, review_summary(self.state, "exact"))
        for n, expected in [(0, "0-4"), (4, "0-4"), (5, "5-9"), (9, "5-9"), (10, "10-19"),
                            (19, "10-19"), (20, "20+"), (250, "20+")]:
            item = dict(status="unit_conflict", review="reviewed")
            result = review_summary(dict(claims=[item]*n, requirements=[]))
            self.assertEqual(result["summary"]["bands"]["unresolved"], expected)
            self.assertIsNone(check(canonical(result), result["sha256"]))
        bands = default["summary"]["bands"]
        for extra in (metadata, dict(total=5), dict(bands={**bands, "conflict": "1"}),
                      dict(bands={**bands, "open": "5-9"})):
            forged = {**default["summary"], **extra}
            digest = sha(canonical(forged))
            with self.assertRaises(ValueError):
                check(canonical(dict(summary=forged, sha256=digest)), digest)

    def test_summary_does_not_copy_png_metadata(self):
        import struct
        import zlib
        original = self.docs["figure.png"]
        def chunk(kind, body):
            return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
        marker = b"Author\x00Sentinel-8827 /example/unique.png"
        tagged = original[:33] + chunk(b"tEXt", marker) + original[33:]
        expected = {m: self.query("summary", consent=True, mode=m) for m in ("bands", "exact")}
        self.edit("import", files=[upload("annotated.png", tagged)])
        file_id = next(f["id"] for f in self.state["files"] if f["name"] == "annotated.png")
        self.assertEqual(self.query("raw", file=file_id), tagged)
        head = self.query("check")
        for m in expected:
            self.assertEqual(self.query("summary", consent=True, mode=m), expected[m])
        forbidden = original[:33] + chunk(b"eXIf", b"GPS-Sentinel-8827") + original[33:]
        with self.assertRaisesRegex(Problem, "document_rejected"):
            self.edit("import", files=[upload("unsupported.png", forbidden)])
        self.assertEqual(self.query("check"), head)
        self.assertEqual(self.query("raw", file=file_id), tagged)

    def test_demo_creation_is_atomic_and_never_executes(self):
        path = self.root/"blank-demo.db"
        initial = initialize(path, empty=True)
        with patch("verid.service.store_file", side_effect=Problem("demo_failed")):
            with self.assertRaisesRegex(Problem, "demo_failed"):
                perform(path, "create", dict(name="Synthetic", demo=True))
        empty = perform(path, "state", {})
        self.assertEqual((empty["study"]["id"], len(empty["studies"]), empty["files"]), (initial, 1, []))
        with patch("verid.analysis.run_analysis", side_effect=AssertionError):
            state = perform(path, "create", dict(name="Synthetic", demo=True))["state"]
        self.assertEqual((len(state["files"]), len(state["claims"]), state["runs"]), (5, 5, []))
        self.assertEqual(perform(path, "state", dict(study=initial))["files"], [])

    def test_sample_exact_scope_and_graph(self):
        self.assertEqual([c["status"] for c in self.first["claims"]], ["unverified"]*5)
        state = self.state
        assert_closed(self, state["graph"])
        self.assertEqual([c["observed_exact"] for c in state["claims"]], ["2", "12", "10", "12", "10"])
        self.assertEqual([c["status"] for c in state["claims"]],
                         ["conflict", "conflict", "match", "conflict", "match"])
        self.assertEqual(state["mirrors"][0]["status"], "match")
        self.assertEqual(state["requirements"][0]["status"], "missing")
        self.assertEqual(state["consistency"][0]["status"], "match")
        links = state["graph"]["links"]
        self.assertEqual(3, sum(e["rel"] == "contradicted_by" for e in links))
        self.assertEqual(5, sum(e["rel"] == "tested_against" for e in links))
        for rel in ("generated_by", "used", "ran_in", "executed", "derived_from"):
            self.assertEqual(1, sum(e["rel"] == rel for e in links))
        for name, raw in self.docs.items():
            self.assertEqual(self.query("raw", file=self.k[name]), raw)
        self.assertEqual(self.query("image", file=self.k["figure.png"]), self.docs["figure.png"])
        self.assertEqual(sha(self.query("chart", run=self.rid)), state["runs"][0]["objects"]["chart"])
        with self.assertRaisesRegex(Problem, "image_required"):
            self.query("image", file=self.csv)

    def test_explicit_authorization_and_readonly(self):
        head = self.query("check")
        for approval in ("true", False, 1, None):
            with self.assertRaisesRegex(Problem, "consent_required"):
                self.query("run", file=self.csv, approved=approval)
            with self.assertRaisesRegex(Problem, "consent_required"):
                self.query("export", consent=approval)
        for op in ("run", "create", "import", "claim", "review", "focus", "undo", "revise", "select"):
            with self.assertRaisesRegex(Problem, "read_only"):
                self.query(op, readonly=True, file=self.csv, approved=True)
        self.assertEqual(self.query("check"), head)
        self.assertEqual(self.query("export", readonly=True, consent=True), self.query("export", consent=True))

    def test_human_signature_does_not_silence_a_conflict(self):
        self.edit("review", claim=self.claim, reason="Checked transcription only", review="reviewed")
        c = self.state["claims"][0]
        self.assertEqual((c["status"], c["review"]), ("conflict", "reviewed"))
        self.edit("run", file=self.csv, approved=True)
        c = self.state["claims"][0]
        self.assertEqual((c["status"], c["review"]), ("conflict", "open"))
        self.assertFalse(c["notes"][0]["current"])
        self.assertNotEqual(c["run_id"], self.rid)
        self.assertEqual(sum(x["latest"] for x in self.state["runs"]), 1)

    def test_revision_chain_and_non_destructive_undo(self):
        self.edit("revise", claim=self.claim, value="2", reason="Recomputed")
        self.assertEqual(self.state["claims"][0]["status"], "match")
        self.assertEqual(self.state["consistency"][0]["status"], "conflict")
        self.edit("revise", claim=self.claim, value="200", unit="%", reason="Express as percentage")
        self.assertEqual(self.state["claims"][0]["status"], "match")
        for value in ("2", "3"):
            self.edit("undo", claim=self.claim, reason="Reverse one edit")
            self.assertEqual(self.state["claims"][0]["value"], value)
        self.assertEqual(self.state["claims"][0]["unit"], "1")
        self.assertEqual(len(self.state["claims"][0]["history"]), 5)
        self.assertEqual(self.query("raw", file=self.doc), self.docs["report.docx"])
        with self.assertRaisesRegex(Problem, "no_history"):
            self.query("undo", claim=self.claim, reason="No edit left")
        with self.assertRaisesRegex(Problem, "no_changes"):
            self.query("revise", claim=self.claim, value="3.000", reason="Same value")

    def test_units_unknown_incompatible_conversion_tolerance_and_count(self):
        self.edit("revise", claim=self.claim, value="2", unit="ms", reason="Different dimension")
        self.assertEqual(self.state["claims"][0]["status"], "unit_conflict")
        self.edit("revise", claim=self.claim, value="2", unit="unknown", reason="Unstated units")
        self.assertEqual(self.state["claims"][0]["status"], "unit_unknown")
        self.edit("revise", claim=self.claim, value="201", unit="%", tolerance="1", reason="Check limit")
        self.assertEqual(self.state["claims"][0]["status"], "match")
        with self.assertRaisesRegex(Problem, "confirm_tolerance"):
            self.query("revise", claim=self.claim, value="2", unit="1", reason="Missing new tolerance")
        self.edit("revise", claim=self.claim, value="2", unit="1", tolerance="0", reason="Replace limit")
        self.edit("undo", claim=self.claim, reason="Restore previous limit")
        c = self.state["claims"][0]
        self.assertEqual((c["tolerance"], c["unit"], c["observed_exact"]), ("1", "%", "200"))
        count = dict(dataset="observations.csv", title="Control sample size", metric="control_n",
                     source_id=self.csv, locator="A2:A7")
        self.edit("claim", value="6", **count)
        self.assertEqual(self.state["claims"][-1]["status"], "match")
        for n in ("-1", "1.5", True, 1e100):
            with self.assertRaisesRegex(Problem, "invalid_number"):
                self.query("claim", value=n, **count)

    def test_parser_failure_rolls_back_whole_batch(self):
        head = self.query("check")
        safe = upload("valid.csv", b"x,y\n1,2\n")
        for error, damaged in (
            ("license_required", {**safe, "name": "other.csv", "consent": False}),
            ("duplicate_name", {**safe, "name": "VALID.csv"}),
            ("document_rejected", upload("sheet.csv", b"x,y\n1,=1+1\n")),
            ("invalid_upload", {**safe, "name": "other.csv", "data": "**"}),
            ("invalid_name", upload("../x.csv", b"1,2\n")),
        ):
            with self.subTest(error=error):
                with self.assertRaisesRegex(Problem, error):
                    self.query("import", files=[safe, damaged])
                self.assertEqual(self.query("check"), head)
        row = self.edit("import", files=[safe])
        self.assertEqual((row["added"], row["duplicate"]), (1, 0))
        before = self.query("check")
        self.assertEqual(self.edit("import", files=[safe])["duplicate"], 1)
        self.assertEqual(before, self.query("check"))

    def test_public_metadata_and_networkless_previews(self):
        item = upload("public.csv", self.docs["observations.csv"], origin="public", license="CC-BY-4.0")
        for url in ("http://example.org/data", "https://example.org/?key=x", "https://test@example.org/data",
                    "file://example.org/private", "https://example.org/#comment"):
            with self.assertRaisesRegex(Problem, "license_required"):
                self.query("import", files=[dict(item, source=url)])
        with patch("socket.create_connection", side_effect=AssertionError):
            fid = self.edit("import", files=[dict(item, source="https://example.org/data")])["files"][0]
            self.assertEqual(self.query("preview", file=fid)["total"], 12)
            with self.assertRaisesRegex(Problem, "synthetic_only"):
                self.query("run", file=fid, approved=True)

    def test_source_and_dataset_replacements_invalidate_scope(self):
        self.edit("review", claim=self.claim, reason="Only for these files", review="reviewed")
        raw = self.docs["observations.csv"].replace(b"treatment,14,", b"treatment,20,")
        self.assertNotEqual(raw, self.docs["observations.csv"])
        newest = self.edit("import", files=[upload("observations.csv", raw)])["files"][0]
        self.assertTrue(all(c["status"] == "stale" for c in self.state["claims"]))
        self.assertEqual(self.state["mirrors"][0]["status"], "conflict")
        self.assertEqual(self.state["claims"][0]["review"], "open")
        self.assertEqual(self.query("compare", left=self.csv, right=newest)["changed"], 1)
        self.assertFalse(self.query("preview", file=self.csv)["file"]["active"])
        self.assertTrue(self.query("preview", file=newest)["file"]["active"])
        with self.assertRaisesRegex(Problem, "inactive_file"):
            self.query("run", file=self.csv, approved=True)
        self.edit("select", file=self.csv, reason="Revert logical input")
        self.assertEqual(self.state["claims"][0]["review"], "reviewed")
        self.assertTrue(self.query("preview", file=self.csv)["file"]["active"])
        self.edit("import", files=[upload("report.docx", self.docs["report.docx"], origin="public",
                                         license="CC0-1.0", source="https://example.org/alternate")])
        self.assertEqual(self.state["claims"][0]["status"], "source_changed")
        self.assertIsNone(self.state["claims"][0]["run_id"])
        self.assertEqual(self.state["claims"][1]["status"], "conflict")
        self.assertFalse(self.state["claims"][0]["notes"][-1]["current"])

    def test_code_drift_forces_reanalysis(self):
        with patch("verid.analysis.code_digest", return_value="1"*64):
            state = self.query("state")
        self.assertFalse(state["runs"][0]["latest"])
        self.assertTrue(all(c["status"] == "stale" for c in state["claims"]))
        self.assertNotIn("tested_against", {e["rel"] for e in state["graph"]["links"]})

    def test_concurrent_review_discards_output_and_prevents_stale_edits(self):
        old_revision = self.state["revision"]
        run = analysis.run_analysis

        def drift(table, *, approved):
            result = run(table, approved=approved)
            self.query("review", claim=self.claim, review="contested", reason="Overlap")
            return result

        with patch("verid.analysis.run_analysis", side_effect=drift):
            outcome = self.edit("run", file=self.csv, approved=True)
        self.assertEqual(outcome["code"], "revision_changed")
        self.assertEqual(len(self.state["runs"]), 1)
        self.assertEqual(self.state["failures"][-1]["discarded_output"],
                         self.state["runs"][0]["result"]["output_sha256"])
        self.assertEqual(self.state["claims"][0]["review"], "contested")
        for op in ("export", "review", "import", "run", "history"):
            with self.assertRaisesRegex(Problem, "revision_changed"):
                self.query(op, revision=old_revision, consent=True, approved=True)

    def test_historical_export_is_identical_before_and_after_later_changes(self):
        initial = self.query("export", consent=True)
        ignored = self.query("create", name="UNRELATED-STUDY")["outcome"]["created"]
        self.edit("revise", claim=self.claim, reason="AFTER-CUT", value="2")
        self.edit("review", claim=self.claim, reason="LATER-NOTE", review="reviewed")
        diff = self.query("history", at_revision=self.rid, readonly=True)
        self.assertEqual(diff["changes"], {"claim.revised": 1, "review.recorded": 1})
        self.assertEqual(diff["before"]["conflicts"], 3)
        self.assertEqual(diff["after"]["conflicts"], 2)
        self.assertEqual(diff["claims"][0]["before"]["status"], "conflict")
        self.assertEqual(diff["claims"][0]["after"]["status"], "match")
        self.assertEqual(len(diff["consistency"]), 1)
        cut = self.query("export", at_revision=self.rid, consent=True, readonly=True)
        self.assertEqual(initial, cut)
        self.assertEqual(verify_bundle(cut)["conflicts"], 3)
        self.assertNotIn(b"AFTER-CUT", cut)
        self.assertNotIn(b"LATER-NOTE", cut)
        full = self.query("export", consent=True)
        self.assertNotIn(b"UNRELATED-STUDY", full)
        self.assertIn(b"LATER-NOTE", full)
        self.assertEqual(verify_bundle(full)["conflicts"], 2)
        for rev in (0, -1, True, None, ignored, 2**75):
            for op in ("export", "history"):
                with self.assertRaisesRegex(Problem, "unknown_revision"):
                    self.query(op, at_revision=rev, consent=True)

    def test_prior_cut_contains_no_future_material(self):
        initial = self.query("export", consent=True, at_revision=self.sid)
        with zipfile.ZipFile(io.BytesIO(initial)) as archive:
            self.assertFalse(any(n.startswith("originals/") for n in archive.namelist()))
            state = json.loads(archive.read("evidence.json"))
            self.assertEqual((state["revision"], state["files"]), (self.sid, []))
        self.assertEqual(verify_bundle(initial)["numeric_runs"], 0)
        prior = self.query("history", at_revision=self.first["revision"])
        self.assertEqual(prior["run_ids"], [self.rid])
        self.assertEqual(prior["before"]["conflicts"], 0)
        self.assertEqual(len(prior["claims"]), 5)
        self.assertEqual(prior["after"]["graph_sha256"], sha(canonical(self.state["graph"])))

    def test_permissions_and_file_scope_of_a_second_study(self):
        other = self.query("create", name="Other")["state"]
        sid = other["study"]["id"]
        self.assertEqual(perform(self.path, "state", {})["study"]["id"], sid)
        self.query("focus")
        self.assertEqual(perform(self.path, "state", {})["study"]["id"], self.sid)
        for op in ("image", "preview", "raw", "compare", "chart"):
            with self.assertRaisesRegex(Problem, "no_file|no_run"):
                self.query(op, study=sid, file=self.doc, left=self.csv, right=self.doc, run=self.rid)
        for sid in (0, -1, True, 2**80):
            with self.assertRaisesRegex(Problem, "no_study"):
                self.query("state", study=sid)

    def test_failure_rows_and_recorded_code(self):
        raw = b"sample_id,group,value,batch\nA,control,1,Y\nA,treatment,4,Y\n"
        fid = self.edit("import", files=[upload("err.csv", raw)])["files"][0]
        answer = self.edit("run", file=fid, approved=True)
        self.assertEqual(answer, dict(failed=True, code="duplicate_id", row=3))
        self.assertEqual(self.state["failures"][-1]["file"], fid)
        self.assertIsNone(self.state["failures"][-1]["discarded_output"])
        self.assertEqual(len(self.state["runs"]), 1)
        self.assertEqual(verify_bundle(self.query("export", consent=True))["numeric_runs"], 1)

    def test_bounds_on_paged_preview_and_capacity_rollback(self):
        raw = b"id,val\n"+b"".join(f"R{i},{i}\n".encode() for i in range(121))
        fid = self.edit("import", files=[upload("long.csv", raw)])["files"][0]
        for offset, length in ((0, 60), (60, 60), (120, 1), (121, 0)):
            view = self.query("preview", file=fid, offset=offset)
            self.assertEqual(len(view["rows"]), length)
            if length:
                self.assertEqual(view["rows"][0], [f"R{offset}", str(offset)])
        for bad in (True, 122, -1, "3", 0.5):
            with self.assertRaisesRegex(Problem, "bad_offset"):
                self.query("preview", file=fid, offset=bad)
        before = self.query("check")
        with patch("verid.service.MAX_EXPORT", 256), patch("verid.bundle.MAX_EXPORT", 256):
            with self.assertRaisesRegex(Problem, "export_limit"):
                self.query("review", claim=self.claim, reason="Cannot save", review="reviewed")
        self.assertEqual(self.query("check"), before)

    def test_unexpected_worker_results_are_never_published(self):
        good = self.state["runs"][0]["result"]
        bad = dict(good, metrics=dict(good["metrics"], difference=777))
        with patch("verid.analysis.run_analysis", return_value=bad):
            out = self.edit("run", file=self.csv, approved=True)
        self.assertIn(out["code"], ("output_mismatch", "calculation_mismatch"))
        self.assertEqual(self.state["claims"][0]["observed_exact"], "2")
        self.assertEqual(len(self.state["runs"]), 1)
        with Ledger(self.path, readonly=True) as db:
            self.assertEqual(db.verify()["events"], self.state["revision"])
