"""Ground-truth değerlendirme altyapısı — precision / recall / F1.

Bir koşumun bulgu setini bilinen-doğru (ground truth) kusur listesiyle
eşleştirir:

  - doğru pozitif (TP): check_id eşleşen ve iletisinde beklenen alt diziyi
    içeren bulgu — araç kusuru doğru yakaladı
  - yanlış pozitif (FP): hiçbir beklentiyle eşleşmeyen bulgu — araç
    gereksiz/yanlış bulgu üretti
  - yanlış negatif (FN): hiçbir bulguyla eşleşmeyen beklenti — araç
    kusuru kaçırdı

Beklenti kaydı: {"check_id": "C5", "contains": "REQ-004", "why": "..."} —
'why' isteğe bağlı insan notudur. Eşleştirme açgözlü (bulgu sırasıyla);
aynı (check_id, contains) ikilisi bir GT dosyasında bir kez kullanılmalı.

Boş beklenti + boş bulgu kümesi mükemmel sayılır (temiz paket durumu).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable


@dataclass
class EvalResult:
    package: str = ""
    ground_truth: str = ""
    tp: int = 0
    fp: int = 0
    fn: int = 0
    precision: float = 1.0
    recall: float = 1.0
    f1: float = 1.0
    missed: list[str] = field(default_factory=list)     # FN (kaçırılan)
    spurious: list[str] = field(default_factory=list)   # FP (fazladan)

    @property
    def perfect(self) -> bool:
        return self.fn == 0 and self.fp == 0

    def to_dict(self) -> dict:
        return {
            "package": self.package, "ground_truth": self.ground_truth,
            "tp": self.tp, "fp": self.fp, "fn": self.fn,
            "precision": round(self.precision, 4),
            "recall": round(self.recall, 4),
            "f1": round(self.f1, 4),
            "missed": self.missed, "spurious": self.spurious,
        }


def evaluate_findings(findings: Iterable, expected: list[dict],
                      package: str = "", ground_truth: str = "",
                      defects_only: bool = False) -> EvalResult:
    """Bulgu listesini (Finding veya to_dict() sözlüğü) beklentilerle eşleştirir.

    defects_only=True: severity=='info' bulgular eşleştirmeye girmez —
    bilgi amaçlı çıktılar (ör. id şeması özeti) kusur değildir; doğruluk
    ölçümü yalnız hata/uyarı bulguları üzerinden yapılır.
    """
    findings = list(findings)

    def _sev(f) -> str:
        return (f.severity if hasattr(f, "severity")
                else str(f.get("severity", "")))

    if defects_only:
        findings = [f for f in findings if _sev(f) != "info"]
    res = EvalResult(package=package, ground_truth=ground_truth)

    def _msg(f) -> str:
        return f.message if hasattr(f, "message") else str(f.get("message", ""))

    def _cid(f) -> str:
        return f.check_id if hasattr(f, "check_id") else str(f.get("check_id", ""))

    used_expected: set[int] = set()       # doyurulan beklentiler
    matched_findings: set[int] = set()    # en az bir beklentiyi doyuran bulgular
    for j, exp in enumerate(expected):
        for i, f in enumerate(findings):
            if _cid(f) == exp.get("check_id") and \
                    str(exp.get("contains", "")) in _msg(f):
                # bir bulgu BİRDEN ÇOK beklentiyi doyurabilir (C5 eksik
                # kapanışı gibi gruplu bulgular); bir beklenti tek bulguyla
                # doyurulur.
                matched_findings.add(i)
                used_expected.add(j)
                break

    res.tp = len(matched_findings)
    res.fp = len(findings) - res.tp
    res.fn = len(expected) - len(used_expected)
    res.spurious = [_msg(findings[i])[:160]
                    for i in range(len(findings)) if i not in matched_findings]
    res.missed = [f"{e.get('check_id')}: {e.get('contains')}"
                  for j, e in enumerate(expected) if j not in used_expected]
    denom_p = res.tp + res.fp
    denom_r = res.tp + res.fn
    res.precision = res.tp / denom_p if denom_p else 1.0
    res.recall = res.tp / denom_r if denom_r else 1.0
    if res.precision + res.recall > 0:
        res.f1 = (2 * res.precision * res.recall) / \
                 (res.precision + res.recall)
    else:
        res.f1 = 0.0
    return res
