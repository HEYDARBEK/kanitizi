"""C3 — Çapraz referans / doküman kapanışı.

Kural kaynağı: validation-protocol.md §1 (dependency closure).
master-plan kataloğunda ve katalog maps_to alanında adı geçen her Dxx
dokümanı pakette dosya olarak mevcut olmalı. Diskte olup hiçbir yerde
referans edilmeyen dokümanlar bilgi amaçlı raporlanır.
"""

from __future__ import annotations

import re

from ..models import Finding

CHECK_ID = "C3"
CHECK_NAME = "xref_docs_closure"

_RANGE = re.compile(r"D(\d{2})\s*[–—-]\s*D(\d{2})")
_SINGLE = re.compile(r"\bD(\d{2})\b")


def _collect_doc_refs(ctx) -> set[str]:
    refs: set[str] = set()
    md_files = ctx.glob(".md")
    yaml_files = ctx.glob(".yaml") + ctx.glob(".yml")
    for rel in md_files + yaml_files:
        text = ctx.read(rel)
        for m in _RANGE.finditer(text):
            lo, hi = int(m.group(1)), int(m.group(2))
            if 0 < lo <= hi <= 99:
                refs.update(f"D{i:02d}" for i in range(lo, hi + 1))
        for m in _SINGLE.finditer(text):
            refs.add(f"D{m.group(1)}")
    return refs


def run(ctx) -> list[Finding]:
    findings: list[Finding] = []
    refs = _collect_doc_refs(ctx)
    on_disk: set[str] = set()
    for rel in ctx.glob(".md"):
        name = rel.split("/")[-1]
        m = re.match(r"^(D\d{2})-", name)
        if m:
            on_disk.add(m.group(1))

    for ref in sorted(refs):
        if not ctx.find_by_prefix(ref):
            findings.append(Finding(
                CHECK_ID, CHECK_NAME, "error",
                f"Referans verilen doküman pakette yok: {ref}",
                evidence=f"{ref}, paketteki doküman kümesinde geçiyor ama {ref}-*.md dosyası bulunamadı",
                remedy=f"{ref} dokümanını ekle veya referansı kaldır."))

    orphans = sorted(on_disk - refs)
    if orphans:
        findings.append(Finding(
            CHECK_ID, CHECK_NAME, "info",
            f"Diskte mevcut ama hiçbir yerde referans edilmeyen dokümanlar: {', '.join(orphans)}",
            evidence="yalnızca bilgi; kapanış hatası değil"))
    return findings
