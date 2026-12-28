"""Read real synthetic exports through an independently implemented subset reader."""
from __future__ import annotations

import base64
from copy import deepcopy
from hashlib import sha256
from html import escape
import io
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

from tools.interop_check import DESCRIPTOR, InterchangeError, inspect_archive
from verid.bundle import verify_bundle
from verid.ledger import Problem, is_link
from verid.service import initialize, perform
from verid.standards import prov


def members(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def changed(raw, name, update):
    """Change a single synthetic representation, keeping the checksum inventory current.

    This forces the reader to check the actual links and text instead of stopping
    at a stale outer hash. No files are written or extracted.
    """
    parts = members(raw)
    before = parts[name]
    parts[name] = update(before)
    if before == parts[name]:
        raise AssertionError("mutation did not change its synthetic target")
    if name != DESCRIPTOR:
        crate = json.loads(parts[DESCRIPTOR])
        item = next(n for n in crate["@graph"] if n["@id"] == name)
        item.update(sha256=sha256(parts[name]).hexdigest(), contentSize=str(len(parts[name])))
        parts[DESCRIPTOR] = encode(crate)
    manifest = json.loads(parts["manifest.json"])
    manifest["files"] = {k: dict(sha256=sha256(v).hexdigest(), size=len(v))
                         for k, v in parts.items() if k != "manifest.json"}
    parts["manifest.json"] = encode(manifest)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        for key, blob in sorted(parts.items()):
            item = zipfile.ZipInfo(key)
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            archive.writestr(item, blob)
    return out.getvalue()


def edit_graph(function):
    def apply(blob):
        obj = json.loads(blob)
        function(obj["@graph"])
        return encode(obj)
    return apply


def element(graph, key):
    return next(v for v in graph if v["@id"] == key)


class InterchangeTests(unittest.TestCase):
    marker = 'Other synthetic study <script>inert</script> & "text"'
    note = 'Earlier note <img src="inert"> & "quoted"'
    locator = '¶ 2 · <a href="inert">text</a>'
    text = '声明 </td><script>inert</script> & "quoted"'

    @classmethod
    def setUpClass(cls):
        folder = Path(__file__).resolve().parents[1]
        for child in (".work", "interchange"):
            folder = folder / child
            if is_link(folder):
                raise RuntimeError("Linked test directory")
            folder.mkdir(mode=0o700, exist_ok=True)
        temp = tempfile.TemporaryDirectory(prefix="snapshot ", dir=folder)
        cls.addClassCleanup(temp.cleanup)
        cls.path = Path(temp.name) / "study.sqlite3"
        cls.sid = initialize(cls.path)
        state = perform(cls.path, "state", dict(study=cls.sid))

        def apply(op, **data):
            nonlocal state
            response = perform(cls.path, op, dict(study=cls.sid, revision=state["revision"], **data))
            state = response["state"]
            return response["outcome"]

        def export(**data):
            return perform(cls.path, "export", dict(study=cls.sid, revision=state["revision"],
                                                    consent=True, **data), readonly=True)

        cls.before = export()
        ids = {f["name"]: f["id"] for f in state["files"]}
        cls.csv = ids["observations.csv"]
        cls.doc = ids["report.docx"]
        cls.claim = state["claims"][0]["id"]
        cls.run1 = apply("run", approved=True, file=cls.csv)["run"]
        cls.first = export()
        cls.cut = state["revision"]
        # Another study creates a legitimate gap in this study's ledger IDs.
        other = perform(cls.path, "create", dict(name=cls.marker))["state"]
        cls.foreign = other["study"]["id"]
        cls.empty = perform(cls.path, "export", dict(study=cls.foreign, revision=other["revision"],
                                                    consent=True), readonly=True)
        apply("review", claim=cls.claim, review="contested", reason=cls.note)
        cls.revision = apply("revise", claim=cls.claim, source_id=cls.csv, value="2", unit="1",
                             locator="C2:C13", reason="Check both means independently")["event"]
        cls.gap = apply("claim", title=cls.text, metric="difference", value="8",
                        dataset="missing-observations.csv", unit="1",
                        locator=cls.locator, source_id=cls.doc)["claim"]
        cls.run2 = apply("run", approved=True, file=cls.csv)["run"]
        cls.revised = export()
        old = members(cls.first)[f"originals/{cls.csv}.csv"]
        replacement = old.replace(b"C01,control,8,A", b"C01,control,7,A")
        if old == replacement:
            raise AssertionError("expected fixture row is absent")
        apply("import", files=[dict(name="observations.csv", origin="synthetic", license="synthetic",
                                    source="Interchange fixture", data=base64.b64encode(replacement).decode(),
                                    unit="1", consent=True)])
        cls.new_source = export()
        cls.old_again = export(at_revision=cls.cut)
        cls.current = state["revision"]

    def test_reader_and_installed_verifier_agree(self):
        info = inspect_archive(self.first)
        checked = verify_bundle(self.first, replay=True)
        self.assertEqual(info["archive_sha256"], checked["archive_sha256"])
        self.assertEqual(info["members"], checked["members"])
        self.assertEqual(info["graph_edges"], checked["graph_edges"])
        self.assertEqual(info["crate_files"], checked["members"] - 1)
        self.assertEqual((info["claims"], info["runs"], checked["conflicts"], checked["missing"]),
                         (5, 1, 3, 1))
        self.assertEqual(checked["replayed_ids"], [self.run1])
        self.assertEqual(checked["historical_parser_files"], [])
        self.assertTrue(checked["report_rebuilt"])

    def test_ready_to_read_before_analysis_and_in_empty_study(self):
        for raw, count in ((self.empty, 0), (self.before, 5)):
            with self.subTest(claims=count):
                info = inspect_archive(raw)
                self.assertEqual((info["claims"], info["runs"]), (count, 0))
                package = members(raw)
                graph = json.loads(package[DESCRIPTOR])["@graph"]
                self.assertFalse(any(n["@type"] in {"CreateAction", "Person"} for n in graph))
                self.assertNotIn(b"activity(", package["provenance.provn"])
                self.assertIn(b"No successful run", package["report.html"])

    def test_old_snapshot_can_be_exported_without_later_study_data(self):
        self.assertEqual(self.first, self.old_again)
        self.assertNotIn(self.note.encode(), self.old_again)
        self.assertNotIn(self.marker.encode(), self.revised)
        self.assertNotIn(escape(self.marker).encode(), self.revised)
        scopes = {inspect_archive(blob)["snapshot"]
                  for blob in (self.empty, self.before, self.first, self.revised, self.new_source)}
        self.assertEqual(len(scopes), 5)
        with self.assertRaisesRegex(Problem, "unknown_revision"):
            perform(self.path, "export", dict(study=self.sid, revision=self.current,
                                              consent=True, at_revision=self.foreign), readonly=True)
        with self.assertRaisesRegex(Problem, "consent_required"):
            perform(self.path, "export", dict(study=self.sid, revision=self.current), readonly=True)

    def test_edited_claim_cites_the_right_version_and_preserves_original(self):
        info = inspect_archive(self.revised)
        self.assertEqual((info["claims"], info["claim_revisions"], info["runs"]), (6, 7, 2))
        first, revised = members(self.first), members(self.revised)
        graph = json.loads(revised[DESCRIPTOR])["@graph"]
        initial = element(json.loads(first[DESCRIPTOR])["@graph"], f"#claim{self.claim}")
        current = element(graph, f"#claim{self.claim}")
        self.assertEqual(initial["citation"]["@id"], f"originals/{self.doc}.docx")
        self.assertEqual(current["citation"]["@id"], f"originals/{self.csv}.csv")
        self.assertNotIn("isBasedOn", current)
        check = element(graph, current["subjectOf"]["@id"])
        self.assertEqual(check["description"], "match")
        self.assertIn({"@id": f"runs/{self.run2}/metrics.json"}, check["isBasedOn"])
        self.assertNotIn("subjectOf", element(graph, f"#claim{self.gap}"))
        notation = revised["provenance.provn"].decode("ascii")
        self.assertIn(f"wasDerivedFrom(v:c{self.claim}, v:f{self.doc})", notation)
        self.assertIn(f"wasDerivedFrom(v:c{self.revision}, v:f{self.csv})", notation)
        self.assertIn(f"wasDerivedFrom(v:c{self.revision}, v:c{self.claim}, [prov:type='prov:Revision'])",
                      notation)
        self.assertIn(f"wasDerivedFrom(v:k{self.revision}, v:o{self.run2})", notation)
        self.assertNotIn(f"wasDerivedFrom(v:c{self.revision}, v:o", notation)
        self.assertEqual(first[f"originals/{self.doc}.docx"], revised[f"originals/{self.doc}.docx"])

    def test_replacement_does_not_relabel_old_results_as_current(self):
        info = inspect_archive(self.new_source)
        self.assertEqual(info["runs"], 2)
        parts = members(self.new_source)
        state = json.loads(parts["evidence.json"])
        self.assertFalse(any(r["latest"] for r in state["runs"]))
        self.assertEqual({c["status"] for c in state["claims"]}, {"source_changed", "stale", "missing"})
        graph = json.loads(parts[DESCRIPTOR])["@graph"]
        self.assertFalse(any(n["@id"].startswith("#check") for n in graph))
        for run in (self.run1, self.run2):
            self.assertEqual(element(graph, f"#run{run}")["object"]["@id"], f"originals/{self.csv}.csv")

    def test_markup_stays_literal_in_the_offline_report(self):
        for raw, sentinels in ((self.empty, (self.marker,)), (self.revised, (self.note, self.text, self.locator))):
            inspect_archive(raw)
            report = members(raw)["report.html"].decode()
            for value in sentinels:
                self.assertIn(escape(value, quote=True), report)
                self.assertNotIn(value, report)
            self.assertNotIn("<script", report.lower())
            self.assertNotIn("<img", report.lower())

    def test_duplicate_unreachable_dangling_and_unindexed_nodes(self):
        mutations = (
            ("duplicate_crate_id", lambda graph: graph.append(graph[0].copy())),
            ("unreachable_crate_node", lambda graph: graph.append({"@id": "#unused", "@type": "Thing"})),
            ("dangling_crate_reference", lambda g: element(g, "./").update(creator={"@id": "#unknown"})),
            ("crate_files", lambda g: (element(g, "./")["hasPart"].remove({"@id": "manifest.json"}),
                                       g.remove(element(g, "manifest.json")))),
            ("manifest_cycle", lambda g: element(g, "manifest.json").update(sha256="0" * 64)),
        )
        for reason, mutation in mutations:
            with self.subTest(reason=reason), self.assertRaisesRegex(InterchangeError, reason):
                inspect_archive(changed(self.first, DESCRIPTOR, edit_graph(mutation)))

    def test_wrong_existing_citation_survives_checksums_but_fails_both_readers(self):
        def swap(graph):
            element(graph, f"#claim{self.claim}")["citation"] = {"@id": f"originals/{self.csv}.csv"}
        bad = changed(self.first, DESCRIPTOR, edit_graph(swap))
        with self.assertRaisesRegex(InterchangeError, "crate_claim_citation"):
            inspect_archive(bad)
        with self.assertRaisesRegex(Problem, "report_mismatch"):
            verify_bundle(bad)

    def test_descriptor_values_and_reported_numbers_cannot_drift(self):
        def change_description(graph):
            claim = element(graph, f"#claim{self.claim}")
            claim["description"] = claim["description"].replace(" = 3 ", " = 33 ")
        with self.assertRaisesRegex(InterchangeError, "crate_claim_value"):
            inspect_archive(changed(self.first, DESCRIPTOR, edit_graph(change_description)))
        mutations = (
            ("report_claim", ">3 <small>1</small>", ">3 <small>2</small>"),
            ("report_claim", ">3 ± 0</td>", ">33 ± 0</td>"),
            ("report_exact", " · 2</small></td>", " · 22</small></td>"),
        )
        for reason, old, new in mutations:
            with self.subTest(mutation=old), self.assertRaisesRegex(InterchangeError, reason):
                inspect_archive(changed(self.first, "report.html",
                                        lambda data: data.replace(old.encode(), new.encode(), 1)))

    def test_bad_relation_and_unsafe_or_broken_report_links(self):
        target = f'wasGeneratedBy(v:p{self.run1}, v:r{self.run1}, -)'.encode()
        mutations = (
            ("prov_endpoint", "provenance.provn", target, b"wasGeneratedBy(v:p9999, v:r9999, -)"),
            ("prov_mapping", "provenance.provn", b"  " + target + b"\n", b""),
            ("report_active_tag", "report.html", b"</main>", b"<script>inert</script></main>"),
            ("report_active_attribute", "report.html", b"<main>", b'<main onclick="inert">'),
            ("report_anchor", "report.html", f'href="#r{self.run1}"'.encode(), b'href="#unknown"'),
            ("report_link", "report.html", b'href="events.json"', b'href="https://example.invalid/"'),
            ("report_head", "report.html", b"default-src 'none'", b"default-src 'self'"),
        )
        for reason, name, old, new in mutations:
            with self.subTest(reason=reason), self.assertRaisesRegex(InterchangeError, reason):
                inspect_archive(changed(self.first, name, lambda data: data.replace(old, new, 1)))

    def test_notation_rejects_free_text_in_structured_tokens(self):
        state = json.loads(members(self.first)["evidence.json"])
        for field in ("id", "started", "ended"):
            other = deepcopy(state)
            other["runs"][0][field] = "not a valid token"
            with self.subTest(field=field), self.assertRaises(ValueError):
                prov(other)
        state["files"][0]["objects"]["original"] = "not a digest"
        with self.assertRaises(ValueError):
            prov(state)


if __name__ == "__main__":
    unittest.main()
