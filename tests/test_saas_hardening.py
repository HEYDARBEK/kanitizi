"""SaaS güvenlik sertleştirmesi ve gelir/ürün özellikleri testleri.

Doğrulananlar:
  1. preset path traversal reddi (web + load_profiles allow_file_path=False)
  2. C4 link kontrolünde paket dışına çıkan link reddi
  3. report.html üzerinde sıkı CSP (default-src 'none')
  4. Sunucu tarafı uzantı beyaz listesi + yetim klasör temizliği + zip üye ad kontrolü
  5. Çalışan/kuyruktaki koşumun silinmesinin 409 ile engellenmesi
  6. Plan/kota limitleri (free plan: proje/koşum/kullanıcı sınırı)
  7. Tek tıkla örnek paketle deneme (/projects/<id>/demo)
  8. /pricing, /privacy, /terms, /templates/traceability-matrix.csv
  9. KVKK self-servis kuruluş silme (POST /org/delete)
"""

from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from http.cookiejar import CookieJar
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kanitizi.checks import c4_link_check                  # noqa: E402
from kanitizi.discovery import TargetContext               # noqa: E402
from kanitizi.presets import load_profiles                 # noqa: E402
from web import storage                                    # noqa: E402
from web.app import create_app                             # noqa: E402
from web.db import Database                                # noqa: E402
from tests.test_webapp import multipart_body               # noqa: E402


class CoreSecurityUnitTests(unittest.TestCase):
    def test_preset_file_path_blocked_in_web_mode(self):
        with self.assertRaises(ValueError):
            load_profiles("pyproject.toml", allow_file_path=False)
        with self.assertRaises(ValueError):
            load_profiles("../../etc/passwd", allow_file_path=False)
        p = load_profiles("iso26262,iec62304", allow_file_path=False)
        self.assertEqual(p.name, "iso26262+iec62304")

    def test_c4_rejects_path_traversal_outside_root(self):
        with tempfile.TemporaryDirectory(prefix="kanitizi-c4-") as tmp:
            root = Path(tmp) / "pkg"
            root.mkdir()
            (Path(tmp) / "disari.txt").write_text("gizli", encoding="utf-8")
            (root / "doc.md").write_text("[kaçış](../disari.txt)\n", encoding="utf-8")
            findings = c4_link_check.run(TargetContext(root))
            self.assertEqual(len(findings), 1)
            self.assertIn("Paket dışına çıkan link", findings[0].message)

    def test_storage_extension_whitelist_and_orphan_cleanup(self):
        with tempfile.TemporaryDirectory(prefix="kanitizi-ext-") as tmp:
            root = Path(tmp)
            with self.assertRaises(storage.StorageError):
                storage.save_upload(root, "o1", "p1", [("files", "evil.exe", b"MZ")])
            # hata sonrası yetim paket dizini bırakılmamalı
            pkgs_root = root / "orgs" / "o1" / "projects" / "p1" / "packages"
            leftover = list(pkgs_root.iterdir()) if pkgs_root.exists() else []
            self.assertEqual(leftover, [])

    def test_storage_zip_member_reserved_name_rejected(self):
        with tempfile.TemporaryDirectory(prefix="kanitizi-zip-") as tmp:
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as zf:
                zf.writestr("sub/CON.md", "bad")
            with self.assertRaises(storage.StorageError):
                storage._extract_zip(buf, Path(tmp) / "out")


