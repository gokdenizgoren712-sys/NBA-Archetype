# D2 — Gerçeklik kontrolleri (2025-26)

Salt rapor, hiçbir şey düzeltilmedi. **16/17 OK**, 1 UYARI.

| # | Kontrol | Değer | Kural | Durum | Not |
|---|---|---|---|---|---|
| 1 | Skorlar [0,1] aralığında | 0.998 | min≥0 ve max≤1 | OK | min=0.003 |
| 2 | PLAYER_ID tekil | 0.0 | çift kayıt = 0 | OK |  |
| 3 | Yaş makul (18–45) | 41.0 | min≥18, max≤45 | OK | min=19 |
| 4 | Boy makul (60–94 inç) | 88.0 | 60≤boy≤94 | OK | min=67 |
| 5 | primary_arch tek noun'a yığılmıyor | 0.191 | en büyük pay ≤ %25 | OK | Spacer |
| 6 | Her çekirdek noun en az bir primary | 0.0 | eksik = 0 | OK |  |
| 7 | GP≥20 oyuncuların primary_arch'ı var | 0.0 | NaN = 0 | OK |  |
| 8 | overall_score ↔ BPM (Spearman) | 0.877 | ≥ 0.60 | OK |  |
| 9 | overall_score ↔ NET_RATING (Spearman) | 0.496 | ≥ 0.20 | OK |  |
| 10 | Çok az dakikalıda (eff<100) overall boş | 0.0 | dolu = 0 | OK |  |
| 11 | Spacer ↔ FG3A | 0.646 | ≥ 0.50 | OK |  |
| 12 | Ecosystem ↔ AST | 0.939 | ≥ 0.50 | OK |  |
| 13 | Stopper ↔ STL+BLK | 0.789 | ≥ 0.30 | OK |  |
| 14 | Anchor ↔ boy | 0.716 | ≥ 0.30 | OK |  |
| 15 | C'ler Rim Runner'da, guard'lar Initiator'da önde | 0.103 | iki fark da > 0 | OK | RimRunner C−G=0.556, Initiator G−C=0.103 |
| 16 | overall_score dağılımı (p10<p50<p90 ve p90−p10 ≥ 0.3) | 0.293 | yayılım ≥ 0.3 | UYARI | p10=0.32 p50=0.45 p90=0.61 |
| 17 | Ground-truth elitlerin ort. overall persantili | 0.919 | ≥ 0.80 | OK | n=38; en düşük: [(0.62, 'Lauri Markkanen'), (0.73, 'Pascal Siakam'), (0.8, 'Franz Wagner')] |
