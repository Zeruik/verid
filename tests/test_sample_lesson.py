"""Exercise the real lesson entry point with invented data, never a mocked isatty."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class LessonStops(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="色砖 lesson ")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def stopped(self, **stdin):
        script = Path(__file__).resolve().parents[1] / "tools" / "sample-lesson.py"
        before = set(self.root.iterdir())
        p = subprocess.run([sys.executable, "-IBS", "-X", "utf8", str(script)],
                           cwd=self.root, capture_output=True, timeout=60, **stdin)
        self.assertEqual(p.returncode, 1, p.stderr)
        self.assertIn(b"Stopped.", p.stderr)
        created = set(self.root.iterdir()) - before
        self.assertEqual(len(created), 1)
        folder = created.pop()
        self.assertEqual(folder.name, p.stdout.decode().splitlines()[0])
        return folder, p.stdout

    def test_pipe_cannot_confirm(self):
        folder, output = self.stopped(input=b"READ\nKEEP\nPLOT\nCHECK\n")
        self.assertNotIn(b"Type READ", output)
        self.assertEqual(list(folder.iterdir()), [])

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux PTY input only")
    def test_cancel_before_chart_receipt(self):
        import pty
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        os.write(master, b"READ\nKEEP\nPLOT\n\n")
        folder, output = self.stopped(stdin=slave)
        self.assertIn(b"Type CHECK", output)
        self.assertEqual({f.name for f in folder.glob("*.run.json")},
                         {"preview.run.json", "sample.run.json", "cells.run.json"})
        sample = json.loads((folder / "sample.json").read_bytes())
        cells = json.loads((folder / "cells.json").read_bytes())
        self.assertTrue(sample["receipt"])
        self.assertEqual(cells["report"]["sample"], sample["receipt"])
        self.assertIsNone(cells["receipt"])
        self.assertEqual((folder / "table.csv").read_bytes(), cells["table_csv"].encode())
        self.assertEqual((folder / "chart.svg").read_bytes(), cells["chart_svg"].encode())
        self.assertFalse((folder / "proof.json").exists())
        self.assertFalse((folder / "lesson.zip").exists())

        def snapshot():
            return {p: p.read_bytes() for p in folder.rglob("*") if p.is_file()}

        retained = snapshot()
        retry, _ = self.stopped(input=b"")
        self.assertEqual(list(retry.iterdir()), [])
        self.assertEqual(snapshot(), retained)
