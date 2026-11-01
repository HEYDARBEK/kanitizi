# Değerlendirilebilirlik Fixtures (v4.4)

Bu klasördeki paketler **elle yazılmış** test vakalarıdır; beklenen
sonuçlar koşum çıktısından türetilmemiştir (bağımsız beklenenler).

| Paket | Amaç | Elle beklenen (generic ile) |
|---|---|---|
| `good` | tam kapanışlı minimal paket | OK, 0 bulgu |
| `wrong-profile` | UR önekli paket (iso26262 ile koşulur) | INCOMPLETE: profil uygulanamaz; generic ile OK |
| `missing-column` | registry'de `tests` kolonu hiç yok | INCOMPLETE: zorunlu kolon eksik |
| `empty-values` | `tests` kolonu var, değeri boş | OK + 1 P2 uyarı (mevcut davranış korunur) |
| `no-requirements` | dokümanlarda hiç gereksinim id'si yok | INCOMPLETE: önek eşleşmesi yok + orphan P2 |
