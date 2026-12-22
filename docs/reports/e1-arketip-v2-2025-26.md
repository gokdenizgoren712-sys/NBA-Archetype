# E1 — Arketip v2 prototipi (2025-26)

**PROTOTİP; canlıda hiçbir şey değişmedi.** TAGS.xlsx hedef/ölçüt değil (yalnız yan yana göz kontrolü). Ad kararı Gökdeniz'in. Plan: `docs/plans/arketip-v2.md`. Araç: `python -m src.archetype_v2_report`.

Havuz: ≥700 dk, 343 oyuncu; yerleştirme ≥200 dk.

## 1. Tarz / kalite ayrımı ve veri kapsamı

Tarz özellikleri (42): kullanım, şut türü/bölgesi payları, yaratım/pas, perde, boya/post teması, hareket, savunma işi, boy-kilo. **Kalite** (TS%, OFF/DEF/NET rating, PIE, BPM, xPts, RAPM) modele GİRMEZ; tabloda ayrı sütun (BPM).

Kapsam (havuzda dolu oranı):  — diğer tüm özellikler ≥%99.

Opsiyonel sütunlar (yalnız sıfatlar; modele girmez): `AVGGRAVITYSCORE` %68, `AVGOFFBALLPERIMETERGRAVITYSCORE` %68, `PNR_BH_POSS_PCT` %78, `CUT_POSS_PCT` %86. **Gravity** (AVGGRAVITYSCORE / AVGOFFBALLPERIMETERGRAVITYSCORE): bu sezonda var (NBA.com GravityLeaders, düşük dakikalı oyuncularda yok); **önceki sezonlarda varlığı repoda doğrulanamadı** (yalnız 2025-26 ham girdisi var) — volume'da `fetch_gravity(sezon)` boş dönen sezonlarda Gravity sıfatı otomatik devre dışı kalır (kapsam <%30 ise bileşik NaN).

## 2. Model karşılaştırması ve K seçimi

Kriter: (a) tutulan-hücre yeniden kurma RMSE (rastgele %10 hücre gizlenir; persantil birimi), (b) bootstrap karışım kararlılığı (eşleşen arketip sütunlarının oyuncu-ağırlık korelasyonu). Kural: kararlılık ≥0.80 olan K'ler arasında hatası en düşüğün 1-SE içindeki en küçük K.

### Tam (hücum+savunma): seçilen model **nmf**, K=5 (model başına: {'aa': 2, 'gmm': 3, 'nmf': 5})

| Model | K | tutulan-hücre RMSE (±SE) | arketip kosinüs | karışım korelasyonu |
|---|--:|--|--:|--:|
| aa | 2 | 0.2668 (±0.002) | 0.979 | 0.944 |
| aa | 3 | 0.2415 (±0.0014) | 0.817 | 0.743 |
| aa | 4 | 0.2276 (±0.0058) | 0.848 | 0.738 |
| aa | 5 | 0.2249 (±0.0004) | 0.81 | 0.692 |
| aa | 6 | 0.2177 (±0.0014) | 0.82 | 0.639 |
| aa | 7 | 0.2125 (±0.0042) | 0.789 | 0.613 |
| aa | 8 | 0.2097 (±0.0064) | 0.82 | 0.64 |
| aa | 9 | 0.2057 (±0.0041) | 0.829 | 0.652 |
| aa | 10 | 0.2024 (±0.0042) | 0.827 | 0.66 |
| nmf | 2 | 0.2333 (±0.0021) | 1.0 | 0.999 |
| nmf | 3 | 0.2046 (±0.0035) | 0.96 | 0.956 |
| nmf | 4 | 0.1945 (±0.0026) | 0.787 | 0.796 |
| nmf | 5 | 0.1874 (±0.0031) | 0.902 | 0.839 |
| nmf | 6 | 0.1837 (±0.0042) | 0.826 | 0.703 |
| nmf | 7 | 0.1806 (±0.0037) | 0.754 | 0.643 |
| nmf | 8 | 0.175 (±0.0035) | 0.816 | 0.693 |
| nmf | 9 | 0.1737 (±0.0036) | 0.795 | 0.651 |
| nmf | 10 | 0.1713 (±0.0026) | 0.771 | 0.618 |
| gmm | 2 | 0.2507 (±0.0018) | 0.988 | 0.859 |
| gmm | 3 | 0.2301 (±0.0016) | 0.998 | 0.951 |
| gmm | 4 | 0.2238 (±0.0035) | 0.923 | 0.715 |
| gmm | 5 | 0.2198 (±0.0033) | 0.808 | 0.518 |
| gmm | 6 | 0.2169 (±0.0025) | 0.885 | 0.636 |
| gmm | 7 | 0.2122 (±0.0035) | 0.898 | 0.684 |
| gmm | 8 | 0.2094 (±0.0041) | 0.906 | 0.679 |
| gmm | 9 | 0.2073 (±0.0032) | 0.871 | 0.594 |
| gmm | 10 | 0.2075 (±0.0028) | 0.869 | 0.59 |

### Yalnız hücum: seçilen model **nmf**, K=4 (model başına: {'aa': 4, 'gmm': 4, 'nmf': 4})

| Model | K | tutulan-hücre RMSE (±SE) | arketip kosinüs | karışım korelasyonu |
|---|--:|--|--:|--:|
| aa | 2 | 0.2499 (±0.0069) | 0.981 | 0.953 |
| aa | 3 | 0.2291 (±0.0099) | 0.906 | 0.849 |
| aa | 4 | 0.2109 (±0.0018) | 0.944 | 0.88 |
| aa | 5 | 0.2046 (±0.0026) | 0.8 | 0.68 |
| aa | 6 | 0.1947 (±0.0037) | 0.759 | 0.644 |
| aa | 7 | 0.1929 (±0.0023) | 0.796 | 0.617 |
| aa | 8 | 0.1899 (±0.0017) | 0.798 | 0.633 |
| aa | 9 | 0.1843 (±0.0023) | 0.85 | 0.671 |
| aa | 10 | 0.1801 (±0.0032) | 0.846 | 0.671 |
| nmf | 2 | 0.2227 (±0.0031) | 0.999 | 0.999 |
| nmf | 3 | 0.1897 (±0.0012) | 0.974 | 0.97 |
| nmf | 4 | 0.1768 (±0.0008) | 0.949 | 0.931 |
| nmf | 5 | 0.1658 (±0.0003) | 0.785 | 0.667 |
| nmf | 6 | 0.1611 (±0.0031) | 0.767 | 0.69 |
| nmf | 7 | 0.156 (±0.0016) | 0.826 | 0.658 |
| nmf | 8 | 0.154 (±0.0043) | 0.783 | 0.666 |
| nmf | 9 | 0.1485 (±0.0018) | 0.825 | 0.692 |
| nmf | 10 | 0.1466 (±0.0019) | 0.765 | 0.614 |
| gmm | 2 | 0.24 (±0.0026) | 0.999 | 0.909 |
| gmm | 3 | 0.224 (±0.0022) | 0.987 | 0.879 |
| gmm | 4 | 0.2139 (±0.0036) | 0.965 | 0.876 |
| gmm | 5 | 0.2099 (±0.0026) | 0.928 | 0.757 |
| gmm | 6 | 0.2049 (±0.0016) | 0.927 | 0.657 |
| gmm | 7 | 0.2006 (±0.0037) | 0.884 | 0.625 |
| gmm | 8 | 0.1973 (±0.0045) | 0.891 | 0.656 |
| gmm | 9 | 0.1944 (±0.0057) | 0.869 | 0.634 |
| gmm | 10 | 0.1923 (±0.0041) | 0.883 | 0.575 |

