# Kanıtİzi Değişim Günlüğü

## 3.0.0 (2026-10-30)

**v2 özellikleri:**
- Kayıt taslağı üretici: `--draft-registry` — eksik gereksinimler için
  önerilen registry girdileri; T1 insan onayı başlığıyla YALNIZCA koşum
  çıktısına yazılır, hedef pakete asla dokunulmaz (D19).
- ReqIF ithalatı: `.reqif` dosyaları (OMG ReqIF XML — DOORS/Jama dışa
  aktarımları) gereksinim kaynağı olarak taranır; SPEC-OBJECT başına
  satır çıkarımı.
- Koşum karşılaştırma: `--compare <RUN_ID>` — önceki koşuma göre yeni /
  çözülen / değişmeyen bulgu farkı rapor ve manifesta yazılır.
- CI desteği: `--fail-on-hold` (HOLD → çıkış kodu 1) +
  `.github/workflows/audit.yml` örnek iş akışı.

**v3 özellikleri:**
- White-label: `--brand "X Danışmanlık"` — raporda "Hazırlayan" etiketi;
  web arayüzünde form alanı.
- Web arayüzünde P0 seyri görünümü (hedef başına, eski→yeni).

Kapsam dışı (bilinçli): e-posta tetikleme (dış SMTP hesabı gerektirir),
ekip aboneliği (merkezi sunucu gerektirir — yerel araç için anlamsız).

## 2.0.0

Planlanmış ara sürüm — 3.0.0 ile birlikte tek seferde teslim edildi.

## 1.5.0 (2026-10-29)

- Çok biçimli destek: .docx / .xlsx / .csv gereksinim dokümanları ve
  tablo tabanlı izlenebilirlik matrisleri (YAML yanında).
- Ön ayarlar: generic / iso26262 / iec62304 / do178c (+ özel YAML).
- ID şeması algılama, `--req-prefixes` geçersiz kılma.
- Web arayüzü (serve.py), koşum dizini (output/index.html).
- Düzeltmeler: xlsx seyrek-hücre sütun kayması (kritik), C4 kod bloğu
  yanlış-pozitifleri, C7'nin docx/Türkçe kapsamı, manifest'te ön ayar.

## 1.0.0 (2026-10-29)

- İlk çalışan sürüm: 7 deterministik check, kural tabanlı triaj,
  opsiyonel LLM özeti (Observed), D18 teslim manifestı, read-only
  SHA-256 kanıtı, çökme izolasyonu, 35 test.
