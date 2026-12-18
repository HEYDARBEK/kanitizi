# Kanıtİzi — 1.000 TL Bütçeyle Yayına Alma ve İlk Gelir Rehberi

Bu rehber, Kanıtİzi'ni **en fazla 1.000 TL başlangıç bütçesiyle** gerçek bir
SaaS olarak yayına almanın ve ilk ücretli müşterilere ulaşmanın somut adımlarını
içerir.

## 1. Bütçe Dağılımı (~850–1.000 TL)

| Kalem | Önerilen Seçenek | Tahmini Maliyet |
|---|---|---|
| Alan adı (`.com` / `.com.tr`) | Cloudflare Registrar / yerli kayıt firması | ~350–450 TL / yıl |
| VPS Sunucu (2 vCPU, 2–4 GB RAM, 40 GB SSD) | Hetzner CX22 (~4.5 €) veya yerli SSD VPS | ~180–250 TL / ay |
| HTTPS / TLS Sertifikası | Caddy + Let's Encrypt (`docker-compose.prod.yml`) | **0 TL (Ücretsiz)** |
| DNS + Temel DDoS / WAF | Cloudflare Free | **0 TL (Ücretsiz)** |
| E-posta (SMTP davet & sıfırlama) | Brevo / Resend ücretsiz katman (300/gün) | **0 TL (Ücretsiz)** |
| Ödeme altyapısı (ilk 10 müşteri) | Kurumsal fatura / havale-EFT + `--set-plan` | **0 TL komisyon** |

## 2. 5 Dakikada Canlı Kurulum (Ubuntu VPS)

```bash
# 1. Docker kurulu sunucuda repoyu çekin
git clone <repo-url> kanitizi && cd kanitizi

# 2. Ortam değişkenlerini ayarlayın
export KANITIZI_DOMAIN="kanitizi.alanadiniz.com"
export KANITIZI_SALES_EMAIL="satis@alanadiniz.com"
export KANITIZI_DEFAULT_PLAN="free"

# 3. Başlatın (otomatik HTTPS + HSTS + güvenli container)
docker compose -f docker-compose.prod.yml up -d --build

# 4. Sağlık kontrolü
curl https://kanitizi.alanadiniz.com/readyz
```

## 3. Müşteriyi Pro Plana Geçirme (1 Komut)

Ödeme alındıktan sonra ilgili müşterinin kuruluşunu anında `pro` veya
`enterprise` planına yükseltmek için:

```bash
docker compose -f docker-compose.prod.yml exec kanitizi \
  python webapp.py --data /var/lib/kanitizi --set-plan musteri@sirket.com pro
```

## 4. İlk Gelir Stratejisi (En Hızlı Nakit Akışı)

1. **Hedef kitle:** Otomotiv yan sanayi (ISO 26262 / IATF), medikal cihaz
   üreticileri (IEC 62304 / ISO 14971), savunma/havacılık KOBİ'leri (DO-178C)
   ve bu firmalara hizmet veren **bağımsız kalite danışmanları**.
2. **En hızlı satış kancası (White-Label):** Danışmanlık firmaları kendi
   müşterilerine ön-denetim raporu sunarken kendi firma adlarını (`brand`)
   yazabilmek için **Pro Ekip (1.490 ₺/ay)** planını tek bir müşteri projesinde
   bile amorti eder.
3. **Sürtünmesiz deneme:** Ziyaretçiye kayıt olduktan hemen sonra proje
   ekranındaki **"⚡ Örnek paketle dene"** butonuyla 10 saniyede gerçek bir
   Word + Excel denetim raporu ürettirin; ardından kendi paketlerini yüklesinler.
4. **Haftalık dış yedek:** Sunucudaki `/var/lib/kanitizi/backups/` klasörünü
   `rclone` ile ücretsiz Google Drive / Backblaze B2 / başka bir diske kopyalayın.
