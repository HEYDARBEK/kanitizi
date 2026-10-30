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


REQIF_ROOT = Path(__file__).parent / "reqif-package"

_REQIF = """<?xml version="1.0" encoding="UTF-8"?>
<REQ-IF xmlns="http://www.omg.org/spec/ReqIF/2010/core" xml:id="_root">
  <THE-HEADER><REQ-IF-HEADER><IDENTIFIER>_hdr</IDENTIFIER></REQ-IF-HEADER></THE-HEADER>
  <CORE-CONTENT><REQ-IF-CONTENT>
    <SPEC-OBJECT>
      <ATTRIBUTE-VALUE-STRING>
        <DEFINITION><ATTRIBUTE-DEFINITION-STRING IDENTIFIER="_ad1" LONG-NAME="ReqID"/></DEFINITION>
        <THE-VALUE>REQ-101</THE-VALUE>
      </ATTRIBUTE-VALUE-STRING>
      <ATTRIBUTE-VALUE-STRING>
        <DEFINITION><ATTRIBUTE-DEFINITION-STRING IDENTIFIER="_ad2" LONG-NAME="Text"/></DEFINITION>
        <THE-VALUE>Fren uyarı lambası 100 ms içinde yanmalı</THE-VALUE>
      </ATTRIBUTE-VALUE-STRING>
    </SPEC-OBJECT>
    <SPEC-OBJECT>
      <ATTRIBUTE-VALUE-STRING>
        <DEFINITION><ATTRIBUTE-DEFINITION-STRING IDENTIFIER="_ad1" LONG-NAME="ReqID"/></DEFINITION>
        <THE-VALUE>REQ-102</THE-VALUE>
      </ATTRIBUTE-VALUE-STRING>
      <ATTRIBUTE-VALUE-STRING>
        <DEFINITION><ATTRIBUTE-DEFINITION-STRING IDENTIFIER="_ad2" LONG-NAME="Text"/></DEFINITION>
        <THE-VALUE>Telemetri verisi 1 Hz örneklensin</THE-VALUE>
      </ATTRIBUTE-VALUE-STRING>
    </SPEC-OBJECT>
    <SPEC-OBJECT>
      <ATTRIBUTE-VALUE-STRING>
        <DEFINITION><ATTRIBUTE-DEFINITION-STRING IDENTIFIER="_ad1" LONG-NAME="ReqID"/></DEFINITION>
        <THE-VALUE>REQ-103</THE-VALUE>
      </ATTRIBUTE-VALUE-STRING>
      <ATTRIBUTE-VALUE-STRING>
        <DEFINITION><ATTRIBUTE-DEFINITION-STRING IDENTIFIER="_ad2" LONG-NAME="Text"/></DEFINITION>
        <THE-VALUE>Kendini test modu başlangıçta çalışsın</THE-VALUE>
      </ATTRIBUTE-VALUE-STRING>
    </SPEC-OBJECT>
  </REQ-IF-CONTENT></CORE-CONTENT>
</REQ-IF>
"""


def build_reqif() -> Path:
    """ReqIF senaryosu: gereksinimler DOORS/Jama dışa aktarımında.

    Bilinçli boşluk: REQ-102 ve REQ-103 registry'de girdisiz (P0).
    """
    REQIF_ROOT.mkdir(parents=True, exist_ok=True)
    (REQIF_ROOT / "requirements.reqif").write_text(_REQIF, encoding="utf-8")
    (REQIF_ROOT / "traceability-registry.yaml").write_text(
        "version: \"0.1.0\"\nstatus: demo; kalan gereksinimler release blocker.\n"
        "requirements:\n"
        "  - id: REQ-101\n    design: [DES-201]\n    contract: [C-201]\n"
        "    tests: [TC-201]\n    evals: [E-201]\n    evidence: [EV-201]\n",
        encoding="utf-8")
    (REQIF_ROOT / "README.md").write_text(
        "# ReqIF Demo Paketi — DOORS/Jama dışa aktarımı\n\n"
        "**Version:** 1.0 · **Status:** Demo\n\n"
        "Gereksinimler `requirements.reqif` içinde; registry YAML.\n",
        encoding="utf-8")
    print(f"ReqIF demo paketi üretildi: {REQIF_ROOT}")
    return REQIF_ROOT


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
    build_reqif()
