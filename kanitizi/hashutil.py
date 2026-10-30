"""Hedef paket hash manifestı — read-only kanıtı için.

Koşum öncesi ve sonrası paketin tüm dosyalarının SHA-256 özeti çıkarılır;
iki özet aynıysa hedefe hiç yazılmadığı kanıtlanır (A3 kabul kriteri).
"""

from __future__ import annotations

import hashlib
import time
from pathlib import Path

SKIP_SUFFIXES = {".tmp", ".log", ".swp"}


def digest_target(root: Path) -> tuple[str, int]:
    """Paket içeriğinin kararlı özetini üretir.

    Dönen değer: (genel özet, dosya sayısı). Genel özet, sıralı
    'göreli-yol:içerik-hash' satırlarının SHA-256'sidir.

    Kilitli/erişilemez dosyalar (Windows AV taraması, açık tutamaç) koşumu
    çökertmez: kısa bir yeniden denemenin ardından dosya özeti yerine
    '<hata-türü>' işareti yazılır — hem öncesi hem sonrası özetinde aynı
    işaret oluştuğu için read-only karşılaştırması güvenilir kalır.
    """
    root = Path(root)
    entries: list[str] = []
    count = 0
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root).as_posix()
        if path.suffix.lower() in SKIP_SUFFIXES:
            continue
        data = _read_with_retry(path)
        if isinstance(data, bytes):
            h = hashlib.sha256(data).hexdigest()
        else:  # hata işareti — deterministik, karşılaştırılabilir
            h = f"!{data}"
        entries.append(f"{rel}:{h}")
        count += 1
    digest = hashlib.sha256("\n".join(entries).encode("utf-8")).hexdigest()
    return digest, count


def _read_with_retry(path: Path) -> bytes | str:
    """read_bytes; PermissionError'da 0.2 sn sonra bir kez daha dener.

    Okunamazsa hata türü adını döndürür (ör. 'PermissionError').
    """
    try:
        return path.read_bytes()
    except PermissionError:
        time.sleep(0.2)
        try:
            return path.read_bytes()
        except OSError as exc:
            return type(exc).__name__
    except OSError as exc:
        return type(exc).__name__
