"""Kanıtİzi Web güvenlik sertleştirme testleri (v4.1 denetim düzeltmeleri).

Kapsam — pilot öncesi denetimde bulunan ve düzeltilen açıklar:
  1. Content-Length zehirlenmesi (negatif/sayısal olmayan → iş parçacığı
     takılması yerine 400).
  2. Oturum belirteci DB'de SHA-256 özetiyle saklanır (DB sızıntısında
     çerezler geçersiz).
  3. Bilinmeyen e-postada giriş süresi eşitlenir (kullanıcı sayımı).
  4. PBKDF2 iterasyon sayısı OWASP 2023 önerisi (600k).
  5. Yeniden başlatma kurtarması: eski queued/running koşumlar hataya döner.
  6. 500 sayfası istisna ayrıntısını sızdırmaz; iz kodu döner.
  7. Kimlik doğrulamalı yanıtlar Cache-Control: no-store taşır.
  8. Kayıt uç noktası hız sınırına takılır.
  9. Dosya adı sertleştirmesi: Windows ayrılmış adlar, sondaki nokta/boşluk.
 10. Soket zaman aşımı tanımlı (slowloris'e karşı).
"""

from __future__ import annotations

import hashlib
import http.client
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock
import urllib.error
import urllib.parse
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from web import auth, storage, templates        # noqa: E402
from web.app import Handler, create_app        # noqa: E402
from web.db import Database                    # noqa: E402


