"""Denetim kaydı (audit log) — org-scoped, silinemez olay izi.

Kim, ne zaman, ne yaptı: kayıt/giriş, yükleme, koşum, SİLME işlemleri,
davet/parola sıfırlama ve org-içi rol değişiklikleri. Operasyonel olaylar
(yedekleme/geri yükleme) org_id=None ile yazılır — bunlar kullanıcı
arayüzünde görünmez, yalnızca veritabanında/operatör kaydında tutulur.

Bilinçli tasarım: log satırları silinmez/düzenlenmez (API yok); log
detayına kullanıcı içeriği (bulgu metni, doküman) yazılmaz — yalnız
kimlikler (id, e-posta) ve sayılar.
"""

from __future__ import annotations

from .db import Database, new_id, utcnow

# Anlamlı eylem adları (arayüzde etiketlenir)
ACTIONS = {
    "register": "Kayıt (org kuruldu)",
    "register_invited": "Davetli kayıt",
    "login": "Giriş",
    "logout": "Çıkış",
    "project_create": "Proje oluşturuldu",
    "project_delete": "Proje silindi",
    "package_upload": "Paket yüklendi",
    "package_delete": "Paket silindi",
    "run_start": "Denetim başlatıldı",
    "run_retry": "Denetim yeniden başlatıldı",
    "run_delete": "Denetim koşumu silindi",
    "invite_create": "Davet üretildi",
    "invite_accept": "Davet kullanıldı",
    "password_reset": "Parola sıfırlandı",
    "role_change": "Rol değiştirildi",
    "demo_load": "Örnek paket yüklendi",
    "org_delete": "Kuruluş silindi",
    "backup_create": "Yedek alındı",
    "backup_restore": "Yedekten geri yüklendi",
}


def log(db: Database, action: str, org_id: str | None = None,
        user_id: str | None = None, target_type: str = "",
        target_id: str = "", detail: str = "") -> None:
    """Olay kaydı düşürür. Hata durumunda akışı bozmaz (log yazımı
    denetlenen işlemden SONRA çağrılır)."""
    db.execute(
        "INSERT INTO audit_log(id, ts, org_id, user_id, action, "
        "target_type, target_id, detail) VALUES(?,?,?,?,?,?,?,?)",
        (new_id(), utcnow(), org_id, user_id, action,
         target_type, target_id, detail[:500]))


def recent(db: Database, org_id: str, limit: int = 200) -> list[dict]:
    return db.query(
        "SELECT a.*, u.email AS user_email FROM audit_log a "
        "LEFT JOIN users u ON u.id = a.user_id "
        "WHERE a.org_id=? ORDER BY a.ts DESC, a.rowid DESC LIMIT ?",
        (org_id, limit))
