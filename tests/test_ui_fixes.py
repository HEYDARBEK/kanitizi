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

    def test_report_badge_tones_wcag(self):
        """Rapor inline CSS'i (render.py) WCAG AA dışı eski ton taşımaz."""
        from kanitizi import render
        for eski in ("#b7950b", "#7f8c8d;}.skip", "#d35400"):
            self.assertNotIn(eski, render._HTML_CSS)
        for yeni in ("#8a6a00", "#b34700", "#5c6b78"):
            self.assertIn(yeni, render._HTML_CSS)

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
        # koşum kimliği tabloda değil, küçük teknik referans satırında
        self.assertIn("Teknik referans — koşum:", md)
        self.assertNotIn("| Koşum kimliği |", md)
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


class Round2ReportLanguageTests(unittest.TestCase):
    """v4.4.2 — müşteri dili: iç kod yok, gerçek gerekçe, Türkçe
    kontrol adları, koşullu sonraki adım, teknik referans küçük."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="kanitizi-r2-")

    def _run(self, pkg, preset):
        return cli.run_audit(str(PKGS / pkg), self.tmp, no_llm=True,
                             preset_name=preset)

    def _run_fixture(self, name, preset):
        fix = ROOT / "tests" / "fixtures" / "v44" / name
        return cli.run_audit(str(fix), self.tmp, no_llm=True,
                             preset_name=preset)

    def _texts(self, res):
        out = Path(res["out_dir"])
        md = (out / "report.md").read_text(encoding="utf-8")
        html = (out / "report.html").read_text(encoding="utf-8")
        return md, html

    def test_incomplete_reason_translated_with_next_step(self):
        res = self._run_fixture("wrong-profile", "iso26262")
        self.assertEqual(res["manifest"].verdict, "INCOMPLETE")
        md, html = self._texts(res)
        for text in (md, html):
            self.assertIn("Profil uyuşmazlığı", text)
            self.assertNotIn("[profile_not_applicable]", text)
            self.assertIn("Sonraki adım", text)
            self.assertIn("Doğru profili seçerek denetimi yeniden "
                          "çalıştırın", text)

    def test_next_step_absent_when_reason_is_different(self):
        """Öneri yalnız gerçek neden profil uyuşmazlığıysa görünür."""
        res = self._run_fixture("missing-column", "generic")
        self.assertEqual(res["manifest"].verdict, "INCOMPLETE")
        md, html = self._texts(res)
        for text in (md, html):
            self.assertIn("Eksik iz kolonu", text)
            self.assertNotIn("Doğru profili seçerek", text)
            self.assertIn("kayıt defterine ekleyip denetimi yeniden "
                          "çalıştırın", text)

    def test_summary_carries_real_reason_not_zero(self):
        """Özet, gerçek gerekçeyi taşır — '0 gerekçeyle' çelişkisi yok."""
        res = self._run_fixture("wrong-profile", "iso26262")
        md, _ = self._texts(res)
        summary = md.split("## Yönetici özeti")[1].split("##")[0]
        self.assertIn("eşleşmedi", summary)
        self.assertNotIn("0 gerekçeyle", summary)

    def test_no_agent_mode_note_in_customer_surface(self):
        res = self._run("29148-broken", "iso29148")
        md, html = self._texts(res)
        for text in (md, html):
            self.assertNotIn("ajan modu", text)
            self.assertNotIn("Şablon özeti", text)

    def test_check_names_turkish_in_reports(self):
        res = self._run("29148-broken", "iso29148")
        md, html = self._texts(res)
        for text in (md, html):
            self.assertIn("YAML sözleşme denetimi", text)
            self.assertIn("İzlenebilirlik kapanışı", text)
            self.assertNotIn("yaml_parse_contract", text)
            self.assertNotIn("xref_docs_closure", text)

    def test_raw_check_name_kept_in_manifest(self):
        """Ham kontrol adı teknik alanda (JSON) korunur."""
        res = self._run("29148-broken", "iso29148")
        man = (Path(res["out_dir"]) / "run_manifest.json"
               ).read_text(encoding="utf-8")
        self.assertIn("yaml_parse_contract", man)

    def test_tech_ref_small_and_current_version(self):
        res = self._run("29148-broken", "iso29148")
        md, html = self._texts(res)
        from kanitizi import __version__
        self.assertIn(f"araç sürümü: v{__version__}", md)
        self.assertIn(f"v{__version__}", html)
        self.assertIn("Teknik referans", md)

    def test_meta_customer_fields_first(self):
        """Meta tablosunda karar ve bulgular koşum kimliğinden önce."""
        res = self._run("29148-broken", "iso29148")
        md, _ = self._texts(res)
        meta = md.split("| Alan | Değer |")[1].split("<small>")[0]
        self.assertLess(meta.find("Kapı kararı"),
                        meta.find("Dosya sayısı"))
        self.assertNotIn("Koşum kimliği", meta)  # tablodan çıktı


class MobileNavTests(unittest.TestCase):
    """v4.4.2 — hamburger menü: erişilebilir tetikleyici + panel."""

    def test_nav_toggle_button_with_aria(self):
        from web import templates
        html = templates.page("T", "b", user={
            "role": "owner", "org_name": "O", "email": "a@b.c",
            "org_plan": "pilot"}).decode("utf-8")
        self.assertIn('class="nav-toggle"', html)
        self.assertIn('aria-expanded="false"', html)
        self.assertIn('aria-controls="navMenu"', html)
        self.assertIn('id="navMenu"', html)
        # menü öğeleri panel içinde kalmalı
        for item in ("Kullanıcılar", "Denetim kaydı", "Standartlar",
                     "Çıkış"):
            self.assertIn(item, html)

    def test_css_has_hamburger_rules(self):
        self.assertIn(".nav-toggle{display:none", CSS)
        self.assertIn(".nav-right.open{display:flex", CSS)
        self.assertIn("@media(max-width:640px)", CSS)

    def test_appjs_has_toggle_logic(self):
        js_text = (ROOT / "web" / "static" / "app.js"
                   ).read_text(encoding="utf-8")
        self.assertIn("navToggle", js_text)
        self.assertIn("aria-expanded", js_text)
        self.assertIn("Escape", js_text)

    def test_web_incomplete_reasons_translated(self):
        from web import templates
        run = {"id": "r1", "status": "done", "verdict": "INCOMPLETE",
               "findings_total": 0, "findings_by_priority": "{}",
               "preset": "iso26262", "project_id": "p1",
               "package_name": "pkg",
               "incomplete_reasons": [
                   {"code": "profile_not_applicable",
                    "message": "profil iso26262 gereksinim önekleri "
                               "eşleşmedi"}]}
        html = templates.run_page(
            {"role": "member", "org_name": "T", "email": "t@t.test"},
            run).decode("utf-8")
        self.assertIn("Profil uyuşmazlığı", html)
        self.assertNotIn("[profile_not_applicable]", html)
        self.assertIn("Doğru profili seçerek", html)


if __name__ == "__main__":
    unittest.main()
