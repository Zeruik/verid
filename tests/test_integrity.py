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
