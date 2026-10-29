"""ID şeması tarama — paketin kendi id düzenini öğrenme.

Ticari çekirdek: müşteri 'REQ-100' yazıyorsa sistem o şemayı tanır;
kapama denetimi ön ayardaki (veya CLI ile verilen) önek kümesine göre
yapılır. Otomatik öğrenme yalnızca BİLGİ amaçlıdır — P0 üretmez.
"""

from __future__ import annotations

import re

# ÖR: REQ-100, FR-012, TC-101, SRS-003
ID_TOKEN = re.compile(r"\b([A-Z][A-Z0-9]{1,7})-(\d{2,5})\b")


def scan_ids(lines) -> dict[str, set[str]]:
    """Metin satırlarından prefix → tam-id kümesi haritası çıkarır."""
    out: dict[str, set[str]] = {}
    for line in lines:
        for m in ID_TOKEN.finditer(line):
            out.setdefault(m.group(1), set()).add(m.group(0))
    return out


def scan_sources(ctx, exclude: set[str] | None = None) -> dict[str, set[str]]:
    """Tüm metin kaynaklarını (md/txt/docx/xlsx/csv) tarar."""
    exclude = exclude or set()
    merged: dict[str, set[str]] = {}
    for rel in ctx.text_sources():
        if rel in exclude:
            continue
        for prefix, ids in scan_ids(ctx.text_lines(rel)).items():
            merged.setdefault(prefix, set()).update(ids)
    return merged


def scheme_summary(schemes: dict[str, set[str]]) -> str:
    return ", ".join(f"{p} ({len(ids)})" for p, ids in
                     sorted(schemes.items(), key=lambda kv: (-len(kv[1]), kv[0])))
