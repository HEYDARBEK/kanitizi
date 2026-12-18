# Kanıtİzi Pilot Sunumu — konuşmacı metni (10 slayt / 20 dk)

**Kullanım:** Her slaytın başlığı ekrana yazılır; buradaki metin
konuşmacının söyleyeceğidir. `[GÖSTER]` işaretli yerlerde demo ekranı
ya da örnek rapor açılır (bkz. `DEMO-SCRIPT.md`).

---

## Slayt 1 — Kapı

> "Release'e iki hafta kaldı. 300 gereksinim, 500 test vakası, 200
> kanıt kaydı. Sorum basit: **her gereksinimin kanıtı var mı?**
> Bugün bu sorunun cevabı çoğu ekipte bir Excel dosyası ve bir insanın
> sabrı. Ben size bu cevabın dakikalar içinde, kanıtlı ve tekrarlanabilir
> halini getirdim."

## Slayt 2 — Problem

> Üç ağrı noktası: kaçan satırlar (hangi REQ'in testi yok, kimse
> bilmiyor), sarkık referanslar (kayıtta var, dokümanda yok), elle
> yazılan denetim raporları ('nelere dayandın' cevapsız). Bunlar
> denetim gününde, en pahalı anda ortaya çıkar.

## Slayt 3 — Çözüm tek cümle

> "Kanıtİzi, mühendislik doküman paketinizi **salt-okunur** denetleyip
> her gereksinimin tasarım–test–kanıt bağlantısıyla kapanıp kapanmadığını
> doğrular ve release'e kanıtlı bir kapı kararı üretir: OK ya da HOLD."
> [GÖSTER: site hero + 04-run.png]

## Slayt 4 — Nasıl çalışır

> Paketinizi zip yüklersiniz ya da CLI'da klasör gösterirsiniz. Uygulanmış
> izlenebilirlik profilini seçersiniz — 26262, 21434, 62304, 178C, 29148,
> 14971, 61508, 29119;
> birkaçını birlikte de seçebilirsiniz. 7 deterministik kontrol koşar.
> Rapor ve kapı kararı dakikalar içinde. **Süreciniz değişmez, araçlarınız
> değişmez.** [GÖSTER: 03-project.png — çoklu profil formu]

## Slayt 5 — Kanıt disiplini

> Her bulgu dosya ve satır kanıtıyla gelir. İddia seviyeleri ayrılır:
> deterministik bulgu **Verified**, varsa model özeti **Observed**.
> Hedef paketin SHA-256 özeti koşum öncesi ve sonrası doğrulanır —
> **müşteri klasörüne tek bayt girmiyoruz.** Bu cümleyi danışmanlara
> özellikle vurgulayın.

## Slayt 6 — Demo

> [GÖSTER: DEMO-SCRIPT.md akışı — 6-8 dakika. Mümkünse müşterinin kendi
> paketinden bir örnek önceden yüklenmiş olsun.]

## Slayt 7 — Konumlandırma

> "DOORS, Jama, Polarion izlenebilirliği **yönetir** — güzel, pahalı,
> süreci araca taşır. Kanıtİzi izlenebilirliği **doğrular**: paketiniz
> neyse üstünden geçer, rapor üretir. ALM'ınız varsa bağımsız ikinci
> göz; yoksa sıfır süreç değişikliğiyle izlenebilirlik denetimi."
> [GÖSTER: karşılaştırma tablosu]

## Slayt 8 — Kimin için nasıl değer

> Üç persona: güvenlik ekipleri (release öncegi HOLD→OK geçişi),
> uyumluluk danışmanları (white-label bağımsız rapor), yazılım ekipleri
> (CI'da kapı). Her biri için tek cümlelik senaryo anlatın.

## Slayt 9 — Pilot teklifi

> "Pilot programı: kendi paketlerinizle birlikte çalışıyoruz; kurulum
> ve profil özelleştirme tarafımızda. İlk denetim raporunuzu birlikte
> inceliyoruz. Karşılığında vaka çalışması ve referans istiyoruz.
> Verileriniz sizde kalır — self-host." Fiyat yok, baskı yok: "önce
> değeri görün."

## Slayt 10 — Dürüst kapanış

> "Sertifikasyon garantisi vermiyoruz — denetim ve danışmanlık aracıyız.
> Profillerimiz standart metnini içermez, sektör pratiğini denetler.
> Olmayan özellikleri varmış gibi göstermiyoruz. Bundan sonra da
> böyle." [GÖSTER: örnek rapor — HOLD kararı ve P0 bulgusu]
> "Sorular: hangi paketinizle başlamak istersiniz?"

---

## Hazırlık kontrol listesi

- [ ] Web uygulaması ayakta, demo hesap hazır
- [ ] Müşterinin sektörüne uygun paket yüklenmiş (varsa kendi örneği)
- [ ] Örnek rapor (`site/assets/sample-report.html`) sekmede açık
- [ ] CLI terminali açık (CI/--fail-on-hold gösterimi için)
- [ ] İnternet yoksa da her şey yerel — sunum hiçbir dış servise bağlı değil
