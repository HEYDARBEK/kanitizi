# Kanıtİzi — Kanıtlı İzlenebilirlik Denetçisi

**Sürüm:** 4.4.4 · **Durum:** Web uygulaması + CLI, standart profil
kataloğu — kontrollü pilot aşaması

Tek-ajanlı, **salt-okunur** dokümantasyon paketi denetim aracı. "Agentic AI
System Blueprint" mühendislik disiplininden türetilmiştir: her bulgu kanıtlı,
her iddia seviyelidir (`Verified`/`Observed`), her koşum bir D18 teslim
manifestı üretir. Ticari yön: izlenebilirlik denetimi pazarı (ISO 26262 /
IEC 62304 / DO-178C / 29148 / 14971 / 21434 / 61508 / 29119 tabi tedarikçiler
ve danışmanlar) için çekirdek.

**Minimal bağımlılık** — çekirdek Python stdlib; ofis ayrıştırma
(.docx/.xlsx/.reqif, zipfile + ElementTree) tamamen stdlib. Yalnızca iki
hafif paket gerekir: `pip install -r requirements.txt`
(PyYAML + jsonschema; `pyproject.toml` ile kurulabilir). Paket eksikse
araç çökmez — ilgili check kurulum talimatı içeren bulgu üretir.

## Kullanım

```bash
# Web uygulaması (çok kullanıcılı kontrollü pilot — kayıt/giriş/proje/yükleme/koşum)
python webapp.py                    # http://127.0.0.1:8780
python webapp.py --version          # web servis sürümü

# Tek-kerelik yerel arayüz (oturumsuz, hızlı)
python serve.py                     # http://127.0.0.1:8765

# CLI
python run.py --target "C:/.../Agentic AI System Blueprint" --out output
python run.py --target demo/customer-package --preset iso26262

# Seçenekler
python run.py --target <paket> --no-llm          # yalnız deterministik çekirdek
python run.py --target <paket> --checks C5,C6    # check alt kümesi
python run.py --target <paket> --req-prefixes REQ,SAF   # önek geçersiz kılma
python run.py --target <paket> --draft-registry  # v2: T1 onaylı kayıt taslağı
python run.py --target <paket> --compare <RUN_ID>   # v2: yeni/çözülen bulgu farkı
python run.py --target <paket> --brand "ACME Danışmanlık" --fail-on-hold  # v3 + CI
```

