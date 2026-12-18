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

import hashlib
import io
import json
import os
import re
import smtplib
import threading
import time
import traceback
import urllib.parse
import zipfile
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from kanitizi import __version__
from kanitizi.presets import available as available_presets
from . import auditlog, auth, mailer, plans, templates
from .db import Database, new_id, utcnow
from .multipart import MultipartError, parse_multipart
from .runner import AuditRunner
from .storage import (StorageError, delete_tree_safely, disk_state,
                      invalidate_size_cache, org_size_bytes, runs_dir,
                      save_upload)

MAX_BODY = 150 * 1024 * 1024
RUN_FILES = {"report.html": "text/html; charset=utf-8",
             "report.md": "text/markdown; charset=utf-8",
             "findings.jsonl": "application/x-ndjson; charset=utf-8",
             "run_manifest.json": "application/json; charset=utf-8",
             "registry-draft.yaml": "text/yaml; charset=utf-8"}
_RATE_WINDOW = 600          # saniye
_RATE_MAX_FAILS = 5
_RATE_LOCK = 300            # saniye


def _decorate_packages(data_root: Path, packages: list[dict], db: Database) -> list[dict]:
    """UI için paket içindeki dosya adlarını ve koşum sayısını ekler."""
    out = []
    for p in packages:
        row = dict(p)
        root = data_root / p["storage_path"]
        try:
            row["file_names"] = sorted(
                str(x.relative_to(root)).replace("\\", "/")
                for x in root.rglob("*") if x.is_file())
        except OSError:
            row["file_names"] = []
        row["run_count"] = db.one(
            "SELECT COUNT(*) AS n FROM runs WHERE package_id=?", (p["id"],))["n"]
        out.append(row)
    return out


def _validate_preset_spec(spec: str) -> str:
    """Web üzerinden gelen profil adını yalnızca hazır profillerle sınırlar.

    Path traversal / keyfi dosya okuma koruması: kullanıcı 'iso26262,iec62304'
    gibi yalnızca available_presets() içindeki kodları verebilir.
    """
    allowed = set(available_presets())
    raw = (spec or "generic").strip()
    if not raw:
        return "generic"
    parts = [p.strip() for p in re.split(r"[,+]", raw) if p.strip()]
    if not parts:
        return "generic"
    for p in parts:
        if p not in allowed:
            raise _BadRequest(f"Geçersiz profil: {p}")
    return ",".join(parts)


class _RateLimiter:
    """Thread-safe hız sınırlayıcı — başarısız deneme kilidi + kayan pencere."""

    def __init__(self):
        self._lock = threading.Lock()
        self._fails: dict[str, list] = {}
        self._hits: dict[str, list[float]] = {}

    def _evict(self, now: float) -> None:
        if len(self._fails) > 2000:
            stale = [k for k, v in self._fails.items()
                     if (v[2] and now >= v[2]) or (not v[2] and now - v[1] > _RATE_WINDOW)]
            for k in stale:
                self._fails.pop(k, None)

    def locked(self, ip: str) -> bool:
        now = time.time()
        with self._lock:
            rec = self._fails.get(ip)
            if not rec:
                return False
            _count, _window, lock_until = rec
            if lock_until and now < lock_until:
                return True
            if lock_until:
                del self._fails[ip]
            return False

    def record_fail(self, ip: str) -> None:
        now = time.time()
        with self._lock:
            self._evict(now)
            rec = self._fails.get(ip)
            if not rec or now - rec[1] > _RATE_WINDOW:
                self._fails[ip] = [1, now, 0]
                return
            rec[0] += 1
            if rec[0] >= _RATE_MAX_FAILS:
                rec[2] = now + _RATE_LOCK

    def record_success(self, ip: str) -> None:
        with self._lock:
            self._fails.pop(ip, None)

    def allow_hit(self, key: str, max_hits: int, window_s: float) -> bool:
        """Başarılı istekler dahil sabit pencere limiti (ör. saatlik kayıt)."""
        now = time.time()
        with self._lock:
            arr = [t for t in self._hits.get(key, []) if now - t < window_s]
            if len(arr) >= max_hits:
                self._hits[key] = arr
                return False
            arr.append(now)
            self._hits[key] = arr
            return True


