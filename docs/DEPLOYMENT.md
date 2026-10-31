# Kanıtİzi Web — Pilot Dağıtım Kılavuzu

Bu kılavuz, Kanıtİzi Web'i kontrollü pilot için tek bir sunucuda
çalıştırmanın operasyonel adımlarını içerir. Gerçek internete açma kararı
(alan adı, TLS sertifikası, müşteri erişimi) ayrı bir onay gerektirir.

## 1. Çalıştırma

```bash
python webapp.py --data D:/kanitizi-data
```

Pilot varsayılanları:

| Ayar | Varsayılan | Açıklama |
|---|---|---|
| Bağlantı | 127.0.0.1:8780 | Yalnız localhost; dış erişim ters vekille |
| `--backup-hours` | 6 | Otomatik yedek aralığı (açılışta bir kez alınır) |
| `--backup-keep` | 14 | Tutulan yedek sayısı |
| `--quota-gb` | 10 | orgs/ deposu toplam üst sınırı (0 = sınırsız) |
| `--behind-proxy` | kapalı | HTTPS ters vekil arkasında açın |

## 2. Yedekleme ve geri yükleme

- Yedekler `data/backups/backup-<utc>.zip` olarak yazılır: SQLite'un
  `VACUUM INTO` ile alınmış tutarlı kopyası + `orgs/` ağacının tamamı +
  her dosyanın SHA-256 özetini taşıyan `backup-manifest.json`.
- **Yedekler müşteri verisi taşır** — yedek dizinini düzenli olarak FARKLI
  bir diske/lokasyona kopyalayın (günlük kopya + haftalık arşiv önerilir).
- Bütünlük denetimi: `python -c "from web.backup import verify_backup;
  print(verify_backup('<yedek.zip>'))"` — boş liste = sağlam.
- **Geri yükleme sunucu DURURKEN yapılır:**

```bash
python -c "from web.backup import restore_backup; \
  print(restore_backup('<yedek.zip>', '<YENİ-BOŞ-VERİ-KÖKÜ>'))"
```

Geri yükleme önce bütünlüğü doğrular; hedef veri kökü boş değilse
reddeder (yanlışlıkla canlı verinin üzerine yazma koruması). Eski
yedeklerdeki mutlak `storage_path` kayıtları hedef köke otomatik
uyarlanır.

## 3. Süreç yönetimi (Windows)

Sunucunun otomatik başlaması/sürekli çalışması için Görev Zamanlayıcı:

```powershell
# Görev Zamanlayıcı: açılışta başlat, çökerse yeniden başlat (günde 3 kez)
schtasks /Create /TN "Kanıtİzi Web" /SC ONSTART \
  /TR "C:\...\python.exe C:\...\kanitizi\webapp.py --data D:\kanitizi-data" /RU SYSTEM
```

Alternatif: NSSM servis sarıcı (`nssm install KanitiziWeb`). Süreç
yöneticisi ayarında günlük çıktıyı bir dosyaya yönlendirin — hata
kaydında iz kodları buraya düşer.

## 4. İzleme

- **`GET /healthz`** — oturum gerektirmez; `{"status":"ok",
  "pending_runs":N}` döner. Dışarıdan bir izleyici (ör. görev
  zamanlayıcıda dakikalık curl + e-posta uyarısı) bu ucu yoklar.
- `pending_runs` sürekli artıyorsa iş kuyruğu takılıyor demektir;
  watchdog 30 dk üzerindeki koşumları otomatik hataya çevirir.
- Disk doluluğu %90 veya 512 MB altına inince arayüz uyarı bandı gösterir
  ve yeni yükleme/koşum reddedilir.

## 5. HTTPS ters vekil (gerçek internete açarken)

Sunucuyu `--behind-proxy` ile başlatın (Secure çerez + istemci IP'si
`X-Forwarded-For`'dan). Caddy örneği (otomatik TLS):

```
kanitizi.sirket.com {
    reverse_proxy 127.0.0.1:8780
    request_body {
        max_size 200MB
    }
}
```

nginx örneği:

```nginx
server {
    listen 443 ssl http2;
    server_name kanitizi.sirket.com;
    ssl_certificate     /etc/ssl/kanitizi/fullchain.pem;
    ssl_certificate_key /etc/ssl/kanitizi/privkey.pem;
    client_max_body_size 200m;
    location / {
        proxy_pass http://127.0.0.1:8780;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto https;
        proxy_read_timeout 300s;
    }
}
```

Notlar:
- `X-Forwarded-For` güveni yalnız vekilden gelir; sunucunun 8780 portu
  dışarıya ASLA açılmamalı (güvenlik duvarı kuralı).
- HSTS, istek günlükleri, hız sınırının IP bazlı güçlendirilmesi vekil
  katmanında eklenir.

## 6. Parola sıfırlama ve davet (e-posta gönderimi olmadan)

Pilot sürecinde e-posta sağlayıcı bağlantısı YOKTUR:

- **Org'a kullanıcı ekleme:** owner, "Kullanıcılar" sayfasından davet
  üretir; bağlantı ekranda gösterilir, owner kişiyi güvenli bir kanaldan
  davet eder (24 saat ömür, e-posta eşleşmesi zorunlu).
- **Parola sıfırlama:** owner arayüzden ya da operatör
  `python webapp.py --reset-password kullanici@sirket.com` ile tek
  kullanımlık bağlantı üretir (30 dk) ve iletişir. "Parolamı unuttum"
  sayfası bilgilendirme amaçlıdır — token üretmez (herkes adına
  üretilebilmesin diye).

## 7. Silme ve saklama politikası

- Koşum/paket/proje silme yalnız **owner** yetkisindedir; fizikseldir
  (diskten silinir) ve **denetim kaydına** yazılır (kim, ne zaman, ne
  sildi — bulgu sayısı ve karar özetiyle). Denetim kaydı silinemez.
- Koşumlu paket silinemez (rapor geçmişi koruması); önce koşumlar
  silinir. Paketli proje silinemez.
- Organizasyon silme (tüm veriyle birlikte) pilot sürecinde operatör
  görevidir: sunucuyu durdur, ilgili `orgs/<org_id>` ağacını ve DB
  kayıtlarını yedek aldıktan sonra kaldır.

## 8. Pilot kontrol listesi (ücretli müşteri öncesi)

- [ ] Yedekler farklı diske/lokasyona kopyalanıyor (günlük)
- [ ] healthz izleme + uyarı kanalı kurulu
- [ ] Süreç otomatik başlatılıyor, çökme sonrası yeniden başlıyor
- [ ] Geri yükleme PROVA edildi (yedekten yeni köke, bütünlük doğrulandı)
- [ ] Kullanıcı davet/sıfırlama akışı operatöre anlatıldı
- [ ] Disk/kota uyarısı alan bir izleme testi yapıldı
- [ ] TLS/ters vekil konfigürasyonu ve güvenlik duvarı kuralı hazır
- [ ] KVKK/GDPR değerlendirmesi yapıldı (müşteri dokümanları kişisel
      veri içerebilir; disk şifreleme önerilir)
- [ ] Bağımsız sızma testi planlandı
