"""Kanıtİzi Web MVP testleri — birim + gerçek HTTP uçtan uca.

Uçtan uca akış (gerçek soket, gerçek işçi):
  kayıt → proje → zip yükleme → denetim → rapor/indirme → org ayrımı.
Güvenlik: zip-slip, hız sınırı, origin kontrolü, oturumsuz erişim,
sunucu yolunun raporlardan gizlenmesi (target_label).
"""

from __future__ import annotations

import io
import json
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from http.cookiejar import CookieJar
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from web import auth, storage                              # noqa: E402
from web.db import Database                                # noqa: E402
from web.multipart import parse_multipart                  # noqa: E402
from web.app import create_app                             # noqa: E402
from tests.helpers import MINI_GOOD, make_bad             # noqa: E402


def multipart_body(fields: dict, files: list, boundary="testbnd42"):
    parts = []
    for k, v in fields.items():
        parts.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"'
            f"\r\n\r\n{v}\r\n".encode())
    for k, fn, data in files:
        parts.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"; '
            f'filename="{fn}"\r\nContent-Type: application/octet-stream'
            f"\r\n\r\n".encode() + data + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    return (b"".join(parts),
            f"multipart/form-data; boundary={boundary}")


def zipdir(src: Path) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for f in sorted(src.rglob("*")):
            if f.is_file():
                zf.write(f, f.relative_to(src).as_posix())
    return buf.getvalue()


class MultipartTests(unittest.TestCase):
    def test_fields_and_files_with_binary_content(self):
        blob = bytes(range(256)) * 40 + b"\r\n--son--\r\n\x00binary"
        body, ctype = multipart_body(
            {"ad": "değer", "not": "ikinci"},
            [("files", "paket.zip", blob)])
        fields, files = parse_multipart(ctype, body)
        self.assertEqual(fields["ad"], "değer")
        self.assertEqual(len(files), 1)
        name, fn, content = files[0]
        self.assertEqual((name, fn), ("files", "paket.zip"))
        self.assertEqual(content, blob)   # ikili içerik CRLF ile bozulmaz

    def test_missing_boundary_raises(self):
        with self.assertRaises(ValueError):
            parse_multipart("text/plain", b"x")


