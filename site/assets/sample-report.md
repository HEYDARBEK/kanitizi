# Kanıtİzi Denetim Raporu — Örnek Müşteri Paketi (SRS + Matris)

> Hazırlayan: **ACME Kalite Danışmanlık** (white-label)

| Alan | Değer |
|---|---|
| Hedef | `Örnek Müşteri Paketi (SRS + Matris)` |
| Profil(ler) | `iso26262` |
| Kapı kararı | **HOLD** |
| Toplam bulgu | 6 (P0: 1, P2: 3, P3: 2) |
| Dosya sayısı | 3 |
| Başlangıç / süre | 2026-11-22T14:40:46+00:00 / 0.0 sn |
| Salt-okunur kanıtı | ✅ hedef değişmedi |

<small>Teknik referans — koşum: `20261122T144046Z-de0e8d` · araç sürümü: v4.4.4</small>


## Yönetici özeti

Kapı kararı: HOLD.
Gerekçe: 1 P0 ve 0 P1 sınıfı deterministik bulgu release'i bloklar; paketin kendi onay protokolüne göre HOLD durumundadır.
Bulgu sayısı: 6 (P0: 1, P1: 0, P2: 3, P3: 2); pakette 3 dosya denetlendi.
Öncelikli bulgu: İzlenebilirlik kapanışı eksik — 3 REQ maddesi registry'de girdisiz: REQ-004, REQ-005, REQ-006
Kapsam: iso26262 profili; C1–C7 yapısal izlenebilirlik denetimi (doküman içeriğinin anlamsal kalitesi ölçülmez).
(Bulguların tamamı deterministik denetimden üretilmiştir — Verified seviyesi.)

## Kontrol sonuçları

| Kod | Kontrol | Durum | Bulgu | Süre |
|---|---|---|---|---|
| C1 | YAML sözleşme denetimi | ✅ geçti | 0 | 0.0024 sn |
| C2 | Şema doğrulama | ✅ geçti | 0 | 0.0 sn |
| C3 | Çapraz başvuru kapanışı | ✅ geçti | 0 | 0.0001 sn |
| C4 | Bağlantı denetimi | ❌ bulgu | 1 | 0.0019 sn |
| C5 | İzlenebilirlik kapanışı | ❌ bulgu | 3 | 0.0008 sn |
| C6 | Kimlik benzersizliği | ⚠️ uyarı | 1 | 0.0006 sn |
| C7 | Üstbilgi ve meta kontrol | ⚠️ uyarı | 1 | 0.0 sn |

_Durum gösterimi: ✅ geçti (bulgu yok) · ⚠️ uyarı (yalnız uyarı/bilgi bulgusu) · ❌ bulgu (en az bir hata bulgusu) · 💥 kontrol hatası (check çöktü, koşum sürdü) · ⏭️ atlandı (bu koşumda seçilmedi). Kapı kararı: HOLD = P0/P1 bulgu var; INCOMPLETE = denetim kapsam koşulları sağlanmadan tamamlanamadı; OK = yok._

## Bulgular

### P0 — Kritik Engelleyici (1)

- **[C5 · error · Verified] `Traceability-Matrix.xlsx:2` İzlenebilirlik kapanışı eksik — 3 REQ maddesi registry'de girdisiz: REQ-004, REQ-005, REQ-006** · _profil: iso26262_
  - Kanıt: registry status: 'kalan gereksinimler release blocker'; tanımlı 6 REQ, kapsanan 3
  - Öneri: Her eksik gereksinim için design/contract/tests/evals/evidence bağlantılı girdi ekle.

### P2 — Orta Öncelikli Uyarı (3)

- **[C4 · error · Verified] `README.md:6` Kırık yerel link: README.md:6 → 'eski-matris.csv'** · _profil-bağımsız kontrol_
  - Kanıt: [matris](Traceability-Matrix.xlsx) · [eski matris](eski-matris.csv)
  - Öneri: Hedef dosyayı oluştur veya linki düzelt.
- **[C5 · warning · Verified] `Traceability-Matrix.xlsx:4` Registry girdisi eksik bağlantı: REQ-003.evidence boş** · _profil: iso26262_
- **[C6 · warning · Verified] `Traceability-Matrix.xlsx:1` Registry'de geçen ancak paket dokümanlarında hiç tanımlanmamış id: TEST-999** · _profil: s, k, i, p_
  - Kanıt: Bu id'ler paketin metin kaynaklarında (md/docx/xlsx/csv) görünmüyor
  - Öneri: İlgili dokümanlarda tanımlarını ekle veya registry'yi düzelt.

### P3 — Bilgi / İyileştirme (2)

- **[C5 · info · Verified] Algılanan id şemaları: REQ (6), DES (3), EV (2), TC (2)** · _profil: s, k, i, p_
  - Kanıt: kapama denetimi önekleri: REQ, FR, SR, SYS, SRS, SAF, ASR (ön ayar: iso26262)
- **[C7 · warning · Verified] `SRS.docx:1` Doküman başlığında Status beyanı yok: SRS.docx** · _profil-bağımsız kontrol_
  - Kanıt: ilk 25 satır/blok tarandı
  - Öneri: Başlığa Version/Status (Sürüm/Durum) satırı ekle.

## Denetim kapsamı ve sınırlar

| Profil | Standart künyesi | Kimlik kalıpları | Zorunlu iz alanları |
|---|---|---|---|
| `iso26262` | ISO 26262:2 (2018) | REQ, FR, SR, SYS, SRS, SAF, ASR | design, tests, evidence |

> Bu koşum **yapısal izlenebilirlik denetimidir**; seçilen standartların tamamına uygunluk değerlendirmesi değildir. Profiller standart metnini içermez; sektörün ortak gereksinim kimlik kalıpları ve iz alan beklentileriyle çalışır. Bulgular deterministik kurallarla (**Verified**) üretilmiştir.

## İddia seviyeleri

- Tüm check bulguları **Verified**: deterministik üretilmiştir ve aynı girdiyle tekrarlanabilir.
- Yönetici özeti şablon (deterministik).
- Bu rapor **Accepted** iddiası içermez; kabul, sahip onayı ve release kapısı gerektirir.

## Bilinen sınırlamalar

- Denetim yapısal ve deterministiktir; doküman içeriğinin anlamsal (semantik) kalitesi ölçülmez.
- Aynı sayfa içi çapalar (#anchor) ve dış (http/https) bağlantılar kapsam dışıdır.
- Word/Excel bulgularındaki satır numaraları paragraf/satır indeksidir; dosya biçimi gerçek satır numarası taşımaz.
- Yönetici özeti LLM ile üretildiyse Observed seviyesindedir; bulgu kümesi bundan etkilenmez.
- LLM özeti etkinse bulgu metinleri (dosya adları ve kanıt satırları dahil) yapılandırılmış biçimde LLM sağlayıcısına gönderilir; hassas paketlerde --no-llm kullanın.
- Rapor dili Türkçedir.

## Kanıt dosyaları

- `findings.jsonl` — makine-okunur bulgu kayıtları
- `run_manifest.json` — koşum manifestı (hedef özetleri dahil)
