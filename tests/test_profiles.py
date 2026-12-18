"""Profil sistemi testleri — katalog, çoklu seçim, gerçek koşum, Web E2E.

Kapsam:
- yeni profillerin yüklenmesi ve üstveri (sürüm/kaynak/lisans) bütünlüğü
- geriye dönük uyum (eski preset çağrıları aynı davranır)
- çoklu profil birleşimi (union kuralları)
- standart kataloğu tutarlılığı (full ↔ YAML eşleşmesi)
- her yeni profil için örnek paketle gerçek motor koşumu
- kasıtlı bozuk pakette P0/HOLD
- CLI --list-standards
- Web üzerinden çoklu profil seçimi (E2E)
"""

from __future__ import annotations

import io
import json
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from kanitizi import cli
from kanitizi.presets import (FULL, PARTIAL, PLANNED, available, catalog,
                              default_preset, load_preset, load_profiles)

PKGS = Path(__file__).parent.parent / "eval" / "pkgs"


class ProfileLoadingTests(unittest.TestCase):
    """Yeni profillerin alanları ve üstverisi."""

    NEW = {
        "iso29148": (["REQ", "UR", "BR"], ["design", "tests", "evidence"],
                     "ISO/IEC/IEEE 29148", "2018"),
        "iso14971": (["RISK", "HAZ"], ["design", "tests", "evidence"],
                     "ISO 14971", "2019"),
        "iso21434": (["CS", "TARA"], ["design", "tests", "evidence"],
                     "ISO/SAE 21434", "2021"),
        "iec61508": (["SR", "FSR", "HAZ"], ["design", "tests", "evidence"],
                     "IEC 61508", "2010"),
        "iso29119": (["REQ", "UR"], ["tests", "evidence"],
                     "ISO/IEC/IEEE 29119", "2022"),
    }

    def test_new_profiles_load_with_meta(self):
        for name, (prefixes, links, code, year) in self.NEW.items():
            with self.subTest(name):
                p = load_preset(name)
                self.assertEqual(p.support_level, FULL)
                for pre in prefixes:
                    self.assertIn(pre, p.requirement_prefixes)
                for link in links:
                    self.assertIn(link, p.required_link_fields)
                self.assertTrue(p.standards, "üstveri (standards) boş")
                st = p.standards[0]
                self.assertEqual(st["code"], code)
                self.assertEqual(str(st["year"]), year)
                self.assertIn("http", st["source"])
                self.assertTrue(st.get("license"),
                                "lisans notu boş olamaz")
                self.assertIn("içermez", st["license"])

    def test_old_profiles_gained_meta(self):
        for name in ("iso26262", "iec62304", "do178c"):
            p = load_preset(name)
            self.assertTrue(p.standards, f"{name} üstverisi eksik")

    def test_meta_contains_no_clause_text(self):
        """Profiller standart metni/madde numarası içermez (lisans disiplini)."""
        for name in available():
            if name == "generic":
                continue
            p = load_preset(name)
            joined = json.dumps(p.standards, ensure_ascii=False) + \
                p.description + json.dumps(p.check_mapping, ensure_ascii=False)
            self.assertNotRegex(joined, r"Clause\s+\d")
            self.assertNotRegex(joined, r"madde\s+\d")

    def test_backward_compat_single_names(self):
        p = load_preset("iso26262")
        self.assertIn("SAF", p.requirement_prefixes)
        self.assertEqual(p.name, "iso26262")

    def test_missing_profile_raises(self):
        with self.assertRaises(FileNotFoundError):
            load_preset("var-olmayan-profil")

    def test_default_and_empty(self):
        self.assertEqual(default_preset().name, "generic")
        self.assertEqual(load_profiles(None).name, "generic")
        self.assertEqual(load_profiles("").name, "generic")


