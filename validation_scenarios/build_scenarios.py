from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parent
sys.path.insert(0, str(PROJECT))
from kanitizi.officegen import write_docx, write_xlsx, write_csv


def reqif(path):
    path.write_text('''<?xml version="1.0" encoding="UTF-8"?>
<REQ-IF xmlns="http://www.omg.org/spec/ReqIF/2010/core" xml:id="root"><CORE-CONTENT><REQ-IF-CONTENT>
<SPEC-OBJECT><ATTRIBUTE-VALUE-STRING><DEFINITION><ATTRIBUTE-DEFINITION-STRING LONG-NAME="ReqID"/></DEFINITION><THE-VALUE>REQ-101</THE-VALUE></ATTRIBUTE-VALUE-STRING></SPEC-OBJECT>
<SPEC-OBJECT><ATTRIBUTE-VALUE-STRING><DEFINITION><ATTRIBUTE-DEFINITION-STRING LONG-NAME="ReqID"/></DEFINITION><THE-VALUE>REQ-102</THE-VALUE></ATTRIBUTE-VALUE-STRING></SPEC-OBJECT>
</REQ-IF-CONTENT></CORE-CONTENT></REQ-IF>''', encoding='utf-8')


def registry(path, rows):
    text = 'version: "1.0"\nstatus: validation baseline\nrequirements:\n'
    for rid, design, test, evidence in rows:
        text += f'  - id: {rid}\n    design: [{design}]\n    contract: [C-{rid[-3:]}]\n    tests: [{test}]\n    evals: [E-{rid[-3:]}]\n    evidence: [{evidence}]\n'
    path.write_text(text, encoding='utf-8')


def make_clean(path, mixed=False):
    path.mkdir(parents=True, exist_ok=True)
    write_docx(path / 'SRS.docx', [
        'Version: 1.0 | Status: Baseline',
        'Smart temperature monitor engineering requirements.',
    ], [[['ID', 'Requirement', 'Priority'],
         ['REQ-101', 'Measure temperature every second.', 'High'],
         ['REQ-102', 'Raise an alarm above the critical threshold.', 'High']]])
    write_xlsx(path / 'Traceability.xlsx', 'Traceability', [
        ['Requirement ID', 'Design Ref', 'Test Case', 'Evidence', 'Status'],
        ['REQ-101', 'DES-101', 'TC-101', 'EV-101', 'Closed'],
        ['REQ-102', 'DES-102', 'TC-102', 'EV-102', 'Closed'],
    ])
    write_csv(path / 'test-records.csv', [
        ['ID', 'Requirement', 'Test', 'Evidence', 'Status'],
        ['REQ-101', 'REQ-101', 'TC-101', 'EV-101', 'Closed'],
        ['REQ-102', 'REQ-102', 'TC-102', 'EV-102', 'Closed'],
    ])
    reqif(path / 'requirements.reqif')
    (path / 'README.md').write_text('''# Temperature Monitor Validation\n\n**Version:** 1.0 · **Status:** Baseline\n\n[Requirements](SRS.docx) · [Matrix](Traceability.xlsx) · [Test records](test-records.csv)\n''', encoding='utf-8')
    registry(path / 'traceability-registry.yaml', [
        ('REQ-101', 'DES-101', 'TC-101', 'EV-101'),
        ('REQ-102', 'DES-102', 'TC-102', 'EV-102'),
    ])
    if not mixed:
        # Keep the clean baseline deterministic and text-only; mixed formats
        # are exercised by scenario 3.
        for name in ('SRS.docx', 'Traceability.xlsx', 'test-records.csv', 'requirements.reqif'):
            (path / name).unlink()
        (path / 'design.md').write_text('# Design\n\n**Version:** 1.0 · **Status:** Baseline\n\nDES-101, DES-102 and contracts C-101, C-102 are defined here.\n', encoding='utf-8')
        (path / 'tests.md').write_text('# Tests\n\n**Version:** 1.0 · **Status:** Baseline\n\nTC-101 and TC-102 verify REQ-101 and REQ-102.\n', encoding='utf-8')
        (path / 'evidence.md').write_text('# Evidence\n\n**Version:** 1.0 · **Status:** Baseline\n\nEV-101 and EV-102 are archived test records.\n', encoding='utf-8')
        (path / 'README.md').write_text('# Temperature Monitor Validation\n\n**Version:** 1.0 · **Status:** Baseline\n\n[Design](design.md) · [Tests](tests.md) · [Evidence](evidence.md)\n', encoding='utf-8')


def make_defective(path):
    make_clean(path)
    reg = path / 'traceability-registry.yaml'
    registry(reg, [('REQ-101', 'DES-101', 'TEST-999', '')])
    (path / 'README.md').write_text('''# Defective Temperature Monitor\n\n**Version:** 1.0\n\n[Requirements](missing/SRS.docx) · [Matrix](Traceability.xlsx)\n''', encoding='utf-8')
    # Replace the DOCX with one that deliberately omits Status metadata.
    write_docx(path / 'SRS.docx', ['Version: 1.0', 'Defective SRS'], [[['ID', 'Requirement'], ['REQ-101', 'Measure temperature.'], ['REQ-102', 'Raise an alarm.']]])
    write_xlsx(path / 'Traceability.xlsx', 'Traceability', [
        ['Requirement ID', 'Design Ref', 'Test Case', 'Evidence'],
        ['REQ-101', 'DES-101', 'TC-101', ''],
    ])


def main():
    clean = ROOT / '01_clean_complete'
    bad = ROOT / '02_controlled_defective'
    mixed = ROOT / '03_mixed_format'
    for p in (clean, bad, mixed):
        if p.exists(): shutil.rmtree(p)
    make_clean(clean)
    make_defective(bad)
    make_clean(mixed, mixed=True)
    (ROOT / 'ground_truth.md').write_text('''# Kanıtİzi validation ground truth\n\n## 01_clean_complete\nExpected: OK, zero findings, all seven checks run, read-only verification true.\n\n## 02_controlled_defective\nIntentional defects and expected findings:\n- REQ-102 absent from registry: C5 P0.\n- Registry REQ-101 evidence empty: C5 warning (P2 after triage).\n- Registry TEST-999 has no definition in package documents: C6 warning (P2).\n- README local link to missing/SRS.docx: C4 error (P2).\n- README and SRS.docx omit Status metadata: C7 warnings (P3).\nExpected verdict: HOLD due to C5 P0.\n\n## 03_mixed_format\nExpected: parser processes DOCX, XLSX, CSV, and ReqIF in one package. The current architecture emits one informational C5 ID-schema finding (P3) for office packages.\n''', encoding='utf-8')


if __name__ == '__main__':
    main()