### Yalnız savunma: seçilen model **nmf**, K=3 (model başına: {'aa': 2, 'gmm': 2, 'nmf': 3})

| Model | K | tutulan-hücre RMSE (±SE) | arketip kosinüs | karışım korelasyonu |
|---|--:|--|--:|--:|
| aa | 2 | 0.2684 (±0.0038) | 0.982 | 0.954 |
| aa | 3 | 0.2477 (±0.0019) | 0.822 | 0.752 |
| aa | 4 | 0.2419 (±0.0049) | 0.812 | 0.649 |
| aa | 5 | 0.2427 (±0.005) | 0.789 | 0.606 |
| aa | 6 | 0.2389 (±0.0039) | 0.832 | 0.698 |
| aa | 7 | 0.2348 (±0.0044) | 0.812 | 0.673 |
| aa | 8 | 0.2423 (±0.001) | 0.705 | 0.492 |
| aa | 9 | 0.2269 (±0.0034) | 0.773 | 0.585 |
| aa | 10 | 0.2393 (±0.0025) | 0.75 | 0.535 |
| nmf | 2 | 0.244 (±0.0007) | 0.999 | 0.997 |
| nmf | 3 | 0.2235 (±0.0025) | 0.948 | 0.943 |
| nmf | 4 | 0.215 (±0.0027) | 0.623 | 0.455 |
| nmf | 5 | 0.219 (±0.0035) | 0.823 | 0.656 |
| nmf | 6 | 0.2158 (±0.0036) | 0.777 | 0.623 |
| nmf | 7 | 0.223 (±0.0052) | 0.735 | 0.614 |
| nmf | 8 | 0.2153 (±0.0062) | 0.744 | 0.592 |
| nmf | 9 | 0.2236 (±0.0059) | 0.716 | 0.584 |
| nmf | 10 | 0.2324 (±0.0043) | 0.725 | 0.541 |
| gmm | 2 | 0.2478 (±0.0004) | 1.0 | 0.98 |
| gmm | 3 | 0.2367 (±0.0007) | 0.936 | 0.779 |
| gmm | 4 | 0.2356 (±0.002) | 0.855 | 0.707 |
| gmm | 5 | 0.2317 (±0.0035) | 0.837 | 0.687 |
| gmm | 6 | 0.2297 (±0.0017) | 0.874 | 0.713 |
| gmm | 7 | 0.2267 (±0.0011) | 0.839 | 0.579 |
| gmm | 8 | 0.227 (±0.001) | 0.831 | 0.499 |
| gmm | 9 | 0.2219 (±0.0011) | 0.884 | 0.538 |
| gmm | 10 | 0.228 (±0.0019) | 0.849 | 0.498 |

**Hücum/savunma ayrımı yorumu:** savunma özellikleri (blok, top çalma, deflection, contest, box-out, boy-kilo, hareket) SAYISAL üretimdir; şema/eşleşme/kapsama bilgisi taşımaz. Savunma karışımı K=3 (nmf), hücum K=4 (nmf); savunmada kararlılık/ayrışma daha zayıfsa (tabloya bak) savunma arketipi tek başına güvenilir bir 'tarz' değildir, boy/pozisyon etkisi baskındır.

## 3. Seçilen arketipler (tam model: nmf, K=5)

### A1 — önerilen ad: **Ecosystem** (en yakın noun: Ecosystem r=0.83, Creator r=0.81)
- Baskın oyuncu sayısı 97; bugünkü primary dağılımı (baskın oyuncularda): {'Engine': 62, 'Force': 17, 'Creator': 7}
- Yüksek: usg (%71, z=+1.9), fga_pm (%69, z=+1.9), unast (%72, z=+1.8), drive_share (%72, z=+1.7), drives_pm (%73, z=+1.7), mid_pts (%66, z=+1.6)
- Düşük: pf_pm (%39, z=-1.4), cs_share (%36, z=-1.4), speed_def (%37, z=-1.3)
- En saf 10: Shai Gilgeous-Alexander (0.83), James Harden (0.77), Luka Dončić (0.76), Devin Booker (0.75), Jalen Brunson (0.75), Jaylen Brown (0.72), Anthony Edwards (0.72), Cam Thomas (0.72), Jamal Murray (0.71), Keyonte George (0.7)

### A2 — önerilen ad: **Anchor** (en yakın noun: Anchor r=0.83, Hub r=0.76)
- Baskın oyuncu sayısı 69; bugünkü primary dağılımı (baskın oyuncularda): {'Anchor': 32, 'Force': 15, 'Rim Runner': 10}
- Yüksek: post_touch (%70, z=+1.7), dreb_pct (%73, z=+1.7), weight (%73, z=+1.7), boxout_pm (%73, z=+1.6), height (%73, z=+1.6), contest_rim (%70, z=+1.6)
- Düşük: fb_pts (%32, z=-2.0), charges_pm (%47, z=-1.6), speed_off (%37, z=-1.6)
- En saf 10: Jonas Valančiūnas (0.76), Nikola Vučević (0.75), Ivica Zubac (0.72), Donovan Clingan (0.72), Kristaps Porziņģis (0.71), Joel Embiid (0.67), Deandre Ayton (0.65), Nikola Jokić (0.63), Jusuf Nurkić (0.63), Al Horford (0.62)

### A3 — önerilen ad: **Engine** (en yakın noun: Spacer r=0.42, Engine r=0.37)
- Baskın oyuncu sayısı 52; bugünkü primary dağılımı (baskın oyuncularda): {'Stopper': 17, 'Engine': 12, 'Creator': 11}
- Yüksek: drive_pass (%67, z=+1.7), dist_off_pm (%63, z=+1.6), speed_off (%63, z=+1.6), loose_def_pm (%60, z=+1.5), charges_pm (%53, z=+1.4), stl_pm (%60, z=+1.3)
- Düşük: fta_rate (%36, z=-1.3), weight (%34, z=-1.2), ft_pts (%39, z=-1.1)
- En saf 10: Lonzo Ball (0.65), Jose Alvarado (0.63), Tyler Kolek (0.63), Collin Gillespie (0.6), Mike Conley (0.58), Kasparas Jakučionis (0.58), Davion Mitchell (0.56), Bones Hyland (0.54), Jevon Carter (0.54), T.J. McConnell (0.53)

