"""Kimlik doğrulama — PBKDF2 parola, sunucu tarafı oturumları.

- Parola: PBKDF2-HMAC-SHA256, 16 bayt tuz, 600_000 iterasyon (OWASP 2023),
  sabit süreli karşılaştırma (hmac.compare_digest). Doğrulama, kayıttaki
  iterasyon sayısını okur — eski özetler yine doğrulanır.
- Oturum: 32 bayt rastgele belirteç; DB'de yalnız SHA-256 ÖZETİ saklanır
  (veritabanı sızsa bile çerezler geçerli olmaz). 7 gün ömür; istemcide
  HttpOnly + SameSite=Strict.
- Zamanlama eşitleme: bilinmeyen e-postada da sahte bir PBKDF2 koşar —
  kullanıcı sayımına (enumeration) karşı yanıt süresi eşitlenir.
- Kayıt: organizasyon + ilk kullanıcı (rol: owner) birlikte oluşur —
  organizasyon bazlı veri ayrımının kökü.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import time

from . import plans
from .db import Database, new_id, utcnow

PBKDF2_ITERATIONS = 600_000
SESSION_TTL_S = 7 * 24 * 3600
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$")


class AuthError(ValueError):
    pass


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"),
                             salt, PBKDF2_ITERATIONS)
    return f"pbkdf2${PBKDF2_ITERATIONS}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, iters, salt_hex, dk_hex = stored.split("$")
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"),
                                 bytes.fromhex(salt_hex), int(iters))
        return hmac.compare_digest(dk.hex(), dk_hex)
    except (ValueError, TypeError):
        return False


_dummy_hash_cache: str | None = None


def _dummy_verify(password: str) -> None:
    """Zamanlama eşitleme: bilinmeyen kullanıcıda da PBKDF2 maliyeti öde."""
    global _dummy_hash_cache
    if _dummy_hash_cache is None:
        _dummy_hash_cache = hash_password("timing-equalization-dummy")
    verify_password(password, _dummy_hash_cache)


def _validate(email: str, password: str, org_name: str) -> None:
    if not _EMAIL_RE.match(email or ""):
        raise AuthError("Geçerli bir e-posta girin.")
    if len(password or "") < 8:
        raise AuthError("Parola en az 8 karakter olmalı.")
    if not (org_name or "").strip():
        raise AuthError("Organizasyon adı gerekli.")


def register(db: Database, org_name: str, email: str, password: str,
             brand: str = "") -> dict:
    """Organizasyon + sahip kullanıcı oluşturur; kullanıcı kaydı döner."""
    email = (email or "").strip().lower()
    org_name = (org_name or "").strip()[:120]
    _validate(email, password, org_name)
    if db.one("SELECT id FROM users WHERE email=?", (email,)):
        raise AuthError("Bu e-posta ile kayıtlı bir kullanıcı var.")
    org_id = new_id()
    db.execute(
        "INSERT INTO organizations(id, name, brand, plan, created_at) "
        "VALUES(?,?,?,?,?)",
        (org_id, org_name, (brand or "").strip()[:80],
         plans.default_plan_code(), utcnow()))
    user_id = new_id()
    db.execute(
        "INSERT INTO users(id, org_id, email, password_hash, role, "
        "created_at) VALUES(?,?,?,?,?,?)",
        (user_id, org_id, email, hash_password(password), "owner", utcnow()))
    user = db.one("SELECT u.*, o.name AS org_name, o.brand AS org_brand, "
                  "o.plan AS org_plan FROM users u "
                  "JOIN organizations o ON o.id=u.org_id WHERE u.id=?",
                  (user_id,))
    assert user is not None  # az önce eklendi
    return user


def login(db: Database, email: str, password: str) -> dict | None:
    email = (email or "").strip().lower()
    user = db.one(
        "SELECT u.*, o.name AS org_name, o.brand AS org_brand, "
        "o.plan AS org_plan FROM users u "
        "JOIN organizations o ON o.id=u.org_id WHERE u.email=?", (email,))
    if not user:
        _dummy_verify(password or "")   # zamanlama eşitleme (enumeration)
        return None
    if not verify_password(password or "", user["password_hash"]):
        return None
    return user


def _token_hash(token: str) -> str:
    """Oturum belirteci DB'de özetiyle saklanır (çıerez değildir)."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_session(db: Database, user_id: str) -> str:
    token = secrets.token_urlsafe(32)
    db.execute("INSERT INTO sessions(token, user_id, expires_at, created_at) "
               "VALUES(?,?,?,?)",
               (_token_hash(token), user_id,
                time.time() + SESSION_TTL_S, utcnow()))
    return token


def session_user(db: Database, token: str | None) -> dict | None:
    if not token:
        return None
    row = db.one(
        "SELECT s.expires_at, u.id AS user_id FROM sessions s "
        "JOIN users u ON u.id=s.user_id WHERE s.token=?", (_token_hash(token),))
    if not row or row["expires_at"] < time.time():
        if row:
            db.execute("DELETE FROM sessions WHERE token=?",
                       (_token_hash(token),))
        return None
    return db.one(
        "SELECT u.*, o.name AS org_name, o.brand AS org_brand, "
        "o.plan AS org_plan FROM users u "
        "JOIN organizations o ON o.id=u.org_id WHERE u.id=?",
        (row["user_id"],))


def delete_session(db: Database, token: str | None) -> None:
    if token:
        db.execute("DELETE FROM sessions WHERE token=?", (_token_hash(token),))


