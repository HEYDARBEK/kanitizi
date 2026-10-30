"""Denetim ön ayarları — standartlara göre kural kümesi.

Yükleyici sırası: mutlak yol → paket içi presets/<ad>.yaml → 'generic'.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from ._deps import MISSING_YAML_MSG, yaml

PRESETS_DIR = Path(__file__).parent / "presets"


@dataclass
class Preset:
    name: str
    description: str = ""
    requirement_prefixes: list[str] = field(default_factory=list)
    warning_prefixes: list[str] = field(default_factory=list)
    required_link_fields: list[str] = field(default_factory=list)

    def hard_prefixes(self) -> list[str]:
        return [p for p in self.requirement_prefixes
                if p not in self.warning_prefixes]


def default_preset() -> Preset:
    return Preset(
        name="generic",
        description="Genel amaçlı izlenebilirlik denetimi (varsayılan)",
        requirement_prefixes=["PRD", "FR", "NFR", "REQ", "UR", "SYS", "SRS"],
        warning_prefixes=["PRD"],
        required_link_fields=["design", "contract", "tests", "evals", "evidence"],
    )


def load_preset(name_or_path: str | None) -> Preset:
    if not name_or_path or name_or_path == "generic":
        return default_preset()
    p = Path(name_or_path)
    if not p.is_file():
        p = PRESETS_DIR / f"{name_or_path}.yaml"
    if not p.is_file():
        raise FileNotFoundError(
            f"Ön ayar bulunamadı: {name_or_path} "
            f"(arandı: {p}; hazır olanlar: {available()})")
    if yaml is None:
        raise ValueError(MISSING_YAML_MSG)
    data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    base = default_preset()
    return Preset(
        name=str(data.get("name", p.stem)),
        description=str(data.get("description", "")),
        requirement_prefixes=[str(x).upper() for x in
                              data.get("requirement_prefixes", base.requirement_prefixes)],
        warning_prefixes=[str(x).upper() for x in
                          data.get("warning_prefixes", base.warning_prefixes)],
        required_link_fields=[str(x).lower() for x in
                              data.get("required_link_fields", base.required_link_fields)],
    )


def available() -> list[str]:
    names = ["generic"]
    if PRESETS_DIR.is_dir():
        names += sorted(p.stem for p in PRESETS_DIR.glob("*.yaml"))
    return names
