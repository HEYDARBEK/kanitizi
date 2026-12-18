# Kanıtİzi Ürün Kimliği ve Konumlandırma (kanon)

**Sürüm:** 1.0 (2026-10-31) · Bu belge tanıtım sitesinin, sunumların ve
fiyatlandırma önerilerinin tek kaynağıdır. Pazarlama katmanı buradaki
iddia sınırlarını asla aşamaz.

## 1. Ürün tanımı — tek cümle

**Kanıtİzi, mühendislik doküman paketlerini salt-okunur denetleyip her
gereksinimin tasarım–test–kanıt bağlantısıyla kapanıp kapanmadığını
doğrulayan ve release kararına kanıtlı bir kapı kararı (OK / HOLD)
üreten izlenebilirlik denetçisidir.**

Kısa tagline'ler:
- TR: **"Her gereksinimin kanıtı var mı? Kanıtİzi cevaplar."**
- TR (uzun): "İzlenebilirlik denetimi, kanıt bağlantıları ve kalite
  kapısı — paketiniz dokunulmadan, dakikalar içinde."
- EN (gerektiğinde): *Evidence-locked traceability audit.*

## 2. Problem — müşterinin bugünü

Fonksiyonel güvenlik / medikal / havacılık tabi ekipler release
eşiklerinde izlenebilirliği çoğunlukla **elle** doğrular:

- Excel'de izlenebilirlik matrisi (REQ→DES→TEST→EVID) **elle**
  doldurulur; satırlar kaçar, kimse fark etmez.
- Kayıp gereksinim, sarkık test referansı, boş kanıt hücresi
  denetim gününde ortaya çıkar — pahalı gecikme.
- Denetçi/danışman raporu elle yazılır; "nelere dayandın" sorusu
  cevapsız kalır.
- DOORS/Jama/Polarion gibi ağır ALM araçları izlenebilirliği
  *yönetir* — ama küçük tedarikçide yoktur; olanlar da paketin
  dışına kaçan (Word/Excel/e-posta) kanıtları görmez.

## 3. Değer önerisi — üç sütun

1. **Kanıt kapanışı (izlenebilirlik otomasyonu):** 7 deterministik
   kontrol (C1–C7) doküman paketini hiç değiştirmeden tarar; eksik
   registry girdisi, tanımsız referans, boş bağlantı alanı, yinelenen
   id'ler bulgu olur. Her bulgu dosya+satır kanıtıyla gelir.
2. **Kalite kapısı (release gate):** P0 bulgu varsa kapı kararı HOLD.
   `--fail-on-hold` ile CI'da koşar. Release notlarında "hangi
   gereksinimler kapanmadı" listesi kanıtla durur.
3. **Standart profilleri:** 9 uygulanmış izlenebilirlik profili (ISO 26262,
   IEC 62304, DO-178C, ISO/IEC/IEEE 29148, ISO 14971, ISO/SAE 21434,
   IEC 61508, ISO/IEC/IEEE 29119 + generic). Tek denetimde birden çok
   standart birlikte seçilebilir.

**Güven farkı — salt-okunur:** hedef paket asla yazılmaz; koşum öncesi
ve sonrası SHA-256 özeti manifest'a yazılır (`target_readonly_verified`).
Müşteri klasörüne tek bayt girmez. Bu, danışmanlar için satış argümanıdır.

## 4. Konumlandırma — "doküman kontrol aracı" DEĞİL

| | ALM / izlenebilirlik yönetimi (DOORS, Jama, Polarion) | **Kanıtİzi** |
|---|---|---|
| Ne yapar | İzlenebilirliği *yönetir* (süreç zorlar) | İzlenebilirliği *doğrular* (kanıt denetler) |
| Girdi | Her şey araca girer, araçta yaşar | Var olan paketiniz (Word/Excel/Markdown/ReqIF) neyse öyle |
| Kurulum | Haftalar–aylar, lisans + sunucu | Dakikalar, tek Python süreci |
| Değişiklik | Süreci değiştirir | Süreci değiştirmez, rapor üretir |
| Fiyat | Kullanıcı başına ağır | Paket/rapor odaklı hafif |

**Cümle:** "İzlenebilirliği yönetmiyoruz — kanıtlıyoruz. Araçlarınızı
değiştirmeden, paketinizin üzerinden geçip release'e kanıtlı bir OK/HOLD
veriyoruz."

Benzer konumdaki hafif araçlar (lint/静态 checkler) doküman içeriğine
inmez; Kanıtİzi'nin alanı **gereksinim–kanıt grafiğinin kapanışıdır** —
bu odak farkı ayrışmanın çekirdeğidir.

## 5. Hedef müşteri grupları ve kullanım senaryoları

