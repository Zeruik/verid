"""Verid's small synthetic known-answer benchmark. See docs/BENCHMARK.md.

Each approved invocation builds a fresh study through the public service, then
scores its reopened state against fixed labels. Only deterministic fields leave
the temporary study. No external data, generated timestamps or computer paths.
"""
from __future__ import annotations

import argparse
import base64
import csv
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
import io
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(ROOT))

from verid import __version__
from verid.ledger import Problem, is_link
from verid.service import initialize, perform


@dataclass(frozen=True)
class Case:
    key: str
    control: tuple[int, ...]
    treatment: tuple[int, ...]
    batches: str  # control rows, then treatment rows
    control_mean: str
    treatment_mean: str
    difference: str
    by_batch: tuple[str | None, ...]  # alphabetical batch order
    balanced: str | None
    loo_min: tuple[str, str]  # exact difference and first omitted sample at this bound
    loo_max: tuple[str, str]
    flags: tuple[str, ...] = ()

    @property
    def name(self):
        return self.key + ".csv"

    def rows(self):
        groups = (("control", self.control), ("treatment", self.treatment))
        samples = [(f"{group[0].upper()}{i:02d}", group, str(value))
                   for group, values in groups for i, value in enumerate(values, 1)]
        return [[*row, batch] for row, batch in zip(samples, self.batches, strict=True)]

    def answers(self):
        return dict(control_mean=self.control_mean, treatment_mean=self.treatment_mean,
                    difference=self.difference, control_n=str(len(self.control)),
                    treatment_n=str(len(self.treatment)))


# Hand-set answers. Neither labels nor expected statistics come from the recipe.
CASES = (
    Case("baseline", (8, 9, 10, 10, 11, 12), (10, 11, 12, 12, 13, 14), "AAABBBAAABBB",
         "10", "12", "2", ("2", "2"), "2", ("8/5", "C01"), ("12/5", "C06")),
    Case("thirds", (0, 0, 1), (0, 1, 1), "AAAAAA",
         "1/3", "2/3", "1/3", ("1/3",), "1/3", ("1/6", "C01"), ("2/3", "C03")),
    Case("negative", (-2, 0), (-4, -2), "AAAA",
         "-1", "-3", "-2", ("-2",), "-2", ("-3", "C01"), ("-1", "C02")),
    Case("zero", (-1, 0, 1), (0, 0, 0), "AAAAAA",
         "0", "0", "0", ("0",), "0", ("-1/2", "C01"), ("1/2", "C03"),
         ("no_pooled_difference",)),
    Case("influence", (0, 2), (0, 4), "ABAB",
         "1", "2", "1", ("0", "2"), "1", ("-1", "T02"), ("3", "T01"),
         ("leave_one_out_flip", "leave_one_out_zero", "zero_batch_difference")),
    Case("simpson", (1, 1, 1, 11), (0, 10, 10, 10), "AAABABBB",
         "7/2", "15/2", "4", ("-1", "-1"), "-1", ("19/6", "C01"), ("13/2", "C04"),
         ("balanced_direction_flip", "opposing_batch")),
    Case("incomplete", (1,), (2, 6), "ABB",
         "1", "4", "3", (None, None), None, ("1", "T02"), ("5", "T01"),
         ("insufficient_replicates", "missing_batch_group", "uneven_group_sizes")),
)
FLAGS = frozenset({
    "uneven_group_sizes", "insufficient_replicates", "no_pooled_difference", "leave_one_out_flip",
    "leave_one_out_zero", "missing_batch_group", "opposing_batch", "zero_batch_difference",
    "balanced_direction_flip",
})


@dataclass(frozen=True)
class Claim:
    key: str
    case: str
    metric: str
    value: str
    expected: str
    tolerance: str = "0"

    @property
    def unit(self):
        return "count" if self.metric.endswith("_n") else "1"

    @property
    def dataset(self):
        return self.case + ".csv"


