import unittest
from unittest.mock import patch

from tools import pilot_smoke


class PilotSmokeTests(unittest.TestCase):
    @patch("tools.pilot_smoke.fetch")
    def test_accepts_matching_ready_service(self, fetch):
        fetch.side_effect = [
            (200, {"status": "ok", "service": "kanitizi-web", "version": "4.4.4"}),
            (200, {"status": "ready", "service": "kanitizi-web", "version": "4.4.4"}),
        ]
        self.assertEqual(
            pilot_smoke.main(["--base-url", "http://test", "--expected-version", "4.4.4"]),
            0,
        )

    @patch("tools.pilot_smoke.fetch")
    def test_rejects_not_ready_service(self, fetch):
        fetch.side_effect = [
            (200, {"status": "ok", "service": "kanitizi-web", "version": "4.4.4"}),
            (503, {"status": "not_ready", "version": "4.4.4"}),
        ]
        self.assertEqual(pilot_smoke.main([]), 1)


if __name__ == "__main__":
    unittest.main()
