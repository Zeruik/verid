"""Generate failure receipts solely from the local browser test's synthetic export."""
import contextlib
import errno
import io
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from verid.__main__ import main
from verid.ledger import sha

folder = Path(sys.argv[1]).resolve()
assert folder.parent == root / ".work" / "browser"
source = folder / "receipt-study.zip"
assert not source.is_symlink()
raw = source.read_bytes()
digest = sha(raw)
short = folder / "cut.zip"
short.write_bytes(raw[:-9])
runner = subprocess.run


def check(code, phase, target=source, expected=digest):
    out, err = io.StringIO(), io.StringIO()
    args = ["verify", str(target), "--receipt", "--expect-sha256", expected]
    if code == "cancelled":
        args.extend(["--attempt", str(folder / "cancelled.jsonl")])
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = main(args)
    assert rc == (130 if code == "cancelled" else 2)
    assert not out.getvalue() and target.name not in err.getvalue()
    result = json.loads(err.getvalue())
    assert result["status"] == code and result["steps"][-1]["phase"] == phase, result["status"]
    (folder / (code + ".json")).write_bytes(err.getvalue().encode())


def child(*args, **kwargs):
    program = "import time; time.sleep(2)" if slow else "raise SystemExit(19)"
    return runner([sys.executable, "-I", "-B", "-S", "-c", program], env=kwargs["env"],
                  timeout=0.01 if slow else 20, capture_output=True, creationflags=kwargs["creationflags"])


with patch("verid.analysis.run_analysis", side_effect=AssertionError) as analysis:
    check("archive_identity_mismatch", "identity", expected="0" * 64)
    check("bundle_invalid", "container", target=short, expected=sha(short.read_bytes()))
    with patch("pathlib.Path.lstat", side_effect=OSError(errno.EMFILE, "limit")):
        check("archive_resource_limit", "read")
    with patch("verid.formats.subprocess.run", side_effect=KeyboardInterrupt) as parser:
        check("cancelled", "parse")
        assert parser.call_count == 1
    for slow, status in ((True, "parser_timeout"), (False, "parser_unavailable")):
        with patch("verid.formats.subprocess.run", side_effect=child) as parser:
            check(status, "parse")
            assert parser.call_count == 1
    analysis.assert_not_called()
assert source.read_bytes() == raw
records = (folder / "cancelled.jsonl").read_bytes().splitlines(keepends=True)
assert json.loads(records[-1])["status"] == "cancelled"
(folder / "incomplete.jsonl").write_bytes(b"".join(records[:-1]) + records[-1][:7])
