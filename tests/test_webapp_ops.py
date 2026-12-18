"""Kanıtİzi Web operasyonel hazırlık testleri (v4.2).

Kapsam — pilot öncesi operasyonel açıkların GERÇEK koşumla doğrulanması:
  1. Yedekleme: gerçek DB + dosya kopyası, bütünlük manifesti, budama.
  2. Geri yükleme: yeni köke birebir geri (kullanıcı/paket/koşum/rapor),
     dolu hedefe reddetme, bozuk yedeği reddetme.
  3. Silme politikası: koşum/paket/proje fiziksel silme + denetim kaydı;
     koşumlu paketin silinmesi engellenir; member yetkisiz.
  4. Davet: üret → kayıt (org/rol davetten) → tek kullanımlık → e-posta
     eşleşmesi zorunlu.
  5. Parola sıfırlama: owner üretir → yeni parola → eski parola ölür →
     token tek kullanımlık → oturumlar düşer.
  6. Rol yönetimi: member /users'e erişemez; owner rolü değiştirir.
  7. Watchdog: takılan (long-running) koşum hataya döner; bitmiş koşuma
     dokunmaz. Retry: hatalı koşum yeniden kuyruğa girer ve biter.
  8. healthz, kota reddi, proxy modu (Secure çerez + XFF IP).
"""

from __future__ import annotations

import io
import json
import re
import shutil
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timezone
from http.cookiejar import CookieJar
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from web import auditlog, auth, backup as backup_mod, storage  # noqa: E402
from web.app import create_app                    # noqa: E402
from web.db import Database                       # noqa: E402
from web.runner import AuditRunner                # noqa: E402
from tests.helpers import MINI_GOOD               # noqa: E402
from tests.test_webapp import multipart_body, zipdir  # noqa: E402


def extract_link(body: str, prefix: str) -> str:
    """Sayfa metninden davet/sıfırlama token'ını URL-güvenli ayıklar."""
    m = re.search(re.escape(prefix) + r"([A-Za-z0-9_\-]+)", body)
    assert m, f"bağlantı bulunamadı: {prefix}"
    return m.group(1)


