"""Kanıtİzi Web — giriş noktası.

Kullanım:
  python webapp.py                     # http://127.0.0.1:8780
  python webapp.py --port 9000 --data ./data
  python webapp.py --behind-proxy --backup-hours 6 --quota-gb 20
  python webapp.py --reset-password kullanici@sirket.com   # sunucu başlamadan

Varsayılanlar pilot içindir: yalnız 127.0.0.1'e bağlanır, 6 saatte bir
otomatik yedek alır (son 14 korunur), orgs/ deposu 10 GB kotayla sınırlı.
Gerçek internete açmak (HTTPS ters vekil arkası --behind-proxy, süreç
yönetimi, izleme) için docs/DEPLOYMENT.md'e bakın — bu ayrı bir operasyon
kararıdır ve onaysız yapılmaz.
"""

from __future__ import annotations

import argparse
import os
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from web import auditlog, auth                     # noqa: E402
from web.app import create_app                     # noqa: E402
from web.backup import backup_loop                 # noqa: E402
from web.db import Database                        # noqa: E402
from kanitizi import __version__                   # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(prog="kanitizi-webapp",
                                 description="Kanıtİzi Web (kontrollü pilot)")
    ap.add_argument("--version", action="version",
                    version=f"kanitizi-web {__version__}")
    ap.add_argument("--port", type=int,
                    default=int(os.environ.get("KANITIZI_PORT", "8780")))
    ap.add_argument("--data", default=os.environ.get("KANITIZI_DATA", "data"),
                    help="Veri kökü (veritabanı + paket deposu)")
    ap.add_argument("--backup-hours", type=float,
                    default=float(os.environ.get("KANITIZI_BACKUP_HOURS", "6")),
                    help="Otomatik yedek aralığı saat cinsinden "
                         "(0 = kapalı; açılışta her zaman bir yedek alınır)")
    ap.add_argument("--backup-keep", type=int,
                    default=int(os.environ.get("KANITIZI_BACKUP_KEEP", "14")),
                    help="Tutulacak yedek sayısı")
    ap.add_argument("--quota-gb", type=float,
                    default=float(os.environ.get("KANITIZI_QUOTA_GB", "10")),
                    help="orgs/ deposu üst sınırı GB (0 = sınırsız)")
    ap.add_argument("--behind-proxy", action="store_true",
                    default=os.environ.get("KANITIZI_BEHIND_PROXY", "").lower()
                            in ("1", "true", "yes"),
                    help="HTTPS ters vekil arkasında: Secure çerez + "
                         "istemci IP'si X-Forwarded-For'dan")
    ap.add_argument("--reset-password", metavar="EMAIL",
                    help="Kullanıcı için tek kullanımlık parola sıfırlama "
                         "bağlantısı üretir ve çıktı verir (sunucu "
                         "başlatılmaz; operatör aracı)")
    ap.add_argument("--set-plan", nargs=2, metavar=("EMAIL", "PLAN"),
                    help="Kullanıcının kuruluş planını günceller (free/pilot/pro/enterprise)")
    args = ap.parse_args()

    data_root = Path(args.data).resolve()
    data_root.mkdir(parents=True, exist_ok=True)
    db = Database(data_root / "kanitizi.db")

    if args.set_plan:
        from web.plans import PLANS
        email, plan_code = args.set_plan[0].strip().lower(), args.set_plan[1].strip().lower()
        if plan_code not in PLANS:
            print(f"Geçersiz plan: {plan_code} (geçerliler: {', '.join(PLANS)})")
            return 1
        user = db.one("SELECT * FROM users WHERE email=?", (email,))
        if not user:
            print(f"Kullanıcı bulunamadı: {email}")
            return 1
        db.execute("UPDATE organizations SET plan=? WHERE id=?",
                   (plan_code, user["org_id"]))
        print(f"Plan güncellendi: {email} (org={user['org_id']}) → {plan_code}")
        return 0

    if args.reset_password:
        user = db.one("SELECT * FROM users WHERE email=?",
                      (args.reset_password.strip().lower(),))
        if not user:
            print(f"Kullanıcı bulunamadı: {args.reset_password}")
            return 1
        token = auth.create_password_reset(db, user["id"])
        auditlog.log(db, "password_reset", user["org_id"], None,
                     "user", user["id"], "operatör CLI üzerinden üretildi")
        print("Sıfırlama bağlantısı (30 dk geçerli, tek kullanımlık):")
        print(f"  /reset/{token}")
        print("Bağlantıyı kullanıcıya GÜVENLİ bir kanaldan iletin "
              "(iletim kanalı operatörün sorumluluğundadır).")
        return 0

    quota_bytes = int(args.quota_gb * (1 << 30))
    server = create_app(db, data_root, port=args.port,
                        behind_proxy=args.behind_proxy,
                        quota_bytes=quota_bytes)
    port = server.server_address[1]

    if args.backup_hours > 0:
        stop = threading.Event()
        threading.Thread(
            target=backup_loop, daemon=True, name="kanitizi-backup",
            args=(db, data_root, args.backup_hours * 3600.0, stop,
                  args.backup_keep)).start()

    mode = " (ters vekil modu)" if args.behind_proxy else ""
    print(f"Kanıtİzi Web {__version__}{mode}: http://127.0.0.1:{port}")
    print(f"Veri kökü: {data_root} · kota: {args.quota_gb} GB · "
          f"yedek: her {args.backup_hours} saat "
          f"(son {args.backup_keep}) · durdurmak için Ctrl+C")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nKapatıldı.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
