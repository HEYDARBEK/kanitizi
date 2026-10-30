"""Kayıt taslağı üretici — v2 (T1 disiplini).

Eksik gereksinimler için önerilen registry girdilerini üretir.
KRİTİK KURAL (D19): taslak YALNIZCA koşum çıktı klasörüne yazılır;
hedef pakete asla dokunulmaz. Taslağın registry'ye uygulanması kayıtlı
bir insan onayı (T1) gerektirir ve araç tarafından yapılmaz.
"""

from __future__ import annotations

from typing import Optional

from .checks.c5_traceability import coverage
from .presets import Preset, default_preset

_HEADER = """# ============================================================
# KANITİZİ KAYIT TASLAĞI — İNSAN ONAYI GEREKLİ (T1, D19)
# ============================================================
# Bu dosya Kanıtİzi tarafından üretilmiştir ve HEDEF PAKETE
# UYGULANMAMIŞTIR; yalnızca koşum çıktı klasöründe yer alır.
#
# Kaynak registry : {registry}
# Eksik gereksinim: {total} adet ({by_prefix})
# Üretim koşumu   : {run_id}
#
# Uygulama prosedürü (insan onayı):
#   1. Taslağı gözden geçir; her id için design/contract/tests/evals/
#      evidence bağlantılarını doldur (boş köşeli parantezler).
#   2. Onay verildiğinde girdileri registry dosyasına elle aktar
#      (kopyala-yapıştır veya satır ekleme).
#   3. Yeniden denetim koş ve kapanışın P0'tan düştüğünü doğrula.
# Bu aracın kendisi hiçbir koşulda hedef pakete yazmaz.
# ============================================================

version: "draft"
source_registry: "{registry}"
requirements:
"""


def build_draft(ctx, preset: Preset | None = None,
                run_id: str = "") -> Optional[tuple[str, dict]]:
    """(yaml_metni, özet_bilgi) ya da eksik yoksa None.

    Özet bilgi: missing_total, by_prefix (önek → adet), registry, approval.
    """
    preset = preset or ctx.preset or default_preset()
    _, required, covered, reg, errors = coverage(ctx, preset)
    if errors or reg is None or reg.error:
        return None  # registry yoksa/bozuksa taslak üretilemez (C5 raporlar)

    missing = {p: sorted(ids - covered)
               for p, ids in required.items() if ids - covered}
    if not missing:
        return None

    by_prefix = {p: len(v) for p, v in sorted(missing.items())}
    total = sum(by_prefix.values())
    reg_rel = reg.rel if reg else "?"

    lines = [_HEADER.format(registry=reg_rel, total=total,
                            by_prefix=", ".join(f"{p}: {n}"
                                                for p, n in by_prefix.items()),
                            run_id=run_id or "(bilinmiyor)")]
    for prefix in sorted(missing):
        for rid in missing[prefix]:
            lines += [
                f"  - id: {rid}",
                "    design: []",
                "    contract: []",
                "    tests: []",
                "    evals: []",
                "    evidence: []",
                "",
            ]
    info = {
        "missing_total": total,
        "by_prefix": by_prefix,
        "registry": reg_rel,
        "approval": ("T1 — insan onayı gerektirir; taslak hedef pakete "
                     "uygulanmamıştır (D19)"),
    }
    return "\n".join(lines), info