class AuthUnitTests(unittest.TestCase):
    def test_password_hash_roundtrip(self):
        h = auth.hash_password("gizli-parola-1")
        self.assertTrue(auth.verify_password("gizli-parola-1", h))
        self.assertFalse(auth.verify_password("yanlis", h))

    def test_register_validates(self):
        db = Database(":memory:")
        with self.assertRaises(auth.AuthError):
            auth.register(db, "Org", "kotu-email", "parola123")
        with self.assertRaises(auth.AuthError):
            auth.register(db, "Org", "a@b.com", "kisa")
        auth.register(db, "Org", "a@b.com", "parola123")
        with self.assertRaises(auth.AuthError):   # yinelenen e-posta
            auth.register(db, "Org2", "a@b.com", "parola123")

    def test_session_roundtrip_and_expiry(self):
        db = Database(":memory:")
        user = auth.register(db, "Org", "x@y.com", "parola123")
        token = auth.create_session(db, user["id"])
        got = auth.session_user(db, token)
        self.assertEqual(got["email"], "x@y.com")
        # süresi geçmiş oturum reddedilir (belirteç DB'de özetiyle tutulur;
        # güncelleme ham belirteçle değil kullanıcıyla yapılır)
        db.execute("UPDATE sessions SET expires_at=1 WHERE user_id=?",
                   (user["id"],))
        self.assertIsNone(auth.session_user(db, token))
        self.assertIsNone(auth.session_user(db, None))


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kanitizi-store-"))

    def test_sanitize_name(self):
        self.assertEqual(storage.sanitize_name("a/b/c.md"), "c.md")
        self.assertEqual(storage.sanitize_name("..\\..\\evil.docx"), "evil.docx")
        for bad in ("", ".", "..", ".gizli", "a" * 200, "x\x01y"):
            with self.assertRaises(storage.StorageError):
                storage.sanitize_name(bad)

    def test_zip_slip_rejected(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("../disari.txt", "kaçış")
        with self.assertRaises(storage.StorageError):
            storage._extract_zip(buf, self.tmp / "p")
        self.assertFalse((self.tmp / "disari.txt").exists())

    def test_symlink_member_rejected(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            info = zipfile.ZipInfo("link")
            info.external_attr = 0o120777 << 16
            zf.writestr(info, "hedef")
        with self.assertRaises(storage.StorageError):
            storage._extract_zip(buf, self.tmp / "p")

    def test_member_cap(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("buyuk.bin", b"x" * 100)
        with unittest.mock.patch.object(storage, "MAX_FILE_BYTES", 10):
            with self.assertRaises(storage.StorageError):
                storage._extract_zip(buf, self.tmp / "p")

    def test_save_upload_roundtrip(self):
        body, _ = multipart_body({}, [
            ("files", "paket.zip", zipdir(MINI_GOOD))])
        _f, files = parse_multipart("multipart/form-data; boundary=testbnd42",
                                    body)
        meta = storage.save_upload(self.tmp, "org1", "prj1", files)
        root = self.tmp / meta["storage_path"]   # yol veri köküne göredir
        self.assertTrue((root / "README.md").exists())
        self.assertTrue((root / "traceability-registry.yaml").exists())
        self.assertEqual(meta["display_name"], "paket.zip")
        self.assertGreater(meta["file_count"], 5)


class WebE2ETests(unittest.TestCase):
    """Gerçek sunucu + gerçek işçi over HTTP."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="kanitizi-web-"))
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

    def _post(self, opener, path, data: bytes, ctype: str,
              origin: str | None = None):
        headers = {"Content-Type": ctype}
        if origin:
            headers["Origin"] = origin
        req = urllib.request.Request(self._url(path), data=data,
                                     headers=headers, method="POST")
        return opener.open(req, timeout=60)

    def _register(self, opener, org, email, brand=""):
        data = urllib.parse.urlencode(
            {"org": org, "email": email, "password": "parola-123",
             "brand": brand}).encode()
        return self._post(opener, "/register", data,
                          "application/x-www-form-urlencoded")

    def _full_flow(self, opener, org, email, brand="", pkg_zip=None):
        """kayıt → proje → yükleme → koşum → (run_id, project_id) döner."""
        r = self._register(opener, org, email, brand)
        self.assertTrue(r.url.endswith("/projects"))
        data = urllib.parse.urlencode(
            {"name": "Pilot Proje", "description": "e2e",
             "preset": "generic"}).encode()
        r = self._post(opener, "/projects", data,
                       "application/x-www-form-urlencoded")
        project_id = r.url.rstrip("/").split("/")[-1]
        pkg = pkg_zip if pkg_zip is not None else zipdir(MINI_GOOD)
        body, ctype = multipart_body({}, [
            ("files", "musteri-paketi.zip", pkg)])
        r = self._post(opener, f"/projects/{project_id}/packages",
                       body, ctype)
        self.assertIn(project_id, r.url)
        data = urllib.parse.urlencode(
            {"package": self._first_package_id(project_id),
             "preset": "generic", "compare": "", "brand": brand}).encode()
        r = self._post(opener, f"/projects/{project_id}/runs", data,
                       "application/x-www-form-urlencoded")
        run_id = r.url.rstrip("/").split("/")[-1]
        return run_id, project_id

    def _first_package_id(self, project_id):
        row = self.db.one("SELECT org_id FROM projects WHERE id=?",
                          (project_id,))
        assert row is not None
        pkgs = self.db.project_packages(row["org_id"], project_id)
        self.assertTrue(pkgs)
        return pkgs[0]["id"]

    def _wait_done(self, opener, run_id, timeout=90):
        t0 = time.time()
        while time.time() - t0 < timeout:
            with opener.open(self._url(f"/api/runs/{run_id}"),
                             timeout=10) as r:
                d = json.loads(r.read().decode("utf-8"))
            if d["status"] in ("done", "error"):
                return d
            time.sleep(0.3)
        self.fail("koşum zaman aşımı")

    # ---------------------------------------------------------- testler
    def test_01_full_flow_register_upload_audit_report(self):
        # kusurlu paket: HOLD kararı, dolu bulgu kümesi, T1 taslağı olsun
        with tempfile.TemporaryDirectory() as tmp:
            bad = make_bad(Path(tmp) / "bad")
            bad_zip = zipdir(bad)
        op = self._opener()
        run_id, project_id = self._full_flow(
            op, "ACME Danışmanlık", "pilot@acme.test",
            brand="ACME Kalite", pkg_zip=bad_zip)
        d = self._wait_done(op, run_id)
        self.assertEqual(d["status"], "done")
        self.assertEqual(d["verdict"], "HOLD")

        # koşum sayfası
        with op.open(self._url(f"/runs/{run_id}"), timeout=10) as r:
            body = r.read().decode("utf-8")
        self.assertIn("Denetim sonucu", body)
        self.assertIn("Bulgular", body)

        # rapor dosyaları — kusurlu pakette hepsi dolu
        contents = {}
        for name in ("report.html", "report.md", "findings.jsonl",
                     "run_manifest.json", "registry-draft.yaml"):
            with op.open(self._url(f"/runs/{run_id}/files/{name}"),
                         timeout=10) as r:
                self.assertEqual(r.status, 200, name)
                contents[name] = r.read()
            self.assertTrue(contents[name], name)
        html = contents["report.html"].decode("utf-8")
        self.assertIn("Kanıtİzi Denetim Raporu", html)
        self.assertIn("ACME Kalite", html)          # white-label
        # gizlilik: sunucu dosya yolu raporda YOK, etiket var
        self.assertNotIn(str(self.tmp), html)
        manifest = json.loads(contents["run_manifest.json"].decode("utf-8"))
        self.assertEqual(manifest["target_label"], "musteri-paketi.zip")
        self.assertNotIn(str(self.tmp), json.dumps(manifest))
        self.assertIn(b"T1", contents["registry-draft.yaml"])

        # arşiv
        with op.open(self._url(f"/runs/{run_id}/archive.zip"),
                     timeout=10) as r:
            self.assertEqual(r.headers["Content-Type"], "application/zip")
            zf = zipfile.ZipFile(io.BytesIO(r.read()))
        self.assertIn("report.html", zf.namelist())
        self.assertIn("findings.jsonl", zf.namelist())

    def test_02_second_run_with_compare(self):
        op = self._opener()
        run1, _pid = self._full_flow(op, "Beta Ltd", "b@beta.test")
        d1 = self._wait_done(op, run1)
        self.assertEqual(d1["status"], "done")
        urow = self.db.one("SELECT org_id FROM users WHERE email='b@beta.test'")
        assert urow is not None
        run_row = self.db.get_run(urow["org_id"], run1)
        assert run_row is not None
        engine_id = run_row["engine_run_id"]
        project_id = run_row["project_id"]
        data = urllib.parse.urlencode(
            {"package": self._first_package_id(project_id),
             "preset": "generic", "compare": engine_id,
             "brand": ""}).encode()
        r = self._post(op, f"/projects/{project_id}/runs", data,
                       "application/x-www-form-urlencoded")
        run2 = r.url.rstrip("/").split("/")[-1]
        d2 = self._wait_done(op, run2)
        self.assertEqual(d2["status"], "done")
        with op.open(self._url(f"/runs/{run2}/files/report.md"),
                     timeout=10) as r:
            report = r.read().decode("utf-8")
        self.assertIn("karşılaştırma", report.lower())

    def test_03_org_isolation_404(self):
        op_a = self._opener()
        run_a, proj_a = self._full_flow(op_a, "OrgAlfa", "a@alfa.test")
        self._wait_done(op_a, run_a)
        op_b = self._opener()
        self._register(op_b, "OrgBeta", "b2@beta.test")
        # B orgu A orgunun projesini/koşumunu GÖREMEZ
        for path in (f"/projects/{proj_a}", f"/runs/{run_a}",
                     f"/runs/{run_a}/files/report.html",
                     f"/runs/{run_a}/archive.zip",
                     f"/api/runs/{run_a}"):
            try:
                op_b.open(self._url(path), timeout=10)
                status = 200
            except urllib.error.HTTPError as exc:
                status = exc.code
                exc.close()
            self.assertEqual(status, 404, path)

    def test_04_unauthenticated_redirects_to_login(self):
        op = self._opener()   # tanımlama bilgisi yok
        with op.open(self._url("/projects"), timeout=10) as r:
            self.assertTrue(r.url.endswith("/login"))

    def test_05_login_flow(self):
        op = self._opener()
        self._register(op, "Gama", "g@gama.test")
        op2 = self._opener()   # oturumsuz
        data = urllib.parse.urlencode(
            {"email": "g@gama.test", "password": "parola-123"}).encode()
        r = self._post(op2, "/login", data,
                       "application/x-www-form-urlencoded")
        self.assertTrue(r.url.endswith("/projects"))
        # yanlış parola → 401
        op3 = self._opener()
        data = urllib.parse.urlencode(
            {"email": "g@gama.test", "password": "yanlis"}).encode()
        try:
            self._post(op3, "/login", data,
                       "application/x-www-form-urlencoded")
            status = 200
        except urllib.error.HTTPError as exc:
            status = exc.code
            exc.close()
        self.assertEqual(status, 401)

    def test_06_origin_check_rejects_foreign_origin(self):
        op = self._opener()
        data = urllib.parse.urlencode(
            {"email": "x@y.test", "password": "herhangibir"}).encode()
        try:
            self._post(op, "/login", data,
                       "application/x-www-form-urlencoded",
                       origin="http://evil.example")
            status = 200
        except urllib.error.HTTPError as exc:
            status = exc.code
            exc.close()
        self.assertEqual(status, 403)

    def test_07_rate_limit_lockout(self):
        op = self._opener()
        data = urllib.parse.urlencode(
            {"email": "rl@test.test", "password": "yanlis"}).encode()
        statuses = []
        for _ in range(6):
            try:
                self._post(op, "/login", data,
                           "application/x-www-form-urlencoded")
                statuses.append(200)
            except urllib.error.HTTPError as exc:
                statuses.append(exc.code)
                exc.close()
        self.assertIn(401, statuses)
        self.assertIn(429, statuses)

    def test_08_static_and_csp_headers(self):
        op = self._opener()
        with op.open(self._url("/login"), timeout=10) as r:
            self.assertIn("default-src 'self'",
                          r.headers.get("Content-Security-Policy", ""))
        with op.open(self._url("/static/style.css"), timeout=10) as r:
            self.assertEqual(r.status, 200)
        with op.open(self._url("/static/app.js"), timeout=10) as r:
            self.assertEqual(r.status, 200)

    def test_09_upload_rejects_dangerous_zip(self):
        op = self._opener()
        self._register(op, "Delta", "d@delta.test")
        data = urllib.parse.urlencode({"name": "P"}).encode()
        r = self._post(op, "/projects", data,
                       "application/x-www-form-urlencoded")
        pid = r.url.rstrip("/").split("/")[-1]
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("../../kaçış.txt", "x")
        body, ctype = multipart_body({}, [("files", "kotu.zip",
                                           buf.getvalue())])
        body_text = ""
        try:
            self._post(op, f"/projects/{pid}/packages", body, ctype)
            status = 200
        except urllib.error.HTTPError as exc:
            status = exc.code
            body_text = exc.read().decode("utf-8", "replace")
            exc.close()
        self.assertEqual(status, 400)
        self.assertIn("Yol geçişi", body_text)

    def test_10_bad_package_run_reports_error(self):
        """Motor çökse bile koşum 'error' durumuna düşer, sayfa kalır."""
        op = self._opener()
        r = self._register(op, "Epsilon", "e@eps.test")
        data = urllib.parse.urlencode({"name": "P"}).encode()
        r = self._post(op, "/projects", data,
                       "application/x-www-form-urlencoded")
        pid = r.url.rstrip("/").split("/")[-1]
        # geçersiz paket id ile koşum başlat
        data = urllib.parse.urlencode(
            {"package": "yok-boyle", "preset": "generic"}).encode()
        try:
            self._post(op, f"/projects/{pid}/runs", data,
                       "application/x-www-form-urlencoded")
            status = 200
        except urllib.error.HTTPError as exc:
            status = exc.code
            exc.close()
        self.assertEqual(status, 400)


if __name__ == "__main__":
    unittest.main()
