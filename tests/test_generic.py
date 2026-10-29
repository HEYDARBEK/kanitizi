"""v1.5 genel (ticari) mod testleri: docx SRS + csv/xlsx izlenebilirlik matrisi."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kanitizi.checks import run_checks  # noqa: E402
from kanitizi.discovery import TargetContext  # noqa: E402
from kanitizi.officegen import write_csv, write_docx, write_xlsx  # noqa: E402
from kanitizi.presets import default_preset, load_preset  # noqa: E402


def _build_package(root: Path, matrix_fmt: str, complete: bool) -> Path:
    """SRS.docx (REQ-001..004) + matris (csv|xlsx).

    complete=False: REQ-004 matriste yok, REQ-003'ün test hücresi sarkık
    (TEST-999) ve kanıt hücresi boş. complete=True: her şey dolu.
    """
    root.mkdir(parents=True, exist_ok=True)
    write_docx(root / "SRS.docx",
               paragraphs=["SRS v1 — test paketi",
                           "Kapanış: REQ-001 → DES-101, TC-101, EV-101; "
                           "REQ-002 → DES-102, TC-102, EV-102; "
                           "REQ-003 → DES-103; REQ-004 → DES-104."
                           if not complete else
                           "Kapanış: REQ-001 → DES-101, TC-101, EV-101; "
                           "REQ-002 → DES-102, TC-102, EV-102; "
                           "REQ-003 → DES-103, TC-103, EV-103; "
                           "REQ-004 → DES-104, TC-104, EV-104."],
               tables=[[["ID", "Gereksinim"],
                        ["REQ-001", "Bir"],
                        ["REQ-002", "İki"],
                        ["REQ-003", "Üç"],
                        ["REQ-004", "Dört"]]])
    if complete:
        rows = [["Requirement ID", "Design Ref", "Test Case", "Evidence"],
                ["REQ-001", "DES-101", "TC-101", "EV-101"],
                ["REQ-002", "DES-102", "TC-102", "EV-102"],
                ["REQ-003", "DES-103", "TC-103", "EV-103"],
                ["REQ-004", "DES-104", "TC-104", "EV-104"]]
    else:
        rows = [["Requirement ID", "Design Ref", "Test Case", "Evidence"],
                ["REQ-001", "DES-101", "TC-101", "EV-101"],
                ["REQ-002", "DES-102", "TC-102", "EV-102"],
                ["REQ-003", "DES-103", "TEST-999", ""]]
    if matrix_fmt == "csv":
        write_csv(root / "traceability-matrix.csv", rows)
    else:
        write_xlsx(root / "traceability-matrix.xlsx", "Matrix", rows)
    (root / "README.md").write_text(
        "# Test paketi\n\n**Version:** 1.0 · **Status:** test\n", encoding="utf-8")
    return root


def _c5_c6(path):
    ctx = TargetContext(path, default_preset())
    results = {r.check_id: r for r in run_checks(ctx)}
    return results


class GenericPackageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _bad(self, fmt):
        pkg = _build_package(self.base / f"bad-{fmt}", fmt, complete=False)
        results = _c5_c6(pkg)
        c5_msgs = [f.message for f in results["C5"].findings]
        c6_msgs = [f.message for f in results["C6"].findings]
        return results, c5_msgs, c6_msgs

    def test_csv_missing_req_is_p0(self):
        _, c5_msgs, _ = self._bad("csv")
        self.assertTrue(any("REQ-004" in m and "kapanışı eksik" in m
                            for m in c5_msgs), c5_msgs)

    def test_xlsx_missing_req_is_p0(self):
        _, c5_msgs, _ = self._bad("xlsx")
        self.assertTrue(any("REQ-004" in m and "kapanışı eksik" in m
                            for m in c5_msgs), c5_msgs)

    def test_empty_evidence_link_reported(self):
        _, c5_msgs, _ = self._bad("csv")
        self.assertTrue(any("REQ-003.evidence boş" in m for m in c5_msgs), c5_msgs)

    def test_dangling_test_ref_reported(self):
        _, _, c6_msgs = self._bad("xlsx")
        self.assertTrue(any("TEST-999" in m for m in c6_msgs), c6_msgs)

    def test_missing_column_not_treated_as_empty(self):
        # matriste 'contract'/'evals' sütunu yok → o alanlar için bulgu olmamalı
        _, c5_msgs, _ = self._bad("csv")
        self.assertFalse(any("contract boş" in m for m in c5_msgs))
        self.assertFalse(any("evals boş" in m for m in c5_msgs))

    def test_complete_csv_package_clean(self):
        pkg = _build_package(self.base / "good-csv", "csv", complete=True)
        results = _c5_c6(pkg)
        for cid in ("C5", "C6"):
            for f in results[cid].findings:
                self.assertNotIn(f.severity, ("error", "warning"),
                                 f"{cid}: {f.message}")

    def test_complete_xlsx_package_clean(self):
        pkg = _build_package(self.base / "good-xlsx", "xlsx", complete=True)
        results = _c5_c6(pkg)
        for cid in ("C5", "C6"):
            for f in results[cid].findings:
                self.assertNotIn(f.severity, ("error", "warning"),
                                 f"{cid}: {f.message}")

    def test_scheme_info_emitted(self):
        pkg = _build_package(self.base / "good-csv", "csv", complete=True)
        results = _c5_c6(pkg)
        self.assertTrue(any("Algılanan id şemaları" in f.message
                            for f in results["C5"].findings))


class PresetTests(unittest.TestCase):
    def test_shipped_presets_load(self):
        for name in ("generic", "iso26262", "iec62304", "do178c"):
            p = load_preset(name)
            self.assertTrue(p.requirement_prefixes, name)

    def test_iso26262_has_safety_prefixes(self):
        p = load_preset("iso26262")
        self.assertIn("SAF", p.requirement_prefixes)
        self.assertIn("tests", p.required_link_fields)

    def test_unknown_preset_raises(self):
        with self.assertRaises(FileNotFoundError):
            load_preset("yok-boyle-bir-ayar")


class SparseXlsxRegressionTests(unittest.TestCase):
    """Seyrek hücreli xlsx'te sütun kayması regresyonu (BUG-1).

    officegen boş hücreleri dosyaya yazmaz; okuyucu sütun konumunu
    hücrenin 'r' referansından çözmeli, belge sırasından değil.
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_sparse_rows_keep_column_alignment(self):
        from kanitizi.office import extract_xlsx_rows
        pkg = self.base / "sparse"
        pkg.mkdir()
        # Evidence sütunu (indeks 3) bazı satırlarda boş → dosyada yok
        write_xlsx(pkg / "matrix.xlsx", "M", [
            ["Requirement ID", "Design Ref", "Test Case", "Evidence", "Status"],
            ["REQ-001", "DES-101", "TC-101", "EV-101", "Kapalı"],
            ["REQ-002", "DES-102", "TC-102", "", "Açık"],
        ])
        rows = extract_xlsx_rows(pkg / "matrix.xlsx")
        self.assertEqual(rows[0], ["Requirement ID", "Design Ref",
                                   "Test Case", "Evidence", "Status"])
        self.assertEqual(rows[1], ["REQ-001", "DES-101", "TC-101",
                                   "EV-101", "Kapalı"])
        # kritik: boş Evidence hücresi 'Açık' ile kaymamalı
        self.assertEqual(rows[2], ["REQ-002", "DES-102", "TC-102",
                                   "", "Açık"])

    def test_sparse_evidence_reported_as_empty(self):
        pkg = _build_package(self.base / "sparse-c5", "xlsx", complete=False)
        results = _c5_c6(pkg)
        c5_msgs = [f.message for f in results["C5"].findings]
        self.assertTrue(any("REQ-003.evidence boş" in m for m in c5_msgs),
                        c5_msgs)


if __name__ == "__main__":
    unittest.main()
