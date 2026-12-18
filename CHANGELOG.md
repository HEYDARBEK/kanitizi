# Kanıtİzi Değişim Günlüğü

## 4.4.4 (2026-11-04) — Pilot doğrulama ve sürüm tutarlılığı

- Canlı pilot sonrası health/readiness smoke-check aracı eklendi.
- CI tetikleme kapsamı ve release gate doğrulamaları güçlendirildi.
- Docker veri kökü ve readiness healthcheck davranışı doğrulandı.

## 4.4.3 (2026-11-04) — Pilot teslimatı ve iletişim sertleştirmesi

- Pilot Docker/Compose dağıtımı, non-root/read-only container ve healthcheck
  ile paketlendi; CI container build kapısı eklendi.
- Opsiyonel SMTP ile davet ve parola sıfırlama teslimi eklendi; SMTP yoksa
  güvenli ekran fallback’i korunuyor.
- Veri koruma sözleşmesi ve release gate kapsamı genişletildi.

## 4.4.2 (2026-11-04) — Ürünleştirme ve doğrulanabilirlik sertleştirmesi

- Paket sürümü README, `pyproject.toml` ve ürün hazırlık sözleşmesinde
  4.4.2 olarak eşitlendi.
- Windows CP1254/CP850 konsollarında değerlendirme aracının Unicode çıktı
  nedeniyle çökmesi giderildi; CI çıktısı ASCII uyumlu hale getirildi.
- CI workflow artık sahte repository placeholder'ı kullanmadan mevcut
  checkout üzerinden bağımlılık, pytest, ground-truth ve audit adımlarını
  çalıştırıyor.
- Ürün hazırlık sözleşmesi ve güvenlik politikası eklendi.

## 4.4.1 (2026-11-03) — Pilot öncesi UI düzeltmeleri

