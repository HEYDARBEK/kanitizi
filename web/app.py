"""HTTP uygulaması — yönlendirme, oturum, yetkilendirme, güvenlik.

Güvenlik duruşu (MVP):
  - yalnız 127.0.0.1'e bağlanır (genel erişim bilinçli olarak kapalı)
  - oturum: HttpOnly + SameSite=Strict tanımlama bilgisi, sunucu tarafı
  - POST'larda Origin/Host eşleşme kontrolü (CSRF derinliği)
  - giriş hız sınırı: IP başına 10 dakikada 5 başarısız deneme → 5 dk kilit
  - gövde sınırı 150 MB; paket sınırları storage.py'de
  - tüm yanıtalar: X-Content-Type-Options: nosniff; uygulama sayfaları
    CSP (default-src 'self'); /runs/... dosyaları motorun kendi raporu
    (güvenilir içerik, yalnız nosniff)
  - organizasyon ayrımı: her sorgu org_id ile scoped; başka orgun
    kaynağı 404 (varlığı sızdırılmaz)
"""

from __future__ import annotations

import io
import json
import time
import traceback
import urllib.parse
import zipfile
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import auth, templates
from .db import Database, new_id, utcnow
from .multipart import MultipartError, parse_multipart
from .runner import AuditRunner
from .storage import (StorageError, runs_dir, save_upload)

MAX_BODY = 150 * 1024 * 1024
RUN_FILES = {"report.html": "text/html; charset=utf-8",
             "report.md": "text/markdown; charset=utf-8",
             "findings.jsonl": "application/x-ndjson; charset=utf-8",
             "run_manifest.json": "application/json; charset=utf-8",
             "registry-draft.yaml": "text/yaml; charset=utf-8"}
_RATE_WINDOW = 600          # saniye
_RATE_MAX_FAILS = 5
_RATE_LOCK = 300            # saniye


class _RateLimiter:
    def __init__(self):
        self._fails: dict[str, list] = {}

    def locked(self, ip: str) -> bool:
        rec = self._fails.get(ip)
        if not rec:
            return False
        count, window, lock_until = rec
        if lock_until and time.time() < lock_until:
            return True
        if lock_until:
            del self._fails[ip]
        return False

    def record_fail(self, ip: str) -> None:
        now = time.time()
        rec = self._fails.get(ip)
        if not rec or now - rec[1] > _RATE_WINDOW:
            self._fails[ip] = [1, now, 0]
            return
        rec[0] += 1
        if rec[0] >= _RATE_MAX_FAILS:
            rec[2] = now + _RATE_LOCK

    def record_success(self, ip: str) -> None:
        self._fails.pop(ip, None)


