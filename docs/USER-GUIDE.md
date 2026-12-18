# Kanıtİzi Kullanım Kılavuzu

**Sürüm:** 4.4.4 · Hedef okur: ilk kez Kanıtİzi kullanacak mühendis ve
danışman. Bu kılavuz kurulumdan ilk rapora kadar olan yolu 30 dakikada
tamamlamanız için yazılmıştır.

## 1. Kurulum (5 dakika)

Gereksinim: Python 3.10+ ve iki hafif paket.

```bash
git clone <depo> kanitizi && cd kanitizi
pip install -r requirements.txt      # PyYAML + jsonschema
```

Doğrulama:

```bash
python -m pytest -q                     # 209 test OK
python run.py --version
```

Internet erişimi gerekmez; hiçbir dış servis aranmaz.

## 2. İlk denetim — iki yol

### A) Web uygulaması (önerilen)

```bash
python webapp.py                     # http://127.0.0.1:8780
```

1. **Kayıt olun** — ilk kayıt kuruluşu (org) ve sahibi (owner) olur.
2. **Proje oluşturun** — varsayılan profil şimdilik "generic" kalabilir.
3. **Paket yükleyin** — doküman paketinizi zip olarak sürükleyin.
   Desteklenen biçimler: `.md` `.txt` `.docx` `.xlsx` `.reqif` `.yaml`
   `.json` ve `schemas/` altında JSON Schema dosyaları.
4. **Koşum başlatın** — paket seçin, bir veya birden çok profil seçin
   (Ctrl/Cmd ile çoklu: örn. `iso26262` + `iso21434`), karşılaştırma
   yapmak isterseniz önceki koşumu seçin.
5. **Sonucu okuyun** — kapı kararı (OK / HOLD / INCOMPLETE), öncelik
   dağılımı ve bulgu listesi; tam raporu `report.html` / `report.md`
   olarak indirin.

### B) CLI (otomasyon için)

```bash
python run.py --target <paket-klasoru> --preset iso26262 --no-llm
python run.py --target <paket> --preset "iso26262,iso21434"   # çoklu profil
python run.py --target <paket> --preset iso29148 --draft-registry
python run.py --target <paket> --fail-on-hold; echo $?        # CI: HOLD/INCOMPLETE→1
```

Tüm çıktı `output/<run_id>/` altına yazılır; **hedef pakete asla
yazılmaz** (koşum öncesi/sonrası SHA-256 özeti doğrulanır).

## 3. Profil seçimi

| Profil | Ne zaman |
|---|---|
| `generic` | Standart bağımsız genel izlenebilirlik (REQ/FR/NFR/PRD/UR/SYS/SRS) |
| `iso26262` | Otomotiv fonksiyonel güvenlik paketleri |
| `iso21434` | Otomotiv siber güvenlik (TARA/CS kayıtları) |
| `iec62304` | Medikal yazılım yaşam döngüsü |
| `iso14971` | Risk yönetimi kayıtları (RISK/HAZ) |
| `iec61508` | Endüstriyel fonksiyonel güvenlik (SR/FSR/HAZ) |
| `do178c` | Havacılık yazılımı |
| `iso29148` | Gereksinim mühendisliği (UR/REQ/BR/NFR) |
| `iso29119` | Test süreçleri (REQ→TC kapsamı) |

- Tam liste: `python -m kanitizi.cli --list-standards`
- Kurumunuz farklı kimlik kalıpları kullanıyorsa:
  `--req-prefixes "SYR,SYS,SSS"` ile geçersiz kılın ya da mevcut bir
  YAML'ı kopyalayıp kendi profilinizi yazın (önerilen: mevcut dosyaları
  şablon alın).
- Çoklu seçim öneklerin ve zorunlu bağlantı alanlarının **birleşimini**
  alır: iki standartta birden tabiyseniz tek koşum yeter.

## 4. Rapor nasıl okunur

