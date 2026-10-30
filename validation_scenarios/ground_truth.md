# Kanıtİzi validation ground truth

## 01_clean_complete
Expected: OK, zero findings, all seven checks run, read-only verification true.

## 02_controlled_defective
Intentional defects and expected findings:
- REQ-102 absent from registry: C5 P0.
- Registry REQ-101 evidence empty: C5 warning (P2 after triage).
- Registry TEST-999 has no definition in package documents: C6 warning (P2).
- README local link to missing/SRS.docx: C4 error (P2).
- README and SRS.docx omit Status metadata: C7 warnings (P3).
Expected verdict: HOLD due to C5 P0.

## 03_mixed_format
Expected: parser processes DOCX, XLSX, CSV, and ReqIF in one package. The current architecture emits one informational C5 ID-schema finding (P3) for office packages.
