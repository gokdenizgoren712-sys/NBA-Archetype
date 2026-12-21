# Oyun olayı (play-by-play) + oyuncu maç kaydı veri katmanı — plan

Durum: plan (2026-12-11). Başlangıç: 2026-12-12. Sahip: `basketball` oturumu.
Amaç: NBA Miner tarzı derin istatistikleri (kazanma olasılığı, beşliler/on-off, clutch, asist ağı,
Heartbreak, Worth Watching?, Myth Lab) KENDİ verimiz ve KENDİ formüllerimizle kurmak. Bir yan
kazanç da var: Fantasy maç simülatörünün (`src/fantasy/matchup.py`) oyuncu baremleri bugün geçmiş
maçlarda test edilemiyor, çünkü elimizde geçmiş oyuncu maç kaydı yok. Bu katman o boşluğu kapatır.

Kaynak: stats.nba.com (`nba_api`, mevcut bağımlılık). NBA Miner'ın verisi ya da CSV'leri
KULLANILMAZ (lisans yok); yalnız aynı ham kaynaktan kendimiz çekeriz.

## 0. Ön koşul: istekler nereden atılacak (en kritik karar)

2026-12-11'de ölçüldü:
- Bulut oturum ortamından stats.nba.com'a her istek **zaman aşımına düşüyor** (`000`, 31 sn; G-League
  çekimi 2026-12-08'de de aynı). NBA bulut IP'lerini kesiyor.
- **Railway sunucusu erişebiliyor**: `nba_season` senkronu her gün başarılı (son: 2026-12-10 21:47, 492 oyuncu).

Karar: geri doldurma (backfill) **Railway'de, `nba_season_sync` gibi ayrı bir arka plan işçisi**
olarak çalışır, çıktıyı volume'a yazar. Yedek yol: Gökdeniz'in yerel makinesinde aynı betik
(`python -m src.pbp.backfill`), çıktı sonra volume'a yüklenir. İkisi de aynı kodu kullanır.

## 1. Kapsam: hangi tablo, ne kadar istek

| # | Tablo | Endpoint | Kapsam | İstek sayısı | Not |
|---|---|---|---|---|---|
| A | Oyuncu maç kaydı | `leaguegamelog` (P) | 1946-47 → bugün, normal sezon + playoff | ~160 (sezon × tür başına 1) | Fantasy'nin `fetch_player_gamelogs` kalıbı; birkaç dakika |
| B | Takım maç kaydı | `leaguegamelog` (T) | 1946-47 → bugün | ~160 | Elo / Time Machine / Scorigami için 1983 öncesi eksiği de kapatır |
| C | Oyun olayları | `playbyplayv3` | 1996-97 → bugün | ~39.000 (maç başına 1) | Asıl yük |
| D | Rotasyon (kim ne zaman sahada) | `gamerotation` | 1996-97 → bugün | ~39.000 | Beşli/on-off için oyuncu değişikliğini olaylardan çözmekten çok daha güvenilir |
| E | Hustle kutu skoru | `boxscorehustlev2` | 2016-17 → bugün | ~13.000 | Sonraya bırakılabilir |

Sıra: **A + B (1. gün, dakikalar) → C + D güncel sezondan geriye doğru → E en son.**
Geriye doğru gitmek önemli: ilk günlerde bile en değerli yıllar (son 5 sezon) hazır olur.

## 2. Hız ve süre tahmini

- İstek arası ~0.8–1.0 sn + rastgele sapma; 429/zaman aşımında üstel geri çekilme (5 → 10 → 20 → 60 sn), art arda 5 hatada işçi 15 dk durur.
- C + D: ~78.000 istek ≈ 22–30 saat net; gerçekçi tahmin **2–4 gün** (gece yoğun, gündüz yavaş).
- Gece güncellemesi (backfill bittikten sonra): o günün maçları, ~15 maç × 2 istek, 1 dakikadan kısa.

## 3. Depolama

- Tahmin: ~39.000 maç × ~480 olay ≈ **19 milyon satır**; parquet + zstd ile ~0.5–0.8 GB (ölçülecek).
  Rotasyon ~1–2 milyon satır, küçük.