### A4 — önerilen ad: **Spacer** (en yakın noun: Spacer r=0.54, Finisher r=0.05)
- Baskın oyuncu sayısı 65; bugünkü primary dağılımı (baskın oyuncularda): {'Spacer': 41, 'Stopper': 6, 'Engine': 4}
- Yüksek: cs_share (%68, z=+1.6), p3_share (%68, z=+1.5), fb_pts (%56, z=+0.8), charges_pm (%51, z=+0.6), drive_pass (%54, z=+0.4), pu_share (%54, z=+0.3)
- Düşük: paint_pts (%33, z=-1.3), fta_rate (%37, z=-1.2), passes_pm (%35, z=-1.2)
- En saf 10: Gary Trent Jr. (0.85), Tim Hardaway Jr. (0.76), Klay Thompson (0.75), Duncan Robinson (0.62), Jaden Hardy (0.62), Rui Hachimura (0.61), Max Christie (0.6), Luguentz Dort (0.6), Devin Vassell (0.6), Landry Shamet (0.59)

### A5 — önerilen ad: **Finisher** (en yakın noun: Finisher r=0.59, Rim Runner r=0.55)
- Baskın oyuncu sayısı 60; bugünkü primary dağılımı (baskın oyuncularda): {'Rim Runner': 17, 'Stopper': 13, 'Anchor': 10}
- Yüksek: pf_pm (%62, z=+1.4), paint_pts (%67, z=+1.4), speed_def (%64, z=+1.3), dist_def_pm (%62, z=+1.3), oreb_pct (%67, z=+1.2), paint_touch (%69, z=+1.2)
- Düşük: mid_pts (%34, z=-1.4), pu_share (%31, z=-1.3), fga_pm (%36, z=-1.2)
- En saf 10: Dominick Barlow (0.72), Dwight Powell (0.65), Mitchell Robinson (0.65), Isaiah Jackson (0.63), Adem Bona (0.63), Daniel Gafford (0.62), Nae'Qwan Tomlin (0.61), Ausar Thompson (0.56), Collin Murray-Boyles (0.55), Mark Williams (0.54)

## 4. Tamlama (SIFAT + İSİM) kararlılığı

20 bootstrap yeniden-öğrenme: ortalama isim (baskın arketip) tutarlılığı **0.693**; sıfat verilen oyuncu oranı 0.615; melez (2. arketip >%30) oranı 0.475; kararlı olmadığı için düşürülen sıfat sayısı 157 (kalan 385). Eşik: bootstrap'ta ≥%60 aynı çıkmayan sıfat verilmez.

## 5. 60 tanınan oyuncu: bugün vs yeni karışım

Kalite sütunu (BPM) tarz modeline girmez, yalnız bilgi. `tags_xlsx` yalnız göz kontrolü için.

