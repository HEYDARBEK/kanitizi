"""Fast, dependency-light release gate for Kanıtİzi.

This intentionally checks product metadata and packaging invariants only;
the CI workflow runs the full pytest and ground-truth gates separately.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def fail(message: str) -> None:
    print(f"[FAIL] {message}", file=sys.stderr)
    raise SystemExit(1)


def main() -> int:
    init_text = (ROOT / "kanitizi" / "__init__.py").read_text(encoding="utf-8")
    project_text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    init_match = re.search(r'__version__\s*=\s*["\']([^"\']+)', init_text)
    project_match = re.search(r'^version\s*=\s*["\']([^"\']+)',
                             project_text, re.MULTILINE)
    if not init_match or not project_match:
        fail("sürüm bilgisi bulunamadı")
    version = init_match.group(1)
    if version != project_match.group(1):
        fail(f"sürüm ayrışması: kod={version}, pyproject={project_match.group(1)}")

    required = [
        "README.md", "CHANGELOG.md", "SECURITY.md",
        "docs/PRODUCT-READINESS.md", "docs/DEPLOYMENT.md",
        "docs/DATA-PROTECTION.md", "docs/USER-GUIDE.md",
        "docs/GO-LIVE-CHECKLIST.md",
        "requirements-dev.txt", ".github/workflows/audit.yml",
        "Dockerfile", "docker-compose.pilot.yml", ".dockerignore",
        "tools/pilot_smoke.py",
    ]
    missing = [p for p in required if not (ROOT / p).is_file()]
    if missing:
        fail("eksik release dosyaları: " + ", ".join(missing))

    workflow = (ROOT / ".github" / "workflows" / "audit.yml").read_text(
        encoding="utf-8")
    if "<org>/kanitizi" in workflow:
        fail("CI workflow sahte repository placeholder'ı içeriyor")
    if "requirements-dev.txt" not in workflow or "pytest" not in workflow:
        fail("CI workflow geliştirme bağımlılıklarını/testleri çalıştırmıyor")
    if "docker build" not in workflow:
        fail("CI workflow pilot container build adımını çalıştırmıyor")
    for trigger in ('"**/*.py"', '"Dockerfile"',
                    '"requirements*.txt"', '"pyproject.toml"'):
        if trigger not in workflow:
            fail(f"CI workflow kritik değişiklik tetikleyicisini içermiyor: {trigger}")
    compose = (ROOT / "docker-compose.pilot.yml").read_text(encoding="utf-8")
    if f"kanitizi:{version}" not in compose:
        fail("container image etiketi sürümle eşleşmiyor")
    guide = (ROOT / "docs" / "USER-GUIDE.md").read_text(encoding="utf-8")
    if f"Sürüm:** {version}" not in guide:
        fail("kullanıcı kılavuzu sürümle eşleşmiyor")

    from kanitizi.presets import FULL, catalog

    rows = catalog()
    codes = [row["code"] for row in rows]
    if len(codes) != len(set(codes)):
        fail("standart kataloğunda yinelenen kod var")
    full_missing = [row["code"] for row in catalog(FULL)
                    if row["code"] != "generic" and
                    not (ROOT / "kanitizi" / "presets" /
                         f"{row['code']}.yaml").is_file()]
    if full_missing:
        fail("YAML profili olmayan full kayıtlar: " + ", ".join(full_missing))

    # Release gate output is intentionally ASCII so it remains readable in
    # Windows CP1254/CP850 consoles and CI logs.
    print(f"[OK] Kanitizi release gate passed: v{version}; "
          f"{len(rows)} catalog entries; {len(catalog(FULL))} full profiles")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
