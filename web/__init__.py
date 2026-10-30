"""Kanıtİzi Web — çok kullanıcılı SaaS MVP (stdlib).

Katmanlar:
  web/db.py       — SQLite kalıcılık (orglar, kullanıcılar, projeler, paketler, koşumlar)
  web/auth.py     — kayıt/giriş, PBKDF2 parola, sunucu tarafı oturumlar
  web/multipart.py— multipart/form-data ayrıştırıcı (cgi modülü 3.13+'ta yok)
  web/storage.py  — paket deposu, zip-açma (zip-slip korumalı)
  web/runner.py   — denetim kuyruğu + işçi iş parçacıkları
  web/app.py      — HTTP yönlendirme, sayfalar, API
  webapp.py       — giriş noktası (python webapp.py)

Denetim motoru (kanitizi/cli.run_audit) DEĞİŞMEDEN kullanılır.
"""
