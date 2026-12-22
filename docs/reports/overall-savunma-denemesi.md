# Genel puana savunma denemesi (YALNIZ RAPOR — canlıya bağlı değil)

Soru: genel puan (overall) savunmayı neredeyse hiç yordamıyor (sonraki sezon D-RAPM r² ≈ 0,04). Savunmayı puana katarsak ne kazanırız, ne kaybederiz?

## Özet

- Sonuç: puana savunma sinyali eklenince sonraki sezon savunma yordaması yaklaşık üç katına çıkıyor (r² 0.036 → 0.102), ama bedeli hücum yordamasının düşmesi (0.307 → 0.226). Toplam RAPM'e net kazanç küçük: 0.306 → 0.325 (%95 aralığı +0.004…+0.035).
- Tek önerim: **A+B yarı yarıya (RAPM kullanmaz)** (seçenek AB), w = 0.4. RAPM kullanmıyor, bu yüzden geçen sezon RAPM'i olmayan oyuncu da aynı kuralla puanlanır. Ayrıntı ve kısıtlar en altta.
- Geçen sezon D-RAPM'ini kullanan seçenek (C) en yüksek sayıyı veriyor ama güvenme: RAPM'le RAPM sızıntısı var (aşağıda). C'yi yalnız üst sınır olarak oku.

## Ne denedik

Hepsi `yeni = eski_overall + w · std(overall) · z(sinyal)` biçiminde; sinyal sezon içinde z-skor. Eski overall (0,60 bileşen + 0,40 BPM) olduğu gibi duruyor; imza ağırlıkları, eşikler, MIN_PRIMARY dokunulmadı.

- **A** — arketip savunma sinyali
- **B** — DBPM
- **AB** — A+B yarı yarıya (RAPM kullanmaz)
- **C** — geçen sezon D-RAPM