- **Ham olaylar repoya GİRMEZ** (repo şu an 14 MB). Railway volume'da sezon başına bir dosya:
  `season_data/pbp/{season}__pbp.parquet`, `season_data/pbp/{season}__rotation.parquet`.
- Repoya yalnız küçük türetilmiş tablolar girer (sezon başına MB'lar): beşli dönemleri (stint), oyuncu maç kaydı, kazanma olasılığı model katsayıları.
- **Önce volume'un boyutu ve boşluğu ölçülür** (Railway panelinden ya da `/api/admin` sağlık ucuna disk kullanımı eklenerek). Yetmezse: ham olayları sezon bazında türetip sadece türetilmiş tabloyu tutmak (ham dosya silinir, gerekirse yeniden çekilir).

## 4. Kod yapısı (yeni `src/pbp/` paketi)

- `src/pbp/fetch.py` — tek maç / tek sezon çekme, önbellek kontrolü (dosya varsa çekmez), şema doğrulama
  (beklenen sütun düşerse hata, sessiz boş dosya yok).
- `src/pbp/backfill.py` — sıra yöneticisi: hangi maçlar eksik → çek → sezon dosyasına ekle. **Kaldığı yerden devam eder**:
  ilerleme `season_data/pbp/_progress.json` + SQLite tablosu `pbp_backfill` (game_id, durum, deneme, hata, zaman).
  CLI: `python -m src.pbp.backfill --from 2026-27 --to 1996-97 --tables pbp,rotation [--dry-run] [--limit N]`.
- `api/pbp_sync.py` — Railway işçisi (nba_season_sync kalıbı): açılıştan 5 dk sonra başlar, tek kilit, yalnız
  `PBP_BACKFILL=1` ortam değişkeni açıksa çalışır (istemeden başlamasın). Gece modunda o günün maçlarını ekler.
- `/api/sync-health` → `pbp` bölümü: tamamlanan maç / toplam, sezon bazında yüzde, son hata, tahmini bitiş.
- `/api/admin/pbp/start|pause` — elle başlat/durdur.
- `src/pbp/derive.py` — türetilmiş tablolar (bkz. §6).

## 5. Doğrulama (her aşamada)

- **Mutabakat**: her maçta olaylardan toplanan PTS/FGA/REB = kutu skoru (tablo A). Uymayan maç `pbp_backfill`'e
  `mismatch` olarak düşer, sayısı sync-health'te görünür. Hedef: maçların ≥%99'u birebir.
- **Rotasyon kontrolü**: her an sahada takım başına tam 5 oyuncu; oyuncu dakikaları kutu skoru dakikasıyla ±1 dk.
- **Kapsam raporu**: sezon başına beklenen maç sayısı (takvimden) vs çekilen. Eksikler listelenir.
- Testler: `tests/test_pbp_*.py` — sahte endpoint yanıtlarıyla çekme/devam etme/şema/mutabakat; canlıya bağlı test yok.

## 6. Bu katmanın açtığı işler (sonraki adımlar, sırayla)

1. **Fantasy simülatörü oyuncu katmanı backtest'i** (tablo A yeter, 1. günden sonra yapılabilir): dakika/kullanım
   payları ve barem olasılıkları geçmiş maçlarda kalibre edilir. Kupa finali gibi videolar için oyuncu baremlerini
   de "test edildi" diye sunabiliriz.
2. **Elo 1946+ / Time Machine / Scorigami** (tablo B).
3. **Kazanma olasılığı modeli** (C): durum = fark, kalan süre, top kimde, periyot; lojistik/GBM, walk-forward sezon
   doğrulaması (Brier, kalibrasyon). Bu model RankIt'in "Worth Watching?" puanını ve Heartbreak'i besler.
4. **Beşliler, on/off, clutch, kapatan beşli** (C + D).
5. **Arketip katmanı**: her şey arketipten geçer ("clutch'ta hangi arketip", "asist ağında Hub → Rim Runner").
   Bu, NBA Miner'dan ayrıştığımız yer.
6. Asist ağı / Rivalries / Signature Moves / Myth Lab.

## 7. Riskler

| Risk | Etki | Önlem |
|---|---|---|
| stats.nba.com Railway IP'sini de yavaşlatır/keser | Backfill durur, gece senkronu da etkilenebilir | Düşük hız, geri çekilme, gündüz duraklatma seçeneği; `nba_season` senkronuyla aynı anda çalışmasın (kilit); yedek yol yerel makine |
| Volume dolar | Site sezon verisi yazamaz | Önce boyut ölçümü; ham dosya türetildikten sonra silinebilir; sync-health'e disk kullanımı |
| 1996–2000 olaylarında eksik/hatalı alanlar | Mutabakat düşer | Mutabakat raporu; o yıllar türetilmiş istatistiklerde işaretlenir |
| Endpoint şeması değişir | Sessiz boş veri | Şema doğrulaması + sync-health kırmızı |
| Kullanım sınırı (%97 kuralı) | Geliştirme durur | Backfill sunucuda kendi başına sürer; Claude yalnız kod + kontrol yapar |

## 8. Yarın (2026-12-12) yapılacaklar — ilk gün

1. Railway volume boyutu/boşluğu öğrenilir (Gökdeniz panelden bakar ya da sağlık ucuna disk kullanımı eklenir).
2. `src/pbp/fetch.py` + `backfill.py` + testler (sahte yanıtlarla); tablo A + B kodu (Fantasy kalıbı).
3. `api/pbp_sync.py` işçisi `PBP_BACKFILL` bayrağıyla kapalı olarak main'e çıkar; deploy sonrası bayrak açılır,
   önce `--limit 50` ile bir deneme (hız, dosya boyutu, mutabakat ölçülür).
4. Ölçümler bu dosyaya yazılır, tahminler (süre, boyut) güncellenir; sonra tam backfill başlar.

Kabul: A + B tüm sezonlar volume'da ve mutabakatta; C + D için son sezonun ilk 50 maçı mutabakattan geçmiş;
sync-health ilerlemeyi gösteriyor; testler yeşil.

## 9. Uygulama durumu (2026-12-12, ilk gün) — kod hazır, bayrak KAPALI

Yazılan (hepsi sahte endpoint yanıtlarıyla test edildi; **canlı stats.nba.com'a hiç istek atılmadı**,
bu ortamdan atılamıyor):

| Parça | Dosya | Ne yapar |
|---|---|---|
| Disk + ilerleme | `src/pbp/store.py` | Yollar, `pbp_backfill` (maç × tablo durumu) + `pbp_seasons`, parça dosyaları, `_progress.json`, `_paused` bayrağı |
| Çekme + şema | `src/pbp/fetch.py` | `NbaClient` (leaguegamelog, playbyplayv3, gamerotation), sütun doğrulama (`SchemaError`: sessiz boş dosya yok) |
| Sıra yöneticisi | `src/pbp/backfill.py` | Önce gamelog (A+B), sonra olay/rotasyon güncel sezondan geriye; kaldığı yerden devam; geri çekilme 5→10→20→60 sn; 5 maç üst üste hata → 15 dk soğuma; 5 denemede `failed`; CLI |
| Mutabakat | `src/pbp/validate.py` | Olaylardan PTS/FGA/REB = kutu skoru; rotasyonda her an 5 oyuncu, dakika ±1; uymazsa `mismatch` |
| Türetme iskeleti | `src/pbp/derive.py` | `lineup_stints` (beşli dönemleri), `player_minutes`; kalan türetmeler §6 |
| Railway işçisi | `api/pbp_sync.py` | `PBP_BACKFILL=1` yoksa çalışmaz; kira (lease) kaydı; `nba_season` turu sürerken maçlar arasında bekler; saatlik yoklama (gece modu) |
| Sağlık | `GET /api/rankit/sync-health` → `pbp` | Durum, sezon bazında ilerleme, mutabakat sayısı/yüzdesi, son hata, tahmini bitiş, **volume disk kullanımı/boş alan** (bayrak kapalıyken de döner) |
| Yönetici | `POST /api/admin/pbp/start`, `/pause` | Elle başlat/duraklat (duraklatma bayrağı volume'da kalıcı) |
| Testler | `tests/test_pbp_{validate,backfill,sync}.py`, `tests/pbp_fakes.py` | 32 test, ağ yok |

Ortam değişkenleri (Railway, kullanıcıda):

| Değişken | Anlamı |
|---|---|
| `PBP_BACKFILL=1` | İşçiyi açar. Yoksa hiçbir şey başlamaz, uçlar "set değil" der |
| `PBP_BACKFILL_LIMIT=50` | Toplam 50 maç çekip durur; sync-health `state: limit_reached`. Sayım ilerleme tablosundan, yani yeniden başlatma sıfırlamaz. Silince kaldığı yerden sürer. Boş/yok = sınırsız |

**İlk deneme (50 maç) için sıra:** 1) `main`'e çıkınca deploy; 2) `PBP_BACKFILL=1` + `PBP_BACKFILL_LIMIT=50` ekle (işçi
açılıştan 5 dk sonra başlar, ya da `POST /api/admin/pbp/start`); 3) `sync-health.pbp` içinde bak: önce gamelog'lar
(~324 istek, A+B tüm sezonlar, birkaç dakika), sonra güncel sezonun ilk 50 maçı; 4) `disk.pbp_bytes / fetched_games`
→ maç başına boyut; `units_per_hour` → hız; `mismatch_pct` → mutabakat. Sonuçlar bu dosyaya yazılır (§8 madde 4).

