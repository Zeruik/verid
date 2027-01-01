"""Check an explicit inclusion rule against two CSVs and the pinned manuscript claim."""
from argparse import Namespace
import json
from pathlib import Path
import re
import unicodedata

from . import sample_plot, source_audit, source_review
from .formats import MAX_BYTES
from .impact import _pair
from .ledger import Problem, canonical, sha
from .service import prepare
from .submission import decode, load_snapshot, require


FORMAT = "verid-sample-review/1"
OBSERVATION = "verid-sample-observation/1"
NOTICE = ("Private, linkable. Manually confirm the key, rule, source coverage and manuscript wording. "
          "No identity, permission, author approval or scientific verdict. / "
          "私有明文可关联。请人工确认样本键、筛选规则、来源覆盖和稿件表述。身份、许可、作者批准及科研真实性未判定。")


def options(parser):
    sample_plot.options(parser)
    source_review.options(parser, receipt_help="Required with --against / 对照时须提供独立保管的筛选回执摘要")
    parser.add_argument("--raw-csv", required=True, type=Path, help="Original synthetic CSV / 原始合成表")
    parser.add_argument("--included-csv", required=True, type=Path, help="Supplied subset CSV / 实际纳入表")
    parser.add_argument("--rule", required=True, type=Path, help="Pinned context and exact labels / 版本化二选一规则")
    parser.add_argument("--claim-at", type=int, nargs=2, required=True, metavar=("LINE", "COLUMN"),
                        help="Start of the complete integer in the UTF-8 draft, 1-based / 稿件完整计数的起始行、列，从 1 计")
    parser.add_argument("--approve-tables", required=True, action="store_true",
                        help="Read both CSVs, rule and any selected prior / 同意读取两表、规则和所选旧记录")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--preview", action="store_true", help="Preview without receipt / 预览，不出回执")
    mode.add_argument("--expect-preview", metavar="SHA256", help="Recheck a reviewed preview / 按已核对的预览重读")
    mode.add_argument("--against", type=Path, help="Reopen full prior result / 携完整旧结果重算")
    parser.epilog = "Read-only, private, synthetic CSV only. / 只读，仅虚构资料。docs/SAMPLE-REVIEW.md"


class SampleProblem(Problem):
    """Only emit stage codes and record positions, never keys, field values or paths."""

    def __init__(self, code, stage, **positions):
        super().__init__(code)
        self.location = dict(stage=stage, **positions)


def _rule(args, read):
    raw = read(args.rule, 16384)
    spec = decode(raw)
    fields = {"version", "key", "field", "include", "exclude", "link", "index"}
    require(set(spec) == fields | {"format"} and spec["format"] == "verid-inclusion-rule/1"
            and all(source_audit.label(spec[k]) for k in fields)
            and spec["version"].casefold() not in ("unknown", "latest"), "sample_rule_invalid")
    for a, b in (("include", "exclude"), ("key", "field")):
        require(len({unicodedata.normalize("NFKC", spec[k]).casefold() for k in (a, b)}) == 2,
                "sample_rule_ambiguous")
    require(spec["link"] == args.link_pin and spec["index"] == args.pin, "sample_rule_context")
    return spec, sha(raw)


def _literal(data, line, column):
    # Only a human-selected standalone, unsigned decimal integer. No text search.
    try:
        text = data.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    except UnicodeError:
        raise Problem("sample_text_required") from None
    error = "sample_claim_position"
    require(1 <= line <= len(text) and 1 <= column <= len(text), error)
    lines = text.split("\n", line)
    require(line <= len(lines), error)
    row, i = lines[line-1], column-1
    require(i < len(row) and (not i or row[i-1] in " \t:：=（(["), error)
    token = re.compile(r"(?:0|[1-9][0-9]{0,12})(?=$|[ \t)）\]。;；!?！？]|[.,，、](?!\d))").match(row, i)
    require(token is not None and source_audit.number(int(token[0])), error)
    return int(token[0])


def _manuscript(args, read, source):
    items = load_snapshot(args.archive, "revision", source["revision"], source["initial"], read)
    row = items[source["manuscript"]]
    path = args.revised / row["name"]
    require(path.suffix.casefold() in (".txt", ".md"), "sample_text_required")
    data = read(path, 1024*1024)
    require(sha(data) == row["sha256"], "sample_draft_changed")
    line, column = args.claim_at
    return dict(line=line, column=column, value=_literal(data, line, column), sha256=row["sha256"])


