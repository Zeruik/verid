"""Join a pinned comment and archived source report to a fresh local audit."""
from argparse import Namespace
from pathlib import Path
import re

from . import review_map, source_audit
from .ledger import canonical, sha
from .submission import decode, load_snapshot, require


def options(parser, *, receipt_help="Prior combined digest for comparison only / 旧组合摘要仅供比较"):
    for key, text in (
        ("link", "Private binding JSON / 私有核对关联表"),
        ("archive", "Initial and revision manifests / 两版清单"),
        ("first", "Initial files / 初投目录"),
        ("revised", "Revision files / 修订目录"),
        ("mapping", "Review map / 意见映射"),
        ("record", "Independently selected current index / 本次来源索引"),
        ("folder", "Dedicated current notes folder / 本次声明专用目录"),
    ):
        parser.add_argument("--"+key, type=Path, required=True, help=text)
    parser.add_argument("--link-pin", required=True, help="Independent link SHA-256 / 关联表摘要")
    parser.add_argument("--pin", required=True, help="Current index SHA-256 / 本次索引摘要")
    parser.add_argument("--expect-receipt", help=receipt_help)
    parser.add_argument("--approve", action="store_true", required=True,
                        help="Check inventoried synthetic files, links and listed notes / 同意核对两版已列合成文件、映射和所列声明")
    parser.epilog = "Read only. No legal or approval decision. / 只读，无法律或审批结论。docs/SAMPLE-REVIEW.md"


def _digest(value):
    return type(value) is str and re.fullmatch("[0-9a-f]{64}", value)


def _binding(args, read):
    raw = read(args.link, 16384)
    require(sha(raw) == args.link_pin, "link_pin_mismatch")
    link = decode(raw)
    require(set(link) == {"format", "initial", "revision", "mapping", "comment", "source_item", "claim"}
            and link["format"] == "verid-source-review/1"
            and all(_digest(link[k]) for k in ("initial", "revision", "mapping"))
            and all(source_audit.label(link[k]) for k in ("comment", "source_item")), "invalid_link")
    claim = link["claim"]
    require(type(claim) is dict and set(claim) == {"target", "value"}
            and claim["target"] in ("raw_records", "filtered_samples")
            and source_audit.number(claim["value"]), "invalid_count_claim")
    return link


def _history(raw):
    # Internal consistency is necessary but never sufficient. Only an actual
    # re-read of the current declaration set can reproduce this observation.
    packet = decode(raw)
    error = "invalid_archived_audit"
    require(set(packet) == {"report", "receipt", "hold", "stale", "notice"}, error)
    report = packet["report"]
    require(type(report) is dict and report.get("format") == "verid-source-receipt/1"
            and report.get("disclosure") == "not_determined"
            and sha(canonical(report)) == packet["receipt"]
            and all(type(value) is bool for value in (packet["hold"], packet["stale"], report.get("hold")))
            and packet["hold"] == (packet["stale"] or report["hold"]), error)
    require(all(source_audit.label(report.get(k)) for k in ("dataset", "version", "scope"))
            and _digest(report.get("index")) and type(report.get("claim")) is dict, error)
    return packet


def _extras(folder, selected):
    # Do not open or display undeclared siblings.
    return sum(1 for path in folder.iterdir() if path.name not in selected)


def _inventory(old, new, review, args, read):
    failures = {}
    extra = {}
    for stage, folder, files in (("initial", args.first, old), ("revision", args.revised, new)):
        extra[stage] = _extras(folder, {row["name"] for row in files.values()})
        for key, row in files.items():
            receipt = review["receipts"].get(key, {}).get(stage)
            if receipt is None:
                receipt = review_map.check_file(folder, row, read)
            if receipt["status"] != "match":
                failures.setdefault(stage, {})[key] = receipt["status"]
    return dict(failures=failures, unlisted=extra, match=not failures and not any(extra.values()))


def _join(args, link, read):
    old = load_snapshot(args.archive, "initial", link["initial"], None, read)
    new = load_snapshot(args.archive, "revision", link["revision"], link["initial"], read)
    key = link["source_item"]
    require(key in new and new[key]["role"] == "reproduction", "wrong_source_item")
    paper = next(k for k, row in new.items() if row["role"] == "manuscript")
    mapping = read(args.mapping, 131072)
    require(sha(mapping) == link["mapping"], "mapping_pin_mismatch")
    scoped = Namespace(first=args.first, revised=args.revised, archive=args.archive,
                       initial_pin=link["initial"], revision_pin=link["revision"], mapping=args.mapping)
    review = review_map.run(scoped, read)
    require(review["mapping"] == link["mapping"], "mapping_pin_mismatch")
    comment = review["comments"].get(link["comment"])
    require(comment and {key, paper} <= set(comment["items"]), "comment_not_linked")
    inventory = _inventory(old, new, review, args, read)
    require(review["receipts"][key]["revision"]["status"] == "match", "archived_audit_changed")
    raw = read(args.revised/new[key]["name"], 2*1024*1024)
    require(sha(raw) == new[key]["sha256"], "archived_audit_changed")
    past = _history(raw)
    return inventory, review, comment, paper, past