Yerelde (ağ erişimi olan makine, yedek yol): `python -m src.pbp.backfill --from 2026-27 --to 1996-97 --dir <klasör> [--limit 50] [--dry-run]`.

### Bilinmeyenler ve kararlar (canlı veriyle doğrulanmadı)

| Konu | Durum |
|---|---|
| playbyplayv3 / gamerotation 1996-2000 maçlarında dolu mu? | Bilinmiyor. Boş yanıt `empty` olur (bir daha çekilmez, sayısı sync-health'te `counts`'ta) |
| `pointsTotal` / `isFieldGoal` / takım ribaundu `personId` kuralları | Mutabakat bunlara dayanıyor; ilk 50 maçta `mismatch_pct` yüksek çıkarsa önce buraya bak (`validate.event_totals`) |
| Eski sezonlarda gamelog sütunları (FGA, REB) eksik olabilir | Zorunlu sütunlar yalnız çekirdek; eksik sütunun metriği mutabakatta atlanır |
| Play-in maçları | Kapsam dışı (yalnız Regular Season + Playoffs, plan §1); gerekirse `SEASON_TYPES`'a `"PlayIn"` eklenir |
| Hustle (E) | Yapılmadı; `--tables hustle` bilinçli olarak hata verir |
| Volume boyutu | **Ölçülmedi.** Plan §3 tahmini (0.5–0.8 GB) ilk denemeden sonra güncellenir; `disk.volume_free_bytes` sync-health'te |
| Türetme (kazanma olasılığı, on/off, clutch, asist ağı…) | §6; yalnız `lineup_stints` var |