def purge_expired_sessions(db: Database) -> None:
    db.execute("DELETE FROM sessions WHERE expires_at < ?", (time.time(),))


# ------------------------------------------------ davetler (org-içi kullanıcı)
INVITE_TTL_S = 24 * 3600          # davet bağlantısı 24 saat geçerli
RESET_TTL_S = 30 * 60             # parola sıfırlama bağlantısı 30 dk


def create_invitation(db: Database, org_id: str, email: str, role: str,
                      created_by: str) -> str:
    """Davet üretir; davet URL'inde taşınacak token'ı döndürür.

    Token DB'de yalnız özetiyle tutulur (oturum belirteçleri gibi).
    Token üretir; teslimat web katmanında opsiyonel SMTP ile yapılır.
    SMTP yoksa bağlantı kuruluş sahibi/operatör iletişim kanalıyla iletilir.
    """
    email = (email or "").strip().lower()
    if not _EMAIL_RE.match(email):
        raise AuthError("Geçerli bir e-posta girin.")
    if role not in ("owner", "member"):
        raise AuthError("Geçersiz rol.")
    if db.one("SELECT id FROM users WHERE email=?", (email,)):
        raise AuthError("Bu e-posta zaten kayıtlı.")
    token = secrets.token_urlsafe(24)
    db.execute(
        "INSERT INTO invitations(id, org_id, email, role, token_hash, "
        "created_by, created_at, expires_at) VALUES(?,?,?,?,?,?,?,?)",
        (new_id(), org_id, email, role, _token_hash(token), created_by,
         utcnow(), time.time() + INVITE_TTL_S))
    return token


def get_invitation(db: Database, token: str) -> dict | None:
    """Token'ın o anki geçerli (bekleyen, süresi dolmamış) davetini döndürür."""
    if not token:
        return None
    inv = db.one(
        "SELECT i.*, o.name AS org_name FROM invitations i "
        "JOIN organizations o ON o.id = i.org_id WHERE i.token_hash=?",
        (_token_hash(token),))
    if not inv or inv["accepted_at"] or inv["expires_at"] < time.time():
        return None
    return inv


def accept_invitation(db: Database, token: str, email: str,
                      password: str) -> dict:
    """Davetle kullanıcı oluşturur (org ve rol davetten gelir)."""
    inv = get_invitation(db, token)
    if not inv:
        raise AuthError("Davet bağlantısı geçersiz veya süresi dolmuş.")
    email = (email or "").strip().lower()
    if email != inv["email"]:
        raise AuthError("Kayıt e-postası davetteki e-postayla eşleşmelidir.")
    if len(password or "") < 8:
        raise AuthError("Parola en az 8 karakter olmalı.")
    if db.one("SELECT id FROM users WHERE email=?", (email,)):
        raise AuthError("Bu e-posta zaten kayıtlı.")
    uid = new_id()
    db.execute(
        "INSERT INTO users(id, org_id, email, password_hash, role, "
        "created_at) VALUES(?,?,?,?,?,?)",
        (uid, inv["org_id"], email, hash_password(password), inv["role"],
         utcnow()))
    db.execute("UPDATE invitations SET accepted_at=? WHERE id=?",
               (utcnow(), inv["id"]))
    user = db.one("SELECT u.*, o.name AS org_name, o.brand AS org_brand, "
                  "o.plan AS org_plan FROM users u "
                  "JOIN organizations o ON o.id=u.org_id WHERE u.id=?",
                  (uid,))
    assert user is not None            # az önce eklendi
    return user


def org_invitations(db: Database, org_id: str) -> list[dict]:
    return db.query(
        "SELECT * FROM invitations WHERE org_id=? "
        "ORDER BY created_at DESC LIMIT 50", (org_id,))


# ------------------------------------------------ parola sıfırlama
def create_password_reset(db: Database, user_id: str) -> str:
    """Tek kullanımlık sıfırlama token'ı üretir (30 dk ömür).

    Güvenlik modeli: SMTP yoksa bağlantı yalnızca üreten tarafa (owner
    arayüzü / operatör CLI) gösterilir ve güvenli iletişim kanalıyla iletilir.
    'Parolamı unuttum' sayfası token ÜRETMEZ (herkes adına üretilebilir
    olmasın diye).
    """
    token = secrets.token_urlsafe(24)
    db.execute(
        "INSERT INTO password_resets(token_hash, user_id, created_at, "
        "expires_at) VALUES(?,?,?,?)",
        (_token_hash(token), user_id, utcnow(), time.time() + RESET_TTL_S))
    return token


def consume_password_reset(db: Database, token: str,
                           new_password: str) -> dict | None:
    """Token geçerliyse parolayı değiştirir; kullanıcı kaydı döner."""
    if not token or len(new_password or "") < 8:
        return None
    row = db.one("SELECT * FROM password_resets WHERE token_hash=?",
                 (_token_hash(token),))
    if not row or row["used_at"] or row["expires_at"] < time.time():
        return None
    user = db.one("SELECT * FROM users WHERE id=?", (row["user_id"],))
    if not user:
        return None
    db.execute("UPDATE users SET password_hash=? WHERE id=?",
               (hash_password(new_password), user["id"]))
    db.execute("UPDATE password_resets SET used_at=? WHERE token_hash=?",
               (utcnow(), _token_hash(token)))
    # parola değişti: o kullanıcının TÜM oturumları düşürülür
    db.execute("DELETE FROM sessions WHERE user_id=?", (user["id"],))
    return user
