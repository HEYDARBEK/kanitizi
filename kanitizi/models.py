"""Veri sözleşmeleri: Finding, CheckResult, RunManifest.

D18 iddia seviyeleri: check çıktıları 'Verified' (deterministik + tekrarlanabilir),
ajan yorumları 'Observed'. Daha güçlü iddia bu araçta üretilmez.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from typing import Optional, List

SEVERITIES = ("error", "warning", "info")
CLAIM_VERIFIED = "Verified"
CLAIM_OBSERVED = "Observed"


@dataclass
class Finding:
    check_id: str
    check_name: str
    severity: str
    message: str
    file: Optional[str] = None
    line: Optional[int] = None
    evidence: str = ""
    remedy: str = ""
    finding_id: str = ""  # koşum sırasında atanır
    priority: str = "P3"  # triaj sırasında atanır (deterministik kural)
    claim_level: str = CLAIM_VERIFIED

    def __post_init__(self):
        # Hassas değerler bulguya girmeden maskelenir (deterministik →
        # A2 tekrarlanabilirlik korunur; bkz. kanitizi/redact.py)
        from .redact import redact
        self.message = redact(self.message)
        self.evidence = redact(self.evidence)

    def to_dict(self) -> dict:
        return asdict(self)

    @staticmethod
    def sort_key(f: "Finding"):
        order = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}
        return (order.get(f.priority, 9), f.check_id, f.file or "",
                f.line or 0, f.message)


@dataclass
class CheckResult:
    check_id: str
    check_name: str
    status: str  # pass | warn | fail | error | skipped
    findings: List[Finding] = field(default_factory=list)
    duration_s: float = 0.0
    error: str = ""

    def to_dict(self) -> dict:
        return {
            "check_id": self.check_id,
            "check_name": self.check_name,
            "status": self.status,
            "duration_s": round(self.duration_s, 4),
            "finding_count": len(self.findings),
            "error": self.error,
        }


@dataclass
class RunManifest:
    run_id: str
    tool: str
    tool_version: str
    started_at: str
    finished_at: str
    target_path: str
    target_file_count: int
    target_digest_before: str
    target_digest_after: str
    target_readonly_verified: bool
    checks: List[dict]
    findings_total: int
    findings_by_priority: dict
    verdict: str  # HOLD | INCOMPLETE | OK (v4.4)
    agent_mode: str  # llm | fallback | disabled
    llm: Optional[dict]
    duration_s: float
    known_limitations: List[str]
    claim_levels_note: str
    preset: str = "generic"  # denetim ön ayarı (D18: politika tanımlayıcısı)
    target_label: Optional[str] = None  # görüntü adı (SaaS: sunucu yolunu gizler)
    registry_draft: Optional[dict] = None   # v2: taslak üretildiyse özeti
    comparison: Optional[dict] = None       # v2: önceki koşumla fark
    brand: str = ""                         # v3: white-label etiketi
    # v4.4 — değerlendirilebilirlik gerekçeleri: verdict INCOMPLETE ise
    # boş olmayan liste; OK'da boş; HOLD'da kayıtlı kalabilir.
    incomplete_reasons: List[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)

    def write(self, path) -> None:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(self.to_dict(), fh, ensure_ascii=False, indent=2)
