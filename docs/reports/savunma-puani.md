# Savunma puanı (hazırlık, canlıya BAĞLI DEĞİL)

Bu bir ayrı puandır. Genel puan (overall), genel puan yüzdesi, seviye, ana arketip ve sıralamalar değişmez; bir testle kilitli.

## Kısa sonuç

- **Puan:** sezon içi 0-100 sıra puanı. Sinyal = arketip savunma sinyali (A) ile DBPM'in (B) yarı yarıya karışımı (AB). RAPM puanın girdisi değildir, yalnız ölçüt olarak kullanılır.
- **Ne kadar açıklıyor:** puanın kendisi bir sonraki sezonun savunma RAPM'inin (D-RAPM) farkının yaklaşık **%32**'ini açıklıyor (sezon dışı test, 2019-20…2025-26, 1452 oyuncu-sezon). Genel puan aynı ölçüte yalnız %4.
- **A'nın katkısı:** DBPM tek başına %26; A eklenince +5.0 puan (%95 aralık 3.7 … 6.3). Yani A **gerçekten ekliyor**. Ama DBPM'in A'nın üstüne katkısı sıfırdan ayırt edilemiyor (AB − A = -1.2, aralık -2.6 … 0.3). Öneri: AB'yi tut (şeffaf bir kutu skoru sinyali kalır, genel isabet en iyi, toplam RAPM'de de en yüksek); A tek başına da olur ama istatistiksel fark yok.
- **Pozisyon:** kartta **tüm oyunculara göre** puanı göster, pozisyon içi puanı ikinci satır olarak ver (aşağıda gerekçe).
- **Az dakika:** evidence 'low' olanlarda puan yok (not: `low_minutes`); 'med' puanla gelir ('med' güven); 'high' tam güven.
- **Gerçek DBPM yoksa (proxy):** puan üretilmez, `defense_note = proxy_dbpm`. Önemli bulgu: proxy ile ölçülen isabet DÜŞMÜYOR, tersine yükseliyor (aşağıda). Bu yüzden kararı sana bırakıyorum; kapalı ve bir bayrakla açılabilir.

## 1. Puanın kendisi sonraki sezon D-RAPM'ini ne kadar açıklıyor

Ölçüt: puan (0-100) → doğrusal kalibrasyon yalnız önceki sezonlarla → sonraki sezon D-RAPM. Test sezonu için A modeli de yalnız önceki hedeflerle öğrenilir (A'nın eğitim sinyali sezon-bırak). Her test sezonu ayrı ayrı sınandı, havuz sonucu aşağıda.

| Puan | D-RAPM açıklanan (r²) | Sıra korelasyonu | Toplam RAPM r² |
|---|--:|--:|--:|
| DBPM tek başına (taban) | 0.265 | 0.528 | 0.095 |
| A: arketip savunma sinyali | 0.327 | 0.586 | 0.098 |
| AB: ikisinin karışımı (önerilen) | 0.315 | 0.577 | 0.103 |
| Genel puan (şimdiki overall) | 0.040 | 0.189 | 0.258 |
| Geçen sezonun D-RAPM'i (yalnız bakmak için, sızıntılı) | 0.470 | 0.722 | 0.184 |

Fark ve %95 güven aralığı (oyuncu-sezon çiftlerinde bootstrap, D-RAPM r²): AB − DBPM = +0.050 [+0.037, +0.063]; A − DBPM = +0.062 [+0.035, +0.090]; AB − A = -0.012 [-0.026, +0.003].

Sezon sezon (AB / A / DBPM, r²): 2019-20 0.39/0.38/0.37 (n=195); 2020-21 0.29/0.30/0.24 (n=194); 2021-22 0.29/0.31/0.23 (n=210); 2022-23 0.19/0.25/0.10 (n=218); 2023-24 0.37/0.38/0.31 (n=214); 2024-25 0.37/0.37/0.33 (n=212); 2025-26 0.31/0.31/0.26 (n=209).

Uyarı: 'geçen sezonun D-RAPM'i' satırı sızıntılıdır (yayımlanan RAPM geçen sezonu başlangıç olarak kullanıp ona doğru küçülüyor), yalnız tavanı görmek için eklidir. RAPM'i olmayan oyuncuda kullanılamaz.

## 2. Pozisyon yanlılığı: tüm oyunculara göre mi, pozisyon içi mi?

Gerçek D-RAPM pozisyona göre farklı: ortalama C +0.84, PF +0.47, PG +0.20, SF +0.20, SG -0.03. Yani pivotlar gerçekten daha iyi savunma yapıyor görünüyor. Pozisyon içi puan bu farkı siler (herkesin ortalaması ~53 olur); tüm-oyuncu puanı korur.

| Pozisyon | n | Gerçek D-RAPM ort. | Ort. puan (tümü) | Ort. puan (poz. içi) | Hata ort. (tümü) | Hata ort. (poz. içi) | Poz. içi sıra korelasyonu |
|---|--:|--:|--:|--:|--:|--:|--:|
| C | 262 | +0.84 | 74 | 57 | -0.14 | +0.40 | 0.49 |
| PF | 277 | +0.47 | 56 | 53 | -0.00 | +0.13 | 0.61 |
| PG | 275 | +0.20 | 48 | 54 | -0.04 | -0.17 | 0.46 |
| SF | 278 | +0.20 | 50 | 54 | -0.09 | -0.16 | 0.59 |
| SG | 360 | -0.03 | 39 | 53 | -0.01 | -0.38 | 0.54 |

Genel isabet: tüm-oyuncu puanı D-RAPM'in %32'ini, pozisyon içi puan %26'ini açıklıyor (sıra korelasyonu 0.58 / 0.53). Pozisyon içi puan her pozisyonda ±0.2-0.4'e varan sistematik hata bırakıyor (guardları fazla, pivotları az puanlıyor); tüm-oyuncu puanında hata ±0.15 içinde.

**Tek öneri:** kartta ana puan olarak `defense_score` (tüm oyunculara göre). `defense_score_pos` yalnız 'pozisyonunda kaçıncı' ikinci bilgisi olarak. Not: tüm-oyuncu puanında pivotlar öne çıkar (ilk 30'un yarısına yakını); bu bir hata değil, ölçülen gerçek (ama arayüzde bir not iyi olur). Pozisyon sağlam sezon olan 2025-26 B-Ref pozisyonudur; test havuzundaki eski sezonlarda da B-Ref pozisyonu var.

## 3. Az dakika oynayanlar

Sonraki sezon D-RAPM'i yalnız çok oynayanlar için var; bu yüzden düşük dakikalı oyuncuların isabeti ölçülemiyor (350 dakika altı ve 350-700 aralığında test örneği 15'in altında kaldı). Ölçülebilen aralıklar:

| Toplam dakika (özellik sezonu) | n | Sıra korelasyonu AB | DBPM | r² AB |
|---|--:|--:|--:|--:|
| 700-1400 | 389 | 0.60 | 0.56 | 0.34 |
| 1400-+ | 1063 | 0.57 | 0.52 | 0.31 |

Karar: mevcut evidence alanıyla birebir uyumlu. `evidence = low` (toplam dakika 700×sezon oranı altı) → puan yok, `defense_note = low_minutes`. `med` (700-1400) → puan var, `defense_confidence = med` (isabet yüksek dakikalıdan düşük değil, örnek az). `high` → `high`. Puan ve persantil yalnız uygun oyuncular arasında hesaplanır; 2025-26'da 582 oyuncunun 343'ine puan verilir, geri kalan 239'i low_minutes.

## 4. Gerçek DBPM yoksa (proxy)

2026-27'nin şu anki hâlinde DBPM proxy (iki ondalık). Puan sessizce üretilmez: puan yok + `defense_note = proxy_dbpm`. Proxy tespiti: DBPM değerlerinin %90'ı tek ondalıksa gerçek B-Ref (proxy iki ondalık yazılıyor). Aynı eğitim ve test düzeni, yalnız DBPM yerine proxy DBPM konarak yeniden ölçüldü (proxy her sezon için kendi dağılımından hesaplandı, `compute_bpm`):

| Sinyal | Gerçek DBPM ile r² | Proxy DBPM ile r² | Sıra korelasyonu (gerçek → proxy) |
|---|--:|--:|--:|
| DBPM tek başına | 0.265 | 0.354 | 0.53 → 0.61 |
| AB karışımı | 0.315 | 0.366 | 0.58 → 0.62 |

Beklenenin tersi: proxy isabeti düşürmüyor, artırıyor. Neden (olası): proxy DBPM'in içinde takımın sahadayken savunma rating'i (DEF_RATING) var; gerçek B-Ref DBPM ise yalnız kutu skoru tabanlı. DEF_RATING takım bağlamı taşıdığı için sonraki sezon D-RAPM ile de ilişkili. Bu proxy'yi yine de güvenilir yapmaz: proxy 'DBPM' değil başka bir şey ölçüyor ve 2026-27'de dağılımı henüz oturmadı (erken sezon, az maç). Önerim: proxy'de puanı KAPALI tut; açmak istersen `DEFENSE_SCORE_ALLOW_PROXY=1` ile puan gelir ama `defense_confidence = low` ve `defense_note = proxy_dbpm` kalır.

## 5. Koefisyan dosyası, sürüm ve geçerlilik

- Dosya: `data/defense_score_v1.json` (sürüm 1). İçinde 25 özellik adı, ortalama/sapma, ridge katsayıları, alpha, eğitim sezonları, satır sayısı, üretim komutu, karışım ağırlıkları ve kurallar.
- Eğitim: özellik sezonları 2013-14, …, 2024-25; hedef sezonlar 2014-15 … 2025-26; 2838 oyuncu-sezon çifti; alpha 10.
- Üretim komutu: `python -m src.defense_score --train` (tam rapor: `python -m src.defense_score_report`).
- RAPM özellik olarak kullanılmaz (testle kilitli: özellik adlarında rapm yok).
- Geçerlilik: yalnız NBA, `player_scores` olan sezonlar (2013-14 → güncel), DBPM'i gerçek B-Ref olan sezonlar. Diğer ligler (G-League/NCAA/EuroLeague) için kapalı.
- Yeniden eğitim: yeni sezon RAPM'i gelince komut tekrar koşulur, sürüm numarası artırılır.

## 6. API alanları (bayrakla KAPALI)

Bayrak: ortam değişkeni `DEFENSE_SCORE_ENABLED=1`. Kapalıyken yanıtlarda bu alanlar HİÇ yok (testle kilitli). Açıkken `/api/players`, `/api/players/{ad}/scores`, `/api/historical/{sezon}` ve `/api/historical/{sezon}/player/{ad}/scores` bu alanları taşır:

| Alan | Tür | Anlamı |
|---|---|---|
| `defense_score` | tamsayı 0-100 veya null | Tüm uygun oyunculara göre sezon içi sıra puanı. Ana puan. |
| `defense_score_pos` | tamsayı 0-100 veya null | Aynı pozisyondakilere göre. İkinci bilgi. |
| `defense_confidence` | `high` / `med` / `low` / null | high/med = evidence; low = yalnız proxy açıkken. |
| `defense_note` | metin veya null | Puan yoksa nedeni: `low_minutes`, `proxy_dbpm`, `no_dbpm`, `no_model`. Proxy açıkken puanla birlikte `proxy_dbpm`. |

Kart metni önerisi (İngilizce): low_minutes → "Not enough minutes"; proxy_dbpm → "Waiting for real DBPM".

## 7. 2025-26 sonuçları (343 oyuncu puanlı, 582 oyuncu)

### İlk 30

| # | Oyuncu | Takım | Poz. | Puan | Poz. içi | DBPM | D-RAPM sırası (aynı sezon) |
|--:|---|---|---|--:|--:|--:|--:|
| 1 | Victor Wembanyama | SAS | C | 100 | 100 | 4.2 | 1 |
| 2 | Isaiah Hartenstein | OKC | C | 100 | 98 | 3.2 | 57 |
| 3 | Ausar Thompson | DET | SF | 99 | 100 | 3.6 | 6 |
| 4 | Paul Reed | DET | C | 99 | 97 | 2.9 | — |
| 5 | Cason Wallace | OKC | SG | 99 | 100 | 3.3 | 12 |
| 6 | Alex Caruso | OKC | SG | 99 | 99 | 3.3 | 3 |
| 7 | Nikola Jokić | DEN | C | 98 | 95 | 4.1 | 189 |
| 8 | Dru Smith | MIA | SG | 98 | 98 | 3.6 | 47 |
| 9 | Oso Ighodaro | PHX | PF | 98 | 100 | 2.3 | 60 |
| 10 | Neemias Queta | BOS | C | 97 | 94 | 2.0 | 15 |
| 11 | Scottie Barnes | TOR | PF | 97 | 98 | 2.3 | 25 |
| 12 | Robert Williams III | POR | C | 97 | 92 | 2.4 | 8 |
| 13 | Mitchell Robinson | NYK | C | 97 | 91 | 1.5 | 59 |
| 14 | Jaylin Williams | OKC | PF | 96 | 97 | 2.8 | 52 |
| 15 | Javonte Green | DET | SG | 96 | 97 | 2.4 | 17 |
| 16 | Collin Murray-Boyles | TOR | PF | 96 | 95 | 1.5 | 76 |
| 17 | Shai Gilgeous-Alexander | OKC | PG | 95 | 100 | 3.0 | 19 |
| 18 | Lonzo Ball | CLE | PG | 95 | 98 | 1.8 | — |
| 19 | Jaren Jackson Jr. | UTA | C | 95 | 89 | 2.2 | 7 |
| 20 | Goga Bitadze | ORL | C | 94 | 88 | 2.0 | — |
| 21 | OG Anunoby | NYK | PF | 94 | 94 | 1.1 | 9 |
| 22 | Luke Kornet | SAS | C | 94 | 86 | 2.1 | 58 |
| 23 | Rudy Gobert | MIN | C | 94 | 84 | 0.9 | 2 |
| 24 | Jakob Poeltl | TOR | C | 93 | 83 | 1.4 | 121 |
| 25 | Kyle Anderson | MIN | SF | 93 | 98 | 2.8 | — |
| 26 | Mouhamed Gueye | ATL | PF | 93 | 92 | 1.3 | 109 |
| 27 | Chet Holmgren | OKC | PF | 92 | 91 | 1.9 | 5 |
| 28 | Isaiah Jackson | LAC | C | 92 | 81 | 1.8 | — |
| 29 | Dyson Daniels | ATL | SG | 92 | 96 | 1.8 | 29 |
| 30 | Jusuf Nurkić | UTA | C | 92 | 80 | 1.6 | 63 |

İlk 30'un pozisyon dağılımı: C 14, PF 7, SG 5, SF 2, PG 2. Ortalama puan pozisyona göre: C 67, PF 53, PG 45, SF 47, SG 42.

### Son 15

| # | Oyuncu | Takım | Poz. | Puan | Poz. içi | DBPM | D-RAPM sırası (aynı sezon) |
|--:|---|---|---|--:|--:|--:|--:|
| 329 | Jordan Poole | NOP | PG | 4 | 7 | -2.6 | — |
| 330 | Gary Trent Jr. | MIL | SG | 4 | 8 | -2.2 | 272 |
| 331 | Will Riley | WAS | SF | 4 | 5 | -2.6 | 259 |
| 332 | Malik Monk | SAC | SG | 3 | 7 | -2.1 | 207 |
| 333 | Zach LaVine | SAC | SG | 3 | 5 | -2.2 | 217 |
| 334 | Jalen Wilson | BKN | PF | 3 | 2 | -2.1 | — |
| 335 | Walter Clayton Jr. | MEM | PG | 3 | 5 | -3.1 | 264 |
| 336 | Brice Sensabaugh | UTA | SF | 2 | 3 | -3.0 | 262 |
| 337 | Tre Johnson | WAS | SG | 2 | 4 | -2.9 | 143 |
| 338 | Bub Carrington | WAS | PG | 2 | 3 | -2.5 | 261 |
| 339 | Anfernee Simons | CHI | SG | 1 | 3 | -3.7 | 254 |
| 340 | Sharife Cooper | WAS | PG | 1 | 2 | -2.9 | — |
| 341 | De'Andre Hunter | SAC | SF | 1 | 2 | -5.5 | 242 |
| 342 | Cam Thomas | MIL | SG | 1 | 2 | -3.4 | — |
| 343 | Jaden Hardy | WAS | SG | 0 | 1 | -4.5 | — |

### Pozisyon başına ilk 5 (tüm oyunculara göre sıra)

**C**

| # | Oyuncu | Takım | Poz. | Puan | Poz. içi | DBPM | D-RAPM sırası (aynı sezon) |
|--:|---|---|---|--:|--:|--:|--:|
| 1 | Victor Wembanyama | SAS | C | 100 | 100 | 4.2 | 1 |
| 2 | Isaiah Hartenstein | OKC | C | 100 | 98 | 3.2 | 57 |
| 4 | Paul Reed | DET | C | 99 | 97 | 2.9 | — |
| 7 | Nikola Jokić | DEN | C | 98 | 95 | 4.1 | 189 |
| 10 | Neemias Queta | BOS | C | 97 | 94 | 2.0 | 15 |

**PF**

| # | Oyuncu | Takım | Poz. | Puan | Poz. içi | DBPM | D-RAPM sırası (aynı sezon) |
|--:|---|---|---|--:|--:|--:|--:|
| 9 | Oso Ighodaro | PHX | PF | 98 | 100 | 2.3 | 60 |
| 11 | Scottie Barnes | TOR | PF | 97 | 98 | 2.3 | 25 |
| 14 | Jaylin Williams | OKC | PF | 96 | 97 | 2.8 | 52 |
| 16 | Collin Murray-Boyles | TOR | PF | 96 | 95 | 1.5 | 76 |
| 21 | OG Anunoby | NYK | PF | 94 | 94 | 1.1 | 9 |

**PG**

| # | Oyuncu | Takım | Poz. | Puan | Poz. içi | DBPM | D-RAPM sırası (aynı sezon) |
|--:|---|---|---|--:|--:|--:|--:|
| 17 | Shai Gilgeous-Alexander | OKC | PG | 95 | 100 | 3.0 | 19 |
| 18 | Lonzo Ball | CLE | PG | 95 | 98 | 1.8 | — |
| 33 | Jalen Suggs | ORL | PG | 91 | 97 | 1.8 | 11 |
| 40 | Craig Porter Jr. | CLE | PG | 89 | 95 | 1.9 | 236 |
| 48 | Cade Cunningham | DET | PG | 86 | 93 | 1.5 | 82 |

**SF**

| # | Oyuncu | Takım | Poz. | Puan | Poz. içi | DBPM | D-RAPM sırası (aynı sezon) |
|--:|---|---|---|--:|--:|--:|--:|
| 3 | Ausar Thompson | DET | SF | 99 | 100 | 3.6 | 6 |
| 25 | Kyle Anderson | MIN | SF | 93 | 98 | 2.8 | — |
| 31 | Josh Hart | NYK | SF | 91 | 97 | 2.0 | 106 |
| 38 | Ronald Holland II | DET | SF | 89 | 95 | 1.4 | 35 |
| 52 | Ryan Dunn | PHX | SF | 85 | 94 | 1.2 | 32 |

**SG**

| # | Oyuncu | Takım | Poz. | Puan | Poz. içi | DBPM | D-RAPM sırası (aynı sezon) |
|--:|---|---|---|--:|--:|--:|--:|
| 5 | Cason Wallace | OKC | SG | 99 | 100 | 3.3 | 12 |
| 6 | Alex Caruso | OKC | SG | 99 | 99 | 3.3 | 3 |
| 8 | Dru Smith | MIA | SG | 98 | 98 | 3.6 | 47 |
| 15 | Javonte Green | DET | SG | 96 | 97 | 2.4 | 17 |
| 29 | Dyson Daniels | ATL | SG | 92 | 96 | 1.8 | 29 |

### Göze ters gelenler ve nedenleri

- **De'Andre Hunter** (SF): puan 1, DBPM -5.5, dakika 1174. Aynı sezon D-RAPM sırası 242/273. Arketip sinyalini yukarı çeken: Hub, Connector; aşağı çeken: Stopper, Anchor. Olası neden: iki sinyal ve D-RAPM aynı yönde; puan tutarlı (DBPM -5.5 çok uç, puanı tek başına en aşağı çekiyor).
- **Nikola Jokić** (C): puan 98, DBPM +4.1, dakika 2262. Aynı sezon D-RAPM sırası 189/273. Arketip sinyalini yukarı çeken: Anchor, Stopper; aşağı çeken: Hub, Connector. Olası neden: DBPM kutu skorundan (ribaund, top çalma, blok) hesaplanır; yüksek DBPM takımın savunmasına gerçek etkiyi her zaman göstermez, bu yüzden puan D-RAPM'den çok iyi görünüyor.
- **Steven Adams** (C): puan 71, DBPM -0.3, dakika 730. Bu sezon D-RAPM'i yok (ölçüt için yeterli savunma sayısı yok). Arketip sinyalini yukarı çeken: Anchor, 3-and-D; aşağı çeken: Spacer, Ecosystem. Olası neden: arketip sinyali DBPM'den belirgin yüksek; puan ikisinin ortalaması.
- **Tari Eason** (PF): puan 83, DBPM +0.2, dakika 1548. Aynı sezon D-RAPM sırası 72/273. Arketip sinyalini yukarı çeken: Stopper, Anchor; aşağı çeken: Spacer, 3-and-D. Olası neden: iki sinyal ve D-RAPM aynı yönde; puan tutarlı.
- **Craig Porter Jr.** (PG): puan 89, DBPM +1.9, dakika 1146. Aynı sezon D-RAPM sırası 236/273. Arketip sinyalini yukarı çeken: Stopper, Heliocentric; aşağı çeken: Anchor, Stretch. Olası neden: iki sinyal aynı yönde ama D-RAPM'le ayrışıyor; tek sezonluk gürültü olabilir ve dakikası az (az örnek, 'med' güven).
- **Derik Queen** (C): puan 72, DBPM +0.7, dakika 2025. Aynı sezon D-RAPM sırası 257/273. Arketip sinyalini yukarı çeken: Anchor, 3-and-D; aşağı çeken: Hub, Spacer. Olası neden: iki sinyal aynı yönde ama D-RAPM'le ayrışıyor; tek sezonluk gürültü olabilir.
- **Dillon Brooks** (SF): puan 16, DBPM -1.3, dakika 1702. Aynı sezon D-RAPM sırası 49/273. Arketip sinyalini yukarı çeken: Spacer, Hub; aşağı çeken: Anchor, Heliocentric. Olası neden: DBPM düşük ama D-RAPM iyi: kutu skoruna yansımayan savunma (yer değiştirme, takım düzeni) puanda görünmüyor.

## Kısıtlar

- Ölçüt sonraki sezon D-RAPM'idir; RAPM'in kendisi gürültülü (az örnekli oyuncuda geniş hata payı) ve yayımlanan sürümü geçen sezonu başlangıç alır.
- Puan sezon içi sıradır, mutlak seviye değildir; liglerin ve sezonların puanları birbirine kıyaslanmaz.
- Test havuzu 2019-20 sonrası 7 sezon; 2019-20 ve 2020-21 kısa sezon (toplam dakika eşikleri sezon oranıyla küçülür).
- 2026-27 henüz proxy DBPM'de; sezon içinde gerçek DBPM gelince (B-Ref birleşmesi çalışınca) puan kendiliğinden açılır.

