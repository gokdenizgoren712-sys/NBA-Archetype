# C1 — Önceki sezon arketip/overall → sonraki sezon RAPM (yalnız rapor; canlıya bağlı değil)

Kaynak: GET /api/history/rapm (public), poss_off>=2500, 1 request/season. Skor sezonları: 2013-14…2025-26 (13 sezon). Geçiş çifti: 2838. Değerlendirme ileri zincir (test sezonu T için yalnız hedef sezonu < T eğitimde). r2_oos: eğitim dönemi ortalamasına göre.

## Hedef: RAPM (test sezonları 2019-20…2025-26)

| Model | n | Pearson | r2_oos | RMSE | ortak altküme n | Pearson | r2_oos |
|---|--:|--:|--:|--:|--:|--:|--:|
| B_last_rapm | 1318 | 0.806 | 0.649 | 1.245 | 1318 | 0.806 | 0.649 |
| B_bpm | 1623 | 0.548 | 0.264 | 1.804 | 1318 | 0.584 | 0.322 |
| B_overall | 1452 | 0.576 | 0.303 | 1.754 | 1318 | 0.575 | 0.301 |
| M1_archetypes | 1623 | 0.6 | 0.325 | 1.728 | 1318 | 0.607 | 0.318 |
| M2_arch+overall+bpm+min+age | 1452 | 0.661 | 0.393 | 1.637 | 1318 | 0.657 | 0.383 |
| M3_M2+last_rapm | 1318 | 0.813 | 0.66 | 1.225 | 1318 | 0.813 | 0.66 |

Ortak altküme (n=1318) r²: geçen RAPM 0.649, M2 0.381, M3 0.66. M2 − geçen RAPM: -0.269 (%95 [-0.319, -0.22]); M3 − geçen RAPM: 0.011 (%95 [-0.0, 0.023]).

## Hedef: O (test sezonları 2019-20…2025-26)

| Model | n | Pearson | r2_oos | RMSE | ortak altküme n | Pearson | r2_oos |
|---|--:|--:|--:|--:|--:|--:|--:|
| B_last_rapm | 1318 | 0.819 | 0.669 | 0.946 | 1318 | 0.819 | 0.669 |
| B_bpm | 1623 | 0.511 | 0.228 | 1.447 | 1318 | 0.543 | 0.279 |
| B_overall | 1452 | 0.576 | 0.304 | 1.376 | 1318 | 0.579 | 0.309 |
| M1_archetypes | 1623 | 0.655 | 0.399 | 1.276 | 1318 | 0.657 | 0.393 |
| M2_arch+overall+bpm+min+age | 1452 | 0.72 | 0.482 | 1.187 | 1318 | 0.716 | 0.475 |
| M3_M2+last_rapm | 1318 | 0.831 | 0.69 | 0.915 | 1318 | 0.831 | 0.69 |

Ortak altküme (n=1318) r²: geçen RAPM 0.669, M2 0.47, M3 0.69. M2 − geçen RAPM: -0.199 (%95 [-0.247, -0.155]); M3 − geçen RAPM: 0.021 (%95 [0.008, 0.034]).

## Hedef: D (test sezonları 2019-20…2025-26)

| Model | n | Pearson | r2_oos | RMSE | ortak altküme n | Pearson | r2_oos |
|---|--:|--:|--:|--:|--:|--:|--:|
| B_last_rapm | 1318 | 0.77 | 0.592 | 0.83 | 1318 | 0.77 | 0.592 |
| B_bpm | 1623 | 0.241 | 0.053 | 1.239 | 1318 | 0.257 | 0.061 |
| B_overall | 1452 | 0.199 | 0.036 | 1.268 | 1318 | 0.197 | 0.034 |
| M1_archetypes | 1623 | 0.57 | 0.306 | 1.06 | 1318 | 0.586 | 0.326 |
| M2_arch+overall+bpm+min+age | 1452 | 0.586 | 0.323 | 1.062 | 1318 | 0.588 | 0.327 |
| M3_M2+last_rapm | 1318 | 0.774 | 0.598 | 0.823 | 1318 | 0.774 | 0.598 |

Ortak altküme (n=1318) r²: geçen RAPM 0.591, M2 0.327, M3 0.598. M2 − geçen RAPM: -0.265 (%95 [-0.311, -0.22]); M3 − geçen RAPM: 0.007 (%95 [-0.003, 0.017]).

## Otokorelasyon / sızıntı kontrolü

Aynı oyuncular, sezon t vs t-1 (n=2305): RAPM 0.826, BPM 0.759. RAPM sunucuda geçen sezonu prior aldığı için kendi otokorelasyonu mekanik olarak şişebilir; ama BPM (prior'sız) de yüksek, aradaki fark küçükse prior etkisi bu ölçümle tek başına ayrıştırılamaz (BPM kutu skorundan ve oyuncunun kalıcı kalitesinden gelir).

Fit kalitesi (CV R², sezon başına ≈0.004–0.012): ridge sezonun kendi verisinden çok az bilgi çıkarıyor; tahmin hedefi büyük ölçüde prior + küçülmeyle oluşan bir değer, bu yüzden 'geçen RAPM' taban çizgisi güçlü görünür (r≈0.8) ve arketip modelleri onun üstüne anlamlı bir şey eklemiyor (M3−taban ≤ +0.02 r²).
