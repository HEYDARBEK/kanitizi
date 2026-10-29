# Kanıtİzi — Kanıtlı İzlenebilirlik Denetçisi

**Sürüm:** 0.2.0 · **Durum:** v1.5 (ticari MVP çekirdeği) — uçtan uca demo edilir

Tek-ajanlı, **salt-okunur** dokümantasyon paketi denetim aracı. "Agentic AI
System Blueprint" mühendislik disiplininden türetilmiştir: her bulgu kanıtlı,
her iddia seviyelidir (`Verified`/`Observed`), her koşum bir D18 teslim
manifestı üretir. Ticari yön: izlenebilirlik denetimi pazarı (ISO 26262 /
IEC 62304 / DO-178C tabi küçük tedarikçiler ve danışmanlar) için çekirdek.

**Sıfır pip bağımlılığı** — Word (.docx) ve Excel (.xlsx) okuma/yazma
dahil her şey Python stdlib ile (zipfile + ElementTree).

## Kullanım

```bash
# Markdown/YAML paketi (ör. Blueprint)
python run.py --target "C:/.../Agentic AI System Blueprint" --out output

# Word SRS + Excel izlenebilirlik matrisi (ticari senaryo)
python run.py --target demo/customer-package --preset iso26262

# Web arayüzü (yalnız 127.0.0.1)
python serve.py                # http://127.0.0.1:8765

# Seçenekler
python run.py --target <paket> --no-llm          # yalnız deterministik çekirdek
python run.py --target <paket> --checks C5,C6    # check alt kümesi
python run.py --target <paket> --req-prefixes REQ,SAF   # önek geçersiz kılma
```

Opsiyonel LLM özeti için ortam değişkenleri: `KANITIZI_LLM_BASE_URL`,
`KANITIZI_LLM_API_KEY`, `KANITIZI_LLM_MODEL`, `KANITIZI_LLM_TIMEOUT`.
LLM yoksa ya da hata verirse şablon özetine düşer (düşme sebebi
manifest'e yazılır); **bulgu kümesi asla etkilenmez**.

## Kontroller

| Check | Ad | Kural kaynağı (validation-protocol §1) |
|---|---|---|
| C1 | yaml_parse_contract | YAML parse + sözleşme alanları + komut referans kapanışı |
| C2 | schema_validate | JSON Schema geçerliliği + pozitif/negatif kontrol zarfları |
| C3 | xref_docs_closure | D-doküman çapraz referans kapanışı |
| C4 | link_check | Markdown yerel link bütünlüğü (kod blokları hariç) |
| C5 | traceability_closure | Gereksinim → registry izlenebilirlik kapanışı (release blocker) |
| C6 | id_uniqueness | Yinelenen/sarkık (dangling) id denetimi |
| C7 | header_meta | Version/Status başlık beyanları (md/txt/**docx**, Sürüm/Durum dahil) |

## Çok biçimli destek (v1.5)

- **Gereksinim dokümanları:** .md, .txt, **.docx** (paragraf + tablo)
- **Kayıt/izlenebilirlik matrisi:** YAML **veya** .csv / **.xlsx**
  (başlıkta `ID`/`Requirement` sütunu aranır; Design/Test/Evidence
  başlıkları eş-anlamlılarla eşlenir)
- **Ön ayarlar:** `generic` (varsayılan), `iso26262`, `iec62304`,
  `do178c` — hangi öneklerin gereksinim sayıldığını ve hangi bağlantı
  alanlarının zorunlu olduğunu belirler; `--preset <yaml-yolu>` ile
  özel ön ayar
- **ID şeması algılama:** müşteri `REQ-100`/`SAF-01` yazıyorsa paketin
  kendi düzeni raporlanır (bilgi amaçlı)

## Mimari

```
keşif (discovery.py) → hash öncesi (hashutil.py) → 7 deterministik check
→ deterministik triaj (agent.py: öncelik + iddia seviyesi)
→ opsiyonel LLM özeti (her zaman Observed)
→ hash sonrası (read-only kanıtı) → rapor (render.py) + findings.jsonl
+ run_manifest.json → output/<run_id>/ (+ index.html)
```

Ofis ayrıştırıcı (`office.py`) ve üretici (`officegen.py`, yalnız test/demo)
adaptör katmanında yaşar; çekirdek check'ler dosya biçiminden bağımsızdır
(D01 §5.11). xlsx okuyucu sütun konumunu hücre `r` referansından çözer —
seyrek satırlarda kayma olmaz (regresyon testli).

İlkeler: model çıktısı güvenilmez girdidir (öncelik ataması kural tabanlı);
bir check çökerse koşum devam eder; hedef pakete asla yazılmaz (koşum
öncesi/sonrası SHA-256 özeti ile kanıtlanır).

## Testler

```bash
python -m unittest discover -s tests -v    # 35 test
```

Kapsam: A1 birim (bilinen-doğru/hatalı fixture), A2 tekrarlanabilirlik,
A3 read-only hash kanıtı, A6 çökme izolasyonu, ofis ayrıştırıcı birim
testleri, seyrek-xlsx sütun hizası regresyonu, csv/xlsx matris senaryoları,
ön ayar yükleyici, web arayüzü duman testi.

## Kanıt / Teslim (D18)

Her koşum: `report.md` + `report.html` + `findings.jsonl` +
`run_manifest.json` (run_id, süre, ön ayar, LLM kullanımı/düşme sebebi,
hedef hash'leri, check sonuçları, bilinen sınırlamalar). Bulgular
`Verified`; LLM özeti `Observed`; `Accepted` iddiası üretilmez.

## Demo

```bash
python demo/build_package.py   # Word SRS + Excel matris üretir (bilinçli boşluklarla)
python run.py --target demo/customer-package --preset iso26262
```

Bilinçli boşluklar: REQ-004/005/006 matriste yok (P0), REQ-003'ün test
hücresi sarkık referans (TEST-999) ve kanıt hücresi boş, SRS'te Status
yok, README'de kırık link.

## Yol haritası

- v2: onaylı kayıt taslağı üretimi (T1 — çıktıya yazılır, hedefe asla;
  insan onayı ile uygulanır), e-posta tetikleme, ReqIF ithalatı
- v3: danışman white-label, ekip aboneliği
