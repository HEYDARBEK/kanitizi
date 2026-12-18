"""Landing page ve dashboard davranış testleri (v4.5 UI).

Kapsam: anonim/oturumlu `/` yönlendirmesi, `/sample-report` servisi,
empty-state dashboard, gerçek verili son denetimler, ürün doğruluğu
(uydurma iddia yok). f-string'ler Python 3.11 uyumlu tek satırdır.
"""

import io
import tempfile
import threading
import unittest
import urllib.parse
import urllib.request
import zipfile
from http.cookiejar import CookieJar
from pathlib import Path

from tests.test_profiles import _WebBase

ROOT = Path(__file__).parent.parent


class LandingRouteTests(_WebBase):
    """`GET /` anonim → landing; oturumlu → /projects."""

    def test_anonymous_root_shows_landing(self):
        op = self._opener()
        html = op.open(self._url("/"), timeout=30).read().decode("utf-8")
        self.assertIn("kanıtıyla", html)              # hero vaat
        self.assertIn("/sample-report", html)          # örnek rapor linki
        self.assertIn("Giriş yap", html)               # CTA
        self.assertIn("register", html)                # kayıt CTA'sı
        self.assertIn("std-chip", html)                # gerçek katalog chip'leri
        self.assertIn("honesty-box", html)             # dürüst kapsam kutusu
        # katalogdaki gerçek başlık dinamik olarak görünmeli
        from kanitizi.presets import catalog
        self.assertIn(catalog()[0]["title"], html)

    def test_landing_no_false_claims(self):
        """Landing'de desteklenmeyen uygunluk iddiaları yok."""
        op = self._opener()
        html = op.open(self._url("/"), timeout=30).read().decode("utf-8")
        for yanlis in ("sertifikalı", "tam uygunluk", "ISO uyumlu",
                       "garanti eder"):
            self.assertNotIn(yanlis, html)

    def test_logged_in_root_redirects_to_projects(self):
        op = self._opener()
        self._post(op, "/register", urllib.parse.urlencode(
            {"org": "landing-org", "email": "l@t.test",
             "password": "parola-123"}).encode())
        r = op.open(self._url("/"), timeout=30)
        self.assertTrue(r.url.endswith("/projects"), r.url)

    def test_sample_report_served(self):
        op = self._opener()
        r = op.open(self._url("/sample-report"), timeout=30)
        self.assertEqual(r.status, 200)
        self.assertIn("text/html", r.headers.get("Content-Type", ""))
        body = r.read().decode("utf-8")
        self.assertIn("Kanıtİzi Denetim Raporu", body)
        self.assertIn("KAPI KARARI", body)

    def test_dashboard_empty_state_for_new_org(self):
        op = self._opener()
        self._post(op, "/register", urllib.parse.urlencode(
            {"org": "bos-org", "email": "b@t.test",
             "password": "parola-123"}).encode())
        html = op.open(self._url("/projects"), timeout=30).read()
        html = html.decode("utf-8")
        self.assertIn("Henüz projeniz yok", html)
        self.assertIn("Henüz denetim yok", html)
        self.assertIn("empty-state", html)
        # uydurma metrik yok — sayı uyduran KPI kutusu bulunmamalı
        self.assertNotIn("Toplam denetim sayısı", html)


class DashboardRecentRunsTests(_WebBase):
    """Dashboard — gerçek koşum verisiyle 'Son denetimler' bölümü."""

    def _zip_pkg(self, src: Path) -> bytes:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            for f in sorted(src.rglob("*")):
                if f.is_file():
                    z.write(f, f.relative_to(src))
        return buf.getvalue()

    def _multipart(self, fields: dict, files: list):
        boundary = "landBnd42"
        out = io.BytesIO()
        for k, v in fields.items():
            out.write(f"--{boundary}\r\nContent-Disposition: form-data; "
                      f"name=\"{k}\"\r\n\r\n{v}\r\n".encode())
        for name, fname, blob in files:
            out.write(f"--{boundary}\r\nContent-Disposition: form-data; "
                      f"name=\"{name}\"; filename=\"{fname}\"\r\n"
                      f"Content-Type: application/octet-stream\r\n\r\n"
                      .encode())
            out.write(blob)
            out.write(b"\r\n")
        out.write(f"--{boundary}--\r\n".encode())
        return out.getvalue(), f"multipart/form-data; boundary={boundary}"

    def test_recent_runs_listed_after_real_run(self):
        import time as _time
        op = self._opener()
        self._post(op, "/register", urllib.parse.urlencode(
            {"org": "dash-org", "email": "d@t.test",
             "password": "parola-123"}).encode())
        r = self._post(op, "/projects", urllib.parse.urlencode(
            {"name": "Dash Proje", "description": "",
             "preset": "generic"}).encode())
        pid = r.url.rstrip("/").split("/")[-1]
        pkg = self._zip_pkg(Path(__file__).parent / "fixtures" / "mini-good")
        body, ctype = self._multipart({}, [("files", "paket.zip", pkg)])
        req = urllib.request.Request(
            self._url(f"/projects/{pid}/packages"), data=body,
            headers={"Content-Type": ctype}, method="POST")
        op.open(req, timeout=60)
        # denetimi başlat (tek preset)
        self._post(op, f"/projects/{pid}/runs",
                   urllib.parse.urlencode({"package": self._pkg_id(pid),
                                           "preset": "generic"}).encode())
        row = None
        for _ in range(60):  # koşum bitene dek bekle (en çok ~30 sn)
            row = self.db.one(
                "SELECT status, verdict FROM runs WHERE project_id=?",
                (pid,))
            if row and row["status"] in ("done", "error"):
                break
            _time.sleep(0.5)
        self.assertIsNotNone(row, "koşum kaydı oluşmadı")
        self.assertEqual(row["status"], "done")
        html = op.open(self._url("/projects"), timeout=30).read()
        html = html.decode("utf-8")
        self.assertIn("Son denetimler", html)
        self.assertIn("Dash Proje", html)
        # gerçek karar görünür (mini-good → OK beklenir)
        self.assertIn("OK", html)
        self.assertNotIn("Henüz denetim yok", html)

    def _pkg_id(self, pid: str) -> str:
        pkgs = self.db.query(
            "SELECT id FROM packages WHERE project_id=?", (pid,))
        self.assertTrue(pkgs, "paket yüklendi mi?")
        return pkgs[0]["id"]


class LandingTemplateTests(unittest.TestCase):
    """Şablon katmanı — bağımsız render kontrolleri."""

    def test_landing_page_renders_sections(self):
        from web import templates
        html = templates.landing_page(
            [("iso26262", "ISO 26262:2 (2018)")]).decode("utf-8")
        for beklenen in ("hero", "report-preview", "std-chip",
                         "ISO 26262:2 (2018)", "honesty-box",
                         "iframe src=\"/sample-report\""):
            self.assertIn(beklenen, html)

    def test_projects_page_run_badge(self):
        from web import templates
        html = templates.projects_page(
            {"org_name": "T", "email": "t@t.test", "role": "member"},
            [], recent_runs=[{"id": "r1", "verdict": "INCOMPLETE",
                              "preset": "iso26262", "findings_total": 0,
                              "finished_at": "2026-11-03T10:00:00Z",
                              "project_name": "P"}]).decode("utf-8")
        self.assertIn("Son denetimler", html)
        self.assertIn("INCOMPLETE", html)
        self.assertNotIn("Henüz denetim yok", html)


if __name__ == "__main__":
    unittest.main()
