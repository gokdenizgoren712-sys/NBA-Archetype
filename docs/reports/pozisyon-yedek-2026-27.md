# Yedek pozisyon kuralı: önce/sonra tablosu (2026-27) — YALNIZ RAPOR, kural canlıya BAĞLI DEĞİL

Kural (onaylanmadı): B-Ref bu sezon pozisyon vermediyse oyuncunun PLAYER_ID ile bilinen en son B-Ref pozisyonu (2025-26), o da yoksa bugünkü nba_api çıkarımı. İsim eşleştirmesi kullanılmaz.

## Özet

- Canlı 2026-27 tablosunda 500 oyuncu var; bunlardan 427'i 2025-26'da B-Ref pozisyonuna sahip, 73'i değil (yeni/çaylak).
- Canlı → yedek kural: 182 oyuncunun pozisyonu değişir. İlk 40'ta 19 oyuncu.
- Pozisyon dağılımı (PG/SG/SF/PF/C): canlı 11 / 214 / 158 / 44 / 73; yedek 73 / 136 / 112 / 87 / 92; gerçek B-Ref (2026-27, isimle eşleşen 500 oyuncu) 89 / 116 / 101 / 96 / 98.

## Kuralın isabeti (2026-27 gerçek B-Ref pozisyonuna karşı)

| Kitle | Karşılaştırılan | Canlı = gerçek | Yedek = gerçek |
|---|--:|--:|--:|
| Hepsi | 500 | 274 (55%) | 412 (82%) |
| Geçen sezon B-Ref'i olanlar | 427 | 243 (57%) | 381 (89%) |
| Geçen sezon olmayanlar (yedek = canlı) | 73 | 31 (42%) | 31 (42%) |

Not: 'gerçek' = bugünkü B-Ref sayfası (isim eşlemesi ile). Yedek kural geçen sezonun pozisyonunu kullandığı için rol değiştiren oyuncuda yanlış kalır; bu tablo o oranı ölçer.

## Geçen sezonda olmayan oyuncular (yedek kural ne yapar)

73 oyuncunun yedek pozisyonu canlıyla AYNI kalır (bugünkü nba_api çıkarımı); onlar için kural bir şey değiştirmez. İlk 15 örnek:

| Oyuncu | Canlı pozisyon | Gerçek B-Ref |
|---|---|---|
| Darius Acuff Jr. | PG | PG |
| Kyrie Irving | SG | PG |
| Damian Lillard | SG | PG |
| Cameron Boozer | PF | PF |
| Mikel Brown Jr. | SG | PG |
| Darryn Peterson | SG | SG |
| Fred VanVleet | SG | PG |
| Yaxel Lendeborg | PF | SF |
| Kingston Flemings | SG | PG |
| Brayden Burries | SG | SG |
| Keaton Wagler | SG | SG |
| Caleb Wilson | SF | PF |
| AJ Dybantsa | PF | SF |
| Christian Anderson | SG | PG |
| Aday Mara | C | C |

## İlk 40 oyuncu (canlı overall sırasına göre)

Arketip ve overall YEDEK sütunu yok: 2026-27 ham tablosu (stats.nba.com) bu ortamdan çekilemiyor, uydurulmadı. Sunucu aynı karşılaştırmayı her turda üretip `sync-health providers.nba_season.build.position_fallback_report` ve `season_data/position_fallback/2026-27.json` olarak yazar (bu sürümle gelir). Etkinin büyüklüğü için aşağıdaki 2025-26 ölçümüne bak.

