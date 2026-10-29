"""Bilinen-hatalı varyant üretici: mini-good kopyası üzerine hedefli bozulmalar."""

from __future__ import annotations

import shutil
from pathlib import Path

FIXTURES = Path(__file__).parent / "fixtures"
MINI_GOOD = FIXTURES / "mini-good"


def make_bad(dst: Path) -> Path:
    dst = Path(dst)
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(MINI_GOOD, dst)

    # (1) C5: FR-002 registry girdisini sil → P0 izlenebilirlik eksiği
    reg = dst / "traceability-registry.yaml"
    text = reg.read_text(encoding="utf-8")
    block = """  - id: FR-002
    design: [DES-004]
    contract: [CONTRACT-004]
    tests: [TEST-004]
    evals: [EVAL-004]
    evidence: [EVID-004]
"""
    assert block in text
    reg.write_text(text.replace(block, ""), encoding="utf-8")

    # (2) C6: sarkık referans TEST-999 (hiçbir dokümanda yok) + yinelenen TEST-001
    text = reg.read_text(encoding="utf-8")
    text = text.replace("tests: [TEST-001]", "tests: [TEST-001, TEST-999]")
    text = text.replace("tests: [TEST-003]", "tests: [TEST-003, TEST-001]")
    reg.write_text(text, encoding="utf-8")

    # (3) C1: bozuk YAML (kapanmamış tırnak)
    cat = dst / "command-catalog.yaml"
    cat.write_text('version: "1.0\ncommands: []\n', encoding="utf-8")

    # (4) C3: var olmayan D99 dokümanına referans
    mp = dst / "master-plan.md"
    mp.write_text(mp.read_text(encoding="utf-8")
                  + "\n| D99 | Ghost Doc | D01 |\n", encoding="utf-8")

    # (5) C4: kırık yerel link
    rd = dst / "README.md"
    rd.write_text(rd.read_text(encoding="utf-8")
                  + "\n[kayıp dosya](yok.md)\n", encoding="utf-8")

    # (6) C7: D04 başlığından Status satırını kaldır
    d04 = dst / "D04-non-functional-requirements.md"
    d04.write_text(
        d04.read_text(encoding="utf-8").replace(
            "**Version:** 0.1.0 · **Status:** Fixture · **Depends on:** D01–D02",
            "**Version:** 0.1.0 · **Depends on:** D01–D02"),
        encoding="utf-8")

    # (7) C2: geçersiz şema (type: banana — check_schema reddetmeli)
    (dst / "schemas" / "task-envelope.schema.json").write_text(
        '{"$schema": "https://json-schema.org/draft/2020-12/schema",'
        ' "type": "banana"}', encoding="utf-8")
    return dst
