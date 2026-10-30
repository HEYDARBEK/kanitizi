"""v4 sertleştirme testleri: durum semantiği, taslak/C5 tutarlılığı,
bağımlılık guard'ları, ofis ayrıştırma güvenliği, maskeleme, hash toleransı,
C1 sessiz-hata yüzeye çıkarma, değerlendirme altyapısı, --version."""

from __future__ import annotations

import importlib.util
import io
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kanitizi import cli, hashutil, office                       # noqa: E402
from kanitizi import discovery as disc                           # noqa: E402
from kanitizi.checks import c2_schema_validate as c2mod          # noqa: E402
from kanitizi.evalharness import evaluate_findings               # noqa: E402
from kanitizi.models import Finding                             # noqa: E402
from kanitizi.redact import redact                              # noqa: E402
from tests.helpers import MINI_GOOD, make_bad                   # noqa: E402

REPO = Path(__file__).resolve().parents[1]


class StatusSemanticsTests(unittest.TestCase):
    def test_warn_status_for_warning_only_check(self):
        from kanitizi.checks import run_checks
        with tempfile.TemporaryDirectory() as tmp:
            bad = make_bad(Path(tmp) / "bad")
            ctx = disc.TargetContext(bad)
            results = {r.check_id: r for r in run_checks(ctx)}
        self.assertEqual(results["C6"].status, "warn")   # yalnız uyarı
        self.assertEqual(results["C1"].status, "fail")   # hata bulgusu var
        self.assertEqual(results["C7"].status, "warn")

    def test_skipped_entries_and_legend_in_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = str(Path(tmp) / "out")
            r = cli.run_audit(str(MINI_GOOD), out=out, checks=["C1"],
                              no_llm=True, quiet=True)
            statuses = {c["check_id"]: c["status"] for c in r["manifest"].checks}
            report = (r["out_dir"] / "report.md").read_text(encoding="utf-8")
        self.assertEqual(statuses["C1"], "pass")
        for cid in ("C2", "C3", "C4", "C5", "C6", "C7"):
            self.assertEqual(statuses[cid], "skipped", cid)
        self.assertIn("atlandı", report)
        self.assertIn("Kapı kararı: HOLD", report.replace("**", ""))