# Deliberate errors are seeded by fixed record ID. The imported source includes
# only reported values and tolerances, never these adjudication labels.
CLAIMS = (
    Claim("B01", "baseline", "control_mean", "10", "match"),
    Claim("B02", "baseline", "treatment_mean", "12", "match"),
    Claim("B03", "baseline", "treatment_mean", "13", "conflict"),
    Claim("B04", "baseline", "difference", "-2", "conflict"),
    Claim("B05", "baseline", "control_n", "6", "match"),
    Claim("B06", "baseline", "treatment_n", "5", "conflict"),
    Claim("B07", "baseline", "difference", "2.000000000001", "match", "0.000000000001"),
    Claim("B08", "baseline", "difference", "2.000000000002", "conflict", "0.000000000001"),
    Claim("B09", "baseline", "difference", "2", "match"),
    Claim("B10", "baseline", "difference", "3", "conflict"),
    Claim("R01", "thirds", "control_mean", "0.333333333333", "conflict"),
    Claim("R02", "thirds", "control_mean", "0.333333333333", "match", "0.000000000001"),
    Claim("R03", "thirds", "treatment_mean", "0.67", "match", "0.005"),
    Claim("R04", "thirds", "difference", "0.33", "conflict", "0.003333333333"),
    Claim("R05", "thirds", "difference", "0.33", "match", "0.003333333334"),
    Claim("R06", "thirds", "difference", "0.34", "conflict", "0.005"),
    Claim("R07", "thirds", "treatment_n", "3", "match"),
    Claim("R08", "thirds", "control_n", "4", "conflict"),
    Claim("N01", "negative", "treatment_mean", "-3", "match"),
    Claim("N02", "negative", "difference", "-2", "match"),
    Claim("N03", "negative", "difference", "2", "conflict"),
    Claim("N04", "negative", "control_mean", "0", "conflict"),
    Claim("N05", "negative", "difference", "-2.000000001", "match", "0.000000001"),
    Claim("Z01", "zero", "control_mean", "-0.0", "match"),
    Claim("Z02", "zero", "difference", "0", "match"),
    Claim("Z03", "zero", "difference", "0.000000000001", "conflict"),
    Claim("Z04", "zero", "difference", "-0.000000000001", "match", "0.000000000001"),
    Claim("I01", "influence", "difference", "1", "match"),
    Claim("I02", "influence", "difference", "-1", "conflict"),
    Claim("I03", "influence", "treatment_n", "2", "match"),
    Claim("S01", "simpson", "difference", "4", "match"),
    Claim("S02", "simpson", "difference", "-1", "conflict"),
    Claim("S03", "simpson", "control_mean", "3.5", "match"),
    Claim("S04", "simpson", "treatment_mean", "7.5", "match"),
    Claim("U01", "incomplete", "control_n", "1", "match"),
    Claim("U02", "incomplete", "treatment_n", "2", "match"),
    Claim("U03", "incomplete", "control_n", "2", "conflict"),
    Claim("U04", "incomplete", "difference", "3", "match"),
    Claim("U05", "incomplete", "treatment_mean", "3", "conflict"),
    Claim("M01", "calibration", "control_mean", "1", "missing"),
    Claim("M02", "replication", "treatment_n", "6", "missing"),
)
REQUIREMENTS = (
    ("Q01", "calibration.csv", "missing"),
    ("Q02", "baseline.csv", "present"),
    ("Q03", "replication.csv", "missing"),
    ("Q04", "simpson.csv", "present"),
)
SOURCE = "reported.csv"
HEADER = ["sample_id", "group", "value", "batch"]
REPORT_HEADER = ["record", "kind", "dataset", "metric", "reported", "tolerance", "unit"]


def source_rows():
    claims = [[c.key, "claim", c.dataset, c.metric, c.value, c.tolerance, c.unit] for c in CLAIMS]
    requirements = [[key, "requirement", name, "", "", "", ""] for key, name, _ in REQUIREMENTS]
    return claims + requirements


def _csv(rows):
    out = io.StringIO(newline="")
    csv.writer(out, lineterminator="\n").writerows(rows)
    return out.getvalue().encode("ascii")


def corpus():
    """Materialize the fixed synthetic corpus in memory in stable file order."""
    return {**{case.name: _csv([HEADER, *case.rows()]) for case in CASES},
            SOURCE: _csv([REPORT_HEADER, *source_rows()])}