def _note_status(note):
    # Expose just the local note keys and applicable grounds, not the source text.
    result = {"state": note["state"]}
    if note["state"] == "applicable":
        result["kind"] = note["kind"]
        if note["kind"] == "terms":
            result["statement"] = note["statement"]
    return result


def compare_sources(args, read):
    link = _binding(args, read)
    inventory, review, comment, paper, past = _join(args, link, read)
    now = source_audit.run(Namespace(record=args.record, folder=args.folder, pin=args.pin,
                                    expect_receipt=None), read)
    before, current = past["report"], now["report"]
    extra = _extras(args.folder, {key+".json" for key in current["notes"]})
    reasons = []
    if not inventory["match"]:
        reasons.append("archive_drift")
    if review["hold"]:
        reasons.append("review_hold")
    if past["hold"]:
        reasons.append("archived_hold")
    if now["hold"]:
        reasons.append("source_hold")
    if extra:
        reasons.append("unlisted_notes")
    for key in ("dataset", "version", "scope", "index"):
        if before[key] != current[key]:
            reasons.append(key+"_changed")
    mismatches = [k for k in ("target", "value") if link["claim"][k] != current["claim"][k]]
    reasons.extend("manuscript_"+key+"_mismatch" for key in mismatches)
    if past["receipt"] != now["receipt"]:
        reasons.append("source_receipt_changed")
    if before["index"] == current["index"] and past["receipt"] == now["receipt"] and not (
            extra or past["hold"] or now["hold"]):
        comparison = "same_observations"
    elif past["receipt"] != now["receipt"]:
        comparison = "changed"
    else:
        comparison = "held"
    report = dict(
        format="verid-source-review-observation/1", link=args.link_pin, initial=link["initial"],
        revision=link["revision"], inventory=inventory, mapping=review["mapping"],
        comment=link["comment"], material_status=comment["status"], review_hold=review["hold"],
        manuscript=paper, declared_count=link["claim"], declaration_mismatches=mismatches,
        source_item=link["source_item"],
        archived=dict(index=before["index"], version=before["version"], recorded_digest=past["receipt"],
                      held=past["hold"], comparison=comparison),
        current=dict(index=current["index"], version=current["version"], dataset=current["dataset"],
                     scope=current["scope"], claim=current["claim"], count_check=current["count_check"],
                     terms=current["terms"], counts=current["counts"], unlisted=extra,
                     notes={k: _note_status(v) for k, v in current["notes"].items()},
                     observation=now["receipt"], held=bool(now["hold"] or extra)),
        reasons=reasons, legal_status="not_determined", license="not_determined",
        disclosure="not_determined", author_approval="not_determined", resolution="not_determined")
    digest = sha(canonical(report))
    prior = "not_requested"
    if args.expect_receipt is not None:
        prior = "not_revalidated" if reasons else ("matches_recheck" if args.expect_receipt == digest else "different")
    blockers = reasons + (["prior_mismatch"] if prior == "different" else [])
    hold = bool(blockers)
    return dict(report=report, hold=hold, prior=prior, receipt=None if hold else digest,
                technical="hold" if hold else "aligned", blockers=blockers,
                notice=("No combined receipt. Review blockers before preparing a separate revision. / "
                        "无组合回执。请先核对差异，保留原档。"
                        if hold else
                        "Local evidence aligned. No legal or author approval. / "
                        "本次文件与声明一致。未判定法律许可、作者批准或意见解决情况。"))


def stable_read(args, read, check):
    # The CLI already checks each file while reading. Also detect ordinary edits
    # between reads before producing a combined receipt. Not a writer lock.
    stamps = {}

    def stamp(path):
        s = path.lstat()
        return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns

    def observe(path, limit):
        if path not in stamps:
            try:
                stamps[path] = stamp(path)
            except OSError:
                # Let the normal file reader classify a missing or unreadable note.
                stamps[path] = None
        return read(path, limit)

    for directory in (args.first, args.revised, args.archive, args.folder):
        stamps[directory] = stamp(directory)
    result = check(args, observe)
    if not result["hold"]:
        for path, snapshot in stamps.items():
            require(stamp(path) == snapshot, "source_review_inputs_changed")
    return result
