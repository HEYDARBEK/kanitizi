"""Pilot öncesi UI düzeltmeleri — regresyon testleri.

Kapsam (kullanıcı talebi): mobil taşma, WCAG kontrast, erişilebilirlik
(role=alert, :focus-visible), rapor dili (D18/T1 iç kodları, mutlak yol,
yönetici özeti yapısı). Görsel kalite tek başına bu testlerle kanıtlanmış
sayılmaz — canlı tarayıcı doğrulaması ayrıca yapılır.
"""

import tempfile
import unittest
from pathlib import Path

from kanitizi import cli

ROOT = Path(__file__).parent.parent
CSS = (ROOT / "web" / "static" / "style.css").read_text(encoding="utf-8")
PKGS = ROOT / "eval" / "pkgs"


class CssFixTests(unittest.TestCase):
    """web/static/style.css — mobil, kontrast, odak kuralları."""

    def test_focus_visible_rules(self):
        self.assertIn(":focus-visible", CSS)

    def test_mobile_media_queries(self):
        """Mobil blok: nav taşma çözümü + grid + konteyner daraltma."""
        self.assertIn("@media(max-width:860px)", CSS)
        media = CSS.split("@media(max-width:860px)")[1]
        for rule in (".topnav", ".nav-right", ".grid-2"):
            self.assertIn(rule, media)

    def test_cards_confine_overflow(self):
        """Geniş tablolar kart içinde kontrollü yatay kaydırmaya düşer."""
        self.assertIn("overflow-x:auto", CSS)

    def test_badge_incomplete_class(self):
        self.assertIn(".badge-incomplete", CSS)

    def test_incomplete_badge_contrast_aa(self):
        """#8a6a00 zemininde beyaz metin WCAG AA (>= 4.5) sağlar."""
        def lum(hexcolor):
            c = [int(hexcolor[i:i + 2], 16) / 255 for i in (0, 2, 4)]
            f = [v / 12.92 if v <= 0.03928
                 else ((v + 0.055) / 1.055) ** 2.4 for v in c]
            return 0.2126 * f[0] + 0.7152 * f[1] + 0.0722 * f[2]
        ratio = (1.0 + 0.05) / (lum("8a6a00") + 0.05)
        self.assertGreaterEqual(ratio, 4.5)


class AccessibilityTests(unittest.TestCase):
    def test_flash_error_has_alert_role(self):
        from web import templates
        html = templates.login_page(error="E-posta veya parola hatalı.")
        self.assertIn(b'role="alert"', html)

    def test_flash_info_is_polite_live(self):
        from web import templates
        html = templates.page("T", "govde", flash="Kaydedildi.",
                              flash_kind="info")
        self.assertIn(b'aria-live="polite"', html)

    def test_labels_wrap_inputs(self):
        """Form etiketleri girdileri dolaylı sarar (implicit label)."""
        from web import templates
        html = templates.login_page().decode("utf-8")
        self.assertIn("<label>E-posta<input", html)
        self.assertIn("<label>Parola<input", html)

    def test_verdict_badges_distinguish_by_text_and_icon(self):
        from web import templates
        run = {"id": "r1", "status": "done", "verdict": "INCOMPLETE",
               "findings_total": 0, "findings_by_priority": "{}",
               "preset": "iso26262", "project_id": "p1",
               "package_name": "pkg", "incomplete_reasons": []}
        html = templates.run_page(
            {"role": "member", "org_name": "Test", "email": "t@t.test"},
            run).decode("utf-8")
        self.assertIn("\u26a0", html)             # ⚠ ikonu
        self.assertIn("değerlendirilemedi", html)  # metin niteliği
        self.assertIn("badge-incomplete", html)


class ReportLanguageTests(unittest.TestCase):
    """Rapor yüzeyi: iç kod yok, mutlak yol yok, özet yapısı."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="kanitizi-uifix-")

    def _run(self, pkg="29148-broken", preset="iso29148"):
        return cli.run_audit(str(PKGS / pkg), self.tmp, no_llm=True,
                             preset_name=preset)

    def test_no_internal_codes_in_report(self):
        res = self._run()
        out = Path(res["out_dir"])
        for name in ("report.md", "report.html"):
            text = (out / name).read_text(encoding="utf-8")
            self.assertNotIn("D18", text, f"{name} ic kod tasimamali")
            self.assertNotIn("D19", text)
            self.assertNotIn("(T1", text)

    def test_no_absolute_target_path_in_exports(self):
        """Manifest/rapor dışa aktarımlarında mutlak yerel yol yok."""
        res = self._run()
        out = Path(res["out_dir"])
        man = (out / "run_manifest.json").read_text(encoding="utf-8")
        self.assertNotIn("C:", man)
        self.assertNotIn("\\\\", man)
        for name in ("report.md", "report.html"):
            text = (out / name).read_text(encoding="utf-8")
            self.assertNotIn("C:", text)
        # hedef satırı yalnız dizin adı taşır
        self.assertEqual(res["manifest"].target_path, "29148-broken")

    def test_report_title_carries_target_not_run_id(self):
        res = self._run()
        out = Path(res["out_dir"])
        md = (out / "report.md").read_text(encoding="utf-8")
        self.assertIn("# Kanıtİzi Denetim Raporu — 29148-broken", md)
        self.assertIn("Koşum kimliği", md)  # run_id meta tablosunda
        html = (out / "report.html").read_text(encoding="utf-8")
        self.assertIn(
            "<title>Kanıtİzi Denetim Raporu — 29148-broken</title>", html)

    def test_executive_summary_structure(self):
        """Şablon özeti: karar, gerekçe, bulgu sayısı, öncelikli bulgu,
        kapsam — bu sırayla ve bu başlıkla."""
        res = self._run()
        md = (Path(res["out_dir"]) / "report.md").read_text(encoding="utf-8")
        summary = md.split("## Yönetici özeti")[1].split("##")[0]
        for key in ("Kapı kararı:", "Gerekçe:", "Bulgu sayısı:",
                    "Öncelikli bulgu:", "Kapsam:"):
            self.assertIn(key, summary)
        self.assertLess(summary.find("Kapı kararı:"),
                        summary.find("Gerekçe:"))
        self.assertIn("registry", summary)  # öncelikli bulgu metni görünür

    def test_limitations_are_customer_facing(self):
        """Bilinen sınırlamalar: geliştirici iç referansı yok."""
        from kanitizi.cli import KNOWN_LIMITATIONS
        joined = " ".join(KNOWN_LIMITATIONS)
        self.assertNotIn("evaluate.py", joined)
        self.assertNotIn("v2 kapsamı", joined)
        self.assertIn("anlamsal", joined)


if __name__ == "__main__":
    unittest.main()
