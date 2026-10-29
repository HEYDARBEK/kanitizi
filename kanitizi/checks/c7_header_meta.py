"""C7 — Doküman başlık meta verisi (Version/Status).

Kural kaynağı: D18 teslim disiplini + master-plan ortak şablonu:
her doküman Version ve Status beyanı taşımalı.
v1.5: .md/.txt yanında .docx taranır; Türkçe 'Sürüm/Durum' tanınır.
"""

from __future__ import annotations

import re

from ..models import Finding

CHECK_ID = "C7"
CHECK_NAME = "header_meta"

# 'Version: 1.0', '**Version:** 0.1.0', 'version 2' veya 'Sürüm 1.0' biçimleri
_VERSION = re.compile(r"(version|sürüm)\s*[:：]?[*\s]*\d", re.IGNORECASE)
_STATUS = re.compile(r"(status|durum)\s*[:：][*\s]*\w", re.IGNORECASE)
_HEAD_LINES = 25
_SCANNED_SUFFIXES = (".md", ".txt", ".docx")


def run(ctx) -> list[Finding]:
    findings: list[Finding] = []
    scanned = [f for f in ctx.files
               if f.lower().endswith(_SCANNED_SUFFIXES)]
    for rel in scanned:
        head = "\n".join(ctx.text_lines(rel)[:_HEAD_LINES])
        miss = []
        if not _VERSION.search(head):
            miss.append("Version")
        if not _STATUS.search(head):
            miss.append("Status")
        if miss:
            findings.append(Finding(
                CHECK_ID, CHECK_NAME, "warning",
                f"Doküman başlığında {', '.join(miss)} beyanı yok: {rel}",
                file=rel, line=1,
                evidence=f"ilk {_HEAD_LINES} satır/blok tarandı",
                remedy="Başlığa Version/Status (Sürüm/Durum) satırı ekle."))
    return findings
