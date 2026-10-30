"""Kontrol kayıt defteri ve çökme-izoleli koşucu.

Her check bağımsız koşar; biri çökerse koşum devam eder ve
manifest'e 'error' olarak düşer (A6 kabul kriteri).

Durum semantiği (raporlarda açıklanır):
  pass    — bulgu yok
  warn    — yalnız uyarı/bilgi bulgusu var (hata yok)
  fail    — en az bir 'error' bulgusu var
  error   — check çöktü; koşum sürdü, bulgu üretilemedi
  skipped — bu koşumda seçilmedi (--checks)
"""

from __future__ import annotations

import time

from ..models import CheckResult, Finding

from . import (c1_yaml_parse, c2_schema_validate, c3_xref_docs,
               c4_link_check, c5_traceability, c6_id_uniqueness,
               c7_header_meta)

ALL_CHECKS = {
    "C1": c1_yaml_parse,
    "C2": c2_schema_validate,
    "C3": c3_xref_docs,
    "C4": c4_link_check,
    "C5": c5_traceability,
    "C6": c6_id_uniqueness,
    "C7": c7_header_meta,
}


def run_checks(ctx, selected: list[str] | None = None) -> list[CheckResult]:
    """Seçili check'leri koşar; seçilmeyenleri 'skipped' olarak listeler.

    Sonuçlar daima ALL_CHECKS sırasındadır — seçimden bağımsız tutarlı
    rapor gösterimi için. Seçimde bilinmeyen check adı varsa buraya
    gelmeden run_audit ValueError fırlatır.
    """
    results: list[CheckResult] = []
    chosen = set(selected) if selected else set(ALL_CHECKS)
    for cid, mod in ALL_CHECKS.items():
        if cid not in chosen:
            results.append(CheckResult(cid, mod.CHECK_NAME, "skipped", []))
            continue
        t0 = time.perf_counter()
        try:
            findings = [f for f in mod.run(ctx) if isinstance(f, Finding)]
            has_error = any(f.severity == "error" for f in findings)
            status = "fail" if has_error else ("warn" if findings else "pass")
            results.append(CheckResult(cid, mod.CHECK_NAME, status, findings,
                                       duration_s=time.perf_counter() - t0))
        except Exception as exc:  # çökme izolasyonu (A6)
            results.append(CheckResult(
                cid, mod.CHECK_NAME, "error", [],
                duration_s=time.perf_counter() - t0,
                error=f"{type(exc).__name__}: {exc}"))
    return results
