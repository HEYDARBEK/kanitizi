"""Paket deposu — yükleme alma ve güvenli zip açma.

Tehdit modeli: yüklenen içerik GÜVENSİZDİR.
  - zip-slip: üye adlarında mutlak yol, sürücü harfi, '..' reddedilir
  - sembolik bağlantı üyeleri reddedilir
  - boyut sınırları: dosya başına 50 MB, toplam 200 MB, 2000 üye
  - dosya adları dezenfekte edilir (yalnız basename; kontrol karakterleri
    ve gizli dosya adları reddedilir, uzunluk ≤ 120)
Depo düzeni: <data>/orgs/<org>/projects/<proje>/packages/<paket-id>/...
"""

from __future__ import annotations

import io
import os
import shutil
import time
import zipfile
from pathlib import Path, PurePosixPath

from .db import new_id

MAX_FILE_BYTES = 50 * 1024 * 1024
MAX_TOTAL_BYTES = 200 * 1024 * 1024
MAX_MEMBERS = 2000
MAX_NAME_LEN = 120
# Sunucu tarafı uzantı beyaz listesi (desteklenen doküman + arşiv biçimleri)
ALLOWED_EXTENSIONS = {
    ".zip", ".md", ".txt", ".yaml", ".yml", ".json",
    ".csv", ".docx", ".xlsx", ".reqif",
}
# Windows ayrılmış aygıt adları — dosya olarak yaratılmaları sorun çıkarır
_RESERVED_STEMS = ({"CON", "PRN", "AUX", "NUL"}
                   | {f"COM{i}" for i in range(1, 10)}
                   | {f"LPT{i}" for i in range(1, 10)})


class StorageError(ValueError):
    pass


def sanitize_name(filename: str) -> str:
    """Yüklenen dosya adından yalnız güvenli basename üretir."""
    name = (filename or "").replace("\\", "/").split("/")[-1].strip()
    if not name or name in (".", ".."):
        raise StorageError(f"Geçersiz dosya adı: {filename!r}")
    if name.startswith(".") or len(name) > MAX_NAME_LEN:
        raise StorageError(f"Geçersiz dosya adı: {filename!r}")
    if any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in name):
        raise StorageError(f"Geçersiz dosya adı: {filename!r}")
    if name.endswith(".") or name.endswith(" "):
        raise StorageError(f"Geçersiz dosya adı (sondaki nokta/boşluk): "
                           f"{filename!r}")
    if name.split(".")[0].upper() in _RESERVED_STEMS:
        raise StorageError(f"Ayrılmış aygıt adı reddedildi: {filename!r}")
    return name


def _safe_member(name: str) -> PurePosixPath:
    """Zip üye adını doğrular; geçersizse StorageError fırlatır."""
    if "\\" in name or "\x00" in name:
        raise StorageError(f"Şüpheli zip üye adı: {name!r}")
    p = PurePosixPath(name)
    if p.is_absolute() or name.startswith("/") or ":" in name:
        raise StorageError(f"Mutlak yol içeren zip üyesi: {name!r}")
    parts = [part for part in p.parts if part not in (".",)]
    if not parts or any(part == ".." for part in parts):
        raise StorageError(f"Yol geçişi denemesi (zip-slip): {name!r}")
    for part in parts:
        if len(part) > MAX_NAME_LEN or part.startswith("."):
            raise StorageError(f"Geçersiz zip üye adı: {name!r}")
        if any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in part):
            raise StorageError(f"Geçersiz zip üye adı: {name!r}")
        if part.endswith(".") or part.endswith(" "):
            raise StorageError(f"Geçersiz zip üye adı: {name!r}")
        if part.split(".")[0].upper() in _RESERVED_STEMS:
            raise StorageError(f"Ayrılmış aygıt adı reddedildi: {name!r}")
    return PurePosixPath(*parts)


def _is_symlink(info: zipfile.ZipInfo) -> bool:
    mode = (info.external_attr >> 16) & 0o170000
    return mode == 0o120000


