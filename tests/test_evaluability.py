"""v4.4 — Değerlendirilebilirlik (evaluability) testleri.

Beklenen sonuçlar tests/fixtures/v44 paketlerinin yanındaki elle
yazılmış açıklamalardan gelir; koşum çıktısından türetilmemiştir
(kullanıcı talebi 5: bağımsız test vakaları).

Durum modeli (v4.4):
  HOLD        — P0/P1 bulgu var (öncelik en yüksek; değişmedi)
  INCOMPLETE  — P0/P1 yok + en az bir değerlendirilebilirlik gerekçesi
  OK          — P0/P1 yok + gerekçe yok (yalnız gerçekten tamamlanmış
                ve kapsam koşullarını karşılamış denetim)

Gerekçe kodları:
  profile_not_applicable — üye profilin gereksinim önekleri pakette
                           hiçbir gereksinimle eşleşmedi
  missing_link_column    — profilin zorunlu kıldığı iz kolonu
                           registry'de hiç yok
  check_error            — bir kontrol teknik hata ile çalıştırılamadı
"""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from kanitizi import cli

FIX = Path(__file__).parent / "fixtures" / "v44"


class EvaluabilityTests(unittest.TestCase):
    """INCOMPLETE durum modeli — yanlış OK'nun önlenmesi."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="kanitizi-eval-")

    def _run(self, pkg, preset="generic", **kw):
        return cli.run_audit(str(FIX / pkg), self.tmp, no_llm=True,
                             preset_name=preset, **kw)

    @staticmethod
    def _reason_codes(res):
        return [r["code"] for r in res["manifest"].incomplete_reasons]

    # ---- mevcut davranış korunur (temiz paket reddedilmez) ----

    def test_good_package_ok(self):
        """Tam kapanışlı paket: OK, 0 bulgu (elle beklenen)."""
        res = self._run("good")
        self.assertEqual(res["verdict"], "OK")
        self.assertEqual(len(res["findings"]), 0)
        self.assertEqual(res["manifest"].incomplete_reasons, [])

    def test_empty_values_warns_but_not_incomplete(self):
        """Kolon VAR + değer boş: mevcut P2 uyarısı korunur; paket
        yanlışlıkla INCOMPLETE/OK-dışı yapılmaz (temiz reddi yok)."""
        res = self._run("empty-values")
        self.assertEqual(res["verdict"], "OK")
        msgs = [f.message for f in res["findings"]]
        self.assertTrue(any("UR-001.tests boş" in m for m in msgs))
        self.assertEqual(self._reason_codes(res), [])

    # ---- yeni davranış: sessiz geçiş → INCOMPLETE ----

    def test_wrong_profile_incomplete(self):
        """Yanlış profil + paket: iso26262 önekleri (REQ/FR/SR/...)
        UR-001 ile eşleşmez → INCOMPLETE, gerekçe profil bazında.
        (v4.3 davranışı: sessiz OK — yanlış olumlu.)"""
        res = self._run("wrong-profile", preset="iso26262")
        self.assertEqual(res["verdict"], "INCOMPLETE")
        reasons = res["manifest"].incomplete_reasons
        self.assertEqual(len(reasons), 1)
        self.assertEqual(reasons[0]["code"], "profile_not_applicable")
        self.assertEqual(reasons[0]["profile"], "iso26262")

    def test_wrong_profile_clean_with_right_preset(self):
        """Aynı paket doğru profille temiz: INCOMPLETE bir yanlış
        pozitif kaynağı değil, profil-paket uyumsuzluk göstergesi."""
        res = self._run("wrong-profile", preset="generic")
        self.assertEqual(res["verdict"], "OK")
        self.assertEqual(len(res["findings"]), 0)

    def test_missing_column_incomplete(self):
        """Zorunlu iz kolonu registry'de hiç yok → kapanış bu alan
        için doğrulanamaz → INCOMPLETE + missing_link_column.
        (v4.3 davranışı: sessiz OK.)"""
        res = self._run("missing-column")
        self.assertEqual(res["verdict"], "INCOMPLETE")
        reasons = res["manifest"].incomplete_reasons
        self.assertIn("missing_link_column",
                      [r["code"] for r in reasons])
        col = [r for r in reasons
               if r["code"] == "missing_link_column"][0]
        self.assertEqual(col["field"], "tests")
        # bulgu ÜRETİLMEZ — bulgu seti geriye uyumlu kalır
        self.assertEqual(len(res["findings"]), 0)

    def test_no_requirements_incomplete(self):
        """Dokümanlarda hiç gereksinim id'si yok → tek önek bile
        eşleşmedi → INCOMPLETE; registry girdileri orphan P2 kalır.
        (v4.3 davranışı: yalnız orphan P2 ile OK.)"""
        res = self._run("no-requirements")
        self.assertEqual(res["verdict"], "INCOMPLETE")
        self.assertIn("profile_not_applicable", self._reason_codes(res))
        msgs = [f.message for f in res["findings"]]
        self.assertTrue(any("tanımsız id" in m for m in msgs))

    def test_check_error_incomplete(self):
        """Teknik hata ile çalışamayan kontrol → INCOMPLETE.
        (v4.3 davranışı: findings boşsa OK — teknik yanlış olumlu.)
        Eksik girdi ile teknik hata ayrı kodlar taşır."""
        from kanitizi.models import CheckResult
        fake = [CheckResult("C5", "traceability_closure", "error", [],
                            error="ValueError: test amaçlı hata")]
        with mock.patch("kanitizi.cli.run_checks", return_value=fake):
            res = self._run("good")
        self.assertEqual(res["verdict"], "INCOMPLETE")
        reasons = res["manifest"].incomplete_reasons
        err = [r for r in reasons if r["code"] == "check_error"]
        self.assertEqual(len(err), 1)
        self.assertEqual(err[0]["check"], "C5")
        self.assertNotIn("missing_link_column", self._reason_codes(res))

    def test_multi_profile_reasons_name_each_profile(self):
        """Çoklu seçimde uygulanamazlık gerekçesi her üye profili
        ayrı adlandırır (bulgu atfıyla tutarlı)."""
        res = self._run("wrong-profile", preset="iso26262,iec62304")
        self.assertEqual(res["verdict"], "INCOMPLETE")
        named = [r["profile"] for r in res["manifest"].incomplete_reasons
                 if r["code"] == "profile_not_applicable"]
        self.assertEqual(sorted(named), ["iec62304", "iso26262"])

    def test_hold_priority_over_incomplete(self):
        """P0 bulgu varken INCOMPLETE gerekçesi kararı EZMEZ:
        HOLD önceliklidir; gerekçeler yine kaydedilir."""
        from pathlib import Path as _P
        pkgs = _P(__file__).parent.parent / "eval" / "pkgs"
        res = cli.run_audit(str(pkgs / "29148-broken"), self.tmp,
                            no_llm=True,
                            preset_name="iso29148,iec61508")
        self.assertEqual(res["verdict"], "HOLD")
        self.assertIn("profile_not_applicable", self._reason_codes(res))

    # ---- determinizm ve tutarlılık ----

    def test_repeat_runs_deterministic(self):
        """Aynı paket tekrarlı koşumda aynı bulgu kümesi ve karar."""
        r1 = self._run("wrong-profile", preset="iso26262")
        r2 = self._run("wrong-profile", preset="iso26262")
        k = lambda res: sorted((f.check_id, f.message)
                               for f in res["findings"])
        self.assertEqual(k(r1), k(r2))
        self.assertEqual(r1["verdict"], r2["verdict"])
        self.assertEqual(self._reason_codes(r1), self._reason_codes(r2))

    def test_manifest_json_carries_reasons(self):
        res = self._run("missing-column")
        man = json.loads((Path(res["out_dir"]) /
                          "run_manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(man["verdict"], "INCOMPLETE")
        self.assertTrue(man["incomplete_reasons"])
        self.assertEqual(man["incomplete_reasons"][0]["code"],
                         "missing_link_column")

    def test_reports_carry_incomplete_section(self):
        """Markdown ve HTML raporlarında değerlendirilemedi bölümü."""
        res = self._run("missing-column")
        out = Path(res["out_dir"])
        md = (out / "report.md").read_text(encoding="utf-8")
        self.assertIn("**INCOMPLETE**", md)
        self.assertIn("Değerlendirilemedi", md)
        html = (out / "report.html").read_text(encoding="utf-8")
        self.assertIn("INCOMPLETE", html)
        self.assertIn("verdict-INCOMPLETE", html)

    def test_cli_exit_code_and_output(self):
        """--fail-on-hold INCOMPLETE'ta da kapıyı kapatır (çıkış 1)
        ve gerekçeler konsola yazılır."""
        import contextlib, io
        buf_out, buf_err = io.StringIO(), io.StringIO()
        argv = ["--target", str(FIX / "missing-column"),
                "--out", self.tmp + "/cliout", "--no-llm",
                "--fail-on-hold"]
        with contextlib.redirect_stdout(buf_out), \
                contextlib.redirect_stderr(buf_err):
            code = cli.main(argv)
        self.assertEqual(code, 1)
        self.assertIn("INCOMPLETE", buf_out.getvalue())
        self.assertIn("tests", buf_out.getvalue())


if __name__ == "__main__":
    unittest.main()
