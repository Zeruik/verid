"""Storage invariants and recovery. All private state stays in a disposable child folder."""
from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from verid.ledger import Ledger, Problem, sha
from verid.service import initialize, perform


def workspace():
    root = Path(".work/tests").resolve()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    return tempfile.TemporaryDirectory(prefix="study space ", dir=root)


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.temp = workspace()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.path = self.root / "复核 01" / "data.sqlite3"
        self.study = initialize(self.path, empty=True)

    def test_records_are_insert_only_and_content_addressed(self):
        with Ledger(self.path) as db, db.transaction(write=True):
            key = db.put(b"hello")
            self.assertEqual(key, sha(b"hello"))
            self.assertEqual(db.put(b"hello"), key)
            self.assertEqual(db.verify()["objects"], 1)
            for sql in ("DELETE FROM events", "UPDATE events SET kind='changed'",
                        "DELETE FROM objects", "UPDATE objects SET bytes=x'00'"):
                with self.assertRaisesRegex(sqlite3.IntegrityError, "immutable"):
                    db.db.execute(sql)

    def test_atomic_transaction(self):
        with Ledger(self.path) as db:
            before = db.verify()
            with self.assertRaisesRegex(RuntimeError, "interrupted"):
                with db.transaction(write=True):
                    db.add(self.study, "file.added", {"objects": {"sample": db.put(b"example")}})
                    raise RuntimeError("interrupted")
            self.assertEqual(db.verify(), before)
            with self.assertRaisesRegex(Problem, "transaction"):
                db.put(b"bad")

    def test_snapshot_and_restore_to_new_file_only(self):
        snapshot = self.root / "snapshot.sqlite3"
        restored = self.root / "restored" / "db.sqlite3"
        with Ledger(self.path, readonly=True) as db:
            self.assertEqual(db.verify(), db.backup(snapshot))
            with self.assertRaisesRegex(Problem, "destination_exists"):
                db.backup(snapshot)
            with self.assertRaisesRegex(Problem, "read_only"):
                with db.transaction(write=True):
                    pass
        with Ledger(snapshot, readonly=True) as db:
            self.assertEqual(db.verify(), db.backup(restored))
        self.assertEqual(perform(self.path, "state", {}), perform(restored, "state", {}))

    def test_detect_event_damage(self):
        with Ledger(self.path) as db:
            db.db.execute("DROP TRIGGER immutable_event")
            db.db.execute("UPDATE events SET actor='tampered'")
            with self.assertRaisesRegex(Problem, "event_corrupt"):
                db.verify()

    def test_detect_missing_or_corrupt_bytes(self):
        with Ledger(self.path) as db:
            with db.transaction(write=True):
                db.add(self.study, "file.added", {"objects": {"original": db.put(b"source")}})
            db.db.execute("DROP TRIGGER immutable_bytes")
            db.db.execute("UPDATE objects SET bytes=x'00'")
            with self.assertRaisesRegex(Problem, "object_corrupt"):
                db.verify()
            db.db.execute("DROP TRIGGER retain_bytes")
            db.db.execute("DELETE FROM objects")
            with self.assertRaisesRegex(Problem, "missing_object"):
                db.verify()

    def test_unknown_schema_never_reinitialized(self):
        with Ledger(self.path) as db:
            db.db.execute("PRAGMA user_version=110")
        before = self.path.read_bytes()
        with self.assertRaisesRegex(Problem, "unsupported_schema"):
            initialize(self.path, empty=True)
        self.assertEqual(self.path.read_bytes(), before)

    def test_missing_readonly_and_labels(self):
        with self.assertRaisesRegex(Problem, "database_missing"):
            initialize(self.root / "missing" / "absent.sqlite3", readonly=True)
        for text in ("", "\0", "\u202eexe", "abc\nxyz", "x" * 71, 18, True):
            with self.subTest(text=repr(text)):
                with self.assertRaisesRegex(Problem, "invalid_text"):
                    perform(self.path, "create", {"name": text})
        self.assertEqual(perform(self.path, "check", {})["events"], 1)

    def test_separate_study_events(self):
        new = perform(self.path, "create", {"name": "Independent review"})["state"]
        first = perform(self.path, "state", {"study": self.study})
        self.assertEqual(first["revision"], 1)
        self.assertEqual(new["revision"], 2)
        self.assertEqual(len(new["audit"]), 1)
        self.assertNotEqual(new["study"]["id"], first["study"]["id"])
        with self.assertRaisesRegex(Problem, "no_study"):
            perform(self.path, "state", {"study": True})
        with self.assertRaisesRegex(Problem, "read_only"):
            perform(self.path, "create", {"name": "More"}, readonly=True)

    def test_collision_checks_are_per_study(self):
        with Ledger(self.path) as db:
            with db.transaction(write=True):
                db.check_revision(self.study, 1)
                with self.assertRaisesRegex(Problem, "revision_changed"):
                    db.check_revision(self.study, 0)
                with self.assertRaisesRegex(Problem, "revision_changed"):
                    db.check_revision(self.study, True)
                with self.assertRaisesRegex(Problem, "no_study"):
                    db.check_revision(-4, 0)
