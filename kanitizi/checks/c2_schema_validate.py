"""C2 — JSON Schema geçerliliği + pozitif/negatif kontrol zarfları.

Kural kaynağı: validation-protocol.md §1 (schema validation).
schemas/ altındaki şemalar geçerli JSON Schema olmalı ve davranışsal
kontrollerle kanıtlanmalı: geçerli bir örnek KABUL edilmeli, eksik
zorunlu alan ve fazladan alan RED edilmeli.
"""

from __future__ import annotations

import json

from .._deps import MISSING_JSONSCHEMA_MSG, jsonschema
from ..models import Finding

CHECK_ID = "C2"
CHECK_NAME = "schema_validate"


def _sample_envelope(schema: dict) -> dict:
    """Şemanın required/properties bilgilerinden geçerli bir örnek üretir."""
    props = schema.get("properties", {})
    sample: dict = {}
    for key in schema.get("required", []):
        spec = props.get(key, {})
        t = spec.get("type", "string")
        if t == "object":
            sub = _sample_envelope(spec)
            sample[key] = sub or {"_": "x"}
        elif t == "integer":
            sample[key] = max(spec.get("minimum", 0), 1)
        elif t == "number":
            sample[key] = max(spec.get("minimum", 0), 0.5)
        elif t == "array":
            sample[key] = []
        else:
            sample[key] = "sample-" + key
    return sample


def run(ctx) -> list[Finding]:
    findings: list[Finding] = []
    if jsonschema is None:
        findings.append(Finding(
            CHECK_ID, CHECK_NAME, "error",
            MISSING_JSONSCHEMA_MSG,
            file="(paket değil)", line=1,
            remedy="pip install jsonschema ile kur ve koşumu tekrarla."))
        return findings
    schema_files = [f for f in ctx.glob(".json") if f.startswith("schemas/")]
    if not schema_files:
        schema_files = [f for f in ctx.glob(".json")
                        if "$schema" in ctx.read(f)[:500]]

    for rel in schema_files:
        ok, data = ctx.parse_json(rel)
        if not ok:
            findings.append(Finding(
                CHECK_ID, CHECK_NAME, "error",
                f"JSON parse hatası (şema): {rel}",
                file=rel, line=1, evidence=str(data)[:300]))
            continue
        if not isinstance(data, dict) or ("$schema" not in data and "type" not in data):
            findings.append(Finding(
                CHECK_ID, CHECK_NAME, "warning",
                f"Dosya JSON Schema görünmüyor: {rel}",
                file=rel, line=1,
                evidence="$schema veya type alanı yok"))
            continue

        try:
            cls = jsonschema.validators.validator_for(data)
            cls.check_schema(data)
            validator = cls(data)
        except jsonschema.SchemaError as exc:
            findings.append(Finding(
                CHECK_ID, CHECK_NAME, "error",
                f"Geçersiz JSON Schema: {rel}",
                file=rel, line=1, evidence=str(exc).splitlines()[0][:300],
                remedy="Şemayı taslağa (draft) uygun düzelt."))
            continue

        # pozitif kontrol: şemadan türetilen geçerli örnek KABUL edilmeli
        good = _sample_envelope(data)
        errs = sorted(validator.iter_errors(good), key=lambda e: e.message)
        if errs:
            findings.append(Finding(
                CHECK_ID, CHECK_NAME, "error",
                f"Pozitif kontrol başarısız — şema kendi zorunlu alanlarını bile kabul etmiyor: {rel}",
                file=rel, line=1,
                evidence="; ".join(e.message[:120] for e in errs[:3]),
                remedy="required/properties tanımlarını tutarlılaştır."))
            continue

        # negatif kontrol 1: zorunlu alan silinmeli → RED edilmeli
        if data.get("required"):
            bad = dict(good)
            bad.pop(data["required"][0], None)
            if not list(validator.iter_errors(bad)):
                findings.append(Finding(
                    CHECK_ID, CHECK_NAME, "error",
                    f"Negatif kontrol başarısız — zorunlu alan eksikken kabul ediliyor: {rel}",
                    file=rel, line=1,
                    evidence=f"'{data['required'][0]}' zorunlu ama doğrulanmıyor"))
        # negatif kontrol 2: additionalProperties:false ise fazladan alan RED edilmeli
        if data.get("additionalProperties") is False:
            bad2 = dict(good)
            bad2["__kanitizi_negatif_kontrol__"] = 1
            if not list(validator.iter_errors(bad2)):
                findings.append(Finding(
                    CHECK_ID, CHECK_NAME, "warning",
                    f"additionalProperties:false beyanına rağmen fazladan alan kabul ediliyor: {rel}",
                    file=rel, line=1))
    return findings
