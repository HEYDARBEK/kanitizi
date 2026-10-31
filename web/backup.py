"""Yedekleme — veritabanı + müşteri dosyaları, bütünlük doğrulamalı.

Tasarım:
- create_backup: SQLite'ı `VACUUM INTO` ile TUTARLI tek dosyaya kopyalar
  (WAL'dan arındırılmış, çalışan sunucu altında güvenli), `orgs/` ağacını
  (müşteri paketleri + koşum çıktıları) ve her dosyanın SHA-256 özetini
  taşıyan bir manifest'i `backups/backup-<utc>.zip` içine yazar.
- verify_backup: zip'teki her dosyayı manifest özetiyle karşılaştırır.
- restore_backup: ÖNCE doğrular; hedef veri kökü boş değilse reddeder
  (kazara üzerine yazma koruması). Geri yükleme sunucu DURURKEN yapılır.
- prune_backups: son N yedek tutulur.
- backup_loop: daemon thread — aralıklı yedek + eskileri budama.

Yedek zip'i müşteri verisi taşır: yedek dizini `backups/` paket silme
işlemlerinden muaf tutulur ve dışarı (farklı disk/lokasyon) kopyalanması
operatör sorumluluğundadır (bkz. docs/DEPLOYMENT.md).
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
import threading
import time
import zipfile
from pathlib import Path

from . import auditlog
from .db import Database, utcnow

MANIFEST_NAME = "backup-manifest.json"
DB_NAME = "kanitizi.db"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def backups_dir(data_root: Path) -> Path:
    return Path(data_root) / "backups"


def create_backup(db: Database, data_root: Path, keep: int = 14,
                  vacuum_conn: sqlite3.Connection | None = None) -> Path:
    """Veri kökünün tam yedeğini alır; yedek dosya yolunu döndürür."""
    data_root = Path(data_root)
    bdir = backups_dir(data_root)
    bdir.mkdir(parents=True, exist_ok=True)
    stamp = utcnow().replace(":", "").replace("-", "").replace("+", "_")
    out = bdir / f"backup-{stamp}.zip"

    # 1) SQLite tutarlı kopyası (çalışan sunucu altında güvenli)
    db_tmp = bdir / f".vacuum-{threading.get_ident()}.db"
    if db_tmp.exists():
        db_tmp.unlink()
    conn = vacuum_conn if vacuum_conn is not None else db.conn()
    conn.execute("VACUUM INTO ?", (str(db_tmp),))

    # 2) müşteri dosyaları (orgs/) + db kopyası → tek zip
    entries: list[dict] = []
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(db_tmp, DB_NAME)
        entries.append({"path": DB_NAME, "sha256": _sha256(db_tmp)})
        orgs = data_root / "orgs"
        if orgs.is_dir():
            for f in sorted(orgs.rglob("*")):
                if f.is_file():
                    rel = f.relative_to(data_root).as_posix()
                    zf.write(f, rel)
                    entries.append({"path": rel, "sha256": _sha256(f)})
        manifest = {
            "created_at": utcnow(),
            "kind": "kanitizi-backup",
            "version": 1,
            "file_count": len(entries),
            "files": entries,
        }
        zf.writestr(MANIFEST_NAME, json.dumps(manifest, ensure_ascii=False,
                                              indent=1))
    db_tmp.unlink()
    prune_backups(bdir, keep=keep)
    auditlog.log(db, "backup_create", target_type="backup",
                 target_id=out.name, detail=f"{len(entries)} dosya")
    return out


def verify_backup(zip_path: Path) -> list[str]:
    """Yedeğin bütünlüğünü doğrular; sorun listesi döndürür (boş = sağlam)."""
    problems: list[str] = []
    try:
        with zipfile.ZipFile(zip_path) as zf:
            try:
                manifest = json.loads(zf.read(MANIFEST_NAME).decode("utf-8"))
            except KeyError:
                return [f"manifest yok: {MANIFEST_NAME}"]
            names = set(zf.namelist())
            for entry in manifest.get("files", []):
                p = entry.get("path", "")
                if p not in names:
                    problems.append(f"eksik dosya: {p}")
                    continue
                h = hashlib.sha256(zf.read(p)).hexdigest()
                if h != entry.get("sha256"):
                    problems.append(f"özet uyuşmazlığı: {p}")
    except zipfile.BadZipFile:
        problems.append(f"bozuk zip: {zip_path}")
    return problems


def restore_backup(zip_path: Path, target_root: Path,
                   overwrite: bool = False) -> dict:
    """Doğrulanmış yedeği (boş) hedef veri köküne geri yükler.

    overwrite=False iken hedefte kanitizi.db ya da orgs/ varsa reddedilir —
    yanlışlıkla canlı verinin üzerine yazma koruması.
    """
    zip_path, target_root = Path(zip_path), Path(target_root)
    problems = verify_backup(zip_path)
    if problems:
        raise ValueError("Yedek doğrulanamadı: " + "; ".join(problems[:5]))
    target_root.mkdir(parents=True, exist_ok=True)
    existing = (target_root / DB_NAME).exists() or \
        (target_root / "orgs").exists()
    if existing and not overwrite:
        raise ValueError("Hedef veri kökü boş değil — üzerine yazma reddedildi"
                         " (bilinçli olarak: overwrite=True gerekir)")
    with zipfile.ZipFile(zip_path) as zf:
        for name in zf.namelist():
            if name == MANIFEST_NAME:
                continue
            dest = (target_root / name).resolve()
            if not str(dest).startswith(str(target_root.resolve())):
                raise ValueError(f"yedekte geçersiz yol: {name}")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(zf.read(name))
    _normalize_storage_paths(target_root)
    return {"restored_to": str(target_root),
            "verified": True,
            "problems": []}


def _normalize_storage_paths(target_root: Path) -> None:
    """Geri yüklenen DB'deki packages.storage_path'leri hedefe uyarlar.

    Yeni yedeklerde yol zaten göredir ('orgs/…'); eski yedeklerde mutlak
    olabilir — 'orgs' bileşeninden sonrası alınır ve kökle birleştirilir.
    """
    db_path = target_root / DB_NAME
    if not db_path.exists():
        return
    conn = sqlite3.connect(str(db_path))
    try:
        rows = conn.execute(
            "SELECT id, storage_path FROM packages").fetchall()
        for pid, sp in rows:
            sp = (sp or "").replace("\\", "/")
            if "/orgs/" in sp:
                rel = "orgs" + sp.split("/orgs", 1)[1]
            elif sp.startswith("orgs/"):
                rel = sp
            else:
                continue
            conn.execute("UPDATE packages SET storage_path=? WHERE id=?",
                         (rel, pid))
        conn.commit()
    finally:
        conn.close()


def prune_backups(bdir: Path, keep: int = 14) -> int:
    """En yeni `keep` yedeği tutar; silinen sayısını döndürür."""
    backups = sorted(bdir.glob("backup-*.zip"))
    removed = 0
    for old in backups[:-keep] if keep > 0 else backups:
        old.unlink()
        removed += 1
    return removed


def backup_loop(db: Database, data_root: Path, interval_s: float,
                stop: threading.Event, keep: int = 14) -> None:
    """Daemon yedek döngüsü: açılışta bir kez + her interval_s."""
    while True:
        try:
            create_backup(db, data_root, keep=keep)
        except Exception as exc:                    # yedek döngüsü asla ölmez
            print(f"[kanitizi-yedek] hata: {type(exc).__name__}: {exc}",
                  flush=True)
        if stop.wait(interval_s):
            return
