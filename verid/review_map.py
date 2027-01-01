"""Read-only comparison of explicitly linked synthetic review materials."""
import re

from .ledger import Problem, sha
from .submission import decode, differences, load_snapshot, require


def check_file(folder, item, read_regular):
    try:
        raw = read_regular(folder/item["name"], 16*1024*1024)
    except Problem as exc:
        return {"status": exc.code, "expected": item["sha256"]}
    actual = sha(raw)
    return dict(status="match" if actual == item["sha256"] else "mismatch",
                expected=item["sha256"], observed=actual)


def classify(stated, receipts):
    if not stated:
        return "unresolved"
    if not receipts or any(not row["verified"] for row in receipts):
        return "stated_unverified"
    support = [row for row in receipts if row["role"] in ("figure", "reproduction")]
    if not support:
        return "statement_only"
    if any(row["change"] in ("added", "bytes_changed") for row in support):
        return "material_changed"
    if any(row["change"] == "source_only" for row in support) and all(
            row["change"] in ("source_only", "unchanged") for row in receipts):
        return "source_only"
    return "no_support_change"


def run(args, read_regular):
    first, revised = args.first.resolve(), args.revised.resolve()
    require(first != revised and first.is_dir() and revised.is_dir(), "review_folders")
    old = load_snapshot(args.archive, "initial", args.initial_pin, None, read_regular)
    new = load_snapshot(args.archive, "revision", args.revision_pin, args.initial_pin, read_regular)
    raw = read_regular(args.mapping, 131072)
    plan = decode(raw)
    require(set(plan) == {"initial", "revision", "review", "links"} and
            plan["initial"] == args.initial_pin and plan["revision"] == args.revision_pin,
            "review_binding")
    key = plan["review"]
    require(type(key) is str and key in new and new[key]["role"] == "review", "review_record")
    record = read_regular(revised/new[key]["name"], 131072)
    require(sha(record) == new[key]["sha256"], "review_record_changed")
    doc = decode(record)
    require(set(doc) == {"format", "comments"} and doc["format"] == "verid-comments/1",
            "review_record")
    comments, links = doc["comments"], plan["links"]
    require(type(comments) is dict and 1 <= len(comments) <= 128 and type(links) is dict
            and links.keys() <= comments.keys(), "review_ids")
    changes = differences(old, new)
    proof, rows = {}, {}
    for cid, text in comments.items():
        require(re.fullmatch("[A-Za-z0-9][A-Za-z0-9_-]{0,31}", cid)
                and type(text) is str and text.strip(), "review_ids")
        entry = links.get(cid, {"stated": False, "items": []})
        require(type(entry) is dict and set(entry) == {"stated", "items"}
                and type(entry["stated"]) is bool, "review_link")
        ids = entry["items"]
        require(type(ids) is list and all(type(i) is str and i in new and new[i]["role"] != "review"
                and (i not in old or old[i]["role"] == new[i]["role"]) for i in ids)
                and len(set(ids)) == len(ids), "review_targets")
        for i in ids:
            if i in proof:
                continue
            before = check_file(first, old[i], read_regular) if i in old else None
            after = check_file(revised, new[i], read_regular)
            ok = after["status"] == "match" and (before is None or before["status"] == "match")
            fields = changes.get(i, [])
            if not ok:
                change = "unverified"
            elif i not in old:
                change = "added"
            elif "sha256" in fields:
                change = "bytes_changed"
            elif fields == ["source"]:
                change = "source_only"
            else:
                change = "metadata" if fields else "unchanged"
            proof[i] = dict(role=new[i]["role"], initial=before, revision=after, verified=ok,
                            inventory_fields=fields, change=change)
        rows[cid] = dict(mapped=cid in links, stated=entry["stated"], items=ids,
                         status=classify(entry["stated"], [proof[i] for i in ids]))
    return dict(format="verid-review-map/1", initial=args.initial_pin, revision=args.revision_pin,
                mapping=sha(raw), review=key, review_sha256=sha(record), comments=rows, receipts=proof,
                hold=any(not r["verified"] for r in proof.values()) or
                     any(r["status"] in ("unresolved", "stated_unverified", "statement_only",
                                         "no_support_change") for r in rows.values()),
                notice="Private file checks only. No evidence of acceptance, identity or rights. / "
                       "仅私有文件核对，不能证明意见已解决、身份或权限。")
