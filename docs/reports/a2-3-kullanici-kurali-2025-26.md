# A2-3 — Kullanıcının gördüğü kural üzerinde ölçüm (2025-26)

Ölçüm raporu; canlı formül/eşikler DEĞİŞMEDİ. Kaynak: `src/live_rule_report.py`.

## 1. Doğrulama: A2-2'deki "canlı protokol" yanlış etiketlenmişti

Dispatcher'ın tespiti kodla doğrulandı:

- `api/main.py` `active_modifiers` ve modifier filtresi, `src/versatility.py` `_active_components`: **ham skor ≥ `signatures.py` ELLE eşiği**; `learned_thresholds.json` okunmaz.
- `score_compat._pick_arch`: `learned_thresholds.json` değeri **ham skor eşiği** (`score ≥ max(thr, MIN_PRIMARY=0.88)`); kuantil değil. Pratikte 0.88 tabanının altındaki öğrenilmiş değerler (Creator .575, Engine .775…) etkisiz; yalnız Anchor/Connector/Rim Runner (≥0.88) etkili.
- Kuantil kuralı (`s >= s.quantile(q)`) yalnız `engine.predict_components` `positives`'inde; `build_score_table` bunu çıktıya YAZMIYOR (`positives` kullanılmıyor).
- Sonuç: A2-2'de bildirilen F1 (0.23 → 0.44) **kuantil kuralının** sonucuydu; kullanıcıya hiç yansımıyordu, yeni q'lar API'ye olduğu gibi bağlansa da yansımazdı (ham skor eşiği olarak okununca Shotmaker .975, Stretch .95 gibi değerler neredeyse kimseyi aktif bırakmaz).

## 2. Bugünkü gerçek kural: F1 / Jaccard

- Aktif mi (ham ≥ elle eşik, tüm bileşenler): makro F1 **0.245**, Jaccard **0.078**.
- Kullanıcıya gösterilen kural (core → `primary_arch`, modifier → ham ≥ elle eşik): makro F1 **0.217**, Jaccard **0.087**.

| Bileşen | Tür | n_true | Elle eşik | Lig'de aktif | F1 (ham≥eşik) | Lig'de primary | F1 (primary) |
|---|---|--:|--:|--:|--:|--:|--:|
| Engine | core | 7 | 0.775 | 73 | 0.467 | 100 | 0.462 |
| Ecosystem | core | 1 | 0.975 | 3 | 0.5 | 6 | 0.333 |
| Hub | core | 1 | 0.74 | 18 | 0.0 | 6 | 0.0 |
| Connector | core | 2 | 0.9 | 4 | 0.5 | 20 | 0.0 |
| Creator | core | 2 | 0.785 | 32 | 0.0 | 48 | 0.0 |
| Anchor | core | 3 | 0.9 | 6 | 0.667 | 59 | 0.857 |
| Spacer | core | 2 | 0.76 | 36 | 0.0 | 111 | 0.0 |
| Finisher | core | 0 | 0.74 | 31 | 0.0 | 33 | 0.0 |
| Force | core | 1 | 0.76 | 62 | 0.069 | 45 | 0.2 |
| Initiator | core | 1 | 0.74 | 8 | 0.0 | 16 | 0.0 |
| Stopper | core | 1 | 0.8 | 23 | 0.222 | 53 | 0.0 |
| Rim Runner | core | 3 | 0.76 | 38 | 0.0 | 85 | 0.0 |
| Heliocentric | modifier | 1 | 0.93 | 28 | 0.1 |  |  |
| Pressure | modifier | 1 | 0.76 | 60 | 0.065 |  |  |
| Shotmaker | modifier | 3 | 0.775 | 55 | 0.231 |  |  |
| Three-Level | modifier | 2 | 0.72 | 59 | 0.154 |  |  |
| Scoring | modifier | 5 | 0.75 | 18 | 0.143 |  |  |
| Speed | modifier | 1 | 0.76 | 46 | 0.0 |  |  |
| All-Around | modifier | 1 | 0.45 | 146 | 0.054 |  |  |
| Gravity | modifier | 1 | 0.86 | 33 | 0.0 |  |  |
| Stretch | modifier | 3 | 0.76 | 13 | 0.286 |  |  |
| Slashing | modifier | 1 | 0.76 | 35 | 0.0 |  |  |
| Pick-and-Roll | modifier | 1 | 0.74 | 44 | 0.125 |  |  |
| 3-and-D | modifier | 2 | 0.74 | 39 | 0.25 |  |  |
| Playmaking | modifier | 0 | 0.76 | 116 | 0.0 |  |  |