| # | Oyuncu | Canlı poz. | Yedek poz. | Gerçek B-Ref | Arketip (canlı) | Overall (canlı) |
|--:|---|---|---|---|---|--:|
| 1 | Luka Dončić (LAL) | SF | PG | PG | Ecosystem | 0.792 |
| 2 | Victor Wembanyama (SAS) | PF | C | C | Anchor | 0.775 |
| 3 | Cooper Flagg (DAL) | PF | SF | SF | Force | 0.729 |
| 4 | Jayson Tatum (BOS) | SF | PF | SF | Engine | 0.726 |
| 5 | Cade Cunningham (DET) | PG | PG | PG | Ecosystem | 0.718 |
| 6 | Nikola Jokić (DEN) | C | C | C | Connector | 0.706 |
| 7 | Scottie Barnes (TOR) | SF | PF | PF | Engine | 0.705 |
| 8 | Shai Gilgeous-Alexander (OKC) | SG | PG | PG | Engine | 0.701 |
| 9 | Giannis Antetokounmpo (MIA) | PF | PF | PF | Force | 0.697 |
| 10 | Alperen Sengun (HOU) | C | C | C | Connector | 0.682 |
| 11 | Jalen Brunson (NYK) | SG | PG | PG | Engine | 0.678 |
| 12 | Franz Wagner (ORL) | PF | SF | SF | Force | 0.677 |
| 13 | Ty Jerome (MEM) | SG | SG | PG | Engine | 0.670 |
| 14 | LaMelo Ball (MIN) | SG | PG | PG | Engine | 0.663 |
| 15 | Jamal Murray (DEN) | SG | PG | PG | Engine | 0.660 |
| 16 | Stephen Curry (GSW) | SG | PG | PG | Engine | 0.658 |
| 17 | Stephon Castle (SAS) | PG | PG | SG | Ecosystem | 0.651 |
| 18 | Tre Jones (CHI) | SG | PG | PG | Engine | 0.650 |
| 19 | Deni Avdija (POR) | PF | SF | SF | Ecosystem | 0.647 |
| 19 | Donovan Mitchell (CLE) | SG | SG | SG | Engine | 0.647 |
| 21 | Darius Acuff Jr. (SAC) | PG | PG | PG | Engine | 0.643 |
| 22 | Tyrese Maxey (PHI) | SG | PG | PG | Engine | 0.640 |
| 23 | Devin Booker (PHX) | SG | SG | SG | Engine | 0.624 |
| 24 | Austin Reaves (LAL) | SG | SG | SG | Engine | 0.622 |
| 25 | Darius Garland (LAC) | PG | PG | PG | Engine | 0.621 |
| 25 | Coby White (CHA) | SG | SG | PG | Engine | 0.621 |
| 27 | Immanuel Quickley (TOR) | PG | PG | PG | Engine | 0.613 |
| 28 | LeBron James (PHI) | PF | SF | PF | Ecosystem | 0.612 |
| 28 | Cam Spencer (MEM) | SG | SG | PG | Engine | 0.612 |
| 30 | Jalen Johnson (ATL) | PF | SF | PF | Ecosystem | 0.609 |
| 31 | Trae Young (WAS) | PG | PG | PG | Engine | 0.608 |
| 31 | Bones Hyland (MIN) | SG | PG | PG | Engine | 0.608 |
| 33 | Paul George (BOS) | SF | PF | PF | Stopper | 0.603 |
| 34 | Kyrie Irving (DAL) | SG | SG | PG | Engine | 0.601 |
| 35 | James Harden (CLE) | PG | PG | PG | Ecosystem | 0.600 |
| 36 | Keyonte George (UTA) | PG | PG | PG | Engine | 0.598 |
| 37 | Damian Lillard (POR) | SG | SG | PG | Engine | 0.593 |
| 38 | Dylan Harper (SAS) | SG | SG | SG | Engine | 0.592 |
| 39 | Davion Mitchell (MIA) | PG | PG | PG | Creator | 0.586 |
| 40 | Ja Morant (POR) | SG | PG | PG | Engine | 0.584 |

## Etki büyüklüğü: aynı karşılaştırma 2025-26'nın GERÇEK verisiyle

