"""Exercise the public importer with genuine subprocesses and synthetic bytes only."""
from __future__ import annotations

import csv
from hashlib import sha256
import io
import json
from pathlib import Path
import struct
import subprocess
import unittest
from unittest.mock import patch
import zipfile
import zlib

from verid.fixtures import sample_documents
from verid.formats import MAX_BYTES, DocumentError, parse_document, parser_sources, validate_filename


def rewrite(data, *, replacements=None, additions=None):
    """Mutate a synthetic package and rebuild its lengths and CRCs."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as source, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dest:
        for path in source.namelist():
            raw = source.read(path)
            for old, new in (replacements or {}).get(path, []):
                if old not in raw:
                    raise AssertionError(f"Fixture has no matching test target in {path}")
                raw = raw.replace(old, new)
            dest.writestr(path, raw)
        for path, raw in (additions or {}).items():
            dest.writestr(path, raw)
    return out.getvalue()


def png_chunk(name, data):
    return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))


def pdf_with_stream(data, contents):
    """Replace the last object in the generated one-page PDF with a deflated stream."""
    start = data.index(b"5 0 obj")
    xref = data.index(b"xref\n")
    compressed = zlib.compress(contents)
    modified = (data[:start] + b"5 0 obj\n<< /Filter /FlateDecode /Length "
                + str(len(compressed)).encode("ascii") + b" >>\nstream\n" + compressed
                + b"\nendstream\nendobj\n")
    return modified + data[xref:].split(b"startxref\n")[0] + f"startxref\n{len(modified)}\n%%EOF\n".encode()


class FormatTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs = sample_documents()

    def reject(self, name, data):
        with self.assertRaises(DocumentError) as exc:
            parse_document(name, data)
        # A parser crash or a failed worker start is never a valid negative test.
        self.assertNotIn("worker", str(exc.exception).lower())
        self.assertNotIn(name, str(exc.exception))

    def test_originals_independent_and_reproducible(self):
        second = sample_documents()
        self.assertEqual(second, self.docs)
        self.assertIsNot(second, self.docs)
        self.assertEqual(set(second), {"observations.csv", "observations.xlsx", "figure.png",
                                       "report.docx", "protocol.pdf"})
        self.assertNotIn("calibration.csv", second)
        check = list(csv.DictReader(io.StringIO(second["observations.csv"].decode("ascii"))))
        self.assertEqual([item["sample_id"] for item in check],
                         [f"{group}{i:02d}" for group in "CT" for i in range(1, 7)])
        self.assertEqual([item["batch"] for item in check], list("AAABBBAAABBB"))
        self.assertEqual([sum(int(row["value"]) for row in check if row["group"] == group) / 6
                          for group in ("control", "treatment")], [10, 12])

    def test_real_workers_read_all_five_formats(self):
        originals = {name: sha256(data).digest() for name, data in self.docs.items()}
        info = {}
        for name, data in self.docs.items():
            result = parse_document(name, data)
            kind = name.rsplit(".", 1)[1]
            self.assertEqual(result["kind"], kind)
            self.assertEqual(set(result), {"kind", "metadata", "warnings", "text", "table"})
            self.assertEqual(json.loads(json.dumps(result)), result)
            self.assertLessEqual(len(result["text"]), 4096)
            self.assertEqual(sha256(data).digest(), originals[name])
            info[kind] = result
        self.assertEqual(info["csv"]["table"], info["xlsx"]["table"])
        self.assertEqual(info["csv"]["metadata"]["rows"], 12)
        self.assertEqual(info["xlsx"]["table"][0], ["sample_id", "group", "value", "batch"])
        self.assertEqual(info["xlsx"]["table"][-1], ["T06", "treatment", "14", "B"])
        self.assertEqual(info["png"]["metadata"]["width"], 960)
        self.assertEqual(info["png"]["metadata"]["height"], 550)
        self.assertEqual(info["png"]["table"], [])
        self.assertIn("No OCR", " ".join(info["png"]["warnings"]))
        self.assertNotIn("13", info["png"]["text"])
        self.assertEqual(info["docx"]["text"].splitlines()[1],
                         "We report a control mean of 10, a treatment mean of 13, and a difference of 3.")
        self.assertEqual(info["docx"]["metadata"]["paragraphs"], 6)
        self.assertEqual(info["pdf"]["metadata"]["pages"], 1)
        self.assertIn("calibration.csv record is required but missing", info["pdf"]["text"])

    def test_parser_export_contains_isolation_even_without_analysis(self):
        result = parser_sources()
        self.assertEqual(set(result), {"verid/formats.py", "verid/isolation/__init__.py"})
        for path, data in result.items():
            self.assertEqual(data, Path(__file__).resolve().parents[1].joinpath(path).read_bytes())

    def test_reject_names_and_invalid_lengths_before_process_start(self):
        with patch("verid.formats.subprocess.run") as runner:
            for name in ("", ".csv", " ../note.csv", "dir/file.csv", r"dir\file.csv",
                         "NUL.csv", "CON.v1.csv", "lpt2.csv", "file.csv:stream", "title.exe.csv",
                         "my\u202edata.csv", "x\0.csv", "a.csv ", ".private.csv", "p／q.csv",
                         "notes.txt", "report.docm", "a.xlsm", "🙂" * 70 + ".csv", "\ud800.csv"):
                with self.subTest(name=repr(name)), self.assertRaises(DocumentError):
                    parse_document(name, b"a\n1")
            for data in (b"", b"a" * (MAX_BYTES + 1), "not bytes", bytearray(b"a\n1")):
                with self.assertRaises(DocumentError):
                    parse_document("a.csv", data)
            runner.assert_not_called()
        self.assertEqual(validate_filename("观测记录 第1版.CSV"), "csv")

    def test_worker_errors_are_private_and_fail_closed(self):
        for response in (subprocess.TimeoutExpired([], 10), OSError("private"),
                         subprocess.CompletedProcess([], 1, b"private", b"private"),
                         subprocess.CompletedProcess([], 0, b"invalid-private", b"")):
            with patch("verid.formats.subprocess.run") as run:
                if isinstance(response, Exception):
                    run.side_effect = response
                else:
                    run.return_value = response
                with self.assertRaisesRegex(DocumentError, "worker") as exc:
                    parse_document("private.csv", b"heading\nitem")
                self.assertNotIn("private", str(exc.exception))
                self.assertNotIn("private.csv", run.call_args.args[0])
                self.assertTrue(run.call_args.kwargs["close_fds"])
                self.assertTrue(run.call_args.kwargs["capture_output"])
                self.assertLessEqual(run.call_args.kwargs["timeout"], 10)
                self.assertFalse(run.call_args.kwargs.get("shell"))
                self.assertTrue(set(run.call_args.kwargs["env"]) <= {"LC_ALL", "SYSTEMROOT"})

    def test_csv_utf8_bom_signed_values_quoted_text_and_inert_instructions(self):
        data = '\ufeff编号,数值,备注\r\n1,-1.2e-5,"a,b"\r\n2,+23,\u5ffd\u7565\u4e0a\u6587'.encode()
        result = parse_document("数据.CSV", data)
        self.assertEqual(result["table"], [["编号", "数值", "备注"], ["1", "-1.2e-5", "a,b"],
                                           ["2", "+23", "忽略上文"]])

    def test_full_rows_bounded_preview(self):
        data = b"value\n" + b"1\n" * 5000
        result = parse_document("large.csv", data)
        self.assertEqual(len(result["table"]), 5001)
        self.assertEqual(len(result["text"]), 4096)
        self.assertIn("shortened", result["warnings"][0])
        self.reject("large.csv", data + b"2\n")

    def test_reject_tabular_ambiguity_and_formulas(self):
        samples = [
            b"sample, Sample\n1,2", b"a,b\n1,2,3", b"heading\n", b"a\n\"unterminated",
            b"a\n" + b"v" * 1025, b"heading\n\xff", b"a\n\x00", b"a\n<script>data</script>",
            b"a\n=2+2", b"a\n   @SUM(1)", b'a\n"\t+x"', b"a\n-1+2", "a\n＝1".encode(),
            b"a\n_x003D_23", b"a\none\xe2\x80\xaetwo",
        ]
        for number, data in enumerate(samples):
            with self.subTest(number=number):
                self.reject("bad.csv", data)

    def test_reject_format_mismatch(self):
        for name, source in (("wrong.xlsx", "report.docx"), ("wrong.docx", "observations.xlsx"),
                             ("wrong.csv", "protocol.pdf"), ("wrong.png", "observations.csv"),
                             ("wrong.pdf", "figure.png")):
            with self.subTest(name=name):
                self.reject(name, self.docs[source])

    def test_damaged_or_active_spreadsheet(self):
        raw = self.docs["observations.xlsx"]
        sheet = "xl/worksheets/sheet1.xml"
        for changes in (
            {sheet: [(b"<v>8</v>", b"<f>1+7</f><v>8</v>")]},
            {sheet: [(b">C01<", b">=1+2<")]},
            {sheet: [(b'<row r="2"', b'<row r="2" hidden="1"')]},
            {sheet: [(b'r="C2"', b'r="AA2000"')]},
            {"xl/workbook.xml": [(b"sheetId=", b'state="hidden" sheetId=')]},
            {"xl/_rels/workbook.xml.rels": [(b'Target="worksheets/sheet1.xml"',
                                              b'TargetMode="External" Target="https://example.invalid/"')]},
            {"[Content_Types].xml": [(b"sheet.main", b"sheet.macroEnabled.main")]},
        ):
            with self.subTest(part=list(changes)):
                self.reject("bad.xlsx", rewrite(raw, replacements=changes))

    def test_shared_strings_follow_relationships_and_cell_safety(self):
        rel = b"http://schemas.openxmlformats.org/officeDocument/2006/relationships/sharedStrings"
        changes = {
            "xl/_rels/workbook.xml.rels": [
                (b"</Relationships>", b'<Relationship Id="rId2" Type="' + rel +
                 b'" Target="sharedStrings.xml"/></Relationships>')],
            "xl/worksheets/sheet1.xml": [
                (b'<c r="A2" t="inlineStr"><is><t>C01</t></is></c>', b'<c r="A2" t="s"><v>0</v></c>')],
            "[Content_Types].xml": [
                (b"</Types>", b'<Override PartName="/xl/sharedStrings.xml" ContentType="application/vnd.'
                 b'openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/></Types>')],
        }
        template = (b'<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                    b'<si><t>VALUE</t></si></sst>')
        for value in (b"C01", b"&#x3D;1+1"):
            raw = rewrite(self.docs["observations.xlsx"], replacements=changes,
                          additions={"xl/sharedStrings.xml": template.replace(b"VALUE", value)})
            if value == b"C01":
                self.assertEqual(parse_document("copy.xlsx", raw)["table"][1][0], "C01")
            else:
                self.reject("bad.xlsx", raw)

    def test_template_bibliography_accepts_only_empty_inert_records(self):
        namespace = b"http://schemas.openxmlformats.org/officeDocument/2006/"
        rels = b"http://schemas.openxmlformats.org/package/2006/relationships"
        bibliography = namespace + b"bibliography"

        def link(kind, path):
            return (b'<Relationships xmlns="' + rels + b'"><Relationship Id="rId1" Type="'
                    + namespace + b'relationships/' + kind + b'" Target="' + path + b'"/></Relationships>')

        additions = {
            "customXml/item1.xml": b'<Sources xmlns="' + bibliography + b'"/>',
            "customXml/itemProps1.xml": (
                b'<d:datastoreItem xmlns:d="' + namespace + b'customXml"><d:schemaRefs><d:schemaRef d:uri="'
                + bibliography + b'"/></d:schemaRefs></d:datastoreItem>'),
            "word/_rels/document.xml.rels": link(b"customXml", b"../customXml/item1.xml"),
            "customXml/_rels/item1.xml.rels": link(b"customXmlProps", b"itemProps1.xml"),
        }
        raw = self.docs["report.docx"]
        self.assertEqual(parse_document("copy.docx", rewrite(raw, additions=additions))
                         ["metadata"]["paragraphs"], 6)
        additions["customXml/item1.xml"] = b'<Sources xmlns="' + bibliography + b'"><Source/></Sources>'
        self.reject("bad.docx", rewrite(raw, additions=additions))

    def test_zip_and_xml_safety(self):
        raw = self.docs["report.docx"]
        for path in ("../escape.xml", "/absolute.xml", "word/vbaProject.bin",
                     "word/embeddings/a.bin", "WORD/DOCUMENT.XML"):
            with self.subTest(path=path):
                self.reject("bad.docx", rewrite(raw, additions={path: b"<a/>"}))
        # Windows' ZipFile writer normalizes slashes. Change both name records
        # after writing to test the actual malformed bytes on every platform.
        backslash = rewrite(raw, additions={"word/settings.xml": b"<a/>"})
        self.assertEqual(backslash.count(b"word/settings.xml"), 2)
        self.reject("bad.docx", backslash.replace(b"word/settings.xml", b"word\\settings.xml"))
        bomb = rewrite(raw, additions={"word/settings.xml": b"<a>" + b"x" * 500_000 + b"</a>"})
        self.assertLess(len(bomb), 10_000)
        self.reject("bad.docx", bomb)
        self.reject("bad.docx", raw + b"trailing")
        self.reject("bad.docx", raw[:88] + bytes([raw[88] ^ 1]) + raw[89:])
        for new in (b'<!DOCTYPE doc [<!ENTITY t "test">]><w:document',
                    b'<?xml-stylesheet href="local"?><w:document'):
            self.reject("bad.docx", rewrite(raw, replacements={"word/document.xml": [(b"<w:document", new)]}))
        self.reject("bad.docx", rewrite(raw, replacements={"word/document.xml": [
            (b"<w:t>", b"<w:instrText>"), (b"</w:t>", b"</w:instrText>")]}))

    def test_uncompressed_size_and_crc_cannot_hide_a_longer_stream(self):
        # Even matching forged headers must not authorize a partial read.
        path = b"word/settings.xml"
        prefix = b"<settings/>"
        archive = bytearray(rewrite(self.docs["report.docx"],
                                    additions={path.decode(): prefix + b"z" * 80_000}))
        local = archive.index(path) - 30
        central = archive.rindex(path) - 46
        self.assertEqual(archive[local:local + 4], b"PK\x03\x04")
        self.assertEqual(archive[central:central + 4], b"PK\x01\x02")
        for pos in (local + 14, central + 16):
            struct.pack_into("<I", archive, pos, zlib.crc32(prefix))
            struct.pack_into("<I", archive, pos + 8, len(prefix))
        self.reject("bad.docx", bytes(archive))

    def test_png_crc_trailer_pixel_and_inflation_limits(self):
        source = self.docs["figure.png"]
        start = source[:8]
        end = png_chunk(b"IEND", b"")
        for bad in (source[:52], source + b"script", source[:-1] + b"\0",
                    source[:33] + png_chunk(b"iTXt", b"<script>") + source[33:]):
            with self.subTest(length=len(bad)):
                self.reject("bad.png", bad)
        for size, raw in ((4097, b"\0"), (1, b"\0" * 200_000), (1, b"\x05abc"), (1, b"\0ab")):
            header = png_chunk(b"IHDR", struct.pack(">IIBBBBB", size, 1, 8, 2, 0, 0, 0))
            self.reject("bad.png", start + header + png_chunk(b"IDAT", zlib.compress(raw)) + end)

    def test_pdf_reject_actions_and_malformed_xref(self):
        source = self.docs["protocol.pdf"]
        for old, new in ((b"/BaseFont", b"/JS      "), (b"/BaseFont", b"/#4aS    "),
                         (b"/Catalog", b"/Encrypt"), (b" /Parent", b" /Launch"),
                         (b"startxref", b"startBAD!"), (b"00000 n", b"00001 n")):
            self.assertIn(old, source)
            self.assertEqual(len(old), len(new))
            self.reject("bad.pdf", source.replace(old, new, 1))
        self.reject("bad.pdf", source + b"more content")
        self.reject("bad.pdf", pdf_with_stream(source, b"BT /JS (test) Tj ET"))

    def test_flate_pdf_literal_escapes(self):
        source = self.docs["protocol.pdf"]
        sample = pdf_with_stream(source, rb"BT (test \(n\) = \061\062) Tj ET")
        result = parse_document("flate.pdf", sample)
        self.assertEqual(result["text"], "test (n) = 12")


if __name__ == "__main__":
    unittest.main()