class Handler(BaseHTTPRequestHandler):
    db: Database = None          # type: ignore[assignment]
    runner: AuditRunner = None   # type: ignore[assignment]
    data_root: Path = None       # type: ignore[assignment]
    static_dir: Path = None      # type: ignore[assignment]
    server_version = "KanitiziWeb/1.0"   # başlık latin-1: ASCII olmalı
    limiter: "_RateLimiter" = _RateLimiter()
    # Soket zaman aşımı (saniye): yavaş/açıkta bekleten istemciler (slowloris)
    # iş parçacığını sonsuz tutmasın; süre dolunca bağlantı kapanır.
    timeout = 120

    def log_message(self, format, *args):   # noqa: A002 — temel sınıf adı
        pass

    # ------------------------------------------------------- yardımcılar
    @property
    def _client_ip(self) -> str:
        return self.client_address[0]

    def _user(self) -> dict | None:
        cookie = SimpleCookie()
        cookie.load(self.headers.get("Cookie", ""))
        token = (cookie["kanitizi_session"].value
                 if "kanitizi_session" in cookie else None)
        return auth.session_user(self.db, token)

    def _token(self) -> str | None:
        cookie = SimpleCookie()
        cookie.load(self.headers.get("Cookie", ""))
        return (cookie["kanitizi_session"].value
                if "kanitizi_session" in cookie else None)

    def _origin_ok(self) -> bool:
        origin = self.headers.get("Origin")
        if not origin:
            return True
        host = self.headers.get("Host", "")
        try:
            return urllib.parse.urlparse(origin).netloc == host
        except ValueError:
            return False

    def _send(self, data: bytes, code: int = 200, ctype: str = "text/html; charset=utf-8",
              extra: list[tuple[str, str]] | None = None) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        # Kimlik doğrulamalı yanıtlar tarayıcı önbelleğine düşmesin
        # (raporlar müşteri verisi taşır)
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or []):
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def _send_html(self, body: bytes, code: int = 200,
                   set_cookie: str | None = None) -> None:
        extra = [("Content-Security-Policy",
                  "default-src 'self'; img-src 'self' data:"),
                 ("X-Frame-Options", "SAMEORIGIN")]
        if set_cookie:
            extra.append(("Set-Cookie", set_cookie))
        self._send(body, code, "text/html; charset=utf-8", extra)

    def _redirect(self, location: str, set_cookie: str | None = None) -> None:
        self.send_response(303)
        self.send_header("Location", location)
        if set_cookie:
            self.send_header("Set-Cookie", set_cookie)
        self.end_headers()

    def _session_cookie(self, token: str) -> str:
        return (f"kanitizi_session={token}; Path=/; HttpOnly; "
                f"SameSite=Strict; Max-Age={auth.SESSION_TTL_S}")

    def _read_body(self) -> bytes:
        raw = self.headers.get("Content-Length", "0")
        try:
            length = int(raw)
        except (TypeError, ValueError):
            raise _BadRequest()      # sayısal olmayan CL → 400, asla takılma
        if length < 0:
            raise _BadRequest()      # negatif CL read(-1) = EOF'ya kadar blok
        if length > MAX_BODY:
            raise _TooLarge()
        return self.rfile.read(length) if length else b""

    def _form(self, body: bytes | None = None) -> dict[str, str]:
        body = self._read_body() if body is None else body
        return {k: v[0] for k, v in urllib.parse.parse_qs(
            body.decode("utf-8", "replace"),
            keep_blank_values=True).items()}

    # ----------------------------------------------------------- GET
    def do_GET(self):
        try:
            self._route_get()
        except _TooLarge:
            self._send_html(templates.error_page(None, 413, "Yükleme çok büyük."),
                            413)
        except _BadRequest:
            self._send_html(templates.error_page(None, 400, "Geçersiz istek."),
                            400)
        except Exception as exc:  # beklenmeyen hata: izle, kapatma
            self._server_error(exc)

    def _server_error(self, exc: Exception) -> None:
        """500 — ayrıntı yalnız sunucu kaydına; kullanıcıya iz kodu döner.

        İstisna iletisi iç yol/SQL parçası içerebileceğinden yanıt gövdesine
        asla yazılmaz (bilgi sızıntısı). Kullanıcı destek için iz kodunu verir.
        """
        err_id = new_id()[:8]
        print(f"[kanitizi-web][hata {err_id}] {self.command} {self.path}: "
              f"{type(exc).__name__}: {exc}", flush=True)
        traceback.print_exc()
        try:
            user = self._user()
        except Exception:
            user = None
        try:
            self._send_html(templates.error_page(
                user, 500,
                "Sunucu hatası — lütfen tekrar deneyin. "
                f"Sorun sürerse destek ekibine şu iz kodunu iletin: {err_id}"),
                500)
        except Exception:
            pass

    def _route_get(self):
        path = urllib.parse.urlparse(self.path).path
        user = self._user()
        if path == "/" :
            return self._redirect("/projects" if user else "/login")
        if path in ("/login", "/register"):
            if user:
                return self._redirect("/projects")
            page = (templates.login_page() if path == "/login"
                    else templates.register_page())
            return self._send_html(page)
        if path == "/static/style.css":
            return self._send((self.static_dir / "style.css").read_bytes(),
                              200, "text/css; charset=utf-8")
        if path == "/static/app.js":
            return self._send((self.static_dir / "app.js").read_bytes(),
                              200, "application/javascript; charset=utf-8")
        if not user:
            return self._redirect("/login")

        parts = [p for p in path.split("/") if p]
        if parts == ["projects"]:
            return self._send_html(templates.projects_page(
                user, self.db.org_projects(user["org_id"])))
        if len(parts) == 2 and parts[0] == "projects":
            project = self.db.org_project(user["org_id"], parts[1])
            if not project:
                return self._send_html(templates.error_page(
                    user, 404, "Proje bulunamadı."), 404)
            return self._send_html(templates.project_page(
                user, project,
                self.db.project_packages(user["org_id"], project["id"]),
                self.db.project_runs(user["org_id"], project["id"])))
        if len(parts) == 3 and parts[0] == "api" and parts[1] == "runs":
            run = self.db.get_run(user["org_id"], parts[2])
            if not run:
                return self._send(b'{"error":"not found"}', 404,
                                  "application/json")
            return self._send(json.dumps({
                "status": run["status"], "verdict": run.get("verdict"),
                "error": run.get("error"),
            }, ensure_ascii=False).encode("utf-8"), 200, "application/json")
        if len(parts) == 2 and parts[0] == "runs":
            run = self.db.get_run(user["org_id"], parts[1])
            if not run:
                return self._send_html(templates.error_page(
                    user, 404, "Koşum bulunamadı."), 404)
            return self._send_html(templates.run_page(user, run))
        if len(parts) == 4 and parts[0] == "runs" and parts[2] == "files":
            return self._serve_run_file(user, parts[1], parts[3])
        if len(parts) == 3 and parts[0] == "runs" and parts[2] == "archive.zip":
            return self._serve_archive(user, parts[1])
        return self._send_html(templates.error_page(user, 404,
                                                    "Sayfa bulunamadı."), 404)

    def _serve_run_file(self, user: dict, run_id: str, name: str):
        run = self.db.get_run(user["org_id"], run_id)
        if not run or not run.get("engine_run_id") or name not in RUN_FILES:
            return self._send_html(templates.error_page(
                user, 404, "Dosya bulunamadı."), 404)
        f = (runs_dir(self.data_root, run["org_id"], run["project_id"])
             / run["engine_run_id"] / name)
        if not f.is_file():
            return self._send_html(templates.error_page(
                user, 404, "Dosya bulunamadı."), 404)
        self._send(f.read_bytes(), 200, RUN_FILES[name],
                   [("Content-Disposition",
                     f'attachment; filename="{run["engine_run_id"]}-{name}"'
                     if name != "report.html" else "inline")])

    def _serve_archive(self, user: dict, run_id: str):
        run = self.db.get_run(user["org_id"], run_id)
        if not run or not run.get("engine_run_id"):
            return self._send_html(templates.error_page(
                user, 404, "Koşum bulunamadı."), 404)
        run_dir = (runs_dir(self.data_root, run["org_id"], run["project_id"])
                   / run["engine_run_id"])
        if not run_dir.is_dir():
            return self._send_html(templates.error_page(
                user, 404, "Koşum klasörü yok."), 404)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for f in sorted(run_dir.rglob("*")):
                if f.is_file():
                    zf.write(f, f.name)
        self._send(buf.getvalue(), 200, "application/zip",
                   [("Content-Disposition",
                     f'attachment; filename="kanitizi-{run["engine_run_id"]}.zip"')])

    # ----------------------------------------------------------- POST
    def do_POST(self):
        # Gövdeyi HER şeyden önce oku/drene et: erken reddedilen (403/429)
        # istemcide yarım yazılmış gövde ve bağlantı reseti üretmesin.
        try:
            body = self._read_body()
        except _TooLarge:
            return self._send_html(templates.error_page(
                None, 413, "Yükleme çok büyük."), 413)
        except _BadRequest:
            return self._send_html(templates.error_page(
                None, 400, "Geçersiz istek."), 400)
        try:
            if not self._origin_ok():
                return self._send_html(templates.error_page(
                    self._user(), 403, "Origin reddedildi."), 403)
            self._route_post(body)
        except Exception as exc:
            self._server_error(exc)

    def _route_post(self, body: bytes):
        path = urllib.parse.urlparse(self.path).path
        parts = [p for p in path.split("/") if p]
        if parts and parts[0] == "logout":
            auth.delete_session(self.db, self._token())
            return self._redirect("/login")
        if parts and parts[0] == "login":
            if self.limiter.locked(self._client_ip):
                return self._send_html(templates.login_page(
                    error="Çok fazla başarısız deneme — 5 dakika bekleyin."), 429)
            form = self._form(body)
            user = auth.login(self.db, form.get("email", ""),
                              form.get("password", ""))
            if not user:
                self.limiter.record_fail(self._client_ip)
                return self._send_html(templates.login_page(
                    error="E-posta veya parola hatalı.",
                    email=form.get("email", "")), 401)
            self.limiter.record_success(self._client_ip)
            auth.purge_expired_sessions(self.db)
            token = auth.create_session(self.db, user["id"])
            return self._redirect("/projects", self._session_cookie(token))
        if parts and parts[0] == "register":
            # Kayıt hız sınırı: açık uç nokta üzerinden toplu sahte
            # organizasyon açılmasın (IP başına başarısız deneme sayacı;
            # başarılı kayıt sayacı sıfırlar).
            reg_key = "reg:" + self._client_ip
            if self.limiter.locked(reg_key):
                return self._send_html(templates.register_page(
                    error="Çok fazla kayıt denemesi — 5 dakika sonra "
                          "tekrar deneyin."), 429)
            form = self._form(body)
            try:
                user = auth.register(self.db, form.get("org", ""),
                                     form.get("email", ""),
                                     form.get("password", ""),
                                     form.get("brand", ""))
            except auth.AuthError as exc:
                self.limiter.record_fail(reg_key)
                return self._send_html(templates.register_page(
                    error=str(exc), form=form), 400)
            self.limiter.record_success(reg_key)
            token = auth.create_session(self.db, user["id"])
            return self._redirect("/projects", self._session_cookie(token))

        user = self._user()
        if not user:
            return self._redirect("/login")

        if parts == ["projects"]:
            form = self._form(body)
            name = (form.get("name") or "").strip()[:120]
            if not name:
                return self._send_html(templates.projects_page(
                    user, self.db.org_projects(user["org_id"]),
                    flash="Proje adı gerekli."), 400)
            pid = new_id()
            self.db.execute(
                "INSERT INTO projects(id, org_id, name, description, preset, "
                "created_by, created_at) VALUES(?,?,?,?,?,?,?)",
                (pid, user["org_id"], name,
                 (form.get("description") or "").strip()[:300],
                 form.get("preset", "generic") or "generic",
                 user["id"], utcnow()))
            return self._redirect(f"/projects/{pid}")

        if len(parts) == 3 and parts[0] == "projects" and parts[2] == "packages":
            project = self.db.org_project(user["org_id"], parts[1])
            if not project:
                return self._send_html(templates.error_page(
                    user, 404, "Proje bulunamadı."), 404)
            ctype = self.headers.get("Content-Type", "")
            if "multipart/form-data" not in ctype:
                return self._send_html(templates.project_page(
                    user, project,
                    self.db.project_packages(user["org_id"], project["id"]),
                    self.db.project_runs(user["org_id"], project["id"]),
                    error="Dosya yükleme multipart olmalı."), 400)
            try:
                _fields, files = parse_multipart(ctype, body)
                meta = save_upload(self.data_root, user["org_id"],
                                   project["id"], files)
            except (MultipartError, StorageError) as exc:
                return self._send_html(templates.project_page(
                    user, project,
                    self.db.project_packages(user["org_id"], project["id"]),
                    self.db.project_runs(user["org_id"], project["id"]),
                    error=str(exc)), 400)
            self.db.execute(
                "INSERT INTO packages(id, org_id, project_id, display_name, "
                "storage_path, file_count, size_bytes, uploaded_by, "
                "created_at) VALUES(?,?,?,?,?,?,?,?,?)",
                (meta["id"], user["org_id"], project["id"],
                 meta["display_name"], meta["storage_path"],
                 meta["file_count"], meta["size_bytes"], user["id"],
                 utcnow()))
            return self._redirect(f"/projects/{project['id']}")

        if len(parts) == 3 and parts[0] == "projects" and parts[2] == "runs":
            project = self.db.org_project(user["org_id"], parts[1])
            if not project:
                return self._send_html(templates.error_page(
                    user, 404, "Proje bulunamadı."), 404)
            form = self._form(body)
            package = self.db.get_package(user["org_id"],
                                          form.get("package", ""))
            if not package or package["project_id"] != project["id"]:
                return self._send_html(templates.project_page(
                    user, project,
                    self.db.project_packages(user["org_id"], project["id"]),
                    self.db.project_runs(user["org_id"], project["id"]),
                    error="Paket seçilmedi veya geçersiz."), 400)
            run_id = new_id()
            compare = form.get("compare", "").strip()
            if compare:
                prev = self.db.one(
                    "SELECT id FROM runs WHERE org_id=? AND engine_run_id=? "
                    "AND project_id=?",
                    (user["org_id"], compare, project["id"]))
                if not prev:
                    compare = ""
            self.db.execute(
                "INSERT INTO runs(id, org_id, project_id, package_id, "
                "status, preset, compare_to, brand, queued_at) "
                "VALUES(?,?,?,?,?,?,?,?,?)",
                (run_id, user["org_id"], project["id"], package["id"],
                 "queued", form.get("preset", "generic") or "generic",
                 compare, (form.get("brand") or "").strip()[:80], utcnow()))
            self.runner.enqueue(run_id)
            return self._redirect(f"/runs/{run_id}")

        return self._send_html(templates.error_page(user, 404,
                                                    "Sayfa bulunamadı."), 404)


class _TooLarge(Exception):
    pass


class _BadRequest(Exception):
    pass


def create_app(db: Database, data_root: Path,
               static_dir: Path | None = None, port: int = 0
               ) -> ThreadingHTTPServer:
    Handler.db = db
    Handler.data_root = Path(data_root)
    Handler.static_dir = Path(static_dir or Path(__file__).parent / "static")
    Handler.runner = AuditRunner(db, Handler.data_root)
    Handler.limiter = _RateLimiter()   # sunucu örneği başına taze limitçi
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