**Mobil (≤860px):** nav `flex-wrap` ile satırlara bölünür (390px'te yatay
taşma sıfır — gerçek Chrome'da ölçüldü); `.grid-2` tek kolona iner; geniş
tablolar `overflow-x:auto` kart kapsayıcısında kaydırılır.

**Kontrast (WCAG AA):** INCOMPLETE rozeti `#b9770e` → `#8a6a00` (beyaz
metinle 5.2:1); nav'daki ghost "Çıkış" butonu `#0b7568` → `#cfe6e2`
(~11:1). Alpha-aware tarayıcı içi tarama: kritik sayfalarda 4.5 altı kalmadı.

**Erişilebilirlik:** flash hataları `role="alert"`, bilgi mesajları
`aria-live="polite"`; tutarlı `:focus-visible`; karar rozetleri renk +
ikon (⛔/✓/⚠) + Türkçe açıklama ile ayırt edilir.

**Rapor UX:** D18/T1/D19 iç kodları ana rapor yüzeyinden kaldırıldı;
yönetici özeti 5 bloklu yapıya geçti (karar → gerekçe → bulgu sayısı →
öncelikli bulgu → kapsam); rapor başlıkları hedef paket adını taşır, koşum
kimliği meta tablosunda; CLI manifesti mutlak yol yerine hedef dizin adını
yazar; "Bilinen sınırlamalar" müşteri odaklı 6 maddeye indi; LLM özet
prompt'u aynı 5 bloklu yapıyı ister.

## 4.4.0 (2026-10-31)

**Değerlendirilebilirlik dalgası — yanlış OK'nun önlenmesi.**
Kural: OK yalnız gerçekten tamamlanmış ve kapsam koşullarını karşılamış
denetimlerde kullanılır. Motor C1–C7'nin bulgu ÜRETİMİ değişmedi
(bulgu seti v4.3 ile birebir aynı — evaluate F1 = 1.00 korundu);
değişen şey karardır:

- **Yeni kapı kararı: INCOMPLETE** (HOLD > INCOMPLETE > OK önceliği).
  Tetikleyiciler (deterministik, salt-okunur hesap, bulgu üretmez):
  - `profile_not_applicable` — seçili üye profilin gereksinim önekleri
    pakette hiçbir gereksinimle eşleşmedi (v4.3'te sessiz OK + yalnız
    orphan P2); çoklu seçimde uygulanamayan her profil gerekçede adıyla
    belirtilir.
  - `missing_link_column` — profilin zorunlu kıldığı iz kolonu
    registry'de hiç yok; kapanış o alan için doğrulanamaz (v4.3'te
    sessiz geçiş; "İkinci dalga adayı" notu kapanmıştır). Kolon VAR
    ama değer boş olan durum eski davranışında kalır: P2 uyarı bulgusu,
    karar değişmez.
  - `check_error` — bir kontrol teknik hata ile çalıştırılamadı
    (v4.3'te findings boşsa OK dönebilirdi).
- **Gerekçeler her yerde tutarlı:** `run_manifest.json` →
  `incomplete_reasons` (kod/mesaj/profil/alan); rapor.md'ye
  "Değerlendirilemedi — nedenler" bölümü; report.html'e turuncu
  verdict rozeti + gerekçe kutusu; Web run rozeti; serve.py UI;
  şablon yönetici özeti INCOMPLETE'i açıklar.
- **CLI:** `--fail-on-hold` artık INCOMPLETE'ta da çıkış kodu 1 verir
  (DİKKAT — davranış değişikliği: bu koşullar v4.3'te çıkış 0
  üretiyordu); INCOMPLETE koşumlarında gerekçeler konsola yazılır.
- **Kapsam kuralı:** değerlendirilebilirlik yalnız C5 seçili
  koşumlarda hesaplanır — bilinçli check alt kümesi koşan kullanıcı
  bilinçli kısmi denetim yapmıştır. `--req-prefixes` override'ında
  uygulanabilirlik override listesiyle ölçülür.
- **Test bağımsızlığı (kullanıcı talebi 5):** yeni
  tests/fixtures/v44/* paketleri elle yazıldı; beklenen sonuçlar
  koşum çıktısından türetilmedi. Mevcut GT envanteri denetlendi:
  eval/blueprint.json döngüseldir AMA kendini "REGRESYON GÖSTERGESİ,
  doğruluk GT'si DEĞİL" olarak beyan eder; doğruluk GT'leri
  (customer/reqif/validation) kusur tohumlayıcı koddan ve koşumdan
  önce yazılmış ground_truth.md'den türer — döngüsel doğrulama yok,
  F1 = 1.00 tüm paketlerde.
- **Yeni testler:** tests/test_evaluability.py (13 test: RED→GREEN
  süreciyle) + Web E2E INCOMPLETE koşumu + 4 mevcut test yeni
  davranışa güncellendi (eski 'sessiz OK' kilitleri). 167 test.
- **Doğrulanmış davranış kapıları:** Blueprint referans koşumu
  (verdict HOLD, 8 bulgu, gerekçe yok — değişmedi); validation
  01_clean_complete OK/0 bulgu (temiz paket reddedilmedi);
  demo paketleri: iso26262 HOLD (değişmedi), generic HOLD + 2
  missing_link_column gerekçesi (karar değişmedi, not düştü).

## 4.3.2 (2026-10-31)

**Kalite dalgası — katalog dürüstlüğü, bulgu atfı, tam FP/FN matrisi.**
Motor C1–C7 ve geriye dönük uyum DEĞİŞMEDİ (generic koşumların rapor
çıktısı birebir aynıdır; testle kilitli):

- **Katalog sayıları düzeltildi:** gerçek sayılar 32 standart =
  9 profil + 20 yapısal alt küme + 3 yol haritasında (önceki
  CHANGELOG/site "30 = 9+18+3" diyordu — yanlıştı; kesin sayıları
  assert eden test eklendi).
- **"Tam destek" ifadesi netleştirildi:** kodlar korunurken
  (full/partial/planned, API uyumu) görünen etiketler açıklayıcı
  yapıldı: "İzlenebilirlik profili" / "Yapısal alt küme" /
  "Yol haritasında". LEVEL_LABELS her seviyenin anlamını ve sınırını
  taşır ("standardın tamamının uygunluk değerlendirmesi DEĞİLDİR").
- **Katalog-YAML ayrışması imkânsızlaştırıldı:** catalog() 'full'
  kayıtların source/note/verified/coverage alanlarını YAML'dan
  dinamik türetir; katalogda artık her profil için resmî yayıncı
  kaynağı, doğrulama tarihi ve "denetler/denetlemez" kapsamı var.
- **Bulgu → profil atfı:** her rapor artık her bulgunun hangi
  seçili profil(ler)in kuralından geldiğini gösterir ("İlişkili
  profil: …" / "profil-bağımsız motor kuralı") + "Denetim kapsamı
  ve sınırlar" bölümü (profil başına künye, kimlik kalıpları,
  zorunlu iz alanları, uygunluk-değildir ibaresi). Motor değil,
  raporlama katmanı genişletildi; write_reports'a opsiyonel
  profile_context parametresi (None → eski çıktı).
- **Tam örnek paket matrisi:** 8 profil × (temiz sample + kasıtlı
  bozuk varyant) = 16 paket (eval/pkgs). Yanlış pozitif ölçümü:
  8/8 temiz paket 0 bulgu; yanlış negatif ölçümü: 8/8 bozuk pakette
  eksik girdi P0/HOLD bulunur.
- **Web /standards sayfası:** tüm roller için standart kataloğu —
  seviye açıklamaları, denetim kapsamı, kaynaklar, dürüstlük bandı;
  nav'da "Standartlar" linki.
- **CLI:** --list-standards artık seviye anlamlarını ve kaynak
  sütununu basar + sertifikasyon-garanti-yoktur notu.
- **Site:** sayılar ve "Tam destekli" başlığı düzeltildi.
- **Bulunan ve düzeltilen paket hataları:** iso26262 örneğinde HAZ
  öneki profilde gereksinim sayılmadığından orphan P2 üretiyordu
  (tehlike kayıtları HARA dokümanında kalıyor, registry dışı);
  do178c örneğinde paylaşılan TEST/EVID/VER id'leri C6 P2 üretiyordu;
  iso26262 registry status satırı YAML katlaması hatası veriyordu.

## 4.3.1 (2026-10-31)

**Standart kataloğu ve genişletilebilir profil sistemi** — motor C1–C7
satır satır aynı; tamamı stdlib; geriye dönük tam uyum (eski preset
adları ve API'lar değişmedi):

- **Profil mimarisi (presets.py):** Preset sınıfı standart üstverisiyle
  genişletildi (standards: kod/baskı/yıl/yayıncı/kaynak/lisans notu,
  support_level, evidence_expectations, check_mapping). Eski YAML'lar
  yeni alanlar olmadan da yüklenir.
- **Çoklu profil seçimi:** `--preset 'iso26262,iec62304'` (virgül ya da
  '+') — önekler ve zorunlu bağlantı alanları BİRLEŞİM alınır (katı
  taraf); Web koşum formunda çoklu select; manifest birleşik adı taşır.
- **5 yeni tam destekli profil:** ISO/IEC/IEEE 29148 (gereksinim
  mühendisliği), ISO 14971 (medikal risk), ISO/SAE 21434 (otomotiv
  siber güvenlik), IEC 61508 (E/E/PE fonksiyonel güvenlik),
  ISO/IEC/IEEE 29119 (yazılım testi). Eski 3 profile (26262/62304/
  178C) üstveri eklendi.
- **Standart kataloğu:** 32 standart sürüm/kaynak/gerekçe kayıtlı —
  9 izlenebilirlik profili, 20 yapısal alt küme (2. dalga), 3 yol
  haritasında. `--list-standards` CLI komutu. Sürüm ve kaynak URL'leri
  resmî yayıncı sayfalarından doğrulandı (ISO/IEC web mağazası,
  2026-10-31).
- **Lisans disiplini:** profiller standart metnini/madde numaralarını
  içermez; yalnızca yaygın kullanım pratiğinden derlenen kimlik kalıpları
  ve izlenebilirlik alan adları. Her YAML'da lisans notu.
- **Örnek paketler:** her yeni profil için temiz örnek doküman paketi
  (eval/pkgs/*-sample, OK üretir) + kasıtlı eksik varyant (29148-broken,
  HOLD+P0 üretir).
- **Testler:** tests/test_profiles.py — 26 test (yükleme, üstveri,
  birleşim, katalog, gerçek koşum, CLI, Web E2E çoklu seçim).
  Toplam 142/142.
- **Bilinen motor davranışları (değiştirilmedi):** profil pakette hiç
  gereksinim tanımıyorsa OK verir (registry id'leri P2 orphan uyarısı
  üretir); zorunlu bağlantı alanı registry'de sütun olarak yoksa sessiz
  geçer ('boş' sayılmaz) — ikisi de ikinci dalga iyileştirme adayı.

## 4.2.0 (2026-10-31)

**Kontrollü pilot için operasyonel hazırlık** — motor ve v4.1 güvenlik
durusu DEĞİŞMEDİ; tamamı stdlib:

- **Yedekleme (web/backup.py):** `VACUUM INTO` ile tutarlı SQLite kopyası
  + orgs/ ağacı + dosya başına SHA-256 manifest'i tek zip'te; açılışta ve
  aralıklı otomatik yedek (daemon thread), son N yedek tutulur.
  Geri yükleme önce bütünlüğü doğrular, dolu hedefe yazmayı reddeder,
  eski mutlak storage_path kayıtlarını hedef köke uyarlar.
- **Silme politikası:** koşum/paket/proje silme owner'a özgü, fiziksel ve
  denetim kayıtlı; koşumlu paket / paketli proje silinemez; silme yolu
  orgs/ altına hapsedilir (delete_tree_safely).
- **Kullanıcı yönetimi:** org-içi davet (24 saat, e-posta eşleşmeli, tek
  kullanımlık, token DB'de hash'li) ve owner/member rol yönetimi;
  parola sıfırlama tek kullanımlık 30 dk bağlantıyla (owner arayüzü veya
  `webapp.py --reset-password` operatör aracı; e-posta gönderimi YOK —
  yol haritası). Parola değişince tüm oturumlar düşer.
- **Kuyruk dayanıklılığı:** watchdog — 30 dk aşan 'running' koşumları
  hataya çevirir (işçinin koşullu yazımıyla çakışmaz); 'Yeniden dene'
  akışı (retry) hatalı koşumu yeniden kuyruğa alır.
- **Denetim kaydı:** audit_log tablosu + owner için /audit-log sayfası
  (giriş, yükleme, koşum, silme, davet, rol, parola olayları; satırlar
  silinemez, içeriğe değil kimliklere yazılır).
- **Kaynak yönetimi:** orgs/ kotası (--quota-gb, aşınca yükleme/koşum
  507), disk doluluğu uyarısı (%90 / <512 MB), paketler artık veri
  köküne GÖRELİ yolla saklanır (geri yükleme taşınabilirliği).
- **Dağıtıma hazırlık:** `--behind-proxy` (Secure çerez + XFF istemci
  IP'si), oturum gerektirmeyen /healthz sondası, docs/DEPLOYMENT.md
  (ters vekil, süreç yönetimi, yedek/geri yükleme prosedürü, pilot
  kontrol listesi).
- Testler: 103 → 116 (+13): yedek/geri yükleme bütünlüğü GERÇEK dosya
  sistemiyle roundtrip, bozuk yedek reddi, dolu hedefe reddi, davet/
  sıfırlama/rol akışları, silme politikası + audit, watchdog, retry,
  kota 507, healthz, proxy modu (Secure çerez http'de gönderilmez,
  XFF ayrı IP bucket'ı).

## 4.1.0 (2026-10-31)

**Pilot öncesi güvenlik sertleştirme** — kod denetimi (saldırgan gözüyle)
sonucunda bulunan ve düzeltilen açıklar; motor ve arayüz davranışı korundu:

- Oturum belirteçleri DB'de artık SHA-256 özetiyle saklanır (veritabanı
  sızıntısında çerezler geçersiz). PBKDF2 iterasyonu 240k → 600k
  (OWASP 2023). Bilinmeyen e-postada giriş süresi sahte PBKDF2 ile
  eşitlenir (kullanıcı sayımı / timing).
- Content-Length zehirlenmesi: negatif veya sayısal olmayan değerler
  artık 400 döner (önce `read(-1)` ile iş parçacığı sonsuz bloklanırdı);
  soket zaman aşımı 120 s (slowloris'e karşı).
- 500 sayfaları istisna ayrıntısını (iç yol/SQL) sızdırmaz: ayrıntı
  sunucu kaydına, kullanıcıya iz kodu döner.
- Yeniden başlatma kurtarması: bellek-içi kuyruk boşaldığından eski
  queued/running koşumlar açılışta hataya çevrilir (arayüz sonsuz
  'çalışıyor' göstermez).
- Kayıt uç noktasına IP hız sınırı (toplu sahte organizasyon açılmasına
  karşı); kimlik doğrulamalı yanıtlarda Cache-Control: no-store (raporlar
  tarayıcı önbelleğine düşmez).
- Yükleme sertleştirmesi: Windows ayrılmış aygıt adları (CON, COM1…),
  sondaki nokta içeren adlar reddedilir; zip üyesi okuma-sonrası boyut
  doğrulaması (merkez dizin beyanı yanıltıcısına karşı derinlik).
- Testler: 90 → 103 (+13 güvenlik testi; gerçek soketle CL zehirlenmesi,
  oturum-hash, restart kurtarması, 500 sızıntısı, kayıt limiti, dosya adı
  sertleştirmesi).

## 4.0.0 (2026-10-30)

**Web uygulaması MVP** — localhost aracından çok kullanıcılı ürüne
dönüşümün ilk adımı (denetim motoru DEĞİŞMEDİ):

- webapp.py + web/ paketi: kayıt/giriş (PBKDF2-SHA256, sunucu tarafı
  oturumlar, HttpOnly+SameSite=Strict), organizasyon bazlı veri ayrımı
  (tüm sorgular org-scoped), proje yönetimi, zip/çoklu dosya yükleme,
  arka plan denetim kuyruğu (2 işçi), koşum durumu yoklaması, bulgu
  filtreleme (öncelik/kontrol/önem/metin), rapor/manifest/bulgu/taslak
  indirme + çalışma anı ZIP arşivi, white-label marka, karşılaştırmalı
  koşum. Tamamı stdlib (SQLite, ThreadingHTTPServer, elle
  multipart — cgi modülü 3.13+'ta yok).
- Güvenlik: zip-slip ve sembolik bağlantı reddi, yükleme boyut sınırları
  (dosya 50 MB / toplam 200 MB / 2000 üye / gövde 150 MB), giriş hız
  sınırı, POST Origin kontrolü, CSP + nosniff başlıkları, rapor dosya
  adı beyaz listesi.
- Gizlilik: run_audit'a target_label parametresi — web raporlarında
  sunucu dosya yolu yerine paket görüntü adı; kayıt taslağı yolu raporda
  artık yalnız dosya adı; web koşumlarında LLM özeti kapalı (müşteri
  verisi dış servise gitmez).
- Lisanslamaya hazır: organizations.plan alanı ('pilot'); ödeme akışı
  bilinçli olarak YOK.
- F1 bağımsızlık düzeltmesi: eval GT'leri seeder/belge kaynaklı kusur
  listelerinden id-bazlı yeniden yazıldı; bilgi amaçlı bulgular
  doğruluk ölçümünden çıkarıldı (defects_only); Blueprint GT'si
  'regression' olarak ayrıldı (doğruluk iddiasında kullanılmaz).
  Bu düzeltme gruplu bulgu (tek bulgu çok id) eşleştirme hatasını da
  açığa çıkardı ve giderdi.
- Testler: 90 (Web MVP için +20: multipart, auth, storage saldırıları,
  tam HTTP uçtan uca akış, org ayrımı, hız sınırı, origin, CSP).

## 3.1.0 (2026-10-30)

**v4 sertleştirme** — dış incelemeden gelen maddeler + genel gözden geçirme:

- Bağımlılık dürüstlüğü: requirements.txt + pyproject.toml (PyYAML,
  jsonschema); eksik paket → kurulum talimatlı bulgu, çökme yok
  (kanitizi/_deps.py). README'deki "sıfır pip" iddiası düzeltildi.
- Durum semantiği: pass/warn/fail/error/skipped — seçilmeyen check'ler
  raporda "atlandı" olarak görünür; raporlarda gösterge eklendi.
- --draft-registry, C5 seçilmemişse C5'i otomatik ekler (rapor ve taslak
  tutarlılığı; manifest + raporda belirtilir).
- Değerlendirme altyapısı: kanitizi/evalharness.py + tools/evaluate.py +
  eval/*.json ground truth — precision/recall/F1, CI eşiği --min-f1.
- Ayrıştırma güvenliği: DTD/ENTITY reddi (XML bombası), 100 MB dosya /
  200 MB zip üyesi sınırları, csv.Error yakalama; kilitli/bozuk kaynak
  dosyalar C1 bulgusuna dönüşer (sessiz başarısızlık yok).
- Maskeleme: bulgu metin/kanıtındaki parola/token/anahtar değerleri
  ***REDACTED*** (deterministik, A2 korunur).
- Windows dayanıklılığı: kilitli dosyada hash yeniden deneme + deterministik
  işaretleyici; test sunucusu teardown'da server_close + thread.join +
  ignore_cleanup_errors.
- Web: /draft/<run_id> taslak görüntüleyici, koşum tablosunda tam HTML
  kaçışlaması, CLI --version.
- Testler: 68 (v4 için +24). Tüm GT paketlerinde P=R=F1=1.00.

## 3.0.0 (2026-10-30)

**v2 özellikleri:**
- Kayıt taslağı üretici: `--draft-registry` — eksik gereksinimler için
  önerilen registry girdileri; T1 insan onayı başlığıyla YALNIZCA koşum
  çıktısına yazılır, hedef pakete asla dokunulmaz (D19).
- ReqIF ithalatı: `.reqif` dosyaları (OMG ReqIF XML — DOORS/Jama dışa
  aktarımları) gereksinim kaynağı olarak taranır; SPEC-OBJECT başına
  satır çıkarımı.
- Koşum karşılaştırma: `--compare <RUN_ID>` — önceki koşuma göre yeni /
  çözülen / değişmeyen bulgu farkı rapor ve manifesta yazılır.
- CI desteği: `--fail-on-hold` (HOLD → çıkış kodu 1) +
  `.github/workflows/audit.yml` örnek iş akışı.

**v3 özellikleri:**
- White-label: `--brand "X Danışmanlık"` — raporda "Hazırlayan" etiketi;
  web arayüzünde form alanı.
- Web arayüzünde P0 seyri görünümü (hedef başına, eski→yeni).

Kapsam dışı (bilinçli): e-posta tetikleme (dış SMTP hesabı gerektirir),
ekip aboneliği (merkezi sunucu gerektirir — yerel araç için anlamsız).

## 2.0.0

Planlanmış ara sürüm — 3.0.0 ile birlikte tek seferde teslim edildi.

## 1.5.0 (2026-10-29)

- Çok biçimli destek: .docx / .xlsx / .csv gereksinim dokümanları ve
  tablo tabanlı izlenebilirlik matrisleri (YAML yanında).
- Ön ayarlar: generic / iso26262 / iec62304 / do178c (+ özel YAML).
- ID şeması algılama, `--req-prefixes` geçersiz kılma.
- Web arayüzü (serve.py), koşum dizini (output/index.html).
- Düzeltmeler: xlsx seyrek-hücre sütun kayması (kritik), C4 kod bloğu
  yanlış-pozitifleri, C7'nin docx/Türkçe kapsamı, manifest'te ön ayar.

## 1.0.0 (2026-10-29)

- İlk çalışan sürüm: 7 deterministik check, kural tabanlı triaj,
  opsiyonel LLM özeti (Observed), D18 teslim manifestı, read-only
  SHA-256 kanıtı, çökme izolasyonu, 35 test.
