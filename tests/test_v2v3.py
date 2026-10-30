"""v2/v3 özellik testleri: kayıt taslağı (T1), ReqIF ithalatı,
koşum karşılaştırma, CI çıkış kodu, white-label marka."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kanitizi import cli  # noqa: E402
from kanitizi.hashutil import digest_target  # noqa: E402
from tests.helpers import MINI_GOOD, make_bad  # noqa: E402

_REQIF = """<?xml version="1.0" encoding="UTF-8"?>
<REQ-IF xmlns="http://www.omg.org/spec/ReqIF/2010/core" xml:id="_root">
  <CORE-CONTENT><REQ-IF-CONTENT>
    <SPEC-OBJECT>
      <ATTRIBUTE-VALUE-STRING>
        <DEFINITION><ATTRIBUTE-DEFINITION-STRING IDENTIFIER="_ad1" LONG-NAME="ReqID"/></DEFINITION>
        <THE-VALUE>REQ-101</THE-VALUE>
      </ATTRIBUTE-VALUE-STRING>
      <ATTRIBUTE-VALUE-STRING>
        <DEFINITION><ATTRIBUTE-DEFINITION-STRING IDENTIFIER="_ad2" LONG-NAME="Text"/></DEFINITION>
        <THE-VALUE>Fren uyarisi 100 ms icinde yanmali</THE-VALUE>
      </ATTRIBUTE-VALUE-STRING>
    </SPEC-OBJECT>
    <SPEC-OBJECT>
      <ATTRIBUTE-VALUE-STRING>
        <DEFINITION><ATTRIBUTE-DEFINITION-STRING IDENTIFIER="_ad1" LONG-NAME="ReqID"/></DEFINITION>
        <THE-VALUE>REQ-102</THE-VALUE>
      </ATTRIBUTE-VALUE-STRING>
      <ATTRIBUTE-VALUE-STRING>
        <DEFINITION><ATTRIBUTE-DEFINITION-STRING IDENTIFIER="_ad2" LONG-NAME="Text"/></DEFINITION>
        <THE-VALUE>Telemetri 1 Hz orneklensin</THE-VALUE>
      </ATTRIBUTE-VALUE-STRING>
    </SPEC-OBJECT>
    <SPEC-OBJECT>
      <ATTRIBUTE-VALUE-STRING>
        <DEFINITION><ATTRIBUTE-DEFINITION-STRING IDENTIFIER="_ad1" LONG-NAME="ReqID"/></DEFINITION>
        <THE-VALUE>REQ-103</THE-VALUE>
      </ATTRIBUTE-VALUE-STRING>
      <ATTRIBUTE-VALUE-STRING>
        <DEFINITION><ATTRIBUTE-DEFINITION-STRING IDENTIFIER="_ad2" LONG-NAME="Text"/></DEFINITION>
        <THE-VALUE>Kendini test modu baslangicta calissin</THE-VALUE>
      </ATTRIBUTE-VALUE-STRING>
    </SPEC-OBJECT>
  </REQ-IF-CONTENT></CORE-CONTENT>
