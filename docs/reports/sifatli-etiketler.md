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

---

# Sürüm 2 — Gökdeniz'in dört düzeltmesiyle ikinci tablo (v1 yukarıda aynen duruyor; YALNIZ tablo, canlıya hiçbir şey bağlı değil)

Özellik tanımı/eşik/formül/config DEĞİŞMEDİ; hepsi gösterim kuralı. Kaydedilmiş 2026-27 görüntüsü kullanıldı (API yeniden çekilmedi). Seçim sırası (c): arketip-içi fark + histerezis; zincir yeni TEK sıfat etiketinden.

## v2.1 Kurallar

1. **Kart etiketi = en çok TEK sıfat + isim.** İkinci sıfat etikete girmez, ayrı alan (`adj2`, oyuncu sayfası için).
2. **Gravity aktifse her zaman birinci sıfat.** Tahmini olan etiket metnine gömülmez; ayrı bayrak `est` (CSV'de `est_v2`).
3. **Uyumsuz/tekrar eşleşmeler** (kodda açık liste `BAN`/`POS_BAN`, her birinin nedeni var), v1'deki 15 veri/imza-türevi çifte EK:

| arketip | sıfat | neden |
|---|---|---|
| Anchor | 3-and-D | 3-and-D = çevre savunması + köşe şutu rolü; yaratıcı/güç/pota arketiplerinde isimle çelişir |
| Anchor | Slashing | pivotta 'slashing' yanıltıcı; pota altı bitirme zaten Anchor/Rim Runner |
| Connector | Playmaking | Connector zaten oyun kurmayı söylüyor (isim = sıfat) |
| Creator | 3-and-D | 3-and-D = çevre savunması + köşe şutu rolü; yaratıcı/güç/pota arketiplerinde isimle çelişir |
| Ecosystem | 3-and-D | 3-and-D = çevre savunması + köşe şutu rolü; yaratıcı/güç/pota arketiplerinde isimle çelişir |
| Engine | 3-and-D | 3-and-D = çevre savunması + köşe şutu rolü; yaratıcı/güç/pota arketiplerinde isimle çelişir |
| Force | 3-and-D | 3-and-D = çevre savunması + köşe şutu rolü; yaratıcı/güç/pota arketiplerinde isimle çelişir |
| Force | Pressure | Force zaten pota baskısı (isim = sıfat) |
| Rim Runner | 3-and-D | 3-and-D = çevre savunması + köşe şutu rolü; yaratıcı/güç/pota arketiplerinde isimle çelişir |
| Rim Runner | Slashing | Rim Runner zaten pota koşusu/bitirme (isim = sıfat) |
| Rim Runner | Speed | Rim Runner zaten koşu (isim = sıfat) |
| Stopper | Stretch | Stretch yalnız şutçu uzun için; Stopper (çevre savunmacı) isminde çelişir |
| pozisyon C | Slashing | pozisyonu C olan oyuncuya 'slashing' yazılmaz (pivot) |

   Pick-and-Roll serbest. Stretch: skorun kendi PF/C maskesi duruyor (değişmedi) + Stopper'da yazılmaz. v1'in 15 çiftinden **All-Around'lu 5'i** artık gereksiz (All-Around hiç yok).
4. **All-Around sıfat olarak hiç yok.**

## v2.2 Ölçüler (2013-14…2026-27, havuz GP×MIN≥700; 2026-27 kısmi)

| varyant | sıfatsız | ardışık aynı sıfat (iki sezonda da sıfatlı) | aynı arketipte kalanlarda | yaygınlık (ilk 5) | farklı etiket |
|---|---|---|---|---|---|
| A, histerezissiz (b) | 0.563 | 0.550 | 0.600 | Speed 0.101, Pick-and-Roll 0.063, Three-Level 0.051, Shotmaker 0.045, Pressure 0.044 | 93 |
| A, histerezisli (c) — öneri | 0.563 | 0.681 | 0.738 | Speed 0.105, Pick-and-Roll 0.061, Three-Level 0.057, Pressure 0.045, Shotmaker 0.040 | 91 |
| B (Ecosystem gevşek), histerezissiz | 0.557 | 0.534 | 0.583 | Speed 0.101, Pick-and-Roll 0.060, Three-Level 0.056, Shotmaker 0.047, Pressure 0.046 | 95 |
| B (Ecosystem gevşek), histerezisli | 0.557 | 0.686 | 0.735 | Speed 0.103, Three-Level 0.062, Pick-and-Roll 0.058, Pressure 0.046, Shotmaker 0.044 | 94 |

v1 (öneri kuralı) ile karşılaştırma: sıfatsız 0.405 → 0.563 (tek sıfat + uzun açık liste: etiketlerin yarısından çoğu artık yalnız isim). Ardışık aynı ilk sıfat 0.592 → 0.681. Çift sayısı 1192; oyuncu-sezon 4503. Histerezissiz (b) → histerezisli (c): 0.550 → 0.681: (c) kararlılığı yapısal olarak yükseltir, dürüst okuma: bu sayı 'kararlılık' değil 'etiket ne kadar sticky'.

**Sıfat yaygınlığı (A, c; havuz oyuncularının payı):** Speed 0.105, Pick-and-Roll 0.061, Three-Level 0.057, Pressure 0.045, Shotmaker 0.040, Playmaking 0.035, Scoring 0.032, Stretch 0.022, 3-and-D 0.016, Gravity 0.016, Slashing 0.008, Heliocentric 0.000

**En sık 15 etiket (A, c):** Spacer (558); Rim Runner (520); Anchor (360); Creator (258); Force (201); Stopper (176); Engine (175); Pick-and-Roll Engine (149); Connector (139); Speed Spacer (138); Pressure Engine (133); Speed Engine (130); Three-Level Engine (128); Shotmaker Engine (99); Scoring Force (75)

**Arketip başına yaygınlık (A, c):**

| arketip | en sık sıfatlar |
|---|---|
| Anchor | Stretch 0.09, Three-Level 0.05, Scoring 0.04, Playmaking 0.03 |
| Connector | Speed 0.10, 3-and-D 0.08, Pressure 0.07, Three-Level 0.04 |
| Creator | Pick-and-Roll 0.14, Speed 0.11, Pressure 0.04, Shotmaker 0.03 |
| Ecosystem | Pick-and-Roll 0.44, Speed 0.12, Stretch 0.07, Gravity 0.05 |
| Engine | Pick-and-Roll 0.17, Pressure 0.15, Speed 0.15, Three-Level 0.15 |
| Finisher | Speed 0.12, Slashing 0.06, 3-and-D 0.03, Stretch 0.03 |
| Force | Scoring 0.13, Playmaking 0.12, Three-Level 0.11, Speed 0.10 |
| Hub | Stretch 0.24, Pressure 0.07, Scoring 0.05, Speed 0.05 |
| Initiator | Speed 0.04 |
| Rim Runner | Scoring 0.02, Pressure 0.01, Stretch 0.00, Three-Level 0.00 |
| Spacer | Speed 0.17, Playmaking 0.04, Scoring 0.03, Gravity 0.02 |
| Stopper | 3-and-D 0.15, Speed 0.12, Playmaking 0.11, Three-Level 0.04 |

**Sezon sezon sıfatsız oranı (A, c):** 2013-14 0.61, 2014-15 0.62, 2015-16 0.60, 2016-17 0.59, 2017-18 0.56, 2018-19 0.53, 2019-20 0.58, 2020-21 0.58, 2021-22 0.54, 2022-23 0.56, 2023-24 0.53, 2024-25 0.53, 2025-26 0.54, 2026-27 0.50

## v2.3 Etiket uzunluğu (karakter, A c)

- **2025-26** (havuz): ortalama 10.7, %95 18, en uzun 21: Three-Level Connector (21); Pick-and-Roll Stopper (21); Pick-and-Roll Engine (20); Pick-and-Roll Engine (20); Pick-and-Roll Engine (20)
- **2026-27** (havuz): ortalama 11.1, %95 19, en uzun 23: Pick-and-Roll Ecosystem (23); Three-Level Connector (21); Pick-and-Roll Creator (21); Pick-and-Roll Engine (20); Pick-and-Roll Engine (20)
- v1'de en uzun 32; tek sıfatla en kötü durum yaklaşık 23: **kartta tek satır** (ad + küçük sıfat rozeti) rahat.

## v2.4 Ecosystem: iki seçenek yan yana

Sorun: Ecosystem'de 6 sıfat tekrar çifti olarak çıkarılınca yıldızlar sıfatsız kalıyor (LeBron). **(A) sade** = bugünkü filtre aynen. **(B)** = Ecosystem'deki *veri-türevi* tekrar çiftleri (Heliocentric, Pressure, Shotmaker, Three-Level) gevşer; **Playmaking yine çıkmaz** (ve 3-and-D açık listede kalır; All-Around yok).

**2025-26** — 6 Ecosystem oyuncusu, 2 tanesi A≠B:

| oyuncu | bugün | A (sade) | B (gevşek) |
|---|---|---|---|
| Cade Cunningham | Ecosystem | Gravity Ecosystem | Gravity Ecosystem |
| Jimmy Butler III | Ecosystem | Slashing Ecosystem | Pressure Ecosystem |
| Kevin Durant | Ecosystem | Gravity Ecosystem | Gravity Ecosystem |
| Luka Dončić | Ecosystem | Gravity Ecosystem | Gravity Ecosystem |
| Nikola Jokić | Ecosystem | Stretch Ecosystem | Stretch Ecosystem |
| Paolo Banchero | Ecosystem | Ecosystem | Pressure Ecosystem |

**2026-27** — 4 Ecosystem oyuncusu, 2 tanesi A≠B:

| oyuncu | bugün | A (sade) | B (gevşek) |
|---|---|---|---|
| Cade Cunningham | Ecosystem | Pick-and-Roll Ecosystem | Pick-and-Roll Ecosystem |
| LeBron James | Ecosystem | Ecosystem | Three-Level Ecosystem |
| Luka Dončić | Ecosystem | Gravity Ecosystem | Gravity Ecosystem |
| Stephon Castle | Ecosystem | Ecosystem | Three-Level Ecosystem |

Tüm sezonlar: B'de sıfatsız oranı 0.557 vs A 0.563; ardışık aynı sıfat (c) B 0.686 vs A 0.681. Fark küçük: Ecosystem küçük bir grup (yılda 4-6 oyuncu). B'nin bedeli: 'Shotmaker/Pressure/Three-Level' Ecosystem'de yeniden görünür; bunlar bu grupta zaten çok yaygın (aktif %67-83) olduğu için ayırt edici değiller — B sıfatsızlığı azaltır ama bilgi artırmaz. **Öneri: A** (sade), LeBron gibi isimlerin yalnız 'Ecosystem' kalması kabul edilebilir bir bedel; karar Gökdeniz'in.

## v2.5 Oyuncu tablosu 2025-26: tanınan + her arketipten 3 sıradan

`2. sıfat` kartta görünmez (oyuncu sayfası alanı); `(est.)` = tahmini Gravity bayrağı (metne gömülü değil, rozet).

| grup | oyuncu | bugün | v1 (c) | v2 kart | 2. sıfat | est |
|---|---|---|---|---|---|---|
| tanınan | Al Horford | Anchor | Playmaking Anchor | Playmaking Anchor |  |  |
| tanınan | Alex Caruso | Stopper | Stopper | Stopper |  |  |
| tanınan | Anthony Davis | Force | Force | Force |  |  |
| tanınan | Anthony Edwards | Engine | Three-Level 3-and-D Engine | Gravity Engine | Three-Level |  |
| tanınan | Bam Adebayo | Force | Pressure Three-Level Force | Three-Level Force |  |  |
| tanınan | Brook Lopez | Anchor | Anchor | Anchor |  |  |
| tanınan | Chris Paul | Creator | Creator | Creator |  |  |
| tanınan | Clint Capela | Anchor | Anchor | Anchor |  |  |
| tanınan | DeAndre Jordan | Finisher | Slashing Finisher | Finisher |  |  |
| tanınan | DeMar DeRozan | Creator | Shotmaker Gravity Creator | Gravity Creator | Shotmaker |  |
| tanınan | Devin Booker | Engine | Shotmaker Gravity Engine | Gravity Engine | Shotmaker |  |
| tanınan | Domantas Sabonis | Hub | Hub | Hub |  |  |
| tanınan | Donovan Mitchell | Engine | Three-Level 3-and-D Engine | Gravity Engine | Three-Level |  |
| tanınan | Draymond Green | Connector | Playmaking Connector | Connector |  |  |
| tanınan | Giannis Antetokounmpo | Force | Playmaking Pressure Force | Heliocentric Force | Playmaking |  |
| tanınan | Ja Morant | Engine | Pressure Engine | Pressure Engine |  |  |
| tanınan | Jalen Brunson | Engine | Shotmaker Pick-and-Roll Engine | Gravity Engine | Pick-and-Roll |  |
| tanınan | James Harden | Engine | Gravity Pressure Engine | Gravity Engine | Pressure |  |
| tanınan | Jayson Tatum | Force | Pick-and-Roll Three-Level Force | Pick-and-Roll Force | Heliocentric |  |
| tanınan | Joel Embiid | Force | Shotmaker Playmaking Force | Shotmaker Force | Playmaking |  |
| tanınan | Jrue Holiday | Engine | 3-and-D Three-Level Engine | Three-Level Engine | Shotmaker |  |
| tanınan | Karl-Anthony Towns | Force | Scoring Three-Level Force | Scoring Force | Three-Level |  |
| tanınan | Kawhi Leonard | Engine | Shotmaker 3-and-D Engine | Gravity Engine | Shotmaker |  |
| tanınan | Kevin Durant | Ecosystem | Gravity Scoring Ecosystem | Gravity Ecosystem | Scoring |  |
| tanınan | Kevin Love | Connector | Connector | Connector |  |  |
| tanınan | Klay Thompson | Spacer | Gravity Spacer | Gravity Spacer |  |  |
| tanınan | Kyle Lowry | Spacer | Spacer | Spacer |  |  |
| tanınan | LeBron James | Engine | Pressure Shotmaker Engine | Pressure Engine | Shotmaker |  |
| tanınan | Luka Dončić | Ecosystem | Pick-and-Roll Gravity Ecosystem | Gravity Ecosystem | Pick-and-Roll |  |
| tanınan | Mike Conley | Creator | Creator | Creator |  |  |
| tanınan | Nikola Jokić | Ecosystem | Stretch Ecosystem | Stretch Ecosystem |  |  |
| tanınan | Paul George | Stopper | Shotmaker Stretch Stopper | Shotmaker Stopper | 3-and-D |  |
| tanınan | Rudy Gobert | Anchor | All-Around Anchor | Anchor |  |  |
| tanınan | Russell Westbrook | Engine | Three-Level Engine | Three-Level Engine |  |  |
| tanınan | Shai Gilgeous-Alexander | Engine | Shotmaker Pick-and-Roll Engine | Gravity Engine | Shotmaker |  |
| tanınan | Stephen Curry | Engine | 3-and-D Gravity (est.) Engine | Gravity Engine | Shotmaker | est. |
| tanınan | Steven Adams | Anchor | Anchor | Anchor |  |  |
| tanınan | Trae Young | Engine | Pick-and-Roll Shotmaker Engine | Pick-and-Roll Engine | Shotmaker |  |
| tanınan | Victor Wembanyama | Anchor | Three-Level Gravity Anchor | Gravity Anchor | Three-Level |  |
| tanınan | Zion Williamson | Force | Pressure Slashing Force | Slashing Force |  |  |
| sıradan:Engine | Nolan Traore | Engine | Speed Engine | Speed Engine |  |  |
| sıradan:Engine | Jeremiah Fears | Engine | All-Around Engine | Engine |  |  |
| sıradan:Engine | Tyrese Martin | Engine | Engine | Engine |  |  |
| sıradan:Hub | Bobby Portis | Hub | Stretch Hub | Stretch Hub |  |  |
| sıradan:Hub | Jarace Walker | Hub | Hub | Hub |  |  |
| sıradan:Connector | Bruce Brown | Connector | Connector | Connector |  |  |
| sıradan:Connector | Day'Ron Sharpe | Connector | Connector | Connector |  |  |
| sıradan:Connector | Nique Clifford | Connector | Speed Connector | Speed Connector |  |  |
| sıradan:Creator | Tyus Jones | Creator | Creator | Creator |  |  |
| sıradan:Creator | Trendon Watford | Creator | Creator | Creator |  |  |
| sıradan:Creator | Caleb Martin | Creator | Creator | Creator |  |  |
| sıradan:Anchor | Goga Bitadze | Anchor | Slashing Anchor | Anchor |  |  |
| sıradan:Anchor | Mouhamed Gueye | Anchor | Anchor | Anchor |  |  |
| sıradan:Anchor | Yves Missi | Anchor | Anchor | Anchor |  |  |
| sıradan:Spacer | Tristan da Silva | Spacer | Speed Spacer | Speed Spacer |  |  |
| sıradan:Spacer | Landry Shamet | Spacer | Speed Spacer | Speed Spacer |  |  |
| sıradan:Spacer | Egor Dëmin | Spacer | Playmaking Speed Spacer | Playmaking Spacer | Speed |  |
| sıradan:Finisher | Pete Nance | Finisher | Finisher | Finisher |  |  |
| sıradan:Finisher | Luke Kornet | Finisher | Slashing Finisher | Finisher |  |  |
| sıradan:Finisher | Guerschon Yabusele | Finisher | Finisher | Finisher |  |  |
| sıradan:Force | GG Jackson | Force | Force | Force |  |  |
| sıradan:Force | Keldon Johnson | Force | Force | Force |  |  |
| sıradan:Force | Precious Achiuwa | Force | Force | Force |  |  |
| sıradan:Initiator | Micah Peavy | Initiator | Initiator | Initiator |  |  |
| sıradan:Stopper | Dru Smith | Stopper | Stopper | Stopper |  |  |
| sıradan:Stopper | Jake LaRavia | Stopper | All-Around Stopper | Stopper |  |  |
| sıradan:Stopper | Aaron Wiggins | Stopper | Speed Stopper | Speed Stopper |  |  |
| sıradan:Rim Runner | Jarred Vanderbilt | Rim Runner | Rim Runner | Rim Runner |  |  |
| sıradan:Rim Runner | Leonard Miller | Rim Runner | Rim Runner | Rim Runner |  |  |
| sıradan:Rim Runner | Jakob Poeltl | Rim Runner | Slashing Rim Runner | Rim Runner |  |  |

## v2.5 Oyuncu tablosu 2026-27: tanınan + her arketipten 3 sıradan

`2. sıfat` kartta görünmez (oyuncu sayfası alanı); `(est.)` = tahmini Gravity bayrağı (metne gömülü değil, rozet).

| grup | oyuncu | bugün | v1 (c) | v2 kart | 2. sıfat | est |
|---|---|---|---|---|---|---|
| tanınan | Victor Wembanyama | Anchor | Three-Level Shotmaker Anchor | Shotmaker Anchor | Three-Level |  |
| tanınan | Luka Dončić | Ecosystem | Gravity Pick-and-Roll Ecosystem | Gravity Ecosystem | Pick-and-Roll |  |
| tanınan | Nikola Jokić | Connector | Playmaking Connector | Connector |  |  |
| tanınan | Giannis Antetokounmpo | Force | Pressure Playmaking Force | Playmaking Force | Shotmaker |  |
| tanınan | Jayson Tatum | Force | Pick-and-Roll Three-Level Force | Gravity Force | Pick-and-Roll |  |
| tanınan | Stephen Curry | Engine | 3-and-D Scoring Engine | Scoring Engine | Shotmaker |  |
| tanınan | Donovan Mitchell | Engine | Three-Level Gravity Engine | Gravity Engine | Three-Level |  |
| tanınan | Shai Gilgeous-Alexander | Engine | Shotmaker Gravity Engine | Gravity Engine | Shotmaker |  |
| tanınan | Jalen Brunson | Engine | Shotmaker Three-Level Engine | Gravity Engine | Three-Level |  |
| tanınan | Devin Booker | Engine | Shotmaker Gravity Engine | Gravity Engine | Shotmaker |  |
| tanınan | LeBron James | Ecosystem | Ecosystem | Ecosystem |  |  |
| tanınan | Trae Young | Engine | Pick-and-Roll Shotmaker Engine | Gravity Engine | Pick-and-Roll |  |
| tanınan | James Harden | Engine | 3-and-D Gravity Engine | Gravity Engine | Pressure |  |
| tanınan | Kyrie Irving | Engine | Gravity Three-Level Engine | Gravity Engine | Three-Level |  |
| tanınan | Damian Lillard | Engine | Pick-and-Roll Shotmaker Engine | Pick-and-Roll Engine | Shotmaker |  |
| tanınan | Joel Embiid | Force | Playmaking Pressure Force | Playmaking Force |  |  |
| tanınan | Paul George | Stopper | Stretch Shotmaker Stopper | Gravity Stopper | Shotmaker |  |
| tanınan | Karl-Anthony Towns | Connector | Three-Level Pressure Connector | Three-Level Connector | Pressure |  |
| tanınan | Ja Morant | Engine | Pick-and-Roll Three-Level Engine | Pick-and-Roll Engine | Three-Level |  |
| tanınan | Bam Adebayo | Force | Pressure Shotmaker Force | Shotmaker Force |  |  |
| tanınan | Anthony Davis | Force | Scoring Shotmaker Force | Scoring Force | Shotmaker |  |
| tanınan | Kevin Durant | Force | Gravity Shotmaker Force | Gravity Force | Shotmaker |  |
| tanınan | Jrue Holiday | Engine | 3-and-D Engine | Engine |  |  |
| tanınan | Zion Williamson | Force | Pressure Scoring Force | Scoring Force |  |  |
| tanınan | Domantas Sabonis | Hub | Hub | Hub |  |  |
| tanınan | Rudy Gobert | Anchor | All-Around Anchor | Anchor |  |  |
| tanınan | Alex Caruso | Stopper | 3-and-D Stopper | 3-and-D Stopper |  |  |
| tanınan | Brook Lopez | Anchor | Stretch Anchor | Stretch Anchor |  |  |
| tanınan | Klay Thompson | Spacer | Gravity Spacer | Gravity Spacer |  |  |
| tanınan | Draymond Green | Connector | Playmaking Connector | Connector |  |  |
| tanınan | DeMar DeRozan | Creator | Creator | Creator |  |  |
| tanınan | Al Horford | Anchor | Anchor | Anchor |  |  |
| tanınan | Anthony Edwards | Engine | 3-and-D Three-Level Engine | Three-Level Engine | Scoring |  |
| tanınan | Clint Capela | Rim Runner | Rim Runner | Rim Runner |  |  |
| tanınan | DeAndre Jordan | Rim Runner | Rim Runner | Rim Runner |  |  |
| tanınan | Kawhi Leonard | Stopper | Pressure Scoring Stopper | Pressure Stopper | Scoring |  |
| tanınan | Mike Conley | Creator | 3-and-D Creator | Creator |  |  |
| tanınan | Steven Adams | Rim Runner | Rim Runner | Rim Runner |  |  |
| tanınan | Tyrese Haliburton | Engine | Shotmaker Pick-and-Roll Engine | Shotmaker Engine | Pick-and-Roll |  |
| sıradan:Engine | Scoot Henderson | Engine | Engine | Engine |  |  |
| sıradan:Engine | Egor Dëmin | Engine | Speed Engine | Speed Engine |  |  |
| sıradan:Engine | Brayden Burries | Engine | Speed Engine | Speed Engine |  |  |
| sıradan:Connector | Kris Dunn | Connector | Playmaking Connector | Connector |  |  |
| sıradan:Connector | Day'Ron Sharpe | Connector | Playmaking Connector | Connector |  |  |
| sıradan:Connector | Ronald Holland II | Connector | Connector | Connector |  |  |
| sıradan:Creator | Jerami Grant | Creator | Creator | Creator |  |  |
| sıradan:Creator | Keldon Johnson | Creator | Creator | Creator |  |  |
| sıradan:Creator | Jamal Shead | Creator | Creator | Creator |  |  |
| sıradan:Anchor | Yves Missi | Anchor | Anchor | Anchor |  |  |
| sıradan:Anchor | Mo Bamba | Anchor | Anchor | Anchor |  |  |
| sıradan:Anchor | Mitchell Robinson | Anchor | Anchor | Anchor |  |  |
| sıradan:Spacer | Nate Ament | Spacer | Spacer | Spacer |  |  |
| sıradan:Spacer | Bub Carrington | Spacer | Spacer | Spacer |  |  |
| sıradan:Spacer | Jamison Battle | Spacer | Spacer | Spacer |  |  |
| sıradan:Finisher | Sam Hauser | Finisher | Speed 3-and-D Finisher | Speed Finisher | 3-and-D |  |
| sıradan:Finisher | Gary Payton II | Finisher | Slashing Finisher | Slashing Finisher |  |  |
| sıradan:Finisher | Bilal Coulibaly | Finisher | Finisher | Finisher |  |  |
| sıradan:Force | Ivica Zubac | Force | Force | Force |  |  |
| sıradan:Force | Precious Achiuwa | Force | Force | Force |  |  |
| sıradan:Force | Derik Queen | Force | Pressure Force | Force |  |  |
| sıradan:Initiator | Carter Bryant | Initiator | Initiator | Initiator |  |  |
| sıradan:Stopper | Micah Peavy | Stopper | Stopper | Stopper |  |  |
| sıradan:Stopper | Josh Okogie | Stopper | Stopper | Stopper |  |  |
| sıradan:Stopper | Baylor Scheierman | Stopper | 3-and-D Stopper | 3-and-D Stopper |  |  |
| sıradan:Rim Runner | Goga Bitadze | Rim Runner | Slashing Rim Runner | Rim Runner |  |  |
| sıradan:Rim Runner | Khaman Maluach | Rim Runner | Slashing Rim Runner | Rim Runner |  |  |
| sıradan:Rim Runner | Jakob Poeltl | Rim Runner | All-Around Rim Runner | Rim Runner |  |  |

## v2.6 Kalan garip etiketler (dürüst liste; kural listesine EKLENMEDİ, öneri olarak)

Her etiket için 2025-26 / 2026-27 havuzundan örnek oyuncular (A, c). Önerilen yeni yasaklar nedenin sonunda 'öneri' olarak işaretli.

| etiket | örnekler | neden garip |
|---|---|---|
| Stretch Rim Runner | 2026-27: Jalen Smith | Rim Runner bitirici/koşucu; 'stretch' (üçlük açan uzun) onu çelişkili anlatıyor → öneri: Stretch × Rim Runner da listeye. |
| Stretch Connector | 2026-27: Evan Mobley | Connector dağıtım/yan rol; Stretch tek başına 'şutçu uzun' diyor, isimle zayıf ilişki → öneri: Stretch × Connector. |
| Stretch Ecosystem | 2025-26: Nikola Jokić | Ecosystem 'her şeyi yapan merkez'; Stretch onu küçültüyor (Jokić'te şut açan sıfat dar kalıyor). |
| Playmaking Spacer | 2025-26: Bub Carrington, Collin Gillespie, Egor Dëmin · 2026-27: Brandin Podziemski, De'Anthony Melton | Spacer şutçu rolü; Playmaking ile birlikte 'dağıtan şutçu' çelişkisi → öneri: Playmaking × Spacer. |
| Playmaking Anchor | 2025-26: Al Horford, Evan Mobley | Anchor pota koruyucu pivot; Playmaking (dağıtan big) ek bilgi ama isimle farklı eksen; sınırda, çelişki değil. |
| Playmaking Stopper | 2025-26: Donte DiVincenzo, Jalen Suggs, Jose Alvarado · 2026-27: Derrick White, Ayo Dosunmu, VJ Edgecombe | Stopper çevre savunmacısı; Playmaking 'dağıtıcı' okunur, bilgi taşıyor ama savunma kimliğini bulanıklaştırır. |
| Gravity Stopper | 2025-26: Kevin Huerter, Reed Sheppard · 2026-27: Paul George, Devin Vassell, Kevin Huerter | Stopper savunma kimliği; Gravity (şut tehdidi) ekleniyor, birlikte okunması zor ('3-and-D' demek istenen). |
| Gravity Anchor | 2025-26: Victor Wembanyama | Anchor pivot; Gravity (şutla çekme) Wembanyama tipi için doğru ama Anchor adıyla çelişir görünür. |
| Speed Anchor | 2025-26: Sam Hauser · 2026-27: Jaden McDaniels | Anchor = pota koruyucu; Speed (tempo/hız) pivotta çelişkili. |
| Speed Force | 2025-26: Cedric Coward, Matas Buzelis · 2026-27: Kyshawn George, AJ Dybantsa, Matas Buzelis | Force ağır forvet; Speed ile birlikte 'hızlı güç forveti' olarak okunur, sınırda. |
| Speed Stopper | 2025-26: Aaron Wiggins, Toumani Camara · 2026-27: Quenton Jackson, Jake LaRavia, Pelle Larsson | Stopper çevre savunmacı; Speed anlamsız bir ek (savunmayı mı hücumu mu anlatıyor belirsiz). |
| Pressure Spacer | 2026-27: Quentin Grimes | Spacer şutçu; Pressure (pota baskısı) çelişkili → öneri: Pressure × Spacer. |
| Slashing Ecosystem | 2025-26: Jimmy Butler III | Ecosystem merkez oyun kurucu; Slashing küçültüyor (Option A'da Butler). |
| Heliocentric Force | 2025-26: Cooper Flagg, Giannis Antetokounmpo | Heliocentric (top sende) + Force: her şey top-hakimiyeti, isimle tekrar etmiyor ama sezgisel olarak 'Engine' beklenir. |
| Pick-and-Roll Ecosystem | 2026-27: Cade Cunningham | Pick-and-Roll serbest (Gökdeniz kararı); ama Ecosystem onu zaten kapsıyor olabilir — sınırda. |
| Pick-and-Roll Stopper | 2025-26: Ajay Mitchell | Stopper çevre savunmacı; Pick-and-Roll hücum sıfatı, isimle ilgisiz (uzun etiket, 20 kar.). |

16 etiket işaretli. Çoğu 'sıfat isimle çelişmiyor ama bilgi eklemiyor / bulanıklaştırıyor' sınıfında; gerçek çelişkiler (Stretch×Rim Runner, Stretch×Connector, Playmaking×Spacer, Pressure×Spacer) açık listeye eklenmesi için önerilir. Kalan sıfatsız oranı yüksek (%56): bu bilinçli bedel — yanlış sıfat yazmaktansa isim tek başına kalır.

---

# Sürüm 3.1 — 1983-84…2012-13 sıfatlı etiketler + 2013'le dikiş (v3'ün DÜZELTMESİ; YALNIZ rapor; canlıya hiçbir şey bağlı değil)

İsim: canlı tarihsel `primary_arch` (`historical__labeled.parquet`), aynen. Seçim kuralı v2 (tek sıfat, 2. sıfat ayrı alan, `BAN`, histerezis, Ecosystem A, All-Around yok). Ek yasaklar (Playmaking×Spacer, Pressure×Spacer, Speed×{Anchor,Stopper}, Stretch×{Rim Runner,Connector,Ecosystem}) **ÖNERİ**: Gökdeniz henüz onaylamadı → her yerde iki sürüm: *onaylı kurallar* (`base`) ve *+öneri* (`plus`). Eşik/imza/formül DEĞİŞMEDİ; kaydedilmiş 2026-27 görüntüsü, dış çekim/sunucu işi yok.

## v3.0 Bugün ekranda ne görünüyor ve bu sıfat için ne kadar güvenilir

- Repoda `*__hist_merged.parquet` **yok** (0 dosya); `src/fetch_bref_pergame.py` `build_hist_merged` sütunları: PTS, REB, AST, STL, BLK, FGA, FG_PCT, FG3A, FG3_PCT, FTA, TOV, MIN, GP, POSITION; `bref_advanced` dosyası varsa USG_PCT, AST_PCT, TS_PCT, BPM, TRB/BLK/STL/TOV_PCT; türetilen AST_TO, FT_RATE. **FGM/FG3M ve tüm takip/hustle sütunları yok.** Repoda `bref_advanced` yalnız 2010-11+ (15 dosya); `historical__labeled.parquet`'te (1983-84…2024-25) ise yalnız şunlar var: PTS, REB, AST, STL, BLK, FGA, FG_PCT, FG3A, FG3_PCT, FTA, TOV, BPM (USG/TS/AST_PCT yok). Sunucudaki hist_merged'in içeriğini buradan göremem.
- Canlı kod (`api/main.py` ~2715-2755, `get_historical_player_scores`): sezon zengin skor dosyasında değilse modifier'lar hist_merged'den **anlık** hesaplanır; eşik imzanınki değil **sabit 0.70**; `engine.score_component` eksik metriği sessizce düşürüp kalan ağırlığı yeniden normalize eder; tüm blok `try/except: pass` içinde.
- Herkese açık API'den gözlem (7 istek, yavaş): Jordan 1995-96, Bird 1987-88, Kobe 2005-06 ve 2009-10, Iverson 2000-01, LeBron 2012-13 → **`modifier_scores` ve `active_modifiers` boş**; LeBron 2013-14 → 13 skor dolu. Yani **bugün ekranda 2013 öncesi için hiçbir sıfat/özellik görünmüyor**. Sebep bu gözlemden kesin ayırt edilemez (sunucuda hist_merged yok ya da blok hatayı yutuyor); sonuç: bu yol **hiç doğrulanmamış**, ve şu an canlıda etkisi yok.

## v3.1-düzeltme: v3'ün 'yalnız Playmaking' sonucu neden değişti

v3'te kısıtlı skor yalnız ham sütunlarla (PTS, REB, AST, STL, BLK, FGA, FG_PCT, FG3A, FG3_PCT, FTA, FT_RATE) hesaplandı. İki eksik vardı: (A) **kutudan türetilebilenler kullanılmamıştı:** FGM = FGA×FG_PCT, FG3M = FG3A×FG3_PCT (boş = 0 deneme), FTM = PTS − 2·FGM − FG3M, TS_PCT = PTS/(2(FGA+.44FTA)), PCT_PTS_3PT = 3·FG3M/PTS, USG ≈ (FGA+.44·FTA)·48/(MIN·takım pozesyonu) ve AST_PCT ≈ AST/((MIN/48)·takım FGM − FGM) — takım toplamları tablodaki oyuncuların (değer×GP) toplamından, çok takımlı satırlarda lig ortalaması takım; **TOV yok** (2013+ tablosunda yok; TOV'lu USG/AST_TO sunucu işinde gerçek tablolarla). Doğrulamada 2013+ tablosundaki gerçek USG/TS/FGM'nin üstüne de türetilmişi yazılır: iki taraf AYNI tanımı kullanır. (B) **Stretch'in canlı PF/C pozisyon maskesi** (skor ×0.30, `POS_PENALTY`) kısıtlı skorda uygulanmamıştı; tam skor uygulanmış olduğu için karşılaştırma haksızdı.

| özellik | v3 (ham sütun) | v3 + Stretch maskesi | v3.1 (türetilmiş + maske) | ağırlık payı v3 → v3.1 |
|---|---|---|---|---|
| Heliocentric | 0.562 | 0.562 | 0.605 | 0.14 → 0.62 |
| Pressure | 0.497 | 0.497 | 0.485 | 0.50 → 0.58 |
| Shotmaker | 0.365 | 0.365 | 0.425 | 0.10 → 0.28 |
| Scoring | 0.251 | 0.251 | 0.974 | 0.56 → 1.00 |
| Stretch | 0.241 | 0.605 | 0.830 | 0.74 → 0.96 |
| 3-and-D | 0.455 | 0.455 | 0.631 | 0.42 → 0.66 |
| Playmaking | 0.837 | 0.837 | 0.909 | 0.24 → 0.46 |

Kesinlik = kısıtlı skor aktifken tam skorun da aktif olma oranı (imza eşiği aynen, 13 sezon, havuz). Scoring .25 → .97: v3'te yalnız PTS/FGA/AST kalıyordu, USG/TS/AST_PCT'nin türetilmesiyle imzanın tamamı hesaplanabilir oldu. Stretch .24 → .83: iki düzeltmenin birleşimi (maske tek başına .61).

## v3.2 Özellik başına: elde olan veri, doğrulama, kabul

Doğrulama: 2013-14…2025-26 (13 sezon, havuz GP×MIN≥700) aynı oyuncu iki kez skorlandı — (i) tam stored skor, (ii) yalnız 1983+ tabloda olan ham + türetilmiş metriklerle (PTS, REB, AST, STL, BLK, FGA, FG_PCT, FG3A, FG3_PCT, FTA, FT_RATE, FGM, FG3M, FTM, TS_PCT, PCT_PTS_3PT, USG_PCT, AST_PCT; motorun kendi fonksiyonları, eksik metrik düşer, ağırlık yeniden normalize; Stretch'te canlı PF/C maskesi). Aktif kararı = imzanın eşiği (değişmedi). **Kabul: kesinlik ≥ 0.80** (restricted aktifken tam skor da aktif) **ve** veri kapsamı ≥ 0.85 (kullanılan her metrik era havuzunda dolu). TOV 2013+ tablosunda olmadığı için (USG'ye TOV, Playmaking `AST_TO` .10) iki tarafta da dışarıda; ağırlık payı hem ortak sette (R) hem TOV dahil (H) verildi.

| özellik | ağırlık payı (R) | (H, TOV dahil) | kapsam 1983-95/1996-2012 | kesinlik | duyarlılık | en kötü sezon kesinliği | kısıtlı/tam aktif sayısı | karar |
|---|---|---|---|---|---|---|---|---|
| Heliocentric | 0.62 | 0.62 | 1.00/1.00 | 0.605 | 0.824 | 0.375 | 387/284 | 1983-95: RED (kesinlik) · 1996-2012: RED (kesinlik) |
| Pressure | 0.58 | 0.58 | 1.00/1.00 | 0.485 | 0.968 | 0.380 | 1190/596 | 1983-95: RED (kesinlik) · 1996-2012: RED (kesinlik) |
| Shotmaker | 0.28 | 0.28 | 1.00/1.00 | 0.425 | 0.694 | 0.323 | 990/607 | 1983-95: RED (kesinlik) · 1996-2012: RED (kesinlik) |
| Three-Level | 0.00 | 0.00 | 0.00/0.00 | — | — | — | — | VERİ YOK → sıfat yok (sütun düzeyinde) |
| Scoring | 1.00 | 1.00 | 1.00/1.00 | 0.974 | 0.899 | 0.875 | 228/247 | 1983-95: KABUL · 1996-2012: KABUL |
| Speed | 0.00 | 0.00 | 0.00/0.00 | — | — | — | — | VERİ YOK → sıfat yok (sütun düzeyinde) |
| All-Around | — | — | — | — | — | — | — | sıfat olarak YOK (v2 kararı) |
| Gravity | 0.00 | 0.00 | 0.00/0.00 | — | — | — | — | VERİ YOK → sıfat yok (sütun düzeyinde) |
| Stretch | 0.96 | 0.96 | 0.91/1.00 | 0.830 | 1.000 | 0.727 | 218/181 | 1983-95: KABUL · 1996-2012: KABUL |
| Slashing | 0.00 | 0.00 | 0.00/0.00 | — | — | — | — | VERİ YOK → sıfat yok (sütun düzeyinde) |
| Pick-and-Roll | 0.00 | 0.00 | 0.00/0.00 | — | — | — | — | VERİ YOK → sıfat yok (sütun düzeyinde) |
| 3-and-D | 0.66 | 0.66 | 1.00/1.00 | 0.631 | 0.878 | 0.343 | 729/524 | 1983-95: RED (kesinlik) · 1996-2012: RED (kesinlik) |
| Playmaking | 0.46 | 0.56 | 1.00/1.00 | 0.909 | 0.951 | 0.844 | 1335/1276 | 1983-95: KABUL · 1996-2012: KABUL |

En kötü sezon kesinliği < .70 olan sezonlar işaretli (tabloda yok = hiç yok): hiçbiri (yalnız kabul edilen özellikler listelendi).

**Sütun düzeyinde veri yok (2013 öncesi, her iki dönem):** Speed (AVG_SPEED/DIST_MILES), Gravity, Pick-and-Roll, Slashing, Three-Level (bölge sayıları) — hiçbir sütun yok → sıfat YOK. Kısmi veri (eldeki ağırlık payı): Heliocentric %62, Pressure %58, Shotmaker %28, Scoring %100, Stretch %96, 3-and-D %66, Playmaking %46.

**Sonuç:** kesinlik ≥ 0.80 geçen özellikler: **Scoring, Stretch, Playmaking**; geçemeyenler: Heliocentric (0.60), Pressure (0.48), Shotmaker (0.42), 3-and-D (0.63). Kabul edilenlerde .70 altına inen sezon: YOK. Geçemeyenlerde kısıtlı skor aktif dediğinde tam skor çoğu zaman aktif değil; kabul edilenlerin 'en kötü sezon' kesinliği tabloda.

**Seçilen sıfatın aynı çıkma oranı** (2013-26, kısıtlı etiket → tam etiket; v2+öneri kuralları): yalnız kabul edilen özellik (Scoring, Stretch, Playmaking): sıfat çıkan 501 oyuncu-sezonun **%60**'inde tam etiket de aynı sıfat; kısıtlı sıfat tam skorun aktif kümesinde: %88. Karşılaştırma — 7 kısmi-veri özelliğinin hepsi açık olsaydı: sıfat çıkan 1577 oyuncu-sezonda aynı çıkma **%34**, tam aktif kümede %54 → bu yüzden kapı gerekli.

## v3.3 Yan ürün: canlıdaki sabit 0.70'in etkisi (yalnız rapor, düzeltme yok)

- **2013-14…2025-26, tam skor**: 2924/4210 havuz oyuncu-sezonunda (%69.5) sabit .70 ile imza eşiği arasında en az bir özellik farklı. Özellik başına (fazladan aktif / eksik aktif): Heliocentric 1231/0, Pressure 498/0, Shotmaker 572/0, Three-Level 86/0, Scoring 497/0, Speed 357/0, All-Around 0/1333, Gravity 39/0, Stretch 197/0, Slashing 246/0, Pick-and-Roll 150/0, 3-and-D 377/0, Playmaking 319/0
- **1983-84…2012-13, kısıtlı skor (tüm özellikler)**: 4520/8448 havuz oyuncu-sezonunda (%53.5) sabit .70 ile imza eşiği arasında en az bir özellik farklı. Özellik başına (fazladan aktif / eksik aktif): Heliocentric 2158/0, Pressure 735/0, Shotmaker 999/0, Scoring 744/0, All-Around 0/1769, Stretch 122/0, 3-and-D 663/0, Playmaking 609/0
- Not: imza eşiği .70'ten YÜKSEK olan 12 özellikte (Three-Level .72 … Heliocentric .93) sabit .70 **fazladan** aktif yapar; eşiği .70'ten düşük tek özellik All-Around (.45) için **eksik** aktif yapar (.45–.70 arası kaçar). Yön özelliğe göre sabit; yani sabit .70 'çok cömert' (All-Around hariç).

## v3.4 Ölçüler (havuz GP×MIN≥700)

| dönem | kural | sıfatsız | yaygınlık | ardışık aynı ilk sıfat | aynı arketipte kalanlarda | farklı etiket | en uzun etiket |
|---|---|---|---|---|---|---|---|
| 1983-95 | onaylı kurallar | 0.872 | Scoring 0.088, Playmaking 0.026, Stretch 0.014 | 0.947 | 0.953 | 32 | 21 |
| 1983-95 | +öneri yasaklar | 0.881 | Scoring 0.089, Playmaking 0.019, Stretch 0.011 | 0.958 | 0.965 | 29 | 21 |
| 1996-2012 | onaylı kurallar | 0.866 | Playmaking 0.061, Scoring 0.058, Stretch 0.014 | 0.929 | 0.934 | 31 | 19 |
| 1996-2012 | +öneri yasaklar | 0.900 | Scoring 0.058, Playmaking 0.028, Stretch 0.014 | 0.928 | 0.930 | 28 | 19 |
| 2013-26 (tam skor) | onaylı kurallar | 0.563 | Speed 0.105, Pick-and-Roll 0.061, Three-Level 0.057, Pressure 0.045 | 0.681 | 0.738 | 91 | 23 |
| 2013-26 (tam skor) | +öneri yasaklar | 0.579 | Speed 0.094, Pick-and-Roll 0.061, Three-Level 0.058, Pressure 0.044 | 0.678 | 0.742 | 83 | 23 |

Okuma: 2013 öncesi kabul edilen özellikler: Playmaking, Scoring, Stretch (1983-95: Playmaking, Scoring, Stretch; 1996-2012: Playmaking, Scoring, Stretch). Yalnız 3 özellik arasından seçildiği için eski dönemdeki 'ardışık aynı sıfat' 2013+ ile doğrudan kıyaslanamaz (seçenek sayısı çok az). Kararlılığın karşılaştırılabilir okuması 2013+ satırıyla birlikte.

## v3.5 Dikiş: 2012-13 → 2013-14

| geçiş | kart sıfatı değişen oran | aynı arketipte kalanlarda değişen | ortak oyuncu |
|---|---|---|---|
| 2012-13 → 2013-14 (eski yöntem → TAM skor, canlı dikiş) | 0.410 | 0.420 | 239 |
| 2012-13 → 2013-14 (kısıtlı → kısıtlı, aynı yöntem) | 0.117 | 0.109 | 239 |
| 1983-84…2012-13 komşu geçişleri ortalaması (kısıtlı) | 0.104 | — | — |
| 2013-14…2025-26 komşu geçişleri ortalaması (tam skor) | 0.345 | — | — |
| 2013-14…2025-26 komşu geçişleri ortalaması (kısıtlı yöntem) | 0.133 | — | — |

Playmaking aktif payı (havuz): 2011-12 0.262, 2012-13 0.288 (kısıtlı) → 2013-14 kısıtlı 0.330 / **tam 0.301** → 2014-15 tam 0.292.

**Okuma:** canlı dikişte (eski yöntem → tam skor) değişen oran 0.410; iki yöntem aynıyken (kısıtlı→kısıtlı) 0.117, komşu geçiş ortalaması 0.104. **Dikişte zıplama VAR** (fark yöntemden/veri başlamasından): 2013-14'te tam skor birçok yeni sıfat (Speed, Pick-and-Roll, Three-Level, Shotmaker…) getiriyor, 2012-13'te yalnız kabul edilen 3 özellik (Scoring/Stretch/Playmaking) olabiliyor; bu 'oyuncu değişti' değil 'veri başladı'. Dikişin kendisi (veri başlıyor) tablolarda 2013-14'ten itibaren sıfat sayısının artmasıyla görünür; kullanıcıya 'sıfat yalnız 2013-14'ten itibaren tam' diye söylenmeli.

## v3.6 Oyuncu tablosu 1983-95: tanınan (zirve sezon = en yüksek `overall_score`) + her arketipten 3 sıradan

| grup | sezon | oyuncu | poz. | bugün (isim) | AST | v3 onaylı kural | v3 +öneri | 2. sıfat |
|---|---|---|---|---|---|---|---|---|
| tanınan (zirve sezon) | 1983-84 | Alex English | SF | Ecosystem | 5.0 | Scoring Ecosystem | Scoring Ecosystem |  |
| tanınan (zirve sezon) | 1983-84 | Julius Erving | SF | Engine | 4.0 | Engine | Engine |  |
| tanınan (zirve sezon) | 1984-85 | Bernard King | SF | Engine | 3.7 | Scoring Engine | Scoring Engine |  |
| tanınan (zirve sezon) | 1984-85 | Isiah Thomas | PG | Hub | 13.9 | Hub | Hub |  |
| tanınan (zirve sezon) | 1985-86 | James Worthy | SF | Finisher | 2.7 | Scoring Finisher | Scoring Finisher |  |
| tanınan (zirve sezon) | 1985-86 | Kareem Abdul-Jabbar | C | Engine | 3.5 | Scoring Engine | Scoring Engine |  |
| tanınan (zirve sezon) | 1985-86 | Sidney Moncrief | PG | Hub | 4.9 | Hub | Hub |  |
| tanınan (zirve sezon) | 1986-87 | Dominique Wilkins | SF | Engine | 3.3 | Scoring Engine | Scoring Engine |  |
| tanınan (zirve sezon) | 1986-87 | Kevin McHale | PF | Finisher | 2.6 | Scoring Finisher | Scoring Finisher |  |
| tanınan (zirve sezon) | 1986-87 | Larry Bird | SF | Engine | 7.6 | Scoring Engine | Scoring Engine |  |
| tanınan (zirve sezon) | 1986-87 | Moses Malone | C | Engine | 1.6 | Scoring Engine | Scoring Engine |  |
| tanınan (zirve sezon) | 1987-88 | Michael Jordan | SG | Engine | 5.9 | Scoring Engine | Scoring Engine |  |
| tanınan (zirve sezon) | 1988-89 | Robert Parish | C | Finisher | 2.2 | Scoring Finisher | Scoring Finisher |  |
| tanınan (zirve sezon) | 1988-89 | Chris Mullin | SF | Engine | 5.1 | Scoring Engine | Scoring Engine |  |
| tanınan (zirve sezon) | 1988-89 | Patrick Ewing | C | Finisher | 2.4 | Scoring Finisher | Scoring Finisher |  |
| tanınan (zirve sezon) | 1988-89 | Dennis Rodman | SF | Finisher | 1.2 | Finisher | Finisher |  |
| tanınan (zirve sezon) | 1988-89 | Mark Jackson | PG | Ecosystem | 8.6 | Ecosystem | Ecosystem |  |
| tanınan (zirve sezon) | 1989-90 | Magic Johnson | PG | Ecosystem | 11.5 | Ecosystem | Ecosystem |  |
| tanınan (zirve sezon) | 1989-90 | John Stockton | PG | Ecosystem | 14.5 | Ecosystem | Ecosystem |  |
| tanınan (zirve sezon) | 1989-90 | Muggsy Bogues | PG | Creator | 10.7 | Creator | Creator |  |
| tanınan (zirve sezon) | 1990-91 | Charles Barkley | SF | Connector | 4.2 | Scoring Connector | Scoring Connector |  |
| tanınan (zirve sezon) | 1990-91 | Joe Dumars | SG | Engine | 5.5 | Engine | Engine |  |
| tanınan (zirve sezon) | 1990-91 | Kevin Johnson | PG | Ecosystem | 10.1 | Ecosystem | Ecosystem |  |
| tanınan (zirve sezon) | 1990-91 | Tim Hardaway | PG | Ecosystem | 9.7 | Ecosystem | Ecosystem |  |
| tanınan (zirve sezon) | 1991-92 | Clyde Drexler | SG | Ecosystem | 6.7 | Ecosystem | Ecosystem |  |
| tanınan (zirve sezon) | 1992-93 | Hakeem Olajuwon | C | Anchor | 3.5 | Scoring Anchor | Scoring Anchor |  |
| tanınan (zirve sezon) | 1993-94 | Mark Price | PG | Ecosystem | 7.8 | Ecosystem | Ecosystem |  |
| tanınan (zirve sezon) | 1993-94 | David Robinson | C | Anchor | 4.8 | Scoring Anchor | Scoring Anchor | Stretch |
| tanınan (zirve sezon) | 1993-94 | Shaquille O'Neal | C | Force | 2.4 | Scoring Force | Scoring Force |  |
| tanınan (zirve sezon) | 1994-95 | Reggie Miller | SG | Engine | 3.0 | Scoring Engine | Scoring Engine |  |
| tanınan (zirve sezon) | 1994-95 | Scottie Pippen | SF | Stopper | 5.2 | Playmaking Stopper | Playmaking Stopper |  |
| tanınan (zirve sezon) | 1994-95 | Gary Payton | PG | Ecosystem | 7.1 | Ecosystem | Ecosystem |  |
| tanınan (zirve sezon) | 1994-95 | Dikembe Mutombo | C | Rim Runner | 1.4 | Rim Runner | Rim Runner |  |
| tanınan (zirve sezon) | 1995-96 | Karl Malone | PF | Force | 4.2 | Playmaking Force | Playmaking Force | Scoring |
| tanınan (zirve sezon) | 1995-96 | Mitch Richmond | SG | Engine | 3.1 | Scoring Engine | Scoring Engine |  |
| tanınan (zirve sezon) | 1995-96 | Sam Cassell | PG | Engine | 4.6 | Engine | Engine |  |
| tanınan (zirve sezon) | 1995-96 | Grant Hill | SF | Ecosystem | 6.9 | Ecosystem | Ecosystem |  |
| tanınan (zirve sezon) | 1995-96 | Jason Kidd | PG | Ecosystem | 9.7 | Ecosystem | Ecosystem |  |
| tanınan (zirve sezon) | 1995-96 | Kevin Garnett | SF | Anchor | 1.8 | Anchor | Anchor |  |
| tanınan (zirve sezon) | 1995-96 | Rasheed Wallace | PF | Anchor | 1.3 | Anchor | Anchor |  |
| sıradan:Engine | 1988-89 | Walter Davis | SG | Engine | 2.3 | Engine | Engine |  |
| sıradan:Engine | 1995-96 | Don MacLean | SF | Engine | 1.6 | Engine | Engine |  |
| sıradan:Engine | 1991-92 | Kevin Edwards | PG | Engine | 2.1 | Engine | Engine |  |
| sıradan:Hub | 1983-84 | Alvan Adams | C | Hub | 3.1 | Hub | Hub |  |
| sıradan:Hub | 1995-96 | Doug West | SG | Hub | 1.6 | Hub | Hub |  |
| sıradan:Hub | 1988-89 | Scott Skiles | PG | Hub | 4.9 | Hub | Hub |  |
| sıradan:Connector | 1993-94 | Tyrone Hill | PF | Connector | 0.8 | Connector | Connector |  |
| sıradan:Connector | 1987-88 | Sidney Green | PF | Connector | 1.1 | Connector | Connector |  |
| sıradan:Connector | 1984-85 | Mickey Johnson | PF | Connector | 2.3 | Connector | Connector |  |
| sıradan:Creator | 1983-84 | Steve Hawes | PF | Creator | 1.3 | Creator | Creator |  |
| sıradan:Creator | 1983-84 | Derek Harper | PG | Creator | 2.9 | Creator | Creator |  |
| sıradan:Creator | 1990-91 | Kendall Gill | SG | Creator | 3.7 | Creator | Creator |  |
| sıradan:Anchor | 1984-85 | Dave Corzine | C | Anchor | 1.7 | Anchor | Anchor |  |
| sıradan:Anchor | 1989-90 | Vlade Divac | C | Anchor | 0.9 | Anchor | Anchor |  |
| sıradan:Anchor | 1991-92 | Felton Spencer | C | Anchor | 0.9 | Anchor | Anchor |  |
| sıradan:Spacer | 1990-91 | Brian Quinnett | SG | Spacer | 0.8 | Spacer | Spacer |  |
| sıradan:Spacer | 1989-90 | Mike Woodson | SG | Spacer | 1.1 | Spacer | Spacer |  |
| sıradan:Spacer | 1983-84 | Mike Evans | PG | Spacer | 3.7 | Playmaking Spacer | Spacer |  |
| sıradan:Finisher | 1984-85 | Lewis Lloyd | SG | Finisher | 3.4 | Playmaking Finisher | Playmaking Finisher |  |
| sıradan:Finisher | 1995-96 | Anthony Bowie | SG | Finisher | 1.4 | Finisher | Finisher |  |
| sıradan:Finisher | 1990-91 | Greg Dreiling | C | Finisher | 0.7 | Finisher | Finisher |  |
| sıradan:Force | 1990-91 | Jerome Lane | PF | Force | 2.0 | Force | Force |  |
| sıradan:Force | 1990-91 | Alec Kessler | C | Force | 0.4 | Force | Force |  |
| sıradan:Force | 1991-92 | James Edwards | C | Force | 0.7 | Force | Force |  |
| sıradan:Initiator | 1983-84 | Brook Steppe | SG | Initiator | 1.3 | Initiator | Initiator |  |
| sıradan:Stopper | 1987-88 | Otis Smith | SG | Stopper | 2.2 | Stopper | Stopper |  |
| sıradan:Stopper | 1986-87 | Jerry Reynolds | SF | Stopper | 1.8 | Stopper | Stopper |  |
| sıradan:Stopper | 1992-93 | John Williams | SF | Stopper | 1.9 | Stopper | Stopper |  |
| sıradan:Rim Runner | 1992-93 | Buck Johnson | SF | Rim Runner | 1.2 | Rim Runner | Rim Runner |  |
| sıradan:Rim Runner | 1990-91 | Mark West | C | Rim Runner | 0.5 | Rim Runner | Rim Runner |  |
| sıradan:Rim Runner | 1991-92 | Olden Polynice | C | Rim Runner | 0.6 | Rim Runner | Rim Runner |  |

## v3.6 Oyuncu tablosu 1996-2012: tanınan (zirve sezon = en yüksek `overall_score`) + her arketipten 3 sıradan

| grup | sezon | oyuncu | poz. | bugün (isim) | AST | v3 onaylı kural | v3 +öneri | 2. sıfat |
|---|---|---|---|---|---|---|---|---|
| tanınan (zirve sezon) | 1996-97 | Charles Barkley | PF | Force | 4.7 | Playmaking Force | Playmaking Force |  |
| tanınan (zirve sezon) | 1996-97 | Dennis Rodman | PF | Anchor | 3.1 | Anchor | Anchor |  |
| tanınan (zirve sezon) | 1996-97 | Dikembe Mutombo | C | Anchor | 1.4 | Anchor | Anchor |  |
| tanınan (zirve sezon) | 1996-97 | Dominique Wilkins | SF | Engine | 1.9 | Engine | Engine |  |
| tanınan (zirve sezon) | 1996-97 | Grant Hill | SF | Ecosystem | 7.3 | Ecosystem | Ecosystem |  |
| tanınan (zirve sezon) | 1996-97 | Hakeem Olajuwon | C | Force | 3.0 | Scoring Force | Scoring Force |  |
| tanınan (zirve sezon) | 1996-97 | Joe Dumars | SG | Spacer | 4.0 | Playmaking Spacer | Spacer |  |
| tanınan (zirve sezon) | 1996-97 | John Stockton | PG | Connector | 10.5 | Connector | Connector |  |
| tanınan (zirve sezon) | 1996-97 | Karl Malone | PF | Force | 4.5 | Playmaking Force | Playmaking Force | Scoring |
| tanınan (zirve sezon) | 1996-97 | Kevin Johnson | PG | Ecosystem | 9.3 | Ecosystem | Ecosystem |  |
| tanınan (zirve sezon) | 1996-97 | Michael Jordan | SG | Engine | 4.3 | Scoring Engine | Scoring Engine |  |
| tanınan (zirve sezon) | 1996-97 | Mitch Richmond | SG | Engine | 4.2 | Scoring Engine | Scoring Engine |  |
| tanınan (zirve sezon) | 1996-97 | Muggsy Bogues | PG | Hub | 7.2 | Hub | Hub |  |
| tanınan (zirve sezon) | 1996-97 | Patrick Ewing | C | Force | 2.0 | Scoring Force | Scoring Force |  |
| tanınan (zirve sezon) | 1996-97 | Reggie Miller | SG | Spacer | 3.4 | Scoring Spacer | Scoring Spacer |  |
| tanınan (zirve sezon) | 1996-97 | Scottie Pippen | SF | Stopper | 5.7 | Playmaking Stopper | Playmaking Stopper |  |
| tanınan (zirve sezon) | 1996-97 | Tim Hardaway | PG | Ecosystem | 8.6 | Ecosystem | Ecosystem |  |
| tanınan (zirve sezon) | 1997-98 | Chris Mullin | SF | Spacer | 2.3 | Spacer | Spacer |  |
| tanınan (zirve sezon) | 1997-98 | Clyde Drexler | SG | Engine | 5.5 | Engine | Engine |  |
| tanınan (zirve sezon) | 1997-98 | Mark Jackson | PG | Creator | 8.7 | Creator | Creator |  |
| tanınan (zirve sezon) | 1997-98 | Mark Price | PG | Engine | 4.7 | Engine | Engine |  |
| tanınan (zirve sezon) | 1997-98 | David Robinson | C | Anchor | 2.7 | Scoring Anchor | Scoring Anchor |  |
| tanınan (zirve sezon) | 1999-00 | Gary Payton | PG | Ecosystem | 8.9 | Ecosystem | Ecosystem |  |
| tanınan (zirve sezon) | 1999-00 | Shaquille O'Neal | C | Anchor | 3.8 | Playmaking Anchor | Scoring Anchor |  |
| tanınan (zirve sezon) | 2000-01 | Rasheed Wallace | PF | Force | 2.8 | Stretch Force | Stretch Force | Scoring |
| tanınan (zirve sezon) | 2000-01 | Ray Allen | SG | Engine | 4.6 | Scoring Engine | Scoring Engine |  |
| tanınan (zirve sezon) | 2000-01 | Vince Carter | SF | Force | 3.9 | Playmaking Force | Playmaking Force | Scoring |
| tanınan (zirve sezon) | 2000-01 | Shawn Marion | SF | Anchor | 2.0 | Scoring Anchor | Scoring Anchor |  |
| tanınan (zirve sezon) | 2000-01 | Steve Francis | PG | Ecosystem | 6.5 | Ecosystem | Ecosystem |  |
| tanınan (zirve sezon) | 2002-03 | Jason Kidd | PG | Ecosystem | 8.9 | Ecosystem | Ecosystem |  |
| tanınan (zirve sezon) | 2002-03 | Kobe Bryant | SG | Ecosystem | 5.9 | Ecosystem | Ecosystem |  |
| tanınan (zirve sezon) | 2002-03 | Tracy McGrady | SG | Ecosystem | 5.5 | Scoring Ecosystem | Scoring Ecosystem |  |
| tanınan (zirve sezon) | 2003-04 | Kevin Garnett | PF | Force | 5.0 | Playmaking Force | Playmaking Force | Scoring |
| tanınan (zirve sezon) | 2003-04 | Sam Cassell | PG | Ecosystem | 7.3 | Ecosystem | Ecosystem |  |
| tanınan (zirve sezon) | 2003-04 | Tim Duncan | PF | Anchor | 3.1 | Scoring Anchor | Scoring Anchor |  |
| tanınan (zirve sezon) | 2003-04 | Peja Stojakovic |  | Spacer | 2.1 | Scoring Spacer | Scoring Spacer |  |
| tanınan (zirve sezon) | 2003-04 | Baron Davis | PG | Ecosystem | 7.5 | Ecosystem | Ecosystem |  |
| tanınan (zirve sezon) | 2004-05 | Amar'e Stoudemire | C | Force | 1.6 | Scoring Force | Scoring Force |  |
| tanınan (zirve sezon) | 2005-06 | Allen Iverson | PG | Ecosystem | 7.4 | Ecosystem | Ecosystem |  |
| tanınan (zirve sezon) | 2005-06 | Ben Wallace | C | Anchor | 1.9 | Anchor | Anchor |  |
| tanınan (zirve sezon) | 2005-06 | Bruce Bowen | SF | Spacer | 1.5 | Spacer | Spacer |  |
| tanınan (zirve sezon) | 2005-06 | Jermaine O'Neal | PF | Force | 2.6 | Force | Force |  |
| tanınan (zirve sezon) | 2005-06 | Paul Pierce | SF | Engine | 4.7 | Engine | Engine |  |
| tanınan (zirve sezon) | 2005-06 | Elton Brand | PF | Force | 2.6 | Scoring Force | Scoring Force |  |
| tanınan (zirve sezon) | 2005-06 | Pau Gasol | PF | Force | 4.6 | Playmaking Force | Playmaking Force |  |
| tanınan (zirve sezon) | 2006-07 | Steve Nash | PG | Ecosystem | 11.6 | Ecosystem | Ecosystem |  |
| tanınan (zirve sezon) | 2006-07 | Dirk Nowitzki | PF | Engine | 3.4 | Stretch Engine | Stretch Engine | Scoring |
| tanınan (zirve sezon) | 2006-07 | Richard Hamilton | SG | Engine | 3.8 | Engine | Engine |  |
| tanınan (zirve sezon) | 2006-07 | Gilbert Arenas | PG | Ecosystem | 6.0 | Ecosystem | Ecosystem |  |
| tanınan (zirve sezon) | 2006-07 | Yao Ming | C | Anchor | 2.0 | Scoring Anchor | Scoring Anchor |  |
| tanınan (zirve sezon) | 2007-08 | Chauncey Billups | PG | Ecosystem | 6.8 | Ecosystem | Ecosystem |  |
| tanınan (zirve sezon) | 2007-08 | Manu Ginobili |  | Engine | 4.5 | Engine | Engine |  |
| tanınan (zirve sezon) | 2007-08 | Andre Iguodala | SF | Force | 4.8 | Playmaking Force | Playmaking Force |  |
| tanınan (zirve sezon) | 2008-09 | Dwyane Wade | SG | Ecosystem | 7.5 | Ecosystem | Ecosystem |  |
| tanınan (zirve sezon) | 2008-09 | LeBron James | SF | Ecosystem | 7.2 | Ecosystem | Ecosystem |  |
| tanınan (zirve sezon) | 2008-09 | Chris Paul | PG | Ecosystem | 11.0 | Ecosystem | Ecosystem |  |
| tanınan (zirve sezon) | 2008-09 | Deron Williams | PG | Ecosystem | 10.7 | Ecosystem | Ecosystem |  |
| tanınan (zirve sezon) | 2008-09 | Brandon Roy | SG | Ecosystem | 5.1 | Ecosystem | Ecosystem |  |
| tanınan (zirve sezon) | 2009-10 | Rajon Rondo | PG | Creator | 9.8 | Creator | Creator |  |
| tanınan (zirve sezon) | 2010-11 | Dwight Howard | C | Force | 1.4 | Scoring Force | Scoring Force |  |
| tanınan (zirve sezon) | 2010-11 | Derrick Rose | PG | Ecosystem | 7.7 | Ecosystem | Ecosystem |  |
| tanınan (zirve sezon) | 2011-12 | Carmelo Anthony | SF | Engine | 3.6 | Engine | Engine |  |
| tanınan (zirve sezon) | 2011-12 | Kevin Love | PF | Force | 2.0 | Stretch Force | Stretch Force | Scoring |
| tanınan (zirve sezon) | 2012-13 | Tony Parker | PG | Ecosystem | 7.6 | Ecosystem | Ecosystem |  |
| tanınan (zirve sezon) | 2012-13 | Kevin Durant | SF | Force | 4.6 | Scoring Force | Scoring Force | Playmaking |
| tanınan (zirve sezon) | 2012-13 | Russell Westbrook | PG | Ecosystem | 7.4 | Ecosystem | Ecosystem |  |
| sıradan:Engine | 1998-99 | Terry Cummings | PF | Engine | 1.2 | Engine | Engine |  |
| sıradan:Engine | 2010-11 | Jordan Crawford | SG | Engine | 2.8 | Engine | Engine |  |
| sıradan:Engine | 1996-97 | Darrell Armstrong | PG | Engine | 2.6 | Engine | Engine |  |
| sıradan:Ecosystem | 2007-08 | T.J. Ford | PG | Ecosystem | 6.1 | Ecosystem | Ecosystem |  |
| sıradan:Hub | 2005-06 | Jose Calderon |  | Hub | 4.5 | Hub | Hub |  |
| sıradan:Hub | 2001-02 | John Crotty | PG | Hub | 3.4 | Hub | Hub |  |
| sıradan:Hub | 1997-98 | Eric Snow | PG | Hub | 2.8 | Hub | Hub |  |
| sıradan:Connector | 2010-11 | Josh McRoberts | PF | Connector | 2.1 | Connector | Connector |  |
| sıradan:Connector | 2000-01 | Grant Long | PF | Connector | 1.3 | Connector | Connector |  |
| sıradan:Connector | 2001-02 | Christian Laettner | PF | Connector | 2.6 | Connector | Connector |  |
| sıradan:Creator | 1996-97 | Lawrence Moten | SG | Creator | 1.9 | Creator | Creator |  |
| sıradan:Creator | 2004-05 | Sebastian Telfair | PG | Creator | 3.3 | Creator | Creator |  |
| sıradan:Creator | 2009-10 | Eric Maynor | PG | Creator | 3.3 | Creator | Creator |  |
| sıradan:Anchor | 2012-13 | Jared Sullinger | PF | Anchor | 0.8 | Anchor | Anchor |  |
| sıradan:Anchor | 2011-12 | Omer Asik |  | Anchor | 0.5 | Anchor | Anchor |  |
| sıradan:Anchor | 2001-02 | Tom Gugliotta | PF | Anchor | 1.8 | Anchor | Anchor |  |
| sıradan:Spacer | 2001-02 | Vladimir Radmanovic |  | Spacer | 1.3 | Spacer | Spacer |  |
| sıradan:Spacer | 1996-97 | Keith Askins | SF | Spacer | 1.0 | Spacer | Spacer |  |
| sıradan:Spacer | 2005-06 | Sasha Vujacic |  | Spacer | 1.7 | Spacer | Spacer |  |
| sıradan:Finisher | 2010-11 | Dante Cunningham | PF | Finisher | 0.6 | Finisher | Finisher |  |
| sıradan:Finisher | 2006-07 | Mickael Gelabale |  | Finisher | 0.8 | Finisher | Finisher |  |
| sıradan:Finisher | 2010-11 | Nick Collison | C | Finisher | 1.0 | Finisher | Finisher |  |
| sıradan:Force | 1999-00 | Tony Farmer | PF | Force | 1.0 | Force | Force |  |
| sıradan:Force | 1997-98 | Reggie Slater | PF | Force | 0.9 | Force | Force |  |
| sıradan:Force | 2010-11 | Tyler Hansbrough | PF | Force | 0.6 | Force | Force |  |
| sıradan:Stopper | 1997-98 | Malik Sealy | SF | Stopper | 1.3 | Stopper | Stopper |  |
| sıradan:Stopper | 1999-00 | Ron Harper | PG | Stopper | 3.4 | Playmaking Stopper | Playmaking Stopper |  |
| sıradan:Stopper | 2012-13 | DeMarre Carroll | SF | Stopper | 0.9 | Stopper | Stopper |  |
| sıradan:Rim Runner | 2002-03 | Zach Randolph | PF | Rim Runner | 0.5 | Rim Runner | Rim Runner |  |
| sıradan:Rim Runner | 1997-98 | Stanley Roberts | C | Rim Runner | 0.4 | Rim Runner | Rim Runner |  |
| sıradan:Rim Runner | 2011-12 | Derrick Brown | SF | Rim Runner | 1.0 | Rim Runner | Rim Runner |  |

## v3.7 Garip / eksik görünen etiketler (dürüst liste)

| sezon | oyuncu | isim | v3 +öneri | neden garip / eksik |
|---|---|---|---|---|
| 1984-85 | Lewis Lloyd | Finisher | Playmaking Finisher | AST yalnız 3.4: Playmaking eski dönemde AST + türetilmiş AST_PCT'ye dayanıyor (PASSES_MADE/POTENTIAL_AST yok); lig üst %24 ama 'oyun kuran' demek abartı |
| 1999-00 | Ron Harper | Stopper | Playmaking Stopper | AST yalnız 3.4: Playmaking eski dönemde AST + türetilmiş AST_PCT'ye dayanıyor (PASSES_MADE/POTENTIAL_AST yok); lig üst %24 ama 'oyun kuran' demek abartı |
| 2000-01 | Vince Carter | Force | Playmaking Force | AST yalnız 3.9: Playmaking eski dönemde AST + türetilmiş AST_PCT'ye dayanıyor (PASSES_MADE/POTENTIAL_AST yok); lig üst %24 ama 'oyun kuran' demek abartı |
| 1995-96 | Karl Malone | Force | Playmaking Force | AST yalnız 4.2: Playmaking eski dönemde AST + türetilmiş AST_PCT'ye dayanıyor (PASSES_MADE/POTENTIAL_AST yok); lig üst %24 ama 'oyun kuran' demek abartı |
| 1989-90 | John Stockton | Ecosystem | Ecosystem | AST 14.5 ile bilinen dağıtıcı ama sıfatsız: Ecosystem×Playmaking yasak (isim zaten dağıtımı söylüyor) |
| 1984-85 | Isiah Thomas | Hub | Hub | AST 13.9 ile bilinen dağıtıcı ama sıfatsız: Hub×Playmaking yasak (isim zaten dağıtımı söylüyor) |
| 2006-07 | Steve Nash | Ecosystem | Ecosystem | AST 11.6 ile bilinen dağıtıcı ama sıfatsız: Ecosystem×Playmaking yasak (isim zaten dağıtımı söylüyor) |
| 1989-90 | Magic Johnson | Ecosystem | Ecosystem | AST 11.5 ile bilinen dağıtıcı ama sıfatsız: Ecosystem×Playmaking yasak (isim zaten dağıtımı söylüyor) |
| 2008-09 | Chris Paul | Ecosystem | Ecosystem | AST 11.0 ile bilinen dağıtıcı ama sıfatsız: Ecosystem×Playmaking yasak (isim zaten dağıtımı söylüyor) |
| 1989-90 | Muggsy Bogues | Creator | Creator | AST 10.7 ile bilinen dağıtıcı ama sıfatsız: Creator×Playmaking yasak (isim zaten dağıtımı söylüyor) |
| 2008-09 | Deron Williams | Ecosystem | Ecosystem | AST 10.7 ile bilinen dağıtıcı ama sıfatsız: Ecosystem×Playmaking yasak (isim zaten dağıtımı söylüyor) |
| 1996-97 | John Stockton | Connector | Connector | AST 10.5 ile bilinen dağıtıcı ama sıfatsız: Connector×Playmaking yasak (isim zaten dağıtımı söylüyor) |
| 2005-06 | Allen Iverson | Ecosystem | Ecosystem | bilinen skorer/şutçu ama sıfatsız: kabul edilen özellikler (Scoring/Stretch/Playmaking) eşiği geçmedi ya da isim/yasakla elendi |
| 2002-03 | Kobe Bryant | Ecosystem | Ecosystem | bilinen skorer/şutçu ama sıfatsız: kabul edilen özellikler (Scoring/Stretch/Playmaking) eşiği geçmedi ya da isim/yasakla elendi |
| 2000-01 | Rasheed Wallace | Force | Stretch Force | Stretch: üçlük hacmi/oranı + REB/BLK karışımı; dönem normlarında (üçlük az) 'stretch' etiketi abartı olabilir |
| 2006-07 | Dirk Nowitzki | Engine | Stretch Engine | Stretch: üçlük hacmi/oranı + REB/BLK karışımı; dönem normlarında (üçlük az) 'stretch' etiketi abartı olabilir |
| 2011-12 | Kevin Love | Force | Stretch Force | Stretch: üçlük hacmi/oranı + REB/BLK karışımı; dönem normlarında (üçlük az) 'stretch' etiketi abartı olabilir |

17 etiket işaretli.

**Playmaking × Anchor/Force kontrolü** (AST_PCT türetilince Hakeem/Rodman/Duncan düzeldi mi?):

| sezon | oyuncu | isim | AST | v3.1 +öneri |
|---|---|---|---|---|
| 1993-94 | David Robinson | Anchor | 4.8 | Scoring Anchor |
| 1997-98 | David Robinson | Anchor | 2.7 | Scoring Anchor |
| 1988-89 | Dennis Rodman | Finisher | 1.2 | Finisher |
| 1996-97 | Dennis Rodman | Anchor | 3.1 | Anchor |
| 1992-93 | Hakeem Olajuwon | Anchor | 3.5 | Scoring Anchor |
| 1996-97 | Hakeem Olajuwon | Force | 3.0 | Scoring Force |
| 2003-04 | Tim Duncan | Anchor | 3.1 | Scoring Anchor |

AST_PCT türetilince Hakeem/Rodman/Duncan/Robinson'ın Playmaking sıfatı **düştü** (Scoring ya da sıfatsız). Ama havuzda 'Playmaking Anchor/Force' hâlâ 135 etiket (Anchor 17, Force 118); bunların 71 tanesinde AST < 4.0 (Anchor'da 14, Force'ta 57). Kontrol edilen üç isim düzeldi ama sorun tümüyle gitmedi → **Anchor×Playmaking öneri yasak listesine yazıldı** (`EXTRA_BAN`, `plus` sürümüne dahil; onaylı `base` sürümüne değil). **Asıl yoğunluk Force'ta** (düşük-AST etiketlerin çoğu orada): Force×Playmaking'i de yasaklamak 'dağıtan forvet'leri (Malone, Garnett, Gasol, Durant) silerdi; bu yüzden ayrı karar olarak Gökdeniz'e bırakıldı, bu raporda yasaklanmadı.

## v3.8 Tek net öneri: eski sezonlar için

1. **Sıfat alabilecek özellikler: Scoring, Stretch, Playmaking** (kesinlik ≥ 0.80, veri kapsamı tam). **Sade kalmalı:** Heliocentric, Pressure, Shotmaker, 3-and-D (ham+türetilmiş metriklerle güvenilmez) ve veri hiç olmayanlar Three-Level, Speed, Gravity, Slashing, Pick-and-Roll (2013 öncesi sütun yok); All-Around v2 kararıyla yok.
2. En zayıf halka: Stretch (genel 0.83, en kötü sezon 0.73), Playmaking (genel 0.91, en kötü sezon 0.84), Scoring (genel 0.97, en kötü sezon 0.88). Hepsi eski dönemde türetilmiş/ham sıralamaya dayanır; bu rapor eşik uydurmuyor. Stretch canlı PF/C maskesiyle birlikte kullanılmalı.
3. Eski sezonların kartı: sıfatsız oran 1983-95 %88, 1996-2012 %90 (2013+ ≈ %58). Kullanıcıya '2013-14 öncesi sıfat verisi sınırlı, yalnız kabul edilen özellikler' açıkça söylenmeli. Canlıdaki sabit-.70 tarihsel yol bu iş için **kullanılmamalı**. **1996-97+ için** NBA.com'un kendi tabloları (Base/Advanced/Misc/Scoring/Usage) gerçek USG/AST_PCT/TS/PCT_PTS_* verir: bu rapordaki türetme yaklaşık bir alt sınırdır; sunucu işi (raw_history'nin 1996-97'ye genişletilmesi) bunu ölçecek. Hiçbir şey canlıya bağlanmaz; onay beklenir.
