"""Optional SMTP delivery for invitation and password-reset links.

The pilot remains usable without SMTP: callers receive a safe on-screen
fallback. Credentials are read only from environment variables and are never
written to the database or audit log.
"""

from __future__ import annotations

import os
import smtplib
import ssl
from email.message import EmailMessage
from urllib.parse import urljoin


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def public_link(path: str) -> str:
    """Return an absolute public link when configured, otherwise relative."""
    base = _env("KANITIZI_PUBLIC_BASE_URL")
    return urljoin(base.rstrip("/") + "/", path.lstrip("/")) if base else path


def configured() -> bool:
    return bool(_env("KANITIZI_SMTP_HOST") and _env("KANITIZI_MAIL_FROM"))


def send_link(kind: str, recipient: str, path: str, expires: str) -> bool:
    """Send one transactional link; return False when SMTP is not configured.

    Exceptions are deliberately propagated to the caller so the UI can retain
    the link fallback and report delivery failure without losing the token.
    """
    if not configured():
        return False
    host = _env("KANITIZI_SMTP_HOST")
    port = int(_env("KANITIZI_SMTP_PORT", "587"))
    username = _env("KANITIZI_SMTP_USER")
    password = os.environ.get("KANITIZI_SMTP_PASSWORD", "")
    mode = _env("KANITIZI_SMTP_SECURITY", "starttls").lower()
    link = public_link(path)
    subject = ("Kanıtİzi kuruluş daveti" if kind == "invite"
               else "Kanıtİzi parola sıfırlama")
    message = EmailMessage()
    message["From"] = _env("KANITIZI_MAIL_FROM")
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(
        f"Merhaba,\n\nKanıtİzi bağlantınız:\n{link}\n\n"
        f"Bu bağlantı {expires} geçerlidir ve tek kullanımlıktır.\n")
    context = ssl.create_default_context()
    if mode == "ssl":
        smtp = smtplib.SMTP_SSL(host, port, context=context, timeout=15)
    else:
        smtp = smtplib.SMTP(host, port, timeout=15)
    with smtp:
        if mode == "starttls":
            smtp.starttls(context=context)
        if username:
            smtp.login(username, password)
        smtp.send_message(message)
    return True
