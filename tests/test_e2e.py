"""A2–A6 — Uçtan uca kabul testleri: tekrarlanabilirlik, read-only, çökme izolasyonu."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kanitizi import cli  # noqa: E402
from kanitizi.hashutil import digest_target  # noqa: E402
from tests.helpers import MINI_GOOD, make_bad  # noqa: E402


def _run(tmp, target, extra=None):
    out = Path(tmp) / "out"
    argv = ["--target", str(target), "--out", str(out), "--no-llm"]
    if extra:
        argv += extra
    rc = cli.main(argv)
    runs = sorted(d for d in out.iterdir()
                  if (d / "run_manifest.json").is_file())
    assert runs, "çıktı klasörü boş"
    return rc, runs[-1]


class E2EGoodTests(unittest.TestCase):
    def test_clean_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            rc, run_dir = _run(tmp, MINI_GOOD)
            self.assertEqual(rc, 0)
            manifest = json.loads(
                (run_dir / "run_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["verdict"], "OK")
            self.assertEqual(manifest["findings_total"], 0)
            self.assertTrue(manifest["target_readonly_verified"])
            self.assertEqual(manifest["agent_mode"], "disabled")
            for name in ("report.md", "report.html", "findings.jsonl"):
                self.assertTrue((run_dir / name).exists(), name)


class E2EBadTests(unittest.TestCase):
    def test_hold_verdict_and_reproducibility(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = make_bad(Path(tmp) / "bad")
            rc, run1 = _run(tmp, bad)
            self.assertEqual(rc, 0)
            m1 = json.loads((run1 / "run_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(m1["verdict"], "HOLD")
            self.assertGreater(m1["findings_by_priority"].get("P0", 0), 0)
            self.assertTrue(m1["target_readonly_verified"])

            # A2 — tekrarlanabilirlik: ikinci koşum aynı bulgu setini üretmeli
            rc2, run2 = _run(tmp, bad)
            self.assertEqual(rc2, 0)
            self.assertEqual(
                (run1 / "findings.jsonl").read_text(encoding="utf-8"),
                (run2 / "findings.jsonl").read_text(encoding="utf-8"))

    def test_readonly_proof_on_target(self):
        """A3 — koşum öncesi/sonrası hedef hash'i değişmemeli."""
        with tempfile.TemporaryDirectory() as tmp:
            bad = make_bad(Path(tmp) / "bad")
            before, _ = digest_target(bad)
            _run(tmp, bad)
            after, _ = digest_target(bad)
            self.assertEqual(before, after)

    def test_crash_isolation(self):
        """A6 — bir check çökerse koşum tamamlanır, manifest'e 'error' düşer."""
        import kanitizi.checks.c5_traceability as c5

        orig = c5.run
        c5.run = lambda ctx: (_ for _ in ()).throw(RuntimeError("enjekte edilmiş çökme"))
        try:
            with tempfile.TemporaryDirectory() as tmp:
                rc, run_dir = _run(tmp, MINI_GOOD)
                self.assertEqual(rc, 0)
                m = json.loads(
                    (run_dir / "run_manifest.json").read_text(encoding="utf-8"))
                by_id = {c["check_id"]: c for c in m["checks"]}
                self.assertEqual(by_id["C5"]["status"], "error")
                self.assertIn("enjekte edilmiş çökme", by_id["C5"]["error"])
                # diğer check'ler koşmuş olmalı
                self.assertEqual(by_id["C1"]["status"], "pass")
        finally:
            c5.run = orig


if __name__ == "__main__":
    unittest.main()