## 3. Eşikleri doğrudan HAM SKOR üzerinde öğrenme

Kural: F1'i en yükselten ham eşiklerin medyanı (ızgara 0.30–0.99, adım 0.01); n_true<2 ya da F1=0 → elle eşik kalır. Örneklem dışı: LOO ve 5-fold.

| Ölçüt | Makro F1 | Jaccard |
|---|--:|--:|
| Bugünkü (ham ≥ elle) | 0.245 | 0.078 |
| Yeni (öğrenilmiş), örneklem-içi | 0.499 | 0.112 |
| Yeni, LOO | 0.397 | 0.083 |
| Yeni, 5-fold | 0.375 | 0.09 |

Lig genelinde oyuncu başına ortalama aktif bileşen: eski 1.76 → yeni 1.7.

| Bileşen | Tür | n_true | Eşik eski→yeni | Lig aktif eski→yeni | (40 dışı yeni) | F1 eski | F1 yeni in/LOO/5f | Primary tabanlı yeni eşik |
|---|---|--:|---|---|--:|--:|---|--:|
| Engine | core | 7 | 0.775 → 0.93 | 73 → 11 | 2 | 0.467 | 0.625/0.533/0.444 | 0.93 |
| Ecosystem | core | 1 | 0.975 → 0.975 (öğrenilemedi) | 3 → 3 | 0 | 0.5 | 0.5/0.5/0.5 |  |
| Hub | core | 1 | 0.74 → 0.74 (öğrenilemedi) | 18 → 18 | 9 | 0.0 | 0.0/0.0/0.0 |  |
| Connector | core | 2 | 0.9 → 0.885 | 4 → 7 | 4 | 0.5 | 0.8/0.5/0.5 | 0.885 |
| Creator | core | 2 | 0.785 → 0.72 | 32 → 77 | 51 | 0.0 | 0.143/0.0/0.0 |  |
| Anchor | core | 3 | 0.9 → 0.87 | 6 → 9 | 5 | 0.667 | 0.571/0.5/0.5 | 0.89 |
| Spacer | core | 2 | 0.76 → 0.76 (öğrenilemedi) | 36 → 36 | 36 | 0.0 | 0.0/0.0/0.0 |  |
| Finisher | core | 0 | 0.74 → 0.74 (öğrenilemedi) | 31 → 31 | 30 | 0.0 | 0.0/0.0/0.0 |  |
| Force | core | 1 | 0.76 → 0.76 (öğrenilemedi) | 62 → 62 | 34 | 0.069 | 0.069/0.069/0.069 |  |
| Initiator | core | 1 | 0.74 → 0.74 (öğrenilemedi) | 8 → 8 | 7 | 0.0 | 0.0/0.0/0.0 |  |
| Stopper | core | 1 | 0.8 → 0.8 (öğrenilemedi) | 23 → 23 | 15 | 0.222 | 0.222/0.222/0.222 |  |
| Rim Runner | core | 3 | 0.76 → 0.72 | 38 → 62 | 60 | 0.0 | 0.8/0.8/0.8 |  |
| Heliocentric | modifier | 1 | 0.93 → 0.93 (öğrenilemedi) | 28 → 28 | 9 | 0.1 | 0.1/0.1/0.1 |  |
| Pressure | modifier | 1 | 0.76 → 0.76 (öğrenilemedi) | 60 → 60 | 30 | 0.065 | 0.065/0.065/0.065 |  |
| Shotmaker | modifier | 3 | 0.775 → 0.925 | 55 → 3 | 0 | 0.231 | 0.667/0.667/0.667 |  |
| Three-Level | modifier | 2 | 0.72 → 0.83 | 59 → 22 | 8 | 0.154 | 0.25/0.235/0.211 |  |
| Scoring | modifier | 5 | 0.75 → 0.7 | 18 → 65 | 43 | 0.143 | 0.37/0.24/0.24 |  |
| Speed | modifier | 1 | 0.76 → 0.76 (öğrenilemedi) | 46 → 46 | 45 | 0.0 | 0.0/0.0/0.0 |  |
| All-Around | modifier | 1 | 0.45 → 0.45 (öğrenilemedi) | 146 → 146 | 110 | 0.054 | 0.054/0.054/0.054 |  |
| Gravity | modifier | 1 | 0.86 → 0.86 (öğrenilemedi) | 33 → 33 | 18 | 0.0 | 0.0/0.0/0.0 |  |
| Stretch | modifier | 3 | 0.76 → 0.71 | 13 → 29 | 22 | 0.286 | 0.6/0.222/0.364 |  |
| Slashing | modifier | 1 | 0.76 → 0.76 (öğrenilemedi) | 35 → 35 | 32 | 0.0 | 0.0/0.0/0.0 |  |
| Pick-and-Roll | modifier | 1 | 0.74 → 0.74 (öğrenilemedi) | 44 → 44 | 29 | 0.125 | 0.125/0.125/0.125 |  |
| 3-and-D | modifier | 2 | 0.74 → 0.785 | 39 → 14 | 13 | 0.25 | 0.667/0.667/0.4 |  |
| Playmaking | modifier | 0 | 0.76 → 0.76 (öğrenilemedi) | 116 → 116 | 86 | 0.0 | 0.0/0.0/0.0 |  |

