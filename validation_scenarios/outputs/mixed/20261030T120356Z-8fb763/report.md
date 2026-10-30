# Kanıtİzi Denetim Raporu — 20261030T120356Z-8fb763

| Alan | Değer |
|---|---|
| Hedef | `C:\Users\TAHA\kanitizi\validation_scenarios\03_mixed_format` |
| Dosya sayısı | 6 |
| Başlangıç / süre | 2026-10-30T12:03:56+00:00 / 0.0 sn |
| Salt-okunur kanıtı | ✅ hedef değişmedi |
| Kapı kararı | **OK** |
| Toplam bulgu | 1 (P3: 1) |

## Yönetici özeti

> Ajan modu: **disabled** — bu bölüm şablondur (deterministik).

Pakette 6 dosya denetlendi; 1 bulgu üretildi (P0: 0, P1: 0, P2: 0, P3: 1). Genel kapı kararı: OK. Kritik deterministik hata bulunmadı; kalan bulgular uyarı düzeyinde. (Şablon özeti — LLM katmanı bu koşumda devre dışı; bulguların tamamı deterministik ve Verified seviyesindedir.)

## Kontrol sonuçları

| Check | Ad | Durum | Bulgu | Süre |
|---|---|---|---|---|
| C1 | yaml_parse_contract | ✅ geçti | 0 | 0.0014 sn |
| C2 | schema_validate | ✅ geçti | 0 | 0.0 sn |
| C3 | xref_docs_closure | ✅ geçti | 0 | 0.0002 sn |
| C4 | link_check | ✅ geçti | 0 | 0.0002 sn |
| C5 | traceability_closure | ✅ geçti | 1 | 0.0036 sn |
| C6 | id_uniqueness | ✅ geçti | 0 | 0.0001 sn |
| C7 | header_meta | ✅ geçti | 0 | 0.0 sn |

## Bulgular

### P3 — bilgi/ufak (1)

- **[C5 · info · Verified] Algılanan id şemaları: DES (2), EV (2), REQ (2), TC (2)**
  - Kanıt: kapama denetimi önekleri: PRD, FR, NFR, REQ, UR, SYS, SRS (ön ayar: generic)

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