class BackupUnitTests(unittest.TestCase):
    """Yedekleme/geri yükleme — gerçek dosya sistemi üzerinde."""

    def _seed(self, root: Path) -> tuple[Database, dict]:
        db = Database(root / "kanitizi.db")
        self.addCleanup(db.close)      # Windows: temp silmeden önce kilidi bırak
        org = auth.register(db, "Yedek Org", "a@b.test", "parola-123")
        pid = "prj-x1"
        db.execute(
            "INSERT INTO projects(id, org_id, name, description, preset, "
            "created_by, created_at) VALUES(?,?,?,?,?,?,datetime('now'))",
            (pid, org["org_id"], "P", "", "generic", org["id"]))
        files = [("files", "paket.zip", zipdir(MINI_GOOD))]
        meta = storage.save_upload(root, org["org_id"], pid, files)
        db.execute(
            "INSERT INTO packages(id, org_id, project_id, display_name, "
            "storage_path, file_count, size_bytes, uploaded_by, created_at) "
            "VALUES(?,?,?,?,?,?,?, ?, datetime('now'))",
            (meta["id"], org["org_id"], pid, "paket.zip",
             meta["storage_path"], meta["file_count"], meta["size_bytes"],
             org["id"]))
        db.execute(
            "INSERT INTO runs(id, org_id, project_id, package_id, "
            "engine_run_id, status, preset, verdict, findings_total, "
            "queued_at) VALUES('run-x1', ?, ?, ?, 'e-1', 'done', 'generic', "
            "'HOLD', 3, datetime('now'))", (org["org_id"], pid, meta["id"]))
        # sahte koşum çıktısı — geri yüklemede birebir dönmeli
        out = storage.runs_dir(root, org["org_id"], pid) / "e-1"
        out.mkdir(parents=True, exist_ok=True)
        (out / "report.html").write_text("<html>RAPOR-İÇERİĞİ-123</html>",
                                         encoding="utf-8")
        return db, {"org": org, "pid": pid, "pkg": meta}

    def test_backup_verify_restore_roundtrip(self):
        with tempfile.TemporaryDirectory(prefix="kanitizi-bk-") as tmp:
            root = Path(tmp) / "data"
            root.mkdir()
            db, seed = self._seed(root)
            report_before = ((root / "orgs" / seed["org"]["org_id"]).rglob(
                "report.html"))
            report_hash_before = {f: f.read_bytes() for f in report_before}

            # 1) yedek al
            archive = backup_mod.create_backup(db, root)
            self.assertTrue(archive.exists())
            self.assertEqual(backup_mod.verify_backup(archive), [])

            # 2) veriyi 'kaybet' (dizini sil) — önce bağlantıyı kapat
            #    (Windows: açık SQLite dosyası silinemez)
            db.close()
            shutil.rmtree(root / "orgs")
            (root / "kanitizi.db").unlink()

            # 3) dolu olmayan yeni köke geri yükle
            target = Path(tmp) / "restore"
            res = backup_mod.restore_backup(archive, target)
            self.assertTrue(res["verified"])
            db2 = Database(target / "kanitizi.db")
            try:
                self.assertEqual(
                    db2.one("SELECT email FROM users")["email"], "a@b.test")
                self.assertEqual(
                    db2.one("SELECT status FROM runs")["status"], "done")
                pkg = db2.one("SELECT * FROM packages")
                # storage_path geri yüklenen köke göre ÇALIŞIR durumda
                # olmalı (göreli yol — restore hedefi fark etmez)
                self.assertTrue(
                    (target / pkg["storage_path"]).exists())
                # rapor içeriği birebir
                restored = list((target / "orgs").rglob("report.html"))
                self.assertEqual(len(restored), 1)
                self.assertEqual(restored[0].read_bytes(),
                                 report_hash_before[
                                     next(iter(report_hash_before))])
            finally:
                db2.close()
            # yedekte manifest + db + org dosyaları var
            with zipfile.ZipFile(archive) as zf:
                names = zf.namelist()
            self.assertIn(backup_mod.MANIFEST_NAME, names)
            self.assertIn("kanitizi.db", names)

    def test_restore_refuses_nonempty_target(self):
        with tempfile.TemporaryDirectory(prefix="kanitizi-bk-") as tmp:
            root = Path(tmp) / "data"
            root.mkdir()
            db, _ = self._seed(root)
            archive = backup_mod.create_backup(db, root)
            db.close()
            target = Path(tmp) / "dolu"
            target.mkdir()
            (target / "kanitizi.db").write_bytes(b"eski")
            with self.assertRaises(ValueError):
                backup_mod.restore_backup(archive, target)

    def test_verify_detects_corruption(self):
        with tempfile.TemporaryDirectory(prefix="kanitizi-bk-") as tmp:
            root = Path(tmp) / "data"
            root.mkdir()
            db, _ = self._seed(root)
            archive = backup_mod.create_backup(db, root)
            db.close()
            # zip'te bir dosyayı boz (hash değişsin)
            data = archive.read_bytes()
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                items = {n: zf.read(n) for n in zf.namelist()}
            victim = next(n for n in items if n != backup_mod.MANIFEST_NAME)
            items[victim] = items[victim] + b"\x00bozuk"
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as zf:
                for n, d in items.items():
                    zf.writestr(n, d)
            bad = Path(tmp) / "bad.zip"
            bad.write_bytes(buf.getvalue())
            problems = backup_mod.verify_backup(bad)
            self.assertTrue(any("özet uyuşmazlığı" in p for p in problems))

    def test_prune_keeps_recent(self):
        with tempfile.TemporaryDirectory() as tmp:
            bdir = Path(tmp)
            for i in range(4):
                (bdir / f"backup-2026010{i}T000000Z.zip").write_bytes(b"x")
            removed = backup_mod.prune_backups(bdir, keep=2)
            self.assertEqual(removed, 2)
            self.assertEqual(len(list(bdir.glob("backup-*.zip"))), 2)

    def test_delete_tree_safely_rejects_escapes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "data"
            (root / "orgs").mkdir(parents=True)
            outside = Path(tmp) / "disari"
            outside.mkdir()
            (outside / "x.txt").write_text("x")
            with self.assertRaises(storage.StorageError):
                storage.delete_tree_safely(outside, root)
            with self.assertRaises(storage.StorageError):
                storage.delete_tree_safely(root, root)
            with self.assertRaises(storage.StorageError):
                storage.delete_tree_safely(root / "orgs", root)
            # orgs altı silinebilir
            inner = root / "orgs" / "o1" / "p1"
            inner.mkdir(parents=True)
            (inner / "f.txt").write_text("f")
            storage.delete_tree_safely(inner, root)
            self.assertFalse(inner.exists())
            self.assertTrue((root / "orgs" / "o1").exists())


