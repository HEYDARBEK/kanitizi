"""Harici bağımlılıklar — eksikse net hata, asla çökme yok.

Kanıtİzi çekirdeği stdlib + iki hafif paketle çalışır:
  - PyYAML      (yaml): registry/ön ayar/manifest YAML ayrıştırma
  - jsonschema  (C2):   şema doğrulama
Paket eksikse ilgili modül None kalır ve kullanım noktasında
kurulum talimatı içeren bulgu/hata üretilir — araç sessizce yanlış
sonuç vermez, çökmez.
"""

from __future__ import annotations

try:
    import yaml
    YAML_ERROR: str | None = None
except ImportError as exc:  # pragma: no cover - ortam bağımlı
    yaml = None  # type: ignore[assignment]
    YAML_ERROR = f"PyYAML kurulu değil (pip install pyyaml): {exc}"

try:
    import jsonschema
    JSONSCHEMA_ERROR: str | None = None
except ImportError as exc:  # pragma: no cover - ortam bağımlı
    jsonschema = None  # type: ignore[assignment]
    JSONSCHEMA_ERROR = f"jsonschema kurulu değil (pip install jsonschema): {exc}"

MISSING_YAML_MSG = ("PyYAML kurulu değil — YAML tabanlı kayıt/ön ayar "
                    "denetlenemiyor (kurulum: pip install pyyaml)")
MISSING_JSONSCHEMA_MSG = ("jsonschema kurulu değil — şema doğrulama "
                          "atlandı (kurulum: pip install jsonschema)")