| Oyuncu | Takım | Poz | Bugün primary + modifier | Yeni karışım (top-3) | Önerilen tamlama | Gerekçe | Bootstrap sıklığı | Şüpheli mi | BPM | tags_xlsx |
|---|---|---|---|---|---|---|---|---|--:|---|
| Stephen Curry | GSW | PG | Engine + Heliocentric, Shotmaker, Three-Level, All-Around | Ecosystem 48%, Engine 31%, Spacer 16% | **Ecosystem/Engine** | grup içinde belirgin sapma yok (yalın isim); VERİ YOK: Gravity | isim %40 | ⚠ baskın arketip bootstrap'ta %40 tutarlı | 5.4 | Engine/Gravity/Off-Ball |
| Luka Dončić | LAL | PG | Ecosystem + Heliocentric, Pressure, Shotmaker, Three-Level | Ecosystem 76%, Anchor 17%, Engine 7% | **Point-of-Attack Scoring Ecosystem** | Point-of-Attack: bileşik %83 persantil, grup içi z=+1.6; Scoring: bileşik %100 persantil, grup içi z=+1.5 | isim %100, Point-of-Attack %90, Scoring %75 | hayır | 9.3 | Engine/Heliocentric |
| Shai Gilgeous-Alexander | OKC | PG | Engine + Heliocentric, Pressure, Shotmaker, Three-Level | Ecosystem 83%, Finisher 9%, Engine 5% | **Pressure Scoring Ecosystem** | Pressure: bileşik %95 persantil, grup içi z=+1.5; Scoring: bileşik %99 persantil, grup içi z=+1.5 | isim %95, Pressure %100, Scoring %60 | hayır | 11.7 | Engine/Pressure/Scoring |
| Jalen Brunson | NYK | PG | Engine + Heliocentric, Shotmaker, Three-Level, Gravity | Ecosystem 75%, Engine 14%, Spacer 11% | **Scoring Ecosystem** | Scoring: bileşik %97 persantil, grup içi z=+1.4 | isim %80, Scoring %100, Three-Level %25 | ⚠ kararsız sıfat düşürüldü: Three-Level | 3.1 | Engine/Half-Court |
| Tyrese Maxey | PHI | PG | Engine + Heliocentric, Pressure, Shotmaker, Three-Level | Ecosystem 69%, Engine 28%, Spacer 1% | **Ecosystem** | grup içinde belirgin sapma yok (yalın isim) | isim %55, Point-of-Attack %45, Speed %50 | ⚠ baskın arketip bootstrap'ta %55 tutarlı; kararsız sıfat düşürüldü: Point-of-Attack, Speed | 5.4 | Guard/Scoring/Speed |
| Donovan Mitchell | CLE | SG | Engine + Heliocentric, Pressure, Shotmaker, Three-Level | Ecosystem 69%, Engine 19%, Spacer 10% | **Scoring Gravity Ecosystem** | Scoring: bileşik %97 persantil, grup içi z=+1.4; Gravity: bileşik %97 persantil, grup içi z=+1.2 | isim %85, Scoring %100, Gravity %70 | hayır | 5.1 | Engine/Pull-Up/Scoring |
| Trae Young | WAS | PG | Engine + Pressure, Shotmaker, Three-Level, Pick-and-Roll | Ecosystem 66%, Engine 27%, Spacer 7% | **Pressure Ecosystem** | Pressure: bileşik %92 persantil, grup içi z=+1.4 — VERİ YOK: Gravity | isim %60, Pressure %95, Pick-and-Roll %50 | ⚠ kararsız sıfat düşürüldü: Pick-and-Roll; az dakika (<1000) | 5.6 |  |
| Chris Paul | LAC | PG | Creator + Playmaking | Engine 40%, Ecosystem 40%, Spacer 11% | **Pick-and-Roll Playmaking Engine/Ecosystem** | Pick-and-Roll: bileşik %99 persantil, grup içi z=+1.4; Playmaking: bileşik %97 persantil, grup içi z=+1.4 — VERİ YOK: Gravity | isim %60, Pick-and-Roll %100, Playmaking %75 | ⚠ ilk iki arketip arası <10 puan; az dakika (<1000) | -4.2 |  |
| Jrue Holiday | POR | PG | Engine + Shotmaker, Three-Level, Playmaking | Ecosystem 51%, Engine 33%, Anchor 9% | **Playmaking Ecosystem/Engine** | Playmaking: bileşik %93 persantil, grup içi z=+1.1 — VERİ YOK: Gravity | isim %25, Playmaking %75 | ⚠ baskın arketip bootstrap'ta %25 tutarlı | 1.9 |  |
| Derrick White | BOS | SG | Engine + All-Around, Pick-and-Roll, Playmaking | Ecosystem 43%, Engine 33%, Anchor 12% | **Ecosystem/Engine** | grup içinde belirgin sapma yok (yalın isim) | isim %30 | ⚠ baskın arketip bootstrap'ta %30 tutarlı | 3.2 | 3-and-D/Guard/Two-Way |
| Alex Caruso | OKC | SG | Stopper + — | Engine 42%, Finisher 26%, Spacer 22% | **Point-of-Attack Hustle Engine** | Point-of-Attack: bileşik %93 persantil, grup içi z=+1.7; Hustle: bileşik %80 persantil, grup içi z=+1.5 — VERİ YOK: Gravity | isim %40, Point-of-Attack %100, Hustle %95 | ⚠ baskın arketip bootstrap'ta %40 tutarlı | 1.9 |  |
| Dyson Daniels | ATL | SG | Connector + Speed, All-Around, Playmaking | Engine 38%, Finisher 36%, Ecosystem 23% | **Slashing Screener Engine/Finisher** | Slashing: bileşik %86 persantil, grup içi z=+2.0; Screener: bileşik %81 persantil, grup içi z=+1.5 | isim %70, Slashing %100, Screener %70 | ⚠ ilk iki arketip arası <10 puan | 1.3 |  |
| Cade Cunningham | DET | PG | Ecosystem + Heliocentric, Pressure, Shotmaker, Three-Level | Ecosystem 67%, Engine 17%, Anchor 10% | **Playmaking Ecosystem** | Playmaking: bileşik %98 persantil, grup içi z=+1.3 | isim %90, Scoring %35, Playmaking %85 | ⚠ kararsız sıfat düşürüldü: Scoring | 6.3 | Initiator/Jumbo |
| Darius Garland | LAC | PG | Engine + Heliocentric, Shotmaker, Three-Level, Pick-and-Roll | Ecosystem 57%, Engine 27%, Spacer 15% | **Scoring Ecosystem** | Scoring: bileşik %93 persantil, grup içi z=+1.2 — VERİ YOK: Gravity | isim %45, Pick-and-Roll %45, Scoring %75 | ⚠ baskın arketip bootstrap'ta %45 tutarlı; kararsız sıfat düşürüldü: Pick-and-Roll | 1.8 |  |
| LeBron James | LAL | SF | Engine + Pressure, Shotmaker, All-Around, Playmaking | Ecosystem 60%, Anchor 36%, Finisher 2% | **Slashing Ecosystem/Anchor** | Slashing: bileşik %75 persantil, grup içi z=+1.1 | isim %100, Slashing %100 | hayır | 3.5 | All-Around/Point-Forward |
| Kevin Durant | HOU | SF | Ecosystem + Shotmaker, Three-Level, All-Around, Gravity | Ecosystem 55%, Anchor 32%, Spacer 13% | **Three-Level Gravity Ecosystem/Anchor** | Three-Level: bileşik %99 persantil, grup içi z=+1.4; Gravity: bileşik %100 persantil, grup içi z=+1.3 | isim %100, Three-Level %100, Gravity %100 | hayır | 4.5 | Shotmaker/Three-Level |
| Jayson Tatum | BOS | PF | Force + Heliocentric, Shotmaker, Three-Level, Stretch | Ecosystem 64%, Anchor 22%, Spacer 8% | **Scoring Ecosystem** | Scoring: bileşik %96 persantil, grup içi z=+1.3 — VERİ YOK: Gravity | isim %100, Scoring %100 | ⚠ az dakika (<1000) | 4.8 | Scalable/Two-Way/Wing |
| Jaylen Brown | BOS | SF | Engine + Heliocentric, Pressure, Shotmaker, Three-Level | Ecosystem 72%, Anchor 22%, Spacer 4% | **Scoring Three-Level Ecosystem** | Scoring: bileşik %98 persantil, grup içi z=+1.4; Three-Level: bileşik %95 persantil, grup içi z=+1.2 | isim %100, Scoring %100, Three-Level %65 | hayır | 3.3 | Slashing/Two-Way/Wing |
| Kawhi Leonard | LAC | SF | Engine + Heliocentric, Pressure, Shotmaker, Three-Level | Ecosystem 67%, Finisher 14%, Anchor 11% | **Scoring Gravity Ecosystem** | Scoring: bileşik %97 persantil, grup içi z=+1.4; Gravity: bileşik %97 persantil, grup içi z=+1.2 | isim %100, Scoring %100, Gravity %80 | hayır | 8.0 | Shotmaker/Two-Way |
| Mikal Bridges | NYK | SF | Stopper + Three-Level, Speed, All-Around, Playmaking | Engine 34%, Spacer 24%, Finisher 16% | **Three-Level Speed Engine** | Three-Level: bileşik %91 persantil, grup içi z=+1.6; Speed: bileşik %90 persantil, grup içi z=+1.5 | isim %75, Three-Level %100, Speed %100 | hayır | 2.7 |  |
| OG Anunoby | NYK | PF | Stopper + All-Around, Stretch | Spacer 28%, Finisher 28%, Anchor 21% | **Spacer** | grup içinde belirgin sapma yok (yalın isim) | isim %55 | ⚠ baskın arketip bootstrap'ta %55 tutarlı; ilk iki arketip arası <10 puan | 2.0 | 3-and-D/Two-Way/Wing |
| Jalen Williams | OKC | SG | Engine + Pressure, Shotmaker, All-Around, Pick-and-Roll | Ecosystem 60%, Finisher 23%, Engine 17% | **Slashing Ecosystem** | Slashing: bileşik %81 persantil, grup içi z=+1.4 — VERİ YOK: Gravity | isim %50, Slashing %100, Speed %50 | ⚠ baskın arketip bootstrap'ta %50 tutarlı; kararsız sıfat düşürüldü: Speed; az dakika (<1000) | 2.1 | Two-Way/Wing |
| Franz Wagner | ORL | SF | Engine + Pressure, Shotmaker, Speed, All-Around | Ecosystem 54%, Finisher 39%, Anchor 5% | **Slashing Pressure Ecosystem/Finisher** | Slashing: bileşik %79 persantil, grup içi z=+1.3; Pressure: bileşik %89 persantil, grup içi z=+1.2 — VERİ YOK: Gravity | isim %90, Slashing %100, Pressure %100 | hayır | 2.5 | Creator/Downhill/Wing |
| Brandon Ingram | TOR | SF | Engine + Shotmaker, Three-Level, All-Around, Gravity | Ecosystem 53%, Anchor 25%, Spacer 22% | **Three-Level Ecosystem** | Three-Level: bileşik %100 persantil, grup içi z=+1.4 | isim %100, Three-Level %100 | hayır | 0.5 |  |
| DeMar DeRozan | SAC | PF | Creator + Shotmaker, All-Around, Gravity, Playmaking | Ecosystem 60%, Spacer 26%, Anchor 13% | **Three-Level Pressure Ecosystem** | Three-Level: bileşik %97 persantil, grup içi z=+1.3; Pressure: bileşik %85 persantil, grup içi z=+1.0 | isim %100, Three-Level %100, Pressure %85 | hayır | -0.1 |  |
| Jaden McDaniels | MIN | PF | Stopper + All-Around, Stretch | Finisher 36%, Ecosystem 30%, Spacer 25% | **Three-Level Finisher/Ecosystem** | Three-Level: bileşik %83 persantil, grup içi z=+1.8 | isim %80, Three-Level %90 | ⚠ ilk iki arketip arası <10 puan | -0.3 |  |
| Klay Thompson | DAL | SF | Spacer + Gravity | Spacer 75%, Ecosystem 12%, Anchor 9% | **Gravity Spacer** | Gravity: bileşik %98 persantil, grup içi z=+1.7 | isim %90, Gravity %100, Stretch %25 | ⚠ kararsız sıfat düşürüldü: Stretch | -1.4 |  |
| Scottie Barnes | TOR | PF | Force + Shotmaker, All-Around, Playmaking | Ecosystem 37%, Anchor 31%, Finisher 23% | **Ecosystem/Anchor** | grup içinde belirgin sapma yok (yalın isim) | isim %40, Rim Protecting %50 | ⚠ baskın arketip bootstrap'ta %40 tutarlı; ilk iki arketip arası <10 puan; kararsız sıfat düşürüldü: Rim Protecting | 4.2 | Connector/Two-Way |
| Cooper Flagg | DAL | SF | Force + Heliocentric, Pressure, Shotmaker, All-Around | Ecosystem 65%, Finisher 21%, Anchor 10% | **Slashing Scoring Ecosystem** | Slashing: bileşik %82 persantil, grup içi z=+1.5; Scoring: bileşik %91 persantil, grup içi z=+1.1 | isim %90, Slashing %100, Scoring %100 | hayır | 1.4 |  |
| Michael Porter Jr. | BKN | SF | Force + Three-Level, All-Around | Anchor 39%, Ecosystem 30%, Spacer 28% | **Anchor/Ecosystem** | grup içinde belirgin sapma yok (yalın isim); VERİ YOK: Gravity | isim %35, Three-Level %45 | ⚠ baskın arketip bootstrap'ta %35 tutarlı; ilk iki arketip arası <10 puan; kararsız sıfat düşürüldü: Three-Level | 3.0 |  |
| Aaron Gordon | DEN | PF | Force + Three-Level, Stretch, Slashing | Anchor 49%, Ecosystem 36%, Spacer 15% | **Anchor/Ecosystem** | grup içinde belirgin sapma yok (yalın isim); VERİ YOK: Gravity | isim %25, Three-Level %25 | ⚠ baskın arketip bootstrap'ta %25 tutarlı; kararsız sıfat düşürüldü: Three-Level | 1.7 |  |
| Draymond Green | GSW | PF | Connector + All-Around, Stretch, Playmaking | Anchor 57%, Engine 41%, Spacer 0% | **Playmaking Stretch Anchor/Engine** | Playmaking: bileşik %94 persantil, grup içi z=+2.1; Stretch: bileşik %92 persantil, grup içi z=+1.5 | isim %90, Playmaking %100, Stretch %75 | hayır | -1.4 |  |
| Pascal Siakam | IND | PF | Force + Pressure, Shotmaker, Three-Level, All-Around | Ecosystem 49%, Anchor 33%, Finisher 14% | **Ecosystem/Anchor** | grup içinde belirgin sapma yok (yalın isim) | isim %70 | hayır | 0.7 | Forward/Two-Way/Versatile |
| Paolo Banchero | ORL | PF | Ecosystem + Heliocentric, Pressure, All-Around, Stretch | Ecosystem 56%, Anchor 43%, Finisher 0% | **Pressure Ecosystem/Anchor** | Pressure: bileşik %95 persantil, grup içi z=+1.5 | isim %100, Pressure %100 | hayır | 1.4 | Creator/Jumbo/Wing |
| Giannis Antetokounmpo | MIL | PF | Force + Heliocentric, Pressure, All-Around, Playmaking | Ecosystem 50%, Anchor 43%, Finisher 7% | **Screener Slashing Ecosystem/Anchor** | Screener: bileşik %80 persantil, grup içi z=+1.8; Slashing: bileşik %81 persantil, grup içi z=+1.4 — VERİ YOK: Gravity | isim %90, Screener %80, Slashing %95 | ⚠ ilk iki arketip arası <10 puan | 9.5 | Downhill/Force/Two-Way |
| Nikola Jokić | DEN | C | Ecosystem + Heliocentric, Pressure, Shotmaker, Three-Level | Anchor 63%, Ecosystem 37%, Finisher 0% | **Playmaking Anchor/Ecosystem** | Playmaking: bileşik %99 persantil, grup içi z=+2.3 | isim %45, Playmaking %100, Heliocentric %35 | ⚠ baskın arketip bootstrap'ta %45 tutarlı; kararsız sıfat düşürüldü: Heliocentric | 14.2 | Ecosystem/Point-Center |
| Joel Embiid | PHI | C | Force + Pressure, Shotmaker, Stretch, Playmaking | Anchor 67%, Ecosystem 33%, Spacer 0% | **Three-Level Scoring Anchor/Ecosystem** | Three-Level: bileşik %98 persantil, grup içi z=+2.1; Scoring: bileşik %77 persantil, grup içi z=+1.6 — VERİ YOK: Gravity, Pick-and-Roll | isim %65, Three-Level %70, Scoring %70 | hayır | 4.9 |  |
| Anthony Davis | WAS | PF | Force + All-Around | Anchor 65%, Ecosystem 28%, Finisher 6% | **Scoring Anchor** | Scoring: bileşik %83 persantil, grup içi z=+1.9 — VERİ YOK: Gravity | isim %70, Scoring %80 | ⚠ az dakika (<1000) | 2.4 |  |
| Bam Adebayo | MIA | C | Force + Pressure, Three-Level, All-Around, Stretch | Anchor 46%, Ecosystem 36%, Finisher 17% | **Anchor/Ecosystem** | grup içinde belirgin sapma yok (yalın isim); VERİ YOK: Pick-and-Roll | isim %35, Pressure %40, Three-Level %40 | ⚠ baskın arketip bootstrap'ta %35 tutarlı; kararsız sıfat düşürüldü: Pressure, Three-Level | 2.0 | Big/Defensive/Hub |
| Domantas Sabonis | SAC | C | Hub + Playmaking | Anchor 56%, Finisher 19%, Ecosystem 17% | **Playmaking Hustle Anchor** | Playmaking: bileşik %79 persantil, grup içi z=+1.5; Hustle: bileşik %83 persantil, grup içi z=+1.4 — VERİ YOK: Gravity, Pick-and-Roll | isim %75, Playmaking %95, Hustle %100 | ⚠ az dakika (<1000) | 0.6 |  |
| Rudy Gobert | MIN | C | Anchor + All-Around | Anchor 55%, Finisher 44%, Spacer 1% | **Anchor/Finisher** | grup içinde belirgin sapma yok (yalın isim); VERİ YOK: Pick-and-Roll | isim %55, Rim Protecting %50 | ⚠ baskın arketip bootstrap'ta %55 tutarlı; kararsız sıfat düşürüldü: Rim Protecting | 1.0 | Anchor/Big/Rim Runner |
| Evan Mobley | CLE | PF | Anchor + Pressure, All-Around, Stretch, Playmaking | Anchor 55%, Ecosystem 28%, Finisher 14% | **Anchor** | grup içinde belirgin sapma yok (yalın isim) | isim %80 | hayır | 3.0 | Anchor/Switchable/Two-Way |
| Jarrett Allen | CLE | C | Rim Runner + Pressure, All-Around, Slashing | Anchor 50%, Finisher 40%, Ecosystem 10% | **Anchor/Finisher** | grup içinde belirgin sapma yok (yalın isim); VERİ YOK: Gravity, Pick-and-Roll | isim %55, Hustle %10 | ⚠ baskın arketip bootstrap'ta %55 tutarlı; ilk iki arketip arası <10 puan; kararsız sıfat düşürüldü: Hustle | 2.6 |  |
| Alperen Sengun | HOU | C | Force + Pressure, All-Around, Playmaking | Anchor 53%, Ecosystem 39%, Finisher 8% | **Anchor/Ecosystem** | grup içinde belirgin sapma yok (yalın isim) | isim %45, Scoring %50, Heliocentric %30 | ⚠ baskın arketip bootstrap'ta %45 tutarlı; kararsız sıfat düşürüldü: Scoring, Heliocentric | 4.2 | Connector/Point-Center |
| Karl-Anthony Towns | NYK | C | Force + Pressure, Three-Level, All-Around, Stretch | Anchor 55%, Ecosystem 25%, Finisher 20% | **Pressure Hustle Anchor** | Pressure: bileşik %81 persantil, grup içi z=+1.6; Hustle: bileşik %77 persantil, grup içi z=+1.1 | isim %65, Pressure %90, Hustle %90 | hayır | 3.3 | Big/Spacer/Stretch |
| Chet Holmgren | OKC | PF | Anchor + Pressure, Stretch | Anchor 54%, Finisher 20%, Ecosystem 18% | **Anchor** | grup içinde belirgin sapma yok (yalın isim) | isim %65, Rim Protecting %50 | ⚠ kararsız sıfat düşürüldü: Rim Protecting | 4.2 | Anchor/Stretch/Two-Way |
| Victor Wembanyama | SAS | C | Anchor + Pressure, Three-Level, All-Around, Gravity | Anchor 53%, Ecosystem 31%, Finisher 16% | **Gravity Three-Level Anchor/Ecosystem** | Gravity: bileşik %92 persantil, grup içi z=+1.9; Three-Level: bileşik %87 persantil, grup içi z=+1.7 | isim %65, Gravity %80, Three-Level %80 | hayır | 10.7 | Two-Way/Unicorn |
| Clint Capela | HOU | C | Anchor + — | Anchor 50%, Finisher 49%, Ecosystem 2% | **Hustle Anchor/Finisher** | Hustle: bileşik %86 persantil, grup içi z=+1.6 — VERİ YOK: Pick-and-Roll | isim %55, Hustle %100, Rim Protecting %50 | ⚠ baskın arketip bootstrap'ta %55 tutarlı; ilk iki arketip arası <10 puan; kararsız sıfat düşürüldü: Rim Protecting; az dakika (<1000) | 0.4 |  |
| Ivica Zubac | IND | C | Force + — | Anchor 72%, Finisher 20%, Ecosystem 8% | **Anchor** | grup içinde belirgin sapma yok (yalın isim); VERİ YOK: Gravity, Pick-and-Roll | isim %65 | hayır | -4.5 |  |
| Nic Claxton | BKN | C | Connector + Pressure, All-Around, Playmaking | Anchor 45%, Finisher 30%, Ecosystem 25% | **Pressure Anchor** | Pressure: bileşik %79 persantil, grup içi z=+1.4 | isim %65, Pressure %95 | hayır | 0.9 |  |
| Mitchell Robinson | NYK | C | Anchor + Slashing | Finisher 65%, Anchor 35%, Spacer 1% | **Hustle Finisher/Anchor** | Hustle: bileşik %84 persantil, grup içi z=+1.4 — VERİ YOK: Pick-and-Roll | isim %65, Hustle %100, Screener %35 | ⚠ kararsız sıfat düşürüldü: Screener | 3.5 |  |
| Daniel Gafford | DAL | C | Anchor + — | Finisher 62%, Anchor 36%, Ecosystem 2% | **Rim Protecting Hustle Finisher/Anchor** | Rim Protecting: bileşik %96 persantil, grup içi z=+1.4; Hustle: bileşik %82 persantil, grup içi z=+1.4 — VERİ YOK: Gravity, Pick-and-Roll | isim %65, Rim Protecting %65, Hustle %100 | hayır | 0.7 |  |
| Devin Booker | PHX | SG | Engine + Heliocentric, Pressure, Shotmaker, Three-Level | Ecosystem 75%, Spacer 14%, Anchor 12% | **Pressure Three-Level Ecosystem** | Pressure: bileşik %92 persantil, grup içi z=+1.4; Three-Level: bileşik %98 persantil, grup içi z=+1.3 | isim %100, Pressure %100, Three-Level %90 | hayır | 2.2 | Guard/Shotmaker/Three-Level |
| James Harden | CLE | PG | Engine + Heliocentric, Pressure, Shotmaker, Three-Level | Ecosystem 77%, Spacer 12%, Anchor 8% | **Pressure Ecosystem** | Pressure: bileşik %94 persantil, grup içi z=+1.4 | isim %100, Pressure %100, Gravity %20 | ⚠ kararsız sıfat düşürüldü: Gravity | 4.0 | Engine/Pick-and-Roll |
| Anthony Edwards | MIN | SG | Engine + Heliocentric, Pressure, Shotmaker, Three-Level | Ecosystem 72%, Spacer 15%, Anchor 14% | **Scoring Ecosystem** | Scoring: bileşik %97 persantil, grup içi z=+1.4 | isim %100, Scoring %100, Gravity %25 | ⚠ kararsız sıfat düşürüldü: Gravity | 4.5 | Downhill/Engine/Scoring |
| LaMelo Ball | CHA | PG | Engine + Heliocentric, Three-Level, All-Around, Pick-and-Roll | Ecosystem 48%, Engine 46%, Anchor 7% | **Ecosystem/Engine** | grup içinde belirgin sapma yok (yalın isim) | isim %0, Pick-and-Roll %0, Playmaking %0 | ⚠ baskın arketip bootstrap'ta %0 tutarlı; ilk iki arketip arası <10 puan; kararsız sıfat düşürüldü: Pick-and-Roll, Playmaking | 4.7 |  |
| Zion Williamson | NOP | PF | Force + Pressure, All-Around, Slashing | Ecosystem 48%, Finisher 37%, Anchor 16% | **Pressure Slashing Ecosystem/Finisher** | Pressure: bileşik %98 persantil, grup içi z=+1.7; Slashing: bileşik %77 persantil, grup içi z=+1.2 | isim %90, Pressure %100, Slashing %95 | hayır | 2.9 |  |
| Desmond Bane | ORL | SG | Engine + Pressure, Shotmaker, Three-Level, All-Around | Ecosystem 50%, Finisher 18%, Spacer 18% | **Gravity Ecosystem** | Gravity: bileşik %93 persantil, grup içi z=+1.0 | isim %95, Gravity %100 | hayır | 1.4 |  |
| Jalen Green | PHX | SG | Engine + Heliocentric, Shotmaker, Three-Level, Speed | Ecosystem 55%, Spacer 23%, Engine 22% | **Scoring Ecosystem** | Scoring: bileşik %96 persantil, grup içi z=+1.3 — VERİ YOK: Gravity | isim %50, Scoring %100, Pick-and-Roll %50 | ⚠ baskın arketip bootstrap'ta %50 tutarlı; kararsız sıfat düşürüldü: Pick-and-Roll; az dakika (<1000) | -1.1 |  |
| Lonzo Ball | CLE | PG | Stopper + Playmaking | Engine 65%, Anchor 25%, Spacer 9% | **Hustle Stretch Engine** | Hustle: bileşik %83 persantil, grup içi z=+1.7; Stretch: bileşik %97 persantil, grup içi z=+1.5 — VERİ YOK: Gravity | isim %75, Hustle %100, Stretch %75 | ⚠ az dakika (<1000) | -1.1 |  |

