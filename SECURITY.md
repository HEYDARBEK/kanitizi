# Güvenlik politikası

## Desteklenen dağıtım sınırı

Kanıtİzi varsayılan olarak yalnızca `127.0.0.1` üzerinde çalışır. Pilot veya
üretim erişimi için TLS sonlandıran bir ters vekil, güvenlik duvarı ve süreç
yöneticisi kullanılmalıdır. Python HTTP sunucusunun doğrudan internete
açılması desteklenen bir dağıtım değildir.

## Hassas veriler

Yüklenen paketler, SQLite veritabanı ve yedekler müşteri verisi kabul edilir.
Veri kökü erişim izinleriyle korunmalı, yedekler ayrı ve erişimi kısıtlı bir
konumda tutulmalı, parola/token değerleri raporlara yazılmamalıdır.

## Bildirim

Güvenlik açığı tespit ederseniz ayrıntıları herkese açık issue yerine ürün
sahibine özel ve güvenli bir kanaldan iletin. Bildirimde sürüm, etkilenen
uç nokta/komut, yeniden üretim adımları ve mümkünse güvenli bir örnek yer
alsın. Gerçek müşteri verisi veya sır paylaşmayın.

## Güvenlik kapsamı

Mevcut kontroller arasında PBKDF2 parola hash’i, HttpOnly/SameSite session,
Origin kontrolü, hız sınırlama, organizasyon izolasyonu, ZIP slip/symlink
reddi, boyut sınırları, HTML kaçışlama ve salt-okunur hedef denetimi bulunur.
Bunlar bağımsız penetration testinin veya resmi güvenlik sertifikasının
yerine geçmez.
