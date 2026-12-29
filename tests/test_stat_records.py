"""Local statistical ledger. All study bytes below are synthetic."""
import json
import unittest
from pathlib import Path
from unittest.mock import patch

from verid.bundle import verify_bundle
from verid.column import POPULATION, SAMPLE, construct
from verid.ledger import Ledger, Problem, canonical, sha
from verid.service import initialize, perform
from .test_ledger import workspace
from .test_service import assert_closed, upload


class Statistics(unittest.TestCase):
    def setUp(self):
        tmp = workspace()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "study.db"
        self.sid = initialize(self.path, empty=True)
        self.raw = b"site,length\nA,18\nB,20\nC,22\n"
        self.file = self.add(self.raw)
        self.args = dict(consent=True, persist=True, file=self.file, column=2, unit="cm",
                         recipe=POPULATION, claimed="4")

    def state(self):
        return perform(self.path, "state", {"study": self.sid}, readonly=True)

    def act(self, op, **data):
        return perform(self.path, op, dict(study=self.sid, revision=self.state()["revision"], **data))

    def add(self, raw):
        return self.act("import", files=[upload("length.csv", raw, unit="cm")])["outcome"]["files"][0]

    def save(self, **changes):
        args = {**self.args, **changes}
        result = self.act("column", **args)
        return self.act("save-stat", **args, digest=result["digest"])["outcome"]["stat"]

    def test_lineage_disclosures_and_independent_reader(self):
        import runpy
        reader = runpy.run_path(str(Path(__file__).resolve().parents[1] / "verid" / "lineage_reader.py"))
        verify, ns, prov = reader["verify"], reader["V"], reader["P"]
        ids = [self.save(), self.save(recipe=SAMPLE)]
        frozen = self.path.read_bytes()
        tokens = set()
        for fields in ([], ["source"], ["numbers"], ["numbers", "source"]):
            args = dict(study=self.sid, revision=self.state()["revision"], stats=ids, fields=fields, consent=True)
            saved = perform(self.path, "lineage", args, readonly=True)
            tokens.add(saved["token"])
            raw = saved["raw"].encode()
            self.assertEqual(sha(raw), saved["digest"])
            report = verify(raw, saved["digest"])
            self.assertEqual(len(report["edges"]), 9)
            # Count explicit expanded facts only, without claiming RDF processing.
            graph = json.loads(raw)
            facts = sum(len(values) for entry in graph for key, values in entry.items() if key != "@id")
            self.assertEqual(facts, 27 + 3*("source" in fields) + 12*("numbers" in fields))
            self.assertEqual({row["@id"].split("#")[0] for row in graph}, {"urn:uuid:" + saved["token"]})
            if "source" not in fields:
                self.assertNotIn(sha(self.raw), saved["raw"])
            if "numbers" not in fields:
                self.assertNotRegex(saved["raw"], r'#(rows|unit|exact|stated|verdict|divisor|power)"')
            self.assertEqual(report["source"].get("sha256"), sha(self.raw) if "source" in fields else None)
            self.assertEqual(report["statistics"]["population"].get("exact"), "8/3" if "numbers" in fields else None)
            self.assertNotRegex(saved["raw"], r"length|site|csv|study|path|author|@context|packet")
            again = dict(args, token=saved["token"], expect=saved["digest"], stats=ids[::-1])
            self.assertEqual(perform(self.path, "lineage", again, readonly=True), saved)
        self.assertEqual(len(tokens), 4)
        self.assertEqual(self.path.read_bytes(), frozen)
        self.assertEqual(verify(raw)["external_digest"], "not supplied")
        with self.assertRaises(ValueError):
            verify(raw, "0"*64)
        for mutate in (
                lambda g: g.pop(),
                lambda g: g.__setitem__(7, g[4]),
                lambda g: g[4].update({prov+"wasDerivedFrom": [{"@id": g[6]["@id"]}]}),
                lambda g: g[0].update({"@context": "https://example.invalid/"}),
                lambda g: g[3].update({ns+"note": [{"@value": "omit"}]}),
                lambda g: g[3][ns+"exact"][0].update({"@value": "1e10000000"}),
                lambda g: g[3][ns+"exact"][0].update({"@value": "3"}),
                lambda g: g[4][ns+"verdict"][0].update({"@value": "match"})):
            graph = json.loads(raw)
            mutate(graph)
            other = canonical(graph)
            with self.assertRaises(ValueError):
                verify(other, sha(other))
        with self.assertRaises(ValueError):
            verify(raw.replace(b'"@value":"cm"', b'"@value":"cm","@value":"cm"'))

    def test_lineage_receiver_permissions_and_identity(self):
        import base64
        from verid.column import MEAN
        ids = [self.save(), self.save(recipe=MEAN, claimed="20")]
        blank = self.path.parent / "unopened.db"
        def inspect(**request):
            return perform(blank, "inspect-lineage", request, readonly=True)

        def original(raw):
            return [dict(suffix=".csv", data=base64.b64encode(raw).decode("ascii"))]

        for fields in ([], ["source"], ["numbers"], ["source", "numbers"]):
            doc = self.act("lineage", stats=ids, fields=fields, consent=True)
            args = dict(consent=True, digest=doc["digest"], raw=doc["raw"])
            report = inspect(**args, inputs=[])
            for key in ("source", "numbers"):
                self.assertEqual(report["disclosure"][key], "disclosed" if key in fields else "withheld")
            self.assertEqual(report["current_permission"], "unknown")
            self.assertEqual(report["original_replay"], "unavailable")
            with self.assertRaisesRegex(Problem, "consent_required"):
                inspect(**args, inputs=original(self.raw))
            if len(fields) < 2:
                with self.assertRaisesRegex(Problem, "lineage_incomplete"):
                    inspect(**args, inputs=original(self.raw), approve_original=True)
        with self.assertRaisesRegex(Problem, "source_mismatch"):
            inspect(**args, inputs=original(self.raw.replace(b"site", b"plot")), approve_original=True)
        with self.assertRaisesRegex(Problem, "anchor_mismatch"):
            inspect(**dict(args, digest="0"*64), inputs=[])
        verified = inspect(**args, inputs=original(self.raw), approve_original=True)
        self.assertEqual(verified["original_replay"], "both_reproduced")
        self.assertEqual(verified["statistics"]["population"]["verdict"], "conflict")
        # A plausible internally consistent rewrite passes structural checks only.
        changed = doc["raw"].replace('"8/3"', '"7/3"')
        self.assertNotEqual(changed, doc["raw"])
        args.update(raw=changed, digest=sha(changed.encode()))
        self.assertEqual(inspect(**args, inputs=[])["original_replay"], "unavailable")
        with self.assertRaisesRegex(Problem, "projection_mismatch"):
            inspect(**args, inputs=original(self.raw), approve_original=True)
        self.assertFalse(blank.exists())

    def test_dual_lineage_mixed_keys(self):
        from verid import fixtures
        from verid.column import MEAN
        pair = [self.save(recipe=MEAN, claimed="20"), self.save()]
        def book(keys, *, unit="cm", values=("18","22","20"), header="site"):
            rows = [("omit", k, v, "note") for k,v in zip(keys, values)]
            with patch.object(fixtures, "_HEADERS", ("memo", header, "span", "other")), patch.object(fixtures, "_ROWS", rows):
                raw = fixtures._workbook()
            fid = self.act("import", files=[upload("repeat.xlsx", raw, unit=unit)])["outcome"]["files"][0]
            return self.save(file=fid, column=3, recipe=SAMPLE, unit=unit, claimed="8")

        def preview(stat, keys):
            return self.act("lineage", stats=pair+[stat], fields=[], fields_b=[],
                            key_columns=keys, consent=True, approve_b=True)

        stat = book(["C","A","B"])
        doc = preview(stat, [1,2])
        self.assertEqual(doc["key_check"], "equal_set")
        self.assertNotRegex(doc["raw"], "key_check|equal_set|site|omit|memo|sha256|verdict")
        self.assertEqual(preview(stat, None)["key_check"], "unknown")
        for invalid in ([2,2], [1,3], [1,9], [True,2], [1]):
            with self.assertRaisesRegex(Problem, "lineage_key"):
                preview(stat, invalid)
        for keys, reason in [(["C","C","B"], "duplicate"), (["C","","B"], "empty"),
                             (["C","a","B"], "ambiguous"), (["C","D","B"], "set")]:
            bad = book(keys)
            with self.assertRaisesRegex(Problem, "lineage_key_"+reason):
                preview(bad, [1,2])
        bad = book(["C","A","B"], header="other_site")
        with self.assertRaisesRegex(Problem, "lineage_key"):
            preview(bad, [1,2])
        bad = book(["C","A","B"], unit="mm", header="site")
        with self.assertRaisesRegex(Problem, "lineage_unit"):
            preview(bad, [1,2])
        with self.assertRaisesRegex(Problem, "column_number"):
            book(["C","A","B"], values=("18","","20"))

    def test_dual_lineage_scope_and_replay(self):
        import base64
        from verid.column import MEAN
        from verid.impact import _table
        second = b"station,span,memo\nR,9,omit-one\nS,15,omit-two\nT,12,omit-three\n"
        def extra(name, raw, unit):
            f = self.act("import", files=[upload(name, raw, unit=unit)])["outcome"]["files"][0]
            return self.save(file=f, recipe=SAMPLE, unit=unit, claimed="8")

        a, b = self.save(recipe=MEAN, claimed="20"), self.save()
        c = extra("repeat.csv", second, "cm")
        fields = ["source", "numbers"]
        args = dict(stats=[a,b,c], consent=True, approve_b=True, fields=fields, fields_b=[])
        with patch("verid.impact._table", wraps=_table) as parser:
            preview = self.act("lineage", **args)
            self.assertEqual(parser.call_count, 2)
        blank = self.path.parent / "unused.db"
        def inspect(doc, slot=None, source=None):
            req = dict(raw=doc["raw"], digest=doc["digest"], consent=True, inputs=[])
            if source:
                req.update(approve_original=True, slot=slot,
                           inputs=[dict(suffix=".csv", data=base64.b64encode(source).decode())])
            return perform(blank, "inspect-lineage", req, readonly=True)

        groups = inspect(preview)["groups"]
        self.assertEqual([len(g["edges"]) for g in groups.values()], [9,5])
        self.assertNotIn(sha(second), preview["raw"])
        self.assertEqual(groups["B"]["disclosure"], dict(source="withheld", numbers="withheld"))
        self.assertEqual(inspect(preview, "A", self.raw)["original_replay"], "both_reproduced")
        with self.assertRaisesRegex(Problem, "lineage_incomplete"):
            inspect(preview, "B", second)
        with self.assertRaisesRegex(Problem, "consent_required"):
            self.act("lineage", **dict(args, approve_b=False))
        with self.assertRaisesRegex(Problem, "column_digest"):
            self.act("lineage", **dict(args, fields_b=fields, token=preview["token"],
                                       token_b=preview["token_b"], expect=preview["digest"]))
        doc = self.act("lineage", **dict(args, fields_b=fields))
        with self.assertRaisesRegex(Problem, "source_mismatch"):
            inspect(doc, "B", self.raw)
        with self.assertRaisesRegex(Problem, "consent_required"):
            inspect(doc, None, second)
        report = inspect(doc, "B", second)
        self.assertEqual(report["original_replay"], "one_reproduced")
        self.assertEqual(report["statistics"]["sample"]["exact"], "9")
        self.assertEqual(report["statistics"]["sample"]["verdict"], "conflict")
        self.assertFalse(blank.exists())
        other = extra("different.csv", second.replace(b"span", b"time"), "s")
        with self.assertRaisesRegex(Problem, "lineage_unit"):
            self.act("lineage", **dict(args, stats=[a,b,other]))
        with self.assertRaisesRegex(Problem, "same_original"):
            self.act("lineage", **dict(args, stats=[a,b,b]))
        self.act("toggle-stat", stat=c, enabled=False, reason="end B")
        with self.assertRaisesRegex(Problem, "source_mismatch"):
            self.act("lineage", **args)

    def test_lineage_stale_or_unapproved(self):
        ids = [self.save(), self.save(recipe=SAMPLE)]
        args = dict(stats=ids, consent=True, fields=[])
        preview = self.act("lineage", **args)
        for change in (dict(consent=False), dict(fields=["values"]), dict(fields=["source"]*2),
                       dict(stats=ids[:1]*2), dict(stats=[ids[0], 9999]),
                       dict(token=preview["token"], expect=preview["digest"], fields=["numbers"])):
            with self.assertRaises(Problem):
                self.act("lineage", **{**args, **change})
        revision = self.state()["revision"]
        self.act("toggle-stat", stat=ids[0], enabled=False, reason="synthetic withdrawal")
        with self.assertRaisesRegex(Problem, "revision_changed"):
            perform(self.path, "lineage", dict(args, revision=revision, study=self.sid,
                                              token=preview["token"], expect=preview["digest"]), readonly=True)
        with self.assertRaisesRegex(Problem, "source_mismatch"):
            self.act("lineage", **args)
        self.act("toggle-stat", stat=ids[0], enabled=True, reason="fresh review")
        self.add(self.raw.replace(b"22", b"25"))
        with self.assertRaisesRegex(Problem, "source_mismatch"):
            self.act("lineage", **args)

    def check_orders(self, result, left, right):
        # Independent oracle: pairwise squared distances instead of centering.
        from fractions import Fraction
        from itertools import permutations
        actions = ("remove", "paired", "add")
        paths = result["order_check"]["paths"]
        self.assertEqual([tuple(s["action"] for s in p) for p in paths], list(permutations(actions)))
        for steps in paths:
            rows = left.copy()
            last = Fraction(result["original"]["value"])
            for step in steps:
                if step["action"] == "remove":
                    for k in left.keys() - right.keys():
                        del rows[k]
                elif step["action"] == "paired":
                    rows.update({k: right[k] for k in left.keys() & right.keys()})
                else:
                    rows.update({k: right[k] for k in right.keys() - left.keys()})
                n = len(rows)
                divisor = n - int(result["recipe"] == SAMPLE)
                self.assertEqual((step["n"], step["divisor"]), (n, divisor))
                values = list(rows.values())
                if result["recipe"] in (POPULATION, SAMPLE):
                    value = Fraction(sum((x-y)**2 for x in values for y in values), 2*n*divisor)
                else:
                    value = Fraction(sum(values), n)
                self.assertEqual((step["value"], step["delta"]), (str(value), str(value-last)))
                last = value
            self.assertEqual(rows, right)
            self.assertEqual(sum(Fraction(s["delta"]) for s in steps), Fraction(result["delta"]))
        self.assertEqual(result["order_check"]["total"], result["delta"])

    def test_cohort(self):
        z = self.save(claimed="8/3")
        sample = self.save(recipe=SAMPLE)
        mean = self.save(recipe="arithmetic-mean/exact-1", claimed="20")
        raw = b"site,length\nC,20\nA,18\nD,22\n"
        f = self.add(raw)
        before = self.path.read_bytes()
        args = dict(stat=z, current=f, consent=True)
        self.assertNotIn("cohort", self.act("impact", **args))
        r = self.act("impact", **args, also=[sample, mean], key_column=1)
        a, b, c = r["results"]
        for item in (a, b, c):
            self.check_orders(item, dict(A=18, B=20, C=22), dict(C=20, A=18, D=22))
        self.assertEqual(a["order_check"]["paths"][-1][1]["delta"], "-3/4")
        self.assertEqual(a["source_digests"], [sha(self.raw), sha(raw)])
        self.assertEqual(a["delta"], "0")
        self.assertEqual(a["cohort"], dict(n=2, divisor=2, reason=None, pinned="4",
                         current="1", remove="4/3", paired="-3", add="5/3"))
        self.assertEqual((b["cohort"]["divisor"], b["cohort"]["paired"]), (1, "-6"))
        self.assertEqual((c["cohort"]["paired"], c["delta"]), ("-1", "0"))
        self.assertEqual(self.path.read_bytes(), before)
        for raw, reason in [(b"X,2\nY,3\n", "no_overlap"), (b"A,2\nX,3\n", "sample")]:
            f = self.add(b"site,length\n" + raw)
            r = self.act("impact", stat=sample, current=f, consent=True, key_column=1)
            self.assertEqual(r["cohort"]["reason"], reason)
            self.assertNotIn("order_check", r)
            self.assertIsNotNone(r["trial"])
        f = self.add(b"site,length\nA,\nB,NA\nC,0\n")
        r = self.act("impact", stat=z, current=f, consent=True, key_column=1)
        self.assertEqual(r["invalid_rows"], {"blank": [2], "unsupported": [3]})
        self.assertIsNone(r["trial"])
        for field in ("cohort", "review_sha256"):
            self.assertNotIn(field, r)

    def test_impact(self):
        z = self.save(claimed="8/3")
        self.act("toggle-stat", stat=z, enabled=False, reason="withdraw")
        f = self.add(b"site,length\nC,22\nB,20\nA,18\n")
        before = self.path.read_bytes()
        with self.assertRaises(Problem):
            self.act("impact", stat=z, current=f)
        r = self.act("impact", stat=z, current=f, consent=True)
        self.assertTrue(r["withdrawn"])
        self.assertEqual((r["delta"], r["changed_rows"]), ("0", [2, 4]))
        self.assertEqual(before, self.path.read_bytes())
        g = self.add(self.raw.replace(b"22", b"24"))
        with self.assertRaises(Problem):
            self.act("impact", stat=z, current=f, consent=True)
        r = self.act("impact", stat=z, current=g, consent=True)
        self.assertEqual((r["trial"]["value"], r["trial"]["verdict"], r["delta"]), ("56/9", "conflict", "32/9"))
        self.assertEqual(r["changed_rows"], [4])
        self.assertNotIn("length", json.dumps(r))
        self.assertEqual(self.state()["statistics"][0]["status"], "withdrawn")

    def test_impact_boundaries(self):
        z = self.save(recipe=SAMPLE)
        for code, unit, raw in [
            ("unit", "m", self.raw+b"D,20\n"), ("missing", "cm", b"site,length\nA,18\n"),
            ("header", "cm", self.raw.replace(b"length", b"width")),
            ("number", "cm", self.raw.replace(b"22", b"NA")),
            ("unknown", "unknown", self.raw+b"D,24\n"),
        ]:
            f = self.act("import", files=[upload("length.csv", raw, unit=unit)])["outcome"]["files"][0]
            r = self.act("impact", stat=z, current=f, consent=True, assume_unit=code != "unknown")
            self.assertEqual(r["blocked"], code)
            self.assertIsNone(r["trial"])
        r = self.act("impact", stat=z, current=f, consent=True, assume_unit=True)
        self.assertEqual((r["extra_positions"], r["trial"]["divisor"], r["trial"]["value"]), (1, 3, "20/3"))

    def test_pair_scope(self):
        z = self.save(claimed="8/3")
        b = self.act("create", name="B")["outcome"]["created"]
        g = perform(self.path, "import", dict(study=b, revision=b,
                    files=[upload("length.csv", self.raw, unit="cm")]))["outcome"]["files"][0]
        self.act("toggle-stat", stat=z, enabled=False, reason="retired")
        f = self.add(b"site,length\nC,18\nB,20\nA,22\n")
        frozen = self.path.read_bytes()
        args = dict(stat=z, current=f, consent=True, key_column=1)
        for fields in (dict(current=g), dict(target=g), dict(consent=False), dict(key_column=True), dict(key_column=0)):
            with self.assertRaises(Problem):
                self.act("impact", **{**args, **fields})
        r = self.act("impact", **args)
        self.assertTrue(r["withdrawn"])
        self.assertEqual((r["delta"], r["changed_rows"]), ("0", []))
        self.assertEqual(r["mapping"]["changed"], [[2, 4], [4, 2]])
        self.assertEqual(self.path.read_bytes(), frozen)
        f = self.add(b"site,length\nC,22\nD,26\n")
        self.assertEqual(self.act("impact", stat=z, current=f, consent=True)["blocked"], "missing")
        r = self.act("impact", **{**args, "current": f})
        self.assertEqual(r["mapping"], dict(pairs=[[4, 2]], added=[3], removed=[2, 3], changed=[], reason=None))
        self.assertEqual((r["delta"], r["trial"]["n"]), ("4/3", 2))

    def test_pair_uncertain(self):
        z = self.save()
        for key, reason in [(b"A", "duplicate"), (b"", "empty"), (b"b", "ambiguous"), (b" A", "ambiguous")]:
            fid = self.add(self.raw.replace(b"C,22", key+b",22"))
            r = self.act("impact", stat=z, current=fid, consent=True, key_column=1)
            self.assertEqual(r["mapping"]["reason"], reason)
            self.assertNotIn("pairs", r["mapping"])
            self.assertEqual(r["delta"], "0")
        for k in (2, 3):
            r = self.act("impact", stat=z, current=fid, consent=True, key_column=k)
            self.assertEqual(r["mapping"]["reason"], "key_header")

    def test_pair_workbook(self):
        from verid import fixtures

        def workbook(keys, numbers):
            rows = [(k, "private-note", str(v), "omit") for k, v in zip(keys, numbers)]
            with patch.object(fixtures, "_HEADERS", ("id", "memo", "length", "other")), \
                    patch.object(fixtures, "_ROWS", rows):
                raw = fixtures._workbook()
            return self.act("import", files=[upload("observations.xlsx", raw, unit="cm")])["outcome"]["files"][0]

        old = workbook(["001", "1", "sample-C"], [10, 14, 18])
        z = self.save(file=old, column=3, recipe=SAMPLE, claimed="16")
        duplicate = workbook(["001", "001", "sample-C"], [10, 16, 18])
        other = self.save(file=duplicate, column=3, recipe=SAMPLE)
        current = workbook(["sample-C", "001", "1", "new"], [18, 10, 14, 22])
        r = self.act("impact", stat=z, current=current, consent=True, key_column=1)
        self.assertEqual(r["mapping"]["pairs"], [[2, 3], [3, 4], [4, 2]])
        self.assertEqual((r["mapping"]["added"], r["mapping"]["changed"]), ([5], []))
        self.assertEqual((r["trial"]["value"], r["trial"]["divisor"]), ("80/3", 3))
        self.assertEqual((r["cohort"]["paired"], r["cohort"]["add"]), ("0", "32/3"))
        self.assertNotRegex(json.dumps(r), 'sample-C|private-note|"001"')
        m = self.act("impact", stat=other, current=current, consent=True, key_column=1)["mapping"]
        self.assertEqual(m, dict(reason="duplicate", first=2, row=3, source="pinned"))
        self.assertFalse(r["order_check"]["sensitive"])
        replacement = workbook(["sample-C", "001", "new"], [30, 10, 17])
        changed = self.act("impact", stat=z, current=replacement, consent=True, key_column=1)
        self.check_orders(changed, {"001": 10, "1": 14, "sample-C": 18},
                          {"sample-C": 30, "001": 10, "new": 17})
        self.assertIn("paired", changed["order_check"]["sensitive"])
        one = workbook(["001"], [10])
        self.assertEqual(self.act("impact", stat=z, current=one, consent=True, key_column=1)["blocked"], "sample")

    def test_review_history(self):
        from verid.impact import verify_review
        z = self.save(claimed="8/3")
        revised = b"site,length\nC,26\nA,18\nB,20\n"
        target = self.add(revised)
        self.act("select", file=self.file, reason="keep original active")
        args = dict(stat=z, current=self.file, target=target, key_column=1, consent=True)
        before = self.path.read_bytes()
        review = self.act("impact", **args)
        self.assertNotIn("review", review)
        digest = review["review_sha256"]
        with self.assertRaises(Problem):
            self.act("impact", **args, expect="0"*64, download_review=True)
        raw = self.act("impact", **args, expect=digest, preview_review=True)["review"].encode()
        self.assertEqual(before, self.path.read_bytes())
        self.assertNotRegex(raw.decode(), 'site|length|"A"|study|revision')
        inputs = [(".csv", self.raw), (".csv", revised)]
        result = verify_review(raw, digest, inputs)
        self.assertEqual(result["mapping"]["changed"], [[4, 2]])
        self.assertEqual(result["delta"], "80/9")
        for key, value in (("delta", "0"), ("mapping", None), ("note", "private"), ("column", True)):
            edited = canonical({**json.loads(raw), key: value})
            with self.assertRaises(Problem):
                verify_review(edited, sha(edited), inputs)
        with self.assertRaises(Problem):
            verify_review(raw, digest, inputs[::-1])
        other = self.act("import", files=[upload("different.csv", revised, unit="cm")])["outcome"]["files"][0]
        with self.assertRaises(Problem):
            self.act("impact", **{**args, "target": other})
        self.act("toggle-stat", stat=z, enabled=False, reason="retired")
        denied = self.act("impact", **args, expect=digest, download_review=True)
        self.assertTrue(denied["withdrawn"])
        self.assertNotIn("review", denied)
        self.assertNotIn("review_sha256", denied)

    def test_receive_impact_without_opening_ledger(self):
        from base64 import b64encode
        z = self.save(claimed="8/3")
        revised = b"site,length\nC,26\nA,18\nB,20\n"
        current = self.add(revised)
        options = dict(stat=z, current=current, consent=True, key_column=1)
        digest = self.act("impact", **options)["review_sha256"]
        raw = self.act("impact", **options, preview_review=True, expect=digest)["review"]
        inputs = [dict(suffix=".csv", data=b64encode(s).decode("ascii")) for s in (self.raw, revised)]
        missing = self.path.parent / "unopened.db"

        def receive(**options):
            request = dict(raw=raw, inputs=inputs, digest=digest, consent=True)
            request.update(options)
            return perform(missing, "inspect-impact", request, readonly=True)

        with patch("verid.service.prepare", side_effect=AssertionError("parser started before source validation")):
            for change in (dict(consent=False), dict(consent=1), dict(raw=raw+" "),
                           dict(inputs=inputs[:1]), dict(inputs=inputs[::-1]), dict(inputs=inputs[:1]*2),
                           dict(inputs=[inputs[0], dict(inputs[1], data="???")]),
                           dict(inputs=[inputs[0], dict(inputs[1], name="extra.csv")])):
                with self.assertRaises(Problem):
                    receive(**change)
        r = receive()
        self.assertEqual((r["delta"], r["versions"], r["mapping"]["changed"]), ("80/9", [1, 2], [[4, 2]]))
        self.assertFalse(r["ledger_checked"] or r["identity_checked"] or r["units_checked"])
        self.assertNotRegex(json.dumps(r), r"site|length|\\.csv")
        self.assertEqual(r["current_status"], "unknown")
        self.assertTrue(r["report_linkable"])
        self.assertFalse(r["withdrawal_checked"] or r["version_labels_checked"])
        altered = json.loads(raw)
        altered["sources"][1]["parser"] = "0"*64
        mismatch = canonical(altered)
        with patch("verid.service.prepare", side_effect=AssertionError("incompatible parser started")):
            with self.assertRaisesRegex(Problem, "review_parser_mismatch"):
                receive(raw=mismatch.decode(), digest=sha(mismatch))
        self.act("toggle-stat", stat=z, enabled=False, reason="withdraw after download")
        self.add(self.raw.replace(b"22", b"27"))
        after = self.path.read_bytes()
        self.assertEqual(receive(), r)
        self.assertEqual(self.path.read_bytes(), after)
        self.assertEqual(self.state()["statistics"][0]["status"], "withdrawn")
        self.assertFalse(missing.exists())

    def test_never_joint(self):
        left = self.save(claimed="8/3")
        self.act("toggle-stat", stat=left, enabled=False, reason="before second source")
        b = self.act("import", files=[upload("meter.csv", self.raw, unit="cm")])["outcome"]["files"][0]
        right = self.save(file=b, claimed="8/3")
        r = self.act("reconcile", left=left, right=right, consent=True, key_column=1)
        self.assertEqual(r["history"]["windows"], [])
        self.assertFalse(r["history"]["joint"])
        self.assertEqual(r["delta"], "0")
        self.assertNotIn("review_sha256", r)

    def test_pair_history(self):
        def second(data):
            return self.act("import", files=[upload("gauge.csv", data, unit="cm")])["outcome"]["files"][0]
        left = self.save(claimed="8/3")
        b = second(b"site,length\nC,22\nB,20\nA,18\n")
        right = self.save(file=b, claimed="3")
        args = dict(left=left, right=right, consent=True, key_column=1)
        result = self.act("reconcile", **args)
        original = result["review_sha256"]
        self.assertEqual(result["history"]["windows"], [dict(start=right, stop=None)])
        self.assertEqual(result["history"]["sources"][1]["pinned_verdict"], "conflict")
        self.assertNotIn("review_sha256", self.act("reconcile", **args, prior_review="a"*64))
        with self.assertRaisesRegex(Problem, "consent_required"):
            self.act("reconcile", **args, prior_review="a"*64, preview_review=True, expect=original)
        with self.assertRaisesRegex(Problem, "bad_request"):
            self.act("reconcile", **args, prior_review="")
        args.update(prior_review=original)
        a2 = self.add(b"site,length\nA,18\nB,21\nC,22\n")
        second(b"site,length\nA,22\nB,21\nC,19\n")
        self.add(b"site,length\nA,19\nB,20\nC,21\n")
        b3 = second(b"site,length\nA,21\nB,22\nC,24\n")
        self.act("select", file=self.file, reason="private marker")
        self.act("toggle-stat", stat=right, enabled=False, reason="private marker")
        self.act("select", file=b, reason="back")
        before = self.path.read_bytes()
        hist = self.act("reconcile", **args)["history"]
        self.assertEqual(hist["prior"], "same_content")
        self.assertFalse(hist["joint"])
        self.assertTrue(hist["sources"][1]["withdrawn"])
        self.assertEqual(hist["windows"], [dict(start=right, stop=a2)])
        self.assertNotIn("private marker", json.dumps(hist))
        self.assertIn(b3, [c["active"] for c in hist["changes"]])
        self.assertEqual(before, self.path.read_bytes())
        resumed = self.act("toggle-stat", stat=right, enabled=True, reason="again")["outcome"]["event"]
        r = self.act("reconcile", **args)
        self.assertEqual(r["history"]["windows"][-1], dict(start=resumed, stop=None))
        self.assertTrue(r["history"]["joint"])
        self.assertEqual(r["review_sha256"], original)
        self.assertNotIn("history", json.loads(self.act("reconcile", **args, preview_review=True,
                                                        expect=original)["review"]))

    def test_calibration_timeline(self):
        from verid.measurement import HEADER
        def add(name, content):
            return self.act("import", files=[upload(name, content, unit="cm")])["outcome"]["files"][0]
        left = self.save(claimed="8/3")
        raw = b"site,length\nA,18\nB,20\nC,23\n"
        g = add("second.csv", raw)
        right = self.save(file=g, claimed="4")
        args = dict(left=left, right=right, consent=True, key_column=1)
        both = self.act("reconcile", **args)
        first = (HEADER + "\nleft," + sha(self.raw) + ",1,cm,2026-01-01,2026-01-01,2026-01-03,1,1,0\n"
                 + "right," + sha(raw) + ",1,cm,2026-01-03,2026-01-01,2026-01-03,1,1.1,0.1\n")
        prior = self.act("reconcile", **args, expect=both["review_sha256"], include_originals=True,
                         calibration=first, lab="preview")["digest"]
        def record(text):
            return add("reference.csv", text.encode())
        a = record(first)
        b = record(first.replace("1.1,0.1", "1.2,0.1").replace("01-03,2026", "01-04,2026"))
        c = record(first.replace(",1,cm", ",2,cm"))
        d = record(first.split("right,")[0])
        with self.assertRaisesRegex(Problem, "consent_required"):
            self.act("reconcile", **args, calibration_file=d)
        args.update(approve_calibrations=True, prior_package=prior)
        with self.assertRaisesRegex(Problem, "calibration_binding"):
            self.act("reconcile", **args, calibration_file=a)
        with self.assertRaisesRegex(Problem, "calibration_binding"):
            self.act("reconcile", **args, calibration_file=g)
        with self.assertRaisesRegex(Problem, "consent_required"):
            self.act("reconcile", **args, calibration_file=d, preview_review=True)
        before = self.path.read_bytes()
        r = self.act("reconcile", **args, calibration_file=d)
        self.assertEqual(r["delta"], both["delta"])
        self.assertNotIn("review_sha256", r)
        timeline = r["history"]["calibrations"]
        self.assertEqual(timeline["prior_matches"], [a])
        self.assertEqual([x["status"] for x in timeline["records"]],
                         ["within_limits", "warning", "calibration_binding", "calibration_missing"])
        self.assertEqual(timeline["records"][1]["checks"][1]["issues"], ["outside_window", "outside_tolerance"])
        self.assertEqual(timeline["records"][1]["changed_dates"], ["right"])
        self.assertEqual([x["file"] for x in timeline["intervals"][-4:]], [a, b, c, d])
        self.assertEqual(self.path.read_bytes(), before)
        self.act("select", file=a, reason="back")
        self.act("toggle-stat", stat=right, enabled=False, reason="pause")
        self.act("toggle-stat", stat=right, enabled=True, reason="resume")
        self.add(b"site,length\nA,19\nB,21\nC,23\n")
        later = self.act("reconcile", **args, calibration_file=a)["history"]["calibrations"]
        self.assertEqual([i["joint"] for i in later["intervals"][-4:]], [True, False, True, False])
        self.assertEqual(later["prior_matches"], [a])
        self.assertEqual(later["status"], "within_limits")
        self.assertFalse(later["correction_applied"])
        other = self.act("create", name="B synthetic")["outcome"]["created"]
        foreign = perform(self.path, "import", dict(study=other, revision=other,
                          files=[upload("reference.csv", first.encode(), unit="cm")]))["outcome"]["files"][0]
        with self.assertRaisesRegex(Problem, "not_found"):
            self.act("reconcile", **args, calibration_file=foreign)
        self.assertEqual(self.act("reconcile", **args, calibration_file=a)["history"]["calibrations"], later)

    def branch_case(self):
        from verid.measurement import HEADER

        def add(name, raw):
            return self.act("import", files=[upload(name, raw, unit="cm")])["outcome"]["files"][0]

        a = self.save(claimed="8/3")
        other = b"site,length\nA,20\nB,23\nC,26\n"
        right = self.save(file=add("ruler.csv", other), claimed="6")

        def cal(raw, v, end):
            return (HEADER + f"\nleft,{sha(raw)},{v},cm,2026-01-02,2026-01-01,2026-01-0{end},1,1,0\n"
                    + f"right,{sha(other)},1,cm,2026-01-02,2026-01-01,2026-01-03,1,1,0\n")

        common = dict(right=right, consent=True, key_column=1)
        anchor = self.act("reconcile", left=a, **common)["review_sha256"]
        first = dict(common, left=a, expect=anchor, calibration=cal(self.raw, 1, 3), include_originals=True)
        preview = self.act("reconcile", **first, lab="preview")
        root = self.act("reconcile", **first, lab="download", approve_lab=True,
                        lab_digest=preview["digest"])["raw"].encode()
        add("cal.csv", first["calibration"].encode())
        artifacts = {"A": root}

        def renew(parent, child, old, new, text, mode):
            fid = add("cal.csv", text.encode())
            args = dict(common, left=new, calibration_file=fid, approve_renewal=True,
                        approve_calibrations=True, include_originals=True,
                        baseline=dict(left=old, right=right, conversion=None, digest=sha(artifacts[parent])))
            preview = self.act("reconcile", **args, lab="preview")
            result = self.act("reconcile", **args, lab="download", approve_lab=True, reviewed_changes=True,
                              renewal_digest=preview["renewal_digest"], lab_digest=preview["digest"], link_mode=mode)
            artifacts[child] = result["raw"].encode()
            artifacts[parent + child] = result["link"]["raw"].encode()

        changed = b"site,length\nC,24\nA,18\nB,20\n"
        b = self.save(file=self.add(changed), claimed="56/9")
        renew("A", "B", a, b, cal(changed, 2, 1), "minimal")
        self.act("toggle-stat", stat=a, enabled=False, reason="recheck")
        self.act("toggle-stat", stat=a, enabled=True, reason="restored")
        renew("A", "C", a, b, cal(changed, 2, 4), "local")
        self.act("toggle-stat", stat=b, enabled=False, reason="replaced")
        third = b"site,length\nA,19\nB,20\nC,21\n"
        d = self.save(file=self.add(third), claimed="2/3")
        renew("C", "D", b, d, cal(third, 3, 4), "local")
        return artifacts

    def test_branch_tree(self):
        from verid.measurement import check_tree
        files = self.branch_case()
        before = self.path.read_bytes()
        items = [files[k] for k in ("CD", "AB", "AC")]
        packages = [files[k] for k in "ABCD"]

        def check(edges, selected=()):
            return check_tree(edges, [sha(e) for e in reversed(edges)], selected, approved=True)

        bare = check(items)
        self.assertEqual((bare["forks"], bare["replayed"]), (1, 0))
        self.assertEqual(bare, check(items[::-1]))
        self.assertTrue(all(row["delta"] is None for row in bare["rows"]))
        partial = check(items, packages[1:])
        self.assertEqual([r["delta_change"] for r in partial["rows"] if r["delta_change"]], ["50/9"])
        full = check(items, packages)
        nodes = {r["node"]["package"]: r for r in full["rows"]}
        a, b, c, d = [nodes[sha(p)] for p in packages]
        self.assertEqual([r["delta"] for r in (a, b, c, d)], ["10/3", "-2/9", "-2/9", "16/3"])
        self.assertNotEqual(b["warnings"], c["warnings"])
        self.assertIsNone(b["incoming"]["snapshot"])
        self.assertEqual(len(c["incoming"]["snapshot"]["parent_claims"][0]["toggles"]), 2)
        self.assertTrue(d["incoming"]["snapshot"]["parent_claims"][0]["withdrawn"])
        with self.assertRaisesRegex(Problem, "consent_required"):
            check_tree(items, list(map(sha, items)), packages)
        with self.assertRaisesRegex(Problem, "tree_disconnected"):
            check(items[:2])
        with self.assertRaisesRegex(Problem, "tree_package"):
            check(items, [b"unrelated"])
        ac = json.loads(files["AC"])["edge"]
        with self.assertRaisesRegex(Problem, "tree_duplicate"):
            check(items + [canonical(ac)])
        with self.assertRaisesRegex(Problem, "tree_cycle"):
            check([canonical(dict(ac, parent=ac["child"], child=ac["parent"])), canonical(ac)])
        with self.assertRaisesRegex(Problem, "tree_merge"):
            check(items + [canonical(dict(ac, parent=json.loads(files["AB"])["child"]))])
        ac["parent"]["sources"][0]["version"] += 1
        with self.assertRaisesRegex(Problem, "tree_conflict"):
            check(items[:2] + [canonical(ac)])
        self.assertEqual(before, self.path.read_bytes())

    def test_renewal(self):
        from verid.measurement import HEADER, verify_lab
        def add(name, raw):
            return self.act("import", files=[upload(name, raw, unit="cm")])["outcome"]["files"][0]
        left = self.save(claimed="8/3")
        source = b"site,length\nC,22\nB,21\nA,18\n"
        right = self.save(file=add("replica.csv", source), claimed="26/9")
        cal = (HEADER + "\nleft," + sha(self.raw) + ",1,cm,2026-01-02,2026-01-01,2026-01-03,1,1,0\n"
               + "right," + sha(source) + ",1,cm,2026-01-02,2026-01-01,2026-01-03,1,1,0\n")
        args = dict(left=left, right=right, consent=True, key_column=1)
        digest = self.act("reconcile", **args)["review_sha256"]
        preview = self.act("reconcile", **args, expect=digest, calibration=cal, include_originals=True, lab="preview")
        old = self.act("reconcile", **args, expect=digest, calibration=cal, include_originals=True,
                       lab="download", approve_lab=True, lab_digest=preview["digest"])["raw"].encode()
        fid = add("checks.csv", cal.encode())
        baseline = dict(left=left, right=right, conversion=None, digest=sha(old))
        args.update(calibration_file=fid, baseline=baseline, approve_calibrations=True,
                    approve_renewal=True, include_originals=True, lab="preview")
        with self.assertRaisesRegex(Problem, "renewal_unchanged"):
            self.act("reconcile", **args)
        revised = b"site,length\nA,18\nB,20\nC,24\n"
        args["left"] = self.save(file=self.add(revised), claimed="56/9")
        with self.assertRaisesRegex(Problem, "calibration_binding"):
            self.act("reconcile", **args)
        args["calibration_file"] = add("checks.csv", cal.replace(sha(self.raw)+",1", sha(revised)+",2").encode())
        before = self.path.read_bytes()
        summary = self.act("reconcile", **args)
        self.assertEqual(summary["changes"]["delta_change"], "-32/9")
        self.assertNotIn("raw", summary)
        with self.assertRaisesRegex(Problem, "renewal_anchor"):
            self.act("reconcile", **dict(args, baseline=dict(baseline, digest="0"*64)))
        args.update(lab="download", approve_lab=True, lab_digest=summary["digest"],
                    renewal_digest=summary["renewal_digest"])
        with self.assertRaisesRegex(Problem, "consent_required"):
            self.act("reconcile", **args)
        args["reviewed_changes"] = True
        with self.assertRaisesRegex(Problem, "consent_required"):
            self.act("reconcile", **dict(args, renewal_digest="a"*64))
        from verid.measurement import check_link
        default = self.act("reconcile", **args)
        self.assertNotIn("link", default)
        fresh = default["raw"].encode()
        for mode in ("local", "minimal"):
            linked = self.act("reconcile", **args, link_mode=mode)
            self.assertEqual(linked["raw"].encode(), fresh)
            raw = linked["link"]["raw"].encode()
            doc = json.loads(raw)
            self.assertEqual("through" in doc, mode == "local")
            self.assertNotIn(b"originals", raw)
            self.assertEqual(check_link(raw, sha(raw))["missing"], ["parent", "child"])
            self.assertEqual(check_link(raw, sha(raw), child=fresh, approved=True)["missing"], ["parent"])
            checked = check_link(raw, sha(raw), old, fresh, approved=True)
            self.assertEqual(checked["changes"]["delta_change"], "-32/9")
            with self.assertRaisesRegex(Problem, "consent_required"):
                check_link(raw, sha(raw), old)
            with self.assertRaisesRegex(Problem, "link_parent"):
                check_link(raw, sha(raw), fresh, old, approved=True)
            edge = doc.get("edge", doc)
            edge["parent"]["sources"][0]["version"] += 1
            changed = canonical(doc)
            with self.assertRaisesRegex(Problem, "anchor_mismatch"):
                check_link(changed, sha(raw))
            with self.assertRaisesRegex(Problem, "link_binding"):
                check_link(changed, sha(changed), old, fresh, approved=True)
            edge["package_format"] = "unknown"
            changed = canonical(doc)
            with self.assertRaisesRegex(Problem, "link_version"):
                check_link(changed, sha(changed))
        self.assertEqual(verify_lab(old, sha(old), approved=True)["delta"], "2/9")
        self.assertEqual(verify_lab(fresh, summary["digest"], approved=True)["delta"], "-10/3")
        self.assertEqual(before, self.path.read_bytes())
        self.act("toggle-stat", stat=right, enabled=False, reason="withdraw")
        with self.assertRaisesRegex(Problem, "consent_required"):
            self.act("reconcile", **args)
        self.act("toggle-stat", stat=right, enabled=True, reason="restore")
        with self.assertRaisesRegex(Problem, "consent_required"):
            self.act("reconcile", **args)
        # Calibration alone produces a new node even when the reported numbers stay fixed.
        from verid.measurement import check_chain
        from verid.__main__ import execute, parser
        cal2 = cal.replace(sha(self.raw)+",1", sha(revised)+",2").replace("01-03", "01-04")
        args.update(calibration_file=add("checks.csv", cal2.encode()), lab="preview",
                    baseline=dict(baseline, left=args["left"], digest=sha(fresh)))
        next_preview = self.act("reconcile", **args)
        args.update(lab="download", renewal_digest=next_preview["renewal_digest"],
                    lab_digest=next_preview["digest"], link_mode="local")
        final = self.act("reconcile", **args)
        last = final["link"]["raw"].encode()
        last_package = final["raw"].encode()
        self.assertNotEqual(sha(fresh), sha(last_package))
        self.assertEqual(check_link(last, sha(last), fresh, last_package, approved=True)["changes"]["delta_change"], "0")
        items = [(raw, sha(raw)), (last, sha(last))]
        self.assertEqual(check_chain(items)["packages"], [sha(old), sha(fresh), sha(last_package)])
        self.assertEqual(check_chain(items[::-1])["mismatch_at"], 2)
        options = ["check-chain", "--approve"]
        for i, (content, digest) in enumerate(items):
            path = self.path.parent / f"edge{i}.json"
            path.write_bytes(content)
            options.extend(["--edge", str(path), digest])
        self.assertEqual(execute(parser().parse_args(options)), check_chain(items))
        with self.assertRaisesRegex(Problem, "link_mismatch_at_3"):
            execute(parser().parse_args(options + options[-3:]))

    def test_standalone_brief(self):
        import subprocess
        import sys
        tool = Path(__file__).resolve().parents[1] / "tools" / "check-brief.py"
        first = self.path.with_name("a.json")
        second = self.path.with_name("b.json")
        first.write_bytes(canonical(dict(format="verid-measurement-brief/1", flags=dict(rows_differ=False))))
        command = [sys.executable, "-I", "-S", "-B", str(tool), str(first), "--approve",
                   "--expect-sha256", sha(first.read_bytes()), "--compare-brief", str(second)]

        def run(data):
            second.write_bytes(data)
            return subprocess.run(command + [sha(data)], cwd=self.path.parent, capture_output=True)

        other = canonical(dict(format="verid-measurement-brief/1", flags=dict(rows_differ=True, statistic_differs=False)))
        result = run(other)
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["added"], ["statistic_differs"])
        self.assertEqual(report["conflicts"], ["rows_differ"])
        self.assertEqual(report["withheld"], ["calibration_warning"])
        self.assertFalse(report["replayed"] or report["permission_verified"] or report["origin_verified"])
        for invalid in (b'1', b'true,"rows_differ":true', b'true,"memo":"synthetic"'):
            rejected = run(other.replace(b"true", invalid))
            self.assertNotEqual(rejected.returncode, 0)
            self.assertFalse(rejected.stdout)

    def test_minimal_review(self):
        import io
        import zipfile
        from verid import fixtures
        from verid.measurement import HEADER, check_brief
        # Different row values, same variance. Unused cells and OOXML metadata are private.
        rows = [(k, "synthetic-path/lab", str(v), "unused-marker") for k, v in zip("CAB", (18, 22, 20))]
        with patch.object(fixtures, "_HEADERS", ("site", "private", "length", "memo")), patch.object(fixtures, "_ROWS", rows):
            buf = io.BytesIO(fixtures._workbook())
        with zipfile.ZipFile(buf, "a") as archive:
            archive.writestr("docProps/core.xml", '<coreProperties><creator>synthetic-owner</creator>'
                             '<description>synthetic-hidden-note</description></coreProperties>')
        source = buf.getvalue()
        with zipfile.ZipFile(buf, "a") as archive:
            archive.writestr("xl/comments1.xml", "<comments><text>synthetic-comment</text></comments>")
        with self.assertRaisesRegex(Problem, "document_rejected"):
            self.act("import", files=[upload("unsupported.xlsx", buf.getvalue(), unit="cm")])
        f = self.act("import", files=[upload("instrument.xlsx", source, unit="cm")])["outcome"]["files"][0]
        a, b = self.save(claimed="8/3"), self.save(file=f, column=3, claimed="8/3")
        cfg = dict(left=a, right=b, key_column=1, consent=True)
        cfg.update(expect=self.act("reconcile", **cfg)["review_sha256"], include_originals=True,
                   calibration=(HEADER + "\nleft," + sha(self.raw) + ",1,cm,2026-01-02,2026-01-01,2026-01-03,1,1,0\n"
                                + "right," + sha(source) + ",1,cm,2026-01-02,2026-01-01,2026-01-03,1,1,0\n"))
        frozen = self.path.read_bytes()
        full = self.act("reconcile", **cfg, lab="preview")
        packet = self.act("reconcile", **cfg, lab="download", approve_lab=True, lab_digest=full["digest"])["raw"].encode()
        import base64
        embedded = base64.b64decode(json.loads(packet)["originals"][1])
        self.assertEqual(embedded, source)
        with zipfile.ZipFile(io.BytesIO(embedded)) as archive:
            self.assertIn(b"synthetic-owner", archive.read("docProps/core.xml"))
            self.assertIn(b"synthetic-path/lab", archive.read("xl/worksheets/sheet1.xml"))
            self.assertIn(b"unused-marker", archive.read("xl/worksheets/sheet1.xml"))
            self.assertIn(b"synthetic-hidden-note", archive.read("docProps/core.xml"))
        from itertools import combinations
        expected = dict(rows_differ=True, statistic_differs=False, calibration_warning=False)
        records = []
        for n in range(1, 4):
            for keys in combinations(expected, n):
                params = dict(cfg, brief_fields=list(keys))
                preview = self.act("reconcile", **params, lab="preview")
                doc = self.act("reconcile", **params, lab="download", approve_brief=True,
                               brief_digest=preview["digest"], lab_digest=preview["local_anchor"])
                blob = doc["raw"].encode()
                self.assertEqual(blob, canonical(dict(format="verid-measurement-brief/1",
                                                      flags={k: expected[k] for k in keys})))
                records.append((blob, sha(blob)))
        for first in records:
            for second in records:
                pair = check_brief(*first, comparison=second)
                left, right = set(pair["flags"]), set(pair["second_flags"])
                self.assertEqual(pair["scope"]["added"], sorted(right - left))
                self.assertEqual(pair["scope"]["withheld"], sorted(expected.keys() - left - right))
                self.assertEqual(pair["scope"]["overlap"], sorted(left & right))
                self.assertEqual(pair["scope"]["identical_bytes"], first == second)
                self.assertFalse(pair["replayed"] or pair["scope"]["common_origin_verified"])
        with self.assertRaisesRegex(Problem, "anchor_mismatch"):
            check_brief(*records[0], comparison=(records[1][0], records[0][1]))
        # A changed calibration window need not change any flag.
        variant = dict(cfg, calibration=cfg["calibration"].replace("01-03", "01-04"))
        digest = self.act("reconcile", **variant, lab="preview")["digest"]
        alternate = self.act("reconcile", **variant, lab="download", approve_lab=True, lab_digest=digest)["raw"].encode()
        self.assertNotEqual(packet, alternate)
        for original in (packet, alternate):
            match = check_brief(*records[-1], original, sha(original), approved=True, comparison=records[0])
            self.assertTrue(match["replayed"])
            self.assertFalse(match["origin_verified"])
        for fields in ([], ["rows_differ"]*2, ["file"], [None]):
            with self.assertRaisesRegex(Problem, "brief_fields"):
                self.act("reconcile", **cfg, lab="preview", brief_fields=fields)
        cfg.update(brief_fields=["statistic_differs", "rows_differ"])
        view = self.act("reconcile", **cfg, lab="preview")
        self.assertEqual(view["local_anchor"], sha(packet))
        save = dict(cfg, lab="download", brief_digest=view["digest"], lab_digest=view["local_anchor"])
        with self.assertRaisesRegex(Problem, "consent_required"):
            self.act("reconcile", **save)
        save["approve_brief"] = True
        for changed in (dict(brief_fields=["rows_differ"]), dict(calibration=cfg["calibration"].replace("01-03","01-04"))):
            with self.assertRaisesRegex(Problem, "consent_required"):
                self.act("reconcile", **dict(save, **changed))
        result = self.act("reconcile", **save)
        self.assertEqual(set(result), {"raw", "digest"})
        raw = result["raw"].encode()
        self.assertEqual(raw, b'{"flags":{"rows_differ":true,"statistic_differs":false},"format":"verid-measurement-brief/1"}')
        self.assertFalse(check_brief(raw, sha(raw))["replayed"])
        self.assertTrue(check_brief(raw, sha(raw), packet, sha(packet), approved=True)["replayed"])
        with self.assertRaisesRegex(Problem, "consent_required"):
            check_brief(raw, sha(raw), packet, sha(packet))
        wrong = raw.replace(b"true", b"false")
        with self.assertRaisesRegex(Problem, "anchor_mismatch"):
            check_brief(wrong, sha(raw))
        with self.assertRaisesRegex(Problem, "brief_mismatch"):
            check_brief(wrong, sha(wrong), packet, sha(packet), approved=True)
        for value in (b"1", b'false,"rows_differ":true', b'true,"path":"leak"', b'null'):
            bad = raw.replace(b"true", value)
            with self.assertRaisesRegex(Problem, "brief_invalid"):
                check_brief(bad, sha(bad))
        self.assertEqual(frozen, self.path.read_bytes())
        self.act("toggle-stat", stat=a, enabled=False, reason="withdraw")
        with self.assertRaisesRegex(Problem, "consent_required"):
            self.act("reconcile", **save)
        self.assertEqual(check_brief(raw, sha(raw), packet, sha(packet), approved=True)["current_status"], "unknown")
        self.act("toggle-stat", stat=a, enabled=True, reason="restore")
        with self.assertRaisesRegex(Problem, "revision_changed"):
            perform(self.path, "reconcile", dict(save, study=self.sid, revision=view["preview_revision"]))
        self.assertEqual(self.act("reconcile", **cfg, lab="preview")["raw"], result["raw"])

    def test_measurement(self):
        from verid.measurement import HEADER, verify_lab
        raw = b"site,length\nC,220\nB,210\nA,180\n"
        g = self.act("import", files=[upload("device.csv", raw, unit="mm")])["outcome"]["files"][0]
        left, right = self.save(claimed="8/3"), self.save(file=g, unit="mm", claimed="200")
        before = self.path.read_bytes()
        args = dict(left=left, right=right, key_column=1, consent=True)
        args["confirm_conversion"] = self.act("reconcile", **args)["conversion"]["digest"]
        args["expect"] = self.act("reconcile", **args)["review_sha256"]
        calibration = (HEADER + "\nleft," + sha(self.raw) + ",1,cm,2026-01-02,2026-01-01,2026-01-02,1,1.2,0.2\n"
                       + "right," + sha(raw) + ",1,mm,2026-01-03,2026-01-01,2026-01-02,10,9.7,0.1\n")
        with self.assertRaisesRegex(Problem, "consent_required"):
            self.act("reconcile", **args, lab="preview", calibration=calibration)
        args.update(include_originals=True)
        for value, error in [(HEADER, "missing"), (calibration.replace(",1,mm", ",2,mm"), "binding"),
                             (calibration.replace(",1,mm", ",1,cm"), "binding"),
                             (calibration.replace(",0.1", ",-1"), "invalid")]:
            with self.assertRaisesRegex(Problem, "calibration_" + error):
                self.act("reconcile", **args, lab="preview", calibration=value)
        args.update(calibration=calibration)
        preview = self.act("reconcile", **args, lab="preview")
        self.assertNotIn("raw", preview)
        self.assertEqual(preview["checks"][0]["issues"], [])
        self.assertEqual(preview["checks"][1]["residual"], "-3/10")
        self.assertEqual(preview["checks"][1]["issues"], ["outside_window", "outside_tolerance"])
        args.update(lab="download", lab_digest=preview["digest"])
        with self.assertRaisesRegex(Problem, "consent_required"):
            self.act("reconcile", **args)
        args.update(approve_lab=True)
        with self.assertRaisesRegex(Problem, "consent_required"):
            self.act("reconcile", **dict(args, calibration=calibration.replace("9.7", "10")))
        packet = self.act("reconcile", **args)["raw"].encode()
        self.assertEqual(sha(packet), preview["digest"])
        with self.assertRaisesRegex(Problem, "consent_required"):
            verify_lab(packet, sha(packet))
        with self.assertRaisesRegex(Problem, "anchor_mismatch"):
            verify_lab(packet, "0"*64, approved=True)
        for key in ("formula", "edges"):
            bad = json.loads(packet)
            bad["protocol"][key] = ""
            altered = canonical(bad)
            with self.assertRaisesRegex(Problem, "lab_invalid"):
                verify_lab(altered, sha(altered), approved=True)
        bad = json.loads(packet)
        bad["originals"].reverse()
        with self.assertRaisesRegex(Problem, "source_mismatch"):
            verify_lab(canonical(bad), sha(canonical(bad)), approved=True)
        self.assertEqual(before, self.path.read_bytes())
        self.act("toggle-stat", stat=right, enabled=False, reason="retire")
        with self.assertRaisesRegex(Problem, "consent_required"):
            self.act("reconcile", **args)
        result = verify_lab(packet, sha(packet), approved=True)
        self.assertEqual(result["current_status"], "unknown")
        self.assertEqual(result["review"]["delta"], "2/9")
        self.assertFalse(result["calibration_authenticated"])

    def test_cross_replay(self):
        from verid.impact import verify_review
        raw = b"site,length\nC,220\nB,210\nA,180\n"
        g = self.act("import", files=[upload("instrument.csv", raw, unit="mm")])["outcome"]["files"][0]
        left, right = self.save(claimed="8/3"), self.save(file=g, unit="mm", claimed="200")
        inputs = [(".csv", self.raw), (".csv", raw)]
        args = dict(left=left, right=right, key_column=1, consent=True)
        with self.assertRaises(Problem):
            self.act("reconcile", **args, download_review=True)
        args["confirm_conversion"] = self.act("reconcile", **args)["conversion"]["digest"]
        result = self.act("reconcile", **args)
        args["expect"] = result["review_sha256"]
        with self.assertRaises(Problem):
            self.act("reconcile", **dict(args, expect="0"*64), preview_review=True)
        packet = self.act("reconcile", **args, preview_review=True)["review"].encode()
        self.assertNotRegex(packet.decode(), "instrument|site|revision|withdrawn|study")
        with self.assertRaisesRegex(Problem, "consent_required"):
            verify_review(packet, sha(packet), inputs)
        for key, wrong in [("statistic_factor", "1/10"), ("row_factor", "10"), ("method", "unknown")]:
            r = json.loads(packet)
            r["conversion"][key] = wrong
            edited = canonical(r)
            with self.assertRaisesRegex(Problem, "review_result_mismatch"):
                verify_review(edited, sha(edited), inputs, approve_cross=True)
        self.act("toggle-stat", stat=right, enabled=False, reason="expired")
        with self.assertRaises(Problem):
            self.act("reconcile", **args, download_review=True)
        verified = verify_review(packet, sha(packet), inputs, approve_cross=True)
        self.assertEqual((verified["delta"], verified["differences"]), ("2/9", [[3, 3, "1"]]))
        self.assertEqual(verified["current_status"], "unknown")
        self.assertNotIn("digest", verified["conversion"])

    def test_reconcile_physical_scale(self):
        from verid.units import physical_scale
        from verid.column import MEAN
        def add(name, rows):
            raw = ("strip,length\n"+rows).encode()
            return self.act("import", files=[upload(name, raw, unit="unknown")])["outcome"]["files"][0]
        f = add("bench.csv", "P,1\nQ,2\nR,3\n")
        g = add("ruler.csv", "R,30\nP,12\nQ,20\n")
        left = self.save(file=f, claimed="2/3")
        right = self.save(file=g, unit="mm", claimed="200/3")
        grams = self.save(file=g, unit="g", claimed="488/9")
        avg = self.save(file=f, recipe=MEAN, claimed="2")
        avg_mm = self.save(file=g, recipe=MEAN, unit="mm", claimed="21")
        args = dict(left=left, right=right, key_column=1, consent=True)
        def check(**kw):
            return self.act("reconcile", **{**args, **kw})
        self.assertEqual(physical_scale("unknown", "cm"), ("unknown", None))
        self.assertEqual(check(right=grams)["blocked"], "incompatible")
        for label, rows, reason in [("empty", "P,12\n,20\nR,30\n", "empty"),
                                    ("dup", "P,12\nP,20\nR,30\n", "duplicate")]:
            bad = self.save(file=add(label+".csv", rows), unit="mm", claimed="488/9")
            result = check(right=bad)
            self.assertEqual(result["mapping"]["reason"], reason)
            self.assertNotIn("conversion", result)
        unrelated = self.save(file=add("separate.csv", "S,12\nT,20\nU,30\n"), unit="mm", claimed="488/9")
        no_overlap = check(right=unrelated)
        self.assertEqual((no_overlap["blocked"], no_overlap["delta"]), ("no_overlap", None))
        self.assertNotIn("conversion", no_overlap)
        before = self.path.read_bytes()
        preview = check()
        self.assertEqual((preview["delta"], preview["differences"], preview["blocked"]), (None, [], "unit"))
        rule = preview["conversion"]
        self.assertEqual((rule["row_factor"], rule["statistic_factor"], rule["applied"]), ("1/10", "1/100", False))
        for wrong in ("10", True, "0"*64):
            with self.assertRaisesRegex(Problem, "consent_required"):
                check(confirm_conversion=wrong)
        with self.assertRaisesRegex(Problem, "consent_required"):
            check(left=right, right=left, confirm_conversion=rule["digest"])
        with patch("verid.impact._table", side_effect=AssertionError), patch("verid.formats.parser_sources", return_value={}):
            with self.assertRaisesRegex(Problem, "source_parser_mismatch"):
                check()
        result = check(confirm_conversion=rule["digest"])
        self.assertEqual((result["delta"], result["conversion"]["value"]), ("-28/225", "122/225"))
        self.assertEqual(result["differences"], [[2, 3, "1/5"]])
        self.assertEqual(result["sides"][1]["verdict"], "conflict")
        inverse = dict(left=avg_mm, right=avg)
        digest = check(**inverse)["conversion"]["digest"]
        self.assertEqual(check(**inverse, confirm_conversion=digest)["delta"], "-2/3")
        self.assertEqual(before, self.path.read_bytes())
        self.act("toggle-stat", stat=right, enabled=False, reason="historical")
        with self.assertRaisesRegex(Problem, "consent_required"):
            check(confirm_conversion=rule["digest"])
        self.assertTrue(check()["historical"])

    def test_reconcile_pinned_sources(self):
        raw = b"gauge,height\nA,12\nB,15\nC,18\nD,21\n"
        def save(name, body, **kw):
            file = self.act("import", files=[upload(name, body, unit="unknown")])["outcome"]["files"][0]
            return self.save(file=file, claimed="45/4", **kw)
        left = save("field.csv", raw)
        right = save("copy.csv", b"height,gauge\n18,C\n15,A\n21,D\n12,B\n", column=1)
        args = dict(left=left, right=right, key_column=1, consent=True)
        def compare(**changes):
            return self.act("reconcile", **{**args, **changes})
        report = compare()
        self.assertEqual(report["differences"], [[2, 3, "3"], [3, 5, "-3"]])
        self.assertEqual((report["historical"], report["delta"], report["right_key"]), (False, "0", 2))
        self.assertNotRegex(json.dumps(report), "gauge|height|field.csv|copy.csv")
        twin = save("duplicate.csv", raw)
        self.assertTrue(compare(right=twin)["same_bytes"])
        other = save("later.csv", b"gauge,height\nD,21\nA,12\nB,15\nE,18\n")
        m = compare(right=other)["mapping"]
        self.assertEqual((m["added"], m["removed"]), ([5], [4]))
        duplicate = save("bad.csv", raw.replace(b"D,", b"A,"))
        self.assertEqual(compare(right=duplicate)["mapping"]["reason"], "duplicate")
        self.assertEqual(compare(key_column=2)["blocked"], "key_header")
        for name, body, options, issue in [
            ("unit.csv", raw, dict(unit="mm"), "unit_conflict"),
            ("method.csv", raw, dict(recipe=SAMPLE), "recipe"),
            ("heading.csv", raw.replace(b"height", b"depth"), {}, "header"),
        ]:
            result = compare(right=save(name, body, **options))
            self.assertEqual((result["blocked"], result["delta"], result["mapping"]), (issue, None, None))
        self.act("toggle-stat", stat=right, enabled=False, reason="history")
        newer = save("field.csv", raw.replace(b"21", b"24"))
        prior = self.sid
        self.sid = self.act("create", name="B")["outcome"]["created"]
        foreign = save("sibling.csv", raw)
        self.sid = prior
        frozen = self.path.read_bytes()
        with patch("verid.impact._table", side_effect=AssertionError):
            for changes in (dict(consent=False), dict(right=foreign), dict(right=newer), dict(right=left),
                            dict(key_column=True), dict(revision=1)):
                with self.assertRaises(Problem):
                    perform(self.path, "reconcile", {**args, "study": prior,
                            "revision": self.state()["revision"], **changes}, readonly=True)
        after = compare()
        self.assertTrue(after["historical"] and after["sides"][1]["withdrawn"])
        self.assertNotEqual(after["sides"][0]["active"], after["sides"][0]["file"])
        self.assertEqual(after["differences"], report["differences"])
        self.assertEqual(self.path.read_bytes(), frozen)

    def test_shared_source_impact(self):
        from verid.column import MEAN
        from verid.impact import _table
        data = b"station,span,depth\nP,2,7\nQ,4,8\nR,6,9\nS,8,10\n"
        def add(raw):
            return self.act("import", files=[upload("survey.csv", raw, unit="unknown")])["outcome"]["files"][0]
        f = add(data)
        mean = self.save(file=f, recipe=MEAN, claimed="5")
        pop = self.save(file=f, claimed="5")
        sample = self.save(file=f, recipe=SAMPLE, claimed="20/3")
        depth = self.save(file=f, column=3, recipe=MEAN, claimed="8.5")
        mm = self.save(file=f, recipe=MEAN, claimed="5", unit="mm")
        self.act("toggle-stat", stat=sample, enabled=False, reason="review history")
        other = self.save()
        g = add(b"station,span,depth\nS,9,10\nP,1,7\nR,6,NA\nQ,4,8\n")
        newer = self.save(file=g, claimed="17/2")
        first = self.sid
        self.sid = self.act("create", name="B synthetic")["outcome"]["created"]
        foreign = self.save(file=add(data), claimed="5")
        self.sid = first
        args = dict(stat=mean, current=g, also=[pop, sample, depth, mm], consent=True, assume_unit=True, key_column=1)
        frozen = self.path.read_bytes()
        with patch("verid.impact._table", wraps=_table) as parse:
            batch = self.act("impact", **args)
            self.assertEqual(parse.call_count, 2)
        a, b, c, d, e = batch["results"]
        self.assertEqual((a["delta"], a["mapping"]["changed"]), ("0", [[2, 3], [5, 2]]))
        self.assertEqual((b["trial"]["value"], b["trial"]["verdict"]), ("17/2", "conflict"))
        self.assertEqual((c["trial"]["value"], c["trial"]["divisor"], c["withdrawn"]), ("34/3", 3, True))
        self.assertEqual((d["blocked"], e["blocked"]), ("number", "unknown"))
        self.assertNotRegex(json.dumps(batch), '"review"|station|survey|depth')
        self.assertEqual(["review_sha256" in x for x in batch["results"]], [True, True, False, False, False])
        pick = dict(args, stat=pop, also=[], preview_review=True, expect=b["review_sha256"])
        self.assertEqual(json.loads(self.act("impact", **pick)["review"])["delta"], "7/2")
        with self.assertRaises(Problem):
            self.act("impact", **dict(pick, expect=a["review_sha256"]))
        mixed = self.act("impact", **{**args, "also": [depth], "key_column": 3})["results"]
        self.assertIsNone(mixed[0]["mapping"]["reason"])
        self.assertEqual(mixed[1]["mapping"], {"reason": "key_header"})
        with patch("verid.impact._table", side_effect=AssertionError("unexpected parse")):
            for changes in (dict(also=[mean]), dict(also=[pop,pop]), dict(also=[False]), dict(also=[other]),
                            dict(also=[newer]), dict(also=[foreign]), dict(consent=False), dict(download_review=True)):
                with self.assertRaises(Problem):
                    self.act("impact", **{**args, **changes})
        self.assertEqual(self.path.read_bytes(), frozen)

    def test_history_and_replay(self):
        a = self.save()
        b = self.save(claimed="8/3")
        self.save(claimed="4", recipe=SAMPLE)
        saved = self.state()
        assert_closed(self, saved["graph"])
        self.assertEqual([s["status"] for s in saved["statistics"]], ["conflict", "match", "match"])
        self.assertEqual([e for e in saved["graph"]["links"] if e["rel"] == "conflicts_with"],
                         [dict(source=f"z{b}", rel="conflicts_with", target=f"z{a}")])
        self.act("toggle-stat", stat=a, enabled=False, reason="withdraw incorrect assertion")
        self.assertEqual(self.state()["statistics"][0]["status"], "withdrawn")
        self.assertEqual(self.act("summary", mode="exact", consent=True)["summary"]["claims"], 2)
        self.assertFalse(any(e["rel"] == "conflicts_with" for e in self.state()["graph"]["links"]))
        self.act("toggle-stat", stat=a, enabled=True, reason="restore for review")
        self.add(self.raw.replace(b"22", b"25"))
        self.assertEqual(self.state()["statistics"][0]["status"], "source_changed")
        self.add(b"site,length\nA,18\n")
        self.assertEqual(self.state()["statistics"][0]["status"], "missing")
        self.assertEqual(self.act("history", at_revision=saved["revision"])["statistics"][0]["after"]["status"],
                         "missing")
        self.assertEqual(self.act("recheck-stat", stat=b, consent=True)["status"], "missing")
        self.act("select", file=self.file, reason="back to pinned input")
        self.assertEqual(self.state()["statistics"][0]["status"], "conflict")
        before = self.path.read_bytes()
        result = perform(self.path, "recheck-stat", dict(study=self.sid, revision=self.state()["revision"],
                         stat=b, consent=True), readonly=True)
        self.assertTrue(result["source_checked"])
        self.assertEqual(json.loads(result["raw"])["result"]["variance"], "8/3")
        self.assertEqual(before, self.path.read_bytes())
        raw = self.act("export", consent=True)
        report = verify_bundle(raw)
        from tools.interop_check import inspect_archive
        inspect_archive(raw)
        summary = self.act("summary", mode="exact", consent=True)["summary"]
        self.assertEqual(summary["counts"]["conflict"]["open"], 1)
        self.assertEqual(summary["claims"], 3)
        self.assertEqual((report["statistics_checked"], report["statistic_conflicts"]), (3, 1))

    def test_recovery_boundary_spans_studies(self):
        from verid import fixtures
        rows = [(str(i), "hidden", str(i-3), "private") for i in range(12)]
        with patch.object(fixtures, "_HEADERS", ("id", "memo", "length", "other")), \
                patch.object(fixtures, "_ROWS", rows):
            raw = fixtures._workbook()
        fid = self.act("import", files=[upload("synthetic.xlsx", raw, unit="cm")])["outcome"]["files"][0]
        base = self.act("recovery")
        self.assertIsNone(base["prefix"])
        stat = self.save(file=fid, column=3, claimed="143/12")
        self.act("toggle-stat", stat=stat, enabled=False, reason="private reason")
        self.add(b"site,length\nsecret-later,99\n")
        self.act("create", name="private-study")
        current = self.path.read_bytes()
        plan = perform(self.path, "recovery", {}, readonly=True)
        self.assertNotRegex(json.dumps(plan), "hidden|private|secret-later|length|xlsx")
        self.assertEqual(plan["affected"], 2)
        self.assertEqual(plan["prefix"]["head"], base["current"]["head"])
        self.assertEqual(plan["sample"][0]["seq"], stat)
        self.assertEqual(plan["sample"][2]["version"], 2)
        for mode in ("prefix", "full"):
            receipt = self.act("recovery", mode=mode, approve=mode, consent=True, head=plan["current"]["head"])
            path = self.path.parent / receipt["folder"] / "verid.sqlite3"
            self.assertEqual(sha(path.read_bytes()), receipt["sha256"])
            with Ledger(path, readonly=True) as db:
                self.assertEqual(db.verify(), (base if mode == "prefix" else plan)["current"])
                self.assertEqual(db.verify(), receipt["check"])
                if mode == "prefix":
                    self.assertNotIn(b"secret-later", path.read_bytes())
                    self.assertEqual(receipt["omitted"], 4)
                else:
                    res = perform(path, "recheck-stat", dict(study=self.sid, revision=db.revision(self.sid),
                                  consent=True, stat=stat), readonly=True)
                    self.assertEqual(json.loads(res["raw"])["result"]["variance"], "143/12")
            self.assertEqual(self.path.read_bytes(), current)

    def test_other_study_after_cutoff_and_withdrawal(self):
        second = self.act("create", name="B synthetic")["outcome"]["created"]
        initial = self.act("recovery")["current"]
        saved = self.save()
        raw = b"batch,value\nunique-b-only,97\n"
        fid = perform(self.path, "import", dict(study=second, revision=second,
                      files=[upload("other.csv", raw, unit="cm")]))["outcome"]["files"][0]
        self.act("toggle-stat", stat=saved, enabled=False, reason="retire A")
        plan = self.act("recovery")
        self.assertEqual(plan["prefix"]["head"], initial["head"])
        self.assertEqual(plan["losses"], [
            dict(study=self.sid, first=saved, events=2, files=0, absent=False),
            dict(study=second, first=fid, events=1, files=1, absent=False)])
        original = self.path.read_bytes()
        for mode in ("prefix", "full"):
            receipt = self.act("recovery", mode=mode, approve=mode, consent=True, head=plan["current"]["head"])
            path = self.path.parent / receipt["folder"] / "verid.sqlite3"
            with Ledger(path, readonly=True) as db:
                self.assertEqual(db.verify(), initial if mode == "prefix" else plan["current"])
                self.assertEqual(db.revision(second), second if mode == "prefix" else fid)
                events = list(db.events(self.sid, after=initial["events"]))
                self.assertEqual([e["kind"] for e in events],
                                 [] if mode == "prefix" else ["stat.saved", "stat.withdrawn"])
                self.assertEqual(db.scalar("SELECT count(*) FROM objects WHERE sha=?", (sha(raw),)),
                                 int(mode == "full"))
            self.assertEqual(original, self.path.read_bytes())
        for i in range(19):
            self.act("create", name=f"post-cut-{i}")
        long_plan = self.act("recovery")
        self.assertEqual(len(long_plan["sample"]), 20)
        self.assertEqual(sum(row["events"] for row in long_plan["losses"]), 22)
        self.assertEqual(sum(row["absent"] for row in long_plan["losses"]), 19)

    def test_recovery_consent_and_stale_global_head(self):
        head = self.act("recovery")["current"]["head"]
        data = dict(mode="full", approve="full", consent=True, head=head)
        for patch_data, code in ((dict(consent=1), "consent_required"), (dict(approve="prefix"), "consent_required"),
                                 (dict(mode="prefix", approve="prefix"), "no_prefix"),
                                 (dict(mode="../"), "bad_request")):
            with self.assertRaisesRegex(Problem, code):
                self.act("recovery", **{**data, **patch_data})
        with self.assertRaisesRegex(Problem, "read_only"):
            perform(self.path, "recovery", data, readonly=True)
        self.act("create", name="concurrent study")
        with self.assertRaisesRegex(Problem, "recovery_changed"):
            self.act("recovery", **data)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_recovery_interruption_and_no_overwrite(self):
        self.save()
        p = self.act("recovery")
        data = dict(mode="prefix", approve="prefix", consent=True, head=p["current"]["head"])
        before = self.path.read_bytes()
        with patch("verid.recovery.os.link", side_effect=OSError("disk full")):
            with self.assertRaisesRegex(Problem, "recovery_failed"):
                self.act("recovery", **data)
        folder = self.path.parent / ("prefix-016-" + p["prefix"]["head"][:16])
        self.assertFalse((folder / "verid.sqlite3").exists())
        pending = (folder / "pending.sqlite3").read_bytes()
        with self.assertRaisesRegex(Problem, "destination_exists"):
            self.act("recovery", **data)
        self.assertEqual((folder / "pending.sqlite3").read_bytes(), pending)
        self.assertEqual(self.path.read_bytes(), before)

    def test_workbook_persistence(self):
        from verid import fixtures
        rows = [(str(i), "sentinel", str(i-3), "omitted") for i in range(12)]
        with patch.object(fixtures, "_HEADERS", ("id", "memo", "length", "other")), \
                patch.object(fixtures, "_ROWS", rows):
            raw = fixtures._workbook()
        fid = self.act("import", files=[upload("synthetic.xlsx", raw, unit="cm")])["outcome"]["files"][0]
        sid = self.save(file=fid, column=3, claimed="143/12")
        self.assertEqual(initialize(self.path, readonly=True), self.sid)
        check = self.act("recheck-stat", consent=True, stat=sid)
        self.assertNotRegex(check["raw"], r"sentinel|memo|length|omitted|xlsx")
        self.assertEqual(json.loads(check["raw"])["claim"]["status"], "match")
        self.assertEqual(self.act("raw", file=fid), raw)
        with patch.object(fixtures, "_HEADERS", ("id", "memo", "length", "other")), \
                patch.object(fixtures, "_ROWS", rows+[("12", "sentinel", "9", "omitted")]):
            revised = fixtures._workbook()
        new = self.act("import", files=[upload("synthetic.xlsx", revised, unit="cm")])["outcome"]["files"][0]
        diff = self.act("impact", stat=sid, current=new, consent=True)
        self.assertEqual((diff["changed_rows"], diff["extra_positions"], diff["delta"]), ([], 1, "25/12"))
        self.assertNotRegex(json.dumps(diff), r"sentinel|memo|length|omitted|xlsx")

    def test_consent_atomicity_and_dependency(self):
        preview = self.act("column", **self.args)
        request = dict(study=self.sid, revision=self.state()["revision"], **self.args, digest=preview["digest"])
        before = self.path.read_bytes()
        for changes in (dict(consent=False), dict(persist=False), dict(claimed="8/3"), dict(recipe=SAMPLE),
                        dict(digest="a"*64)):
            with self.assertRaises(Problem):
                perform(self.path, "save-stat", {**request, **changes})
        with self.assertRaises(Problem):
            perform(self.path, "save-stat", request, readonly=True)
        with patch("verid.service.check_capacity", side_effect=Problem("export_limit")):
            with self.assertRaisesRegex(Problem, "export_limit"):
                perform(self.path, "save-stat", request)
        self.assertEqual(before, self.path.read_bytes())
        self.save()
        with self.assertRaises(Problem):
            perform(self.path, "save-stat", request)
        with self.assertRaisesRegex(Problem, "stat_duplicate"):
            self.save()
        # A self-consistent, fully rehashed packet with the same variance but permuted rows.
        packet = construct(sha(self.raw), 1, 2, "cm", ["22", "20", "18"], "4", POPULATION)
        with Ledger(self.path) as db:
            with db.transaction(write=True):
                db.add(self.sid, "stat.saved", dict(file=self.file, packet=packet, packet_sha256=sha(canonical(packet))))
            with self.assertRaisesRegex(Problem, "projection_mismatch"):
                db.verify()
