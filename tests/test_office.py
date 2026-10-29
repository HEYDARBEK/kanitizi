"""Office okuma/yazma adaptör testleri (stdlib docx/xlsx/csv gidiş-dönüş)."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kanitizi import office, officegen  # noqa: E402


class OfficeRoundtripTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_docx_roundtrip(self):
        p = self.dir / "srs.docx"
        officegen.write_docx(p, ["Giriş paragrafı REQ-001 hakkında"],
                             [[["ID", "Gereksinim"], ["REQ-001", "Örnek"]]])
        lines = office.extract_docx_text(p)
        self.assertIn("Giriş paragrafı REQ-001 hakkında", lines)
        self.assertIn("ID | Gereksinim", lines)
        self.assertIn("REQ-001 | Örnek", lines)

    def test_xlsx_roundtrip(self):
        p = self.dir / "matrix.xlsx"
        rows = [["Requirement ID", "Test Case"], ["REQ-001", "TC-001"],
                ["REQ-002", ""]]
        officegen.write_xlsx(p, "Traceability", rows)
        got = office.extract_xlsx_rows(p)
        # yazıcı boş hücreleri atlar; okuyucu yalnız mevcut hücreleri döner
        self.assertEqual(got, [["Requirement ID", "Test Case"],
                               ["REQ-001", "TC-001"], ["REQ-002"]])
        text = office.extract_xlsx_text(p)
        self.assertIn("REQ-001 | TC-001", text)

    def test_csv_roundtrip(self):
        p = self.dir / "matrix.csv"
        officegen.write_csv(p, [["ID", "Test"], ["REQ-001", "TC-001"]])
        got = office.extract_csv_rows(p)
        self.assertEqual(got, [["ID", "Test"], ["REQ-001", "TC-001"]])

    def test_docx_corrupt_raises(self):
        p = self.dir / "bozuk.docx"
        p.write_bytes(b"bu bir docx degil")
        with self.assertRaises(office.OfficeParseError):
            office.extract_docx_text(p)

    def test_xlsx_corrupt_raises(self):
        p = self.dir / "bozuk.xlsx"
        p.write_bytes(b"zip basligi yok")
        with self.assertRaises(office.OfficeParseError):
            office.extract_xlsx_rows(p)


if __name__ == "__main__":
    unittest.main()
