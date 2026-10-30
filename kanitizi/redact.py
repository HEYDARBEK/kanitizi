"""Bulgu metinlerinden hassas değerlerin maskelenmesi.

Denetlenen paketlerde bazen parola/token anahtar değerleri doküman
satırlarında yaşar; bunlar kanıt (evidence) alanlarına kelimesi kelimesine
akar. Bulgu, rapora ve findings.jsonl'e girmeden önce belirgin anahtar
değerleri maskelenir — deterministik olduğu için tekrarlanabilirlik (A2)
bozulmaz.

Kapsam bilinçli olarak dardır: yalnız 'key=value' biçimli parola benzeri
atamalar, bearer token'ları ve 32+ hex / 40+ base64 koşuları. Dosya
içeriklerinin tamamı taranmaz; yalnız bulgu metni/evidence maskelenir.
"""

from __future__ import annotations

import re

_SECRET_KV = re.compile(
    r"(?i)\b(password|passwd|pwd|secret|token|api[_-]?key|apikey|"
    r"access[_-]?key|private[_-]?key)\b\s*[:=]\s*(\S{4,})")
_BEARER = re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._+\-/=]{8,}")
_HEX_RUN = re.compile(r"\b[A-Fa-f0-9]{32,}\b")
_B64_RUN = re.compile(r"(?<![A-Za-z0-9+/])[A-Za-z0-9+/]{40,}={0,2}(?![A-Za-z0-9+/])")

_REDACTED = "***REDACTED***"


def redact(text: str) -> str:
    """Belirgin anahtar değerlerini maskeler; diğer metne dokunmaz."""
    if not text:
        return text
    text = _SECRET_KV.sub(lambda m: f"{m.group(1)}={_REDACTED}", text)
    text = _BEARER.sub(f"bearer {_REDACTED}", text)
    text = _HEX_RUN.sub(_REDACTED, text)
    text = _B64_RUN.sub(_REDACTED, text)
    return text