- **Kapı kararı:** P0 (release blocker) veya P1 (kritik) bulgu yoksa **OK**,
  varsa **HOLD**. P2/P3 bulgular kararı tek başına etkilemez. Denetim kapsam
  koşulları sağlanmadan tamamlandıysa (seçilen profil pakette hiç
  gereksinim öneki eşleştiremedi, zorunlu iz kolonu registry'de hiç
  yok ya da bir kontrol teknik hata verdi) karar **INCOMPLETE**'tir —
  bu bir hata listesi değil, "bu paket için sonuç söylenemez"
  bildirimidir; gerekçeler raporun "Değerlendirilemedi" bölümünde
  listelenir ve INCOMPLETE koşum uygunluk kanıtı olarak kullanılamaz.
- **Bulgu satırı:** `check · öncelik · iddia seviyesi` + mesaj + kanıt
  (dosya/satır) + remedy önerisi. Örnek:
  `C5 · P0 · Verified — İzlenebilirlik kapanışı eksik: REQ-003
  (traceability-registry.yaml)`.
- **İddia seviyeleri:** `Verified` = deterministik kural üretti,
  dosya/satır kanıtı var. `Observed` = yalnızca LLM özeti (varsa).
- **Manifest (`run_manifest.json`):** koşum kimliği, profil, hedef
  özeti, bulgu dağılımı, salt-okunur kanıtı. Denetim zincirinin
  bağlayıcı parçası budur.
- **Karşılaştırma:** `--compare <RUN_ID>` yeni/çözülen bulgu farkını
  raporun başına ekler — release notu için hazır.

## 5. Kayıt (registry) nasıl kurulur

C5'in kapattığı şey `traceability-registry.yaml`'dır: her gereksinim
id'si için zorunlu bağlantı alanları. Paketinizde yoksa ilk koşum sizi
`--draft-registry` çıktısına yönlendirir: taslağı inceleyip onayladıktan
sonra paketinize ekleyin (araç bunu sizin adınıza asla yapmaz).

```yaml
version: "1.0.0"
requirements:
  - id: REQ-001
    design: [DES-001]
    tests: [TEST-001]
    evidence: [EVID-001]
```

## 6. Güvenlik ve veri sahipliği

- Denetimlenen paket **salt-okunur**; özet kanıtı her manifestta.
- Web uygulaması: kuruluş bazlı izolasyon (her sorgu org-scoped),
  PBKDF2-600k parola saklama, oturumlar sunucu tarafında hash'li,
  CSRF/ yük limiti/ zip-slip korumaları gömülü.
- Yedekleme ve geri yükleme bütünlük doğrulamalıdır (SHA-256 manifest).
- LLM özeti **kapalıdır** (`no_llm=True`) — müşteri doküman içeriği
  dış modele gönderilmez. CLI'da açmak isterseniz
  `KANITIZI_LLM_*` ortam değişkenlerini bilinçli ayarlayın.

## 7. Sık karşılaşılan durumlar

| Belirti | Neden | Çözüm |
|---|---|---|
| "registry'de girdisiz: X" (P0) | Dokümanda tanımlı id kayıtta yok | Registry'ye girdi ekleyin ya da `--draft-registry` taslağını kullanın |
| "tanımsız id" (P2) | Kayıtta id var, dokümanda yok | Kimliği düzeltin; kasıtlıysa kayıttan çıkarın |
| 0 bulgu ama beklenti yüksek | Profil paketinizin kalıplarını tanımıyor | `--list-standards`, `--req-prefixes`, özel YAML |
| INCOMPLETE | Paket bu profil/koşullar altında değerlendirilemedi (yanlış profil, eksik iz kolonu, teknik hata) | Gerekçeleri raporun "Değerlendirilemedi" bölümünde okuyun; profili düzeltin ya da eksik kolonu ekleyin |
| HOLD ama acil | P0'ları kapatın; P1/P2 ertelenebilir | Kararı değil bulguyu kapatın — araç doğru çalışıyor |

## 8. Sorumluluk sınırı

Kanıtİzi yapısal izlenebilirlik denetimi yapar; sertifikasyon ya da
standart uygunluk beyanı üretmez. Profiller standart metinlerini
içermez — sektörün ortak kullanım pratiğinden derlenen kimlik kalıpları
ve iz alanlarıyla çalışır.
