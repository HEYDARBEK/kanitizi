"""Hedef paket keşfi ve okuma/parse adaptörleri.

Çekirdek check'ler dosya biçiminden bağımsız çalışır; biçim bilgisi
yalnızca bu modülde yaşar (D01 §5.11: kararlı soyutlama ↔ adaptör ayrımı).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from . import office
from ._deps import MISSING_YAML_MSG, yaml
from .presets import Preset

TEXT_SUFFIXES = (".md", ".txt", ".docx", ".xlsx", ".csv", ".reqif")


class TargetContext:
    """Denetlenen paketin salt-okunur görünümü."""

    def __init__(self, root: str | Path, preset: Preset | None = None):
        self.root = Path(root).resolve()
        if not self.root.is_dir():
            raise NotADirectoryError(f"Hedef klasör yok: {self.root}")
        self.preset = preset
        self._files = sorted(
            p.relative_to(self.root).as_posix()
            for p in self.root.rglob("*")
            if p.is_file()
        )
        self._text_cache: dict[str, str] = {}
        self._yaml_cache: dict[str, tuple[bool, object]] = {}
        self._json_cache: dict[str, tuple[bool, object]] = {}
        self._lines_cache: dict[str, list[str]] = {}
        self._text_errors: dict[str, str] = {}

    # --- keşif -------------------------------------------------------
    @property
    def files(self) -> list[str]:
        return list(self._files)

    def glob(self, suffix: str) -> list[str]:
        return [f for f in self._files if f.endswith(suffix)]

    def exists(self, rel: str) -> bool:
        return (self.root / rel).is_file()

    def find_by_prefix(self, prefix: str, suffix: str = ".md") -> list[str]:
        """'D03' gibi önek için 'D03-functional-requirements.md' bulur."""
        out = []
        for f in self._files:
            name = Path(f).name
            if name.startswith(prefix + "-") and name.endswith(suffix):
                out.append(f)
        return out

    def text_sources(self) -> list[str]:
        """İzlenebilirlik taramasına giren metin kaynakları."""
        return [f for f in self._files if f.lower().endswith(TEXT_SUFFIXES)]

    def has_office_sources(self) -> bool:
        return any(f.lower().endswith((".docx", ".xlsx", ".csv"))
                   for f in self._files)

    # --- okuma -------------------------------------------------------
    def read(self, rel: str) -> str:
        if rel not in self._text_cache:
            try:
                raw = (self.root / rel).read_bytes()
            except OSError as exc:
                # Kilitli/erişilemez dosya: sessiz boş metin yerine kayıt altına al
                self._text_errors[rel] = f"okunamadı: {type(exc).__name__}"
                self._text_cache[rel] = ""
            else:
                self._text_cache[rel] = raw.decode("utf-8", errors="replace")
        return self._text_cache[rel]

    def read_lines(self, rel: str) -> list[str]:
        return self.read(rel).splitlines()

    def text_lines(self, rel: str) -> list[str]:
        """Biçimden bağımsız metin satırları (md/txt ham, office adaptörlü)."""
        if rel not in self._lines_cache:
            low = rel.lower()
            if low.endswith((".md", ".txt")):
                self._lines_cache[rel] = self.read_lines(rel)
            elif low.endswith((".docx", ".xlsx", ".csv", ".reqif")):
                try:
                    self._lines_cache[rel] = office.text_lines_for(self.root / rel)
                except office.OfficeParseError as exc:
                    self._text_errors[rel] = str(exc)
                    self._lines_cache[rel] = []
            else:
                self._lines_cache[rel] = []
        return self._lines_cache[rel]

    def text_error(self, rel: str) -> Optional[str]:
        self.text_lines(rel)  # hatayı tetikle/kache'le
        return self._text_errors.get(rel)

    def all_text_errors(self) -> dict[str, str]:
        """Tüm kaynaklardaki okuma/ayrıştırma hataları (rel → mesaj).

        Tüm metin kaynaklarını tetikler; C1 bunları bulguya çevirir ki
        kilitli veya bozuk dosya sessiz kalmasın.
        """
        for rel in self._files:
            if rel.lower().endswith(TEXT_SUFFIXES):
                self.text_lines(rel)
        return dict(self._text_errors)

    # --- parse (hatayı istisna olarak değil sonuç olarak döndürür) ---
    def parse_yaml(self, rel: str) -> tuple[bool, object]:
        """(ok, veri|hatamesajı). Hata Check'in bulgusuna dönüşür."""
        if rel not in self._yaml_cache:
            if yaml is None:
                self._yaml_cache[rel] = (False, MISSING_YAML_MSG)
            else:
                try:
                    self._yaml_cache[rel] = (True, yaml.safe_load(self.read(rel)))
                except yaml.YAMLError as exc:
                    self._yaml_cache[rel] = (False, str(exc))
        return self._yaml_cache[rel]

    def parse_json(self, rel: str) -> tuple[bool, object]:
        if rel not in self._json_cache:
            try:
                self._json_cache[rel] = (True, json.loads(self.read(rel)))
            except json.JSONDecodeError as exc:
                self._json_cache[rel] = (False, str(exc))
        return self._json_cache[rel]

    def find_first(self, candidates: list[str]) -> Optional[str]:
        for c in candidates:
            matches = [f for f in self._files if Path(f).name == c]
            if matches:
                return matches[0]
        return None
