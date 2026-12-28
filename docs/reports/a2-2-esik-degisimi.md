# A2-2 — Eşiklerin lig kuantiline göre öğrenilmesi: değişim tablosu

> ⚠ DÜZELTME (A2-3, docs/reports/a2-3-kullanici-kurali-2025-26.md): bu raporda "canlı protokol" = `engine.predict_components` kuantil kuralı (`s >= s.quantile(q)`). Kullanıcının gördüğü kural DEĞİL: API/versatility ham skor ≥ signatures.py ELLE eşiği, `_pick_arch` ham skor ≥ max(learned, 0.88) kullanır. Aşağıdaki F1/Jaccard değerleri kuantil kuralına aittir; kullanıcıya yansıyan sayılar A2-3 raporunda.

**Sorun:** `optimize_thresholds` q'yu 40 elit oyuncunun kuantili olarak öğreniyordu, canlıda `build_score_table` aynı q'yu TÜM LİG kuantili olarak uyguluyordu; `run_validation` da persantili `isin(gt)` filtresinden sonra (yalnız 40 oyuncuda) hesaplıyordu. Raporlanan F1 canlıda tutmuyordu.
**Şimdi:** skorlar canlı `build_score_table`'dan (tüm lig, pozisyon cezalı), q ızgarası 0.50–0.975, n_true<2 ya da F1=0 olan noun atlanır (elle eşik kalır). İmza ağırlıkları, MIN_PRIMARY=0.88 ve overall DEĞİŞMEDİ.

## Eşikler (eski → yeni)

| Noun | Eski | Yeni | Yeni F1 (örneklem-içi) |
|---|---|---|---|
| 3-and-D | 0.95 | 0.975 | 0.667 |
| Anchor | 0.9 | 0.975 | 0.667 |
| Connector | 0.9 | 0.975 | 0.444 |
| Creator | 0.575 | 0.875 | 0.143 |
| Engine | 0.775 | 0.95 | 0.56 |
| Rim Runner | 0.95 | 0.875 | 0.8 |
| Scoring | 0.85 | 0.95 | 0.333 |
| Shotmaker | 0.775 | 0.975 | 0.462 |
| Spacer | 0.6 | — (elle) | — |
| Stretch | 0.625 | 0.95 | 0.545 |
| Three-Level | — | 0.95 | 0.235 |
| Two-Way | 0.55 | — (elle) | — |

Notlar: `Two-Way` eski dosyada vardı, imza kümesinde yok (ölü anahtar) → düştü. `Spacer` yeni protokolde F1=0 (ızgarada pozitifi yakalayan eşik yok) → elle eşik 0.60 kalır. 0.88'in altındaki eşikler (Creator 0.875, Rim Runner 0.875) primary_arch'ı etkilemez (MIN_PRIMARY tabanı); yalnız 'aktif mi' (active_modifiers/versatility) tarafını etkiler.

## Doğrulama (makro F1 / Jaccard, 2025-26, 39 oyuncu)

| Protokol | F1 | Jaccard |
|---|---|---|
| Elle eşikler, lig-kuantil protokolü | 0.232 | 0.075 |
| Yeni öğrenme, örneklem-içi | 0.441 | 0.086 |
| Yeni öğrenme, LOO | 0.444 | 0.084 |
| Yeni öğrenme, 5-fold | 0.347 | 0.081 |

Eski rapor (eşik 40'a göre, 0.478 in-sample) lig-kuantil protokolünde 0.227 idi; örneklem-dışı kazanç ≈ +0.12–0.21 F1 (LOO/5-fold vs elle). Jaccard (kompozit) neredeyse aynı (0.075→0.08): bileşik etiket eşleşmesini asıl sınırlayan eşik değil, pozisyon + çoklu noun bileşimi.

## primary_arch etkisi — NBA 2025-26 (582 oyuncu)

Değişen: **27** (%4.6).

| Arketip | Eski | Yeni |
|---|---|---|
| Anchor | 59 | 58 |
| Connector | 20 | 20 |
| Creator | 48 | 48 |
| Ecosystem | 6 | 26 |
| Engine | 100 | 74 |
| Finisher | 33 | 33 |
| Force | 45 | 52 |
| Hub | 6 | 6 |
| Initiator | 16 | 16 |
| Rim Runner | 85 | 85 |
| Spacer | 111 | 111 |
| Stopper | 53 | 53 |

En dikkat çekici 15 değişim (overall'a göre):

| Oyuncu | Eski → Yeni |
|---|---|
| Victor Wembanyama | Anchor → Force |
| Kawhi Leonard | Engine → Force |
| Donovan Mitchell | Engine → Ecosystem |
| Deni Avdija | Engine → Force |
| Jalen Johnson | Engine → Force |
| Jamal Murray | Engine → Ecosystem |
| LeBron James | Engine → Force |
| LaMelo Ball | Engine → Ecosystem |
| Jaylen Brown | Engine → Force |
| Anthony Edwards | Engine → Force |
| Jalen Brunson | Engine → Ecosystem |
| James Harden | Engine → Ecosystem |
| Devin Booker | Engine → Ecosystem |
| Josh Giddey | Engine → Ecosystem |
| Austin Reaves | Engine → Ecosystem |

**Yan etki:** Engine eşiği 0.775→0.95 (MIN_PRIMARY 0.88'in üstüne çıktı) → Engine primary 100→74; kaybedenlerin çoğu Ecosystem/Force'a düşüyor. Wembanyama Anchor→Force (Anchor 0.90→0.975). Elit-40 etiketleri ince, bu yön Gökdeniz'in gözüyle onaylanmalı.

**2026-27 ve diğer ligler:** `merged*.parquet` girdileri yalnız Railway volume'unda; repoda yalnız NBA 2025-26 var. Aynı tablo volume'da `python -m src.threshold_diff --old <eski.json> --season 2026-27 [--league ncaa|gleague|euroleague]` ile üretilir. Non-NBA ligler primary_arch'ı z-skor ile yeniden atadığından eşik değişimi onları daha az etkiler.
