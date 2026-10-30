"""Kanıtİzi Web — giriş noktası.

Kullanım:
  python webapp.py                     # http://127.0.0.1:8780
  python webapp.py --port 9000 --data ./data

Yalnız 127.0.0.1'e bağlanır; genel erişime açmak (HTTPS ters vekil,
kimlik sağlayıcı, yedekleme) pilot öncesi ayrı bir karardır.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from web.app import create_app          # noqa: E402
from web.db import Database             # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(prog="kanitizi-webapp",
                                 description="Kanıtİzi Web (MVP)")
    ap.add_argument("--port", type=int, default=8780)
    ap.add_argument("--data", default="data",
                    help="Veri kökü (veritabanı + paket deposu)")
    args = ap.parse_args()

    data_root = Path(args.data).resolve()
    data_root.mkdir(parents=True, exist_ok=True)
    db = Database(data_root / "kanitizi.db")
    server = create_app(db, data_root, port=args.port)
    port = server.server_address[1]
    print(f"Kanıtİzi Web: http://127.0.0.1:{port}")
    print(f"Veri kökü: {data_root} · durdurmak için Ctrl+C")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nKapatıldı.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