2025-26 ham tablosu elimizde: canlıdaki gibi nba_api çıkarımıyla kurulan tablo (B-Ref'siz) ile gerçek B-Ref pozisyonuyla kurulan tablo karşılaştırıldı (yedek kuralın en iyi hâli = pozisyonu tam doğru bilmek). Bu 2026-27 değil; 2026-27'de de aynı büyüklükte bir etki beklenir ama ölçülmüş değildir.

- Pozisyonu değişen: 240 / 582; arketipi değişen: 51; overall değişen: 84 (ortalama mutlak fark 0.0039, en büyük 0.06).
- Pozisyon dağılımı canlı 16 / 254 / 188 / 43 / 81 → gerçek 97 / 161 / 111 / 106 / 107.
- Arketip dağılımı eski → yeni: Anchor 42→59; Connector 20→20; Creator 44→48; Ecosystem 6→6; Engine 106→100; Finisher 30→33; Force 45→45; Hub 2→6; Initiator 16→16; Rim Runner 84→85; Spacer 135→111; Stopper 52→53

### 2025-26 ilk 40 (eski → yeni)

| # | Oyuncu | Poz. eski → yeni | Arketip eski → yeni | Overall eski → yeni | Sıra eski → yeni |
|--:|---|---|---|---|---|
| 1 | Nikola Jokić | C → C | Ecosystem → Ecosystem | 0.904 → 0.904 | 1 → 1 |
| 2 | Shai Gilgeous-Alexander | PG → PG | Engine → Engine | 0.862 → 0.862 | 2 → 2 |
| 3 | Luka Dončić | SF → PG | Ecosystem → Ecosystem | 0.826 → 0.789 | 3 → 4 |
| 4 | Victor Wembanyama | PF → C | Anchor → Anchor | 0.815 → 0.815 | 4 → 3 |
| 5 | Cade Cunningham | PG → PG | Ecosystem → Ecosystem | 0.748 → 0.748 | 5 → 5 |
| 6 | Kawhi Leonard | SF → SF | Engine → Engine | 0.741 → 0.741 | 6 → 6 |
| 7 | Donovan Mitchell | SG → SG | Engine → Engine | 0.709 → 0.709 | 7 → 7 |
| 8 | Giannis Antetokounmpo | PF → PF | Force → Force | 0.707 → 0.707 | 8 → 8 |
| 9 | Tyrese Maxey | PG → PG | Engine → Engine | 0.707 → 0.707 | 8 → 8 |
| 10 | Jamal Murray | PG → PG | Engine → Engine | 0.675 → 0.675 | 10 → 12 |
| 11 | Alperen Sengun | C → C | Force → Force | 0.666 → 0.666 | 11 → 13 |
| 12 | LeBron James | SF → SF | Engine → Engine | 0.665 → 0.665 | 12 → 14 |
| 13 | LaMelo Ball | PG → PG | Engine → Engine | 0.663 → 0.663 | 13 → 15 |
| 14 | Jimmy Butler III | SF → SF | Ecosystem → Ecosystem | 0.662 → 0.662 | 14 → 16 |
| 15 | Jalen Johnson | PF → SF | Force → Engine | 0.661 → 0.691 | 15 → 11 |
| 16 | Jaylen Brown | SF → SF | Engine → Engine | 0.661 → 0.661 | 15 → 17 |
| 17 | Stephen Curry | SG → PG | Engine → Engine | 0.661 → 0.632 | 15 → 26 |
| 18 | Anthony Edwards | SG → SG | Engine → Engine | 0.657 → 0.657 | 18 → 18 |
| 19 | Jalen Brunson | PG → PG | Engine → Engine | 0.655 → 0.655 | 19 → 19 |
| 20 | Kevin Durant | SF → SF | Ecosystem → Ecosystem | 0.651 → 0.651 | 20 → 20 |
| 21 | Deni Avdija | PF → SF | Force → Engine | 0.65 → 0.693 | 21 → 10 |
| 22 | James Harden | PG → PG | Engine → Engine | 0.646 → 0.646 | 22 → 22 |
| 23 | Scottie Barnes | SF → PF | Force → Force | 0.642 → 0.65 | 23 → 21 |
| 24 | Devin Booker | SG → SG | Engine → Engine | 0.642 → 0.642 | 23 → 23 |
| 25 | Josh Giddey | PG → PG | Engine → Engine | 0.637 → 0.637 | 25 → 24 |
| 26 | Austin Reaves | SG → SG | Engine → Engine | 0.636 → 0.636 | 26 → 25 |
| 27 | Kevin Porter Jr. | SF → PG | Engine → Engine | 0.626 → 0.607 | 27 → 31 |
| 28 | De'Aaron Fox | SG → PG | Engine → Engine | 0.62 → 0.62 | 28 → 27 |
| 29 | Stephon Castle | PG → PG | Engine → Engine | 0.613 → 0.613 | 29 → 28 |
| 30 | Derrick White | SG → SG | Engine → Engine | 0.613 → 0.613 | 29 → 28 |
| 31 | Jaren Jackson Jr. | PF → C | Anchor → Anchor | 0.611 → 0.611 | 31 → 30 |
| 32 | Amen Thompson | SF → PG | Force → Connector | 0.607 → 0.593 | 32 → 39 |
| 33 | Joel Embiid | C → C | Force → Force | 0.606 → 0.606 | 33 → 32 |
| 34 | Jalen Duren | C → C | Force → Force | 0.6 → 0.6 | 34 → 33 |
| 35 | Isaiah Hartenstein | C → C | Anchor → Anchor | 0.598 → 0.598 | 35 → 35 |
| 36 | Immanuel Quickley | SG → PG | Engine → Engine | 0.597 → 0.597 | 36 → 36 |
| 37 | Zion Williamson | SF → PF | Force → Force | 0.595 → 0.551 | 37 → 64 |
| 38 | Keyonte George | SG → PG | Engine → Engine | 0.595 → 0.582 | 37 → 43 |
| 39 | Jrue Holiday | SG → PG | Engine → Engine | 0.594 → 0.594 | 39 → 38 |
| 40 | Jalen Suggs | SG → PG | Stopper → Stopper | 0.593 → 0.593 | 40 → 39 |

## Kısıtlar

- Kural geçen sezonun pozisyonunu taşır; rol değiştiren oyuncuda (ör. çaylak sezonundan sonra guardlığa kayan) bir sezon gecikir.
- Çaylaklar ve ilk kez listeye girenler (yukarıdaki satır) bugünkü nba_api çıkarımında kalır; bu grupta PG az, SF/PF fazla kalma sorunu sürer.
- Kural yalnız B-Ref alınamadığında devreye girer; B-Ref geri gelirse otomatik olarak gerçek pozisyon kullanılır.
- Canlıya bağlama onay gerektirir; varsayılan KAPALI, ortam değişkeni ile açılır (ayrı commit).

