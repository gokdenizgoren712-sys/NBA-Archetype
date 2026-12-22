# 2025-26 tahmini Gravity özelliği — canlıya bağlandı

Onay: Gökdeniz (2026-12-22). Kapsam: yalnız 2025-26 NBA; yalnız P(bileşik ≥ 0,86) ≥ 0,80 kuralını geçen, NBA.com Gravity listesinde olmayan oyuncu (dakika ≥12, GP ≥10). Kuralı geçen: **1 oyuncu** (Stephen Curry: tahmin 0,982, P 0,82, 30,9 dk, 43 maç). Başka oyuncu geçmedi.

## Nasıl çalışıyor
- Tahmin skor dosyasına YAZILMAZ; `data/2025-26__gravity_estimates.json`'da durur, API okurken kaplar. Gerçek NBA değeri (nötr 0,5 dışı) varsa kaplanmaz.
- API alanları: `estimated_modifiers: ["Gravity"]` (oyuncu listesi, /scores, tarihsel /scores) ve `gravity_estimated: true`; `active_modifiers` Gravity'yi içerir; `modifier=Gravity` filtresi bulur; `score_Gravity` kaplanmış değeri verir, ham tahmin `est_score_Gravity`.
- Overall, primary_arch ve başka oyuncunun hiçbir hücresi değişmez (testle tüm tablo önce/sonra karşılaştırıldı: tek değişen hücre bu oyuncunun `score_Gravity`'si).
- 2026-27 tahmini BAĞLI DEĞİL. İmza ağırlıkları, eşikler, MIN_PRIMARY değişmedi.

## Duo / beşli skor etkisi (önce → sonra)

Duo (≥250 dk, 10 ikili): ortalama +0.013, aralık +0.011…+0.024 (eski ölçümle aynı: +0,011…+0,024).

| İkili | Takım | Dk | Önce | Sonra | Fark |
|---|---|---|---|---|---|
| S. Curry - J. Butler III | GSW | 593 | 0.550 | 0.574 | +0.024 |
| S. Curry - M. Moody | GSW | 615 | 0.658 | 0.680 | +0.022 |
| S. Curry - D. Green | GSW | 889 | 0.635 | 0.646 | +0.011 |
| S. Curry - B. Podziemski | GSW | 601 | 0.528 | 0.539 | +0.011 |
| S. Curry - G. Payton II | GSW | 425 | 0.642 | 0.653 | +0.011 |
| S. Curry - Q. Post | GSW | 383 | 0.662 | 0.673 | +0.011 |
| S. Curry - W. Richard | GSW | 296 | 0.628 | 0.640 | +0.011 |
| A. Horford - S. Curry | GSW | 292 | 0.670 | 0.681 | +0.011 |
| S. Curry - J. Kuminga | GSW | 266 | 0.616 | 0.627 | +0.011 |
| S. Curry - D. Melton | GSW | 250 | 0.546 | 0.558 | +0.011 |

Beşli (≥100 dk): S. Curry - J. Butler III - D. Green - M. Moody - Q. Post: 0.871 → 0.879 (+0.008)

Not: duo/beşli etkisi yalnız 2025-26 tablosunu kullanan uçlarda görünür (örn. /api/historical/2025-26/*); `data/2025-26__duo_compat.parquet` gibi önceden üretilmiş dosyalar değişmedi.
