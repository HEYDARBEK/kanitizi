"""C2 şema doğrulayıcı uç durum testleri (const, enum, boolean, minItems, pattern)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from kanitizi import cli


def test_c2_handles_const_enum_boolean_minitems_and_sha256_pattern(tmp_path: Path):
    pkg = tmp_path / "pkg"
    schemas_dir = pkg / "schemas"
    schemas_dir.mkdir(parents=True)
    schema = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "urn:test:strict-record:1.0.0",
        "type": "object",
        "additionalProperties": False,
        "required": [
            "version",
            "risk_tier",
            "revoked",
            "approval_id",
            "digest",
            "timestamp",
            "items",
        ],
        "properties": {
            "version": {"type": "string", "const": "1.0.0"},
            "risk_tier": {"type": "string", "enum": ["T0", "T1", "T2", "T3"]},
            "revoked": {"type": "boolean"},
            "approval_id": {"type": "string", "pattern": "^APR-[A-Za-z0-9._-]{1,64}$"},
            "digest": {"type": "string", "pattern": "^[a-f0-9]{64}$"},
            "timestamp": {"type": "string", "minLength": 16},
            "items": {
                "type": "array",
                "minItems": 1,
                "items": {
                    "type": "object",
                    "required": ["path", "bytes"],
                    "additionalProperties": False,
                    "properties": {
                        "path": {"type": "string", "minLength": 1},
                        "bytes": {"type": "integer", "minimum": 0},
                    },
                },
            },
        },
    }
    (schemas_dir / "strict-record.schema.json").write_text(
        json.dumps(schema, indent=2), encoding="utf-8"
    )

    out_dir = tmp_path / "out"
    res = cli.run_audit(str(pkg), out=str(out_dir), checks=["C2"], no_llm=True, quiet=True)
    assert res["findings"] == [], f"Beklenmeyen C2 bulguları: {res['findings']}"
