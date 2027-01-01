"""Synthetic, offline, source-tree CLI contract."""
from argparse import Namespace
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from verid import source_audit
from verid.__main__ import read_regular
from verid.ledger import canonical, sha


def fixture(root):
    first, revision, notes, archive = (root/k for k in ("a", "b", "notes", "archive"))
    for d in (first, revision, notes, archive):
        d.mkdir()

    def save(p, v):
        data = v if type(v) is bytes else canonical(v)
        p.write_bytes(data)
        return sha(data)

    meta = dict(resource="dataset", id="demo-pots", version="one", source="example")
    pins = {name: save(notes/(name+".json"), dict(meta, **body)) for name, body in (
        ("terms", dict(kind="terms", scope="all", statement="permits")),
        ("kept", dict(kind="filtered_samples", value=6)))}
    pins["scans"] = save(notes/"scans.json", dict(meta, kind="raw_records", value=7))
    claim = dict(target="filtered_samples", value=6)
    a = Namespace(first=first, revised=revision, folder=notes, archive=archive, approve=True,
                  approve_tables=True, link=root/"link", record=root/"index", mapping=root/"map",
                  rule=root/"rule", raw_csv=root/"raw.csv", included_csv=root/"kept.csv",
                  claim_at=(1, 4), preview=True, expect_preview=None, against=None, expect_receipt=None)
    a.pin = save(a.record, dict(format="verid-source-audit/1", dataset="demo-pots", version="one",
                                scope="public", notes=pins, claim=dict(claim, cite="kept")))
    packet = source_audit.run(a, read_regular)

    def item(d, name, role, data):
        return dict(name=name, role=role, source="example", scope="owner-private", sha256=save(d/name, data))

    schema = "verid-submission/1"
    original = dict(text=item(first, "file.md", "manuscript", b"pending"))
    old = save(archive/"initial.json", dict(format=schema, stage="initial", initial=None, items=original))
    record = dict(format="verid-comments/1", comments={"Q1": "Which denominator?"})
    items = dict(text=item(revision, "file.md", "manuscript", "纳入：6。".encode()),
                 audit=item(revision, "proof.json", "reproduction", packet),
                 query=item(revision, "review.json", "review", record))
    new = save(archive/"revision.json", dict(format=schema, stage="revision", initial=old, items=items))
    map_pin = save(a.mapping, dict(initial=old, revision=new, review="query",
                                   links={"Q1": dict(stated=True, items=["text","audit"])}))
    a.link_pin = save(a.link, dict(format="verid-source-review/1", initial=old, revision=new,
                                   mapping=map_pin, comment="Q1", source_item="audit", claim=claim))
    save(a.rule, dict(format="verid-inclusion-rule/1", link=a.link_pin, index=a.pin,
                      version="cut-K", key="id", field="choice", include="yes", exclude="no"))
    rows=[f'K{i},yes,{place},{finish}' for i,(place,finish) in enumerate(zip(['Left']*3+['Right']*3,['Gloss','Matt','Matt','Gloss','Gloss','Matt']),1)]+['K7,no,Right,Matt']
    for name,seq in [('raw',rows),('kept',rows[5::-1])]:
        (root/(name+'.csv')).write_text('id,choice,rack,finish\n'+'\n'.join(seq)+'\n', encoding='utf-8')

    return a


class SampleCLI(unittest.TestCase):
    def test_pinned_chart(self):
        launcher = Path(__file__).resolve().parents[1] / "launch.py"
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            a = fixture(root)

            def run(args, status=0):
                proc = subprocess.run([sys.executable, "-IBS", "-X", "utf8", str(launcher),
                                       "sample-review", *args], cwd=root, capture_output=True, timeout=30)
                self.assertEqual(proc.returncode, status, proc.stderr)
                return json.loads(proc.stdout)

            def save(name, data):
                (root / name).write_bytes(data.encode("utf-8"))

            args = ["--archive", "archive", "--first", "a", "--revised", "b", "--mapping", "map",
                    "--link", "link", "--link-pin", a.link_pin, "--record", "index", "--folder", "notes",
                    "--pin", a.pin, "--raw-csv", "raw.csv", "--included-csv", "kept.csv", "--rule", "rule",
                    "--claim-at", "1", "4", "--approve", "--approve-tables"]
            preview = run(args + ["--preview"])
            sample = run(args + ["--expect-preview", preview["preview_sha256"]])
            save("sample.json", json.dumps(sample))
            first = args + ["--against", "sample.json", "--expect-receipt", sample["receipt"],
                            "--approve-plot", "--plot-group", "rack", "--plot-level", "Left", "--plot-level", "Right"]
            both = first + ["--plot-by", "finish", "--by-level", "Gloss", "--by-level", "Matt"]
            view = run(both + ["--plot-preview"])
            self.assertIsNone(view["receipt"])
            self.assertEqual([g["count"] for g in view["report"]["groups"]], [1, 2, 2, 1])
            save("table.csv", view["table_csv"])
            save("chart.svg", view["chart_svg"])
            pair = ["--plot-table", "table.csv", "--plot-svg", "chart.svg"]
            proof = run(both + pair)
            save("proof.json", json.dumps(proof))
            check = pair + ["--plot-proof", "proof.json", "--expect-plot", proof["receipt"]]
            self.assertEqual(run(both + check)["receipt"], proof["receipt"])
            bad = run(first + check, 2)
            self.assertEqual(bad["blockers"], ["plot_granularity_mismatch"])
            self.assertIsNone(bad["receipt"])