def package_dir(data_root: Path, org_id: str, project_id: str,
                package_id: str) -> Path:
    return Path(data_root) / "orgs" / org_id / "projects" / project_id \
        / "packages" / package_id


def runs_dir(data_root: Path, org_id: str, project_id: str) -> Path:
    return Path(data_root) / "orgs" / org_id / "projects" / project_id / "runs"


def _check_ext(filename: str) -> None:
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise StorageError(
            f"Desteklenmeyen dosya türü ({ext or 'uzantısız'}): {filename!r}. "
            f"İzin verilenler: {', '.join(sorted(ALLOWED_EXTENSIONS))}")


def save_upload(data_root: Path, org_id: str, project_id: str,
                files: list[tuple[str, str, bytes]]) -> dict:
    """Yüklenen dosyaları paket olarak kaydeder; paket metadata döner.

    files: (alan_adı, dosya_adı, içerik) listesi. .zip dosyaları güvenli
    biçimde açılır; diğerleri olduğu gibi yazılır. Hata durumunda yarıda
    kalan paket dizini temizlenir (yetim dosya bırakılmaz).
    """
    if not files:
        raise StorageError("Dosya seçilmedi.")
    package_id = new_id()
    root = package_dir(data_root, org_id, project_id, package_id)
    root.mkdir(parents=True, exist_ok=True)

    total = 0
    count = 0
    display = ""
    try:
        for _field, filename, content in files:
            safe = sanitize_name(filename)
            _check_ext(safe)
            if not display:
                display = safe
            if len(content) > MAX_FILE_BYTES:
                raise StorageError(
                    f"{safe} çok büyük (>{MAX_FILE_BYTES // (1024*1024)} MB)")
            total += len(content)
            if total > MAX_TOTAL_BYTES:
                raise StorageError("Paket toplam boyut sınırını aşıyor "
                                   f"(>{MAX_TOTAL_BYTES // (1024*1024)} MB)")
            if safe.lower().endswith(".zip"):
                n, sz, name = _extract_zip(io.BytesIO(content), root)
                count += n
                total += sz
                if total > MAX_TOTAL_BYTES:
                    raise StorageError("Paket açılmış toplam boyut sınırını aşıyor")
                if name and not display:
                    display = name
            else:
                (root / safe).write_bytes(content)
                count += 1
    except Exception:
        shutil.rmtree(root, ignore_errors=True)
        raise
    return {
        "id": package_id, "display_name": display,
        # Göreli yol: yedekten geri yüklemede (farklı veri kökü) geçerli
        # kalır; kullananlar data_root ile birleştirir.
        "storage_path": root.relative_to(Path(data_root)).as_posix(),
        "file_count": count, "size_bytes": total,
    }


def _extract_zip(buf: io.BytesIO, root: Path) -> tuple[int, int, str]:
    """Zip'i root altına güvenle açar: (üye sayısı, toplam bayt, kök adı).

    Akış sınırlı okuma: merkez dizin file_size yalan söylüyorsa bile
    gerçek açılmış baytlar hem dosya hem toplam sınırında durdurulur.
    """
    count = 0
    total = 0
    top_name = ""
    try:
        zf = zipfile.ZipFile(buf)
    except zipfile.BadZipFile as exc:
        raise StorageError("Geçersiz veya bozuk ZIP dosyası.") from exc
    with zf:
        infos = [i for i in zf.infolist() if not i.is_dir()]
        if len(infos) > MAX_MEMBERS:
            raise StorageError(f"Zip çok fazla üye içeriyor (>{MAX_MEMBERS})")
        for info in infos:
            if _is_symlink(info):
                raise StorageError(
                    f"Sembolik bağlantı üyesi reddedildi: {info.filename!r}")
            rel = _safe_member(info.filename)
            if info.file_size > MAX_FILE_BYTES:
                raise StorageError(
                    f"Zip üyesi çok büyük: {info.filename!r}")
            # Akış sınırlı gerçek okuma (sahte file_size zip bombası koruması)
            chunks: list[bytes] = []
            member_size = 0
            with zf.open(info, "r") as fh:
                while True:
                    chunk = fh.read(65536)
                    if not chunk:
                        break
                    member_size += len(chunk)
                    if member_size > MAX_FILE_BYTES:
                        raise StorageError(
                            f"Zip üyesi gerçek boyutu aşıyor: {info.filename!r}")
                    if total + member_size > MAX_TOTAL_BYTES:
                        raise StorageError("Zip açılmış toplam boyut sınırını aşıyor")
                    chunks.append(chunk)
            total += member_size
            dest = root / Path(*rel.parts)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(b"".join(chunks))
            count += 1
            if not top_name:
                top_name = rel.parts[0] if len(rel.parts) > 1 else ""
    return count, total, top_name


