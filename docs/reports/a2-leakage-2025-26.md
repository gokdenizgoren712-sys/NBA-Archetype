# A2 — Örneklem-içi vs örneklem-dışı doğrulama (2025-26)

> ⚠ DÜZELTME (A2-3, docs/reports/a2-3-kullanici-kurali-2025-26.md): bu raporda "canlı protokol" = `engine.predict_components` kuantil kuralı (`s >= s.quantile(q)`). Kullanıcının gördüğü kural DEĞİL: API/versatility ham skor ≥ signatures.py ELLE eşiği, `_pick_arch` ham skor ≥ max(learned, 0.88) kullanır. Aşağıdaki F1/Jaccard değerleri kuantil kuralına aittir; kullanıcıya yansıyan sayılar A2-3 raporunda.

39 ground-truth oyuncu; 11 doğrulanabilir bileşen (≥2 pozitif). Makro F1 = doğrulanabilir bileşenlerin F1 ortalaması.
`subset` = optimizer'ın raporladığı protokol (q 40 oyuncunun kuantili olarak öğrenilir ve uygulanır). `league` = lig-kuantil uygulaması: q subset'te öğrenilir ama lig kuantili olarak uygulanır (engine.predict_components davranışı; kullanıcıya yansıyan kural değil — A2-3). `league_native` = q doğrudan lig kuantiline göre öğrenilir (öneri: öğrenme ile uygulamayı aynı protokole getirir).

## Özet

| Protokol | Örneklem-içi F1 | LOO F1 | 5-fold F1 | Örneklem-içi Jaccard | LOO Jaccard | 5-fold Jaccard |
|---|---|---|---|---|---|---|
| subset | 0.478 | 0.41 | 0.387 | 0.138 | 0.121 | 0.117 |
| league | 0.227 | 0.227 | 0.22 | 0.07 | 0.07 | 0.07 |
| league_native | 0.374 | 0.358 | 0.325 | 0.084 | 0.083 | 0.079 |

Öğrenme yok (signatures.py sabit eşikler, lig-kuantil protokolü): makro F1 **0.213**, Jaccard **0.069**.

## Bileşen bazında F1

| Bileşen | n_true | elle (league) | subset in/LOO/5f | | | league in/LOO/5f | | | league_native in/LOO/5f | | |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Engine | 7 | 0.467 | 0.625 | 0.533 | 0.444 | 0.467 | 0.467 | 0.467 | 0.56 | 0.56 | 0.519 |
| Connector | 2 | 0.174 | 0.8 | 0.667 | 0.8 | 0.211 | 0.211 | 0.182 | 0.267 | 0.267 | 0.222 |
| Creator | 2 | 0.105 | 0.0 | 0.0 | 0.0 | 0.103 | 0.103 | 0.103 | 0.143 | 0.143 | 0.125 |
| Anchor | 3 | 0.4 | 0.667 | 0.5 | 0.545 | 0.353 | 0.353 | 0.353 | 0.5 | 0.5 | 0.429 |
| Spacer | 2 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| Rim Runner | 3 | 0.0 | 0.8 | 0.8 | 0.667 | 0.0 | 0.0 | 0.0 | 0.8 | 0.667 | 0.667 |
| Shotmaker | 3 | 0.171 | 0.667 | 0.667 | 0.4 | 0.273 | 0.273 | 0.24 | 0.333 | 0.333 | 0.333 |
| Three-Level | 2 | 0.114 | 0.25 | 0.125 | 0.143 | 0.111 | 0.111 | 0.118 | 0.235 | 0.235 | 0.167 |
| Scoring | 5 | 0.294 | 0.348 | 0.273 | 0.261 | 0.227 | 0.227 | 0.227 | 0.333 | 0.333 | 0.214 |
| Stretch | 3 | 0.222 | 0.6 | 0.545 | 0.5 | 0.353 | 0.353 | 0.333 | 0.545 | 0.5 | 0.5 |
| 3-and-D | 2 | 0.4 | 0.5 | 0.4 | 0.5 | 0.4 | 0.4 | 0.4 | 0.4 | 0.4 | 0.4 |