1. **Fonksiyonel güvenlik / kalite ekipleri (tedarikçi).** Otomotiv,
   medikal, havacılık, endüstriyel. Senaryo: release önceği; paket
   yükler, 26262+21434 profilleriyle koşar, P0'ları kapatır, HOLD→OK
   geçişini raporla kanıtlar.
2. **Uyumluluk / süreç danışmanları.** Senaryo: müşteri paketini
   bağımsız denetler, white-label (`--brand`) raporu teslim eder;
   salt-okunur kanıt müşteriye güven verir.
3. **Yazılım ekipleri (release gate).** Senaryo: CI'da
   `--fail-on-hold`; registry kapanışı kırmızı çizgi.

Pilot önceliği: (2) danışmanlar — en hızlı benimseyen, rapor zaten
iş ürünleri; (1) küçük–orta tedarikçi izleme.

## 6. Dürüstlük sınırları (pazarlamanın asla aşamayacağı)

- **Sertifikasyon veya uygunluk garantisi VERİLMEZ.** Kanıtİzi bir
  denetim/danışmanlık aracıdır; standartlara uygunluk beyanı üretmez,
  sertifika yerine geçmez.
- Profiller standart metnini içermez; yalnızca kullanım pratiğinden
  derlenen kimlik kalıpları ve iz alanları (bkz. her YAML'ın lisans
  notu). "Standartların gereksinimlerini denetliyoruz" DEĞİL —
  "sektörün ortak izlenebilirlik pratiğini denetliyoruz".
- Deterministik çekirdeğin bulguları `Verified`; LLM katmanı yalnız
  `Observed` özet üretir — pazarlamada bu ayrım bozulmaz.
- Henüz olmayan özellikler (e-posta, çoklu sunucu ölçekleme, SSO,
  faturalama) tanıtımda "var" gibi gösterilmez; yol haritası diye
  işaretlenir.

## 7. Erişim modeli önerisi (onaysız hiçbiri devreye alınmaz)

- **Community (tek kuruluş, self-host):** ücretsiz; tek sunucu, tek
  veri kökü, topluluk desteği. Görünürlük ve güven inşası için.
- **Pilot Program (sınırlı süre):** seçili müşterilere yakın destek +
  profil özelleştirme; karşılığında vaka çalışması ve referans.
- **Professional (yıllık, self-host):** organizasyon sınırsız koşum,
  yedek/geri yükleme, denetim kaydı, öncelikli destek. Sunucu
  müşteride kalır — veri sahipliği satış argümanı.
- **Danışman Paketi (koltuk başına):** white-label rapor, çoklu
  organizasyon, rapor başına fiyat seçeneği.
- Fiyat rakamları bu aşamada yayınlanmaz (pilot öncesi); sitede
  "pilot programına başvur" CTA'sı kullanılır.
- Lisans hukuku (kapalı çekirdek mi, açık çekirdek+ticari modül mü)
  hukuk danışmanı onayıyla kararlaştırılacak; site bunu iddia etmez.

## 8. Ses ve ton

Kısa, kanıtlı, iddiayı sayıya ve dosyaya bağlayan dil. Abartısız.
"Yapay zekâ denetimi" değil — "deterministik denetim + kanıtlı bulgu".
Türkçe birincil; İngilizce ikincil (ürün terimleri korunur: registry,
gate, HOLD/OK).

## 9. Görsel kimlik

- **Ad/_logo:** Kanıtİzi — nodal iz zinciri (gereksinim→tasarım→test→
  kanıt düğümleri, son düğüm onay). SVG, tek renk + vurgu.
- **Palet:** Gece mavisi `#0d2b3e` (zemin/koyu bloklar), teal
  `#0e9384` (vurgu/CTA), kağıt `#f7f9fa` (zemin), mürekkep `#16232e`
  (metin). Durum renkleri: OK `#1e8449`, HOLD `#c0392b`, P1 `#d35400`,
  P2 `#b7950b`.
- **Tipografi:** sistem yığını (harici font yüklenmez — offline
  çalışma ilkesi). Başlıklar ağır (700–800), gövde normal.
- **Fotoğraf yok, illüstrasyon yok:** ürünün kendi ekranları ve rapor
  çıktıları tek görsel kaynağı (dürüst gösterim).

## 10. Kanıt materyalleri envanteri

- Tanıtım sitesi: `site/index.html` (statik, self-host edilebilir).
- Örnek denetim raporu: `site/assets/sample-report.html` (gerçek
  koşumdan; HOLD'lu, P0 bulgulu).
- Ekran galerisi: `site/assets/img/*.png` (canlı üründen).
- Kullanım kılavuzu: `docs/USER-GUIDE.md`.
- Pilot sunumu: `docs/PILOT-PITCH.md` + demo betiği `docs/DEMO-SCRIPT.md`.