class MultiProfileTests(unittest.TestCase):
    """Çoklu seçim: birleşim (union) kuralları."""

    def test_comma_union(self):
        m = load_profiles("iso26262,iec62304")
        self.assertEqual(m.name, "iso26262+iec62304")
        self.assertIn("SAF", m.requirement_prefixes)     # iso26262'den
        self.assertIn("REQ", m.requirement_prefixes)     # iec62304'ten
        self.assertIn("design", m.required_link_fields)

    def test_plus_separator(self):
        m = load_profiles("iso29148+iso29119")
        self.assertIn("UR", m.requirement_prefixes)
        self.assertIn("evidence", m.required_link_fields)
        self.assertIn("tests", m.required_link_fields)

    def test_union_of_link_fields_is_strict(self):
        """Bir profilde zorunlu olan alan birleşimde zorunlu kalır."""
        m = load_profiles("iso29119,iec61508")
        self.assertIn("design", m.required_link_fields)   # iec61508'den

    def test_no_duplicate_prefixes(self):
        m = load_profiles("iso26262,iec61508,iso29148")
        self.assertEqual(len(m.requirement_prefixes),
                         len(set(m.requirement_prefixes)))
        self.assertEqual(len(m.required_link_fields),
                         len(set(m.required_link_fields)))

    def test_multi_standards_meta_preserved(self):
        m = load_profiles("iso26262,iso14971")
        codes = {s["code"] for s in m.standards}
        self.assertEqual(codes, {"ISO 26262", "ISO 14971"})

    def test_single_name_via_load_profiles(self):
        """Tek isim load_preset ile birebir aynı davranır."""
        self.assertEqual(load_profiles("iec61508").__dict__,
                         load_preset("iec61508").__dict__)

    def test_path_based_profile_still_works(self):
        p = load_profiles(str(Path(__file__).parent.parent /
                              "kanitizi/presets/iso29148.yaml"))
        self.assertIn("REQ", p.requirement_prefixes)


class CatalogTests(unittest.TestCase):
    """STANDARDS_CATALOG tutarlılığı ve kalite kuralları."""

    def test_catalog_counts_exact(self):
        """Raporlanan sayılar gerçekle birebir: 32 = 9 + 20 + 3.
        (Bir zamanlar CHANGELOG '30 = 9+18+3' diyordu — bu test o
        ayrışmayı yakalar.)"""
        self.assertEqual(len(catalog()), 32)
        self.assertEqual(len(catalog(FULL)), 9)
        self.assertEqual(len(catalog(PARTIAL)), 20)
        self.assertEqual(len(catalog(PLANNED)), 3)

    def test_level_labels_are_explanatory(self):
        """'Tam destek' yanılsaması yok: her etiket kapsam sınırını söyler."""
        from kanitizi.presets import LEVEL_LABELS
        for lvl in (FULL, PARTIAL, PLANNED):
            self.assertIn(lvl, LEVEL_LABELS)
            meaning = LEVEL_LABELS[lvl]["meaning"]
            self.assertTrue(meaning)
        self.assertIn("uygunluk değerlendirmesi DEĞİLDİR",
                      LEVEL_LABELS[FULL]["meaning"])

    def test_full_entries_carry_source_and_coverage(self):
        """Katalog-YAML ayrışması imkânsız: full kayıtların kaynağı ve
        kapsamı YAML'dan dinamik gelir."""
        for s in catalog(FULL):
            if s["code"] == "generic":
                continue
            with self.subTest(s["code"]):
                self.assertTrue(s.get("source", "").startswith("http"),
                                "resmî yayıncı kaynağı yok")
                self.assertTrue(s.get("verified"))
                cov = s.get("coverage", {})
                self.assertIn("denetler", cov)
                self.assertIn("denetlemez", cov)
                self.assertIn("sertifikasyon", cov["denetlemez"])

    def test_catalog_source_matches_yaml(self):
        from kanitizi.presets import load_preset
        for s in catalog(FULL):
            p = load_preset(s["code"])
            if p.standards:
                self.assertEqual(s["source"], p.standards[0]["source"],
                                 f"{s['code']}: katalog/YAML kaynağı ayrıştı")

    def test_catalog_levels(self):
        full = catalog(FULL)
        partial = catalog(PARTIAL)
        planned = catalog(PLANNED)
        self.assertGreaterEqual(len(full), 9)    # generic + 4 eski + 5 yeni
        self.assertGreaterEqual(len(partial), 15)
        self.assertGreaterEqual(len(planned), 3)

    def test_full_catalog_entries_have_yaml(self):
        avail = set(available())
        for s in catalog(FULL):
            if s["code"] != "generic":
                self.assertIn(s["code"], avail,
                              f"{s['code']} için YAML profil yok")

    def test_catalog_covers_requested_standards(self):
        codes = {s["code"] for s in catalog()}
        for code in ("iso9001", "iso27001", "iso42001", "iso23894",
                     "aspice", "iatf16949", "iso13485", "iso82304",
                     "do254", "arp4754b", "as9100", "iec62443",
                     "en50126", "en50128", "iso24089", "iso27701",
                     "iso21448", "iso25010", "iso12207", "iso15288",
                     "iso29148", "iso14971", "iso21434", "iec61508",
                     "iso29119"):
            self.assertIn(code, codes, f"katalogda eksik: {code}")

    def test_catalog_unique_codes(self):
        codes = [s["code"] for s in catalog()]
        self.assertEqual(len(codes), len(set(codes)))