def _require(ok: object, code: str):
    if not ok:
        raise Problem(code)


def _workspace():
    path = ROOT
    for child in (".work", "benchmark"):
        path = path / child
        _require(not is_link(path), "unsafe_benchmark_directory")
        path.mkdir(mode=0o700, exist_ok=True)
        _require(path.is_dir() and path.resolve() == path, "unsafe_benchmark_directory")
    return tempfile.TemporaryDirectory(prefix="case-", dir=path)


def _study(path: Path, documents: dict[str, bytes]):
    sid = initialize(path, empty=True)
    state = perform(path, "state", {"study": sid})

    def apply(op, **payload):
        nonlocal state
        reply = perform(path, op, dict(study=sid, revision=state["revision"], **payload))
        state = reply["state"]
        return reply["outcome"]

    files = [dict(name=name, data=base64.b64encode(data).decode("ascii"), consent=True,
                  origin="synthetic", license="synthetic", source="Benchmark", unit="1")
             for name, data in documents.items()]
    imported = apply("import", files=files)
    _require(imported["added"] == len(files) and not imported["duplicate"], "benchmark_import")
    ids = {f["name"]: f["id"] for f in state["files"]}
    source = ids[SOURCE]
    preview = perform(path, "preview", {"study": sid, "file": source}, readonly=True)
    _require(preview["header"] == REPORT_HEADER and preview["rows"] == source_rows(), "benchmark_source")
    claim_ids, req_ids = {}, {}
    for index, row in enumerate(preview["rows"], 2):
        key, kind, dataset, metric, value, tolerance, unit = row
        if kind == "claim":
            claim_ids[key] = apply("claim", source_id=source, dataset=dataset, metric=metric, value=value,
                                   unit=unit, title=f"{key} · {metric}", tolerance=tolerance,
                                   locator=f"{SOURCE} · E{index}")["claim"]
        else:
            req_ids[key] = apply("require", source_id=source, name=dataset,
                                 reason=f"{SOURCE} · C{index}")["event"]
    before = {c["id"]: c["status"] for c in state["claims"]}
    for case in CASES:
        outcome = apply("run", approved=True, file=ids[case.name])
        _require("run" in outcome, outcome.get("code", "benchmark_run_failed"))
    checked = perform(path, "check", {}, readonly=True)
    _require(checked["studies"] == 1 and checked["events"] == state["revision"], "benchmark_ledger")
    reopened = perform(path, "state", {"study": sid}, readonly=True)
    _require(reopened["revision"] == state["revision"] and not reopened["failures"], "benchmark_reopen")
    return reopened, claim_ids, req_ids, before


def classify(expected: bool, observed: bool | None) -> str:
    """Keep unknowns visible. Never credit an abstention as a true negative."""
    if observed is None:
        return "unscored"
    return ("T" if observed == expected else "F") + ("P" if observed else "N")


def matrix(labels):
    counts = dict(TP=0, FP=0, FN=0, TN=0, unscored=0)
    for label in labels:
        counts[label] += 1
    return counts


