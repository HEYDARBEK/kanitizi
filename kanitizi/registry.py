"""Registry yükleyici — YAML (blueprint) veya tablo (CSV/XLSX matris).

Ticari köprü: gerçek dünyada izlenebilirlik matrisi Excel'dedir.
'İzlenebilirlik matrisi' dosyası: adında traceab|matrix|registry geçen
csv/xlsx; ya da kimlik sütunu tespit edilen ilk csv/xlsx.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

from . import office
from .ids import ID_TOKEN
from .models import Finding
from .presets import Preset

CHECK_HINT = re.compile(r"(traceab|matrix|registry|izlenebilirlik)", re.I)
_ID_HEADER = re.compile(r"^(req(uirement)?[\s_-]*)?id$|^(req|requirement)$", re.I)

# kanonik alan → başlık eş anlamlıları (tablo başlıklarını eşlemek için)
_LINK_ALIASES = {
    "design": ("design", "architecture", "arch"),
    "contract": ("contract",),
    "tests": ("test", "verif", "validation"),
    "evals": ("eval",),
    "evidence": ("evidence", "kanıt"),
    "verification": ("verif", "verification"),
}


@dataclass
class RegistryEntry:
    id: str
    links: dict[str, list[str]] = field(default_factory=dict)
    row: int = 0


@dataclass
class RegistryInfo:
    kind: str  # 'yaml' | 'tabular'
    rel: str
    entries: list[RegistryEntry] = field(default_factory=list)
    error: str = ""
    # tabloda/registry'de fiilen mevcut kanonik bağlantı alanları;
    # olmayan sütun 'boş bağlantı' olarak raporlanmaz
    fields_present: set[str] = field(default_factory=set)


def _split_cell(value: str) -> list[str]:
    return [t.strip() for t in re.split(r"[;,/]| ve ", value) if t.strip()]


def load_registry(ctx, preset: Preset) -> tuple[Optional[RegistryInfo], list[str]]:
    """(registry|None, hata_mesajları)."""
    errors: list[str] = []

    # 1) YAML (blueprint formatı)
    rel_yaml = ctx.find_first(["traceability-registry.yaml"])
    if rel_yaml:
        ok, data = ctx.parse_yaml(rel_yaml)
        if not ok:
            return RegistryInfo("yaml", rel_yaml, error=f"parse hatası: {data}"), \
                [f"registry parse edilemedi: {data}"]
        if not isinstance(data, dict) or not isinstance(data.get("requirements"), list):
            return RegistryInfo("yaml", rel_yaml, error="'requirements' listesi yok"), \
                ["registry 'requirements' listesi yok"]
        entries = []
        fields: set[str] = set()
        for e in data["requirements"]:
            if not isinstance(e, dict) or not e.get("id"):
                continue
            links = {k: list(v or []) for k, v in e.items()
                     if k != "id" and isinstance(v, list)}
            fields.update(links.keys())
            entries.append(RegistryEntry(id=str(e["id"]), links=links))
        return RegistryInfo("yaml", rel_yaml, entries=entries,
                            fields_present=fields), []

    # 2) Tablo (csv/xlsx)
    candidates = [f for f in ctx.text_sources()
                  if f.lower().endswith((".csv", ".xlsx"))]
    named = [f for f in candidates if CHECK_HINT.search(f)]
    for rel in named + [f for f in candidates if f not in named]:
        info = _load_tabular(ctx, rel, preset)
        if info is None:
            continue  # tanınabilir matris değil; sıradaki aday
        if info.error:
            errors.append(f"{rel}: {info.error}")
            continue
        return info, errors
    if candidates and not errors:
        errors.append("csv/xlsx dosyaları var ama hiçbirinde kimlik sütunu "
                      "tanınmadı (başlıkta 'ID'/'Requirement' bekleniyor)")
    return None, errors


def _load_tabular(ctx, rel: str, preset: Preset) -> Optional[RegistryInfo]:
    path = ctx.root / rel
    try:
        if rel.lower().endswith(".csv"):
            rows = office.extract_csv_rows(path)
        else:
            rows = office.extract_xlsx_rows(path)
    except office.OfficeParseError as exc:
        return RegistryInfo("tabular", rel, error=str(exc))

    if not rows:
        return None
    header = rows[0]
    id_col = None
    for i, h in enumerate(header):
        if h and _ID_HEADER.match(h.strip()):
            id_col = i
            break
    if id_col is None:
        return None
    # kanonik link sütunları
    link_cols: dict[int, str] = {}
    for i, h in enumerate(header):
        if not h or i == id_col:
            continue
        hl = h.lower()
        for canon in preset.required_link_fields:
            aliases = _LINK_ALIASES.get(canon, (canon,))
            if any(a in hl for a in aliases):
                link_cols[i] = canon
                break
    entries = []
    for r, row in enumerate(rows[1:], start=2):
        if id_col >= len(row) or not (row[id_col] or "").strip():
            continue
        cell = row[id_col].strip()
        m = ID_TOKEN.search(cell)
        rid = m.group(0) if m else cell
        links: dict[str, list[str]] = {}
        for i, canon in link_cols.items():
            val = row[i].strip() if i < len(row) else ""
            if val:
                links[canon] = _split_cell(val)
        entries.append(RegistryEntry(id=rid, links=links, row=r))
    return RegistryInfo("tabular", rel, entries=entries,
                        fields_present=set(link_cols.values()))


def registry_missing_finding(rel: str, errors: list[str]) -> Finding:
    from .checks.c5_traceability import CHECK_ID, CHECK_NAME
    return Finding(
        CHECK_ID, CHECK_NAME, "error",
        "Registry okunamadı: " + ("; ".join(errors) or
                                  "kayıt dosyası bulunamadı"),
        remedy="traceability-registry.yaml veya izlenebilirlik matrisi "
               "(csv/xlsx) ekleyin; sütun başlıklarını kontrol edin.")