- A: 25 skor sütunundan, geçmiş sezon geçişleriyle (özellik T-1, hedef T) ridge ile öğrenilen 'sonraki sezon D-RAPM' tahmini. RAPM'i özellik olarak KULLANMAZ; herkes için hesaplanır.
- B: sezon içi z(DBPM). Not: DBPM zaten BPM'in yarısı olarak overall'ın %40'lık kısmında var; B bunu bir kez daha, ayrıca sayar.
- AB: A ile B'nin yarı yarıya karışımı.
- C: geçen sezonun D-RAPM'i (z). **Geçen sezon RAPM'i olmayan oyuncuya ne olur:** sinyal 0 sayılır, yani puanı DEĞİŞMEZ (A, B, AB'de herkesin sinyali var). 2025-26'da puanı olan 343 oyuncunun %20'inin RAPM'i yok (2500 sahalık-hücum olmaması ya da yeni oyuncu).

## Nasıl ölçtük (sezon dışı)

- Hedef: bir SONRAKİ sezonun RAPM'i (toplam, hücum O, savunma D). Test sezonları 2019-20…2025-26; her biri için w ve ridge YALNIZ hedef sezonu o sezondan önce olan geçişlerden seçilir/öğrenilir (gelecek sızıntısı yok).
- Aynı veride seçip aynı veride puanlama yok: A'nın eğitim sinyali 'sezon-bırak' (LOSO) ile üretilir, yani her eğitim sezonunun sinyali o sezonun hedefini görmeden öğrenilmiş modelden gelir. w, eğitim sezonlarındaki toplam RAPM r²'sine göre grid'den seçilir.
- Puan → RAPM çevirisi tek değişkenli doğru (eğitimde öğrenilir). r² = test sezonunun, eğitim ortalamasına göre. Havuz: 1452 oyuncu-sezon.

**SIZINTI (açıkça):** Yayımlanan RAPM, her sezon geçen sezonun RAPM'ini 'prior' alıp ona doğru küçültülüyor. Yani 'geçen sezon D-RAPM'i → bu sezon RAPM' kısmen mekanik olarak iyidir (RAPM ile RAPM). Bu yüzden C'nin sayıları şişiktir ve karar verirken A/B/AB'ye bakmak daha güvenli; C'yi ancak 'üst sınır' olarak oku. Ayrıca RAPM kendisi hâlâ gürültülü (sezon başına CV r² yalnız ≈ 0,004–0,012).

## Sonuçlar (havuzlanmış, 2019-20…2025-26)

| Seçenek | Seçilen w (çoğu sezon) | r² toplam RAPM | r² hücum O | r² savunma D | toplam kazancı %95 | D kazancı %95 |
|---|--:|--:|--:|--:|--:|--:|
| Taban (eski overall) | — | 0.306 | 0.307 | 0.036 | — | — |
| A arketip savunma sinyali | 0.3 | 0.324 | 0.226 | 0.101 | +0.004…+0.031 | +0.051…+0.077 |
| B DBPM | 0.6 | 0.321 | 0.215 | 0.108 | -0.002…+0.032 | +0.054…+0.088 |
| AB A+B yarı yarıya (RAPM kullanmaz) | 0.4 | 0.325 | 0.226 | 0.102 | +0.004…+0.035 | +0.051…+0.079 |
| C geçen sezon D-RAPM | 0.8 | 0.434 | 0.173 | 0.293 | +0.100…+0.161 | +0.225…+0.287 |

### Ağırlık duyarlılığı (seçenek AB, sabit w; her w için aynı eğitim kalibrasyonu)

| w | r² toplam | r² O | r² D |
|--:|--:|--:|--:|
| 0.0 | 0.306 | 0.307 | 0.036 |
| 0.1 | 0.315 | 0.287 | 0.052 |
| 0.2 | 0.321 | 0.266 | 0.068 |
| 0.3 | 0.324 | 0.245 | 0.085 |
| 0.4 | 0.325 | 0.226 | 0.102 |
| 0.6 | 0.321 | 0.190 | 0.134 |
| 0.8 | 0.314 | 0.159 | 0.162 |
| 1.0 | 0.304 | 0.133 | 0.186 |
| 1.5 | 0.278 | 0.087 | 0.231 |

### Test sezonu başına (taban → AB, toplam RAPM r²)

| Sezon | n | Taban | AB | w |
|---|--:|--:|--:|--:|
| 2019-20 | 195 | 0.271 | 0.265 | 0.4 |
| 2020-21 | 194 | 0.289 | 0.305 | 0.4 |
| 2021-22 | 210 | 0.346 | 0.352 | 0.4 |
| 2022-23 | 218 | 0.143 | 0.161 | 0.4 |
| 2023-24 | 214 | 0.358 | 0.410 | 0.4 |
| 2024-25 | 212 | 0.334 | 0.375 | 0.4 |
| 2025-26 | 209 | 0.327 | 0.338 | 0.4 |

## 2025-26: ilk 30 (öneri AB, w = 0.4)

| # | Eski | Eski puan | # | Yeni | Yeni puan |
|--:|---|--:|--:|---|--:|
| 1 | Nikola Jokić (DEN, C) | 0.870 | 1 | Nikola Jokić (DEN, C) | 0.955 |
| 2 | Shai Gilgeous-Alexander (OKC, PG) | 0.829 | 2 | Victor Wembanyama (SAS, C) | 0.905 |
| 3 | Luka Dončić (LAL, PG) | 0.789 | 3 | Shai Gilgeous-Alexander (OKC, PG) | 0.895 |
| 4 | Victor Wembanyama (SAS, C) | 0.785 | 4 | Luka Dončić (LAL, PG) | 0.821 |
| 5 | Cade Cunningham (DET, PG) | 0.749 | 5 | Cade Cunningham (DET, PG) | 0.794 |
| 6 | Kawhi Leonard (LAC, SF) | 0.741 | 6 | Scottie Barnes (TOR, PF) | 0.776 |
| 7 | Giannis Antetokounmpo (MIL, PF) | 0.709 | 7 | Kawhi Leonard (LAC, SF) | 0.765 |
| 8 | Tyrese Maxey (PHI, PG) | 0.707 | 8 | Alperen Sengun (HOU, C) | 0.744 |
| 9 | Scottie Barnes (TOR, PF) | 0.696 | 9 | Giannis Antetokounmpo (MIL, PF) | 0.742 |
| 10 | Donovan Mitchell (CLE, SG) | 0.694 | 10 | Tyrese Maxey (PHI, PG) | 0.727 |
| 11 | Jalen Johnson (ATL, SF) | 0.692 | 11 | Jalen Johnson (ATL, SF) | 0.727 |
| 12 | LeBron James (LAL, SF) | 0.691 | 12 | Isaiah Hartenstein (OKC, C) | 0.715 |
| 13 | Alperen Sengun (HOU, C) | 0.690 | 13 | LeBron James (LAL, SF) | 0.698 |
| 14 | Deni Avdija (POR, SF) | 0.687 | 14 | Donovan Mitchell (CLE, SG) | 0.697 |
| 15 | Jamal Murray (DEN, PG) | 0.681 | 15 | Deni Avdija (POR, SF) | 0.689 |
| 16 | Jalen Brunson (NYK, PG) | 0.672 | 16 | Amen Thompson (HOU, PG) | 0.685 |
| 17 | Jaylen Brown (BOS, SF) | 0.668 | 17 | Jimmy Butler III (GSW, SF) | 0.684 |
| 18 | Jimmy Butler III (GSW, SF) | 0.664 | 18 | Stephon Castle (SAS, PG) | 0.681 |
| 19 | LaMelo Ball (CHA, PG) | 0.663 | 19 | Ausar Thompson (DET, SF) | 0.679 |
| 20 | James Harden (CLE, PG) | 0.661 | 20 | Jaren Jackson Jr. (UTA, C) | 0.678 |
| 21 | Kevin Durant (HOU, SF) | 0.651 | 21 | Karl-Anthony Towns (NYK, C) | 0.677 |
| 22 | De'Aaron Fox (SAS, PG) | 0.650 | 22 | De'Aaron Fox (SAS, PG) | 0.673 |
| 23 | Stephon Castle (SAS, PG) | 0.647 | 23 | Evan Mobley (CLE, PF) | 0.670 |
| 24 | Anthony Edwards (MIN, SG) | 0.645 | 24 | Jaylen Brown (BOS, SF) | 0.666 |
| 25 | Amen Thompson (HOU, PG) | 0.644 | 25 | Robert Williams III (POR, C) | 0.658 |
| 26 | Karl-Anthony Towns (NYK, C) | 0.642 | 26 | Jalen Suggs (ORL, PG) | 0.657 |
| 26 | Devin Booker (PHX, SG) | 0.642 | 27 | LaMelo Ball (CHA, PG) | 0.656 |
| 28 | Josh Giddey (CHI, PG) | 0.637 | 28 | Ajay Mitchell (OKC, SG) | 0.650 |
| 28 | Austin Reaves (LAL, SG) | 0.637 | 29 | James Harden (CLE, PG) | 0.648 |
| 30 | Paolo Banchero (ORL, PF) | 0.634 | 30 | Kevin Durant (HOU, SF) | 0.648 |

## En çok yükselen 15 oyuncu (puan farkı)

| Oyuncu | Eski puan (sıra) | Yeni puan (sıra) | Fark | Geçen sezon RAPM'i var mı |
|---|--:|--:|--:|---|
| Victor Wembanyama (SAS, C) | 0.785 (4) | 0.905 (2) | +0.120 | evet |
| Isaiah Hartenstein (OKC, C) | 0.608 (37) | 0.715 (12) | +0.107 | evet |
| Paul Reed (DET, C) | 0.542 (85) | 0.635 (40) | +0.093 | hayır |
| Ausar Thompson (DET, SF) | 0.586 (48) | 0.679 (19) | +0.093 | evet |
| Cason Wallace (OKC, SG) | 0.513 (102) | 0.605 (59) | +0.092 | evet |
| Alex Caruso (OKC, SG) | 0.497 (109) | 0.586 (65) | +0.089 | evet |
| Oso Ighodaro (PHX, PF) | 0.459 (154) | 0.545 (89) | +0.086 | evet |
| Neemias Queta (BOS, C) | 0.553 (74) | 0.639 (38) | +0.086 | evet |
| Nikola Jokić (DEN, C) | 0.870 (1) | 0.955 (1) | +0.085 | evet |
| Dru Smith (MIA, SG) | 0.463 (151) | 0.545 (87) | +0.082 | evet |
| Scottie Barnes (TOR, PF) | 0.696 (9) | 0.776 (6) | +0.080 | evet |
| Mitchell Robinson (NYK, C) | 0.537 (89) | 0.616 (53) | +0.079 | evet |
| Robert Williams III (POR, C) | 0.581 (51) | 0.658 (25) | +0.077 | evet |
| Jaylin Williams (OKC, PF) | 0.499 (108) | 0.571 (72) | +0.072 | evet |
| Collin Murray-Boyles (TOR, PF) | 0.565 (63) | 0.637 (39) | +0.072 | evet |

## En çok düşen 15 oyuncu (puan farkı)

| Oyuncu | Eski puan (sıra) | Yeni puan (sıra) | Fark | Geçen sezon RAPM'i var mı |
|---|--:|--:|--:|---|
| Jaden Hardy (WAS, SG) | 0.313 (312) | 0.194 (337) | -0.119 | hayır |
| Cam Thomas (MIL, SG) | 0.384 (241) | 0.273 (310) | -0.111 | hayır |
| De'Andre Hunter (SAC, SF) | 0.275 (330) | 0.176 (339) | -0.099 | evet |
| Sharife Cooper (WAS, PG) | 0.406 (211) | 0.307 (298) | -0.099 | hayır |
| Anfernee Simons (CHI, SG) | 0.351 (279) | 0.257 (318) | -0.094 | evet |
| Bub Carrington (WAS, PG) | 0.345 (286) | 0.263 (315) | -0.082 | evet |
| Tre Johnson (WAS, SG) | 0.284 (324) | 0.205 (336) | -0.079 | evet |
| Brice Sensabaugh (UTA, SF) | 0.356 (273) | 0.278 (308) | -0.078 | evet |
| Jalen Wilson (BKN, PF) | 0.249 (338) | 0.175 (340) | -0.074 | hayır |
| Zach LaVine (SAC, SG) | 0.426 (192) | 0.352 (261) | -0.074 | evet |
| Walter Clayton Jr. (MEM, PG) | 0.320 (306) | 0.248 (324) | -0.072 | evet |
| Malik Monk (SAC, SG) | 0.449 (166) | 0.379 (239) | -0.070 | evet |
| Gary Trent Jr. (MIL, SG) | 0.190 (343) | 0.123 (343) | -0.067 | evet |
| Will Riley (WAS, SF) | 0.283 (326) | 0.216 (334) | -0.067 | evet |
| Kobe Brown (IND, PF) | 0.289 (323) | 0.225 (332) | -0.064 | hayır |

## Pozisyon dağılımı (2025-26)

| Pozisyon | Oyuncu | Ortalama puan değişimi | Ortalama A sinyali (z) | Ortalama DBPM (z) | İlk 30'da eski → yeni |
|---|--:|--:|--:|--:|--:|
| C | 64 | +0.028 | +0.69 | +0.48 | 4 → 7 |
| PF | 65 | +0.007 | +0.17 | +0.13 | 3 → 3 |
| PG | 61 | -0.006 | -0.27 | +0.01 | 12 → 10 |
| SF | 62 | -0.003 | -0.14 | +0.02 | 7 → 8 |
| SG | 91 | -0.009 | -0.33 | -0.06 | 4 → 2 |

(Pozisyon, tablodaki POSITION alanından; çok-pozisyonlu alan ilk pozisyona eşlendi.)

## Tek önerim ve kısıtları

**Öneri:** overall'a seçenek AB (A+B yarı yarıya (RAPM kullanmaz)) w = 0.4 ile ekle: `yeni = eski + 0.4 · std(overall) · z(0,5·A + 0,5·DBPM)`. w, önceden belirlenmiş ölçüte (eğitim sezonlarında toplam RAPM r²) göre seçildi; yedi test sezonunun hepsinde aynı çıktı. Canlıya bağlamadan önce ayrı bir alanda (ör. `overall_defense`) birkaç hafta göster, kullanıcı tepkisine bak.

**Kısıtlar (dürüst liste):**
1. Kazanç küçük ve tek yönlü değil: savunma yordaması artıyor, hücum yordaması azalıyor. Daha tutucu istenirse w = 0,2: toplam 0.321, O 0.266, D 0.068 (yukarıdaki duyarlılık tablosu).
2. Pozisyon yanlılığı: sinyal uzun oyunculara yarıyor (C ortalama +0.028, SG -0.009; ilk 30'da C sayısı 4 → 7). Bu kısmen gerçek (savunma etkisi uzunlarda daha çok görünür) ama ölçülen RAPM'in de aynı yanlılığı taşıması mümkün.
3. B (DBPM) overall'ın BPM kısmında zaten var; ek ağırlık onu ikinci kez sayar. A bundan bağımsız (arketip skorlarından) ama arketip skorları da DBPM'den beslenen sinyalleri içerir.
4. RAPM savunma için gürültülü ve takım etkisi içerir (sezon başına CV r² yalnız ≈ 0,004–0,012; prior'a bağlı). Ölçtüğümüz şey 'RAPM'in yordanması'dır, 'gerçek savunma kalitesi' değil.
5. Ölçek: yeni puan 1'i aşabilir mi? 2025-26'da en yüksek yeni puan 0.955; tavan/normalizasyon kararı gerekir (overall_pct ve tier zaten sıralamadan türüyor, onlar etkilenmez ama sıra değişir).
6. Yalnız NBA 2013-14…2025-26 (RAPM kapsamı) ve test sezonları 2019-20…2025-26 ile doğrulandı; tarihsel (1983+), G-League, NCAA, EuroLeague için ölçülmedi. A modeli bu sezonlarda yeniden eğitilmeli.
7. Aynı oyuncu birden çok sezonda yer alıyor; güven aralıkları oyuncu-sezonları bağımsız saydığı için fazla dar olabilir.
8. Canlıya bağlama işi: A'nın ridge katsayılarını skor tablosu üretimine (build_season) taşımak, sezon başı RAPM yokken bile çalışmasını sağlamak, tavan kararı ve eski puanla yan yana gösterim.