</REQ-IF>
"""


class DraftTests(unittest.TestCase):
    def test_draft_generated_for_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = make_bad(Path(tmp) / "bad")
            before, _ = digest_target(bad)
            res = cli.run_audit(str(bad), str(Path(tmp) / "out"), no_llm=True,
                                draft_registry=True, quiet=True)
            draft = res["out_dir"] / "registry-draft.yaml"
            self.assertTrue(draft.is_file(), "taslak dosyası üretilmeli")
            text = draft.read_text(encoding="utf-8")
            self.assertIn("id: FR-002", text)
            self.assertIn("ONAY", text)          # T1 insan onayı başlığı
            self.assertIn("design: []", text)    # boş bağlantı alanları
            info = res["manifest"].registry_draft
            self.assertIsNotNone(info)
            self.assertGreaterEqual(info["missing_total"], 1)
            self.assertIn("T1", info["approval"])
            # taslak hedefe yazılmamış olmalı (read-only korunmalı)
            after, _ = digest_target(bad)
            self.assertEqual(before, after)

    def test_no_draft_when_clean(self):
        with tempfile.TemporaryDirectory() as tmp:
            res = cli.run_audit(str(MINI_GOOD), str(Path(tmp) / "out"),
                                no_llm=True, draft_registry=True, quiet=True)
            self.assertFalse((res["out_dir"] / "registry-draft.yaml").exists())
            self.assertIsNone(res["manifest"].registry_draft)


class ReqifTests(unittest.TestCase):
    def _build_pkg(self, root: Path) -> Path:
        root.mkdir(parents=True, exist_ok=True)
        (root / "requirements.reqif").write_text(_REQIF, encoding="utf-8")
        (root / "traceability-registry.yaml").write_text(
            "version: \"0.1.0\"\nrequirements:\n"
            "  - id: REQ-101\n    design: [DES-1]\n    contract: [C-1]\n"
            "    tests: [T-1]\n    evals: [E-1]\n    evidence: [EV-1]\n",
            encoding="utf-8")
        (root / "README.md").write_text(
            "# ReqIF paketi\n\n**Version:** 1.0 · **Status:** test\n",
            encoding="utf-8")
        return root

    def test_reqif_closure(self):
        from kanitizi.checks import run_checks
        from kanitizi.discovery import TargetContext
        from kanitizi.presets import default_preset
        with tempfile.TemporaryDirectory() as tmp:
            pkg = self._build_pkg(Path(tmp) / "reqif-pkg")
            ctx = TargetContext(pkg, default_preset())
            self.assertIn("requirements.reqif", ctx.text_sources())
            results = {r.check_id: r for r in run_checks(ctx)}
            c5_msgs = [f.message for f in results["C5"].findings]
            joined = " ".join(c5_msgs)
            self.assertIn("REQ-102", joined)
            self.assertIn("REQ-103", joined)

    def test_reqif_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            pkg = self._build_pkg(Path(tmp) / "reqif-pkg")
            res = cli.run_audit(str(pkg), str(Path(tmp) / "out"),
                                no_llm=True, quiet=True)
            self.assertEqual(res["verdict"], "HOLD")
            self.assertGreaterEqual(
                res["manifest"].findings_by_priority.get("P0", 0), 1)


class CompareTests(unittest.TestCase):
    def test_new_and_resolved_findings(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = make_bad(Path(tmp) / "bad")
            out = str(Path(tmp) / "out")
            run1 = cli.run_audit(str(bad), out, no_llm=True, quiet=True)
            # kusuru düzelt: kırık linki kaldır
            rd = bad / "README.md"
            rd.write_text("\n".join(
                l for l in rd.read_text(encoding="utf-8").splitlines()
                if "yok.md" not in l), encoding="utf-8")
            run2 = cli.run_audit(str(bad), out, no_llm=True, quiet=True,
                                 compare=run1["run_id"])
            comp = run2["manifest"].comparison
            self.assertIsNotNone(comp)
            self.assertEqual(comp["compared_run"], run1["run_id"])
            self.assertEqual(comp["new_count"], 0)
            self.assertEqual(comp["resolved_count"], 1)
            self.assertTrue(any("yok.md" in t for t in comp["resolved"]))
            self.assertGreaterEqual(comp["unchanged_count"], 1)
            # raporda da görünmeli
            report = (run2["out_dir"] / "report.md").read_text(encoding="utf-8")
            self.assertIn("Önceki koşumla karşılaştırma", report)

    def test_unknown_compare_run_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                cli.run_audit(str(MINI_GOOD), str(Path(tmp) / "out"),
                              no_llm=True, quiet=True, compare="yok-boyle")


class CIExitCodeTests(unittest.TestCase):
    def test_fail_on_hold(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = make_bad(Path(tmp) / "bad")
            out = str(Path(tmp) / "out")
            rc = cli.main(["--target", str(bad), "--out", out,
                           "--no-llm", "--fail-on-hold"])
            self.assertEqual(rc, 1)
            rc_ok = cli.main(["--target", str(bad), "--out", out, "--no-llm"])
            self.assertEqual(rc_ok, 0)

    def test_exit_zero_on_clean(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = str(Path(tmp) / "out")
            rc = cli.main(["--target", str(MINI_GOOD), "--out", out,
                           "--no-llm", "--fail-on-hold"])
            self.assertEqual(rc, 0)


class BrandTests(unittest.TestCase):
    def test_brand_in_report_and_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            res = cli.run_audit(str(MINI_GOOD), str(Path(tmp) / "out"),
                                no_llm=True, quiet=True,
                                brand="Test Kalite Danışmanlık")
            self.assertEqual(res["manifest"].brand, "Test Kalite Danışmanlık")
            html_text = (res["out_dir"] / "report.html").read_text(
                encoding="utf-8")
            self.assertIn("Test Kalite Danışmanlık", html_text)
            md_text = (res["out_dir"] / "report.md").read_text(
                encoding="utf-8")
            self.assertIn("Hazırlayan", md_text)


if __name__ == "__main__":
    unittest.main()
