# Kanıtİzi Denetim Raporu — wrong-profile

> Hazırlayan: **Örnek Denetim Danışmanlığı** (white-label)

| Alan | Değer |
|---|---|
| Hedef | `wrong-profile` |
| Profil(ler) | `iso26262` |
| Kapı kararı | **INCOMPLETE** |
| Toplam bulgu | 1 (P2: 1) |
| Dosya sayısı | 4 |
| Başlangıç / süre | 2026-11-03T11:11:06+00:00 / 0.0 sn |
| Salt-okunur kanıtı | ✅ hedef değişmedi |

<small>Teknik referans — koşum: `20261103T111106Z-d8d652` · araç sürümü: v4.4.4</small>


## Yönetici özeti

Kapı kararı: INCOMPLETE.
Gerekçe: profil iso26262 gereksinim önekleri (REQ, FR, SR, SYS, SRS, SAF, ASR) pakette hiçbir gereksinimle eşleşmedi — paket bu profil için değerlendirilemedi (yanlış profil seçimi olabilir). Bu koşum uygunluk kanıtı olarak kullanılamaz.
Bulgu sayısı: 1 (P0: 0, P1: 0, P2: 1, P3: 0); pakette 4 dosya denetlendi.
Öncelikli bulgu yok.
Kapsam: iso26262 profili; C1–C7 yapısal izlenebilirlik denetimi (doküman içeriğinin anlamsal kalitesi ölçülmez).
(Bulguların tamamı deterministik denetimden üretilmiştir — Verified seviyesi.)

## Değerlendirilemedi — nedenler

> Kapı kararı **INCOMPLETE**: denetim, kapsam koşulları sağlanmadan tamamlandı. Bu koşum uygunluk kanıtı olarak **kullanılamaz**; aşağıdaki koşullar giderilmeden paket hakkında sonuç çıkarılamaz.

- **Profil uyuşmazlığı:** profil iso26262 gereksinim önekleri (REQ, FR, SR, SYS, SRS, SAF, ASR) pakette hiçbir gereksinimle eşleşmedi — paket bu profil için değerlendirilemedi (yanlış profil seçimi olabilir)

**Sonraki adım:** Seçilen profil paketteki gereksinimlerle eşleşmedi. Doğru profili seçerek denetimi yeniden çalıştırın.

## Kontrol sonuçları

| Kod | Kontrol | Durum | Bulgu | Süre |
|---|---|---|---|---|
| C1 | YAML sözleşme denetimi | ✅ geçti | 0 | 0.0008 sn |
| C2 | Şema doğrulama | ✅ geçti | 0 | 0.0 sn |
| C3 | Çapraz başvuru kapanışı | ✅ geçti | 0 | 0.0001 sn |
| C4 | Bağlantı denetimi | ✅ geçti | 0 | 0.0002 sn |
| C5 | İzlenebilirlik kapanışı | ⚠️ uyarı | 1 | 0.0015 sn |
| C6 | Kimlik benzersizliği | ✅ geçti | 0 | 0.0001 sn |
| C7 | Üstbilgi ve meta kontrol | ✅ geçti | 0 | 0.0 sn |

_Durum gösterimi: ✅ geçti (bulgu yok) · ⚠️ uyarı (yalnız uyarı/bilgi bulgusu) · ❌ bulgu (en az bir hata bulgusu) · 💥 kontrol hatası (check çöktü, koşum sürdü) · ⏭️ atlandı (bu koşumda seçilmedi). Kapı kararı: HOLD = P0/P1 bulgu var; INCOMPLETE = denetim kapsam koşulları sağlanmadan tamamlanamadı; OK = yok._

## Bulgular

### P2 — önemli (1)

- **[C5 · warning · Verified] `traceability-registry.yaml:2` Registry'de gereksinim dokümanlarında tanımsız id: UR-001** · _profil: s, k, i, p_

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
