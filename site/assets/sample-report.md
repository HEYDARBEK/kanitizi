# Kanıtİzi Denetim Raporu — 20261031T191617Z-c9d506

> Hazırlayan: **Örnek Denetim Danışmanlığı** (white-label)

| Alan | Değer |
|---|---|
| Hedef | `C:\Users\TAHA\kanitizi\eval\pkgs\29148-broken` |
| Dosya sayısı | 5 |
| Başlangıç / süre | 2026-10-31T19:16:17+00:00 / 0.0 sn |
| Salt-okunur kanıtı | ✅ hedef değişmedi |
| Kapı kararı | **HOLD** |
| Toplam bulgu | 1 (P0: 1) |
| Profil(ler) | `iso29148` |

## Yönetici özeti

> Ajan modu: **disabled** — bu bölüm şablondur (deterministik).

Pakette 5 dosya denetlendi; 1 bulgu üretildi (P0: 1, P1: 0, P2: 0, P3: 0). Genel kapı kararı: HOLD. P0/P1 sınıfı deterministik hatalar varsa paketin kendi validation-protocol'üne göre release HOLD durumundadır. (Şablon özeti — LLM katmanı bu koşumda devre dışı; bulguların tamamı deterministik ve Verified seviyesindedir.)

## Kontrol sonuçları

| Check | Ad | Durum | Bulgu | Süre |
|---|---|---|---|---|
| C1 | yaml_parse_contract | ✅ geçti | 0 | 0.0015 sn |
| C2 | schema_validate | ✅ geçti | 0 | 0.0 sn |
| C3 | xref_docs_closure | ✅ geçti | 0 | 0.0001 sn |
| C4 | link_check | ✅ geçti | 0 | 0.0002 sn |
| C5 | traceability_closure | ❌ bulgu | 1 | 0.0014 sn |
| C6 | id_uniqueness | ✅ geçti | 0 | 0.0001 sn |
| C7 | header_meta | ✅ geçti | 0 | 0.0 sn |

_Durum gösterimi: ✅ geçti (bulgu yok) · ⚠️ uyarı (yalnız uyarı/bilgi bulgusu) · ❌ bulgu (en az bir hata bulgusu) · 💥 kontrol hatası (check çöktü, koşum sürdü) · ⏭️ atlandı (bu koşumda seçilmedi). Kapı kararı: HOLD = P0/P1 bulgu var; OK = yok._

## Bulgular

### P0 — release blocker (1)

- **[C5 · error · Verified] `traceability-registry.yaml:2` İzlenebilirlik kapanışı eksik — 1 UR maddesi registry'de girdisiz: UR-001** · _profil: iso29148_
  - Kanıt: registry status: 'kalan gereksinimler release blocker'; tanımlı 2 UR, kapsanan 1
  - Öneri: Her eksik gereksinim için design/contract/tests/evals/evidence bağlantılı girdi ekle.

## Denetim kapsamı ve sınırlar

| Profil | Standart künyesi | Kimlik kalıpları | Zorunlu iz alanları |
|---|---|---|---|
| `iso29148` | ISO/IEC/IEEE 29148:2 (2018) | REQ, UR, BR, FR, NFR, SR, SRS, SYRS | design, tests, evidence |

> Bu koşum **yapısal izlenebilirlik denetimidir**; seçilen standartların tamamına uygunluk değerlendirmesi değildir. Profiller standart metnini içermez; sektörün ortak gereksinim kimlik kalıpları ve iz alan beklentileriyle çalışır. Bulgular deterministik kurallarla (**Verified**) üretilmiştir.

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
- LLM özeti etkinse bulgu metinleri (dosya adları ve kanıt satırları dahil) yapılandırılmış biçimde LLM sağlayıcısına gönderilir; hassas paketlerde --no-llm kullanın.
- Doğruluk metrikleri (precision/recall/F1) tools/evaluate.py değerlendirme altyapısı ile ayrıca ölçülür.
- Rapor dili Türkçedir.

## Kanıt dosyaları

- `findings.jsonl` — makine-okunur bulgu kayıtları
- `run_manifest.json` — D18 formatında koşum manifestı (hedef hash'leri dahil)