class SamplePackageRunTests(unittest.TestCase):
    """Her profil için bağımsız örnek paket + negatif test.

    Yanlış pozitif ölçümü (FP): temiz örnek paket 0 bulgu üretmeli.
    Yanlış negatif ölçümü (FN): kasıtlı silinen registry girdisi
    P0/HOLD olarak bulunmalı.
    """

    PAIRS = [
        ("iso26262", "iso26262-sample", "iso26262-broken", "SR-001"),
        ("iec62304", "iec62304-sample", "iec62304-broken", "REQ-601"),
        ("do178c", "do178c-sample", "do178c-broken", "SYS-701"),
        ("iso29148", "29148-sample", "29148-broken", "UR-001"),
        ("iso14971", "14971-sample", "14971-broken", "HAZ-001"),
        ("iso21434", "21434-sample", "21434-broken", "TARA-001"),
        ("iec61508", "61508-sample", "61508-broken", "HAZ-301"),
        ("iso29119", "29119-sample", "29119-broken", "REQ-401"),
    ]

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="kanitizi-prof-")

    def test_no_false_positives_on_clean_samples(self):
        """FP ölçümü: 8 temiz paket × kendi profili → OK, 0 bulgu."""
        for preset, sample, _, _ in self.PAIRS:
            with self.subTest(f"{preset}/{sample}"):
                res = cli.run_audit(str(PKGS / sample), self.tmp,
                                    no_llm=True, preset_name=preset)
                self.assertEqual(res["verdict"], "OK",
                                 f"{sample} temiz olmalı: "
                                 f"{[(f.check_id, f.message) for f in res['findings']]}")
                self.assertEqual(len(res["findings"]), 0)

    def test_detects_seeded_defect_no_false_negatives(self):
        """FN ölçümü: 8 bozuk paket × kendi profili → HOLD, P0, eksik id."""
        for preset, _, broken, missing in self.PAIRS:
            with self.subTest(f"{preset}/{broken}"):
                res = cli.run_audit(str(PKGS / broken), self.tmp,
                                    no_llm=True, preset_name=preset)
                self.assertEqual(res["verdict"], "HOLD")
                p0 = [f for f in res["findings"] if f.priority == "P0"]
                self.assertTrue(any(missing in f.message for f in p0),
                                f"{missing} P0 olarak bulunamadı")

    def test_wrong_profile_finds_gap(self):
        """Çapraz doğrulama (v4.4): yanlış profil artık sessiz OK
        vermez — INCOMPLETE döner ve profil uygulanamazlık gerekçesi
        taşır; doğru profil bulgu üretir (davranış ayrımı görünür)."""
        res = cli.run_audit(str(PKGS / "29148-broken"), self.tmp,
                            no_llm=True, preset_name="iec61508")
        self.assertEqual(res["verdict"], "INCOMPLETE")
        codes = [r["code"] for r in res["incomplete_reasons"]]
        self.assertIn("profile_not_applicable", codes)
        res = cli.run_audit(str(PKGS / "29148-broken"), self.tmp,
                            no_llm=True, preset_name="iso29148")
        self.assertEqual(res["verdict"], "HOLD")

    def test_profile_link_fields_differ(self):
        """v4.4: zorunlu bağlantı alanı registry'de SÜTUN olarak yoksa
        kontrol sessiz GEÇMEZ — kapanış o alan için doğrulanamaz:
        INCOMPLETE + missing_link_column gerekçesi (bulgu üretilmez).
        29119 paketi (design sütunsuz) iso29148 ile INCOMPLETE verir."""
        res = cli.run_audit(str(PKGS / "29119-sample"), self.tmp,
                            no_llm=True, preset_name="iso29148")
        self.assertEqual(res["verdict"], "INCOMPLETE")
        reasons = res["incomplete_reasons"]
        col = [r for r in reasons if r["code"] == "missing_link_column"]
        self.assertEqual(len(col), 1)
        self.assertEqual(col[0]["field"], "design")
        # bulgu ÜRETİLMEZ — sessiz geçişin yerini dürüst gerekçe alır
        self.assertEqual(len(res["findings"]), 0)

    def test_unmatched_prefix_is_incomplete(self):
        """v4.4: profil pakette hiç gereksinim tanımıyorsa OK üretmez
        — INCOMPLETE döner; registry'deki tüm id'ler 'orphan' uyarısı
        (P2) üretmeye devam eder (bulgu seti v4.3 ile aynı)."""
        res = cli.run_audit(str(PKGS / "29148-sample"), self.tmp,
                            no_llm=True, preset_name="iec61508")
        self.assertEqual(res["verdict"], "INCOMPLETE")
        self.assertEqual(len(res["findings"]), 1)
        self.assertTrue(any(f.priority == "P2" for f in res["findings"]))
        named = [r["profile"] for r in res["incomplete_reasons"]
                 if r["code"] == "profile_not_applicable"]
        self.assertEqual(named, ["iec61508"])

    def test_multi_profile_run_on_fixture(self):
        """Çoklu profil: birleşik manifest adı korunur; uygulanamayan
        üye profil INCOMPLETE gerekçesinde adıyla belirtilir (v4.4)."""
        res = cli.run_audit(str(PKGS / "29148-sample"), self.tmp,
                            no_llm=True,
                            preset_name="iso29148,iec61508")
        self.assertEqual(res["verdict"], "INCOMPLETE")
        # manifest'te birleşik profil adı görünmeli
        self.assertEqual(res["manifest"].preset, "iso29148+iec61508")
        named = [r["profile"] for r in res["incomplete_reasons"]
                 if r["code"] == "profile_not_applicable"]
        self.assertEqual(named, ["iec61508"])