## 10. İlk canlı deneme sonucu (2026-12-12 20:35–20:44 UTC, Railway, `PBP_BACKFILL_LIMIT=50`) ve düzeltmeler

Ölçülenler (dispatcher, `sync-health.pbp`):

| Ölçüm | Sonuç |
|---|---|
| Gamelog A+B | 161/161 `done` (1 `empty`), hata yok, ≈ 30,9 MB |
| 50 maç (2026-27) | rotation 50/50 `done` ✅; **pbp 50/50 `mismatch`** (`failed 0`, `last_error null`) |
| Boyut | pbp+rotation ≈ 627 KB / 50 maç ≈ **12,5 KB/maç** → ~39 bin maç ≈ 0,5 GB |
| Volume | toplam 454 MB, boş 351 MB → **tam geri doldurma sığmaz** |
| Hız | 720 birim/saat → tahmini 106 saat |

**Sonuç:** işleyen kısım rotasyon + gamelog; olay mutabakat kuralı sistematik yanlış (50/50 olduğu için tek bir kural/şema
varsayımı: tesadüf değil). `mismatch_pct` göstergesi de yanlıştı (payda pbp+rotation birimleri + `empty`; maç bazlı olmalı).

Bu turda yapılanlar (kod; **canlıda henüz çalıştırılmadı**):

