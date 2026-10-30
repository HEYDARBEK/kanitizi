# Kanıtİzi Denetim Raporu — 20261030T120356Z-b8726f

> Hazırlayan: **Validation Lab** (white-label)

| Alan | Değer |
|---|---|
| Hedef | `C:\Users\TAHA\kanitizi\validation_scenarios\02_controlled_defective` |
| Dosya sayısı | 7 |
| Başlangıç / süre | 2026-10-30T12:03:56+00:00 / 0.0 sn |
| Salt-okunur kanıtı | ✅ hedef değişmedi |
| Kapı kararı | **HOLD** |
| Toplam bulgu | 7 (P0: 1, P2: 3, P3: 3) |

## Yönetici özeti

> Ajan modu: **disabled** — bu bölüm şablondur (deterministik).

Pakette 7 dosya denetlendi; 7 bulgu üretildi (P0: 1, P1: 0, P2: 3, P3: 3). Genel kapı kararı: HOLD. P0/P1 sınıfı deterministik hatalar varsa paketin kendi validation-protocol'üne göre release HOLD durumundadır. (Şablon özeti — LLM katmanı bu koşumda devre dışı; bulguların tamamı deterministik ve Verified seviyesindedir.)

## Kontrol sonuçları

| Check | Ad | Durum | Bulgu | Süre |
|---|---|---|---|---|
| C1 | yaml_parse_contract | ✅ geçti | 0 | 0.0008 sn |
| C2 | schema_validate | ✅ geçti | 0 | 0.0 sn |
| C3 | xref_docs_closure | ✅ geçti | 0 | 0.0004 sn |
| C4 | link_check | ❌ bulgu | 1 | 0.0002 sn |
| C5 | traceability_closure | ❌ bulgu | 3 | 0.0022 sn |
| C6 | id_uniqueness | ✅ geçti | 1 | 0.0001 sn |
| C7 | header_meta | ✅ geçti | 2 | 0.0 sn |

## Bulgular

### P0 — release blocker (1)

- **[C5 · error · Verified] `traceability-registry.yaml:2` İzlenebilirlik kapanışı eksik — 1 REQ maddesi registry'de girdisiz: REQ-102**
  - Kanıt: registry status: 'kalan gereksinimler release blocker'; tanımlı 2 REQ, kapsanan 1
  - Öneri: Her eksik gereksinim için design/contract/tests/evals/evidence bağlantılı girdi ekle.

### P2 — önemli (3)

- **[C4 · error · Verified] `README.md:5` Kırık yerel link: README.md:5 → 'missing/SRS.docx'**
  - Kanıt: [Requirements](missing/SRS.docx) · [Matrix](Traceability.xlsx)
  - Öneri: Hedef dosyayı oluştur veya linki düzelt.
- **[C5 · warning · Verified] `traceability-registry.yaml:2` Registry girdisi eksik bağlantı: REQ-101.evidence boş**
- **[C6 · warning · Verified] `traceability-registry.yaml:1` Registry'de geçen ancak paket dokümanlarında hiç tanımlanmamış id: TEST-999**
  - Kanıt: Bu id'ler paketin metin kaynaklarında (md/docx/xlsx/csv) görünmüyor
  - Öneri: İlgili dokümanlarda tanımlarını ekle veya registry'yi düzelt.

### P3 — bilgi/ufak (3)

- **[C5 · info · Verified] Algılanan id şemaları: DES (2), EV (2), REQ (2), TC (2)**
  - Kanıt: kapama denetimi önekleri: REQ, FR, SR, SYS, SRS, SAF, ASR (ön ayar: iso26262)
- **[C7 · warning · Verified] `README.md:1` Doküman başlığında Status beyanı yok: README.md**
  - Kanıt: ilk 25 satır/blok tarandı
  - Öneri: Başlığa Version/Status (Sürüm/Durum) satırı ekle.
- **[C7 · warning · Verified] `SRS.docx:1` Doküman başlığında Status beyanı yok: SRS.docx**
  - Kanıt: ilk 25 satır/blok tarandı
  - Öneri: Başlığa Version/Status (Sürüm/Durum) satırı ekle.

## Kayıt taslağı (T1 — insan onayı bekler)

- Dosya: `validation_scenarios\outputs\defective\20261030T120356Z-b8726f\registry-draft.yaml`
- Eksik gereksinim: 1 (REQ: 1)
- T1 — insan onayı gerektirir; taslak hedef pakete uygulanmamıştır (D19)
- Araç hedef pakete hiçbir koşulda yazmaz; taslağın registry'ye uygulanması kayıtlı insan onayı (D19) ile elle yapılır.

## İddia seviyeleri (D18)

- Tüm check bulguları **Verified**: deterministik üretilmiştir ve aynı girdiyle tekrarlanabilir.
- Yönetici özeti şablon (deterministik).
- Bu rapor **Accepted** iddiası içermez; kabul, sahip onayı ve release kapısı gerektirir.

## Bilinen sınırlamalar

- v1 yalnızca yapısal/deterministik kuralları denetler; doküman içeriğinin anlamsal kalitesi ölçülmez.
- Aynı sayfa çapaları (#anchor) ve dış (http/https) linkler kapsam dışıdır.
- docx/xlsx bulgularındaki satır numaraları paragraf/satır indeksidir (dosya biçimi gerçek satır numarası taşımaz).
- validation-protocol'in bütçe aritmetiği, izin eşleme ve durum-değişmezi kontrolleri v2 kapsamıdır.
- Yönetici özeti LLM ile üretildiyse Observed seviyesindedir; bulgu kümesi bundan etkilenmez.
- Rapor dili Türkçedir.

## Kanıt dosyaları

- `findings.jsonl` — makine-okunur bulgu kayıtları
- `run_manifest.json` — D18 formatında koşum manifestı (hedef hash'leri dahil)
