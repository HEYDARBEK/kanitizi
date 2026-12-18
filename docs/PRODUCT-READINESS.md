# Kanıtİzi Ürün Hazırlık Sözleşmesi

**Sürüm:** 4.4.4  
**Durum:** Kontrollü pilot için hazır; genel internet üretimi için koşullu

## Ürünün doğrulanmış iddiası

Kanıtİzi, doküman paketlerini salt-okunur inceleyerek gereksinim kimlikleri,
doküman bağlantıları, izlenebilirlik matrisi, sürüm/durum başlıkları ve
gereksinim–tasarım–test–kanıt kapanışındaki yapısal kusurları raporlar.

Her koşumda karar `OK`, `HOLD` veya `INCOMPLETE` olarak verilir. `OK`,
paketin Kanıtİzi’nin seçili kontrolleri ve profil kapsamı içinde kritik kusur
bulunmadığı anlamına gelir; standart uygunluğu veya sertifikasyon anlamına
gelmez.

## Pilot kabul kapıları

- [ ] Gerçek müşteri paketiyle temiz ve kusurlu iki kabul senaryosu
- [ ] Hedef paket hash’inin koşum öncesi/sonrası değişmediği kanıtı
- [ ] Müşteri raporu ve teknik manifest ayrı teslimleri
- [ ] Yedekleme ve geri yükleme tatbikatı
- [ ] HTTPS ters vekil, güvenlik duvarı ve süreç yöneticisi kurulumu
- [ ] Container pilotu ile temiz kurulum ve healthcheck doğrulaması
- [ ] CI üzerinde pilot container build’inin başarılı olması
- [ ] SMTP ile davet ve parola sıfırlama teslimi (ve başarısızlık fallback’i)
- [ ] Müşteri veri koruma/retention sorumluluklarının sözleşmeyle netleştirilmesi
- [ ] Owner dışı kullanıcıyla yetki sınırı testi
- [ ] Organizasyonlar arası 404 izolasyon testi
- [ ] Disk kotası ve bozuk ZIP testi
- [ ] Raporun müşteri tarafından anlaşılabildiği kısa kullanıcı kabul testi

## Üretim dışı bırakılan iddialar

Kanıtİzi tek başına standart maddelerini, süreç onaylarını, elektronik
imzaları, kaynak kodu semantiğini, test geçerliliğini veya sertifikasyon
koşullarını doğrulamaz. Bu konular ayrı mühendislik ve denetçi kanıtı ister.

## Dağıtım kuralı

Yerel varsayılan (`127.0.0.1`) pilot içindir. İnternete açılmadan önce
`docs/DEPLOYMENT.md` içindeki TLS, ters vekil, güvenlik duvarı, yedekleme,
izleme ve süreç yönetimi adımları tamamlanmalıdır. Doğrudan internete açık
Python HTTP sunucusu desteklenen üretim dağıtımı değildir.

## Doğruluk ölçümü

`tools/evaluate.py`, bağımsız ground-truth paketleri üzerinde precision,
recall ve F1 üretir. Bu ölçüm yalnızca listelenen kusurların algılanmasını
ölçer; genel standart uygunluğu veya gerçek müşteri projelerinde hata oranı
garantisi değildir.

Windows/kurumsal çalışma alanlarında varsayılan geçici klasör yazılamıyorsa
değerlendirme `python tools/evaluate.py --tmp-dir .\\tmp\\eval` ile
yazılabilir bir klasöre yönlendirilebilir.

## Release gate

`python tools/release_check.py` sürüm eşleşmesini, zorunlu teslim
dosyalarını, CI test adımlarını ve katalog–YAML bütünlüğünü kontrol eder.
Bu hızlı kapı, tam `pytest` ve ground-truth koşumlarının yerine geçmez;
ikisi CI’da ayrı adımlar olarak çalışır.

Gerçek pilot sonrası üretim kararı için [GO-LIVE-CHECKLIST.md](GO-LIVE-CHECKLIST.md)
üzerindeki operasyonel kanıtlar ayrıca tamamlanmalıdır.