class CliListStandardsTests(unittest.TestCase):
    def test_list_standards_output(self):
        r = subprocess.run(
            [sys.executable, "-m", "kanitizi.cli", "--list-standards"],
            cwd=str(Path(__file__).parent.parent),
            capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0)
        self.assertIn("iso29148", r.stdout)
        self.assertIn(PARTIAL, r.stdout)
        self.assertIn(PLANNED, r.stdout)

    def test_target_required_without_list(self):
        r = subprocess.run(
            [sys.executable, "-m", "kanitizi.cli"],
            cwd=str(Path(__file__).parent.parent),
            capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 2)
        self.assertIn("--target", r.stderr)


class AttributionTests(unittest.TestCase):
    """Bulgu → profil atfı (çoklu seçimde hangi profilin kuralı)."""

    def test_closure_finding_attributed_to_prefix_owner(self):
        from kanitizi.presets import attribute_message
        profiles = [load_preset(p) for p in ("iso29148", "iec61508")]
        owners = attribute_message(
            "C5", "İzlenebilirlik kapanışı eksik — 1 REQ maddesi "
            "registry'de girdisiz: REQ-003", profiles)
        self.assertEqual(owners, ["iso29148"])   # REQ yalnız 29148'de

    def test_field_finding_attributed_to_field_owner(self):
        from kanitizi.presets import attribute_message
        profiles = [load_preset(p) for p in ("iso29119", "iec61508")]
        owners = attribute_message(
            "C5", "Registry girdisi eksik bağlantı: REQ-401.tests boş",
            profiles)
        self.assertEqual(owners, ["iso29119", "iec61508"])  # ikisi de tests ister

    def test_profile_independent_finding_returns_empty(self):
        from kanitizi.presets import attribute_message
        profiles = [load_preset("iso29148")]
        owners = attribute_message("C1", "YAML parse hatası: x.yaml",
                                   profiles)
        self.assertEqual(owners, [])   # motor kuralı — profil bağımsız

    def test_orphan_finding_attributed(self):
        from kanitizi.presets import attribute_message
        profiles = [load_preset(p) for p in ("iso14971", "iso21434")]
        owners = attribute_message(
            "C5", "Registry'de gereksinim dokümanlarında tanımsız id: "
            "RISK-009", profiles)
        self.assertEqual(owners, ["iso14971"])   # RISK yalnız 14971'de

    def test_report_carries_attribution_and_scope(self):
        """Gerçek koşum: raporda bulgu atfı + kapsam bölümü görünür."""
        tmp = tempfile.mkdtemp(prefix="kanitizi-attr-")
        res = cli.run_audit(str(PKGS / "29148-broken"), tmp, no_llm=True,
                            preset_name="iso29148,iec61508")
        self.assertEqual(res["verdict"], "HOLD")
        report = (Path(res["out_dir"]) / "report.md").read_text(
            encoding="utf-8")
        self.assertIn("profil: iso29148", report)
        self.assertIn("Denetim kapsamı ve sınırlar", report)
        self.assertIn("uygunluk değerlendirmesi değildir", report)
        html = (Path(res["out_dir"]) / "report.html").read_text(
            encoding="utf-8")
        self.assertIn("İlişkili profil", html)

    def test_report_without_context_unchanged(self):
        """Geriye uyum: write_reports profile_context=None → eski çıktı."""
        from kanitizi.render import write_reports
        tmp = tempfile.mkdtemp(prefix="kanitizi-legacy-")
        res = cli.run_audit(str(PKGS / "29148-sample"), tmp, no_llm=True,
                            preset_name="generic")
        md = (Path(res["out_dir"]) / "report.md").read_text(encoding="utf-8")
        self.assertNotIn("Denetim kapsamı ve sınırlar", md)
        self.assertNotIn("İlişkili profil", md)


