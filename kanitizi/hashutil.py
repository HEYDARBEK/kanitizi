"""Hedef paket hash manifestı — read-only kanıtı için.

Koşum öncesi ve sonrası paketin tüm dosyalarının SHA-256 özeti çıkarılır;
iki özet aynıysa hedefe hiç yazılmadığı kanıtlanır (A3 kabul kriteri).
"""

from __future__ import annotations

import hashlib
from pathlib import Path

SKIP_SUFFIXES = {".tmp", ".log", ".swp"}


def digest_target(root: Path) -> tuple[str, int]:
    """Paket içeriğinin kararlı özetini üretir.

    Dönen değer: (genel özet, dosya sayısı). Genel özet, sıralı
    'göreli-yol:içerik-hash' satırlarının SHA-256'sidir.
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
        h = hashlib.sha256(path.read_bytes()).hexdigest()
        entries.append(f"{rel}:{h}")
        count += 1
    digest = hashlib.sha256("\n".join(entries).encode("utf-8")).hexdigest()
    return digest, count