def _table(path, read, stage):
    if path.suffix.casefold() != ".csv":
        raise SampleProblem("sample_csv_required", stage)
    try:
        raw = read(path, MAX_BYTES)
        meta, payload = prepare("selection.csv", raw, {})
    except Problem as exc:
        raise SampleProblem(exc.code, stage) from exc
    return json.loads(payload["preview"])["table"], sha(raw), meta["parser_sha256"]


def _membership(header, values):
    # Canonical set order after uniqueness checks. Keep byte identity separate.
    return sha(canonical(["verid-sample-keys/1", header, sorted(values)]))


def selection(raw, included, rule):
    require(raw[0] == included[0], "sample_headers_changed")
    require(rule["key"] in raw[0] and rule["field"] in raw[0], "sample_field_missing")
    key, field = raw[0].index(rule["key"]), raw[0].index(rule["field"])
    match = _pair(raw, included, key + 1, field)
    if match["reason"]:
        side = "raw" if match["source"] == "pinned" else "included"
        positions = {k: match[k] for k in ("first", "row") if k in match}
        raise SampleProblem("sample_key_" + match["reason"], side, **positions)

    chosen = {}
    for i, row in enumerate(raw[1:], 2):
        flag = row[field]
        if flag == rule["include"]:
            chosen[i] = row[key]
        elif flag != rule["exclude"]:
            code = "sample_decision_unknown" if flag.strip() else "sample_decision_missing"
            raise SampleProblem(code, "raw", row=i)

    pairs = [[i, j] for i, j in match["pairs"] if i in chosen]
    missing = [i for i in match["removed"] if i in chosen]
    extra = sorted(match["added"] + [j for i, j in match["pairs"] if i not in chosen])
    changed = [[i, j] for i, j in pairs if raw[i-1] != included[j-1]]
    supplied = [row[key] for row in included[1:]]
    return dict(raw_count=len(raw)-1, derived_count=len(chosen), included_count=len(supplied),
                derived_keys_sha256=_membership(rule["key"], chosen.values()),
                included_keys_sha256=_membership(rule["key"], supplied),
                pairs=pairs, missing_raw_rows=missing, unexpected_included_rows=extra,
                changed_row_pairs=changed)


def _reasons(source, rows, anchor):
    problems = list(source["reasons"])
    claims = source["current"]["counts"]
    for basis, actual in (("raw_records", rows["raw_count"]), ("filtered_samples", rows["derived_count"])):
        if len(claims[basis]) != 1:
            problems.append(basis + "_uncertain")
        elif claims[basis] != [actual]:
            problems.append(basis + "_mismatch")
    claim = source["declared_count"]
    if claim["target"] != "filtered_samples":
        problems.append("filtered_claim_required")
    if claim["value"] != anchor["value"]:
        problems.append("declared_literal_mismatch")
    if anchor["value"] != rows["derived_count"]:
        problems.append("manuscript_count_mismatch")
    if rows["included_count"] != rows["derived_count"]:
        problems.append("included_count_mismatch")
    if rows["missing_raw_rows"] or rows["unexpected_included_rows"]:
        problems.append("included_keys_mismatch")
    if rows["changed_row_pairs"]:
        problems.append("included_rows_changed")
    return problems


def _pin(kind, report):
    return sha(canonical(["verid-sample-" + kind + "/1", report]))


def _prior(args, read):
    require((args.against is not None) == (args.expect_receipt is not None), "sample_prior_pair")
    if args.against is None:
        return None
    saved = decode(read(args.against, 2*1024*1024))
    report = saved.get("report")
    require(saved.get("format") == FORMAT and saved.get("technical") == "aligned"
            and saved.get("hold") is False and saved.get("blockers") == []
            and saved.get("manual_review") == "required" and saved.get("preview_sha256") is None
            and saved.get("prior") in ("not_requested", "matches_recheck")
            and type(report) is dict and report.get("format") == OBSERVATION
            and saved.get("receipt") == args.expect_receipt == _pin("receipt", report),
            "sample_prior_invalid")
    return report


def _changes(old, new):
    checks = (("source", "source_context"), ("manuscript_count", "manuscript_anchor"),
              ("raw_sha256", "raw_table"),
              ("included_sha256", "included_table"), ("rule_sha256", "rule"),
              ("parser_sha256", "parser"), ("raw_count", "raw_count"),
              ("derived_count", "derived_count"), ("included_count", "included_count"),
              ("derived_keys_sha256", "derived_members"), ("included_keys_sha256", "included_members"))
    changed = [name for field, name in checks if old.get(field) != new[field]]
    if type(old.get("rule")) is not dict or old["rule"].get("key") != new["rule"]["key"]:
        # A new key column changes the identifier space. Never infer arrivals or departures.
        changed = [item for item in changed if item not in ("derived_members", "included_members")]
        changed.append("keys_not_comparable")
    return changed


