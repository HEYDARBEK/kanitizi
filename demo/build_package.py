"""Gerçekçi müşteri demo paketi üretir: Word SRS + Excel izlenebilirlik matrisi.

Ticari senaryo: gereksinimler Word'de yaşar, matris Excel'de.
Bilinçli boşluklar: REQ-004/005/006 matriste yok (P0), REQ-003'ün test
hücresi sarkık referans (TEST-999) ve kanıt hücresi boş, README'de kırık link.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kanitizi.officegen import write_docx, write_xlsx

ROOT = Path(__file__).parent / "customer-package"

README = """# Müşteri Demo Paketi — ECÜ Alt Bileşeni

**Version:** 1.0 · **Status:** Release adayı

Gereksinim dokümanı: [SRS](SRS.docx) · İzlenebilirlik matrisi:
[matris](Traceability-Matrix.xlsx) · [eski matris](eski-matris.csv)

Denetim: `python run.py --target demo/customer-package`
"""


def build() -> Path:
    ROOT.mkdir(parents=True, exist_ok=True)
    write_docx(ROOT / "SRS.docx",
               paragraphs=[
                   "Sürüm 1.0 — Müşteri Demo Paketi (otomotiv ECÜ alt bileşeni)",
                   "Bu paket Kanıtİzi'nin ticari senaryosunu gösterir: "
                   "gereksinimler Word'de, izlenebilirlik matrisi Excel'de.",
                   "Kapanış referansları: REQ-001 → DES-101, TC-101, EV-101; "
                   "REQ-002 → DES-102, TC-102, EV-102; REQ-003 → DES-103.",
               ],
               tables=[[
                   ["ID", "Gereksinim", "Öncelik"],
                   ["REQ-001", "Fren uyarı lambası 100 ms içinde yanmalı", "ASIL B"],
                   ["REQ-002", "Telemetri verisi 1 Hz örneklensin", "QM"],
                   ["REQ-003", "Kendini test modu başlangıçta çalışsın", "ASIL B"],
                   ["REQ-004", "Uzun süreli hata kaydı flash'a yazılsın", "QM"],
                   ["REQ-005", "Ayar parametreleri servis aracıyla okunabilsin", "QM"],
                   ["REQ-006", "Besleme gerilimi 6-18 V aralığında çalışsın", "QM"],
               ]])
    write_xlsx(ROOT / "Traceability-Matrix.xlsx", "Traceability", [
        ["Requirement ID", "Design Ref", "Test Case", "Evidence", "Status"],
        ["REQ-001", "DES-101", "TC-101", "EV-101", "Kapalı"],
        ["REQ-002", "DES-102", "TC-102", "EV-102", "Kapalı"],
        ["REQ-003", "DES-103", "TEST-999", "", "Açık"],
    ])
    (ROOT / "README.md").write_text(README, encoding="utf-8")
    print(f"Demo paketi üretildi: {ROOT}")
    return ROOT


if __name__ == "__main__":
    build()
