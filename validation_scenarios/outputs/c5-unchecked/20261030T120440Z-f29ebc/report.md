# Kanıtİzi Denetim Raporu — 20261030T120440Z-f29ebc

| Alan | Değer |
|---|---|
| Hedef | `C:\Users\TAHA\kanitizi\validation_scenarios\02_controlled_defective` |
| Dosya sayısı | 7 |
| Başlangıç / süre | 2026-10-30T12:04:40+00:00 / 0.0 sn |
| Salt-okunur kanıtı | ✅ hedef değişmedi |
| Kapı kararı | **OK** |
| Toplam bulgu | 2 (P3: 2) |

## Yönetici özeti

> Ajan modu: **disabled** — bu bölüm şablondur (deterministik).

Pakette 7 dosya denetlendi; 2 bulgu üretildi (P0: 0, P1: 0, P2: 0, P3: 2). Genel kapı kararı: OK. Kritik deterministik hata bulunmadı; kalan bulgular uyarı düzeyinde. (Şablon özeti — LLM katmanı bu koşumda devre dışı; bulguların tamamı deterministik ve Verified seviyesindedir.)

## Kontrol sonuçları

| Check | Ad | Durum | Bulgu | Süre |
|---|---|---|---|---|
| C1 | yaml_parse_contract | ✅ geçti | 0 | 0.0007 sn |
| C7 | header_meta | ✅ geçti | 2 | 0.0015 sn |

## Bulgular

### P3 — bilgi/ufak (2)

- **[C7 · warning · Verified] `README.md:1` Doküman başlığında Status beyanı yok: README.md**
  - Kanıt: ilk 25 satır/blok tarandı
  - Öneri: Başlığa Version/Status (Sürüm/Durum) satırı ekle.
- **[C7 · warning · Verified] `SRS.docx:1` Doküman başlığında Status beyanı yok: SRS.docx**
  - Kanıt: ilk 25 satır/blok tarandı
  - Öneri: Başlığa Version/Status (Sürüm/Durum) satırı ekle.

## Kayıt taslağı (T1 — insan onayı bekler)

- Dosya: `validation_scenarios\outputs\c5-unchecked\20261030T120440Z-f29ebc\registry-draft.yaml`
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
