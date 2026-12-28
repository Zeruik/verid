"""Static, script-free evidence report. User values are never interpreted as markup."""
from __future__ import annotations

from html import escape

from . import __version__
from .calculation import chart
from .standards import original


def _t(x):
    return escape(str(x), quote=True)


def html_report(state, *, producer=__version__):
    name = _t(state["study"]["name"])
    files = {f["id"]: f for f in state["files"]}
    active = [r for r in state["runs"] if r["latest"]]
    out = [
        '<!doctype html><html lang="en"><head><meta charset="utf-8">',
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">',
        '<meta name="viewport" content="width=device-width,initial-scale=1">',
        '<title>Verid · ' + name + '</title>',
        """<style>
        *{box-sizing:border-box}body{margin:0;color:#292552;background:#f5f3ed;font:16px/1.6 system-ui,sans-serif}
        main{max-width:1020px;margin:auto;padding:4vw}header{border-top:6px solid #292552}
        strong,a{color:#292552}h1{font:500 clamp(28px,5vw,46px) Georgia,serif}
        h2{font:normal 25px Georgia,serif;margin-top:2em;padding-bottom:.5em;border-bottom:1px solid #b7b3c1}
        small,code{color:#57536e;overflow-wrap:anywhere}p,td,li,h1{overflow-wrap:anywhere}
        table{border-collapse:collapse;width:100%;min-width:48rem;text-align:left;font-size:14px}
        .scroll-hint{display:none;color:#57536e;font-size:14px}
        section:focus-visible{outline:3px solid #975e15;outline-offset:4px}
        @media(max-width:54rem){.scroll-hint{display:block}}
        td,th{padding:10px;border-bottom:1px solid #d6d3ce;vertical-align:top}
        th{color:#fff;background:#292552}section{overflow:auto}b{color:#9e352a}
        article{border-left:3px solid #e7b86d;padding:6px 18px;margin:16px 0;background:#fffdf9}
        svg{display:block;max-width:680px;width:100%}footer{margin:44px 0;font-size:13px}
        @media print{body{background:white}table{min-width:0}.scroll-hint{display:none}article,svg,tr{break-inside:avoid}th{color:black}}
        </style></head><body><main><header><p>VERID &nbsp; / &nbsp; EVIDENCE REVIEW · 证据审查</p>""",
        f'<h1>{name}</h1></header>',
        (f'<p>Revision {state["revision"]} · {len(state["claims"])} document claims · '
         f'{len(state["statistics"])} column records including withdrawals · {len(active)} two-group analyses</p>'
         if state.get("statistics") else
         f'<p>Revision {state["revision"]} · {len(state["claims"])} claims · {len(active)} current analyses</p>'),
        '<p>Matches concern recorded numbers only. Source labels and transcriptions require human checks. '
        'A reviewed item can still conflict. 数值相符不证明原件真实。图中数字为人工或样例标注，未使用 OCR。</p>',
        '<h2>01 &nbsp; Claims · 声明与依据</h2>',
        '<p class="scroll-hint">Scroll sideways for all columns. 横向滚动表格查看全部列。</p>',
        '<section role="region" tabindex="0" aria-label="Claims and checks · 声明核对"><table><thead><tr><th>Claim / source</th><th>Original</th><th>Current ± tolerance</th>'
        '<th>Computed</th><th>Check / review</th></tr></thead><tbody>',
    ]
    for c in state["claims"]:
        doc = files[c["source_id"]]
        observed = "—" if c["observed"] is None else _t(c["observed"])
        rid = c["run_id"]
        run_link = f'<a href="#r{rid}">R{rid}</a>' if rid else ""
        exact = "" if c["observed_exact"] is None else " · " + _t(c["observed_exact"])
        status = _t(c["status"])
        if status != "match":
            status = f"<b>{status}</b>"
        out.append(
            f'<tr><td><strong>C{c["id"]} · {_t(c["title"])}</strong><br><small>{_t(c["metric"])}<br>'
            f'Unit · {_t(c["unit"])} · {_t(c["unit_status"])}<br>'
            f'<a href="#f{doc["id"]}">{_t(doc["name"])} v{doc["version"]}</a> · {_t(c["locator"])}'
            f'<br>vs {_t(c["dataset"])}</small></td><td>{_t(c["original"])} '
            f'<small>{_t(c["history"][0]["unit"])}</small></td>'
            f'<td>{_t(c["value"])} ± {_t(c["tolerance"])}</td><td>{observed}'
            f'<br><small>{run_link}{exact}</small></td>'
            f'<td>{status}<br><small>{_t(c["review"])}</small></td></tr>')
    out.append('</tbody></table></section>')
    for c in state["claims"]:
        if len(c["history"]) > 1 or c["notes"]:
            out.append(f'<article><strong>C{c["id"]} · {_t(c["title"])}</strong>')
            for rev in c["history"]:
                out.append(f'<p>#{rev["id"]} · {_t(rev["value"])} ± {_t(rev["tolerance"])} {_t(rev["unit"])} '
                           f'· <a href="#f{rev["source_id"]}">F{rev["source_id"]}</a> · {_t(rev["locator"])} '
                           f'· {_t(rev.get("reason", "Original assertion"))}</p>')
            for note in c["notes"]:
                out.append(f'<p>#{note["id"]} · {_t(note["at"])} · {_t(note["review"])} · {_t(note["reason"])} · '
                           f'{"current" if note["current"] else "earlier review"}</p>')
            out.append('</article>')
    if state["consistency"]:
        out.append('<h3>Within-source identity · 同一来源的统计关系</h3>'
                   '<p>This compares three assertions, separately from the data check. '
                   'A coherent report can still conflict with the data.</p>')
        for row in state["consistency"]:
            ids = ", ".join("C" + str(i) for i in row["claim_ids"])
            out.append(f'<p>{_t(ids)} · {_t(row["status"])} · treatment − control '
                       f'{_t(row["expected_exact"])} · reported {_t(row["difference_exact"])} · '
                       f'unit {_t(row["unit"])} · combined tolerance {_t(row["tolerance_exact"])}</p>')
    out.append('<h2>02 &nbsp; Dependencies · 缺失与副本</h2>')
    if not state["requirements"] and not state["mirrors"]:
        out.append('<p>No additional dependencies recorded.</p>')
    for req in state["requirements"]:
        out.append(f'<p><strong>{_t(req["name"])}</strong> · {_t(req["status"])} · {_t(req["reason"])} '
                   f'· F{req["source_id"]}. Presence alone does not validate its contents.</p>')
    for p in state["mirrors"]:
        out.append(f'<p>{_t(p["left"])} ↔ {_t(p["right"])} · {_t(p["status"])} (parsed table)</p>')
    out.append('<h2>03 &nbsp; Reproduction · 复算与反证</h2>')
    for stat in state.get("statistics", []):
        packet = stat["packet"]
        scope, r, c = packet["projection"]["scope"], packet["result"], packet["claim"]
        unit = scope["unit"]
        if "variance" in r:
            unit = {"1": "1", "%": "pp²"}.get(unit, unit + "²")
        out.append(f'<article><strong>Z{stat["id"]} · {_t(stat["status"])} · '
                   f'<a href="#f{stat["file"]}">F{stat["file"]} v{scope["version"]}</a></strong>'
                   f'<p>Column {scope["column"]} · rows {scope["first_row"]}–{scope["last_row"]} · '
                   f'{_t(r["recipe"])} · {_t(c["stated"])} → {_t(r.get("variance", r.get("mean")))} '
                   f'{_t(unit)} · {_t(c["status"])} on recorded version only / 仅核对记录版本</p>')
        if "variance" in r:
            out.append(f'<p>n = {r["n"]} · mean = {_t(r["center"])} {_t(scope["unit"])} · '
                       f'Σ(x − mean)² = {_t(r["sum_squares"])} · divisor = {r["divisor"]}</p>')
        out.append(f'<code>Projection {_t(r["input_sha256"])}<br>Result {_t(c["result_sha256"])}'
                   f'<br>Packet {_t(stat["packet_sha256"])}</code></article>')
    if not state["runs"] and not state.get("statistics"):
        out.append('<p>No successful run. No numeric claims verified. 尚无成功运行记录。</p>')
    for r in reversed(state["runs"]):
        result, rid = r["result"], r["id"]
        sensitivity = result["sensitivity"]
        loo = sensitivity["leave_one_out"]
        flags = ", ".join(sensitivity["counterevidence"]) or "none flagged by this recipe"
        out.extend([
            f'<article id="r{rid}"><strong>R{rid} · <a href="#f{r["file"]}">F{r["file"]} · {_t(r["name"])}</a> · '
            f'{"current" if r["latest"] else "historical"}</strong>',
            chart(result).decode().replace('id="t"', f'id="t{rid}"').replace('labelledby="t"', f'labelledby="t{rid}"'),
            f'<p>Unit · {_t(files[r["file"]]["unit"])}. n = {_t(result["metrics"]["control_n"])} + {_t(result["metrics"]["treatment_n"])}. '
            f'Leave-one-out range {_t(loo["min"])} … {_t(loo["max"])} '
            f'({loo["eligible"]} eligible, {loo["excluded"]} excluded). Flags · {_t(flags)}.</p>',
            '<p>Batch contrasts · ' + " · ".join(
                _t(b["batch"]) + " = " + _t(b["difference"]) for b in sensitivity["batches"]) + '</p>',
            f'<p><code>Input {result["input_sha256"]}<br>Code {result["code_sha256"]}'
            f'<br>Output {result["output_sha256"]}</code></p>',
            f'<p><a href="runs/{rid}/metrics.json">Exact results</a> · '
            f'<a href="runs/{rid}/environment.json">Environment</a> · {_t(r["ended"])}</p></article>',
        ])
    for failure in state["failures"]:
        out.append(f'<p>Failed · F{_t(failure["file"])} · {_t(failure["error"])} · row {_t(failure["row"])}</p>')
    out.append('<h2>04 &nbsp; Originals · 原始版本</h2>')
    for f in files.values():
        out.append(f'<p id="f{f["id"]}"><strong>F{f["id"]} · {_t(f["name"])} v{f["version"]}</strong> '
                   f'· {"active" if f["active"] else "historical"} · {_t(f["origin"])} '
                   f'· {_t(f["license"])} · {_t(f["source"])} · unit {_t(f["unit"])}<br>'
                   f'<a href="previews/{f["id"]}.json">Preview JSON</a> · '
                   f'<code>{original(f)} · {f["objects"]["original"]}</code></p>')
    out.append(f'<footer>Verid {_t(producer)} · TechABJ · zeruik@qq.com · '
               '<a href="evidence.json">Evidence JSON</a> · <a href="events.json">Study events</a> · '
               '<a href="ro-crate-metadata.json">RO-Crate</a> · <a href="provenance.provn">PROV-N</a> · '
               '<a href="manifest.json">Checksums</a></footer></main></body></html>')
    return "\n".join(out).encode()