def _case_result(case, run, file, links):
    value = run["result"]
    facts = value["environment"]
    assured = (facts["audit_guard"] == "enabled" and facts["source_read"] == "denied"
               and facts["network"] == "socket-probes-denied" and facts["environment_variables"] == 0)
    observed = {m: value["exact"].get(m, str(value["metrics"][m])) for m in case.answers()}
    sensitivity = value["sensitivity"]
    actual_flags = set(sensitivity["counterevidence"])
    flag_scores = {k: classify(k in case.flags, k in actual_flags) for k in sorted(FLAGS | actual_flags)}
    batches = dict(zip(sorted(set(case.batches)), case.by_batch, strict=True))
    strata = {b["batch"]: b["difference_exact"] for b in sensitivity["batches"]}
    leave = sensitivity["leave_one_out"]
    rows = {row[0]: index for index, row in enumerate(case.rows(), 2)}
    bounds = {}
    for label, (expected, sample) in (("min", case.loo_min), ("max", case.loo_max)):
        bounds[label] = dict(expected=expected, expected_sample=sample, expected_row=rows[sample],
                             observed=value["exact"]["leave_one_out_" + label],
                             observed_sample=leave[label + "_id"], observed_row=leave[label + "_row"])
    excluded = sum(len(group) == 1 for group in (case.control, case.treatment))
    sensitivity_ok = (
        strata == batches and case.balanced == value["exact"]["balanced_difference"]
        and set(case.flags) == actual_flags and leave["excluded"] == excluded
        and leave["eligible"] == len(rows) - excluded
        and leave["sign_flip"] == ("leave_one_out_flip" in case.flags)
        and leave["touches_zero"] == (case.key in {"zero", "influence"})
        and all(b["expected"] == b["observed"] and b["expected_sample"] == b["observed_sample"]
                and b["expected_row"] == b["observed_row"] for b in bounds.values()))
    rid, fid = run["id"], file["id"]
    edges = {(f"r{rid}", "used", f"f{fid}"), (f"o{rid}", "generated_by", f"r{rid}"),
             (f"p{rid}", "derived_from", f"o{rid}"), (f"r{rid}", "executed", f"a{rid}"),
             (f"r{rid}", "ran_in", f"e{rid}")}
    linked = (edges <= links and run["file"] == fid and run["latest"] and run["active"]
              and run["raw_sha256"] == file["objects"]["original"]
              and value["input_sha256"] == file["table_sha256"]
              and value["output_sha256"] == run["objects"]["output"])
    return dict(dataset=case.name, file_id=fid, run_id=rid, expected=case.answers(), observed=observed,
                input_sha256=value["input_sha256"], output_sha256=value["output_sha256"],
                expected_flags=sorted(case.flags), observed_flags=sorted(actual_flags), flag_scores=flag_scores,
                batches=dict(expected=batches, observed=strata), balanced=dict(
                    expected=case.balanced, observed=value["exact"]["balanced_difference"]),
                leave_one_out=dict(**bounds, sign_flip=leave["sign_flip"], touches_zero=leave["touches_zero"],
                                   eligible=leave["eligible"], excluded=leave["excluded"]),
                isolation_checked=assured, graph_checked=linked,
                passed=assured and linked and sensitivity_ok and observed == case.answers())


def _claim_result(spec, claim, index, source, case, links, before):
    expected = case["expected"][spec.metric] if case else None
    status = claim["status"]
    actual = claim["observed_exact"]
    node = f"c{claim['id']}"
    linked = ((node, "cites", f"f{source}") in links and claim["source_id"] == source
              and claim["source_name"] == SOURCE and claim["locator"] == f"{SOURCE} · E{index}"
              and claim["dataset"] == spec.dataset and claim["metric"] == spec.metric
              and Fraction(claim["value"]) == Fraction(spec.value)
              and Fraction(claim["tolerance"]) == Fraction(spec.tolerance)
              and claim["unit"] == spec.unit and claim["method"] == "manual")
    if case:
        positive = status == "conflict" if status in {"match", "conflict"} else None
        numeric = classify(spec.expected == "conflict", positive)
        relation = "contradicted_by" if status == "conflict" else "agrees_with"
        linked = (linked and before == "unverified" and claim["data_id"] == case["file_id"]
                  and claim["run_id"] == case["run_id"] and claim["unit_status"] == "same"
                  and (node, "tested_against", f"f{case['file_id']}") in links
                  and (node, relation, f"o{case['run_id']}") in links)
    else:
        numeric = None
        linked = (linked and before == "missing" and claim["data_id"] is None and claim["run_id"] is None
                  and claim["observed"] is None and claim["matches"] is None
                  and (node, "requires", f"d{claim['id']}") in links)
    data_missing = status == "missing" if status in {"missing", "match", "conflict"} else None
    missing = classify(spec.expected == "missing", data_missing)
    return dict(record=spec.key, claim_id=claim["id"], source_id=source, locator=claim["locator"],
                dataset=spec.dataset, data_id=claim["data_id"], run_id=claim["run_id"],
                metric=spec.metric, reported=spec.value, tolerance=spec.tolerance, unit=claim["unit"],
                expected=expected, observed=actual, expected_status=spec.expected, observed_status=status,
                before_run=before, numeric=numeric, missing=missing, graph_checked=linked,
                passed=linked and expected == actual and status == spec.expected)


