"""Kontrol kayıt defteri ve çökme-izoleli koşucu.

Her check bağımsız koşar; biri çökerse koşum devam eder ve
manifest'e 'error' olarak düşer (A6 kabul kriteri).
"""

from __future__ import annotations

import time
import traceback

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
    results: list[CheckResult] = []
    ids = selected or list(ALL_CHECKS)
    for cid in ids:
        mod = ALL_CHECKS[cid]
        t0 = time.perf_counter()
        try:
            findings = [f for f in mod.run(ctx) if isinstance(f, Finding)]
            status = "fail" if any(f.severity == "error" for f in findings) else "pass"
            results.append(CheckResult(cid, mod.CHECK_NAME, status, findings,
                                       duration_s=time.perf_counter() - t0))
        except Exception as exc:  # çökme izolasyonu (A6)
            results.append(CheckResult(
                cid, mod.CHECK_NAME, "error", [],
                duration_s=time.perf_counter() - t0,
                error=f"{type(exc).__name__}: {exc}"))
    return results
