# Master Documentation Plan (fixture)

**Version:** 0.1.0 · **Status:** Fixture

| ID | Document | Depends on |
|---|---|---|
| D01 | System Charter | — |
| D02 | Product Requirements | D01 |
| D03 | Functional Requirements | D01–D02 |
| D04 | Non-Functional Requirements | D01–D02 |

## Required traceability

Use stable IDs: `REQ-* → DES-* → CONTRACT-* → TEST-* → EVAL-* → EVID-*`.
The normative seed registry is `traceability-registry.yaml`. Release is blocked
until every applicable PRD/FR/NFR item is closed. CI must reject duplicate IDs
and unresolved references.
