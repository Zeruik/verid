"""Bounded offline measurement snapshots. Only the installed recipes are replayed."""
import base64
from datetime import date
import json
import re

from .column import MEAN, POPULATION, SAMPLE, decimal
from .ledger import Problem, canonical, sha

FORMAT = "verid-measurement/1"
LIMIT = 3 * 1024 * 1024
SOURCE_LIMIT = 1024 * 1024
HEADER = "side,source_sha256,version,unit,measured,valid_from,valid_through,standard,reading,tolerance"
FORMULAS = {MEAN: "sum(x)/n", SAMPLE: "sum((x-mean(x))^2)/(n-1)",
            POPULATION: "sum((x-mean(x))^2)/n"}


def _date(value):
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError
    return date.fromisoformat(value)


def _calibration(text, review):
    if not isinstance(text, str) or not text:
        raise Problem("calibration_missing")
    if not text.isascii() or len(text) > 4096 or "\r" in text.replace("\r\n", ""):
        raise Problem("calibration_invalid")
    lines = text.replace("\r\n", "\n").removesuffix("\n").split("\n")
    if lines[0] != HEADER or len(lines) > 3:
        raise Problem("calibration_invalid")
    if len(lines) < 3:
        raise Problem("calibration_missing")
    checks = []
    for i, row in enumerate(lines[1:]):
        source, claim = review["sources"][i], review["claims"][i]
        try:
            side, digest, version, unit, measured, start, end, ref, reading, tolerance = row.split(",")
            first, last, when = map(_date, (start, end, measured))
            residual = decimal(reading) - decimal(ref)
            limit = decimal(tolerance)
            if first > last or limit < 0:
                raise ValueError
        except ValueError as exc:
            raise Problem("calibration_invalid") from exc
        if (side != ("left", "right")[i] or digest != source["sha256"]
                or version != str(source["version"]) or unit != claim["unit"]):
            raise Problem("calibration_binding")
        issues = []
        if not first <= when <= last:
            issues.append("outside_window")
        if abs(residual) > limit:
            issues.append("outside_tolerance")
        checks.append(dict(side=side, line=i+2, measured=measured, start=start, end=end,
                           unit=unit, reference=ref, reading=reading, tolerance=tolerance,
                           residual=str(residual), issues=issues))
    return checks


def assemble(report, originals, calibration):
    review = json.loads(report)
    checks = _calibration(calibration, review)
    if any(len(b) > SOURCE_LIMIT for b in originals):
        raise Problem("lab_limit")
    recipe = review["claims"][0]["recipe"]
    protocol = dict(formula=FORMULAS[recipe], error="reading-standard",
                    criterion="abs(error)<=tolerance", difference="right_scaled-left",
                    key="exact-nonempty-unique/1", approval="explicit-snapshot-only",
                    edges=[["left", "left_claim"], ["right", "right_claim"],
                           ["left", "pairs"], ["right", "pairs"],
                           ["left_claim", "difference"], ["right_claim", "difference"],
                           ["scale", "difference"], ["pairs", "row_differences"],
                           ["scale", "row_differences"], ["calibration", "left_check"],
                           ["calibration", "right_check"], ["left", "left_check"],
                           ["right", "right_check"]])
    data = dict(format=FORMAT, review=review, protocol=protocol, checks=checks,
                calibration=calibration, calibration_sha256=sha(calibration.encode()),
                originals=[base64.b64encode(b).decode("ascii") for b in originals])
    raw = canonical(data)
    if len(raw) > LIMIT:
        raise Problem("lab_limit")
    inventory = [
        dict(kind=src["kind"], version=src["version"], sha256=src["sha256"], size=len(content),
             key=review["key_column" if i == 0 else "right_key"], column=claim["column"],
             n=claim["n"], value=claim["value"], unit=claim["unit"], power=claim["power"])
        for i, (src, claim, content) in enumerate(zip(review["sources"], review["claims"], originals))
    ]
    return raw, dict(digest=sha(raw), checks=checks, protocol=protocol,
                     inventory=inventory, review_sha256=sha(report), delta=review["delta"],
                     pairs=len(review["mapping"]["pairs"]), differences=len(review["differences"]),
                     calibration_sha256=data["calibration_sha256"], size=len(raw))


def verify_lab(raw, expected, *, approved=False):
    from .impact import CROSS, verify_review
    if approved is not True:
        raise Problem("consent_required", 403)
    if type(raw) is not bytes or not 0 < len(raw) <= LIMIT:
        raise Problem("lab_limit")
    if sha(raw) != expected:
        raise Problem("anchor_mismatch")
    try:
        data = json.loads(raw.decode("ascii"))
        review = data["review"]
        if (data["format"] != FORMAT or review["format"] != CROSS or canonical(data) != raw
                or type(data["originals"]) is not list or len(data["originals"]) != 2):
            raise Problem("lab_invalid")
        originals = [base64.b64decode(b, validate=True) for b in data["originals"]]
        if any(not 0 < len(b) <= SOURCE_LIMIT for b in originals):
            raise Problem("lab_limit")
        report = canonical(review)
        if len(report) > 65536:
            raise Problem("lab_invalid")
        inputs = [("." + s["kind"], b) for s, b in zip(review["sources"], originals)]
        result = verify_review(report, sha(report), inputs, approve_cross=True)
        rebuilt, summary = assemble(report, originals, data["calibration"])
        if raw != rebuilt:
            raise Problem("lab_invalid")
        return dict(summary, review=result, current_status="unknown", calibration_authenticated=False)
    except Problem:
        raise
    except (KeyError, TypeError, IndexError, ValueError, RecursionError, AttributeError) as exc:
        raise Problem("lab_invalid") from exc
