# A2-2 varyant ölçümü + B2 önerilerinin etkisi (2025-26, ölçüm; canlı davranış değişmedi)

> ⚠ DÜZELTME (A2-3, docs/reports/a2-3-kullanici-kurali-2025-26.md): bu raporda "canlı protokol" = `engine.predict_components` kuantil kuralı (`s >= s.quantile(q)`). Kullanıcının gördüğü kural DEĞİL: API/versatility ham skor ≥ signatures.py ELLE eşiği, `_pick_arch` ham skor ≥ max(learned, 0.88) kullanır. Aşağıdaki F1/Jaccard değerleri kuantil kuralına aittir; kullanıcıya yansıyan sayılar A2-3 raporunda.

## 1) A2-2: eski / yeni / varyant

Varyant = primary_arch eşikleri ESKİ, 'aktif mi' (active_modifiers/versatility, F1/Jaccard) tarafı YENİ. Varyantta primary eski tablodan, aktif-mi ölçütleri yeni eşiklerden gelir.

| | Makro F1 (örneklem-içi / LOO / 5-fold) | Jaccard (in / LOO / 5-fold) | primary == etiketteki çekirdek noun |
|---|---|---|---|
| Eski (elle eşikler) | 0.232 (lig-kuantil protokolü) | 0.075 | **11/22** |
| Yeni (c1b493b) | 0.441 / 0.444 / 0.347 | 0.086 / 0.084 / 0.081 | **6/22** |
| Varyant | 0.441 / 0.444 / 0.347 (aktif-mi yeni) | 0.086 / 0.084 / 0.081 | **11/22** |

Yeni eşiklerde etiketi çekirdek Engine olan şu oyuncular primary'de kaybedildi: Jalen Brunson (Engine→Ecosystem), Anthony Edwards (Engine→Force), Stephen Curry (Engine→Ecosystem), Donovan Mitchell (Engine→Ecosystem), James Harden (Engine→Ecosystem). Kazanılan: yok.
Sonuç: yeni eşiklerin F1 kazancı 'aktif mi' yüzeyinden geliyor; primary_arch etiket uyumu 11→6'ya düşüyor. Varyant (primary eski, aktif-mi yeni) iki kazancı da korur: F1/Jaccard yeni eşiklerle, primary uyumu eskisi gibi 11/22. Uygulanması için primary seçimi `percentile_threshold` yerine eski eşik tablosunu (ya da Engine/Anchor için MIN_PRIMARY tavanını) kullanmalı — `score_compat._pick_arch` değişikliği, ONAY gerekir.

## 2) B2 önerilerinin tek tek etkisi

Tek tek, imza ağırlıkları toplam 1'e yeniden normalize. Eşikler elle (signatures.py), primary ölçümü ESKİ learned eşikleriyle.

| Değişiklik | Manual F1 | LOO F1 | Manual Jaccard | primary eşleşme |
|---|---|---|---|---|
| Scoring: FGA düş, TS_PCT'e ver | 0.232 → 0.238 | 0.444 → 0.441 | 0.075 → 0.075 | 11/22 → 11/22 |
| Finisher: FG_PCT ağırlığı ×0.5 | 0.232 → 0.232 | 0.444 → 0.444 | 0.075 → 0.075 | 11/22 → 11/22 |
| Spacer: FG3A düş | 0.232 → 0.232 | 0.444 → 0.444 | 0.075 → 0.076 | 11/22 → 11/22 |
| Pressure: FTM düş | 0.232 → 0.232 | 0.444 → 0.444 | 0.075 → 0.075 | 11/22 → 11/22 |
| Engine: USG_TEAM_REL düş | 0.232 → 0.232 | 0.444 → 0.458 | 0.075 → 0.075 | 11/22 → 10/22 |

Okuma: hiçbir değişiklik ölçülebilir bir kazanç göstermiyor (|ΔF1| ≤ 0.006; ground-truth 39 oyuncu, bileşen başına 2–7 pozitif, bu çözünürlüğün altında). Engine'de USG_TEAM_REL'in düşmesi LOO F1'i +0.014 artırır ama primary uyumunu 11→10 düşürür. **Öneri tablosu:** metrik çift sayımları ölçülebilir şekilde zarar vermiyor; mevcut doğrulama setiyle değişiklik gerekçelendirilemez → imzalar aynen kalsın, kararı etiket kümesi genişleyince (daha çok ground-truth) yeniden ölç.
