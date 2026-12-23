# Sıfatlı etiket prototipi (YALNIZ RAPOR — canlıya hiçbir şey bağlı değil)

Kapsam: 2013-14 … 2026-27 (14 sezon; yerel `data/` skor tabloları = canlı yolla aynı tablolar). **2026-27: repoda dosya yok; herkese açık API'den okundu (`https://primaryarch.net/api/players?season=2026-27`, 2 istek), sezon DEVAM EDİYOR (kısmi), havuz eşiği sezon oranıyla ölçeklendi; ham görüntü `docs/reports/sifatli-etiketler_2026-27_api.json`.**
Tanım, eşik, formül, config DEĞİŞMEDİ; yeni özellik yok. Kod: `src/sifatli_etiket.py`, makine okur tablo: `docs/reports/sifatli-etiketler.csv`.

## 1. Önerilen kural ve neden

- **İSİM** = canlı `primary_arch`, aynen. **SIFAT** = oyuncunun canlı aktif özellikleri (`score_<özellik>` ≥ `signatures.py` eşiği; API'nin `active_modifiers` kuralı), en çok 2. Aktif özelliği olmayan: sıfatsız (uydurma yok). Gravity verisi yoksa skor nötr (.50) kalır → sıfat çıkmaz; tahmini Gravity etikette `(est.)` işaretli.
- **Tekrar çiftleri** (isimle aynı şeyi söyleyen sıfat yazılmaz): (a) veriden: o arketipteki havuz oyuncularının >%60'ında aktif; (b) imzalardan: ağırlık-örtüşmesi (aynı yön) ≥ .45. Tüm sezonlar havuzlanmış (GP×MIN≥700).
- **All-Around** yalnız başka (tekrar olmayan) aday yoksa yazılır.
- **Seçim/sıra, 3 aday** (aday kümesi hepsinde aynı, yalnız hangi ikisi/sıra değişir):
  - (a) lig yüzdeliği: sıfat skoru büyükten küçüğe
  - (b) aynı arketipteki oyunculara göre: grup-içi z büyükten küçüğe
  - (c) b + geçen sezon etiketinden histerezis (+0.5 z; zincirleme kendi etiketimiz)
- **Öneri: (c).** Ardışık sezon aynı ilk sıfat: a 0.54 · b 0.51 · **c 0.59**; iki sıfat birden aynı: a 0.42 · b 0.37 · **c 0.54**. Dürüstlük notu: histerezis kararlılığı yapısal olarak yükseltir (geçen sezonu tercih eder); (b) histerezissiz kıyas noktasıdır ve (a)'dan zayıf çıkıyor: grup-içi fark tek başına daha kararlı değil. (c)'nin bedeli: oyuncu gerçekten değiştiğinde etiket bir sezon geç döner (bonus +0.5 z ile sınırlı). Karar Gökdeniz'in.

### Tekrar çiftleri (çıkarılan)

| arketip | sıfat | aktif payı | metrik örtüşmesi | neden |
|---|---|---|---|---|
| Connector | All-Around | 0.77 | 0.18 | veri>%60 |
| Creator | Playmaking | 0.65 | 0.38 | veri>%60 |
| Ecosystem | All-Around | 0.77 | 0.20 | veri>%60 |
| Ecosystem | Heliocentric | 0.61 | 0.14 | veri>%60 |
| Ecosystem | Playmaking | 1.00 | 0.54 | veri>%60 + metrik≥.45 |
| Ecosystem | Pressure | 0.67 | 0.00 | veri>%60 |
| Ecosystem | Shotmaker | 0.82 | 0.10 | veri>%60 |
| Ecosystem | Three-Level | 0.70 | 0.00 | veri>%60 |
| Engine | Heliocentric | 0.24 | 0.49 | metrik≥.45 |
| Engine | Playmaking | 0.74 | 0.15 | veri>%60 |
| Force | All-Around | 0.74 | 0.40 | veri>%60 |
| Hub | All-Around | 0.64 | 0.16 | veri>%60 |
| Hub | Playmaking | 0.36 | 0.53 | metrik≥.45 |
| Spacer | 3-and-D | 0.26 | 0.46 | metrik≥.45 |
| Spacer | Stretch | 0.00 | 0.56 | metrik≥.45 |

Sınırda kalanlar (çıkarılmadı; aktif payı ≥ .45 ya da örtüşme ≥ .30):

| arketip | sıfat | aktif payı | metrik örtüşmesi |
|---|---|---|---|
| Ecosystem | Pick-and-Roll | 0.53 | 0.00 |
| Stopper | All-Around | 0.50 | 0.20 |
| Engine | All-Around | 0.46 | 0.06 |
| Engine | Shotmaker | 0.46 | 0.20 |
| Engine | Three-Level | 0.46 | 0.00 |
| Connector | Playmaking | 0.45 | 0.20 |
| Stopper | 3-and-D | 0.27 | 0.34 |
| Force | Stretch | 0.15 | 0.32 |
| Initiator | Speed | 0.04 | 0.40 |

## 2. Ölçüler (havuz: GP×MIN≥700; 2026-27 kısmi sezon, ölçekli eşik)

| kural | sıfatsız | ardışık: ilk sıfat aynı | iki sıfat birden aynı | tam etiket aynı | aynı arketipte kalanlarda ilk/iki/tam | farklı etiket |
|---|---|---|---|---|---|---|
| (a) lig yüzdeliği | 0.405 | 0.535 | 0.419 | 0.246 | 0.575 / 0.455 / 0.367 | 330 |
| (b) arketip içi z | 0.405 | 0.509 | 0.367 | 0.235 | 0.551 / 0.388 / 0.350 | 354 |
| (c) b + histerezis | 0.405 | 0.592 | 0.539 | 0.274 | 0.639 / 0.578 / 0.409 | 344 |
| (c) tekrar çifti çıkarılmadan | 0.314 | 0.579 | 0.555 | 0.262 | 0.610 / 0.565 / 0.395 | 419 |

Çift sayısı (ilk sıfat / iki sıfat): 1677 / 627; oyuncu-sezon: 4503. Tekrar çifti çıkarılınca sıfatsız oranı 0.314 → 0.405: filtrenin bedeli.

**Sıfat yaygınlığı (genel, öneri kuralı, havuz oyuncularının payı):** Speed 0.119, Three-Level 0.106, Pressure 0.095, Pick-and-Roll 0.085, Shotmaker 0.080, All-Around 0.079, 3-and-D 0.065, Playmaking 0.064, Slashing 0.062, Scoring 0.042, Stretch 0.033, Gravity 0.012, Heliocentric 0.002

**Arketip başına yaygınlık (en sık 4 sıfat; arketip havuz oyuncularının payı):**

| arketip | en sık sıfatlar |
|---|---|
| Anchor | All-Around 0.19, Slashing 0.15, Stretch 0.11, Scoring 0.06 |
| Connector | Playmaking 0.41, 3-and-D 0.12, Speed 0.10, Pressure 0.08 |
| Creator | Pick-and-Roll 0.18, Speed 0.12, All-Around 0.10, 3-and-D 0.08 |
| Ecosystem | Pick-and-Roll 0.51, 3-and-D 0.24, Speed 0.12, Stretch 0.07 |
| Engine | Three-Level 0.33, Pick-and-Roll 0.27, Shotmaker 0.25, Pressure 0.23 |
| Finisher | Slashing 0.19, Speed 0.12, 3-and-D 0.04, All-Around 0.04 |
| Force | Pressure 0.24, Three-Level 0.19, Scoring 0.17, Shotmaker 0.14 |
| Hub | Stretch 0.24, Three-Level 0.14, Pressure 0.10, Scoring 0.05 |
| Initiator | Speed 0.04 |
| Rim Runner | Slashing 0.26, All-Around 0.09, Speed 0.04, Scoring 0.03 |
| Spacer | Speed 0.19, All-Around 0.09, Scoring 0.04, Playmaking 0.04 |
| Stopper | 3-and-D 0.24, Playmaking 0.17, All-Around 0.16, Speed 0.13 |

**En sık 15 etiket (öneri kuralı, tüm sezonlar):** Spacer (482); Rim Runner (319); Creator (204); Anchor (199); Force (159); Engine (135); Slashing Rim Runner (134); Speed Spacer (134); Stopper (115); All-Around Anchor (93); Connector (90); All-Around Spacer (76); Slashing Anchor (64); All-Around Stopper (60); Finisher (55)

**Sezon sezon sıfatsız oranı (öneri kuralı):** 2013-14 0.43, 2014-15 0.47, 2015-16 0.47, 2016-17 0.45, 2017-18 0.39, 2018-19 0.39, 2019-20 0.39, 2020-21 0.40, 2021-22 0.38, 2022-23 0.42, 2023-24 0.35, 2024-25 0.36, 2025-26 0.41, 2026-27 0.36

## 2.a Oyuncu tablosu 2025-26: tanınan + her arketipten 3 sıradan rol oyuncusu

Sıradan: 14-26 dk, yeterli maç, deterministik karma sırası. (a)/(b) etiketleri CSV'de.

| grup | oyuncu | bugün | sıfatlı (c) |
|---|---|---|---|
| tanınan | Al Horford | Anchor | Playmaking Anchor |
| tanınan | Alex Caruso | Stopper | Stopper |
| tanınan | Anthony Davis | Force | Force |
| tanınan | Anthony Edwards | Engine | Three-Level 3-and-D Engine |
| tanınan | Bam Adebayo | Force | Pressure Three-Level Force |
| tanınan | Brook Lopez | Anchor | Anchor |
| tanınan | Chris Paul | Creator | Creator |
| tanınan | Clint Capela | Anchor | Anchor |
| tanınan | DeAndre Jordan | Finisher | Slashing Finisher |
| tanınan | DeMar DeRozan | Creator | Shotmaker Gravity Creator |
| tanınan | Devin Booker | Engine | Shotmaker Gravity Engine |
| tanınan | Domantas Sabonis | Hub | Hub |
| tanınan | Donovan Mitchell | Engine | Three-Level 3-and-D Engine |
| tanınan | Draymond Green | Connector | Playmaking Connector |
| tanınan | Giannis Antetokounmpo | Force | Playmaking Pressure Force |
| tanınan | Ja Morant | Engine | Pressure Engine |
| tanınan | Jalen Brunson | Engine | Shotmaker Pick-and-Roll Engine |
| tanınan | James Harden | Engine | Gravity Pressure Engine |
| tanınan | Jayson Tatum | Force | Pick-and-Roll Three-Level Force |
| tanınan | Joel Embiid | Force | Shotmaker Playmaking Force |
| tanınan | Jrue Holiday | Engine | 3-and-D Three-Level Engine |
| tanınan | Karl-Anthony Towns | Force | Scoring Three-Level Force |
| tanınan | Kawhi Leonard | Engine | Shotmaker 3-and-D Engine |
| tanınan | Kevin Durant | Ecosystem | Gravity Scoring Ecosystem |
| tanınan | Kevin Love | Connector | Connector |
| tanınan | Klay Thompson | Spacer | Gravity Spacer |
| tanınan | Kyle Lowry | Spacer | Spacer |
| tanınan | LeBron James | Engine | Pressure Shotmaker Engine |
| tanınan | Luka Dončić | Ecosystem | Pick-and-Roll Gravity Ecosystem |
| tanınan | Mike Conley | Creator | Creator |
| tanınan | Nikola Jokić | Ecosystem | Stretch Ecosystem |
| tanınan | Paul George | Stopper | Shotmaker Stretch Stopper |
| tanınan | Rudy Gobert | Anchor | All-Around Anchor |
| tanınan | Russell Westbrook | Engine | Three-Level Engine |
| tanınan | Shai Gilgeous-Alexander | Engine | Shotmaker Pick-and-Roll Engine |
| tanınan | Stephen Curry | Engine | 3-and-D Gravity (est.) Engine |
| tanınan | Steven Adams | Anchor | Anchor |
| tanınan | Trae Young | Engine | Pick-and-Roll Shotmaker Engine |
| tanınan | Victor Wembanyama | Anchor | Three-Level Gravity Anchor |
| tanınan | Zion Williamson | Force | Pressure Slashing Force |
| sıradan:Engine | Nolan Traore | Engine | Speed Engine |
| sıradan:Engine | Jeremiah Fears | Engine | All-Around Engine |
| sıradan:Engine | Tyrese Martin | Engine | Engine |
| sıradan:Hub | Bobby Portis | Hub | Stretch Hub |
| sıradan:Hub | Jarace Walker | Hub | Hub |
| sıradan:Connector | Bruce Brown | Connector | Connector |
| sıradan:Connector | Day'Ron Sharpe | Connector | Connector |
| sıradan:Connector | Nique Clifford | Connector | Speed Connector |
| sıradan:Creator | Tyus Jones | Creator | Creator |
| sıradan:Creator | Trendon Watford | Creator | Creator |
| sıradan:Creator | Caleb Martin | Creator | Creator |
| sıradan:Anchor | Goga Bitadze | Anchor | Slashing Anchor |
| sıradan:Anchor | Mouhamed Gueye | Anchor | Anchor |
| sıradan:Anchor | Yves Missi | Anchor | Anchor |
| sıradan:Spacer | Tristan da Silva | Spacer | Speed Spacer |
| sıradan:Spacer | Landry Shamet | Spacer | Speed Spacer |
| sıradan:Spacer | Egor Dëmin | Spacer | Playmaking Speed Spacer |
| sıradan:Finisher | Pete Nance | Finisher | Finisher |
| sıradan:Finisher | Luke Kornet | Finisher | Slashing Finisher |
| sıradan:Finisher | Guerschon Yabusele | Finisher | Finisher |
| sıradan:Force | GG Jackson | Force | Force |
| sıradan:Force | Keldon Johnson | Force | Force |
| sıradan:Force | Precious Achiuwa | Force | Force |
| sıradan:Initiator | Micah Peavy | Initiator | Initiator |
| sıradan:Stopper | Dru Smith | Stopper | Stopper |
| sıradan:Stopper | Jake LaRavia | Stopper | All-Around Stopper |
| sıradan:Stopper | Aaron Wiggins | Stopper | Speed Stopper |
| sıradan:Rim Runner | Jarred Vanderbilt | Rim Runner | Rim Runner |
| sıradan:Rim Runner | Leonard Miller | Rim Runner | Rim Runner |
| sıradan:Rim Runner | Jakob Poeltl | Rim Runner | Slashing Rim Runner |

## 2.b Oyuncu tablosu 2026-27: tanınan + her arketipten 3 sıradan rol oyuncusu

Sıradan: 14-26 dk, yeterli maç, deterministik karma sırası. (a)/(b) etiketleri CSV'de.

| grup | oyuncu | bugün | sıfatlı (c) |
|---|---|---|---|
| tanınan | Victor Wembanyama | Anchor | Three-Level Shotmaker Anchor |
| tanınan | Luka Dončić | Ecosystem | Gravity Pick-and-Roll Ecosystem |
| tanınan | Nikola Jokić | Connector | Playmaking Connector |
| tanınan | Giannis Antetokounmpo | Force | Pressure Playmaking Force |
| tanınan | Jayson Tatum | Force | Pick-and-Roll Three-Level Force |
| tanınan | Stephen Curry | Engine | 3-and-D Scoring Engine |
| tanınan | Donovan Mitchell | Engine | Three-Level Gravity Engine |
| tanınan | Shai Gilgeous-Alexander | Engine | Shotmaker Gravity Engine |
| tanınan | Jalen Brunson | Engine | Shotmaker Three-Level Engine |
| tanınan | Devin Booker | Engine | Shotmaker Gravity Engine |
| tanınan | LeBron James | Ecosystem | Ecosystem |
| tanınan | Trae Young | Engine | Pick-and-Roll Shotmaker Engine |
| tanınan | James Harden | Engine | 3-and-D Gravity Engine |
| tanınan | Kyrie Irving | Engine | Gravity Three-Level Engine |
| tanınan | Damian Lillard | Engine | Pick-and-Roll Shotmaker Engine |
| tanınan | Joel Embiid | Force | Playmaking Pressure Force |
| tanınan | Paul George | Stopper | Stretch Shotmaker Stopper |
| tanınan | Karl-Anthony Towns | Connector | Three-Level Pressure Connector |
| tanınan | Ja Morant | Engine | Pick-and-Roll Three-Level Engine |
| tanınan | Bam Adebayo | Force | Pressure Shotmaker Force |
| tanınan | Anthony Davis | Force | Scoring Shotmaker Force |
| tanınan | Kevin Durant | Force | Gravity Shotmaker Force |
| tanınan | Jrue Holiday | Engine | 3-and-D Engine |
| tanınan | Zion Williamson | Force | Pressure Scoring Force |
| tanınan | Domantas Sabonis | Hub | Hub |
| tanınan | Rudy Gobert | Anchor | All-Around Anchor |
| tanınan | Alex Caruso | Stopper | 3-and-D Stopper |
| tanınan | Brook Lopez | Anchor | Stretch Anchor |
| tanınan | Klay Thompson | Spacer | Gravity Spacer |
| tanınan | Draymond Green | Connector | Playmaking Connector |
| tanınan | DeMar DeRozan | Creator | Creator |
| tanınan | Al Horford | Anchor | Anchor |
| tanınan | Anthony Edwards | Engine | 3-and-D Three-Level Engine |
| tanınan | Clint Capela | Rim Runner | Rim Runner |
| tanınan | DeAndre Jordan | Rim Runner | Rim Runner |
| tanınan | Kawhi Leonard | Stopper | Pressure Scoring Stopper |
| tanınan | Mike Conley | Creator | 3-and-D Creator |
| tanınan | Steven Adams | Rim Runner | Rim Runner |
| tanınan | Tyrese Haliburton | Engine | Shotmaker Pick-and-Roll Engine |
| sıradan:Engine | Scoot Henderson | Engine | Engine |
| sıradan:Engine | Egor Dëmin | Engine | Speed Engine |
| sıradan:Engine | Brayden Burries | Engine | Speed Engine |
| sıradan:Connector | Kris Dunn | Connector | Playmaking Connector |
| sıradan:Connector | Day'Ron Sharpe | Connector | Playmaking Connector |
| sıradan:Connector | Ronald Holland II | Connector | Connector |
| sıradan:Creator | Jerami Grant | Creator | Creator |
| sıradan:Creator | Keldon Johnson | Creator | Creator |
| sıradan:Creator | Jamal Shead | Creator | Creator |
| sıradan:Anchor | Yves Missi | Anchor | Anchor |
| sıradan:Anchor | Mo Bamba | Anchor | Anchor |
| sıradan:Anchor | Mitchell Robinson | Anchor | Anchor |
| sıradan:Spacer | Nate Ament | Spacer | Spacer |
| sıradan:Spacer | Bub Carrington | Spacer | Spacer |
| sıradan:Spacer | Jamison Battle | Spacer | Spacer |
| sıradan:Finisher | Sam Hauser | Finisher | Speed 3-and-D Finisher |
| sıradan:Finisher | Gary Payton II | Finisher | Slashing Finisher |
| sıradan:Finisher | Bilal Coulibaly | Finisher | Finisher |
| sıradan:Force | Ivica Zubac | Force | Force |
| sıradan:Force | Precious Achiuwa | Force | Force |
| sıradan:Force | Derik Queen | Force | Pressure Force |
| sıradan:Initiator | Carter Bryant | Initiator | Initiator |
| sıradan:Stopper | Micah Peavy | Stopper | Stopper |
| sıradan:Stopper | Josh Okogie | Stopper | Stopper |
| sıradan:Stopper | Baylor Scheierman | Stopper | 3-and-D Stopper |
| sıradan:Rim Runner | Goga Bitadze | Rim Runner | Slashing Rim Runner |
| sıradan:Rim Runner | Khaman Maluach | Rim Runner | Slashing Rim Runner |
| sıradan:Rim Runner | Jakob Poeltl | Rim Runner | All-Around Rim Runner |

## 3. Garip görünen etiketler (elle işaretli)

| sezon | oyuncu | bugün | sıfatlı | neden garip |
|---|---|---|---|---|
| 2025-26 | Stephen Curry | Engine | 3-and-D Gravity (est.) Engine | `3-and-D` Curry'de: sıfat şut metriklerinden aktif oluyor ama okuyucu 'savunmacı' okur; yanında tahmini Gravity (est.) var. 2026-27'de yine `3-and-D` (Gravity yok). |
| 2026-27 | Stephen Curry | Engine | 3-and-D Scoring Engine | `3-and-D Scoring Engine`: Curry'yi anlatan sıfat Gravity ve şutçuluk olmalı; 3-and-D yanıltıcı. |
| 2026-27 | Nikola Jokić | Connector | Playmaking Connector | `Playmaking Connector`: isim ve sıfat aynı şeyi söylüyor (Connector/Playmaking çifti aktif payı .44, örtüşme .20 ile sınırda kaldığı için çıkarılmadı). Ayrıca 2025-26'da Ecosystem'di: isim sıçraması sıfatı da götürdü. |
| 2026-27 | Draymond Green | Connector | Playmaking Connector | `Playmaking Connector`: aynı tekrar; Connector zaten oyun kurmayı söylüyor. |
| 2025-26 | Rudy Gobert | Anchor | All-Around Anchor | `All-Around Anchor`: All-Around yalnız tek aday olduğu için yazıldı (eşik .45, düşük); bilgi taşımıyor, yıldız bir pota koruyucusuna 'çok yönlü' demek yanıltıcı. |
| 2025-26 | Paul George | Stopper | Shotmaker Stretch Stopper | `Shotmaker Stretch Stopper`: Stretch yalnız PF/C pozisyon maskesiyle aktif; George'un B-Ref pozisyonu PF olduğu için bir kanat oyuncusunda 'stretch' çıkıyor (pozisyon kaynaklı). |
| 2026-27 | Walker Kessler | Anchor | Slashing Anchor | `Slashing Anchor`: pota altı bitirici bir ek (alley-oop/ritim) 'slashing' olarak okunuyor; Slashing bir pivotta anlamsız. |
| 2025-26 | Dominick Barlow | Rim Runner | Speed Rim Runner | `Speed Rim Runner`: Rim Runner zaten hız/koşu söylüyor; Speed ona ekleniyor (Initiator/Speed örtüşmesi .40 ile çıkarılan çiftten farklı olarak burada filtre yok). |
| 2026-27 | AJ Dybantsa | Force | Speed Pressure Force | `Speed Pressure Force`: üç sözcük aynı yöne bakıyor (pota baskısı); Pressure ve Force anlam olarak örtüşüyor, aktif payı .23/örtüşme .20 ile filtreye takılmadı. |
| 2026-27 | Giannis Antetokounmpo | Force | Pressure Playmaking Force | `Pressure Playmaking Force`: `Pressure Force` tekrarı (ikisi de pota baskısı); Playmaking daha bilgilendirici ama ikinci sırada. |
| 2025-26 | Egor Dëmin | Spacer | Playmaking Speed Spacer | `Playmaking Speed Spacer`: Spacer şutçu demek, Playmaking ile birlikte çelişkili okunuyor; ayrıca üç sözcük. |
| 2025-26 | Nikola Vučević | Connector | Three-Level Playmaking Connector | `Three-Level Playmaking Connector`: en uzun etiketlerden (32 kar.) ve Playmaking+Connector tekrarı. |
| 2026-27 | CJ McCollum | Engine | Pick-and-Roll Three-Level Engine | `Pick-and-Roll Three-Level Engine` (32 kar.): Engine zaten pick-and-roll yaratıcılığı söylüyor; kartta iki satıra taşar. |
| 2026-27 | LeBron James | Ecosystem | Ecosystem | Yalnız `Ecosystem`: Ecosystem için 6 sıfat tekrar çifti olarak çıkarıldı (veri>%60); LeBron gibi bir oyuncu sıfatsız kalıyor. Filtrenin bedeli. |
| 2026-27 | Jaden McDaniels | Anchor | Speed Shotmaker Anchor | `Speed Shotmaker Anchor`: sıfatlar kanat oyuncusunu anlatıyor, isim `Anchor` (pivot) kalıyor: sıfat, ismin yanlışlığını görünür kılıyor (isim canlı `primary_arch`, değişmedi). |

## 4. Karttaki yer: etiket uzunluğu (karakter)

- **2025-26**: ortalama 12.5, %95 28, en uzun 32. En uzun 8: Three-Level Playmaking Connector (32); Pick-and-Roll Three-Level Engine (32); Three-Level Pick-and-Roll Engine (32); Three-Level Pick-and-Roll Engine (32); Pick-and-Roll Gravity Ecosystem (31); Pick-and-Roll Gravity Ecosystem (31); Pick-and-Roll Three-Level Force (31); Pick-and-Roll Shotmaker Engine (30)
- **2026-27**: ortalama 12.6, %95 28, en uzun 32. En uzun 8: Pick-and-Roll Three-Level Engine (32); Three-Level Pick-and-Roll Engine (32); Pick-and-Roll Three-Level Engine (32); Three-Level Pick-and-Roll Engine (32); Gravity Pick-and-Roll Ecosystem (31); Pick-and-Roll Three-Level Force (31); Pick-and-Roll Shotmaker Engine (30); Playmaking Three-Level Stopper (30)
- Yalnız arketip adı en uzun 'Rim Runner' (10); 2 sıfat + isim en kötü durumda iki satıra taşar. Öneri: kartta ad büyük, sıfatlar küçük rozet/alt satır; `(est.)` rozet olarak ayrı.