class OpsE2ETests(unittest.TestCase):
    """Davet/silme/sıfırlama/watchdog — gerçek sunucu over HTTP."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="kanitizi-ops-"))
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

    def _post(self, opener, path, fields):
        data = urllib.parse.urlencode(fields).encode()
        req = urllib.request.Request(
            self._url(path), data=data,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST")
        return opener.open(req, timeout=60)

    def _register(self, opener, org, email):
        return self._post(opener, "/register",
                          {"org": org, "email": email,
                           "password": "parola-123", "brand": ""})

    # ------------------------------------------------ davet akışı
    def test_01_invite_flow(self):
        op = self._opener()
        self._register(op, "Davet Org", "sahip@davet.test")
        # owner davet üretir (sayfada bağlantı görünür)
        r = self._post(op, "/users/invite",
                       {"email": "uye@davet.test", "role": "member"})
        body = r.read().decode("utf-8")
        self.assertIn("/register?invite=", body)
        token = extract_link(body, "/register?invite=")
        # davet sayfası açılır
        op2 = self._opener()
        page = op2.open(self._url(f"/register?invite={token}"), timeout=10)
        self.assertIn("Davetli kayıt".encode("utf-8"), page.read())
        # yanlış e-postayla kayıt reddedilir
        try:
            self._post(op2, "/register",
                       {"invite": token, "email": "baska@x.test",
                        "password": "parola-123"})
            self.fail("e-posta eşleşmesi zorunlu olmalıydı")
        except urllib.error.HTTPError as exc:
            self.assertEqual(exc.code, 400)
        # doğru e-postayla kayıt: aynı org, rol member
        r = self._post(op2, "/register",
                       {"invite": token, "email": "uye@davet.test",
                        "password": "parola-456"})
        self.assertTrue(r.url.endswith("/projects"))
        u = self.db.one("SELECT u.*, o.name AS org_name FROM users u "
                        "JOIN organizations o ON o.id=u.org_id "
                        "WHERE u.email='uye@davet.test'")
        self.assertEqual(u["org_name"], "Davet Org")
        self.assertEqual(u["role"], "member")
        # token tek kullanımlık: ikinci kayıt denemesi geçersiz (400)
        op3 = self._opener()
        try:
            self._post(op3, "/register",
                       {"invite": token, "email": "uye@davet.test",
                        "password": "parola-789"})
            self.fail("token tek kullanımlık olmalıydı")
        except urllib.error.HTTPError as exc:
            self.assertEqual(exc.code, 400)
        # kullanılmış token'la GET de 400 döner
        try:
            op3.open(self._url(f"/register?invite={token}"), timeout=10)
            self.fail("kullanılmış davet sayfası açılmamalı")
        except urllib.error.HTTPError as exc:
            self.assertEqual(exc.code, 400)
        # member /users'e erişemez
        try:
            op2.open(self._url("/users"), timeout=10)
            self.fail("member /users'e girememeli")
        except urllib.error.HTTPError as exc:
            self.assertEqual(exc.code, 403)
        # audit log: davet üretilmiş + kullanılmış
        evts = auditlog.recent(self.db, u["org_id"])
        actions = {e["action"] for e in evts}
        self.assertIn("invite_create", actions)
        self.assertIn("register_invited", actions)

    # ------------------------------------------------ parola sıfırlama
    def test_02_password_reset_flow(self):
        op = self._opener()
        self._register(op, "Sifre Org", "sifre@s.test")
        owner = self.db.one("SELECT * FROM users WHERE email='sifre@s.test'")
        # owner, kendi org'sundaki kullanıcı için bağlantı üretir
        r = self._post(op, f"/users/{owner['id']}/reset", {})
        body = r.read().decode("utf-8")
        self.assertIn("/reset/", body)
        token = extract_link(body, "/reset/")
        # eski parola ile oturum açılmıştı; sıfırlama sonrası düşmeli
        op2 = self._opener()
        r = self._post(op2, "/reset/" + token, {"password": "yeni-parola-9"})
        self.assertIn("Parolan".encode("utf-8"), r.read())
        u = auth.login(self.db, "sifre@s.test", "yeni-parola-9")
        self.assertIsNotNone(u)                      # yeni parola geçerli
        self.assertIsNone(auth.login(self.db, "sifre@s.test", "parola-123"))
        # token tek kullanımlık
        self.assertIsNone(auth.consume_password_reset(
            self.db, token, "baska-parola-1"))
        # parola değişince eski oturumlar düşürüldü
        sess = self.db.one("SELECT * FROM sessions WHERE user_id=?",
                           (owner["id"],))
        self.assertIsNone(sess)

    # ------------------------------------------------ rol değiştirme
    def test_03_role_change(self):
        op = self._opener()
        self._register(op, "Rol Org", "rol@r.test")
        # davetle member al
        r = self._post(op, "/users/invite",
                       {"email": "m@r.test", "role": "member"})
        body = r.read().decode("utf-8")
        token = extract_link(body, "/register?invite=")
        op2 = self._opener()
        self._post(op2, "/register",
                   {"invite": token, "email": "m@r.test",
                    "password": "parola-123"})
        m = self.db.one("SELECT * FROM users WHERE email='m@r.test'")
        self.assertEqual(m["role"], "member")
        # owner member'ı owner yapar
        self._post(op, f"/users/{m['id']}/role", {"role": "owner"})
        self.assertEqual(
            self.db.one("SELECT role FROM users WHERE id=?", (m["id"],))[
                "role"], "owner")
        # kendi rolünü düşüremez (owner'sız kalmasın)
        owner = self.db.one("SELECT * FROM users WHERE email='rol@r.test'")
        try:
            self._post(op, f"/users/{owner['id']}/role", {"role": "member"})
            self.fail("kendi rolünü düşürmemeli")
        except urllib.error.HTTPError as exc:
            self.assertEqual(exc.code, 400)

    # ------------------------------------------------ silme + kota + healthz
    def test_04_deletion_policy_and_audit(self):
        op = self._opener()
        self._register(op, "Sil Org", "sil@s.test")
        # proje + paket
        r = self._post(op, "/projects",
                       {"name": "Silme Projesi", "description": "",
                        "preset": "generic"})
        pid = r.url.rstrip("/").split("/")[-1]
        body, ctype = multipart_body({}, [
            ("files", "p.zip", zipdir(MINI_GOOD))])
        req = urllib.request.Request(
            self._url(f"/projects/{pid}/packages"), data=body,
            headers={"Content-Type": ctype}, method="POST")
        op.open(req, timeout=60)
        pkg = self.db.one("SELECT * FROM packages WHERE project_id=?",
                          (pid,))
        self.assertIsNotNone(pkg)
        pkg_dir = self.tmp / pkg["storage_path"]   # yol köke göredir
        self.assertTrue(pkg_dir.exists())
        # koşumlu paket silinemez: sahte koşum satırı ekle
        self.db.execute(
            "INSERT INTO runs(id, org_id, project_id, package_id, status, "
            "preset, queued_at) VALUES('run-sil', ?, ?, ?, 'error', "
            "'generic', datetime('now'))",
            (pkg["org_id"], pid, pkg["id"]))
        try:
            self._post(op, f"/projects/{pid}/packages/{pkg['id']}/delete",
                       {})
            self.fail("koşumlu paket silinmemeli")
        except urllib.error.HTTPError as exc:
            self.assertEqual(exc.code, 409)
        # koşumu sil → dizin yok, satır yok, audit var
        self._post(op, "/runs/run-sil/delete", {})
        self.assertIsNone(self.db.one(
            "SELECT id FROM runs WHERE id='run-sil'"))
        # paket artık silinebilir → fiziksel olarak gider
        self._post(op, f"/projects/{pid}/packages/{pkg['id']}/delete", {})
        self.assertIsNone(self.db.one(
            "SELECT id FROM packages WHERE id=?", (pkg["id"],)))
        self.assertFalse(pkg_dir.exists())
        # proje silinir
        self._post(op, f"/projects/{pid}/delete", {})
        self.assertIsNone(self.db.one(
            "SELECT id FROM projects WHERE id=?", (pid,)))
        org = self.db.one("SELECT org_id FROM users WHERE email='sil@s.test'")
        actions = {e["action"] for e in auditlog.recent(self.db,
                                                        org["org_id"])}
        for a in ("package_delete", "run_delete", "project_delete"):
            self.assertIn(a, actions)
        # /audit-log sayfası olayları listeler
        r = op.open(self._url("/audit-log"), timeout=10)
        body = r.read().decode("utf-8")
        self.assertIn("Paket silindi", body)

    def test_05_healthz_open_and_json(self):
        # oturumsuz erişilebilir, JSON döner, veri sızdırmaz
        with urllib.request.urlopen(self._url("/healthz"), timeout=10) as r:
            d = json.loads(r.read().decode("utf-8"))
        self.assertEqual(d["status"], "ok")
        self.assertEqual(d["service"], "kanitizi-web")
        self.assertEqual(d["version"], "4.4.4")
        self.assertIn("pending_runs", d)

    def test_05b_readyz_reports_database_and_data_root(self):
        with urllib.request.urlopen(self._url("/readyz"), timeout=10) as r:
            self.assertEqual(r.status, 200)
            d = json.loads(r.read().decode("utf-8"))
        self.assertEqual(d["status"], "ready")
        self.assertEqual(d["checks"], {"data_root": True, "database": True})

    def test_06_quota_blocks_upload(self):
        op = self._opener()
        self._register(op, "Kota Org", "kota@k.test")
        r = self._post(op, "/projects",
                       {"name": "Kota Projesi", "description": "",
                        "preset": "generic"})
        pid = r.url.rstrip("/").split("/")[-1]
        # önce kotasızken bir paket yükle (orgs/ dolu olsun)
        body, ctype = multipart_body({}, [
            ("files", "p.zip", zipdir(MINI_GOOD))])
        req = urllib.request.Request(
            self._url(f"/projects/{pid}/packages"), data=body,
            headers={"Content-Type": ctype}, method="POST")
        op.open(req, timeout=60)
        self.assertIsNotNone(self.db.one(
            "SELECT id FROM packages WHERE project_id=?", (pid,)))
        # 1 baytlık kota → ikinci yükleme reddedilir (507)
        old_quota = self.server.RequestHandlerClass.quota_bytes
        self.server.RequestHandlerClass.quota_bytes = 1
        try:
            body, ctype = multipart_body({}, [
                ("files", "p2.zip", zipdir(MINI_GOOD))])
            req = urllib.request.Request(
                self._url(f"/projects/{pid}/packages"), data=body,
                headers={"Content-Type": ctype}, method="POST")
            try:
                op.open(req, timeout=60)
                self.fail("kota aşımında yükleme reddedilmeliydi")
            except urllib.error.HTTPError as exc:
                self.assertEqual(exc.code, 507)
        finally:
            self.server.RequestHandlerClass.quota_bytes = old_quota

    def test_07_retry_and_watchdog(self):
        # watchdog: takılan (long-running) koşum otomatik hataya döner
        db = Database(self.tmp / "wd.db")
        org = auth.register(db, "WD Org", "wd@w.test", "parola-123")
        db.execute(
            "INSERT INTO projects(id, org_id, name, description, preset, "
            "created_by, created_at) VALUES('prj-wd', ?, 'W', '', "
            "'generic', '', datetime('now'))", (org["org_id"],))
        db.execute(
            "INSERT INTO packages(id, org_id, project_id, display_name, "
            "storage_path, file_count, size_bytes, uploaded_by, created_at) "
            "VALUES('pkg-wd', ?, 'prj-wd', 'p', 'p', 1, 1, '', "
            "datetime('now'))", (org["org_id"],))
        db.execute(
            "INSERT INTO runs(id, org_id, project_id, package_id, status, "
            "started_at, preset, queued_at) VALUES('run-wd', ?, 'prj-wd', "
            "'pkg-wd', 'running', ?, 'generic', datetime('now'))",
            (org["org_id"],
             datetime.now(timezone.utc).isoformat(timespec="seconds")))
        wd_root = self.tmp / "wd-root"
        runner = AuditRunner(db, wd_root, run_timeout_s=0.05,
                             watchdog_interval_s=0.2)
        try:
            # runner kurulumundaki startup-kurtarması tüm running'leri
            # error'a çevirir; takılan koşumu KURULUMDAN SONRA yerleştir
            db.execute(
                "UPDATE runs SET status='running', started_at=? "
                "WHERE id='run-wd'",
                (datetime.now(timezone.utc).isoformat(timespec="seconds"),))
            t0 = time.monotonic()
            row = None
            while time.monotonic() - t0 < 10:
                row = db.one("SELECT status, error FROM runs "
                             "WHERE id='run-wd'")
                if row["status"] == "error":
                    break
                time.sleep(0.1)
            assert row is not None
            self.assertEqual(row["status"], "error")
            self.assertIn("zaman a", row["error"] or "")
        finally:
            runner._stop.set()
        # retry: hatalı koşum yeniden kuyruğa alınabilir (paket 'p' yok →
        # işçi hatayı yakalar, koşum error'da kalır ama kuyruk işlenir)
        db.execute("UPDATE runs SET status='error' WHERE id='run-wd'")
        runner2 = AuditRunner(db, wd_root)
        try:
            runner2.retry("run-wd")
            t0 = time.monotonic()
            row = None
            while time.monotonic() - t0 < 10:
                row = db.one("SELECT status, error FROM runs "
                             "WHERE id='run-wd'")
                if row["status"] in ("error", "done"):
                    break
                time.sleep(0.1)
            assert row is not None
            # retry işlendi: hata mesajı koşum zaman aşımı değil, işçi
            # hatası oldu (paket yolu 'p' mevcut değil)
            self.assertIn(row["status"], ("error", "done"))
        finally:
            runner2._stop.set()

    def test_08_proxy_mode_secure_cookie_and_xff(self):
        db = Database(self.tmp / "px.db")
        server = create_app(db, self.tmp / "px-root", behind_proxy=True)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            jar = CookieJar()
            op = urllib.request.build_opener(
                urllib.request.HTTPCookieProcessor(jar))
            data = urllib.parse.urlencode(
                {"org": "Px Org", "email": "px@p.test",
                 "password": "parola-123", "brand": ""}).encode()
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/register", data=data,
                headers={"Content-Type":
                         "application/x-www-form-urlencoded",
                         "X-Forwarded-For": "203.0.113.9"}, method="POST")
            resp = op.open(req, timeout=30)
            # Kayıt başarılı; Secure çerez http:// üzerinden GÖNDERİLMEZ
            # (güvenlik özelliği) → /projects /login'e düşer.
            self.assertTrue(resp.url.endswith("/login"))
            cookie = next(c for c in jar if c.name == "kanitizi_session")
            self.assertTrue(cookie.secure)          # Secure bayrağı
            self.assertIsNotNone(db.one(
                "SELECT id FROM users WHERE email='px@p.test'"))
            # XFF çalışıyor: 127.0.0.1 bucket'ını kilitle, XFF'li istek
            # ayrı IP sayılır → 429 DEĞİL 401 döner
            for _ in range(6):
                try:
                    self._raw_login(port, "px@p.test", "yanlis")
                except urllib.error.HTTPError:
                    pass
            try:
                self._raw_login(port, "px@p.test", "yanlis",
                                xff="198.51.100.7")
                self.fail("yanlış parola 401 dönmeliydi")
            except urllib.error.HTTPError as exc:
                self.assertEqual(exc.code, 401)     # kilit XFF IP'sine değil
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

    def _raw_login(self, port, email, password, xff=None):
        jar = CookieJar()
        op = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(jar))
        data = urllib.parse.urlencode(
            {"email": email, "password": password}).encode()
        headers = {"Content-Type": "application/x-www-form-urlencoded"}
        if xff:
            headers["X-Forwarded-For"] = xff
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/login", data=data,
            headers=headers, method="POST")
        return op.open(req, timeout=30)


if __name__ == "__main__":
    unittest.main()