class DraftC5ConsistencyTests(unittest.TestCase):
    def test_draft_auto_adds_c5(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = make_bad(Path(tmp) / "bad")
            out = str(Path(tmp) / "out")
            r = cli.run_audit(str(bad), out=out, checks=["C1"],
                              draft_registry=True, no_llm=True, quiet=True)
            m = r["manifest"]
            statuses = {c["check_id"]: c["status"] for c in m.checks}
            report = (r["out_dir"] / "report.md").read_text(encoding="utf-8")
        self.assertEqual(statuses["C5"], "fail")           # C5 koştu
        self.assertNotEqual(statuses["C5"], "skipped")
        self.assertTrue(m.registry_draft["c5_auto_added"])
        self.assertGreaterEqual(m.registry_draft["missing_total"], 1)
        self.assertIn("otomatik ekledi", report)

    def test_no_draft_c5_stays_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = str(Path(tmp) / "out")
            r = cli.run_audit(str(MINI_GOOD), out=out, checks=["C1"],
                              no_llm=True, quiet=True)
            statuses = {c["check_id"]: c["status"] for c in r["manifest"].checks}
        self.assertEqual(statuses["C5"], "skipped")
        self.assertIsNone(r["manifest"].registry_draft)


class DependencyGuardTests(unittest.TestCase):
    def test_c2_missing_jsonschema_becomes_finding(self):
        ctx = disc.TargetContext(MINI_GOOD)
        with mock.patch.object(c2mod, "jsonschema", None):
            findings = c2mod.run(ctx)
        self.assertTrue(findings)
        self.assertEqual(findings[0].severity, "error")
        self.assertIn("jsonschema", findings[0].message)

    def test_parse_yaml_missing_pyyaml_returns_message(self):
        with mock.patch.object(disc, "yaml", None):
            ctx = disc.TargetContext(MINI_GOOD)
            ok, data = ctx.parse_yaml("traceability-registry.yaml")
        self.assertFalse(ok)
        self.assertIn("PyYAML", str(data))


class OfficeHardeningTests(unittest.TestCase):
    def _docx(self, path: Path, xml: bytes) -> Path:
        with zipfile.ZipFile(path, "w") as zf:
            zf.writestr("word/document.xml", xml)
        return path

    def test_dtd_docx_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = self._docx(
                Path(tmp) / "evil.docx",
                b'<?xml version="1.0"?><!DOCTYPE w [<!ENTITY a "b">]>'
                b"<w><body/></w>")
            with self.assertRaises(office.OfficeParseError) as cm:
                office.extract_docx_text(p)
        self.assertIn("DTD", str(cm.exception))

    def test_member_size_cap(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = self._docx(Path(tmp) / "big.docx", b"<w><body/></w>")
            with mock.patch.object(office, "_MAX_MEMBER_BYTES", 4):
                with self.assertRaises(office.OfficeParseError) as cm:
                    office.extract_docx_text(p)
        self.assertIn("çok büyük", str(cm.exception))

    def test_file_size_cap(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "huge.csv"
            p.write_bytes(b"a,b\n1,2")
            with mock.patch.object(office, "_MAX_FILE_BYTES", 2):
                with self.assertRaises(office.OfficeParseError) as cm:
                    office.extract_csv_rows(p)
        self.assertIn("çok büyük", str(cm.exception))

    def test_malformed_csv_raises_parse_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "bad.csv"
            p.write_text("a," + "x" * 200000 + "\n", encoding="utf-8")
            with self.assertRaises(office.OfficeParseError):
                office.extract_csv_rows(p)

    def test_corrupt_docx_surfaces_in_c1(self):
        with tempfile.TemporaryDirectory() as tmp:
            pkg = Path(tmp) / "pkg"
            pkg.mkdir()
            (pkg / "broken.docx").write_bytes(b"bu bir zip degil")
            out = str(Path(tmp) / "out")
            r = cli.run_audit(str(pkg), out=out, no_llm=True, quiet=True)
            msgs = [f.message for f in r["findings"]]
        self.assertTrue(any("işlenemedi" in m and "broken.docx" in m
                            for m in msgs), msgs)


class RedactionTests(unittest.TestCase):
    def test_key_value_secrets_masked(self):
        f = Finding("C1", "t", "error",
                    "satırda api_key: AB12CD34EF56 kıymeti geçiyor",
                    evidence="password: hunter2supersecret")
        self.assertNotIn("AB12CD34EF56", f.message)
        self.assertNotIn("hunter2", f.evidence)
        self.assertIn("***REDACTED***", f.message)

    def test_hex_and_bearer_masked(self):
        text = "token " + "a" * 45 + " ve " + "0f" * 24
        out = redact(text)
        self.assertNotIn("a" * 45, out)
        self.assertNotIn("0f" * 24, out)

    def test_normal_text_untouched(self):
        text = "REQ-004 registry'de girdisiz; bakınız D03-functional-requirements.md"
        self.assertEqual(redact(text), text)


class HashToleranceTests(unittest.TestCase):
    def test_locked_file_marker_deterministic(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "a.txt").write_text("x", encoding="utf-8")
            with mock.patch.object(pathlib.Path, "read_bytes",
                                   side_effect=PermissionError(13)):
                d1, count = hashutil.digest_target(Path(tmp))
                d2, _ = hashutil.digest_target(Path(tmp))
            d3, _ = hashutil.digest_target(Path(tmp))  # kilitsiz
        self.assertEqual(count, 1)
        self.assertEqual(d1, d2)      # işaretleyici deterministik
        self.assertNotEqual(d1, d3)   # gerçek okumadan farklı


class EvalHarnessTests(unittest.TestCase):
    def test_perfect_match(self):
        findings = [
            {"check_id": "C5", "message": "eksik: REQ-004"},
            {"check_id": "C4", "message": "kırık link: yok.md"},
        ]
        expected = [
            {"check_id": "C5", "contains": "REQ-004"},
            {"check_id": "C4", "contains": "yok.md"},
        ]
        res = evaluate_findings(findings, expected)
        self.assertTrue(res.perfect)
        self.assertEqual((res.precision, res.recall, res.f1), (1.0, 1.0, 1.0))

    def test_grouped_finding_satisfies_multiple_expected(self):
        """C5 eksik kapanışı gibi gruplu bulgular: tek bulgu, çok beklenti."""
        findings = [{"check_id": "C5", "severity": "error",
                     "message": "eksik: REQ-004, REQ-005, REQ-006"}]
        expected = [{"check_id": "C5", "contains": "REQ-004"},
                    {"check_id": "C5", "contains": "REQ-005"},
                    {"check_id": "C5", "contains": "REQ-006"}]
        res = evaluate_findings(findings, expected)
        self.assertEqual((res.tp, res.fp, res.fn), (1, 0, 0))
        self.assertEqual(res.recall, 1.0)
        self.assertEqual(res.precision, 1.0)

    def test_defects_only_excludes_info_findings(self):
        findings = [{"check_id": "C5", "severity": "info",
                     "message": "id şemaları: REQ (6)"},
                    {"check_id": "C4", "severity": "error",
                     "message": "kırık: yok.md"}]
        expected = [{"check_id": "C4", "contains": "yok.md"}]
        res = evaluate_findings(findings, expected, defects_only=True)
        self.assertTrue(res.perfect)   # info bulgu FP sayılmaz
        res2 = evaluate_findings(findings, expected)  # defects_only kapalı
        self.assertEqual(res2.fp, 1)   # info bulgu FP olur

    def test_missed_defect_lowers_recall(self):
        findings = [{"check_id": "C5", "message": "eksik: REQ-004"}]
        expected = [{"check_id": "C5", "contains": "REQ-004"},
                    {"check_id": "C5", "contains": "REQ-009"}]
        res = evaluate_findings(findings, expected)
        self.assertEqual(res.fn, 1)
        self.assertAlmostEqual(res.recall, 0.5)
        self.assertIn("REQ-009", res.missed[0])

    def test_spurious_finding_lowers_precision(self):
        findings = [{"check_id": "C5", "message": "eksik: REQ-004"},
                    {"check_id": "C6", "message": "uydurma bulgu"}]
        expected = [{"check_id": "C5", "contains": "REQ-004"}]
        res = evaluate_findings(findings, expected)
        self.assertEqual(res.fp, 1)
        self.assertAlmostEqual(res.precision, 0.5)
        self.assertIn("uydurma", res.spurious[0])

    def test_clean_package_vacuous_perfect(self):
        res = evaluate_findings([], [])
        self.assertTrue(res.perfect)
        self.assertEqual(res.f1, 1.0)

    def test_gt_loader_rejects_duplicates(self):
        spec = importlib.util.spec_from_file_location(
            "kanitizi_eval_tool", REPO / "tools" / "evaluate.py")
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        with tempfile.TemporaryDirectory() as tmp:
            gt = Path(tmp) / "dup.json"
            gt.write_text(json.dumps({
                "package": "demo/customer-package",
                "expected": [{"check_id": "C5", "contains": "X"},
                             {"check_id": "C5", "contains": "X"}]}),
                encoding="utf-8")
            with self.assertRaises(ValueError):
                mod.load_ground_truths([gt])

    def test_evaluate_cli_exit_zero_on_known_gt(self):
        proc = subprocess.run(
            [sys.executable, "tools/evaluate.py",
             "--gt", "eval/reqif-package.json",
             "--report", "output/test-eval-report.json"],
            cwd=REPO, capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr)


class VersionFlagTests(unittest.TestCase):
    def test_version_flag(self):
        buf = io.StringIO()
        with self.assertRaises(SystemExit) as ctx:
            with redirect_stdout(buf):
                cli.main(["--version"])
        self.assertEqual(ctx.exception.code, 0)
        self.assertIn("kanitizi", buf.getvalue().lower())


if __name__ == "__main__":
    unittest.main()
