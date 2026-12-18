# Veri koruma ve müşteri verisi sözleşmesi

**Sürüm:** 4.4.4  
**Kapsam:** Kanıtİzi kontrollü pilot dağıtımı

## Veri akışı

- Yüklenen paketler yalnızca seçilen Kanıtİzi veri köküne yazılır.
- Denetim motoru hedef paketi salt-okunur okur; koşum öncesi/sonrası özet
  ile değişmediğini doğrular.
- Web koşumlarında LLM özeti varsayılan olarak kapalıdır; müşteri paketi
  dış bir modele gönderilmez.
- SMTP etkinse yalnızca davet/parola bağlantısı e-postaya gönderilir.
  Paket içeriği, bulgular veya parola SMTP mesajına konmaz.
- Raporlarda sunucu dosya yolu yerine paket görüntü adı kullanılır.

## Saklanan veriler

- Organizasyon, kullanıcı, proje, paket ve koşum metadata’sı
- Yüklenen paket dosyaları
- Raporlar, manifest’ler, bulgular ve audit kayıtları
- Oturum token’larının yalnızca hash’leri
- Davet ve parola sıfırlama token’larının yalnızca hash’leri
- Yedek arşivleri (operatör yapılandırmasına bağlı)

## Saklanmayanlar

- Düz metin parolalar
- Oturum/davet/parola token’larının düz metin kopyaları
- SMTP parolası (yalnızca çalışma ortamından okunur)
- Web koşumlarında müşteri verisinin LLM sağlayıcısına gönderimi

## Müşteri sorumlulukları

Pilot sahibi veri kökünü ve yedekleri erişim izinleriyle korumalı, yedekleri
ayrı güvenli konumda saklamalı, retention/silme süresini sözleşmede belirlemeli
ve production erişimini TLS sonlandıran ters vekil arkasından vermelidir.

Bu belge bağımsız hukuk danışmanlığı, KVKK/GDPR uygunluk sertifikası veya
penetration test raporu değildir; veri işleme sözleşmesiyle birlikte
değerlendirilmelidir.
