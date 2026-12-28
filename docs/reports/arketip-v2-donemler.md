# Arketip v2: dönemlere (1983+ / 1996+ / 2013+ / 2015+) uygulama

YALNIZ RAPOR. Canlıda hiçbir şey değişmedi; arketip adları Gökdeniz'in kararı (burada E1 raporundaki önerilen adlar: Ecosystem, Anchor, Engine, Spacer, Finisher). Üretim komutu: `python -m src.archetype_v2_era` (json + md yazar).

## Kısa sonuç

- **Tek model + aktarım doğru yol.** 2025-26'da öğrenilen K=5 uzayı (343 oyuncu, ≥700 dk) sabit tutulur; eski sezonda elde olan özelliklerden tam karışım tahmin edilir. Dönem başına ayrı model kurmak (sıfırdan NMF) 17 özellikte yalnız %51 doğru; aktarım %85.
- **Baskın grup doğruluğu (ridge, 5 kat çapraz doğrulama):** 1983+ (12 özellik) %83; 1996+ (17) %85; 2013+ (35, takip) %92; 2015+ (42, hustle) %93 (tam modelle aynı sonucu 'maskeli yerleştirme' %100 verir, çünkü aynı model).
- **Baskın grup gerçek ilk iki grubun içinde:** 1996+ %98, 1983+ %97: yani yanlış çıktığında bile çoğunlukla oyuncunun ikinci grubu. Yanılma yönü hep komşu gruba.
- **Sıfatlar ayrı konu:** 13 sıfatın tamamı ancak 2015+ ile (Gravity hariç) hesaplanır; 1996+ ile yalnız 3'ü tam hesaplanır (Scoring, All-Around, Three-Level), 2013+ ile 9'u. Aşağıdaki tablo.
- **pbp'nin katkısı bu ortamda ölçülemedi** (olay verisi yalnız sunucuda): özellik kümesi ve ölçüm kodu hazır, sunucuda koşar (bölüm 4).
- **Dönem kayması:** yapay kayma kontrolü doğruluğu düşürmedi; ama bu GERÇEK eski sezon doğrulaması değil (bölüm 5). Gerçek doğrulama için ham tablolar üretilmeli (bölüm 6, 166 istek).

## 1. Yerleştirme doğruluğu (gerçek NMFMix, yayımlanan K=5 uzayı)

Gerçek = tam 42 özellikle yerleştirilen karışım (2025-26, ≥700 dk). Tahmin = yalnız dönemin özellikleriyle. 'Maskeli' = dondurulmuş uzayda eksik özellikler yok sayılarak çözülür (öğrenme yok), 'ridge' = tam karışımı özelliklerden tahmin (oyuncu başına dışarıda bırakılarak), 'sıfırdan' = o özelliklerle yeni NMF kurup gruplara eşleme.

| Dönem | Özellik | Maskeli | Ridge | Sıfırdan | Ridge: baskın ∈ gerçek ilk 2 | Ridge: ilk-2 küme aynı | Ortalama kosinüs | 200-700 dk (ridge) |
|---|--:|--:|--:|--:|--:|--:|--:|--:|
| 1983+ | 12 | %79 | %83 | %50 | %97 | %75 | 0.97 | %80 |
| 1983+ (kilo yok, 11) | 11 | %77 | %82 | — | %96 | %76 | 0.96 | — |
| 1996+ | 17 | %85 | %85 | %51 | %98 | %77 | 0.98 | %80 |
| 2013+ | 35 | %93 | %92 | %88 | %100 | %88 | 0.99 | %86 |
| 2015+ | 42 | %100 | %93 | — | %100 | %92 | 0.99 | %93 |

Havuz 343 oyuncu; 200-700 dk arası 122 oyuncu ayrı raporlanır (ridge havuzda öğrenir, onlara uygulanır).

### Grup başına (ridge; recall = o gruptaki oyuncuların kaçı doğru bulundu, precision = o grup diye bulunanların kaçı doğru)

| Grup | n (gerçek) | 1983+ recall/prec | 1996+ | 2013+ | 2015+ |
|---|--:|---|---|---|---|
| Ecosystem | 97 | %91 / %84 | %96 / %80 | %98 / %86 | %99 / %86 |
| Anchor | 69 | %84 / %84 | %88 / %87 | %93 / %94 | %93 / %97 |
| Engine | 52 | %73 / %83 | %62 / %91 | %77 / %98 | %77 / %95 |
| Spacer | 65 | %83 / %86 | %83 / %86 | %97 / %96 | %95 / %98 |
| Finisher | 60 | %80 / %80 | %85 / %86 | %92 / %96 | %95 / %95 |