## 5b. İkinci tur ölçümleri

**Gravity eksikliğinin nedeni:** NBA.com GravityLeaders yalnız NİTELİKLİ oyuncuları döndürüyor (≈GP ≥ 58 = takım maçlarının %70'i). Havuzda veri olan 232 oyuncunun en düşük GP'si 58; veri OLMAYAN 111 havuz oyuncusunun en yüksek GP'si 57; GP≥58 olup verisi eksik: 0, GP<58 olup verisi dolu: 0. Yani dakika/isim-ID eşleşmesi değil, MAÇ SAYISI filtresi (Curry 43 maç). Endpoint'te nitelik parametresi yok → doldurulamaz; tabloda 'VERİ YOK' yazılır (≠ 'belirgin sapma yok').

**Sıfat başına bootstrap kararlılığı** (aday sayısı, kalan, ortalama sıklık):

| Sıfat | Aday | Kalan | Ort. sıklık |
|---|--:|--:|--:|
| Stretch | 63 | 19 | 0.47 |
| Speed | 59 | 46 | 0.82 |
| Three-Level | 59 | 49 | 0.82 |
| Hustle | 53 | 51 | 0.96 |
| Point-of-Attack | 48 | 47 | 0.96 |
| Pressure | 46 | 40 | 0.88 |
| Rim Protecting | 40 | 13 | 0.54 |
| Slashing | 34 | 34 | 0.98 |
| Scoring | 34 | 23 | 0.69 |
| Screener | 27 | 8 | 0.47 |
| Playmaking | 25 | 19 | 0.68 |
| Gravity | 24 | 20 | 0.83 |
| Pick-and-Roll | 22 | 13 | 0.69 |
| Heliocentric | 8 | 3 | 0.53 |

**Lig persantili tabanı duyarlılığı** (bileşik ≥ taban şartı; grup-içi z≥1.0 ve grup ort. <0.70 kuralları aynen):

| Taban | Sıfat alan oyuncu % | Ort. sıfat | AD | Curry | LeBron | Durant | Draymond |
|--:|--:|--:|---|---|---|---|---|
| 0.0 | 85 | 1.4 | Scoring Heliocentric Anchor | Screener Stretch Ecosystem/Engine | Slashing Ecosystem/Anchor | Three-Level Gravity Ecosystem/Anchor | Playmaking Stretch Anchor/Engine |
| 0.7 | 80 | 1.29 | Scoring Anchor | Ecosystem/Engine | Slashing Ecosystem/Anchor | Three-Level Gravity Ecosystem/Anchor | Playmaking Stretch Anchor/Engine |
| 0.75 | 76 | 1.17 | Scoring Anchor | Ecosystem/Engine | Slashing Ecosystem/Anchor | Three-Level Gravity Ecosystem/Anchor | Playmaking Stretch Anchor/Engine |
| 0.8 | 69 | 1.0 | Scoring Anchor | Ecosystem/Engine | Ecosystem/Anchor | Three-Level Gravity Ecosystem/Anchor | Playmaking Stretch Anchor/Engine |

Varsayılan taban (kodda `ADJ_MIN_PCT`): **0.75**.

**Savunma sıfatları** (Point-of-Attack: çalma+deflection+charge; Rim Protecting: blok+rim contest oranı+contest; Hustle: loose ball+box-out):

- Point-of-Attack: {'candidates': 48, 'kept': 47, 'mean_freq': 0.96}
- Rim Protecting: {'candidates': 40, 'kept': 13, 'mean_freq': 0.54}
- Hustle: {'candidates': 53, 'kept': 51, 'mean_freq': 0.96}

Adı geçen savunmacılar:

- Alex Caruso: **Point-of-Attack Hustle Engine**; savunma bileşikleri {'Point-of-Attack': 0.93, 'Rim Protecting': 0.31, 'Hustle': 0.8}; kararsız diye düşen: []
- Dyson Daniels: **Slashing Screener Engine/Finisher**; savunma bileşikleri {'Point-of-Attack': 0.85, 'Rim Protecting': 0.43, 'Hustle': 0.62}; kararsız diye düşen: []
- OG Anunoby: **Spacer**; savunma bileşikleri {'Point-of-Attack': 0.74, 'Rim Protecting': 0.6, 'Hustle': 0.71}; kararsız diye düşen: []
- Jaden McDaniels: **Three-Level Finisher/Ecosystem**; savunma bileşikleri {'Point-of-Attack': 0.49, 'Rim Protecting': 0.71, 'Hustle': 0.43}; kararsız diye düşen: []
- Mikal Bridges: **Three-Level Speed Engine**; savunma bileşikleri {'Point-of-Attack': 0.55, 'Rim Protecting': 0.67, 'Hustle': 0.46}; kararsız diye düşen: []
- Rudy Gobert: **Anchor/Finisher**; savunma bileşikleri {'Point-of-Attack': 0.32, 'Rim Protecting': 0.95, 'Hustle': 0.48}; kararsız diye düşen: ['Rim Protecting']
- Evan Mobley: **Anchor**; savunma bileşikleri {'Point-of-Attack': 0.2, 'Rim Protecting': 0.91, 'Hustle': 0.52}; kararsız diye düşen: []

**Boy-kilo varyantları** (model ve K sabit; boy+kilo hata ağırlığı 1.0 / 0.5 / 0 = çıkarılmış):

| Ağırlık | Baza eşleşme kosinüsü | Kanat/forvet (SF+PF) Anchor payı ort. | Anchor baskın kanat sayısı / n | Karışım kararlılığı (boot) | Baskın sayıları |
|--:|--:|--:|--:|--:|---|
| 1.0 | 1.0 | 0.229 | 26/169 | 0.771 | {'Ecosystem': 111, 'Anchor': 86, 'Engine': 80, 'Spacer': 95, 'Finisher': 93} |
| 0.5 | 1.0 | 0.226 | 25/169 | 0.707 | {'Ecosystem': 113, 'Anchor': 85, 'Engine': 78, 'Spacer': 95, 'Finisher': 94} |
| 0.0 | 0.999 | 0.223 | 25/169 | 0.772 | {'Ecosystem': 114, 'Anchor': 88, 'Engine': 76, 'Spacer': 91, 'Finisher': 96} |

Anahtar oyuncular (top-3 karışım):

- ağırlık 1.0: Kevin Durant {'Ecosystem': 0.55, 'Anchor': 0.32, 'Spacer': 0.13}; LeBron James {'Ecosystem': 0.6, 'Anchor': 0.36, 'Finisher': 0.02}; Michael Porter Jr. {'Anchor': 0.39, 'Ecosystem': 0.3, 'Spacer': 0.28}; Aaron Gordon {'Anchor': 0.49, 'Ecosystem': 0.36, 'Spacer': 0.15}; Jayson Tatum {'Ecosystem': 0.64, 'Anchor': 0.22, 'Spacer': 0.08}; Pascal Siakam {'Ecosystem': 0.49, 'Anchor': 0.33, 'Finisher': 0.14}; Giannis Antetokounmpo {'Ecosystem': 0.5, 'Anchor': 0.43, 'Finisher': 0.07}
- ağırlık 0.5: Kevin Durant {'Ecosystem': 0.56, 'Anchor': 0.29, 'Spacer': 0.15}; LeBron James {'Ecosystem': 0.61, 'Anchor': 0.34, 'Spacer': 0.03}; Michael Porter Jr. {'Anchor': 0.38, 'Ecosystem': 0.3, 'Spacer': 0.28}; Aaron Gordon {'Anchor': 0.48, 'Ecosystem': 0.36, 'Spacer': 0.16}; Jayson Tatum {'Ecosystem': 0.65, 'Anchor': 0.2, 'Spacer': 0.08}; Pascal Siakam {'Ecosystem': 0.5, 'Anchor': 0.32, 'Finisher': 0.13}; Giannis Antetokounmpo {'Ecosystem': 0.51, 'Anchor': 0.42, 'Finisher': 0.06}
- ağırlık 0.0: Kevin Durant {'Ecosystem': 0.56, 'Anchor': 0.27, 'Spacer': 0.17}; LeBron James {'Ecosystem': 0.62, 'Anchor': 0.32, 'Spacer': 0.04}; Michael Porter Jr. {'Anchor': 0.37, 'Ecosystem': 0.3, 'Spacer': 0.28}; Aaron Gordon {'Anchor': 0.48, 'Ecosystem': 0.36, 'Spacer': 0.16}; Jayson Tatum {'Ecosystem': 0.65, 'Anchor': 0.19, 'Spacer': 0.09}; Pascal Siakam {'Ecosystem': 0.5, 'Anchor': 0.32, 'Finisher': 0.12}; Giannis Antetokounmpo {'Ecosystem': 0.52, 'Anchor': 0.42, 'Finisher': 0.05}

## 6. Doğrulama (etiketsiz)

**Lineup NET_RATING (n=333 beşli, ≥40 dk, takım-gruplu 5-fold CV ×10, ridge, dakika-ağırlıklı R², örneklem dışı):**

| Özellik seti | R² (ort ± sd) |
|---|--|
| karışım (soft, K) | -0.0413 ± 0.0111 |
| karışım sert (argmax, K) | -0.029 ± 0.0158 |
| bugünkü primary_arch (12 sayım) | -0.0111 ± 0.0374 |
| bugünkü score_* toplamı (12) | 0.0688 ± 0.03 |

Yorum: R² küçükse beşli NET'in büyük kısmı bileşimle değil oyuncu kalitesi/gürültüyle belirlenir; karşılaştırma yalnız seçenekler arasındaki göreli farktır.

**Sezonlar arası tutarlılık:** {'note': "Repoda yalnız 2025-26 ham girdisi var; sezonlar arası tutarlılık volume'da `--seasons` ile ölçülür (kod hazır: ArchetypeSpace.fit → place)."}

**Kalite (BPM) arketip başına ağırlıklı ortalama** (tarza girmez, ayrı gösterim): {'Ecosystem': 0.6, 'Anchor': 0.65, 'Engine': -0.48, 'Spacer': -1.22, 'Finisher': -0.27}

## 7. Geçiş etkisi (yalnız liste; DEĞİŞİKLİK YOK)

`primary_arch` / `score_<noun>` kullanan dosyalar (referans sayısı):

- `api/main.py` (42)
- `src/score_compat.py` (22)
- `src/enrich_historical.py` (18)
- `src/threshold_diff.py` (14)
- `src/arcade/chemistry.py` (13)
- `src/reality_checks.py` (13)
- `frontend/src/pages/Explore.jsx` (12)
- `frontend/src/pages/PlayerProfile.jsx` (11)
- `src/predictions.py` (9)
- `src/arcade/franchise_jokers.py` (8)
- `frontend/src/arcade/basketball/DraftScreens.jsx` (7)
- `frontend/src/game/seasonSim.js` (7)
- `frontend/src/game/ui/VersusBasketball.jsx` (7)
- `frontend/src/pages/Compare.jsx` (7)
- `src/arcade/higher_lower.py` (7)
- `src/run_affinity.py` (6)
- `frontend/src/components/PlayerCard.jsx` (5)
- `frontend/src/pages/Lineups.jsx` (5)
- `src/arcade/daily_player.py` (5)
- `src/arcade/deal.py` (5)
- `src/arcade/match.py` (5)
- `src/validate_ground_truth.py` (5)
- `api/content_studio.py` (4)
- `frontend/src/pages/LineupGame.jsx` (4)
- `frontend/src/pages/legal/ContactDisclaimer.jsx` (4)
- `src/live_rule_report.py` (4)
- `src/validation_report.py` (4)
- `api/arcade.py` (3)
- `api/fantasy.py` (3)
- `frontend/src/rankit/web/WelcomePage.jsx` (3)
- `src/arcade/capspace.py` (3)
- `src/versatility.py` (3)
- `api/pbp_history.py` (2)
- `api/player_profile.py` (2)
- `api/rankit.py` (2)
- `config/signatures.py` (2)
- `frontend/src/game/PlayerDetailModal.jsx` (2)
- `frontend/src/game/PlayerRow.jsx` (2)
- `frontend/src/game/duel/BondLayer.jsx` (2)
- `frontend/src/game/duel/duelModel.js` (2)

Alanlar: duo/lineup uyumu (`score_compat._duo_role_score/_lineup_role_score`, `affinity.py`, `config/roles.py`), comparables (12-arketip vektörü), prospect (arketip dilimi), versatility, Big Games/oyunlar, kartlar/Explore/Compare ön yüzü, diğer ligler (G4 z-skor primary), tarihsel katalog (1983+ primary), RAPM arketip kırılımı, fantasy bağlamı. Geçiş yapılırsa hepsi aynı arketip tablosuna bağlanmalı (tek kaynak) — ayrı iş.
