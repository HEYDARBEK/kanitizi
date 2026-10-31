# Kanıtİzi Demo Betiği (6–8 dakika)

Amaç: ürünü anlatmak değil, **kanıtı göstermek**. Her adımda ekranda
olan şeyi tek cümleyle bağlayın. Tempo: hızlı ilerleyin, bulguda durun.

## 0. Hazırlık (sunum öncesi)

- `python webapp.py` ayakta, demo hesapta oturum açık
- Demo projesinde İKİ paket olsun: biri temiz (OK verecek — ör.
  `eval/pkgs/29148-sample`), biri kusurlu (HOLD verecek — ör.
  `eval/pkgs/29148-broken` zip olarak yüklenmiş)
- Ayrı sekmede `site/assets/sample-report.html` hazır

## 1. Giriş ve proje (30 sn)

> "Kuruluş bazlı çok kullanıcılı bir uygulama; veri izolasyonu kuruluş
> seviyesinde." Projeler sayfası + proje sayfası hızlıca.

## 2. Paket yükleme (30 sn)

> "Müşteri paketini zip olarak yükler — Word, Excel, Markdown, ReqIF;
> format değişikliği istemiyoruz."

## 3. Çoklu profil seçimi (45 sn) — **vurgu noktası**

Koşum formunda Ctrl ile `iso29148` + `iec61508` seçin:
> "Tek denetimde birden çok standardı birlikte denetliyoruz — önekler
> ve kanıt beklentileri birleşir. Otomotivde 26262+21434 ikilisi için
> birebir."

Koşumu başlatın; sıra beklerken anlatın:
> "Web arayüzü arkada aynı CLI motorunu koşuyor — motor tek, satır
> satır aynı; buradaki her bulgu terminalde de aynen çıkar."

## 4. Sonuç: HOLD (2 dk) — **demo kalbi**

Sonuç sayfası açılınca:
1. **Kapı kararı rozeti** — "P0 var, kapı HOLD. Bu release'i
   bilinçli olarak tutuyor."
2. **Bulgu listesi** — P0'nın üstünde durun: "REQ-003 dokümanda
   tanımlı ama registry'de girdisi yok. Kanıt dosya + satır; remedy
   önerisi yanında. Bunlar tahmin değil, deterministik kuralların
   çıktısı — tekrar koşsanız aynı bulgu."
3. **Tam rapor** sekmesi — HTML raporu gezdirin: manifest, özet,
   bulgu tablosu, salt-okunur kanıtı.
4. **İndirme** — "Rapor HTML ve Markdown; bulgu listesi JSON; manifest
   denetim zincirinin parçası."

## 5. İyileştirme döngüsü (1 dk)

Eksik registry girdisini pakete ekleyin (önceden hazırlanmış düzeltilmiş
zip'i yükleyin ya da aynı pakette gösterin) ve yeniden koşun:
> "Aynı koşumu `--compare` ile karşılaştırırsak 'çözülen bulgu' olarak
> işaretlenir — release notunuz hazır." HOLD→OK geçişini gösterin.

## 6. CLI + CI (45 sn)

Terminalde:
```bash
python -m kanitizi.cli --target eval/pkgs/29148-broken \
  --preset iso29148 --no-llm --fail-on-hold; echo "exit: $?"
```
> "CI'da exit kodu 1 — merge bloklanır. Gece koşan bir cron'la
> izlenebilirlik borcunu sürekli izleyebilirsiniz."

## 7. Salt-okunur kanıtı (30 sn) — **kapanış vuruşu**

Manifest'ten SHA-256 satırını gösterin:
> "Koşum öncesi ve sonrası özet aynı — hedefe tek bayt yazmadık.
> Danışman olarak müşterinize verebileceğiniz en güçlü güven cümlesi
> bu."

## 8. Örnek rapor + dürüstlük (30 sn)

Sekmeden örnek raporu açın; sınırları söyleyin:
> "Sertifikasyon garantisi vermiyoruz; yapısal izlenebilirlik denetimi
> yapıyoruz. Standart metinlerini ürüne gömmüyoruz. Olmayan özelliği
> yok — olan her şey ekranda gördüğünüz."

## Sık sorulara hazır cevaplar

- **"Excel'de bizim id kalıplarımız farklı."** → `--req-prefixes`
  ile geçersiz kılınır ya da 20 satırlık YAML profil yazılır.
- **"Verimiz dışarı çıkar mı?"** → Self-host; LLM özeti kapalı.
- **"Kullanıcı yönetimi?"** → Davet, rol, parola sıfırlama, denetim
  kaydı — hepsi yerel.
- **"Fiyat?"** → "Pilot ücretsiz; program sonrası model konuşuruz."
  (rakam verme).
