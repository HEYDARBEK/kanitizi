"""C5 — İzlenebilirlik kapanışı (çekirdek ticari kontrol).

Kural kaynağı: traceability-registry.yaml coverage_rule +
master-plan.md 'Required traceability' bölümü:
'Her FR, NFR ve uygun PRD maddesi release öncesi kapatılmalıdır.'

v1.5: registry artık YAML (blueprint) VEYA izlenebilirlik matrisi
(csv/xlsx) olabilir; gereksinim id'leri tüm metin kaynaklarından
(md/txt/docx/xlsx/csv) taranır. Ön ayar (preset) hangi öneklerin
gereksinim sayıldığını ve hangi bağlantı alanlarının zorunlu olduğunu
belirler. Blueprint paketi üzerinde çıktı v1 ile birebir aynıdır.
"""

from __future__ import annotations

from ..ids import scheme_summary, scan_sources
from ..models import Finding
from ..presets import Preset, default_preset
from ..registry import load_registry, registry_missing_finding

CHECK_ID = "C5"
CHECK_NAME = "traceability_closure"


def coverage(ctx, preset: Preset):
    """C5 ve kayıt-taslak üreticinin ortak hesabı.

    Dönen: (tüm_id_şemaları, gereksinim_şemaları, kapsanan_id'ler,
    registry_info, hatalar).
    """
    reg, errors = load_registry(ctx, preset)
    if reg is None or reg.error:
        return {}, {}, set(), reg, errors
    covered = {e.id for e in reg.entries}
    schemes = scan_sources(ctx, exclude={reg.rel})
    required = {p: ids for p, ids in schemes.items()
                if p in preset.requirement_prefixes}
    return schemes, required, covered, reg, errors


def run(ctx) -> list[Finding]:
    findings: list[Finding] = []
    preset: Preset = ctx.preset or default_preset()

    schemes, required, covered, reg, errors = coverage(ctx, preset)
    reg_rel = reg.rel if reg else "traceability-registry.yaml"
    if reg is None or reg.error:
        findings.append(registry_missing_finding(
            reg_rel, errors or ([reg.error] if reg else [])))
        return findings

    # kapanış: sert önekler → P0 (release blocker), uyarı önekleri → P2
    for prefix in preset.requirement_prefixes:
        if prefix not in required:
            continue
        missing = sorted(required[prefix] - covered)
        if not missing:
            continue
        if prefix in preset.warning_prefixes:
            findings.append(Finding(
                CHECK_ID, CHECK_NAME, "warning",
                f"{len(missing)} {prefix} maddesi registry'de girdisiz "
                f"(uygulanabilirlik nitelemesi belgelenmeli): "
                + ", ".join(missing),
                file=reg_rel, line=2,
                evidence="coverage_rule: 'her uygun (applicable) PRD maddesi kapatılmalı'",
                remedy="Uygulanabilir PRD'ler için girdi ekle; uygulanmayanlar için gerekçe kaydet."))
        else:
            findings.append(Finding(
                CHECK_ID, CHECK_NAME, "error",
                f"İzlenebilirlik kapanışı eksik — {len(missing)} {prefix} maddesi "
                f"registry'de girdisiz: " + ", ".join(missing),
                file=reg_rel, line=2,
                evidence=("registry status: 'kalan gereksinimler release blocker'; "
                          f"tanımlı {len(required[prefix])} {prefix}, "
                          f"kapsanan {len(required[prefix] & covered)}"),
                remedy="Her eksik gereksinim için design/contract/tests/evals/evidence "
                       "bağlantılı girdi ekle."))

    # orphan: registry'de olup pakette tanımsız id
    defined_all = set().union(*required.values()) if required else set()
    orphans = sorted(covered - defined_all)
    if orphans:
        findings.append(Finding(
            CHECK_ID, CHECK_NAME, "warning",
            f"Registry'de gereksinim dokümanlarında tanımsız id: {', '.join(orphans)}",
            file=reg_rel, line=2))

    # girdi tamlığı: zorunlu bağlantı alanları dolu mu (yalnız registry'de
    # fiilen mevcut alanlar için — eksik sütun 'boş' sayılmaz)
    for e in reg.entries:
        for fieldname in preset.required_link_fields:
            if fieldname in reg.fields_present and not e.links.get(fieldname):
                findings.append(Finding(
                    CHECK_ID, CHECK_NAME, "warning",
                    f"Registry girdisi eksik bağlantı: {e.id}.{fieldname} boş",
                    file=reg_rel, line=e.row or 2))

    # id şeması raporu (yalnızca office/csv kaynaklı paketlerde bilgi)
    if ctx.has_office_sources():
        findings.append(Finding(
            CHECK_ID, CHECK_NAME, "info",
            f"Algılanan id şemaları: {scheme_summary(schemes)}",
            evidence=f"kapama denetimi önekleri: {', '.join(preset.requirement_prefixes)} "
                     f"(ön ayar: {preset.name})"))
    return findings
