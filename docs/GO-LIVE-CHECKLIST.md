# Kanıtİzi pilot → üretim geçiş kontrolü

Bu liste, kontrollü pilotun üretim erişimine açılmasından önce doldurulmalıdır.
Kutular yalnızca gerçek kanıt (komut çıktısı, kayıt, ekran görüntüsü veya test
raporu) arşivlendiğinde işaretlenir.

## Ürün ve veri doğruluğu

- [ ] Gerçek müşteri paketiyle temiz senaryo çalıştı.
- [ ] Bilinçli kusurlu paketle beklenen `HOLD`/`INCOMPLETE` sonucu alındı.
- [ ] Rapor müşteri tarafından kısa kabul testinde anlaşılır bulundu.
- [ ] Paket hash’i koşum öncesi ve sonrası karşılaştırıldı.
- [ ] Müşteri raporu ile teknik manifest ayrı teslim edildi.

## Güvenlik ve erişim

- [ ] HTTPS ters proxy ve geçerli sertifika etkin.
- [ ] Doğrudan Python HTTP portu dış internete kapalı.
- [ ] Owner dışı kullanıcıyla yetki sınırı ve organizasyon izolasyonu test edildi.
- [ ] Bağımsız güvenlik/penetrasyon değerlendirmesi tamamlandı veya risk kabulü
      yazılı olarak onaylandı.
- [ ] Veri saklama, silme ve müşteri sorumlulukları sözleşmede net.

## Operasyon

- [ ] `python tools/pilot_smoke.py --expected-version <sürüm>` başarılı.
- [ ] Yedek oluşturma, bütünlük doğrulama ve boş hedefe geri yükleme tatbikatı
      yapıldı.
- [ ] Yedek farklı disk/lokasyona kopyalanıyor ve erişimi sınırlı.
- [ ] Disk, süreç ve `/readyz` izleme uyarıları kuruldu.
- [ ] Gerçek SMTP davet/parola sıfırlama teslimi ve fallback senaryosu test edildi.
- [ ] Geri dönüş planı ve sorumlu kişi belirlendi.

## Release kanıtı

- [ ] Tam `pytest` sonucu arşivlendi.
- [ ] `tools/evaluate.py` sonucu ve F1 raporu arşivlendi.
- [ ] `tools/release_check.py` başarılı.
- [ ] Container build ve temiz kurulum başarılı.
- [ ] Onaylayan kişi, tarih ve sürüm kaydedildi.

Bu liste tamamlanmadan Kanıtİzi “kontrollü pilot için hazır” olarak
sunulabilir; “genel üretim erişimine hazır” iddiası kullanılmamalıdır.