### En belirgin değişen 10 oyuncu (aktif bileşen kümesi, tüm lig)

| Oyuncu | Eklenen | Düşen | Aktif sayısı eski→yeni |
|---|---|---|---|
| Austin Reaves | Creator, Scoring | Engine, Shotmaker, Three-Level | 9 → 8 |
| Ryan Rollins | Creator | Engine, Shotmaker, Three-Level | 7 → 5 |
| Brandon Ingram | Scoring | Engine, Shotmaker, Three-Level | 6 → 4 |
| Scottie Barnes | Connector, Creator, Anchor | Shotmaker | 6 → 8 |
| CJ McCollum | Creator | Engine, Shotmaker, Three-Level | 8 → 6 |
| Walker Kessler | Connector, Rim Runner, Stretch | 3-and-D | 5 → 7 |
| Franz Wagner | Creator, Scoring | Engine, Shotmaker | 8 → 8 |
| Nikola Jokić | Creator, Scoring | Shotmaker, Three-Level | 11 → 11 |
| Keyonte George | Creator, Scoring | Engine, Shotmaker | 8 → 8 |
| Pascal Siakam | Creator, Scoring | Shotmaker, Three-Level | 7 → 7 |

## 4. Dikkat — yalnız elit 40 ile öğrenme yanlılığı

- Ground truth 40 elit oyuncu; etiketler oyuncu başına 2–4 bileşenle sınırlı (etiketlenmeyen ≠ olumsuz) ve tüm negatifler de elit. Eşik yönü bileşene göre karışık: Engine .775→.93, Shotmaker .775→.925, 3-and-D .74→.785, Three-Level .72→.83 YUKARI (elit oyuncular arasında ayrım için; lig aktifliği 73→11, 55→3 gibi sert düşer); Scoring .75→.70, Creator .785→.72, Rim Runner .76→.72, Stretch .76→.71 AŞAĞI (lig aktifliği 18→65, 32→77, 38→62, 13→29: 40'ın dışında yüzlerce rol oyuncusu aktif olur).
- Yani öğrenilen eşikler rol oyuncularında hem fazla kısabilir (Engine/Shotmaker/3-and-D: rol oyuncusu bu etiketi neredeyse hiç alamaz) hem fazla gevşetebilir (Scoring/Creator/Rim Runner). Elit-40 dışında etiket olmadığından hangisinin doğru olduğu ölçülemez.
- n_true 2–5 olan bileşenlerde eşik bir-iki oyuncuya bağlı: örneklem-içi 0.499 → LOO 0.397 → 5-fold 0.375 makro F1; kompozit Jaccard kazancı örneklem dışında küçük (0.078 → 0.083/0.090). 12 bileşende (n_true<2 ya da F1=0) öğrenme yapılamadı, eşik değişmedi.
- Sonuç: yeni eşikler öneri değil ölçümdür; canlıya bağlamak için elit-40 dışı (rol oyuncusu) etiketler gerekir.
