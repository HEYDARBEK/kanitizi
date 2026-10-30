"""Web arayüzü (serve.py) duman testi — yerel HTTP sunucusu."""

from __future__ import annotations

import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import serve  # noqa: E402
from tests.helpers import MINI_GOOD, make_bad  # noqa: E402


class ServeSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # ignore_cleanup_errors: Windows'ta sunucu iş parçacığı dosyayı
        # bir an daha tutabilir; temizlik hatası test başarısızlığı olmamalı
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.out = Path(cls.tmp.name) / "out"
        cls.server = serve.create_server(cls.out, port=0)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever,
                                       daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()      # soket + tutamaçları bırak
        cls.thread.join(timeout=5)     # iş parçacığı gerçekten bitsin
        cls.tmp.cleanup()

    def _url(self, path="/"):
        return f"http://127.0.0.1:{self.port}{path}"

    def test_home_page(self):
        with urllib.request.urlopen(self._url(), timeout=10) as r:
            body = r.read().decode("utf-8")
        self.assertEqual(r.status, 200)
        self.assertIn("Kanıtİzi", body)
        self.assertIn("Hedef klasör", body)
        self.assertIn("Hazırlayan (white-label)", body)   # v3: marka alanı
        self.assertIn("P0 seyri", body)                    # v3: trend görünümü

    def test_run_via_form_redirects_to_report(self):
        data = ("target=" + str(MINI_GOOD).replace("\\", "/")
                + "&preset=generic&checks=C1&checks=C5&llm=off").encode()
        req = urllib.request.Request(self._url("/run"), data=data,
                                     method="POST")
        with urllib.request.urlopen(req, timeout=60) as r:
            self.assertEqual(r.status, 200)
            final = r.url
            body = r.read().decode("utf-8")
        self.assertIn("/report/", final)
        self.assertIn("Kanıtİzi Denetim Raporu", body)
        self.assertIn("atlandı", body)          # v4: seçilmeyen check görünür

    def test_draft_endpoint_serves_registry_draft(self):
        bad = Path(tempfile.mkdtemp(prefix="kanitizi-bad-")) / "bad"
        make_bad(bad)
        try:
            data = ("target=" + str(bad).replace("\\", "/")
                    + "&preset=generic&llm=off").encode()
            req = urllib.request.Request(self._url("/run"), data=data,
                                         method="POST")
            with urllib.request.urlopen(req, timeout=60) as r:
                run_id = r.url.rstrip("/").split("/")[-1]
            with urllib.request.urlopen(self._url(f"/draft/{run_id}"),
                                        timeout=10) as d:
                self.assertEqual(d.status, 200)
                body = d.read().decode("utf-8")
        finally:
            import shutil
            shutil.rmtree(bad.parent, ignore_errors=True)
        self.assertIn("T1", body)               # onay başlığı
        self.assertIn("id: FR-002", body)       # make_bad'ın eksik bıraktığı id

    def test_draft_endpoint_bad_id_404(self):
        try:
            with urllib.request.urlopen(self._url("/draft/..%5Cevil"),
                                        timeout=10) as r:
                status = r.status
        except urllib.error.HTTPError as exc:
            status = exc.code
            exc.close()
        self.assertEqual(status, 404)

    def test_bad_target_returns_400(self):
        data = b"target=C%3A%2Fyok%2Fboyle%2Fklasor&preset=generic"
        req = urllib.request.Request(self._url("/run"), data=data,
                                     method="POST")
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                status = r.status
        except urllib.error.HTTPError as exc:
            status = exc.code
            exc.close()  # yanıt gövdesini kapat (ResourceWarning önleme)
        self.assertEqual(status, 400)


if __name__ == "__main__":
    unittest.main()