Opsiyonel LLM özeti için ortam değişkenleri: `KANITIZI_LLM_BASE_URL`,
`KANITIZI_LLM_API_KEY`, `KANITIZI_LLM_MODEL`, `KANITIZI_LLM_TIMEOUT`.
LLM yoksa ya da hata verirse şablon özetine düşer (düşme sebebi
manifest'e yazılır); **bulgu kümesi asla etkilenmez**.

## Kontroller

| Check | Ad | Kural kaynağı (validation-protocol §1) |
|---|---|---|
| C1 | yaml_parse_contract | YAML parse + sözleşme alanları + komut referans kapanışı |
| C2 | schema_validate | JSON Schema geçerliliği + pozitif/negatif kontrol zarfları |
| C3 | xref_docs_closure | D-doküman çapraz referans kapanışı |
| C4 | link_check | Markdown yerel link bütünlüğü (kod blokları hariç) |
| C5 | traceability_closure | Gereksinim → registry izlenebilirlik kapanışı (release blocker) |
| C6 | id_uniqueness | Yinelenen/sarkık (dangling) id denetimi |
| C7 | header_meta | Version/Status başlık beyanları (md/txt/**docx**, Sürüm/Durum dahil) |

## Çok biçimli destek

- **Gereksinim dokümanları:** .md, .txt, **.docx** (paragraf + tablo),
  **.reqif** (OMG ReqIF XML — DOORS/Jama dışa aktarımları)
- **Kayıt/izlenebilirlik matrisi:** YAML **veya** .csv / **.xlsx**
  (başlıkta `ID`/`Requirement` sütunu aranır; Design/Test/Evidence
  başlıkları eş-anlamlılarla eşlenir)
- **Ön ayarlar:** `generic` (varsayılan), `iso26262`, `iec62304`,
  `do178c` — hangi öneklerin gereksinim sayıldığını ve hangi bağlantı
  alanlarının zorunlu olduğunu belirler; `--preset <yaml-yolu>` ile
  özel ön ayar
- **ID şeması algılama:** müşteri `REQ-100`/`SAF-01` yazıyorsa paketin
  kendi düzeni raporlanır (bilgi amaçlı)

## v2 özellikleri

- **Kayıt taslağı üretici** (`--draft-registry`): eksik gereksinimler için
  önerilen registry girdileri. **T1 disiplini (D19):** taslak yalnızca koşum
  çıktı klasörüne yazılır — araç hedef pakete hiçbir koşulda yazmaz;
  uygulama kayıtlı insan onayı ile elle yapılır.
- **ReqIF ithalatı:** DOORS/Jama dünyasından `.reqif` dışa aktarımları
  gereksinim kaynağı olarak taranır (SPEC-OBJECT başına satır).
- **Koşum karşılaştırma** (`--compare <RUN_ID>`): önceki koşuma göre
  yeni / çözülen / değişmeyen bulgu farkı — regresyon takibi.
- **CI desteği:** `--fail-on-hold` (kapı kararı HOLD **veya**
  INCOMPLETE → çıkış kodu 1) ve `.github/workflows/audit.yml` örnek iş
  akışı.
- **Değerlendirilebilirlik kararı (v4.4):** kapı kararı yalnız
  gerçekten tamamlanmış denetimlerde **OK** olur. Profil önekleri
  pakette hiç eşleşmediğinde, zorunlu iz kolonu registry'de hiç
  yokken veya bir kontrol teknik hata verdiğinde karar
  **INCOMPLETE**'tir — sessizce OK üretilmez; gerekçeler
  `run_manifest.json` içinde `incomplete_reasons` olarak taşınır ve
  raporlarda "Değerlendirilemedi" bölümünde listelenir.

## v3 özellikleri

- **White-label** (`--brand "X Danışmanlık"`): raporda "Hazırlayan"
  etiketi; web arayüzünde form alanı.
- **P0 seyri görünümü:** web arayüzünde hedef başına P0 gelişimi
  (eski → yeni) — danışmanın müşteri paketindeki iyileşmeyi göstermesi için.

## Web uygulaması (kontrollü pilot)

`python webapp.py` — kayıt/giriş, organizasyon bazlı veri ayrımı, proje
yönetimi, zip/çoklu dosya yükleme, arka planda denetim koşumu, bulgu
filtreleme, rapor indirme. Yalnız stdlib (SQLite, PBKDF2, oturumlar);
denetim motoru CLI ile aynı.

- **Kimlik:** kayıt = organizasyon + sahip kullanıcı; PBKDF2-SHA256
  parola, sunucu tarafı oturum (HttpOnly, SameSite=Strict), giriş hız
  sınırı (IP başına 5 hata → 5 dk kilit), POST Origin kontrolü.
- **Güvenli yükleme:** zip-slip reddi, sembolik bağlantı reddi, dosya
  50 MB / toplam 200 MB / 2000 üye sınırları, gövde sınırı 150 MB.
- **Gizlilik:** raporlarda sunucu dosya yolu yerine paket görüntü adı
  (`target_label`); web koşumlarında LLM özeti kapalı (müşteri verisi
  dış servise gitmez — şablon özeti kullanılır).
- **Bulgu görünümü:** öncelik/kontrol/önem/metin filtreleri (istemci
  tarafı, findings.jsonl üzerinden); koşumlar arası karşılaştırma
  (önceki koşum seçilerek).
- **Lisanslamaya hazır:** organizations.plan alanı (varsayılan
  'pilot'); ödeme akışı bilinçli olarak yok.
- Veriler `data/` altında (gitignore): SQLite + org bazlı paket/koşum
  klasörleri. Yalnız 127.0.0.1'e bağlanır — genel erişim (HTTPS, ters
  vekil, yedekleme) pilot öncesi ayrı karardır.

## v4 sertleştirme (CLI/rapor katmanı)

- **Durum semantiği:** her check ortalama tabloda beş durumla gösterilir —
  ✅ geçti (bulgu yok), ⚠️ uyarı (yalnız uyarı/bilgi), ❌ bulgu (hata var),
  💥 kontrol hatası (check çöktü, koşum sürdü), ⏭️ atlandı (bu koşumda
  seçilmedi). Raporlarda gösterge ile açıklanır.
- **Taslak/C5 tutarlılığı:** `--draft-registry`, C5 seçilmemişse C5'i
  otomatik ekler — taslak daima aynı rapordaki C5 bulgularıyla tutarlıdır.
- **Değerlendirme altyapısı:** `python tools/evaluate.py` ground truth
  (eval/*.json) ile gerçek bulguları karşılaştırıp precision / recall / F1
  üretir; F1 eşiğin altındaysa çıkış kodu 1 (CI eşiği: `--min-f1`).
- **Ayrıştırma güvenliği:** DTD/varlık tanımı içeren XML reddi (XML
  bombası koruması), dosya (100 MB) ve zip üyesi (200 MB) boyut sınırları,
  csv hata yakalama; kilitli/bozuk dosya C1 bulgusuna dönüşür (sessiz
  başarısızlık yok).
- **Maskeleme:** bulgu metin/kanıt alanlarındaki parola/token/anahtar
  değerleri `***REDACTED***` ile maskelenir (deterministik — tekrarlanabilirlik
  bozulmaz).
- **Dayanıklılık:** Windows kilitli dosya hash toleransı, PyYAML/jsonschema
  eksikse kurulum talimatlı bulgu (çökme yok), `--version` bayrağı, web
  arayüzünde `/draft/<run_id>` taslak görüntüleyici ve HTML kaçışlaması.

## Mimari

```
keşif (discovery.py) → hash öncesi (hashutil.py) → 7 deterministik check
→ deterministik triaj (agent.py: öncelik + iddia seviyesi)
→ opsiyonel LLM özeti (her zaman Observed)
→ hash sonrası (read-only kanıtı) → rapor (render.py) + findings.jsonl
+ run_manifest.json → output/<run_id>/ (+ index.html)
```

Ofis ayrıştırıcı (`office.py`) ve üretici (`officegen.py`, yalnız test/demo)
adaptör katmanında yaşar; çekirdek check'ler dosya biçiminden bağımsızdır
(D01 §5.11). xlsx okuyucu sütun konumunu hücre `r` referansından çözer —
seyrek satırlarda kayma olmaz (regresyon testli).

İlkeler: model çıktısı güvenilmez girdidir (öncelik ataması kural tabanlı);
bir check çökerse koşum devam eder; hedef pakete asla yazılmaz (koşum
öncesi/sonrası SHA-256 özeti ile kanıtlanır).

## Testler

```bash
python -m pytest -q                        # çekirdek + web testleri
python tools/evaluate.py                   # ground-truth P/R/F1
python tools/release_check.py              # sürüm/paketleme release gate
```

Kapsam: A1 birim (bilinen-doğru/hatalı fixture), A2 tekrarlanabilirlik,
A3 read-only hash kanıtı, A6 çökme izolasyonu, ofis ayrıştırıcı birim
testleri, seyrek-xlsx sütun hizası regresyonu, csv/xlsx matris senaryoları,
ön ayar yükleyici, web arayüzü duman testi; v2/v3: kayıt taslağı (T1 +
hedefe yazılmama kanıtı), ReqIF kapanışı ve uçtan uca, karşılaştırma
farkları, CI çıkış kodu, marka etiketi; v4: durum semantiği (warn/skipped),
taslak-C5 otomatik ekleme, bağımlılık guard'ları, DTD/boyut/csv
sertleştirmesi, maskeleme, kilitli dosya toleransı, değerlendirme
 altyapısı birim testleri, `--version`, taslak uç noktası; kontrollü pilot web uygulaması:
multipart ayrıştırıcı (ikili içerik), kimlik doğrulama (PBKDF2, oturum
süresi), zip-slip/sembolik bağ/boyut saldırıları, HTTP uçtan uca akış
(kayıt → proje → yükleme → koşum → rapor/indirme), org veri ayrımı (404),
hız sınırı (429), Origin kontrolü (403), CSP başlıkları, karşılaştırmalı
koşum, hata durumu.

**Doğruluk iddiası (dürüst kapsam):** `tools/evaluate.py` F1'i yalnız
seeder/belge kaynaklı **bağımsız** kusur listeli paketlerde ölçer
(defects_only; bilgi amaçlı bulgular sayılmaz); Blueprint GT'si yalnız
regresyon göstergesidir. Ölçüm yapay (seeded) paketler üzerindedir;
gerçek müşteri paketlerinde doğruluk henüz ölçülmemiştir.

## Kanıt / Teslim (D18)

Her koşum: `report.md` + `report.html` + `findings.jsonl` +
`run_manifest.json` (run_id, süre, ön ayar, LLM kullanımı/düşme sebebi,
hedef hash'leri, check sonuçları, bilinen sınırlamalar). Bulgular
`Verified`; LLM özeti `Observed`; `Accepted` iddiası üretilmez.

## Demo

```bash
python demo/build_package.py   # Word SRS + Excel matris + ReqIF paketi üretir
python run.py --target demo/customer-package --preset iso26262 \
  --draft-registry --brand "ACME Kalite Danışmanlık"
python run.py --target demo/reqif-package        # DOORS/Jama senaryosu
```

Bilinçli boşluklar: REQ-004/005/006 matriste yok (P0), REQ-003'ün test
hücresi sarkık referans (TEST-999) ve kanıt hücresi boş, SRS'te Status
yok, README'de kırık link.

## Yol haritası

- E-posta tetikleme (dış SMTP hesabı gerektirir — yerel araç için bilinçli
  olarak kapsam dışı)
- ReqIF yazma (ithalat yapıldı; girdi taslağını .reqif olarak dışa aktarma)
- Paketleme ve dağıtım (pip/tek-dosya çalıştırılabilir), lisans kararı
- Merkezi çok-kullanıcı abonelik (ayrı sunucu ürünü olarak değerlendirilecek)

## Ürün materyalleri

- **Tanıtım sitesi (statik):** `site/index.html` — landing page,
  ekran galerisi, örnek rapor. Yerelden `python -m http.server -d site`
  ile gezilebilir; dağıtım için herhangi bir statik sunucu.
- **Örnek denetim raporu:** `site/assets/sample-report.html` (gerçek
  koşumdan; HOLD + P0 bulgulu).
- **Örnek INCOMPLETE raporu:** `site/assets/sample-report-incomplete.html`
  (yanlış profil seçilen paket; "değerlendirilemedi" kararı, Türkçe
  gerekçe ve sonraki adım önerisiyle).
- **Ürün kimliği ve konumlandırma kanonu:** `docs/PRODUCT.md`.
- **Kullanım kılavuzu:** `docs/USER-GUIDE.md`.
- **Pilot sunum metni:** `docs/PILOT-PITCH.md` · **Demo betiği:**
  `docs/DEMO-SCRIPT.md`.
- **Dağıtım rehberi:** `docs/DEPLOYMENT.md`.