def _requirement_result(spec, item, index, source, files, links):
    key, name, expected = spec
    present = files[name]["id"] if name in files else None
    status = item["status"]
    node = f"q{item['id']}"
    linked = (item["source_id"] == source and item["name"] == name and item["file"] == present
              and item["reason"] == f"{SOURCE} · C{index}" and (f"f{source}", "requires", node) in links
              and (not present or (node, "located", f"f{present}") in links))
    observed_missing = status == "missing" if status in {"missing", "present"} else None
    return dict(record=key, requirement_id=item["id"], source_id=source, locator=item["reason"],
                dataset=name, file_id=item["file"], expected_status=expected, observed_status=status,
                missing=classify(expected == "missing", observed_missing), graph_checked=linked,
                passed=linked and expected == status)


def run_benchmark(*, approved=False):
    """Require one explicit grant for the fixed seven-run synthetic suite."""
    _require(approved is True, "consent_required")
    documents = corpus()
    with _workspace() as directory:
        state, claim_ids, req_ids, before = _study(Path(directory) / "study.sqlite3", documents)
    files = {f["name"]: f for f in state["files"]}
    runs = {run["name"]: run for run in state["runs"]}
    claims = {c["id"]: c for c in state["claims"]}
    requirements = {r["id"]: r for r in state["requirements"]}
    links = {(e["source"], e["rel"], e["target"]) for e in state["graph"]["links"]}
    source = files[SOURCE]["id"]
    hashes = {name: sha256(data).hexdigest() for name, data in documents.items()}
    _require(hashes == {name: f["objects"]["original"] for name, f in files.items()}, "benchmark_originals")
    _require(len(state["runs"]) == len(CASES) and len(claims) == len(CLAIMS)
             and len(requirements) == len(REQUIREMENTS), "benchmark_count")
    cases = {case.name: _case_result(case, runs[case.name], files[case.name], links) for case in CASES}
    results = [_claim_result(c, claims[claim_ids[c.key]], i, source, cases.get(c.dataset), links,
                             before[claim_ids[c.key]]) for i, c in enumerate(CLAIMS, 2)]
    required = [_requirement_result(spec, requirements[req_ids[spec[0]]], i, source, files, links)
                for i, spec in enumerate(REQUIREMENTS, len(CLAIMS) + 2)]
    summary = dict(
        studies=1, runs=len(cases), files=len(files), claims=len(results), requirements=len(required),
        numeric=matrix(c["numeric"] for c in results if c["numeric"] is not None),
        missing_claim_data=matrix(c["missing"] for c in results),
        missing_requirements=matrix(r["missing"] for r in required),
        counterevidence=matrix(label for case in cases.values() for label in case["flag_scores"].values()),
        passed=all(row["passed"] for row in (*cases.values(), *results, *required)),
    )
    return dict(schema="verid-benchmark-1", version=__version__, origin="synthetic",
                summary=summary, files_sha256=hashes, recipe_sha256=state["recipe_sha256"],
                parser_sha256=files[SOURCE]["parser_sha256"], source_id=source, source=SOURCE,
                benchmark_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                cases=list(cases.values()), claims=results, requirements=required)


def _emit(value, stream):
    text = json.dumps(value, ensure_ascii=True, allow_nan=False, sort_keys=True, separators=(",", ":"))
    stream.buffer.write((text + "\n").encode("ascii"))


def main():
    cli = argparse.ArgumentParser(prog="benchmark.py", allow_abbrev=False,
                                  description="Run a disposable, offline Verid known-answer study.")
    cli.add_argument("--approve", action="store_true", required=True,
                     help="authorize imports and all seven fixed synthetic analyses once")
    cli.add_argument("--summary", action="store_true", help="emit only confusion matrices and totals")
    args = cli.parse_args()
    try:
        report = run_benchmark(approved=args.approve)
    except Problem as exc:
        _emit({"error": exc.code}, sys.stderr)
        return 2
    except Exception:
        _emit({"error": "benchmark_incomplete"}, sys.stderr)
        return 2
    _emit(report["summary"] if args.summary else report, sys.stdout)
    return 0 if report["summary"]["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