class Handler(BaseHTTPRequestHandler):
    db: Database = None          # type: ignore[assignment]
    runner: AuditRunner = None   # type: ignore[assignment]
    data_root: Path = None       # type: ignore[assignment]
    static_dir: Path = None      # type: ignore[assignment]
    server_version = "KanitiziWeb/1.0"   # başlık latin-1: ASCII olmalı
    limiter: "_RateLimiter" = _RateLimiter()
    behind_proxy: bool = False   # HTTPS ters vekil arkası: Secure çerez + XFF
    quota_bytes: int = 0         # 0 = kota yok (orgs/ toplam bayt üst sınırı)
    # Soket zaman aşımı (saniye): yavaş/açıkta bekleten istemciler (slowloris)
    # iş parçacığını sonsuz tutmasın; süre dolunca bağlantı kapanır.
    timeout = 120

    def log_message(self, format, *args):   # noqa: A002 — temel sınıf adı
        pass

    # ------------------------------------------------------- yardımcılar
    @property
    def _client_ip(self) -> str:
        if self.behind_proxy:
            # Güven: yalnız güvenilir ters vekilin koyduğu başlığa bakılır
            # (create_app(behind_proxy=True) yalnız vekil arkasında açılmalı)
            xff = self.headers.get("X-Forwarded-For", "")
            if xff:
                return xff.split(",")[0].strip()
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
                  "default-src 'self'; img-src 'self' data:; "
                  "object-src 'none'; base-uri 'self'; form-action 'self'; "
                  "frame-ancestors 'self'"),
                 ("X-Frame-Options", "SAMEORIGIN"),
                 ("Permissions-Policy",
                  "camera=(), microphone=(), geolocation=(), payment=()")]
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
        secure = "; Secure" if self.behind_proxy else ""
        return (f"kanitizi_session={token}; Path=/; HttpOnly; "
                f"SameSite=Strict; Max-Age={auth.SESSION_TTL_S}{secure}")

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
        return {k: v[0] for k, v in self._form_all(body).items()}

    def _form_all(self, body: bytes | None = None) -> dict[str, list[str]]:
        """Tüm değerleri liste olarak döndürür (çoklu select desteği)."""
        body = self._read_body() if body is None else body
        return urllib.parse.parse_qs(
            body.decode("utf-8", "replace"),
            keep_blank_values=True)

    def _require_owner(self, user: dict) -> str | None:
        """Owner değilse 403 sayfası döner; owner'sa None."""
        if user.get("role") != "owner":
            self._send_html(templates.error_page(
                user, 403, "Bu işlem için kuruluş sahibi (owner) olmanız "
                           "gerekir."), 403)
            return "blocked"
        return None

    def _ops_warning(self) -> str:
        """Disk/kota uyarısı — doluysa ana sayfalarda bant olarak gösterilir
        ve yeni yük/koşum reddedilir."""
        try:
            st = disk_state(self.data_root, self.quota_bytes)
        except OSError:
            return ""
        if st["quota_exceeded"]:
            return ("Depolama kotası aşıldı — yeni yükleme/koşum kabul "
                    "edilmiyor. Kuruluş sahibinize başvurun.")
        if st["disk_low"]:
            return (f"Sunucu diski dolu ({st['disk_percent']}%) — "
                    "operatörle iletişime geçin.")
        return ""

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
        query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        user = self._user()
        if path == "/":
            if user:
                return self._redirect("/projects")
            # anonim — uygulama içi landing page (gerçek katalog verisiyle)
            from kanitizi.presets import catalog
            return self._send_html(templates.landing_page(
                standards=[(r["code"], r["title"]) for r in catalog()]))
        if path == "/healthz":
            # Korunmasız sağlık sondası (ters vekil/izleme için) — veri sızdırmaz
            pending = self.db.one(
                "SELECT COUNT(*) AS n FROM runs WHERE status IN "
                "('queued','running')") or {"n": 0}
            return self._send(json.dumps({
                "status": "ok",
                "version": __version__,
                "service": "kanitizi-web",
                "pending_runs": pending["n"],
            }).encode("utf-8"), 200, "application/json")
        if path == "/readyz":
            # Liveness'tan ayrı tutulur: süreç ayakta olsa bile veri kökü
            # veya SQLite bağlantısı kullanılamıyorsa trafik verilmemeli.
            checks = {"data_root": self.data_root.is_dir()}
            try:
                self.db.one("SELECT 1 AS ok")
                checks["database"] = True
            except Exception:
                checks["database"] = False
            ready = all(checks.values())
            return self._send(json.dumps({
                "status": "ready" if ready else "not_ready",
                "version": __version__,
                "service": "kanitizi-web",
                "checks": checks,
            }).encode("utf-8"), 200 if ready else 503, "application/json")
        if path == "/forgot":
            return self._send_html(templates.forgot_page())
        if path == "/privacy":
            return self._send_html(templates.privacy_page(user))
        if path == "/terms":
            return self._send_html(templates.terms_page(user))
        if path == "/pricing":
            return self._send_html(templates.pricing_page(user))
        if path == "/templates/traceability-matrix.csv":
            csv_data = (
                "Requirement ID,Design,Tests,Evidence\r\n"
                "REQ-001,DES-001,TEST-001,EVID-001\r\n"
                "REQ-002,DES-002,TEST-002,EVID-002\r\n"
            ).encode("utf-8-sig")
            return self._send(
                csv_data, 200, "text/csv; charset=utf-8",
                [("Content-Disposition",
                  'attachment; filename="kanitizi-traceability-template.csv"')])
        if path in ("/login", "/register"):
            if user:
                return self._redirect("/projects")
            if path == "/login":
                return self._send_html(templates.login_page())
            invite_token = (query.get("invite") or [""])[0]
            inv = auth.get_invitation(self.db, invite_token)
            if invite_token and not inv:
                return self._send_html(templates.error_page(
                    None, 400, "Davet bağlantısı geçersiz veya süresi dolmuş. "
                               "Kuruluş sahibinden yeni davet isteyin."), 400)
            return self._send_html(templates.register_page(
                invite=inv, invite_token=invite_token))
        if len(path.split("/")) == 3 and path.startswith("/reset/"):
            token = path.split("/")[2]
            row = self.db.one(
                "SELECT pr.*, u.email AS email FROM password_resets pr "
                "JOIN users u ON u.id=pr.user_id WHERE pr.token_hash=?",
                (hashlib.sha256(token.encode()).hexdigest(),))
            if not row or row["used_at"] or row["expires_at"] < time.time():
                return self._send_html(templates.error_page(
                    None, 400, "Sıfırlama bağlantısı geçersiz, kullanılmış "
                               "veya süresi dolmuş."), 400)
            return self._send_html(templates.reset_page(token))
        if path == "/static/style.css":
            return self._send((self.static_dir / "style.css").read_bytes(),
                              200, "text/css; charset=utf-8")
        if path == "/static/app.js":
            return self._send((self.static_dir / "app.js").read_bytes(),
                              200, "application/javascript; charset=utf-8")
        if path == "/sample-report":
            # örnek rapor — gerçek koşum çıktısı (site/assets), salt-okunur
            report = (self.static_dir.parent.parent / "site" / "assets"
                      / "sample-report.html")
            return self._send(report.read_bytes(),
                              200, "text/html; charset=utf-8")
        if not user:
            return self._redirect("/login")

        parts = [p for p in path.split("/") if p]
        if parts == ["standards"]:
            # Standart kataloğu — tüm roller için bilgi sayfası (S7):
            # destek seviyeleri, kapsam ve dürüstlük sınırları şeffaf.
            from kanitizi.presets import LEVEL_LABELS, catalog
            return self._send_html(templates.standards_page(
                user, catalog(), LEVEL_LABELS))
        if parts == ["projects"]:
            # son denetimler — salt-okunur gerçek veri (uydurma yok)
            recent = self.db.query(
                "SELECT r.id, r.verdict, r.preset, r.findings_total, "
                "r.finished_at, p.name AS project_name FROM runs r "
                "JOIN projects p ON p.id = r.project_id "
                "WHERE r.org_id = ? AND r.status = 'done' "
                "ORDER BY r.finished_at DESC LIMIT 6", (user["org_id"],))
            month_prefix = utcnow()[:7]
            runs_month = (self.db.one(
                "SELECT COUNT(*) AS n FROM runs WHERE org_id=? AND queued_at LIKE ?",
                (user["org_id"], month_prefix + "%")) or {"n": 0})["n"]
            total_runs = (self.db.one(
                "SELECT COUNT(*) AS n FROM runs WHERE org_id=?",
                (user["org_id"],)) or {"n": 0})["n"]
            usage = {
                "plan": plans.get_plan(user.get("org_plan")),
                "org_bytes": org_size_bytes(self.data_root, user["org_id"]),
                "runs_month": runs_month,
                "total_runs": total_runs,
            }
            return self._send_html(templates.projects_page(
                user, self.db.org_projects(user["org_id"]),
                flash=self._ops_warning(), recent_runs=recent, usage=usage))
        if parts == ["users"]:
            if user.get("role") != "owner":
                return self._send_html(templates.error_page(
                    user, 403, "Bu sayfa için kuruluş sahibi olmanız "
                               "gerekir."), 403)
            return self._send_html(templates.users_page(
                user,
                self.db.query(
                    "SELECT id, email, role, created_at FROM users "
                    "WHERE org_id=? ORDER BY created_at", (user["org_id"],)),
                auth.org_invitations(self.db, user["org_id"])))
        if parts == ["audit-log"]:
            if user.get("role") != "owner":
                return self._send_html(templates.error_page(
                    user, 403, "Bu sayfa için kuruluş sahibi olmanız "
                               "gerekir."), 403)
            return self._send_html(templates.audit_log_page(
                user, auditlog.recent(self.db, user["org_id"])))
        if len(parts) == 2 and parts[0] == "projects":
            project = self.db.org_project(user["org_id"], parts[1])
            if not project:
                return self._send_html(templates.error_page(
                    user, 404, "Proje bulunamadı."), 404)
            return self._send_html(templates.project_page(
                user, project,
                _decorate_packages(self.data_root,
                                   self.db.project_packages(user["org_id"], project["id"]),
                                   self.db),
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
            # v4.4 — INCOMPLETE gerekçeleri motor manifestından okunur
            # (salt-okunur; run satırına geçici alan olarak eklenir)
            if run.get("engine_run_id"):
                mf = (runs_dir(self.data_root, run["org_id"],
                               run["project_id"])
                      / run["engine_run_id"] / "run_manifest.json")
                if mf.is_file():
                    try:
                        man = json.loads(mf.read_text(encoding="utf-8"))
                        run = {**run, "incomplete_reasons":
                               man.get("incomplete_reasons") or []}
                    except (ValueError, OSError):
                        pass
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
        extra = [("Content-Disposition",
                  f'attachment; filename="{run["engine_run_id"]}-{name}"'
                  if name != "report.html" else "inline")]
        if name == "report.html":
            # Savunma derinliği: raporlar kullanıcı içeriğinden üretilir;
            # inline gösterimde script/form/frame kesinlikle kapalı kalır.
            extra.append(("Content-Security-Policy",
                          "default-src 'none'; style-src 'unsafe-inline'; "
                          "img-src data:; base-uri 'none'; form-action 'none'"))
        self._send(f.read_bytes(), 200, RUN_FILES[name], extra)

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
        except _BadRequest as exc:
            return self._send_html(templates.error_page(
                self._user(), 400, str(exc) or "Geçersiz istek."), 400)
        except Exception as exc:
            self._server_error(exc)

    def _route_post(self, body: bytes):
        path = urllib.parse.urlparse(self.path).path
        parts = [p for p in path.split("/") if p]
        if parts and parts[0] == "logout":
            user = self._user()
            if user:
                auditlog.log(self.db, "logout", user["org_id"], user["id"])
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
            auditlog.log(self.db, "login", user["org_id"], user["id"])
            token = auth.create_session(self.db, user["id"])
            return self._redirect("/projects", self._session_cookie(token))
        if parts and parts[0] == "register":
            # Kayıt hız sınırı: hem başarısız deneme kilidi hem başarılı
            # kayıtlar dahil saatlik IP limiti (sahte org spam koruması).
            reg_key = "reg:" + self._client_ip
            if self.limiter.locked(reg_key):
                return self._send_html(templates.register_page(
                    error="Çok fazla kayıt denemesi — 5 dakika sonra "
                          "tekrar deneyin."), 429)
            hourly_cap = int(os.environ.get("KANITIZI_REG_HOURLY_LIMIT", "25"))
            form = self._form(body)
            invite_token = form.get("invite", "").strip()
            if invite_token:
                # Davetli kayıt: org ve rol davetten gelir, e-posta eşleşmeli
                try:
                    user = auth.accept_invitation(
                        self.db, invite_token, form.get("email", ""),
                        form.get("password", ""))
                except auth.AuthError as exc:
                    self.limiter.record_fail(reg_key)
                    return self._send_html(templates.register_page(
                        error=str(exc)), 400)
                self.limiter.record_success(reg_key)
                auditlog.log(self.db, "register_invited",
                             user["org_id"], user["id"],
                             detail="rol: " + user["role"])
                token = auth.create_session(self.db, user["id"])
                return self._redirect("/projects",
                                      self._session_cookie(token))
            if hourly_cap > 0 and not self.limiter.allow_hit(
                    "reg-ok:" + self._client_ip, hourly_cap, 3600.0):
                return self._send_html(templates.register_page(
                    error="Bu IP adresinden saatlik yeni kuruluş kayıt "
                          "sınırına ulaşıldı. Daha sonra tekrar deneyin.",
                    form=form), 429)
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
            auditlog.log(self.db, "register", user["org_id"], user["id"],
                         detail=f"org: {user['org_name']}")
            token = auth.create_session(self.db, user["id"])
            return self._redirect("/projects", self._session_cookie(token))
        if len(parts) == 2 and parts[0] == "reset":
            # Parola sıfırlama (tek kullanımlık token ile + hız sınırı)
            rst_key = "rst:" + self._client_ip
            if self.limiter.locked(rst_key):
                return self._send_html(templates.error_page(
                    None, 429, "Çok fazla deneme — 5 dakika bekleyin."), 429)
            form = self._form(body)
            user = auth.consume_password_reset(
                self.db, parts[1], form.get("password", ""))
            if not user:
                self.limiter.record_fail(rst_key)
                return self._send_html(templates.error_page(
                    None, 400, "Sıfırlama bağlantısı geçersiz veya süresi "
                               "dolmuş, ya da parola çok kısa."), 400)
            self.limiter.record_success(rst_key)
            auditlog.log(self.db, "password_reset", user["org_id"],
                         user["id"])
            return self._send_html(templates.login_page(
                error="Parolanız güncellendi — yeni parolanızla giriş "
                      "yapın."))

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
            plan = plans.get_plan(user.get("org_plan"))
            cur_projs = self.db.org_projects(user["org_id"])
            if plan.max_projects > 0 and len(cur_projs) >= plan.max_projects:
                return self._send_html(templates.projects_page(
                    user, cur_projs,
                    flash=f"Mevcut planınızda ({plan.title}) en fazla "
                          f"{plan.max_projects} proje oluşturabilirsiniz. "
                          "Sınırsız proje için Pro plana geçin (/pricing)."), 402)
            preset_val = _validate_preset_spec(form.get("preset", "generic"))
            pid = new_id()
            self.db.execute(
                "INSERT INTO projects(id, org_id, name, description, preset, "
                "created_by, created_at) VALUES(?,?,?,?,?,?,?)",
                (pid, user["org_id"], name,
                 (form.get("description") or "").strip()[:300],
                 preset_val,
                 user["id"], utcnow()))
            auditlog.log(self.db, "project_create", user["org_id"],
                         user["id"], "project", pid, name[:80])
            return self._redirect(f"/projects/{pid}")

        if len(parts) == 3 and parts[0] == "projects" and parts[2] == "demo":
            project = self.db.org_project(user["org_id"], parts[1])
            if not project:
                return self._send_html(templates.error_page(
                    user, 404, "Proje bulunamadı."), 404)
            warn = self._ops_warning()
            if warn:
                return self._send_html(templates.project_page(
                    user, project,
                    self.db.project_packages(user["org_id"], project["id"]),
                    self.db.project_runs(user["org_id"], project["id"]),
                    error=warn), 507)
            demo_dir = Path(__file__).resolve().parent.parent / "demo" / "customer-package"
            if not demo_dir.is_dir():
                return self._send_html(templates.project_page(
                    user, project,
                    self.db.project_packages(user["org_id"], project["id"]),
                    self.db.project_runs(user["org_id"], project["id"]),
                    error="Örnek paket sunucuda bulunamadı."), 404)
            demo_files = [
                ("files", f.name, f.read_bytes())
                for f in sorted(demo_dir.iterdir()) if f.is_file()
            ]
            meta = save_upload(self.data_root, user["org_id"],
                               project["id"], demo_files)
            self.db.execute(
                "INSERT INTO packages(id, org_id, project_id, display_name, "
                "storage_path, file_count, size_bytes, uploaded_by, "
                "created_at) VALUES(?,?,?,?,?,?,?,?,?)",
                (meta["id"], user["org_id"], project["id"],
                 "Örnek Paket (SRS + İzlenebilirlik Matrisi)",
                 meta["storage_path"], meta["file_count"],
                 meta["size_bytes"], user["id"], utcnow()))
            auditlog.log(self.db, "demo_load", user["org_id"],
                         user["id"], "package", meta["id"],
                         f"{meta['file_count']} örnek dosya")
            run_id = new_id()
            self.db.execute(
                "INSERT INTO runs(id, org_id, project_id, package_id, "
                "status, preset, compare_to, brand, queued_at) "
                "VALUES(?,?,?,?,?,?,?,?,?)",
                (run_id, user["org_id"], project["id"], meta["id"],
                 "queued", "iso26262", "",
                 user.get("org_brand", "") if plans.get_plan(user.get("org_plan")).allow_white_label else "",
                 utcnow()))
            self.runner.enqueue(run_id)
            invalidate_size_cache()
            return self._redirect(f"/runs/{run_id}")

        if len(parts) == 3 and parts[0] == "projects" and parts[2] == "packages":
            project = self.db.org_project(user["org_id"], parts[1])
            if not project:
                return self._send_html(templates.error_page(
                    user, 404, "Proje bulunamadı."), 404)
            warn = self._ops_warning()
            if warn:
                return self._send_html(templates.project_page(
                    user, project,
                    self.db.project_packages(user["org_id"], project["id"]),
                    self.db.project_runs(user["org_id"], project["id"]),
                    error=warn), 507)
            plan = plans.get_plan(user.get("org_plan"))
            if plan.max_storage_mb > 0:
                org_used = org_size_bytes(self.data_root, user["org_id"])
                if org_used + len(body) > plan.max_storage_mb * 1024 * 1024:
                    return self._send_html(templates.project_page(
                        user, project,
                        self.db.project_packages(user["org_id"], project["id"]),
                        self.db.project_runs(user["org_id"], project["id"]),
                        error=f"Kuruluş depolama kotası ({plan.max_storage_mb} MB) "
                              "aşıldı. Eski paketleri silin veya planınızı yükseltin (/pricing)."), 507)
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
            auditlog.log(self.db, "package_upload", user["org_id"],
                         user["id"], "package", meta["id"],
                         f"{meta['file_count']} dosya, "
                         f"{meta['size_bytes']} bayt")
            invalidate_size_cache()      # kota kontrolü bayatlamasın
            return self._redirect(f"/projects/{project['id']}")

        if len(parts) == 3 and parts[0] == "projects" and parts[2] == "runs":
            project = self.db.org_project(user["org_id"], parts[1])
            if not project:
                return self._send_html(templates.error_page(
                    user, 404, "Proje bulunamadı."), 404)
            warn = self._ops_warning()
            if warn:
                return self._send_html(templates.project_page(
                    user, project,
                    self.db.project_packages(user["org_id"], project["id"]),
                    self.db.project_runs(user["org_id"], project["id"]),
                    error=warn), 507)
            form = self._form(body)
            # çoklu profil seçimi: preset=a&preset=b → 'a,b' + beyaz liste doğrulaması
            picked = [p for p in self._form_all(body).get("preset", [])
                      if p and p != "generic"]
            raw_preset = ",".join(picked) if picked else \
                (form.get("preset", "generic") or "generic")
            preset_spec = _validate_preset_spec(raw_preset)
            plan = plans.get_plan(user.get("org_plan"))
            if plan.max_runs_per_month > 0:
                month_prefix = utcnow()[:7]
                used_runs = (self.db.one(
                    "SELECT COUNT(*) AS n FROM runs WHERE org_id=? AND queued_at LIKE ?",
                    (user["org_id"], month_prefix + "%")) or {"n": 0})["n"]
                if used_runs >= plan.max_runs_per_month:
                    return self._send_html(templates.project_page(
                        user, project,
                        self.db.project_packages(user["org_id"], project["id"]),
                        self.db.project_runs(user["org_id"], project["id"]),
                        error=f"Aylık denetim kotanız ({plan.max_runs_per_month}) doldu. "
                              "Sınırsız denetim için Pro plana geçin (/pricing)."), 402)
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
            brand_val = ((form.get("brand") or "").strip()[:80]
                         if plan.allow_white_label else "")
            self.db.execute(
                "INSERT INTO runs(id, org_id, project_id, package_id, "
                "status, preset, compare_to, brand, queued_at) "
                "VALUES(?,?,?,?,?,?,?,?,?)",
                (run_id, user["org_id"], project["id"], package["id"],
                 "queued", preset_spec, compare, brand_val, utcnow()))
            self.runner.enqueue(run_id)
            auditlog.log(self.db, "run_start", user["org_id"], user["id"],
                         "run", run_id,
                         f"paket {package['id']}, ön ayar {preset_spec}")
            return self._redirect(f"/runs/{run_id}")

        # ---- koşum yeniden başlatma (hata → kuyruğa geri) --------------
        if len(parts) == 3 and parts[0] == "runs" and parts[2] == "retry":
            run = self.db.get_run(user["org_id"], parts[1])
            if not run:
                return self._send_html(templates.error_page(
                    user, 404, "Koşum bulunamadı."), 404)
            if run["status"] != "error":
                return self._redirect(f"/runs/{parts[1]}")
            self.runner.retry(parts[1])
            auditlog.log(self.db, "run_retry", user["org_id"], user["id"],
                         "run", parts[1])
            return self._redirect(f"/runs/{parts[1]}")

        # ---- koşum silme (owner; fiziksel + denetlenebilir) -----------
        if len(parts) == 3 and parts[0] == "runs" and parts[2] == "delete":
            run = self.db.get_run(user["org_id"], parts[1])
            if not run:
                return self._send_html(templates.error_page(
                    user, 404, "Koşum bulunamadı."), 404)
            if self._require_owner(user):
                return None
            if run["status"] in ("queued", "running"):
                return self._send_html(templates.error_page(
                    user, 409, "Çalışan veya kuyruktaki koşum silinemez; "
                               "tamamlanmasını bekleyin."), 409)
            if run.get("engine_run_id"):
                delete_tree_safely(
                    runs_dir(self.data_root, run["org_id"],
                             run["project_id"]) / run["engine_run_id"],
                    self.data_root)
            self.db.execute("DELETE FROM runs WHERE id=? AND org_id=?",
                            (parts[1], user["org_id"]))
            auditlog.log(self.db, "run_delete", user["org_id"], user["id"],
                         "run", parts[1],
                         f"{run.get('findings_total')} bulgu, karar "
                         f"{run.get('verdict')}")
            invalidate_size_cache()
            return self._redirect(f"/projects/{run['project_id']}")

        # ---- paket silme (owner; koşumsuz paket) ----------------------
        if (len(parts) == 5 and parts[0] == "projects"
                and parts[2] == "packages" and parts[4] == "delete"):
            project = self.db.org_project(user["org_id"], parts[1])
            package = self.db.get_package(user["org_id"], parts[3])
            if not project or not package or \
                    package["project_id"] != project["id"]:
                return self._send_html(templates.error_page(
                    user, 404, "Paket bulunamadı."), 404)
            if self._require_owner(user):
                return None
            has_runs = self.db.one(
                "SELECT id FROM runs WHERE package_id=? AND org_id=?",
                (package["id"], user["org_id"]))
            if has_runs:
                return self._send_html(templates.error_page(
                    user, 409, "Bu pakete ait koşumlar var. Paket silinmeden "
                               "önce proje sayfasındaki koşum geçmişinden "
                               "ilgili koşumları tek tek silin."), 409)
            # storage_path veri köküne göredir; silme yine kökle hapsedilir
            delete_tree_safely(self.data_root / package["storage_path"],
                               self.data_root)
            self.db.execute("DELETE FROM packages WHERE id=? AND org_id=?",
                            (package["id"], user["org_id"]))
            auditlog.log(self.db, "package_delete", user["org_id"],
                         user["id"], "package", package["id"],
                         f"{package['file_count']} dosya silindi "
                         f"(fiziksel)")
            invalidate_size_cache()
            return self._redirect(f"/projects/{project['id']}")

        # ---- proje silme (owner; paketsiz proje) ----------------------
        if len(parts) == 3 and parts[0] == "projects" and parts[2] == "delete":
            project = self.db.org_project(user["org_id"], parts[1])
            if not project:
                return self._send_html(templates.error_page(
                    user, 404, "Proje bulunamadı."), 404)
            if self._require_owner(user):
                return None
            has_pkg = self.db.one(
                "SELECT id FROM packages WHERE project_id=? AND org_id=?",
                (project["id"], user["org_id"]))
            if has_pkg:
                return self._send_html(templates.error_page(
                    user, 409, "Projede paket var — önce paketleri ve "
                               "koşumları silin."), 409)
            self.db.execute("DELETE FROM projects WHERE id=? AND org_id=?",
                            (project["id"], user["org_id"]))
            auditlog.log(self.db, "project_delete", user["org_id"],
                         user["id"], "project", project["id"],
                         project["name"][:80])
            return self._redirect("/projects")

        # ---- kuruluş silme (owner; KVKK kendi verisini silme hakkı) ----
        if parts == ["org", "delete"]:
            if self._require_owner(user):
                return None
            org_id = user["org_id"]
            active = self.db.one(
                "SELECT id FROM runs WHERE org_id=? AND status IN ('queued','running')",
                (org_id,))
            if active:
                return self._send_html(templates.error_page(
                    user, 409, "Aktif/çalışan denetim varken kuruluş silinemez; "
                               "tamamlanmasını bekleyin."), 409)
            delete_tree_safely(self.data_root / "orgs" / org_id, self.data_root)
            with self.db.conn() as c:
                c.execute("DELETE FROM runs WHERE org_id=?", (org_id,))
                c.execute("DELETE FROM packages WHERE org_id=?", (org_id,))
                c.execute("DELETE FROM projects WHERE org_id=?", (org_id,))
                c.execute("DELETE FROM invitations WHERE org_id=?", (org_id,))
                c.execute("DELETE FROM password_resets WHERE user_id IN "
                          "(SELECT id FROM users WHERE org_id=?)", (org_id,))
                c.execute("DELETE FROM sessions WHERE user_id IN "
                          "(SELECT id FROM users WHERE org_id=?)", (org_id,))
                c.execute("DELETE FROM audit_log WHERE org_id=?", (org_id,))
                c.execute("DELETE FROM users WHERE org_id=?", (org_id,))
                c.execute("DELETE FROM organizations WHERE id=?", (org_id,))
            invalidate_size_cache()
            return self._redirect("/login")

        # ---- kullanıcı yönetimi (owner) --------------------------------
        if parts == ["users", "invite"]:
            if self._require_owner(user):
                return None
            plan = plans.get_plan(user.get("org_plan"))
            cur_users = (self.db.one(
                "SELECT COUNT(*) AS n FROM users WHERE org_id=?",
                (user["org_id"],)) or {"n": 0})["n"]
            if plan.max_users > 0 and cur_users >= plan.max_users:
                return self._send_html(templates.users_page(
                    user,
                    self.db.query(
                        "SELECT id, email, role, created_at FROM users "
                        "WHERE org_id=? ORDER BY created_at",
                        (user["org_id"],)),
                    auth.org_invitations(self.db, user["org_id"]),
                    error=f"Mevcut planınızda ({plan.title}) en fazla "
                          f"{plan.max_users} kullanıcı olabilir. Ekip "
                          "üyeleri eklemek için Pro plana geçin (/pricing)."), 402)
            form = self._form(body)
            role = form.get("role", "member")
            try:
                token = auth.create_invitation(
                    self.db, user["org_id"], form.get("email", ""),
                    role if role in ("owner", "member") else "member",
                    user["id"])
            except auth.AuthError as exc:
                return self._send_html(templates.users_page(
                    user,
                    self.db.query(
                        "SELECT id, email, role, created_at FROM users "
                        "WHERE org_id=? ORDER BY created_at",
                        (user["org_id"],)),
                    auth.org_invitations(self.db, user["org_id"]),
                    error=str(exc)), 400)
            auditlog.log(self.db, "invite_create", user["org_id"],
                         user["id"], "invitation", form.get("email", ""),
                         f"rol: {role}")
            link = f"/register?invite={token}"
            delivered = False
            delivery_error = ""
            try:
                delivered = mailer.send_link("invite", form.get("email", ""),
                                             link, "24 saat")
            except (OSError, ValueError, smtplib.SMTPException) as exc:
                delivery_error = str(exc)[:160]
            if delivered:
                notice = "Davet e-postası gönderildi (24 saat geçerli)."
            elif delivery_error:
                notice = ("Davet üretildi fakat e-posta gönderilemedi; "
                          f"güvenli kanaldan iletin. ({delivery_error}) "
                          f"Bağlantı: {link}")
            else:
                notice = ("Davet bağlantısı üretildi (24 saat geçerli). "
                          f"Güvenli bir kanaldan iletin: {link}")
            return self._send_html(templates.users_page(
                user,
                self.db.query(
                    "SELECT id, email, role, created_at FROM users "
                    "WHERE org_id=? ORDER BY created_at", (user["org_id"],)),
                auth.org_invitations(self.db, user["org_id"]),
                notice=notice))
        if len(parts) == 3 and parts[0] == "users" and parts[2] == "reset":
            if self._require_owner(user):
                return None
            target = self.db.one(
                "SELECT * FROM users WHERE id=? AND org_id=?",
                (parts[1], user["org_id"]))
            if not target:
                return self._send_html(templates.error_page(
                    user, 404, "Kullanıcı bulunamadı."), 404)
            token = auth.create_password_reset(self.db, target["id"])
            link = f"/reset/{token}"
            delivered = False
            delivery_error = ""
            try:
                delivered = mailer.send_link("reset", target["email"], link,
                                             "30 dakika")
            except (OSError, ValueError, smtplib.SMTPException) as exc:
                delivery_error = str(exc)[:160]
            if delivered:
                notice = "Parola sıfırlama e-postası gönderildi (30 dakika geçerli)."
            elif delivery_error:
                notice = ("Sıfırlama bağlantısı üretildi fakat e-posta "
                          f"gönderilemedi; güvenli kanaldan iletin. ({delivery_error}) "
                          f"Bağlantı: {link}")
            else:
                notice = ("Parola sıfırlama bağlantısı üretildi (30 dk geçerli, "
                          f"tek kullanımlık). Güvenli kanaldan iletin: {link}")
            return self._send_html(templates.users_page(
                user,
                self.db.query(
                    "SELECT id, email, role, created_at FROM users "
                    "WHERE org_id=? ORDER BY created_at", (user["org_id"],)),
                auth.org_invitations(self.db, user["org_id"]),
                notice=notice))
        if len(parts) == 3 and parts[0] == "users" and parts[2] == "role":
            if self._require_owner(user):
                return None
            form = self._form(body)
            new_role = form.get("role", "")
            target = self.db.one(
                "SELECT * FROM users WHERE id=? AND org_id=?",
                (parts[1], user["org_id"]))
            if not target or new_role not in ("owner", "member"):
                return self._send_html(templates.error_page(
                    user, 400, "Geçersiz kullanıcı veya rol."), 400)
            if target["id"] == user["id"] and new_role != "owner":
                return self._send_html(templates.error_page(
                    user, 400, "Kendi owner rolünüzü düşüremezsiniz "
                               "(kuruluş yöneticisiz kalmasın)."), 400)
            self.db.execute("UPDATE users SET role=? WHERE id=?",
                            (new_role, target["id"]))
            auditlog.log(self.db, "role_change", user["org_id"], user["id"],
                         "user", target["id"],
                         f"{target['role']} → {new_role}")
            return self._redirect("/users")

        return self._send_html(templates.error_page(user, 404,
                                                    "Sayfa bulunamadı."), 404)


class _TooLarge(Exception):
    pass


class _BadRequest(Exception):
    pass


def create_app(db: Database, data_root: Path,
               static_dir: Path | None = None, port: int = 0,
               behind_proxy: bool = False, quota_bytes: int = 0
               ) -> ThreadingHTTPServer:
    Handler.db = db
    Handler.data_root = Path(data_root)
    Handler.static_dir = Path(static_dir or Path(__file__).parent / "static")
    Handler.runner = AuditRunner(db, Handler.data_root)
    Handler.limiter = _RateLimiter()   # sunucu örneği başına taze limitçi
    Handler.behind_proxy = behind_proxy
    Handler.quota_bytes = quota_bytes
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