| Konu | Yapılan |
|---|---|
| Teşhis | Her mismatch için `detail`: kural, oyuncu, kutu vs olaylar, ham şema (`raw_columns`), `actionType`/`isFieldGoal`/`pointsTotal` dağılımı, ilk olaylar, tür başına örnek satır. İlk 20 maç için sqlite'ta; `sync-health.pbp.mismatch_samples`, `mismatch_rules`; yönetici `GET /api/admin/pbp/mismatches`, `/game/{id}` (ham satırlar) |
| Ham veri | Mismatch maç da kaydedilir (`_queue` veriyi durumdan bağımsız tamponlar) → kural düzelince yeniden çekmeye gerek yok |
| Yeniden doğrulama | `src/pbp/revalidate.py` + `POST /api/admin/pbp/revalidate` (ağ yok, parquet'i okur, sqlite durumunu günceller) |
| Yeniden çekim | `POST /api/admin/pbp/requeue-mismatch` (yalnız VERİ yanlışsa; yeni sütun `shotValue` için de gerekir) |
| `mismatch_pct` | Maç bazlı; `mismatch_pct_by_table`, `verification` (verified/unverified/empty ayrı) |
| Disk | Türetilebilir sütunlar atıldı, tipler küçüldü, zstd 9: **≈ %13** (sentetik ölçüm). `disk.bytes_per_game_total` + `disk.projection` ile gerçek veride izlenir |

**Disk kararı (sayılarla).** 12,5 KB/maç × ~39 bin maç ≈ 490 MB + gamelog 31 MB ≈ **0,52 GB**; sıkıştırma iyileştirmesiyle
≈ 0,46 GB beklenir. Bunun üstüne volume'da başka veri (`season_data` ≈ 100 MB) ve birleştirme anında geçici çift kopya
(sezon başına ≈ 10 MB) var. 454 MB'lık volume'a **sığmaz**; güvenli seçenek **volume'u ≥ 1 GB'a büyütmek**
(`sync-health.pbp.disk.projection.suggested_volume_bytes` aynı hesabı canlı rakamla verir). Bir sonraki kazanç
`description` sütununu atmak olur (sentetik dosyada ≈ %28) ama asist/blok/çalma bilgisi yalnız orada; bilinçli olarak YAPILMADI.

**Admin oturumu olmadan akış:** Railway'e `PBP_REQUEUE_MISMATCH=3` eklenir → deploy → işçi açılışta ayrıntısız mismatch'leri
revalidate eder, 3 pbp mismatch maçını yeniden çeker (ham sütun listesi + shotValue gelir; `sync-health.pbp.auto_revalidate`,
`.requeue`) → `sync-health.pbp.mismatch_samples` okunur. Kural düzeltilince `validate.RULES_VERSION` artırılır; sunucu ayrıntısı
boş mismatch'leri kendiliğinden yeniden doğrular.

**Sıradaki:** release → `PBP_BACKFILL_LIMIT=50` ile yeniden çalıştırma gerekmez (50 maç diskte); doğrudan `sync-health.pbp.mismatch_samples`
okunur, kural düzeltilir, `POST /api/admin/pbp/revalidate` ile 50 maç `done`a döner. Sonra limit artırılır.


## 11. PTS kuralı kök nedeni (2026-12-13)

İlk 50 maçta yalnız PTS kuralı kırıktı (`mismatch_rules {pbp:{PTS:50}}`); FGA/REB birebir tuttu. Neden: **§9'daki varsayım yanlıştı** —
`pointsTotal` oyuncunun koşan puanı değil, olay anındaki maç toplam skorudur (scoreHome+scoreAway). Ham şema: skorlar string,
puan olmayan satırlarda boş; Free Throw satırında `shotValue`=0 ve `shotResult` boş (kaçan atış yalnız `description`'da 'MISS ...').
Düzeltme (`validate.event_points`, `RULES_VERSION="2"`): Made Shot → `shotValue`; Free Throw → description 'MISS' ile başlamıyorsa 1;
`shotValue` sütunu yoksa skor farkı (ileri doldurulmuş toplam skorun farkı, puanı yapan satırın personId'sine). Açık: and-one/teknik
serbest atış/goaltending kenar durumları canlı veride görülmedi; yeniden doğrulamada `mismatch_samples` izlenmeli.

**Ek (2026-12-13, RULES_VERSION=3):** İlk düzeltmeden sonra canlıda 21 maç done, 29 maç PTS mismatch kaldı: bunlarda `shotValue` yok ve
skor-farkı yedeği tutmadı (scoreHome/Away float, yalnız skor satırlarında dolu, ev/deplasman eşlemesi gerekir). Yedek kaldırıldı;
PTS yalnız olaydan türetilir (atış: shotValue ya da description '3PT'; Heave 3; FT: 'MISS' değilse 1). Revalidate, durumu değişmeyen
mismatch maçların ayrıntısını da yeniler (ayrıntısı dolu maçlar bütçeden sayılmaz). Hâlâ mismatch kalırsa `mismatch_samples`'taki yeni örneklere bakılır.

**Ek 2 (2026-12-13, RULES_VERSION=4):** Tam geri doldurmada 143 maç yalnız PTS'te mismatch (tek oyuncu: Yves Missi, olaylarda 0). Kök neden
id eşleşmesi DEĞİL, kaçan-atış tespitiydi: açıklama `.upper()` + 'MISS' önekiyle kontrol edildiği için "Missi …" kaçan atış sayıldı.
Kural artık büyük harfli "MISS " önekidir. Rotation `not5`/`min` mismatch'leri (19 maç) henüz incelenmedi: `mismatch_samples` artık her kuraldan
örnek taşıyor, yeniden doğrulamadan sonra o örneğe bakılacak.

**Ek 3 (2026-12-13, RULES_VERSION=5):** v4 sonrası kalan: pbp 1 maç (0022600265, olaylar kutudan 13 puan fazla; FGA/REB tutuyor → tekrar satırı ya da
sonradan düzeltilen kutu skoru şüphesi) ve rotation 19 maç (2023-24, ID 0022300324–0022300503, Kasım–Aralık 2023 / In-Season Tournament dönemi).
Kök neden henüz doğrulanmadı; kural DEĞİŞMEDİ, yalnız teşhis eklendi (bkz. changelog). Revalidate sonrası `mismatch_samples`'taki yeni alanlara bakılır.

**Ek 4 (2026-12-13, RULES_VERSION=6):** 19 rotation maçı iki desene ayrıldı (canlı teşhis): (A) bir takımda aynı anda 6-7 oyuncu, rotasyon dakikası kutunun ~2-2.5 katı
→ kaynak çift/örtüşen satır veriyor: `merge_overlaps` ile oyuncu başına aralıklar birleştirilir, sonra doğrulanır; (B) bir takımın rotasyon dakikası 0 (kutuda 34-40 dk)
→ kaynak veri eksik: durum `empty` + not `source_missing:<takım>`, mismatch_pct dışı, `sync-health.pbp.source_missing`. PBP maçı 0022600265 (olaylar kutudan fazla)
için kural eklenmedi: yeniden çekim (`requeue-mismatch`) sonucuna bakılacak, fark sürerse neden `worst_player_scoring_rows`'tan bulunur.

**Ek 5 (2026-12-14, RULES_VERSION=7):** v6 canlıda 40 rotation maçından hiçbirini düzeltmedi. Ayrıntılar: (A) 0022300324/380: birleştirmeden sonra hâlâ 6-7 kişi, rotasyon
dakikası 48.0'da tıkanıyor → çift satır değil, bazı oyuncuların OUT zamanı eksik/yanlış (stint maç sonuna uzuyor); (B) 0022300501/503: takımda 1-4 oyuncu var, kalanı 0.0 → %10 eşiği
yakalamadı. Çözüm: B için eşik %60 ve iki takım ayrı; A için `source_missing_out` sınıfı (OUT'u tahminle kırpmak yerine kaynak hatası olarak ayır). Sayaçlar `sync-health.pbp.source_missing_kinds`.

**Ek 6 (2026-12-14, RULES_VERSION=8):** v7 canlıda 40 → 11 rotation mismatch (source_missing_kinds team 24 / out 10; PTS mismatch 0). Kalan 11'in deseni: bir takım kaynak sorunlu yakalanmış, öteki takımda n=2-4
(5'ten az, hiç fazla yok) ama dakika toplamı %60 eşiğinin üstünde → satır eksikliği; aynı maçta kaynak sorunlu takım varsa o da kaynak sınıfına alınır. 0022500620 (tek takım, n 3-4, min 4, maçta başka kaynak sorunu yok)
bu kuralla düşmez; gerçek mismatch mi kaynak mı, örneğine bakılacak.


## 12. Özellik planı — PBP üstüne tarihsel/analitik katman (2026-12-20)

**Durum (canlı sync-health):** geri doldurma TAMAM: 38.401 maç (1996-97 → bugün). pbp done 38.209 / mismatch 185 / empty 7; rotasyon done 35.674 / mismatch 2.559 / empty 168.
Gamelog (oyuncu + takım) 1946-47'den beri. Volume 4,7 GB, kullanılan ~376 MB. Ham olaylarda x/yLegacy, shotDistance, actionType/subType, description, skor var.
Türetilmiş özellik YOK (`derive.py` iskelet). Ham veri yalnız Railway volume'unda.

**Mimari kararlar**
- Türetme Railway'de AYRI süreç (nba_season_sync kalıbı, aynı kilit): ham → `season_data/pbp/derived/{sezon}__{tablo}.parquet` (sezona bağlı) ve `derived/_all__{tablo}.parquet` (tüm tarih);
  tüm sezonlar bir kez + gece yalnız güncel sezon. API YALNIZ türetilmişi okur. `sync-health.pbp.derived`.
- Gerçek veriyle geliştirme: `GET /api/admin/pbp/export?season=X&table=pbp|rotation|gamelog_player|gamelog_team` (parquet indirir, yalnız admin). Token yönetimi dispatcher ile.
- Rotasyon mismatch/empty maçlar beşli/on-off'tan dışlanır; yanıtlarda `coverage` (kullanılan / toplam maç).
- Her şey arketip katmanından geçer: oyuncu → o sezonun `primary_arch`'ı (1996+ tarihsel etiketler mevcut).
- NBA Miner'ın verisi/metni/tasarımı KOPYALANMAZ; sayfa/uç adları bizim (`/api/history/*`, Explore altında "History" ve "Lab").

**Fazlar (her biri ayrı sürüm)**
- **F0 Altyapı:** export ucu, derive işçisi + derived dizini + sync-health, ortak yardımcılar (oyun saati/possession, clutch = son 5 dk ±5, sezon→arketip eşleme).
- **F1 Takım tarihi (yalnız gamelog):** Elo 1946+ (franchise eşlemesi, sezon sonu/zirve, şampiyon Elo'su), Scorigami, Margins, One of One (comeback F2'de WP ile). API + testler.
- **F2 Kazanma olasılığı modeli:** fark, kalan süre, periyot, top kimde (+ev, ön-maç Elo farkı); lojistik/GBM, walk-forward (Brier, kalibrasyon). Çıktılar: WPA/en büyük şutlar, en çılgın maçlar, Heartbreak Index,
  **Worth Watching? 1–10** (sonucu söylemeden; RankIt'e gidecek), Closers/clutch (oyuncu + ARKETİP).
- **F3 Beşliler/on-off:** stint tabanlı beşli/ikili/üçlü net rating, on/off, kapatan beşli; **arketip ikili/üçlü ampirik uyum matrisi 1996+** → elle yazılmış AFFINITY_MATRIX'e karşı ölçüm,
  AYRI tablo + açık parametre (CLAUDE.md "global varsayılana bulaştırma" kararına uygun).
- **F4 Keşif:** asist ağı (arketip ağı dahil), Signature Moves (subType), şut haritası (hex), Rivalries, Nemesis/Revenge (gamelog), Milestone Watch.
- **Sonra:** Time Machine (Big Games motoru + gerçek kadrolar), Free Throw Lab, Holiday games.

Frontend sayfaları her faz API'si hazır oldukça Frontend oturumuna verilir. Her fazda: derive (saf fonksiyon, sahte veriyle test) → derived parquet → API ucu → bekçi test; canlı doğrulama export ucuyla.

**§12 ilerleme (2026-12-20):** F0 + F1 backend yazıldı (bkz. changelogs/basketball.md). Canlı doğrulama bekliyor: türetme Railway'de ilk turu koşunca
`/api/history/*` dolar; Elo parametreleri (K=20, ev avantajı 100, sezon geri çekilme %25) varsayılan, şampiyon Elo'su için şampiyon listesi F2'de playoff sonuçlarından türetilecek.

**§12 F2 (2026-12-20):** WP modeli (winprob.py) + WPA/Heartbreak/Worth Watching/closers (f2.py). Sapma: "top kimde" özelliği yok. Worth Watching = oyunun seyrinden bileşik
(çılgınlık %40, kapanış farkı %20, lider değişimi %15, geri dönüş %15, OT %10) → tüm tarihsel dağılımdaki yüzdelik, 1–10 (medyan ≈ 5.5).
RankIt eşlemesi: rankit_matches.provider='nba' ve provider_match_id = NBA game_id (src/rankit_sync.py zaten bunu yazıyor) → `/worth-watching/rankit/{match_id}`.
Canlıda doğrulanacak: walk-forward Brier (<0.25 referansından belirgin düşük olmalı), kalibrasyon eğrisi, Worth Watching dağılımı.

**§12 F3 (2026-12-20):** lineups.py + build_f3. Net rating = (verilen−yenilen)/ort. top ×100; top tahmini = FGA+0.44·FTA+TOV−OREB (OREB subType'ı "Offensive" ile başlayanlar; subType boşsa 0).
Dilimleme: iki takımın giriş/çıkışları ∪ periyot sınırları ∪ Q4'ün son 5 dk başlangıcı; olaylar (a,b] aralığına atanır (aynı saniyedeki sayı önceki dilime). Clutch: dilim başlangıcında fark ±5.
Canlıda doğrulanacak: net rating'in kutu skoru +/- ile uyumu (tek maç kontrolü), arketip eşlemesi olan sezon sayısı (1996-2012 için player_scores yoksa `archetype-fit` yalnız 2013+ kullanır),
OREB subType'ının gerçek değeri.

### §12 Devir notu (2026-12-21) — F0-F4 bitti, sırada bekleme
**Durum:** F0 (export/derive/sync-health) + F1 (Elo, Scorigami, Margins, One of One) + F2 (WP modeli, WPA, Heartbreak, Worth Watching, closers, champion Elo) + F3 (beşli/ikili/üçlü, on-off, kapatan beşli, arketip uyumu)
+ F4 (asist ağı, Signature Moves, şut haritası, Rivalries, Nemesis/Revenge, Milestone Watch) kodda. Hepsi `/api/history/*`; türetme `api/pbp_derive.py` + `src/pbp/derived.py` (`DERIVE_VERSION`=3, eksik/eski → otomatik yeniden türetme).
**Kod haritası:** common.py (saat/clutch/arketip) · history.py (Elo, scorigami, margins, one-of-one, rivalries) · winprob.py + f2.py · lineups.py · network.py · shots.py · players.py · derived.py (build_f1/f2/f3/f4, `F4_STEPS` adım kayıt defteri) · api/pbp_history.py · testler tests/test_pbp_{history,f2,f3,f4,f4_gamelog}.py.
**Yeni uç/hata kodu eklerken:** api/error_codes.json + frontend errors.en/tr.js (parite testi) + changelogs/basketball.md.
**Canlıda doğrulanacaklar:** asist `description` biçimi ("(Soyadı N AST)") ve edge sayısı; OREB subType gerçek değeri; Worth Watching üst uç dağılımı; arketip eşlemesi olan sezon sayısı (archetype-fit `seasons`); net rating'in kutu skoru +/- ile tek maçta uyumu;
ilk tam türetme süresi (F2/F3/F4 tüm sezonlar). Disk pbp'sinde playerName YOK → adlar gamelog_player'dan.
**Açık / beklemede:** Time Machine, Free Throw Lab, Holiday games — Gökdeniz'in harcama limiti kararı gelene kadar BAŞLAMA. Açık PBP işleri: 5 rotasyon mismatch + 0022600265 PTS (durduruldu).

**§12 F5 (2026-12-21):** Free Throw Lab (freethrows.py, `F4_STEPS["free_throws"]`), Holiday games (history.holiday_*), Time Machine veri katmanı (rosters + Elo matchup; Big Games motoru BU dalda yok → oyun bağlantısı Big Games dalıyla yapılır; Elo dönemler arası yaklaşık).