# ------------------------------------------------------ silme & disk/kota

_SIZE_CACHE: dict = {"p": None, "t": 0.0, "n": 0}


def delete_tree_safely(path: str | Path, data_root: str | Path) -> None:
    """Veri kökünün ALTINDAKİ bir ağacı fiziksel olarak siler.

    Güvenlik: hedef resolve edildiğinde data_root içinde olmalı ve
    data_root'un kendisi / backups / orgs kök dizini ASLA silinemez.
    Yalnızca orgs/<org>/... altındaki paket veya koşum dizinleri silinir.
    """
    root = Path(data_root).resolve()
    target = Path(path).resolve()
    if target == root or target.parent == root:
        raise StorageError("Veri kökünün kendisi silinemez")
    if not str(target).startswith(str(root / "orgs") + os.sep):
        raise StorageError("Silme yolu orgs/ altına hapsedilmiş değildir")
    if target == (root / "orgs"):
        raise StorageError("orgs kökü silinemez")
    if not target.exists():
        return
    shutil.rmtree(target)


def tree_size_bytes(path: Path, cache_s: float = 60.0) -> int:
    """Bir ağacın toplam boyutu (bayt) — kısa süreli önbellekli."""
    now = time.monotonic()
    if _SIZE_CACHE["p"] == path and now - _SIZE_CACHE["t"] < cache_s:
        return _SIZE_CACHE["n"]
    total = 0
    p = Path(path)
    if p.is_dir():
        for f in p.rglob("*"):
            try:
                if f.is_file():
                    total += f.stat().st_size
            except OSError:
                pass                     # yarım kalmış/paralel silinen dosya
    _SIZE_CACHE.update(p=p, t=now, n=total)
    return total


def disk_state(data_root: Path, quota_bytes: int = 0) -> dict:
    """Disk doluluğu ve kota durumu — arayüz uyarısı ve yük alma kapısı."""
    usage = shutil.disk_usage(str(data_root))
    used = tree_size_bytes(Path(data_root) / "orgs")
    free = usage.free
    pct = round(100 * (usage.total - usage.free) / max(usage.total, 1), 1)
    quota_exceeded = quota_bytes > 0 and used > quota_bytes
    disk_low = pct >= 90.0 or free < 512 * 1024 * 1024   # %90 veya <512 MB
    return {"used_bytes": used, "free_bytes": free,
            "disk_percent": pct, "quota_bytes": quota_bytes,
            "quota_exceeded": quota_exceeded, "disk_low": disk_low}


def org_size_bytes(data_root: Path, org_id: str) -> int:
    """Belirli bir organizasyonun toplam disk kullanımını (bayt) hesaplar."""
    p = Path(data_root) / "orgs" / org_id
    if not p.is_dir():
        return 0
    total = 0
    for f in p.rglob("*"):
        try:
            if f.is_file():
                total += f.stat().st_size
        except OSError:
            pass
    return total


def invalidate_size_cache() -> None:
    """orgs/ boyut önbelleğini düşür — yükleme/silme sonrası kota kontrolü
    bayat değerle geçmesin diye çağrılır."""
    _SIZE_CACHE["p"] = None
