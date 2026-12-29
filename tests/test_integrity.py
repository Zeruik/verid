"""Independent damage cases for full and incremental checks and offline archives."""
from __future__ import annotations

from copy import deepcopy
import io
import json
from pathlib import Path
import shutil
import struct
import unittest
from unittest.mock import patch
import zipfile

from verid.bundle import pack, verify_bundle
from verid.integrity import validate_history
from verid.ledger import Ledger, Problem, canonical, sha
from verid.review import project
from verid.service import initialize, perform

from .test_ledger import workspace
from .test_service import upload


class Integrity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = workspace()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.root = Path(cls.temp.name)
        cls.seed = cls.root / "history.db"
        sid = initialize(cls.seed)
        state = perform(cls.seed, "state", dict(study=sid))
        cli = {"study": sid}
        csv = next(f["id"] for f in state["files"] if f["kind"] == "csv")
        claim = state["claims"][0]["id"]
        for action, data in (("run", dict(file=csv, approved=True)),
                             ("revise", dict(claim=claim, value="2", reason="Synthetic correction")),
                             ("review", dict(claim=claim, reason="Check corrected number", review="reviewed")),
                             ("undo", dict(claim=claim, reason="Reverse correction"))):
            answer = perform(cls.seed, action, dict(**cli, revision=state["revision"], **data))
            state = answer["state"]
            if answer["outcome"].get("failed"):
                raise AssertionError(answer["outcome"])
        cls.state = state
        cls.head = perform(cls.seed, "check", {})
        cls.raw = perform(cls.seed, "export", dict(**cli, revision=state["revision"], consent=True))
        with zipfile.ZipFile(io.BytesIO(cls.raw)) as archive:
            cls.parts = {n: archive.read(n) for n in archive.namelist()}
        cls.events = json.loads(cls.parts["events.json"])

    def setUp(self):
        self.path = self.root / "local.db"
        shutil.copyfile(self.seed, self.path)

    def check(self):
        return perform(self.path, "check", dict(after=self.head["events"], head=self.head["head"]),
                       readonly=True)

    def test_changed_studies_and_referenced_bytes(self):
        self.assertEqual(self.check()["added"], 0)
        state = perform(self.path, "create", dict(name="New experiment"))["state"]
        perform(self.path, "import", dict(study=state["study"]["id"], revision=state["revision"],
                                          files=[upload("new.csv", b"x,y\na,2\n")]))
        perform(self.path, "review", dict(study=1, revision=self.state["revision"],
                                          claim=self.state["claims"][0]["id"], reason="Review", review="open"))
        delta = self.check()
        self.assertEqual(delta["mode"], "incremental")
        self.assertEqual(delta["touched_studies"], 2)
        self.assertEqual(delta["referenced_objects"], 4)
        self.assertEqual(delta["added"], 3)
        self.assertEqual(delta["head"], perform(self.path, "check", {})["head"])

    def test_anchor_validation_and_modified_tail(self):
        for after, head in ((0, self.head["head"]), (True, self.head["head"]), (1, None), (1, "x"*64)):
            with self.assertRaisesRegex(Problem, "bad_anchor"):
                perform(self.path, "check", dict(after=after, head=head))
        for number in (self.head["events"], self.head["events"]+1):
            with self.assertRaisesRegex(Problem, "anchor_mismatch"):
                perform(self.path, "check", dict(after=number, head="0"*64))
        added = perform(self.path, "create", dict(name="Temporary"))["outcome"]["created"]
        with Ledger(self.path) as db:
            db.db.execute("DROP TRIGGER immutable_event")
            db.db.execute("UPDATE events SET actor='changed' WHERE seq=?", (added,))
        with self.assertRaisesRegex(Problem, "event_corrupt"):
            self.check()

    def test_incremental_does_not_claim_to_rehash_unchanged_objects(self):
        with Ledger(self.path) as db:
            db.db.execute("DROP TRIGGER immutable_bytes")
            db.db.execute("UPDATE objects SET bytes=? WHERE sha=?",
                          (b"damaged", self.state["files"][0]["objects"]["original"]))
        self.assertEqual(self.check()["added"], 0)
        with self.assertRaisesRegex(Problem, "object_corrupt"):
            perform(self.path, "check", {})
        with self.assertRaisesRegex(Problem, "object_corrupt"):
            perform(self.path, "export", dict(study=1, revision=self.state["revision"], consent=True))

    def test_reserved_keys_ids_and_revision_semantics(self):
        tests = [
            ("study.created", "id", 42), ("study.created", "actor", "fixture"),
            ("claim.added", "metric", "other"), ("claim.added", "source_id", True),
            ("claim.added", "tolerance", "-0.1"), ("claim.revised", "previous", 1),
            ("claim.revised", "operation", "erase"), ("file.added", "version", 3),
            ("file.added", "origin", "unverified"), ("file.added", "name", "../name.csv"),
            ("run.completed", "file", "two"), ("run.completed", "raw_sha256", "3"*64),
            ("run.completed", "started", "not a timestamp"), ("review.recorded", "review", "accepted"),
            ("review.recorded", "scope", {"source": 5, "input": 2, "run": 10, "version": 15}),
        ]
        validate_history(self.events)
        for kind, key, value in tests:
            with self.subTest(kind=kind, key=key):
                events = deepcopy(self.events)
                next(e["body"] for e in events if e["kind"] == kind)[key] = value
                with self.assertRaisesRegex(Problem, "invalid_event"):
                    validate_history(events)
        events = deepcopy(self.events)
        events[-1]["body"]["value"] = "100"
        with self.assertRaisesRegex(Problem, "invalid_event"):
            validate_history(events)
        events[0]["body"]["id"] = "overridden"
        with self.assertRaisesRegex(Problem, "invalid_event"):
            project(events, self.state["recipe_sha256"])

    def test_unexpected_paths_container_bounds_entries_and_metadata(self):
        invalid = [b"", self.raw[:-1], self.raw+b"trailing", b"PK"+bytes(35)]
        for path in ("../extra", "A/../../x", "/absolute", "back\\slash", "a//b", ".env", "REPORT.html"):
            invalid.append(pack({**self.parts, path: b"untrusted"}))
        for index, value in ((-12, 3001), (-10, 1)):
            damaged = bytearray(self.raw)
            struct.pack_into("<H", damaged, index, value)
            invalid.append(bytes(damaged))
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as z:
            z.writestr("unexpected.json", b"{}")
        invalid.append(out.getvalue())
        with patch("verid.analysis.run_analysis", side_effect=AssertionError):
            for index, raw in enumerate(invalid):
                with self.subTest(index=index):
                    with self.assertRaises(Problem):
                        verify_bundle(raw, replay=True)

    def test_independent_material_checks_before_any_replay(self):
        for path, value in (
            ("report.html", b"unexpected report"),
            ("events.json", b"[]"),
            ("provenance.provn", b"document\nendDocument\n"),
            ("evidence.json", canonical(dict(self.state, revision=100))),
            ("ro-crate-metadata.json", b"{}"),
            (next(k for k in self.parts if k.startswith("runs/") and k.endswith("/means.svg")), b"<svg/>"),
            (next(k for k in self.parts if k.startswith("sources/")), b"unexpected source"),
        ):
            with self.subTest(path=path):
                manifest = json.loads(self.parts["manifest.json"])
                manifest["files"][path] = {"size": len(value), "sha256": sha(value)}
                changed = pack({**self.parts, path: value, "manifest.json": canonical(manifest)})
                with patch("verid.analysis.run_analysis", side_effect=AssertionError):
                    with self.assertRaises(Problem):
                        verify_bundle(changed, replay=True)

    def test_replay_consent_and_explicit_historical_skip(self):
        with patch("verid.analysis.run_analysis", side_effect=AssertionError):
            self.assertEqual(verify_bundle(self.raw, replay=1)["replayed"], 0)
            with patch("verid.analysis.code_digest", return_value="f"*64):
                with self.assertRaisesRegex(Problem, "code_mismatch"):
                    verify_bundle(self.raw, replay=True)
                data = verify_bundle(self.raw, replay=True, compatible=True)
                self.assertEqual(data["incompatible_ids"], [self.state["runs"][0]["id"]])
                self.assertEqual(data["replayed"], 0)
        self.assertEqual(verify_bundle(self.raw, replay=True)["replayed"], 1)

    def test_private_attempt_checkpoints(self):
        from verid.__main__ import execute, parser
        from verid import analysis
        source = self.root / "private-study.zip"
        source.write_bytes(self.raw)

        def invoke(name, digest=sha(self.raw)):
            args = ["verify", str(source), "--attempt", str(self.root/name), "--receipt", "--replay"]
            if digest is not None:
                args += ["--expect-sha256", digest]
            return execute(parser().parse_args(args))

        def rows(name):
            raw = (self.root/name).read_bytes()
            self.assertNotIn(source.name.encode(), raw)
            self.assertNotIn(str(self.root).encode(), raw)
            return list(map(json.loads, raw.splitlines()))

        with patch.object(analysis, "run_analysis", side_effect=AssertionError):
            with self.assertRaisesRegex(Problem, "attempt_digest_required"):
                invoke("no-anchor.jsonl", None)
            self.assertFalse((self.root/"no-anchor.jsonl").exists())
            with self.assertRaisesRegex(Problem, "attempt_path"):
                invoke(source.name)
            with self.assertRaisesRegex(Problem, "archive_identity_mismatch"):
                invoke("wrong.jsonl", "0"*64)
            original = (self.root/"wrong.jsonl").read_bytes()
            self.assertEqual(rows("wrong.jsonl")[-1]["observed"], sha(self.raw))
            with self.assertRaisesRegex(Problem, "attempt_exists"):
                invoke("wrong.jsonl")
            self.assertEqual((self.root/"wrong.jsonl").read_bytes(), original)
            with patch("verid.__main__.os.fsync", side_effect=OSError):
                with self.assertRaisesRegex(Problem, "attempt_write_failed"):
                    invoke("no-flush.jsonl")
        with patch.object(analysis, "run_analysis", side_effect=KeyboardInterrupt) as worker:
            with self.assertRaises(KeyboardInterrupt):
                invoke("stop.jsonl")
            worker.assert_called_once()
        stopped = rows("stop.jsonl")
        self.assertEqual(stopped[-1]["status"], "cancelled")
        self.assertEqual(stopped[-2]["phase"], "replay")
        result = invoke("new.jsonl")
        saved = rows("new.jsonl")
        self.assertEqual(saved[-1]["replayed"], result["replayed_ids"])
        self.assertEqual(saved[-1]["end"], len(result["receipt"]["steps"]))
        self.assertEqual(saved[-1]["status"], "ok")
        self.assertEqual(rows("stop.jsonl"), stopped)
        self.assertEqual(source.read_bytes(), self.raw)

    def test_attempt_storage_failure_is_not_a_replay_receipt(self):
        import contextlib
        from verid.__main__ import main
        target = self.root / "storage.jsonl"
        source = self.root / "storage.zip"
        source.write_bytes(self.raw)
        err = io.StringIO()
        with patch("verid.__main__.os.fsync", side_effect=OSError), contextlib.redirect_stderr(err), \
                patch("verid.__main__.verify_bundle") as verify:
            rc = main(["verify", str(source), "--attempt", str(target), "--receipt",
                       "--expect-sha256", sha(self.raw), "--replay"])
        self.assertEqual(rc, 2)
        verify.assert_not_called()
        self.assertEqual(err.getvalue().strip(), "Verid · attempt_write_failed")
        self.assertNotIn(b'"end":', target.read_bytes())

    def test_final_sync_failure_never_commits_success(self):
        import contextlib
        from verid.__main__ import Attempt, main
        target = self.root / "terminal.jsonl"
        source = self.root / "terminal.zip"
        source.write_bytes(self.raw)
        original = Attempt.complete

        def fail_final(attempt, *args, **kwargs):
            with patch("verid.__main__.os.fsync", side_effect=OSError):
                return original(attempt, *args, **kwargs)

        out, err = io.StringIO(), io.StringIO()
        with patch.object(Attempt, "complete", fail_final), contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(err):
            rc = main(["verify", str(source), "--attempt", str(target), "--receipt",
                       "--expect-sha256", sha(self.raw), "--replay"])
        self.assertEqual(rc, 2)
        self.assertEqual(out.getvalue(), "")
        self.assertIn("attempt_write_failed", err.getvalue())
        complete, pending = target.read_bytes().rsplit(b"\n", 1)
        with self.assertRaises(json.JSONDecodeError):
            json.loads(pending)
        self.assertNotIn(b'"end":', complete)
        self.assertEqual(json.loads(complete.splitlines()[-1])["phase"], "replay")

    def test_attempt_survives_abrupt_exit_before_worker(self):
        import subprocess
        import sys
        source = self.root / "interrupt.zip"
        source.write_bytes(self.raw)
        log = self.root / "abrupt.jsonl"
        script = """
import os, sys
sys.path.insert(0, os.getcwd())
from verid import analysis
from verid.__main__ import main
def controlled_stop(*args, **kwargs):
    os._exit(91)
analysis.run_analysis = controlled_stop
raise SystemExit(main())
"""
        out = subprocess.run([sys.executable, "-I", "-B", "-c", script, "verify", str(source),
                              "--attempt", str(log), "--expect-sha256", sha(self.raw), "--replay"],
                             cwd=Path(__file__).resolve().parents[1], capture_output=True, timeout=90)
        self.assertEqual(out.returncode, 91)
        self.assertEqual(out.stdout + out.stderr, b"")
        lines = list(map(json.loads, log.read_bytes().splitlines()))
        self.assertEqual(lines[-1]["phase"], "replay")
        self.assertEqual(lines[-1]["item"], self.state["runs"][0]["id"])
        self.assertFalse(any("end" in row for row in lines))
        self.assertEqual(source.read_bytes(), self.raw)

    def test_real_process_failure_receipts(self):
        import subprocess
        import sys
        from verid.bundle import Receipt
        from verid import formats
        runner = subprocess.run
        with patch("verid.analysis.run_analysis", side_effect=AssertionError):
            for fault, expected in (("timeout", "parser_timeout"), ("exit", "parser_unavailable"),
                                    ("spawn", "parser_start_failed")):
                def worker(*args, **kwargs):
                    if fault == "spawn":
                        raise PermissionError("private input")
                    program = "import time; time.sleep(2)" if fault == "timeout" else "raise SystemExit(19)"
                    return runner([sys.executable, "-I", "-B", "-S", "-c", program],
                                  capture_output=True, env=kwargs["env"], timeout=0.01 if fault == "timeout" else 30)
                trace = Receipt()
                with patch.object(formats.subprocess, "run", side_effect=worker) as process:
                    with self.assertRaisesRegex(Problem, expected):
                        verify_bundle(self.raw, replay=True, receipt=trace)
                    self.assertEqual(process.call_count, 1)
                self.assertEqual(trace.summary()["status"], expected)
                self.assertEqual(trace.summary()["steps"][-1]["phase"], "parse")
                self.assertEqual(trace.steps[-1]["id"], 2)

    def test_cli_diagnostic_scope_and_identity(self):
        import contextlib
        from verid.__main__ import main
        archive = self.root / "not-to-disclose.zip"
        archive.write_bytes(self.raw)
        def invoke(target, digest):
            err, out = io.StringIO(), io.StringIO()
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(out):
                status = main(["verify", str(target), "--receipt", "--expect-sha256", digest, "--replay"])
            self.assertNotIn(str(self.root), out.getvalue()+err.getvalue())
            self.assertNotIn(archive.name, out.getvalue()+err.getvalue())
            self.assertFalse(out.getvalue() and err.getvalue())
            return status, json.loads(err.getvalue() or out.getvalue())
        with patch("verid.formats.parse_document", side_effect=AssertionError):
            with patch("verid.analysis.run_analysis", side_effect=AssertionError):
                rc, fail = invoke(self.root/"absent.zip", sha(self.raw))
                self.assertEqual((rc, fail["status"]), (2, "archive_missing"))
                self.assertEqual(fail["steps"][-1]["phase"], "read")
                rc, fail = invoke(archive, "a"*64)
                self.assertEqual((rc, fail["status"]), (2, "archive_identity_mismatch"))
                self.assertEqual(fail["steps"][-1]["phase"], "identity")
                with patch("pathlib.Path.open", side_effect=PermissionError("not-to-disclose.zip")):
                    self.assertEqual(invoke(archive, sha(self.raw))[1]["status"], "archive_access_denied")
                with patch("pathlib.Path.open", side_effect=OSError("private storage failure")):
                    self.assertEqual(invoke(archive, sha(self.raw))[1]["status"], "archive_read_failed")
                replacement = self.root / "replacement.zip"
                replacement.write_bytes(self.raw)
                # Swap the path between its first metadata check and opening.
                original_open = type(archive).open
                def swap(path, *args, **kwargs):
                    replacement.replace(path)
                    return original_open(path, *args, **kwargs)
                with patch.object(type(archive), "open", swap):
                    self.assertEqual(invoke(archive, sha(self.raw))[1]["status"], "archive_changed")
        rc, result = invoke(archive, sha(self.raw).upper())
        self.assertEqual(rc, 0)
        steps = result["receipt"]["steps"]
        self.assertTrue(all(s["status"] == "ok" and s["ms"] >= 0 for s in steps))
        self.assertEqual([s["phase"] for s in steps[-5:]],
                         ["numeric", "chart", "render", "compatibility", "replay"])
        self.assertEqual(result["replayed_ids"], [steps[-1]["id"]])
        self.assertEqual(archive.read_bytes(), self.raw)

    def test_replay_diagnostics_never_imply_a_completed_run(self):
        import subprocess
        import sys
        from verid.analysis import AnalysisError
        from verid.bundle import Receipt
        from verid import analysis
        worker = analysis.run_analysis
        runner = subprocess.run
        # Skip only repeated parser startup in this fault test, using previews
        # verified in the real CLI case. The production path has no fault options.
        previews = {f["name"]: json.loads(self.parts[f"previews/{f['id']}.json"])
                    for f in self.state["files"]}
        def parse(name, raw):
            return previews[name]
        with patch("verid.formats.parse_document", side_effect=parse):
            for fault, expected in (("timeout", "replay_timeout"), ("exit", "replay_worker_failed"),
                                    ("guard", "replay_isolation_unavailable"), ("spawn", "replay_start_failed")):
                def invoke(table, approved):
                    if fault == "guard":
                        raise AnalysisError("isolation_unavailable")
                    def probe(*args, **kwargs):
                        if fault == "spawn":
                            raise OSError("sensitive location")
                        program = "import time; time.sleep(2)" if fault == "timeout" else "raise SystemExit(19)"
                        return runner([sys.executable, "-I", "-B", "-S", "-c", program],
                                      capture_output=True, env=kwargs["env"],
                                      timeout=0.01 if fault == "timeout" else 30)
                    with patch.object(subprocess, "run", side_effect=probe):
                        return worker(table, approved=approved)
                trace = Receipt()
                with patch.object(analysis, "run_analysis", side_effect=invoke) as engine:
                    with self.assertRaisesRegex(Problem, expected):
                        verify_bundle(self.raw, replay=True, receipt=trace)
                    self.assertEqual(engine.call_count, 1)
                self.assertEqual(trace.summary()["status"], expected)
                last = trace.summary()["steps"][-1]
                self.assertEqual((last["phase"], last["id"]), ("replay", self.state["runs"][0]["id"]))
            with patch("verid.analysis.run_analysis", side_effect=AssertionError):
                with patch("verid.bundle.html_report", return_value=b"changed"):
                    trace = Receipt()
                    with self.assertRaisesRegex(Problem, "report_mismatch"):
                        verify_bundle(self.raw, replay=True, receipt=trace)
                    self.assertEqual(trace.steps[-1]["phase"], "render")

    def test_previous_patch_rebuild(self):
        from verid import __version__
        from verid.bundle import _payload
        series, patch_number = __version__.rsplit(".", 1)
        previous = f"{series}.{int(patch_number)-1}"
        objects = {sha(value): value for value in self.parts.values()}
        state = json.loads(self.parts["evidence.json"])
        prior = _payload(state, self.events, objects.__getitem__, producer=previous)
        self.assertTrue(verify_bundle(pack(prior))["report_rebuilt"])

    def test_017_archive_survives_reader_upgrade_without_accepting_unknown_formats(self):
        from verid.bundle import _payload
        objects = {sha(value): value for value in self.parts.values()}
        state = json.loads(self.parts["evidence.json"])
        parts = _payload(state, self.events, objects.__getitem__, producer="0.1.17")
        archive = pack(parts)
        with patch("verid.bundle.__version__", "0.1.18"):
            self.assertTrue(verify_bundle(archive)["report_rebuilt"])
            manifest = json.loads(parts["manifest.json"])
            for change in ({"format": "verid-evidence/99"}, {"version": "9.9.9"}):
                with self.subTest(change=change), self.assertRaisesRegex(Problem, "bundle_version"):
                    verify_bundle(pack({**parts, "manifest.json": canonical(manifest | change)}))

    def test_014_study_survives_reader_upgrade(self):
        from verid.bundle import _payload
        objects = {sha(value): value for value in self.parts.values()}
        state = json.loads(self.parts["evidence.json"])
        archive = pack(_payload(state, self.events, objects.__getitem__, producer="0.1.14"))
        # Exercise the explicit compatibility list even before the project version changes.
        with patch("verid.bundle.__version__", "0.1.15"):
            self.assertTrue(verify_bundle(archive)["report_rebuilt"])

    def test_archived_producer_is_bounded_and_rebuilt(self):
        from verid.bundle import _payload, Receipt
        objects = {sha(value): value for value in self.parts.values()}
        state = json.loads(self.parts["evidence.json"])
        old = _payload(state, self.events, objects.__getitem__, producer="0.1.0")
        with patch("verid.bundle.__version__", "0.1.1"), patch("verid.analysis.run_analysis", side_effect=AssertionError):
            self.assertTrue(verify_bundle(pack(old))["report_rebuilt"])
            manifest = json.loads(old["manifest.json"])
            for version, expected in (("0.1.1", "report_mismatch"), ("9.9.9", "bundle_version")):
                manifest["version"] = version
                modified = pack({**old, "manifest.json": canonical(manifest)})
                trace = Receipt()
                with self.assertRaisesRegex(Problem, expected):
                    verify_bundle(modified, receipt=trace)
                self.assertEqual(trace.summary()["status"], expected)
