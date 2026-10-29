"""A1 — Check birim testleri: bilinen-doğru pakette temiz, bilinen-hatalıda bulgu."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kanitizi.checks import run_checks  # noqa: E402
from kanitizi.discovery import TargetContext  # noqa: E402
from tests.helpers import MINI_GOOD, make_bad  # noqa: E402


def _findings(path):
    ctx = TargetContext(path)
    results = run_checks(ctx)
    return {r.check_id: r for r in results}


class GoodPackageTests(unittest.TestCase):
    """Bilinen-doğru pakette hiçbir check hata/warning üretmemeli."""

    @classmethod
    def setUpClass(cls):
        cls.results = _findings(MINI_GOOD)

    def test_all_checks_run(self):
        self.assertEqual(set(self.results), {"C1", "C2", "C3", "C4", "C5", "C6", "C7"})

    def test_no_errors_or_warnings(self):
        for cid, res in self.results.items():
            for f in res.findings:
                self.assertNotIn(
                    f.severity, ("error", "warning"),
                    f"{cid} temiz pakette bulgu üretti: {f.message}")
            self.assertEqual(res.status, "pass", cid)


class BadPackageTests(unittest.TestCase):
    """Bilinen-hatalı pakette her hedef bozulma ilgili check tarafından yakalanmalı."""

    @classmethod
    def setUpClass(cls):
        import tempfile
        cls.tmp = tempfile.TemporaryDirectory()
        cls.bad = make_bad(Path(cls.tmp.name) / "mini-bad")
        cls.results = _findings(cls.bad)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def _msgs(self, cid):
        return [f.message for f in self.results[cid].findings]

    def test_c1_yaml_parse_error(self):
        self.assertTrue(any("YAML parse hatası" in m for m in self._msgs("C1")))

    def test_c2_invalid_schema(self):
        self.assertTrue(any("Geçersiz JSON Schema" in m for m in self._msgs("C2")))

    def test_c3_missing_doc(self):
        self.assertTrue(any("D99" in m for m in self._msgs("C3")))

    def test_c4_broken_link(self):
        self.assertTrue(any("yok.md" in m for m in self._msgs("C4")))

    def test_c5_missing_fr(self):
        fr = [m for m in self._msgs("C5") if "FR-002" in m and "kapanışı eksik" in m]
        self.assertTrue(fr, "FR-002 eksikliği C5 tarafından raporlanmadı")

    def test_c6_dangling_and_duplicate(self):
        msgs = self._msgs("C6")
        self.assertTrue(any("TEST-999" in m for m in msgs))
        self.assertTrue(
            any("TEST-001" in m and "birden fazla girdiye bağlanan" in m for m in msgs))

    def test_c7_missing_status(self):
        self.assertTrue(any("D04" in m and "Status" in m for m in self._msgs("C7")))

    def test_c5_priority_is_p0(self):
        from kanitizi.agent import triage
        c5 = self.results["C5"]
        triaged = triage(list(c5.findings))
        p0 = [f for f in triaged if "kapanışı eksik" in f.message]
        self.assertTrue(p0)
        self.assertEqual(p0[0].priority, "P0")


if __name__ == "__main__":
    unittest.main()
