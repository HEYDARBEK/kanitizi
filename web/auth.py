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
        (org_id, org_name, (brand or "").strip()[:80], "pilot", utcnow()))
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
