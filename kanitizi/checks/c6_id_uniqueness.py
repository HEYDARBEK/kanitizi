"""C6 — ID benzersizliği ve sarkık (dangling) referanslar.

Kural kaynağı: validation-protocol.md §1 (duplicate/missing IDs) +
master-plan.md: 'CI yinelenen ID'leri, çözümsüz referansları reddetmeli.'
v1.5: genel id düzeni (ids.ID_TOKEN) ve tablo registry desteği.
"""

from __future__ import annotations

from ..ids import ID_TOKEN
from ..models import Finding
from ..presets import default_preset
from ..registry import load_registry

CHECK_ID = "C6"
CHECK_NAME = "id_uniqueness"

_ID = ID_TOKEN


def run(ctx) -> list[Finding]:
    findings: list[Finding] = []
    preset = ctx.preset or default_preset()
    reg, _ = load_registry(ctx, preset)
    reg_rel = reg.rel if reg else None

    # paketin tüm metin kaynaklarındaki id'ler (tanım araması için;
    # registry dosyasının kendisi hariç)
    corpus: dict[str, list[str]] = {}
    for f in ctx.text_sources():
        if reg_rel is not None and f == reg_rel:
            continue
        for m in _ID.finditer("\n".join(ctx.text_lines(f))):
            corpus.setdefault(m.group(0), []).append(f)

    if reg is None or reg.error:
        return findings  # C5 zaten registry sorununu raporlar

    seen: dict[str, int] = {}
    req_ids: list[str] = []
    for e in reg.entries:
        req_ids.append(e.id)
        for tokens in e.links.values():
            for token in tokens:
                t = token.strip()
                if _ID.fullmatch(t):
                    seen[t] = seen.get(t, 0) + 1

    # gereksinim id'leri benzersiz olmalı
    dups_req = sorted({r for r in req_ids if req_ids.count(r) > 1})
    if dups_req:
        findings.append(Finding(
            CHECK_ID, CHECK_NAME, "error",
            f"Registry'de yinelenen gereksinim id: {', '.join(dups_req)}",
            file=reg_rel, line=1,
            remedy="Yinelenen girdileri birleştir veya yeniden numaralandır."))

    # bağlantı id'leri birden fazla girdide tekrar etmemeli
    dups_link = sorted(t for t, n in seen.items() if n > 1)
    if dups_link:
        findings.append(Finding(
            CHECK_ID, CHECK_NAME, "warning",
            f"Registry'de birden fazla girdiye bağlanan id: {', '.join(dups_link)}",
            file=reg_rel, line=1,
            remedy="Paylaşılan kanıt bilinçliyse gerekçesini kaydet."))

    # sarkık referanslar: registry'de geçen bağlantı id'si paketin hiçbir
    # dokümanında yok (gereksinim önekleri hariç — onları C5 kapatma denetler)
    dangling = sorted(t for t in seen
                      if t not in corpus
                      and t.split("-")[0] not in preset.requirement_prefixes)
    if dangling:
        findings.append(Finding(
            CHECK_ID, CHECK_NAME, "warning",
            f"Registry'de geçen ancak paket dokümanlarında hiç tanımlanmamış id: "
            f"{', '.join(dangling[:25])}" + (f" (+{len(dangling)-25})" if len(dangling) > 25 else ""),
            file=reg_rel, line=1,
            evidence="Bu id'ler paketin metin kaynaklarında (md/docx/xlsx/csv) görünmüyor",
            remedy="İlgili dokümanlarda tanımlarını ekle veya registry'yi düzelt."))
    return findings