class _WebBase(unittest.TestCase):
    """Web E2E — çoklu profil seçimi."""

    @classmethod
    def setUpClass(cls):
        from web.app import create_app
        from web.db import Database
        cls.tmp = Path(tempfile.mkdtemp(prefix="kanitizi-profweb-"))
        cls.db = Database(cls.tmp / "k.db")
        cls.server = create_app(cls.db, cls.tmp)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever,
                                       daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)

    def _url(self, path="/"):
        return f"http://127.0.0.1:{self.port}{path}"

    def _opener(self):
        return urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(CookieJar()))

    def _post(self, opener, path, data: bytes):
        req = urllib.request.Request(
            self._url(path), data=data,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST")
        return opener.open(req, timeout=60)


class MultiProfileWebE2E(_WebBase):
    def _zip_pkg(self, src: Path) -> bytes:
        import io
        import zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            for f in sorted(src.rglob("*")):
                if f.is_file():
                    z.write(f, f.relative_to(src))
        return buf.getvalue()

    def _multipart(self, fields: dict, files: list) -> tuple[bytes, str]:
        boundary = "profBnd42"
        out = io.BytesIO()
        for k, v in fields.items():
            out.write(f"--{boundary}\r\nContent-Disposition: form-data; "
                      f"name=\"{k}\"\r\n\r\n{v}\r\n".encode())
        for name, fname, blob in files:
            out.write(f"--{boundary}\r\nContent-Disposition: form-data; "
                      f"name=\"{name}\"; filename=\"{fname}\"\r\n"
                      f"Content-Type: application/octet-stream\r\n\r\n"
                      .encode())
            out.write(blob)
            out.write(b"\r\n")
        out.write(f"--{boundary}--\r\n".encode())
        return out.getvalue(), f"multipart/form-data; boundary={boundary}"

    def test_multi_preset_run_via_web(self):
        op = self._opener()
        # kayıt → proje
        self._post(op, "/register", urllib.parse.urlencode(
            {"org": "profil-org", "email": "p@t.test",
             "password": "parola-123"}).encode())
        r = self._post(op, "/projects", urllib.parse.urlencode(
            {"name": "Çoklu Profil", "description": "",
             "preset": "generic"}).encode())
        pid = r.url.rstrip("/").split("/")[-1]
        # mini-good paketi yükle
        pkg = self._zip_pkg(Path(__file__).parent / "fixtures" / "mini-good")
        body, ctype = self._multipart(
            {}, [("files", "paket.zip", pkg)])
        req = urllib.request.Request(
            self._url(f"/projects/{pid}/packages"), data=body,
            headers={"Content-Type": ctype}, method="POST")
        op.open(req, timeout=60)
        pkgs = self.db.project_packages(
            self.db.one("SELECT org_id FROM projects WHERE id=?",
                        (pid,))["org_id"], pid)
        # çoklu preset koşumu: preset=iso26262&preset=iec62304
        data = urllib.parse.urlencode(
            {"package": pkgs[0]["id"],
             "preset": ["iso26262", "iec62304"], "compare": "",
             "brand": ""}, doseq=True).encode()
        r = self._post(op, f"/projects/{pid}/runs", data)
        rid = r.url.rstrip("/").split("/")[-1]
        run = self.db.one("SELECT preset FROM runs WHERE id=?", (rid,))
        self.assertEqual(run["preset"], "iso26262,iec62304")
        # koşumun bitmesini bekle
        for _ in range(90):
            run = self.db.one(
                "SELECT status, verdict FROM runs WHERE id=?", (rid,))
            if run and run["status"] in ("done", "error"):
                break
            time.sleep(1)
        self.assertEqual(run["status"], "done")
        self.assertEqual(run["verdict"], "OK")

    def test_incomplete_run_via_web(self):
        """v4.4: değerlendirilemeyen koşum Web'de INCOMPLETE görünür —
        yanlış-OK artık arayüzde de sansürlenmez."""
        op = self._opener()
        self._post(op, "/register", urllib.parse.urlencode(
            {"org": "profil-org4", "email": "p4@t.test",
             "password": "parola-123"}).encode())
        r = self._post(op, "/projects", urllib.parse.urlencode(
            {"name": "Değerlendirilemez", "description": "",
             "preset": "generic"}).encode())
        pid = r.url.rstrip("/").split("/")[-1]
        # v44 wrong-profile paketi: UR-001 dolu, iso26262 önekleri yok
        pkg = self._zip_pkg(Path(__file__).parent / "fixtures" /
                            "v44" / "wrong-profile")
        body, ctype = self._multipart({}, [("files", "paket.zip", pkg)])
        req = urllib.request.Request(
            self._url(f"/projects/{pid}/packages"), data=body,
            headers={"Content-Type": ctype}, method="POST")
        op.open(req, timeout=60)
        pkgs = self.db.project_packages(
            self.db.one("SELECT org_id FROM projects WHERE id=?",
                        (pid,))["org_id"], pid)
        data = urllib.parse.urlencode(
            {"package": pkgs[0]["id"], "preset": "iso26262",
             "compare": "", "brand": ""}).encode()
        r = self._post(op, f"/projects/{pid}/runs", data)
        rid = r.url.rstrip("/").split("/")[-1]
        for _ in range(90):
            run = self.db.one(
                "SELECT status, verdict FROM runs WHERE id=?", (rid,))
            if run and run["status"] in ("done", "error"):
                break
            time.sleep(1)
        self.assertEqual(run["status"], "done")
        self.assertEqual(run["verdict"], "INCOMPLETE")
        # run detay sayfası INCOMPLETE rozetini ve gerekçe kutusunu taşır
        page = op.open(self._url(f"/runs/{rid}"), timeout=30).read()
        html = page.decode("utf-8")
        self.assertIn("INCOMPLETE", html)
        self.assertIn("Değerlendirilemedi", html)
        # v4.4.2 — müşteri yüzeyinde Türkçe başlık + sonraki adım;
        # ham kod yalnız manifest/JSON'da kalır
        self.assertIn("Profil uyuşmazlığı", html)
        self.assertIn("Sonraki adım", html)
        self.assertNotIn("[profile_not_applicable]", html)

    def test_multi_preset_form_renders(self):
        """Proje sayfasında çoklu select ve tüm profiller listelenir."""
        op = self._opener()
        self._post(op, "/register", urllib.parse.urlencode(
            {"org": "profil-org2", "email": "p2@t.test",
             "password": "parola-123"}).encode())
        r = self._post(op, "/projects", urllib.parse.urlencode(
            {"name": "Form Testi", "description": "",
             "preset": "generic"}).encode())
        pid = r.url.rstrip("/").split("/")[-1]
        page = op.open(self._url(f"/projects/{pid}"), timeout=30).read()
        html = page.decode("utf-8")
        self.assertIn('name="preset" size="5" multiple', html)
        for p in ("iso29148", "iso14971", "iso21434", "iec61508",
                  "iso29119"):
            self.assertIn(p, html)

    def test_standards_catalog_page(self):
        """S7: /standards sayfası — seviyeler, kapsam, dürüstlük bandı."""
        op = self._opener()
        self._post(op, "/register", urllib.parse.urlencode(
            {"org": "profil-org3", "email": "p3@t.test",
             "password": "parola-123"}).encode())
        page = op.open(self._url("/standards"), timeout=30).read()
        html = page.decode("utf-8")
        # dürüstlük bandı
        self.assertIn("sertifikasyon", html)
        self.assertIn("uygunluk değerlendirmesi değildir", html)
        # seviye etiketleri
        for label in ("İzlenebilirlik profili", "Yapısal alt küme",
                      "Yol haritasında"):
            self.assertIn(label, html)
        # 32 profil satırı + kapsam sütunu + doğrulanmış kaynaklar
        self.assertEqual(html.count("<tr>"), 32 + 1)  # + başlık satırı
        self.assertIn("Denetim kapsamı", html)
        self.assertIn("C1–C7 neyi kontrol eder?", html)
        self.assertIn("Profil ayrıntıları", html)
        self.assertIn("Başlamak için gerekenler", html)
        self.assertIn("C5", html)
        self.assertIn("webstore.iec.ch", html)   # 62304 kaynağı
        self.assertIn("iso.org/standard/72089.html", html)  # 29148
        # nav linki her sayfada
        self.assertIn('href="/standards"', html)


if __name__ == "__main__":
    unittest.main()
