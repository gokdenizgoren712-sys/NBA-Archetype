# Gravity tahmini — etki listesi (2025-26; yalnız rapor, canlıya bağlı değil)

Kural: listede olmayan oyuncuya varyant A tahmini, P(gerçek bileşik ≥ 0.86) ≥ 0.80 ise 'Gravity özelliği'. Artık SD 0.132. Dakika tabanı (12.0 mpg, 10 GP) uygulanmış.

## 3. Kalibrasyon (OOF, 234 listedeki oyuncu)

| P eşiği | n | gerçekten geçen | pay |
|--:|--:|--:|--:|
| ≥0.5 | 20 | 15 | 0.75 |
| ≥0.6 | 13 | 11 | 0.846 |
| ≥0.7 | 4 | 4 | 1.0 |
| ≥0.8 | 2 | 2 | 1.0 |
| ≥0.9 | 1 | 1 | 1.0 |

Gerçekte eşiği geçen: 32/234.

Dakikaya göre tahmin hatası (OOF; az oynayan gürültüsü):

| mpg | n | medyan mutlak hata | artık SD |
|---|--:|--:|--:|
| 0-15 | 18 | 0.083 | 0.147 |
| 15-20 | 44 | 0.074 | 0.113 |
| 20-25 | 55 | 0.058 | 0.113 |
| 25-30 | 62 | 0.107 | 0.143 |
| 30-99 | 55 | 0.103 | 0.144 |

## 1. Kazananlar (P≥0.80, tabanı geçen): 1 oyuncu (tabansız 1)

| Oyuncu | Takım | mpg | GP | Tahmin | P |
|---|---|--:|--:|--:|--:|
| Stephen Curry | GSW | 30.9 | 43 | 0.982 | 0.821 |

## 2. Duo / lineup etkisi (nötr 0.50 → tahmin)

Lineup (≥100 dk, kazanan içeren): {'n': 1, 'mean_delta': 0.008, 'max_delta': 0.008, 'min_delta': 0.008}

| Lineup | Takım | dk | Kazanan | önce | sonra | Δ | Spacing önce → sonra |
|---|---|--:|---|--:|--:|--:|---|
| S. Curry - J. Butler III - D. Green - M. Moody - Q. Post | GSW | 125 | Stephen Curry | 0.871 | 0.879 | +0.008 | 0.74 → 0.756 |

Duo (≥250 dk, kazanan içeren): {'n': 10, 'mean_delta': 0.0134, 'max_delta': 0.024, 'min_delta': 0.011}

| Duo | Takım | dk | Kazanan | önce | sonra | Δ |
|---|---|--:|---|--:|--:|--:|
| S. Curry - J. Butler III | GSW | 593 | Stephen Curry | 0.55 | 0.574 | +0.024 |
| S. Curry - M. Moody | GSW | 615 | Stephen Curry | 0.658 | 0.68 | +0.022 |
| S. Curry - D. Green | GSW | 889 | Stephen Curry | 0.635 | 0.646 | +0.011 |
| S. Curry - B. Podziemski | GSW | 601 | Stephen Curry | 0.528 | 0.539 | +0.011 |
| S. Curry - G. Payton II | GSW | 425 | Stephen Curry | 0.642 | 0.653 | +0.011 |
| S. Curry - Q. Post | GSW | 383 | Stephen Curry | 0.662 | 0.673 | +0.011 |
| S. Curry - W. Richard | GSW | 296 | Stephen Curry | 0.628 | 0.64 | +0.011 |
| A. Horford - S. Curry | GSW | 292 | Stephen Curry | 0.67 | 0.681 | +0.011 |
| S. Curry - J. Kuminga | GSW | 266 | Stephen Curry | 0.616 | 0.627 | +0.011 |
| S. Curry - D. Melton | GSW | 250 | Stephen Curry | 0.546 | 0.558 | +0.011 |
