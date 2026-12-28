"""Performance changes must preserve content hashes and fail closed on damage."""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from verid.ledger import Ledger, Problem, canonical, sha
from verid.previews import PreviewCache
from verid.service import initialize, perform

from .test_ledger import workspace
from .test_service import upload


class PreviewTests(unittest.TestCase):
    def setUp(self):
        temp = workspace()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / "workspace" / "verid.sqlite3"
        self.study = initialize(self.path, empty=True)
        raw = b"id,x\n"+b"".join(f"{i},{i+1}\n".encode() for i in range(156))
        response = perform(self.path, "import", dict(study=1, revision=1, files=[upload("preview.csv", raw)]))
        self.file = response["state"]["files"][0]
        self.cache = PreviewCache()

    def query(self, offset=0, *, cache=True):
        return perform(self.path, "preview", dict(study=self.study, file=self.file["id"], offset=offset),
                       readonly=True, preview_cache=self.cache if cache else None)

    def test_returned_mutations_never_pollute_later_reads(self):
        original = self.query(cache=False)
        result = self.query()
        self.assertEqual(result, original)
        result["rows"][0][0] = "tampered"
        result["header"][0] = "changed"
        result["metadata"].clear()
        result["warnings"].append("extra")
        self.assertEqual(self.query(), original)
        self.assertEqual(self.query(120), self.query(120, cache=False))
        self.assertEqual(len(self.cache._items), 1)

    def test_cache_cannot_hide_damage(self):
        self.query()
        with Ledger(self.path) as db:
            db.db.execute("DROP TRIGGER immutable_bytes")
            db.db.execute("UPDATE objects SET bytes=? WHERE sha=?", (b'{}', self.file["objects"]["preview"]))
        with self.assertRaisesRegex(Problem, "object_corrupt"):
            self.query()

    def test_lru_limits_and_clear(self):
        for i in range(9):
            raw = canonical({"table": [[str(i)]]})
            self.cache.get(sha(raw), raw)
        self.assertEqual(len(self.cache._items), 4)
        self.cache.clear()
        self.assertEqual(self.cache._bytes, 0)
        for key in ("MAX_ITEMS", "MAX_BYTES", "MAX_CELLS"):
            self.cache.clear()
            with patch("verid.previews."+key, 1):
                for i in range(5):
                    raw = canonical({"table": [[str(i), str(i)]]})
                    self.cache.get(sha(raw), raw)
                self.assertLessEqual(len(self.cache._items), 1)
                if key != "MAX_ITEMS":
                    self.assertEqual(len(self.cache._items), 0)

    def test_simultaneous_paging_reads(self):
        offsets = [0, 60, 120, 19, 83]*2
        with ThreadPoolExecutor(max_workers=2) as pool:
            reads = list(pool.map(self.query, offsets))
        for offset, response in zip(offsets, reads):
            self.assertEqual(response["rows"][0], [str(offset), str(offset+1)])
        self.assertEqual(len(self.cache._items), 1)

    def test_reject_hardlinked_database_or_sidecar(self):
        target = self.root / "local-copy"
        try:
            os.link(self.path, target)
        except OSError:
            self.skipTest("Temporary filesystem lacks hard links")
        try:
            with self.assertRaisesRegex(Problem, "unsafe_database"):
                self.query()
        finally:
            target.unlink()
        sentinel = self.root / "unrelated"
        sentinel.write_bytes(b"synthetic only")
        sidecar = self.path.with_name(self.path.name+"-wal")
        os.link(sentinel, sidecar)
        with self.assertRaisesRegex(Problem, "unsafe_database"):
            self.query()
        self.assertEqual(sentinel.read_bytes(), b"synthetic only")

    def test_orphan_sidecars_prevent_new_database_or_backup(self):
        for suffix in ("-journal", "-shm", "-wal"):
            target = self.root / ("snapshot"+suffix+".db")
            leftover = Path(str(target)+suffix)
            leftover.write_bytes(b"untouched")
            with Ledger(self.path, readonly=True) as db:
                with self.assertRaisesRegex(Problem, "unsafe_database"):
                    db.backup(target)
            with self.assertRaisesRegex(Problem, "unsafe_database"):
                initialize(target, empty=True)
            self.assertFalse(target.exists())
            self.assertEqual(leftover.read_bytes(), b"untouched")

    def test_local_symbolic_links_are_not_followed(self):
        alias = self.root / "alias"
        try:
            alias.symlink_to(self.path.parent, target_is_directory=True)
        except OSError:
            self.skipTest("Standard account cannot create links here")
        with self.assertRaisesRegex(Problem, "unsafe_database"):
            initialize(alias / "other.db", empty=True)
        self.assertFalse((self.path.parent / "other.db").exists())
