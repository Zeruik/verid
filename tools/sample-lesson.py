"""Offline, invented tiles only. Run from the Verid 0.1.18 source tree."""
from argparse import Namespace
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from verid import source_audit
from verid.__main__ import read_regular
from verid.ledger import canonical, sha


def confirm(word, prompt):
    print(prompt)
    try:
        answer = input(f"输入 / Type {word} > ") if sys.stdin.isatty() else ""
    except (EOFError, KeyboardInterrupt):
        answer = ""
    if answer != word:
        raise SystemExit("已停止，保留已有文件。 / Stopped. Earlier files retained.")


def main():
    out = Path(tempfile.mkdtemp(prefix="tiles-", dir="."))
    print(out.name, flush=True)
    files = {}

    def save(name, value):
        data = value if isinstance(value, bytes) else canonical(value)
        path = out / name
        path.parent.mkdir(exist_ok=True)
        with path.open("xb") as f:
            f.write(data)
        files[name] = data
        return sha(data)

    raw = b"id,keep,tray,ink\nT1,Y,A,Blue\nT2,N,B,Red\nT3,Y,B,Blue\nT4,Y,A,Red\nT5,Y,A,Blue\n"
    print(raw.decode())
    confirm("READ", "仅核对虚构表和注记？ / Check only these invented tiles and notes?")
    save("raw.csv", raw)
    save("kept.csv", b"id,keep,tray,ink\nT1,Y,A,Blue\nT3,Y,B,Blue\nT4,Y,A,Red\nT5,Y,A,Blue\n")
    notes = {}
    for key, body in dict(terms=dict(kind="terms", scope="reviewer-only", statement="permits"),
                          raw=dict(kind="raw_records", value=5),
                          kept=dict(kind="filtered_samples", value=4)).items():
        notes[key] = save(f"notes/{key}.json", dict(resource="dataset", id="tiles", version="one",
                                                    source="invented", **body))
    claim = dict(target="filtered_samples", value=4)
    pin = save("index.json", dict(format="verid-source-audit/1", dataset="tiles", version="one",
                                  scope="reviewer-only", notes=notes, claim=dict(claim, cite="kept")))
    audit = source_audit.run(Namespace(record=out/"index.json", folder=out/"notes", pin=pin,
                                       expect_receipt=None), read_regular)

    def item(folder, name, role, content):
        return dict(name=name, role=role, source="invented", scope="owner-private",
                    sha256=save(folder+"/"+name, content))

    schema = "verid-submission/1"
    initial = save("archive/initial.json", dict(format=schema, stage="initial", initial=None,
                   items=dict(text=item("first", "tiles.md", "manuscript", b"Pending"))))
    items = dict(text=item("revised", "tiles.md", "manuscript", b"n= 4\n"),
                 audit=item("revised", "audit.json", "reproduction", audit),
                 query=item("revised", "question.json", "review",
                            dict(format="verid-comments/1", comments={"Q1": "How many tiles?"})))
    revision = save("archive/revision.json", dict(format=schema, stage="revision", initial=initial, items=items))
    mapping = save("map.json", dict(initial=initial, revision=revision, review="query",
                                    links={"Q1": dict(stated=True, items=["text", "audit"])}))
    link = save("link.json", dict(format="verid-source-review/1", initial=initial, revision=revision,
                                  mapping=mapping, comment="Q1", source_item="audit", claim=claim))
    save("rule.json", dict(format="verid-inclusion-rule/1", link=link, index=pin, version="tiles-one",
                           key="id", field="keep", include="Y", exclude="N"))
    base = ["--archive", "archive", "--first", "first", "--revised", "revised", "--mapping", "map.json",
            "--link", "link.json", "--link-pin", link, "--record", "index.json", "--folder", "notes",
            "--pin", pin, "--raw-csv", "raw.csv", "--included-csv", "kept.csv", "--rule", "rule.json",
            "--claim-at", "1", "4", "--approve", "--approve-tables"]

    def run(name, options, state="aligned"):
        if any((out/k).is_symlink() or (out/k).read_bytes() != v for k, v in files.items()):
            raise SystemExit("材料已变更 / Files changed")
        args = ["sample-review", *base, *options]
        p = subprocess.run([sys.executable, "-IBS", "-X", "utf8", str(ROOT/"launch.py"), *args],
                           cwd=out, capture_output=True, timeout=30)
        save(name+".json", p.stdout)
        save(name+".stderr", p.stderr)
        save(name+".run.json", dict(args=args, exit=p.returncode))
        result = json.loads(p.stdout)
        print(name, p.returncode, result["technical"], result["blockers"], "receipt", result["receipt"])
        if (p.returncode != (2 if state == "hold" else 0) or result["technical"] != state
                or bool(result["receipt"]) != (state == "aligned") or p.stderr):
            raise SystemExit("请检查输出 / Inspect output in "+out.name)
        return result

    preview = run("preview", ["--preview"], "preview")
    r = preview["report"]
    counts = [r["raw_count"], r["derived_count"], r["included_count"], r["manuscript_count"]["value"]]
    print("原始/筛选/纳入/稿件 raw/derived/kept/claim", counts, "行对 / pairs", r["pairs"])
    if counts != [5, 4, 4, 4] or r["pairs"] != [[2, 2], [4, 3], [5, 4], [6, 5]]:
        raise SystemExit("检查分母 / Check denominator")
    confirm("KEEP", "核对 T1 T3 T4 T5 与稿件 n= 4 / Check these IDs and n= 4")
    sample = run("sample", ["--expect-preview", preview["preview_sha256"]])
    confirm("PLOT", "按托盘和颜色核对？ / Review tray A/B by ink Blue/Red?")
    axes = ["--against", "sample.json", "--expect-receipt", sample["receipt"], "--approve-plot",
            "--plot-group", "tray", "--plot-level", "A", "--plot-level", "B", "--plot-by", "ink",
            "--by-level", "Blue", "--by-level", "Red"]
    view = run("cells", axes+["--plot-preview"], "preview")
    cells = [(g["levels"], g["count"]) for g in view["report"]["groups"]]
    print("分组 / cells", cells)
    if cells != [(["A", "Blue"], 2), (["A", "Red"], 1), (["B", "Blue"], 1), (["B", "Red"], 0)]:
        raise SystemExit("检查频数 / Check counts")
    save("table.csv", view["table_csv"].encode())
    save("chart.svg", view["chart_svg"].encode())
    confirm("CHECK", "查看 table.csv 和 chart.svg，确认 B/Red 为零。 / Inspect both files. Is B/Red zero?")
    pair = axes+["--plot-table", "table.csv", "--plot-svg", "chart.svg"]
    proof = run("proof", pair)
    replay = pair+["--plot-proof", "proof.json", "--expect-plot"]
    good = run("replay", replay+[proof["receipt"]])
    bad = run("wrong", replay+[sample["receipt"]], "hold")
    if good["receipt"] != proof["receipt"] or bad["blockers"] != ["plot_pin_mismatch"]:
        raise SystemExit("检查回执 / Check receipts")
    with ZipFile(out/"lesson.zip", "x") as z:
        for name, data in files.items():
            z.writestr(name, data)
    print("练习完成，仍须人工核实。 / Exercise complete. Manual review still required.", out.name)


if __name__ == "__main__":
    if len(sys.argv) != 1:
        raise SystemExit("不接收外部文件 / No external inputs. See docs/SAMPLE-REVIEW.md")
    main()