def _guidance(state, problems, changes):
    if state == "preview":
        return ("No receipt yet. Inspect the two counts, paired records and text position before --expect-preview. / "
                "尚未出具回执。先核对计数、配对记录与原文位置，再使用 --expect-preview。")
    if state == "aligned":
        return "Technical match only. Keep inputs and pin separately. / 仅技术相符，请分开保管输入与回执摘要。"
    if any(p in ("plot_category_missing", "plot_category_outside", "plot_domain_ambiguous") for p in problems):
        return ("Check every included category and the declared list. Do not drop rows. / "
                "请核对纳入行的空值、名单外类别及重复声明。保留全部纳入行。")
    if "keys_not_comparable" in (changes or []):
        return "Key definition changed. Compare the keys manually. / 样本键定义已变，无法据此推断成员进出。"
    if any(p in problems for p in ("sample_claim_position", "declared_literal_mismatch", "manuscript_count_mismatch")):
        return ("Check the entire integer, basis and record count at the specified line and column. / "
                "请核对指定行列的完整整数、口径和入选数。")
    if any(p.startswith("sample_prior_") and p != "sample_prior_changed" for p in problems):
        return "Select the full sample result and its separate receipt pin. / 请选择完整的筛选结果和另存的回执摘要。"
    if problems in (["sample_prior_changed"], ["sample_preview_changed"]):
        return ("Inputs differ. Retain history and inspect a new preview separately. / "
                "输入已变。请保留旧记录，另行核对新预览。")
    return ("No receipt. Inspect blockers, input records and missing evidence. / "
            "无回执，请查阅阻断原因、原始记录和缺失依据。")


def _result(technical, prior, problems, *, report=None, changes=None, diagnostic=None):
    return dict(format=FORMAT, technical=technical, prior=prior, hold=technical == "hold",
                receipt=_pin("receipt", report) if technical == "aligned" else None,
                preview_sha256=_pin("preview", report) if technical == "preview" else None,
                report=report, changes=changes, blockers=problems, diagnostic=diagnostic,
                manual_review="required", guidance=_guidance(technical, problems, changes), notice=NOTICE)


def _check(args, read):
    if sample_plot.requested(args):
        sample_plot.validate(args)
    previous = _prior(args, read)
    rule, rule_pin = _rule(args, read)
    # A selection receipt is never an expected source-only receipt.
    scoped = Namespace(**{**vars(args), "expect_receipt": None})
    source = source_review.compare_sources(scoped, read)["report"]
    anchor = _manuscript(args, read, source)
    raw, raw_pin, parser = _table(args.raw_csv, read, "raw")
    included, included_pin, other = _table(args.included_csv, read, "included")
    require(parser == other, "sample_parser_changed")
    require(not args.raw_csv.samefile(args.included_csv), "sample_same_input")
    rows = selection(raw, included, rule)
    problems = _reasons(source, rows, anchor)
    report = dict(format=OBSERVATION, source=source, manuscript_count=anchor, rule=rule, rule_sha256=rule_pin,
                  raw_sha256=raw_pin, included_sha256=included_pin, parser_sha256=parser, **rows)
    prior, changes = "not_requested", None
    if previous is not None:
        changes = _changes(previous, report)
        if _pin("receipt", report) != args.expect_receipt:
            prior = "stale"
            problems.append("sample_prior_changed")
        else:
            prior = "not_revalidated" if problems else "matches_recheck"
    elif args.expect_preview is not None and args.expect_preview != _pin("preview", report):
        problems.append("sample_preview_changed")
    state = "hold" if problems else ("preview" if args.preview else "aligned")
    result = _result(state, prior, problems, report=report, changes=changes)
    if state == "aligned" and sample_plot.requested(args):
        return sample_plot.check(args, read, raw, result)
    return result


def run(args, read):
    try:
        require(args.approve and args.approve_tables, "sample_approval_required")
        require(sum([args.preview, args.expect_preview is not None, args.against is not None]) == 1,
                "sample_mode_required")
        return source_review.stable_read(args, read, _check)
    except (Problem, OSError, ValueError) as exc:
        # Unknown evidence is never a zero count or a successful old observation.
        code = exc.code if isinstance(exc, Problem) else "sample_input_unavailable"
        previous = args.against is not None or args.expect_receipt is not None
        return _result("hold", "not_revalidated" if previous else "not_requested", [code],
                       diagnostic=getattr(exc, "location", {"stage": "inputs"}))
