"""C4 — Markdown link bütünlüğü.

Kural kaynağı: validation-protocol.md §1 (link checks).
Yerel (göreli) dosya hedefleri paket içinde çözümlenmelidir.
http/https/mailto ve aynı-sayfa çapaları (\\#...) kapsam dışıdır.
"""

from __future__ import annotations

import os
import re

from ..models import Finding

CHECK_ID = "C4"
CHECK_NAME = "link_check"

_INLINE = re.compile(r"\[([^\]]*)\]\(\s*<?([^)>\s]+)>?[^)]*\)")
_REFDEF = re.compile(r"^\s{0,3}\[([^\]]+)\]:\s*(\S+)", re.MULTILINE)
_EXTERNAL = ("http://", "https://", "mailto:", "ftp://")


def _check_target(target: str) -> bool:
    if target.startswith(_EXTERNAL):
        return True
    if target.startswith("#"):
        return True  # aynı sayfa çapası: v1 kapsamı dışı
    return os.path.exists(target)


def run(ctx) -> list[Finding]:
    findings: list[Finding] = []
    for rel in ctx.glob(".md"):
        lines = ctx.read_lines(rel)
        base_dir = os.path.dirname(os.path.join(str(ctx.root), rel))
        in_fence = False
        for lineno, line in enumerate(lines, start=1):
            # kod bloğu içeriği ve satır içi kod gerçek link değildir
            stripped = line.lstrip()
            if stripped.startswith("```") or stripped.startswith("~~~"):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            clean = re.sub(r"`[^`]*`", "", line)
            matches = list(_INLINE.finditer(clean)) + \
                      [m for m in _REFDEF.finditer(clean)]
            for m in matches:
                target = m.group(2)
                clean_target = target.split("#")[0].strip()
                if not clean_target or clean_target.startswith(_EXTERNAL):
                    continue
                resolved = os.path.normpath(
                    os.path.join(base_dir, clean_target))
                # Güvenlik (path traversal koruması): hedef mutlaka paket
                # kökü (ctx.root) içinde kalmalıdır; dış dosya varlığı yoklanamaz.
                root_real = os.path.realpath(str(ctx.root))
                resolved_real = os.path.realpath(resolved)
                try:
                    in_root = os.path.commonpath([root_real, resolved_real]) == root_real
                except ValueError:
                    in_root = False
                if not in_root:
                    findings.append(Finding(
                        CHECK_ID, CHECK_NAME, "error",
                        f"Paket dışına çıkan link reddedildi: {rel}:{lineno} → '{target}'",
                        file=rel, line=lineno,
                        evidence=clean.strip()[:200],
                        remedy="Link yalnızca paket klasörü içindeki bir dosyayı göstermelidir."))
                    continue
                if not os.path.exists(resolved_real):
                    findings.append(Finding(
                        CHECK_ID, CHECK_NAME, "error",
                        f"Kırık yerel link: {rel}:{lineno} → '{target}'",
                        file=rel, line=lineno,
                        evidence=clean.strip()[:200],
                        remedy="Hedef dosyayı oluştur veya linki düzelt."))
    return findings
