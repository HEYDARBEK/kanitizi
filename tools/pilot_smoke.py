"""Pilot deployment smoke check.

Usage:
  python tools/pilot_smoke.py
  python tools/pilot_smoke.py --base-url https://kanitizi.example.com \
      --expected-version 4.4.4
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request


def fetch(base_url: str, path: str) -> tuple[int, dict]:
    url = base_url.rstrip("/") + path
    try:
        with urllib.request.urlopen(url, timeout=10) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        try:
            payload = json.loads(body)
        except json.JSONDecodeError:
            payload = {"body": body[:200]}
        return exc.code, payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Kanıtİzi pilot smoke check")
    parser.add_argument("--base-url", default="http://127.0.0.1:8780")
    parser.add_argument("--expected-version", default=None)
    args = parser.parse_args(argv)

    failures: list[str] = []
    try:
        health_code, health = fetch(args.base_url, "/healthz")
        ready_code, ready = fetch(args.base_url, "/readyz")
    except (OSError, ValueError) as exc:
        print(f"[FAIL] servis erişilemiyor: {exc}", file=sys.stderr)
        return 1

    if health_code != 200 or health.get("status") != "ok":
        failures.append(f"healthz={health_code} {health}")
    if ready_code != 200 or ready.get("status") != "ready":
        failures.append(f"readyz={ready_code} {ready}")
    if health.get("service") != "kanitizi-web":
        failures.append("servis adı beklenen kanitizi-web değil")
    if health.get("version") != ready.get("version"):
        failures.append("healthz/readyz sürümleri farklı")
    if args.expected_version and health.get("version") != args.expected_version:
        failures.append(
            f"sürüm {health.get('version')} != beklenen {args.expected_version}")

    if failures:
        for failure in failures:
            print(f"[FAIL] {failure}", file=sys.stderr)
        return 1
    print(f"[OK] Kanıtİzi pilot hazır: v{health['version']} ({args.base_url})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
