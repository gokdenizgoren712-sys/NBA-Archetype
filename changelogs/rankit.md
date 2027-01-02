# CHANGELOG — `rankit` branch (changelogs/rankit.md)

Kapsam: RankIt ürünü ve oyun/sıralama özellikleri

Bu dosya `rankit` branch'indeki güncelleme notlarını tutar (v2.1.0'da kökteki
CHANGELOG.md'den buraya taşındı; kökteki dosya artık `main`'in birleşik sürüm notları). Her commit, aynı notları
commit mesajında da taşır. `main`'e sürüm PR'ı açılırken "Yayınlanmamış" bölümü
yeni bir sürüm başlığına (tarih + sürüm) taşınır.

Format: her giriş **Eklendi / Değişti / Düzeltildi / Kaldırıldı** başlıkları altında.

## [Yayınlanmamış]

## v2.20.0 — 2027-01-02 (main'e çıktı)

### Marka rehberi 2.0 uyumu (RankIt)
**Değişti**
- Bordo/kahve zemin gitti: zemin #0B0B0B, panel #131313, kutu #1A1A1A, yükselmiş #222, çizgi #262626, yazı #F2F2F4 / #A8A8B2 / #8A8A94 (rol değişkenleri `--ri-bg/panel/box/raised/line/ink`, `rankit-tokens.css`). Altın vurgu aynı; altın üstü yazı `--on-accent` (#14110A). Gölge/iskelet/üst-alt çubuk saydamlıkları da değişkenden.
- Olumlu #3fb08c → `--good`; hata #f5402e → `--ri-bad` #F87171 (ısı gradyanı #f5402e kalır, `--ri-heat-hot`). Liste vurguları altın/nötr (mor yok).
- 12px altı etiketler 12px (`--ri-fs-label`); kart/oyuncu kartı biçimi (FROZEN) aynen. JetBrains Mono yalnız küçük etiket/tarih/yığılı sayı; cümle ve düğmelerden çıktı. `rankit.css` kendi `--font-mono` tanımını bırakıp `index.css`'inkini kullanır.
- Maç kartında takım rengi yoksa gri yerine spor çifti (basketbol #DC1B99/#54E2E7, futbol #AE44FE/#5DCDFA).
- Android: splash (#0B0B0B + altın RankIt işareti + "BY PRIMARY ARCH") tüm boyutlarda, eski mavi mipmap'ler yeni işaretle, ikon zemini düz #FFB11B / işaret #14110A (degrade yok), `capacitor.config.json` backgroundColor #0B0B0B. APK üretilmedi.
- DESIGN.md yeni renklere güncellendi (kontrast ≥4.65). Testler: 11px kuralları 12'ye ve pinli renkler yeni jetonlara çekildi; başka test gevşetilmedi.

## v2.7.0 — 2026-12-12 (main'e çıktı)

### Düzeltildi
- DFL-Supercup her katalog turunda "ad uyuşmazlığı" ile atlanıyordu: FotMob id 8924'ün adı "Super Cup" (GER, Dortmund–Bayern 2026-08-22), beklenen ad yalnız "supercup" idi. "super cup" de kabul edilir; `tests/test_fotmob_page_fallback.py`.

## v2.6.4 — 2026-12-09 (main'e çıktı)

### Düzeltildi
- Futbol sync hata mesajı artık sayfa yolunun sonucunu da taşıyor: `... (last response: 401; page: 403)` (`page`: 401'de denenen herkese açık sayfanın HTTP kodu, `200 no_next_data` = sayfa geldi ama gömülü veri yok / bot sınaması, `None` = fallback hiç denenmedi). `/sync-health` `football.last_run.error` bunu gösterir; Railway'de fallback'in neden veri getirmediği buradan okunur (`src/fetch_fotmob.py` `last_page_status`).
- Eski upcoming maçlar canlıda kapanmadı (695): kapatma turun SONUNDA, NBA/Sofascore'dan sonra çalışıyordu ve stats.nba.com zaman aşımında dakikalarca gecikiyordu. Artık futbol turundan hemen sonra çalışır. `/sync-health` `catalog.past_upcoming_by_provider` takılı maçları sağlayıcıya göre ayırır (yalnız `fotmob` kapatılır; sayı başka sağlayıcıda sürüyorsa o sağlayıcının yenilemesi çalışmıyordur).

## v2.6.3 — 2026-12-09 (main'e çıktı)

### Düzeltildi
- FotMob futbol senkronu 401 kök nedeni: `/api/data/*` artık imzasız isteğe 401 veriyor (tarayıcı sayfa betiğiyle imzalı başlık yolluyor; ana sayfa 200). İmza taklit edilmedi: `src/fetch_fotmob.py` `fetch()` 401'de aynı veriyi herkese açık HTML sayfasından (`__NEXT_DATA__` pageProps: lig sayfası `fixtures`/`details`/`stats`, `/match/{id}` sayfası `general`/`header`/`content`) okur; şekil API yanıtıyla aynı. `api()`, `api/rankit_live_sync.py` (fikstür, kadro, canlı olaylar, istatistik) ve takım logosu aramasının hepsi bunu kullanır. Ölçüldü (2026-12-08): `sync_football("2026-27")` 3705 maçı 28 sn'de çekti, PL 380 maç, maç sayfasında skor/olay/kadro dolu. Sayfa da veri vermezse 401 `last_status`'ta kalır (sync-health nedeni gösterir). Test: `tests/test_fotmob_page_fallback.py`.

### Düzeltildi
- Futbol senkronu FotMob 401 verdiğinde (son başarı 2026-12-02) oynanmış maçlar sonsuza dek "upcoming" kalıyordu (past7'de 63 maç, skorsuz). Katalog turu sonunda (`close_stale_upcoming`) başlama saatinden 6 saatten fazla geçmiş upcoming FotMob maçları skorsuz `finished` yapılır; sağlayıcı dönünce güncelleyici saat/durum/skoru yazıp ertelenmiş maçı da düzeltir. `/sync-health` `catalog.past_upcoming` (6 saatten eski upcoming sayısı) döner: sıfırdan büyükse yenileme çalışmıyor demektir. FotMob 401'in kendisi için aşağıdaki girişe bak.

### Eklendi
- `docs/plans/rankit.md`: RankIt durum/plan özeti (yapılanlar, açık işler, kararlar, dosyalar).

## v2.2.4 — 2026-12-07 (main'e çıktı)

## v2.2.3 — 2026-12-07 (main'e çıktı)

### Düzeltildi
- Çok sözcüklü aramada 4 haneli yıl artık maçın oynandığı yılla da (`starts_at`) eşleşiyor, yalnız sezon başlangıcıyla değil: "Spurs Seattle 2005" 2004-05 playoff serisini bulur; "2004-05" sezon yazımı da çalışır.
- Web hızlı puanlama (kartta R) POTM'a yol vermiyordu: puan verilince "LOG & CHOOSE" düğmesi çıkar, kaydeder ve maç panelini (Community, oyuncu seçici) açar. Canlı `/matches/{id}` yanıtlarıyla (437420, 937509 roster; 6106, 16531 lineup) `votablePlayers` testi eklendi: hepsi dolu dönüyor, yani sorun veri değil seçici bileşeniydi. E2E: `frontend/scripts/rankit-potm-e2e.cjs` (5 akış).

## v2.2.2 — 2026-12-07 (main'e çıktı)

### Eklendi
- Uygulama içi "yeni sürüm var" bandı (yalnız sideload kanalı): açılışta `App.getInfo().build` ile `/api/rankit/releases/latest` karşılaştırılır; daha yüksek versionCode varsa üstte ince bant + "Update" (indirme sayfası). Kapatılan sürüm tekrar sorulmaz. Daha önce yalnız Ayarlar'daki "Update RankIt" satırı vardı; bant 0.7.2'den itibaren çalışır, 0.7.1 ve öncesi bir kez elle güncellenmeli. Testler: `frontend/tests/potm-picker-surfaces.test.mjs` (7).

### Düzeltildi
- CI: store paketinde güncelleme bandının `/rankit/download` bağlantısı kalıyordu (`check-build.mjs store` kırmızı, mağaza politikası). Bağlantı artık `IS_STORE_BUILD` ile derlemede düşüyor.
- POTM seçicisi sezon kadrosu (NBA / tarihsel maç) yolunda AÇILIYOR ama liste BOŞ görünüyordu — ba29f3b'nin kaçırdığı asıl hata: `PlayersPicker` yalnız `STARTED` / `CAME ON` rollerini listeliyordu, `votablePlayers`'ın ürettiği `ROSTER` rolünü atıyordu. Seçici artık `PICKER_ROLES` (`STARTED`, `CAME ON`, `ROSTER`) üstünden listeler; web ve telefon aynı bileşeni kullandığı için ikisi birden düzeldi. Playwright ile canlıya benzer veride doğrulandı (web + Pixel 7; futbol lineup + NBA roster): `frontend/scripts/rankit-potm-e2e.cjs`.
- Hızlı puanlama (QuickRate) oyuncu sormadığı için kullanıcı POTM'un varlığını hiç görmüyordu: sonuç ekranlarına (web + telefon) "Player of the match and respect are under Edit." ipucu eklendi (oy verilmişse gösterilmez).
- Arayüz APK'nın İÇİNDE paketli: sitedeki düzeltmeler telefona yeni APK kurulana kadar gitmez. Sürüm 0.7.2-alpha / versionCode 15.

## v2.2.1 — 2026-12-07 (main'e çıktı)

### Eklendi
- `data/nba_hist_playoffs.parquet`: 1983-84 → 2024-25 playoff maçları (3290 maç, 42 sezon), lokalde `src/fetch_playoff_schedules.py` ile üretildi.
- Playoff aktarım yolu: `data/nba_hist_playoffs.parquet` (aynı şema, GAME_ID 004...) eklenince aynı aktarım `stage='Playoffs'` ile alır; dosya yoksa sessizce atlanır, imza iki dosyayı da kapsar (dosya gelince açılışta bir kez çalışır). Stage `Regular Season` süzen sezon sayaçlarını bozmaz. stats.nba.com bulut ortamından erişilemediği için veri henüz yok.
- `src/fetch_playoff_schedules.py`: tarihsel playoff takvimini (1983-84 → 2024-25) stats.nba.com LeagueGameFinder ile çekip `data/nba_hist_playoffs.parquet` üretir. stats.nba.com bulut IP'lerinden zaman aşımına uğradığı için LOKALDE çalıştırılır; sezon başına cache, 3 deneme. `fetch_schedules.fetch_season_schedule` artık `season_type` alıyor (varsayılan Regular Season, davranış aynı). `.gitignore`: `data/nba_hist_playoffs.parquet` istisnası.

## v2.2.0 — 2026-12-07 (main'e çıktı)

### Eklendi
- Tarihsel NBA kataloğu (1983-84 → 2024-25, normal sezon, 47.882 maç) KENDİLİĞİNDEN: `api/rankit_hist_import.py`, `data/nba_hist_games.parquet`'ten `provider='nba_hist'`, `status='finished'`, `date_only=1` ile yazar. İdempotent (ON CONFLICT), sezon başına tek transaction, ~1 sn / 16 MB. Sunucu açılışında arka planda bir kez koşar (veri dosyası değişmedikçe tekrarlamaz); elle: `POST /api/rankit/admin/import-history[?force=true]`. Katalog senkronunun (`provider='nba'`) yazdığı maçlar (aynı GAME_ID ya da aynı takımlar + gün ±1) atlanır, aynı maç iki kez görünmez.
- Takımlar: bugünkü 30 takım mevcut satırlara eşlenir. Adı değişen dönemler (Seattle SuperSonics, New Jersey Nets, Kansas City Kings, San Diego Clippers, Vancouver Grizzlies, Charlotte Bobcats, Charlotte Hornets (1988–2002), New Orleans Hornets, Washington Bullets...) ayrı satır olur ve yeni `rankit_teams.franchise_id` ile bugünkü takıma bağlanır. Takım sayfası franchise'ın TÜM geçmişini gösterir; `GET /teams/{id}?season=2004-05` sezon süzer ve `seasons` listesini döner (web takım panelinde sezon seçici).
- POTM: box score yok; `historical__labeled`'dan sezon kadrosu (GP>=10, MIN>=8) yeni `rankit_season_rosters` tablosuna yazılır (~15 bin satır; maç başına satır yazmak ~1 milyon olurdu). `players_state='roster'`, oyuncular takımsız açılır (takım sayfası "players" listesi emeklilerle dolmasın).
- Arama çok sözcüklü sorguyu sözcük sözcük eşler (takım adı / kısaltma / yarışma / sezon): "Rockets Spurs 2004" 9 Aralık 2004 maçını bulur. Tek sözcüklü arama eskisi gibi.
- Tarihsel veri dosyaları: `data/nba_hist_games.parquet` (8efe233): 47.882 maç, ev sahibi satırı; kolonlar GAME_ID, GAME_DATE (ABD yerel tarihi), TEAM/OPP_ABBREVIATION, PTS, OPP_PTS, SEASON. `.gitignore`'a istisna eklendi. Playoff yok.
- Testler: `tests/test_rankit_hist_import.py` (9).
- Admin "Add a match": katalog kapsamı dışındaki tek bir maçı (ör. 2004-05 Rockets 81-80 Spurs, Throwback Thursday) ekleyen KALICI yol. `POST /api/rankit/admin/import-match` (`api/rankit_import.py`) + RankItSyncPanel'de form. Elle girilir ya da Sofascore olay kimliğiyle çekilir (elle alan sağlayıcının üstüne yazar); Sofascore yanıt vermezse 502 ve "elle gir" mesajı. `dry_run` hiçbir şey yazmaz, maçın İstanbul / Houston / New York'ta hangi tarihle görüneceğini döner.
- Kadro (oynayan oyuncular) girilirse POTM / respect açılır: kadro `rankit_match_lineup_players`'a, oyuncu kimliğiyle yazılır.
- `rankit_matches.date_only`: başlama saati bilinmeyen eski maçlar yalnız tarihle gösterilir. `starts_at` öğlen UTC'ye sabitlenir, arayüz UTC takvim gününü yazar; ABD akşam maçı Türkiye'de ertesi güne kaymaz, uydurma saat de çıkmaz. API maç nesnesine `date_only` alanı eklendi.
- Testler: `tests/test_rankit_import.py` (17), `frontend/tests/import-match-body.test.mjs`, `format-when.test.mjs` (saat dilimi).

### Düzeltildi
- POTM / respect seçicisi basketbol ve elle eklenen maçlarda hiç açılmıyordu (kök neden: arayüz yalnız FotMob `lineups`'ından oyuncu seçiyordu; kadro yoksa API sezon kadrosunu kabul ederken arayüz seçiciyi gizliyordu, üstelik sebebini söylemiyordu). `GET /matches/{id}` artık `players_state` (`lineup` / `roster` / `none`) ve oyuncularda `team_id` döner; arayüz kadro yoksa sezon kadrosundan seçtirir, hiç oyuncu yoksa nedenini yazar (boş ekran yok). Testler: `tests/test_rankit_potm_state.py`, `played-players.test.mjs`.
- Takım adıyla aranınca geçmiş maçlar çıkmıyordu. İki ayrı sebep:
  - Web "All {takım} matches" `match_sort=hottest` ile arıyordu. Isı yalnızca 20+ puanlı maçlarda dolu, geri kalanı NULL ve eşit; eşitlik `starts_at DESC` ile bozulduğu için en uzak gelecek maçlar başa geçip ilk 20'yi dolduruyordu. Eşitlikte artık şimdiye yakınlık (iki yanda da maç kalır); puanlı maçlar yine önde.
  - Takım ve oyuncu sayfası `ORDER BY starts_at DESC LIMIT 30` kullanıyordu: sezon fikstürü mayısa uzadığı için 30 satırın hepsi oynanmamış maçtı. `matches` artık SON OYNANANLAR (yeniden eskiye), yeni `upcoming_matches` SIRADAKİLER (canlı önde, yakından uzağa). Telefon ve web takım/oyuncu ekranına "Upcoming" bölümü eklendi.
  - Telefondaki varsayılan arama sıralaması (şimdiye yakınlık) zaten iki yanı da gösteriyordu; testle sabitlendi.
- Elle eklenen maç, senkronlu katalog varken aramada görünmezdi (`/search`, Home, Discover `provider IS NOT NULL` süzer). Import hiçbir zaman provider'ı boş bırakmaz: elle `manual`, Sofascore `sofascore`.


## v2.1.0 — 2026-12-06 (main'e çıktı)

### Eklendi
- `rankit` branch'i `main`'den (2a00b92, v2.3.0 sonrası) açıldı.
- Bu CHANGELOG.md dosyası eklendi.
- Ölçekleme planı taslağı: `frontend/src/rankit/product/scaling-plan.md` (20 referans telefon, boyut sınıfları, Faz 0–6; kod değişikliği yok).
- `rankit-tokens.css`: tek kaynaklı güvenli alan tokenları (`--ri-safe-*`).
- Yazı tokenları (`--ri-fs-*`, DESIGN.md'nin beş rolü), boşluk ve kabuk tokenları (`--ri-space-*`, `--ri-header-h`, `--ri-nav-h`).
- `scripts/rankit-zoom-check.cjs`: %100/%130 yazı ölçeğinde ekran görüntüsü + taşma raporu.
- `tests/css-units.mjs`: CSS boyut testlerini birimden bağımsız yapan yardımcı.

### Düzeltildi
- Mobil: header status bar ile, alt nav gesture bar ile çakışıyordu (Honor 600'de görüldü). `viewport-fit=cover` + kök `.rankit-app` güvenli alan payı; tam ekran katmanlar kendi payını alıyor.
- Mobil: bildirimler, raf ve üye sayfası status bar payı almıyordu.
- Mobil (%130 yazı): header marka satırı butonlara taşıyordu; Rank sheet başlığı kapatma butonunun altına giriyordu.

### Düzeltildi (CI)
- Site derlemesinde `viewport-fit=cover` vardı, CI `check-build.mjs site` kırmızıydı (site mobil
  Safari'de çentiğe taşmasın diye yasak). `index.html`'den çıkarıldı; mobil paketlere (sideload /
  store) `vite.config.js` mobileViewport eklentisi zaten ekliyor — üç kanal da kontrolden geçiyor.

### Değişti
- Android: sistem yazı boyutuna %130'a kadar uyuluyor, üstü sınırlanıyor (`MainActivity` textZoom).
- Mobil yazı boyutları px → rem (telefon stylesheet'leri + satır içi stiller, MatchCard hariç). %100'de görünüm birebir aynı, sistem yazı boyutu büyüyünce kutular da büyür.
- Ölçekleme planı kararlarla güncellendi (iOS var, Fold iç ekranı web'e yakın).