class SecurityE2ETests(unittest.TestCase):
    """Gerçek sunucu over gerçek soket."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="kanitizi-sec-"))
        cls.db = Database(cls.tmp / "k.db")
        cls.server = create_app(cls.db, cls.tmp)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever,
                                       daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)

    def _url(self, path="/"):
        return f"http://127.0.0.1:{self.port}{path}"

    def _opener(self):
        return urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(CookieJar()))

    def _post_form(self, opener, path, fields):
        data = urllib.parse.urlencode(fields).encode()
        req = urllib.request.Request(self._url(path), data=data,
                                     headers={"Content-Type":
                                              "application/x-www-form-urlencoded"},
                                     method="POST")
        return opener.open(req, timeout=30)

    # ------------------------------------------------ 1. Content-Length
    def _raw_post(self, path, cl_value):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            conn.putrequest("POST", path)   # Host başlığını putrequest ekler
            conn.putheader("Content-Type", "application/x-www-form-urlencoded")
            conn.putheader("Content-Length", cl_value)
            conn.endheaders()
            return conn.getresponse()
        except Exception:
            conn.close()
            raise

    def test_content_length_negative_rejected(self):
        # read(-1) = EOF'ya kadar bloklama yerine anında 400
        resp = self._raw_post("/login", "-1")
        with resp:
            self.assertEqual(resp.status, 400)
            self.assertIn(b"Ge\xc3\xa7ersiz istek", resp.read())

    def test_content_length_garbage_rejected(self):
        resp = self._raw_post("/login", "abc")
        with resp:
            self.assertEqual(resp.status, 400)

    # ------------------------------------------------ 2. oturum hash'i
    def test_session_token_hashed_in_db(self):
        jar = CookieJar()
        op = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(jar))
        self._post_form(op, "/register",
                        {"org": "Hash Test", "email": "hash@t.test",
                         "password": "parola-123", "brand": ""})
        cookie = next(c for c in jar if c.name == "kanitizi_session")
        raw = cookie.value
        user = self.db.one("SELECT id FROM users WHERE email='hash@t.test'")
        stored = self.db.one("SELECT token FROM sessions WHERE user_id=?",
                             (user["id"],))["token"]
        self.assertNotEqual(stored, raw)            # düz metin saklanmaz
        self.assertEqual(stored,
                         hashlib.sha256(raw.encode()).hexdigest())

    # ------------------------------------------------ 3. zamanlama
    def test_login_unknown_email_pays_pbkdf2_cost(self):
        t0 = time.monotonic()
        result = auth.login(self.db, "yok@boyle.test", "yanlis-parola")
        elapsed = time.monotonic() - t0
        self.assertIsNone(result)
        # sahte doğrulama çalışıyor: PBKDF2 maliyeti ödenmiş olmalı
        self.assertGreaterEqual(elapsed, 0.05)

    # ------------------------------------------------ 4. PBKDF2
    def test_pbkdf2_owasp_iteration_count(self):
        h = auth.hash_password("test-parola")
        self.assertTrue(h.startswith("pbkdf2$600000$"))
        self.assertTrue(auth.verify_password("test-parola", h))
        self.assertFalse(auth.verify_password("baska", h))

    # ------------------------------------------------ 5. restart kurtarması
    def test_restart_marks_stale_runs_error(self):
        # org + proje + paket + 'queued' koşum satırı yerleştir
        org = auth.register(self.db, "Restart Org", "rst@t.test", "parola-123")
        self.db.execute(
            "INSERT INTO projects(id, org_id, name, description, preset, "
            "created_by, created_at) VALUES('prj-rst', ?, 'Restart', '', "
            "'generic', ?, datetime('now'))", (org["org_id"], org["id"]))
        self.db.execute(
            "INSERT INTO packages(id, org_id, project_id, display_name, "
            "storage_path, file_count, uploaded_by, created_at) "
            "VALUES('pkg-rst', ?, 'prj-rst', 'p', 'p', 1, ?, datetime('now'))",
            (org["org_id"], org["id"]))
        self.db.execute(
            "INSERT INTO runs(id, org_id, project_id, package_id, "
            "engine_run_id, preset, status, queued_at) "
            "VALUES('run-rst', ?, 'prj-rst', 'pkg-rst', 'e-rst', 'generic', "
            "'running', datetime('now'))", (org["org_id"],))
        # yeni sunucu örneği (yeniden başlatma) → kurtarma tetiklenir.
        # Not: serve_forever başlatılmadı — shutdown() sonsuz bekler,
        # yalnızca dinleme yuvası kapatılır.
        server2 = create_app(self.db, self.tmp)
        try:
            row = self.db.one("SELECT status, error FROM runs "
                              "WHERE id='run-rst'")
            self.assertEqual(row["status"], "error")
            self.assertIn("yeniden ba", row["error"])
        finally:
            server2.server_close()

    # ------------------------------------------------ 6. 500 sızıntısı
    def test_500_page_hides_exception_detail(self):
        op = self._opener()
        self._post_form(op, "/register",
                        {"org": "Err Org", "email": "err@t.test",
                         "password": "parola-123", "brand": ""})
        secret = "GIZLI-IC-YOL-C:/Users/x/secret.sql"
        with unittest.mock.patch.object(
                templates, "projects_page",
                side_effect=RuntimeError(secret)):
            with self.assertRaises(urllib.error.HTTPError) as cm:
                op.open(self._url("/projects"), timeout=30)
            self.assertEqual(cm.exception.code, 500)
            body = cm.exception.read().decode("utf-8")
        self.assertNotIn(secret, body)              # ayrıntı sızamaz
        self.assertIn("iz kodu", body)               # destek için iz kodu

    # ------------------------------------------------ 7. önbellek
    def test_cache_control_no_store_on_pages_and_reports(self):
        op = self._opener()
        self._post_form(op, "/register",
                        {"org": "Cache Org", "email": "cache@t.test",
                         "password": "parola-123", "brand": ""})
        with op.open(self._url("/projects"), timeout=10) as r:
            self.assertEqual(r.headers.get("Cache-Control"), "no-store")

    def test_browser_security_headers_on_html(self):
        with self._opener().open(self._url("/login"), timeout=10) as r:
            csp = r.headers.get("Content-Security-Policy", "")
            self.assertIn("object-src 'none'", csp)
            self.assertIn("form-action 'self'", csp)
            self.assertEqual(r.headers.get("X-Frame-Options"), "SAMEORIGIN")
            self.assertIn("camera=()", r.headers.get("Permissions-Policy", ""))

    # ------------------------------------------------ 8. kayıt limiti
    def test_register_rate_limited(self):
        for i in range(6):   # 5 başarısız deneme = kilit (login limitiyle eş)
            try:
                self._post_form(self._opener(), "/register",
                                {"org": f"Spam {i}", "email": "x@x.test",
                                 "password": "kisa", "brand": ""})
            except urllib.error.HTTPError:
                pass         # 400 (doğrulama hatası) beklenir
        try:
            r = self._post_form(self._opener(), "/register",
                                {"org": "Spam Son", "email": "y@y.test",
                                 "password": "parola-123", "brand": ""})
            code = r.status
            r.read()
        except urllib.error.HTTPError as exc:
            code = exc.code
        self.assertEqual(code, 429)
        # sonraki testler HTTP kaydı kullanıyor: kilidi bırak
        Handler.limiter.record_success("reg:127.0.0.1")

    # ------------------------------------------------ 10. soket zaman aşımı
    def test_handler_socket_timeout_configured(self):
        self.assertEqual(Handler.timeout, 120)


class FilenameHardeningTests(unittest.TestCase):
    def test_windows_reserved_names_rejected(self):
        for bad in ("CON.md", "con.yaml", "PRN", "aux.txt",
                    "COM1.json", "lpt9.docx"):
            with self.assertRaises(storage.StorageError):
                storage.sanitize_name(bad)

    def test_trailing_dot_and_space_rejected(self):
        for bad in ("rapor.", "x. ", "x."):
            with self.assertRaises(storage.StorageError):
                storage.sanitize_name(bad)
        # sondaki/ baştaki boşluk temizlenerek güvenli ad üretilir
        self.assertEqual(storage.sanitize_name(" rapor "), "rapor")

    def test_normal_names_still_accepted(self):
        for ok in ("rapor.md", "kontrol.PRJ", "COMPORT.md", "traceability-registry.yaml"):
            self.assertEqual(storage.sanitize_name(ok), ok)


if __name__ == "__main__":
    unittest.main()