En zayıf grup **Engine** (küçük grup, 1996+'da recall %62): topu-hız-çevre savunması profili tam da takip ve hustle özelliklerinde ayrışıyor (drive_pass, hız, loose_def_pm), kutu skorunda görünmüyor. Ecosystem'e kaçar. Diğer dört grup 1996+'da bile %83-96 recall.

## 2. Sıfatlar: hangileri hangi dönemde hesaplanır, tahmin ne kadar tutar

Sıfat = canlı 13 modifier. 'Hesaplanır' sütunları sıfatın ham metriklerinin (ağırlıkça) kaçının o dönemin uç noktalarında bulunduğunu gösterir (uç nokta kaynağı bilgiden, stats.nba.com'dan doğrulanmadı). Eksik metrik varsa canlı motor kalan ağırlığı yeniden dağıtır; yani sıfat çıkar ama farklı bir şey ölçer. 'r' ve 'AUC' ise bugünkü canlı sıfat puanının o dönemin tarz özelliklerinden (ridge, çapraz doğrulama) ne kadar tahmin edildiğidir.

| Sıfat | Hesaplanır 1983+ | 1996+ | 2013+ | 2015+ | Tahmin r (1996+ / 2013+ / 2015+) | AUC aktif (1996+ / 2013+) | Aktif oranı |
|---|--:|--:|--:|--:|---|---|--:|
| Heliocentric | %62 | %72 | %100 | %100 | 0.97 / 0.98 / 0.98 | 0.99 / 0.99 | %7 |
| Pressure | %58 | %80 | %100 | %100 | 0.95 / 0.96 / 0.96 | 0.98 / 0.99 | %16 |
| Shotmaker | %28 | %60 | %100 | %100 | 0.92 / 0.92 / 0.92 | 0.97 / 0.98 | %15 |
| Three-Level | %0 | %100 | %100 | %100 | 0.80 / 0.80 / 0.80 | 0.92 / 0.92 | %16 |
| Scoring | %100 | %100 | %100 | %100 | 0.90 / 0.90 / 0.90 | 0.96 / 0.96 | %5 |
| Speed | %0 | %0 | %100 | %100 | 0.49 / 0.90 / 0.89 | 0.72 / 0.94 | %11 |
| All-Around | %100 | %100 | %100 | %100 | 0.73 / 0.73 / 0.72 | 0.87 / 0.87 | %38 |
| Gravity (yalnız Gravity listesi olan sezonlar) | %0 | %0 | %0 | %0 | 0.85 / 0.88 / 0.88 | 0.93 / 0.94 | %14 |
| Stretch | %86 | %96 | %100 | %100 | 0.77 / 0.79 / 0.80 | 0.87 / 0.87 | %4 |
| Slashing | %0 | %0 | %0 | %100 | 0.61 / 0.65 / 0.65 | 0.90 / 0.91 | %8 |
| Pick-and-Roll | %0 | %0 | %0 | %100 | 0.68 / 0.70 / 0.69 | 0.95 / 0.95 | %11 |
| 3-and-D | %54 | %72 | %86 | %100 | 0.77 / 0.76 / 0.76 | 0.90 / 0.90 | %10 |
| Playmaking | %56 | %56 | %100 | %100 | 0.94 / 0.95 / 0.95 | 0.98 / 0.98 | %29 |

Okuma: Scoring, All-Around, Three-Level 1996+ ile tam; Speed yalnız takipli dönemde (1996+ ile tahmin r=0.49: anlamsız), Slashing ve Pick-and-Roll Synergy verisine (2015-16+) bağlı (1996+ ile 0.61-0.68 'tahmin' yalnız onları başka şeylerden dolaylı çıkarıyor). Gravity eski sezonlarda hiç yok (NBA.com listesi eski sezonlarda boş dönüyor, gravity_history sync-health'te ilk sezonların hepsinde JSON hatası).

## 3. 1983-96 ve 1996-2013 için ne yapılabilir

- **1996-2013:** stats.nba.com'da Base/Advanced/Usage/Misc/Scoring (5 uç nokta) + oyuncu bilgisi (boy, kilo) var; takip ve hustle yok. Özellik kümesi 17; baskın grup %85. Sıfatlar kısmen (yukarıdaki tablo).
- **1983-96:** stats.nba.com'da yok; Basketball-Reference yıllık per-game ve gelişmiş tablolarından (sezon başına 2 sayfa) 12 özelliğin 11'i çıkar (USG%, FGA/dk, 3PA/FGA, FTA/FGA, AST%, ORB%, DRB%, BLK, STL, PF, boy; boy `data/bref_player_heights.parquet`'te var). Kilo yalnız takım kadro sayfalarında; kiloyu atınca (11 özellik) baskın grup %82 (12 özellik %83). Mid/paint/fast-break/FT puan payları ve atışın asist edilmiş payı (unast) bu dönemde yok (5 özellik eksik).
- 1983-86'da üç sayı çok seyrek: p3_share neredeyse herkeste 0'a yakın, persantil sıralaması gürültü olur; o yıllarda bu özelliğin ağırlığı düşürülmeli (öneri, ölçülmedi).
- 1983-96 etiketleri 'tahmini' olarak işaretlenmeli (güven: yaklaşık %83); sıfat verilmemeli (kutu skoru ile hesaplanan sıfat yalnız Scoring ve All-Around).

## 4. pbp'den türetilen ek tarz özellikleri

**Bu ortamda ölçülemedi:** play-by-play depoları yalnız sunucuda (volume), bu ortamdan stats.nba.com'a da erişilemiyor. Hazır olan:
- `pbp_style_features` (src/archetype_v2_era.py): atış olaylarından (xLegacy/yLegacy, alt tür, 3PT) oyuncu başına 14 özellik: pota yakını / kısa orta / uzun orta / üçlük / köşe üçlüsü payları, ortalama atış mesafesi, alt tür payları (sürüş, pull-up, step-back, fadeaway/turnaround, kanca, smaç, tip/putback, genel jump shot = catch-and-shoot vekili). Bunlar takipteki cs_share, pu_share, drive_share, paint/post dokunuş özelliklerinin 1996-97+ vekilleridir.
- `pbp_gain`: aynı 5 katlı ridge ile 17 özellik vs 17+pbp ve 35 vs 35+pbp doğruluk farkını verir. Sunucuda `gravity_history` zincirinin `era_pbp` adımı (bu sürümle) 2025-26 için koşar, sonucu `season_data/archetype_v2/_era_pbp.json` ve `sync-health.gravity_history.steps.era_pbp` olarak yazar.
- Beklenti (varsayım, ölçülmedi): pbp en çok Engine/Spacer ayrımını ve Ecosystem-Finisher ayrımını güçlendirir; takip özelliği olmayan 1996-2013 için tek umut bu. Bu satırı sunucu sonucu geldikten sonra doldururum.

**Veri kapsamı uyarısı:** olay verisinde koordinat (xLegacy/yLegacy) ve alt tür (subType) alanlarının 1996-2013 sezonlarında dolu olup olmadığı doğrulanmadı; ilk koşuda dolu oranı raporlanmalı.

## 5. Dönem kayması riski

Bugünden öğrenilen ilişkiler (ör. uzun oyuncunun üç sayı atması) eski dönemde farklı olabilir. Gerçek eski ham tablo olmadan iki kontrol yapıldı:

- **K1, 'şutör uzunlar':** uzun oyuncular (boy persantili ≥0.6) içinde üç sayı payı en yüksek üçte biri (43 oyuncu: Ecosystem 5, Anchor 18, Engine 2, Spacer 9, Finisher 9) test, geri kalanlar eğitim ('dünün uzunları'). Karşılaştırma: aynı boyutta rastgele test bölmesi (20 tekrar).

| Özellik kümesi | Kaymalı test (ridge) | Rastgele test (ort ± sd) | Kaymalı test (maskeli, öğrenmesiz) |
|---|--:|--:|--:|
| 1996+ | %91 | %87 ± 4 | %81 |
| 2013+ | %93 | %91 ± 4 | %95 |

Kaymalı test, rastgele testin sınırları içinde (1996+: %91 vs %87±3.5). Yani 'şutör uzun' gibi aşırı bir kaymada bile ilişki bozulmuyor.

- **K2, üç sayı ekseninde kırılım:** havuz üç sayı payına göre ikiye bölündü.

| Özellik kümesi | Alt yarı → üst yarı | Üst yarı → alt yarı |
|---|--:|--:|
| 1996+ | %78 | %82 |
| 2013+ | %81 | %82 |

Biraz düşüyor (%78-82; bölüm 1'deki çapraz doğrulama %85 / %92) ama çökmüyor.

- **K3, gerçek eski sezonlarda makullük (doğruluk değil):** elimizde 2013-14 → 2024-25 `player_scores` var (sınırlı sütun: usg, fga/dk, 3PA/FGA, FTA/FGA, stl/dk, blk/dk, boy = 7 özellik). 2025-26'dan bu 7 özellikle karışım öğrenildi (2025-26'da baskın grup %72), 12 eski sezona uygulandı. Gerçek etiket yok; bilinen oyuncular:

| Oyuncu | Sezon | Tahmin edilen en yüksek iki grup |
|---|---|---|
| Chris Paul | 2013-14 | Ecosystem 0.51, Engine 0.23 |
| Dwight Howard | 2013-14 | Anchor 0.46, Ecosystem 0.37 |
| Marc Gasol | 2013-14 | Anchor 0.47, Ecosystem 0.24 |
| Kyle Korver | 2014-15 | Spacer 0.39, Engine 0.24 |
| Kevin Love | 2014-15 | Anchor 0.36, Spacer 0.28 |
| Stephen Curry | 2015-16 | Ecosystem 0.49, Engine 0.30 |
| Draymond Green | 2015-16 | Ecosystem 0.28, Engine 0.27 |
| Klay Thompson | 2015-16 | Ecosystem 0.32, Spacer 0.26 |
| Rudy Gobert | 2016-17 | Anchor 0.55, Finisher 0.28 |
| Brook Lopez | 2017-18 | Anchor 0.52, Spacer 0.24 |
| Anthony Davis | 2017-18 | Ecosystem 0.40, Anchor 0.32 |
| Nikola Jokić | 2018-19 | Ecosystem 0.36, Anchor 0.34 |
| James Harden | 2018-19 | Ecosystem 0.52, Engine 0.19 |
| Giannis Antetokounmpo | 2019-20 | Ecosystem 0.41, Anchor 0.36 |

Makul: Korver Spacer, Gobert Anchor+Finisher, Chris Paul Ecosystem+Engine, Brook Lopez Anchor+Spacer. Zayıf yan: Curry Ecosystem+Engine (Spacer değil), Draymond Green ve Jokić 2018-19 iki grup arasında eşit; 7 özellik bunlar için kaba.

Sezon başına baskın grup payı 12 sezonda neredeyse sabit (örn. Spacer %19-23): **persantil sezon-içi sıra verdiği için** seviye kaymasını (herkes daha çok üç sayı atıyor) siler. Bu bilinçli bir güç: 'Spacer' her dönemde o dönemin görece şutörü. Zaaf: ŞEKİL kaymaları (uzun oyuncunun şutör olması) 2013'te 'Spacer' sınıfını boş bırakır ya da farklı doldurur. Eski sezonlarda grup adı bugünkü anlamıyla değil, görece profil olarak okunmalı.

**Özet risk değerlendirmesi:** (1) seviye kayması persantille çözülmüş, (2) yapay şekil kayması doğruluğu bozmadı, (3) gerçek eski ham tabloyla doğrulama YAPILMADI. 3 numara bölüm 6'daki üretimle yapılabilir: aynı oyuncunun 2013-14'te tam özellikle bulunan grubu ile 17-özellikli tahmini karşılaştırılır (gerçek dönem kayması burada ölçülür).

## 6. Hangi ham tablolar var, nasıl üretilir (yalnız plan; çekim BAŞLATILMADI)

- **Sunucuda şu an:** repo `data/2025-26__merged_bref.parquet` ve güncel sezon (2026-27) için volume'daki `merged`/`merged_bref` (bu sürümle `merged` her zaman yazılır). E1 çok-sezon koşusu 2013-14…2024-25 için ham dosya bulamadı (yalnız `player_scores` var; onlar 42 özelliğin 7'sini taşır).
- **Üretim (`fetch_data.fetch_full_season(sezon)` ile aynı, sunucuda koşar):** sezon başına 14 istek (Base, Advanced, Usage, Misc, Scoring = 5; Hustle = 1 (2015-16+); takip: Drives, CatchShoot, PullUpShot, Passing, Possessions, SpeedDistance = 6; oyuncu bilgisi playerindex + biostats = 2). İstek arası 0.8 sn.
  - 2013-14 ve 2014-15: 13 istek (hustle yok) → 26
  - 2015-16 → 2024-25 (10 sezon): 14 istek → 140
  - **Toplam 166 istek, ~5 dakika net, gerçekçi 10-20 dakika** (429 gelirse geri çekilme).
  - 1996-97 → 2012-13 (17 sezon): yalnız 5 + 2 = 7 istek/sezon → 119 istek (takip, hustle yok; 17 özellikli küme).
  - 1983-84 → 1995-96: B-Ref, sezon başına per-game + gelişmiş = 2 sayfa × 13 sezon = 26 sayfa, 3 sn bekleme ile ~2 dakika (kilo hariç; kilo için takım kadro sayfaları ~390 sayfa).
- Sıra önerisi: önce 2013-14…2024-25 (166 istek) → gerçek dönem doğrulaması (K3'ün gerçek sürümü) ve çok sezonlu E1 koşusu; sonra 1996-2013.

## Öneri

1. Tek model + aktarım: yayımlanan K=5 uzayı sabit, eski sezonlara özellik kümesine göre yerleştir.
2. Etiket güveni dönemle ölçeklensin: 2015+ tam; 2013+ yaklaşık %93; 1996+ %85; 1983+ %83 (kartta 'tahmini' rozeti).
3. Sıfatları yalnız hesaplanabildiği dönemde göster (1996+ için Scoring, All-Around, Three-Level; 2013+ için 9; 2015+ için 12); gerisi 'veri yok'.
4. 166 istekle 2013-14…2024-25 ham tablolarını sunucuda üret; gerçek dönem doğrulaması ve pbp ölçümü o veriyle yapılır.

