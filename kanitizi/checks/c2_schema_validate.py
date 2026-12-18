"""C2 — JSON Schema geçerliliği + pozitif/negatif kontrol zarfları.

Kural kaynağı: validation-protocol.md §1 (schema validation).
schemas/ altındaki şemalar geçerli JSON Schema olmalı ve davranışsal
kontrollerle kanıtlanmalı: geçerli bir örnek KABUL edilmeli, eksik
zorunlu alan ve fazladan alan RED edilmeli.
"""

from __future__ import annotations

import json
import re

from .._deps import MISSING_JSONSCHEMA_MSG, jsonschema
from ..models import Finding

CHECK_ID = "C2"
CHECK_NAME = "schema_validate"


def _sample_string(key: str, spec: dict) -> str:
    """String alanları için pattern ve minLength kısıtlarına uyan örnek üretir."""
    pattern = spec.get("pattern", "")
    min_len = int(spec.get("minLength", 0) or 0)
    if pattern:
        hex_match = re.fullmatch(r"\^?\[a-f0-9\]\{(\d+)\}\$?", pattern, re.IGNORECASE)
        if hex_match:
            return "a" * int(hex_match.group(1))
        prefix_match = re.match(r"^\^([A-Za-z0-9._:-]+)\[", pattern)
        if prefix_match:
            val = prefix_match.group(1) + "001"
            return val.ljust(min_len, "a") if len(val) < min_len else val
    val = "sample-" + key
    if len(val) < min_len:
        val = val + ("-" + "a" * (min_len - len(val)))[: min_len - len(val)]
    return val


def _sample_value(key: str, spec: dict):
    """Tek bir özellik tanımından şemaya uygun örnek değer üretir."""
    if "const" in spec:
        return spec["const"]
    if spec.get("enum"):
        return spec["enum"][0]
    if "default" in spec:
        return spec["default"]

    t = spec.get("type", "string")
    if isinstance(t, list):
        t = next((x for x in t if x != "null"), "string")

    if t == "object":
        sub = _sample_envelope(spec)
        return sub or {"_": "x"}
    if t == "boolean":
        return False
    if t == "integer":
        lo = spec.get("minimum", 0)
        hi = spec.get("maximum")
        val = max(int(lo), 1) if (hi is None or hi >= 1) else int(lo)
        return min(val, int(hi)) if hi is not None else val
    if t == "number":
        lo = float(spec.get("minimum", 0))
        hi = spec.get("maximum")
        val = max(lo, 0.5) if (hi is None or float(hi) >= 0.5) else lo
        return min(val, float(hi)) if hi is not None else val
    if t == "array":
        min_items = int(spec.get("minItems", 0) or 0)
        item_spec = spec.get("items") if isinstance(spec.get("items"), dict) else {"type": "string"}
        return [_sample_value(f"{key}_{i}", item_spec) for i in range(min_items)]
    return _sample_string(key, spec)


def _sample_envelope(schema: dict) -> dict:
    """Şemanın required/properties bilgilerinden geçerli bir örnek üretir."""
    props = schema.get("properties", {})
    sample: dict = {}
    for key in schema.get("required", []):
        spec = props.get(key, {})
        sample[key] = _sample_value(key, spec)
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