class SaaSHardeningE2ETests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="kanitizi-saas-"))
        cls.db = Database(cls.tmp / "k.db")
        cls.server = create_app(cls.db, cls.tmp)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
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

    def _post_form(self, op, path, fields):
        data = urllib.parse.urlencode(fields).encode()
        req = urllib.request.Request(
            self._url(path), data=data,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST")
        return op.open(req, timeout=30)

    def _register(self, op, org, email):
        return self._post_form(op, "/register", {
            "org": org, "email": email, "password": "parola-123", "brand": ""})

    def test_01_public_saas_and_legal_pages(self):
        op = self._opener()
        for path, needle in [
            ("/pricing", "Planlar ve Fiyatlandırma"),
            ("/privacy", "KVKK"),
            ("/terms", "Kullanım Koşulları"),
        ]:
            with op.open(self._url(path), timeout=10) as r:
                self.assertEqual(r.status, 200, path)
                self.assertIn(needle, r.read().decode("utf-8"))
        with op.open(self._url("/templates/traceability-matrix.csv"), timeout=10) as r:
            self.assertEqual(r.status, 200)
            self.assertIn("Requirement ID", r.read().decode("utf-8-sig"))

    def test_02_preset_traversal_rejected_with_400(self):
        op = self._opener()
        self._register(op, "Sec Org", "sec@saas.test")
        with self.assertRaises(urllib.error.HTTPError) as cm:
            self._post_form(op, "/projects", {
                "name": "Bad Preset", "preset": "../../etc/passwd"})
        self.assertEqual(cm.exception.code, 400)

    def test_03_demo_one_click_and_report_csp(self):
        op = self._opener()
        self._register(op, "Demo Org", "demo@saas.test")
        r = self._post_form(op, "/projects", {"name": "Demo P", "preset": "iso26262"})
        pid = r.url.rstrip("/").split("/")[-1]
        r2 = self._post_form(op, f"/projects/{pid}/demo", {})
        run_id = r2.url.rstrip("/").split("/")[-1]
        # koşum bitene dek bekle
        t0 = time.time()
        status = None
        while time.time() - t0 < 30:
            with op.open(self._url(f"/api/runs/{run_id}"), timeout=10) as resp:
                status = json.loads(resp.read().decode("utf-8"))
            if status["status"] in ("done", "error"):
                break
            time.sleep(0.3)
        self.assertIsNotNone(status)
        self.assertEqual(status["status"], "done")
        self.assertEqual(status["verdict"], "HOLD")
        # report.html sıkı CSP taşımalı
        with op.open(self._url(f"/runs/{run_id}/files/report.html"), timeout=10) as resp:
            csp = resp.headers.get("Content-Security-Policy", "")
            self.assertIn("default-src 'none'", csp)

    def test_04_cannot_delete_running_run(self):
        op = self._opener()
        self._register(op, "RunDel Org", "rundel@saas.test")
        r = self._post_form(op, "/projects", {"name": "P", "preset": "generic"})
        pid = r.url.rstrip("/").split("/")[-1]
        u = self.db.one("SELECT org_id FROM users WHERE email='rundel@saas.test'")
        self.db.execute(
            "INSERT INTO packages(id, org_id, project_id, display_name, storage_path, "
            "file_count, size_bytes, uploaded_by, created_at) "
            "VALUES('pkg-act', ?, ?, 'p', 'p', 1, 1, '', datetime('now'))",
            (u["org_id"], pid))
        self.db.execute(
            "INSERT INTO runs(id, org_id, project_id, package_id, status, preset, queued_at) "
            "VALUES('run-act', ?, ?, 'pkg-act', 'running', 'generic', datetime('now'))",
            (u["org_id"], pid))
        with self.assertRaises(urllib.error.HTTPError) as cm:
            self._post_form(op, "/runs/run-act/delete", {})
        self.assertEqual(cm.exception.code, 409)

    def test_05_free_plan_enforces_project_and_user_limits(self):
        op = self._opener()
        self._register(op, "Free Org", "free@saas.test")
        u = self.db.one("SELECT org_id FROM users WHERE email='free@saas.test'")
        self.db.execute("UPDATE organizations SET plan='free' WHERE id=?", (u["org_id"],))
        # free plan: max 2 proje
        self._post_form(op, "/projects", {"name": "P1", "preset": "generic"})
        self._post_form(op, "/projects", {"name": "P2", "preset": "generic"})
        with self.assertRaises(urllib.error.HTTPError) as cm:
            self._post_form(op, "/projects", {"name": "P3", "preset": "generic"})
        self.assertEqual(cm.exception.code, 402)
        # free plan: max 1 kullanıcı → davet 402
        with self.assertRaises(urllib.error.HTTPError) as cm2:
            self._post_form(op, "/users/invite", {"email": "ek@saas.test", "role": "member"})
        self.assertEqual(cm2.exception.code, 402)

    def test_06_org_self_delete_kvkk(self):
        op = self._opener()
        self._register(op, "DelOrg", "delorg@saas.test")
        u = self.db.one("SELECT org_id FROM users WHERE email='delorg@saas.test'")
        org_dir = self.tmp / "orgs" / u["org_id"]
        (org_dir / "projects" / "p").mkdir(parents=True, exist_ok=True)
        (org_dir / "projects" / "p" / "x.txt").write_text("x", encoding="utf-8")
        r = self._post_form(op, "/org/delete", {})
        self.assertTrue(r.url.endswith("/login"))
        self.assertFalse(org_dir.exists())
        self.assertIsNone(self.db.one("SELECT id FROM organizations WHERE id=?", (u["org_id"],)))
        self.assertIsNone(self.db.one("SELECT id FROM users WHERE email='delorg@saas.test'"))


if __name__ == "__main__":
    unittest.main()
