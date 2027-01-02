# CHANGELOG — `games` branch (changelogs/games.md)

Kapsam: Games — günlük oyunlar (Higher/Lower, Chemistry Puzzle, Daily Player, Deal or Dunk) ve ortak arcade
altyapısı (api/arcade.py, src/arcade/, frontend/src/pages/daily/, `arcade_runs` tablosu).

Bu dosya `games` branch'indeki güncelleme notlarını tutar. Her commit, aynı notları commit mesajında da taşır.
`main`'e sürüm PR'ı açılırken "Yayınlanmamış" bölümü yeni bir sürüm başlığına (tarih + sürüm) taşınır.

Format: her giriş **Eklendi / Değişti / Düzeltildi / Kaldırıldı** başlıkları altında.

## [Yayınlanmamış]

## v2.20.0 — 2027-01-02 (main'e çıktı)

### Değişti
- **Marka rehberi 2.0 — oyun alanı** (yalnız oyun dosyaları; index.css/kabuk değişmedi): "sen" fuşya (`--you`/`--you-text`), "rakip" turkuaz (`--opp`); koltuk/rakip renkleri `sport-theme.css`te tek yerde, avatar yazısı `-ink`ten. B notu artık rakip rengini ödünç almıyor (`--sb-grade-b`). `--sb-good/bad` #4ADE80/#F87171. Altın dolgu üstü yazı `var(--on-accent)`.
- Günlük oyun sayfa başlıkları sitenin `.pa-h1` stiline (Rajdhani 700, büyük harf, 54/34 px). Köşeler: kontrol 4, panel 6; hap/2–3 px'ler 4. Kart dışı 12 px altı yazılar 12; dokunma alanları 44. Franchise açılışında tek dolu altın düğme (ilk açık mod), ötekiler altın çerçeveli (`.ax-btn.outline`).
- **Mono denetimi + küçük yazılar (2. tur):** JetBrains Mono yalnız etiket/sayı/kod/tarihte kaldı; cümle, düğme ve durum metinleri (tagchip, g-status, vs-status, oda dönemi, mod meta, conn-pill, lb-modes, gs-hint) Outfit'e alındı. LineupGame.jsx eski grileri rehber renklerine (#A8A8B2/#8A8A94/#F2F2F4); leaderboard 11 px → 12, mod düğmesi 44. Franchise açılışında bölüm başlığı boşluğu.
- Arayüzdeki emojiler (👑 ★ 🔒 ve ödül satırı 🏅🌟⭐🛡🔥🏆) çizgi simgeye çevrildi; ödül metinleri emojisiz (engineText eşleşmesi eski emojili metni de kabul eder, TR/EN i18n birlikte). Paylaşım metni emojileri ve oyuncu kartı aynen kaldı. GameIcons çizgi 1,5.

## v2.8.0 — 2026-12-19 (main'e çıktı)

### Eklendi
- **Card Duel — yeni kart düellosu** (`/basketball/game/duel`, menüde Play altında). Gerçek oyuncu kartlarıyla (OFF/DEF/CHEM
  statüleri persantilden, nadirlik çerçevesi, modifier rozetleri) maaş tavanı altında 12 kartlık deste kur; 4 çeyrek boyunca her
  çeyrek gizli beşli + taktik seç (aynı anda açılır), sonra sırayla savunma eşleşmesi yap. Sunucu-otoriter, tohumlu maç motoru.
  Modlar:
  - **Vs AI** — 3 zorluk (Easy / Medium / Hard), 5 hazır deste, deste kurucu.
  - **Play a friend** — 5 haneli kodla özel oda / davet bağlantısı; hamle süresi 30 sn (dolunca AI oynar), kopan oyuncunun yerine AI.
  - **Ranked** — girişli 1v1, Elo derecesi (mevsim = takvim çeyreği), puana yakın rakiple eşleştirme, liderlik tablosu.
  - **Cup** — 3–4 kişilik oda turnuvası (yarı final + final); elenenler izleyici olarak maçı görür.
  - **Daily** — herkese aynı 40 kartlık havuz ve aynı rakip; günde tek deneme, en büyük sayı farkı kazanır.
  - **History** — gerçek şampiyon kadrolarına karşı 10 basamaklı merdiven ("Chicago '96" gibi yalnız şehir + sezon; logo yok).
  Takım kimlikleri uydurma (ad + rozet); gerçek NBA takım adı/logosu kullanılmaz, oyuncu adları gerçek.

## v2.7.18 — 2026-12-14 (main'e çıktı)

### Eklendi
- **Cap Space — yeni bağımsız günlük oyun** (`/basketball/game/cap-space`, menüde Daily games altında). 5 maaş bandı (bench/rotation/starter/star/superstar) × 5 kart = günlük 25 kartlık tahta; oyuncu pozisyon şartı olmadan SERBEST 5 kart seçer, bütçeyi aşamaz. Puan: Big Games maç motoru, günün sabit "ev sahibi" beşlisine karşı 20 tohum ortalaması → 0–100. Günde tek gönderim (girişlide kullanıcı, misafirde imzalı çerez + IP tavanı), liderlik tablosu, paylaşım metni ("Cap Space · 87/100 · spent $61 of $64" + bant emojileri).
- API: `/api/arcade/capspace/today|submit|leaderboard`. Ev sahibi beşlisi, puan aralığı ve stratejiler gönderimden ÖNCE hiçbir yanıtta yok; sonuçta ev sahibi beşli, fark ve strateji karşılaştırması ("Stack the stars" / "One star + depth" / "Balanced") açılır. Girişli sonuçlar `arcade_runs`'a (`game=cap-space`) da yazılır, genel `/leaderboard?game=cap-space` çalışır.
- Tahta + puan aralığı gün başına bir kez AYRI SÜREÇTE hesaplanır (3–40 sn, GIL tutmasın), `capspace_days` tablosuna kalıcı yazılır; ilk istekte bloklamaz (`ready:false`, sayfa "Building today's board…" gösterip yoklar), açılışta `warm()` ile ve her gün yarının tahtası önceden ısıtılır. Yeni tablolar: `capspace_days`, `capspace_entries`.
- Frontend: `pages/daily/CapSpace.jsx` — bant bant 25 kart (PlayerCard xs, fiyat rozeti, HÜC/SAV/CHM), yapışkan bütçe çubuğu, seç/bırak, "Lock in my five" → skor, ev sahibine karşı fark, strateji çubukları, paylaş. Kart kutusunun gerçek genişliğine uyar (container query); 390'da 3 sütun. Menü ikonu `capspace`, breadcrumb, DailyGamesStrip kartı, i18n `nav.cap_space`.
- Motor (`src/arcade/cards.py`, `match.py`, `match_ai.py`, `capspace.py` + 3 motor test dosyası) Big Games'ten dosya düzeyinde alındı (parça çıkışı; big-games 52da472 + 6028433 + b7fdf08 motor sürümü) ve burada DEĞİŞTİRİLMEDİ; değişiklik isteği Big Games planlayıcısına gider.
- Testler: `tests/test_arcade_capspace_api.py` (7: bloklamama, sızıntı yok, kalıcılık, tek gönderim, doğrulama, misafir çerezi/IP tavanı, yarın ısınma), `frontend/tests/cap-space.test.mjs` (5).

## v2.7.1 — 2026-12-12 (main'e çıktı)

### Düzeltildi
- **Predictions › kendi listen (MVP / All-Star / All-NBA) slot ve kart yerleşimi.** Kart sabit xs ölçeğinde (129px) çiziliyor, slot ise 92px'ti: kartlar slottan taşıyor, komşu kartların üstüne biniyor ve sıra numarası/× düğmesi kartın üstünde kayboluyordu (1440'ta MVP satırı kırpılıyor, mobilde kart slotun sağına taşıyor). Şimdi kart slotun gerçek genişliğine (container query) uyuyor; ızgara en az 112px sütun, boş ve dolu slot aynı boyutta (yerleşince boyut zıplamıyor), sıra numarası kartın sol üstüne, × köşeye taşındı ve rating rozetini kapatmıyor. 1440/1280/1024/768/390'da MVP, All-Star ve All-NBA ile slot↔slot takas ve havuza bırakma doğrulandı. PlayerCard'ın Players/Compare/Profil varsayılanı değişmedi (yalnızca `.pl-slot` içi). Paylaşılan/topluluk liste görünümü aynı slot sınıfını kullandığı için o da düzeldi.

### Değişti
- **Guess, Predictions'ın içine taşındı ("Season picks").** Yeni adres `/basketball/game/predictions/guess` ve `/predictions/guess/:roomId`; sol menüde "Play" altındaki ayrı Guess öğesi kalktı, Predictions grubunda "Season picks" olarak görünür (tek-aktif-öğe kuralı `exclude` ile korunur, breadcrumb "Games › Predictions › Season picks"). Predictions sayfasına Season picks bağlantısı eklendi; Home ve About metinleri güncellendi.
- Eski `/basketball/guess` ve `/basketball/guess/:roomId` yeni yere yönlendirir (oda kimliği, query ve hash korunur); paylaşılmış oda linkleri ve `pa-guess-2026-27-v2` / `pa-guess-keys-v1` localStorage verisi bozulmaz. `api/guess.py` değişmedi.
- Testler: `frontend/tests/guess-move.test.mjs` (menü, tek aktif öğe, breadcrumb, yönlendirme, localStorage anahtarları).

## v2.7.0 — 2026-12-12 (main'e çıktı)

- **Test düzeltmesi (WS aralıklı takılma kök nedeni):** bağlamsız `TestClient` her WebSocket/istek için AYRI olay döngüsü açar; iki WS arasındaki yayın döngüler-arası kalır ve alıcı uyanmayabilir → `test_ws_lobby_to_reveal_without_early_leak` tam suitte aralıklı asılıyordu (watchdog `TimeoutError` ile yakaladı). WS testleri artık tek paylaşımlı döngüde (`with TestClient(app)`), üretimdeki gibi. Ürün kodunda hata yok. Tam suite: 944 passed, 19 skipped.

- **Daily Player veri kapsamı:** boy ipucu yalnız 2013-14+ sezonlarda vardı (havuzun ~yarısı "no data"). `src/fetch_bref_heights.py` B-Ref oyuncu dizininden (`/players/{harf}/`, 3 sn crawl-delay, 25 sayfa, tek seferlik) boy/kariyer yıllarını çeker → `data/bref_player_heights.parquet` (depoya girer, `.gitignore` istisnası). `build_records(frames, heights)` sezon dosyasında boy yoksa oyuncuyu aksansız ad + peak sezonun B-Ref yılının kariyer aralığına düşmesiyle eşler; aynı adlı iki farklı boy varsa uydurmaz (boş). Gerçek veride boşsuz boy: 1625 kayıttan 853 → 33 boş; tanınır (cevap havuzu) 214 oyuncunun 100'ü → 0. Sezon dosyasındaki boy her zaman önceliklidir. Modifier hâlâ yalnız 2013+ (tarihsel veride izleme/hustle yok; kasıtlı, "no data" gösterilir).
- **Soğuk önbellek ısıtma:** `api/arcade.py::warm()` sunucu açılışında arka planda Daily Player kayıtlarını, Higher/Lower havuzunu ve Deal havuzunu önhesaplar (ilk istek ~4 sn gecikmesi); açılış logunda süreler.

- **Deal or Dunk — misafir günlük tek oturum:** misafir localStorage'ı silince günlük tahtayı tekrar oynayabiliyordu. Artık sunucu misafire imzalı, httpOnly çerez (`pa_gid`) verir; günlük oturum (cihaz çerezi, oyun, gün) için tekildir (`ux_deal_daily_guest`). Çerez duruyorsa localStorage silinse de aynı oturuma döner: devam eden oyun kaldığı yerden sürer, biten oyun aynı sonuçla `played: true` döner. Çerezi de silen için IP özeti (`ip_hash`, ham IP saklanmaz) tavanı: aynı ağdan günde en çok 3 farklı misafir günlük oturumu, sonrası 429 ("Sign in to play your own"). Pratik mod ve girişli akış değişmedi. Bilinen sınır: çerez + IP değiştiren (VPN) kararlı biri hâlâ yeniden oynayabilir; asıl çözüm giriş. Testler: `tests/test_arcade_deal.py`.

- **Online modlarda bağlantı rozeti:** istemci 5 sn'de bir `ping` (kalp atışı) yollar; sunucu ping atan ama 15 sn susan oyuncuyu TCP kopmasını beklemeden "offline" gösterir, geri dönünce (ilk mesajda) kendiliğinden kalkar. Kendi bağlantın kopunca lobide ve oyun sırasında sarı "You're offline — reconnecting to the room…" şeridi; rakipte adın yanında "offline · reconnecting…" rozeti (Race/Duel/Showdown/Draft). Yeniden bağlanma penceresi 60 sn → 180 sn (deploy sonrası oda kurtarma). Ping atmayan eski istemciler bayatlamaz.

- **Oda kalıcılığı (Race/Duel/Showdown/Draft):** odalar her deploy'da kaybolmuyor. Oda durumu `arcade_room_state` tablosuna yazılıyor (token'lar + gizli sürücü verisi dahil, yalnız sunucu içi, hiçbir endpoint dönmez; oda silinince satır da silinir), açılışta ilk istekte geri yükleniyor. Süreler göreli saklanıp yeni saate taşınır (süreli turlara en az 20 sn pay), `dp_duel` `solved_at` yeniden tabanlanır, Draft'ın affinity matrisi tohumdan yeniden üretilir. İstemci aynı token ile WS'e dönünce tahta geri gelir (rakip görünümleri/gizli alan kuralı değişmedi). 30 dk'dan eski, bozuk ya da bilinmeyen kayıt atlanır. Bilinen sınır: tek süreç varsayımı (çok-instance değil); deploy ile iptal olan oyun içi mesajlar kaybolur. Testler: `tests/test_arcade_room_persistence.py`.

- **N1 — Daily Player token nonce'u:** tahmin token'ı artık tek kullanımlık nonce taşıyor (`dp_nonces` tablosu, atomik DELETE ile tüketilir, kullanılmayanlar 2 gün sonra temizlenir). Eski token'ı tekrar göndererek fazladan tahmin almak 409 döner; geçersiz tahmin (bilinmeyen/tekrar oyuncu) token'ı yakmaz. Nonce'suz (deploy öncesi) token bir kez geçer ve nonce'lu token ile değişir. Bilinen sınır: `/daily/start` yeniden çağrılarak taze 8 tahmin alınabilir (misafir kimliği olmadan engellenemez; girişli kullanıcının kaydı değişmez).

- **Test sağlamlaştırma:** `tests/test_arcade_rooms.py` WS testleri artık 30 sn watchdog'u altında (SIGALRM + tekrarlayan zamanlayıcı; Starlette TestClient `receive()` zaman aşımsız bloklar). `test_ws_lobby_to_reveal_without_early_leak` bir ortamda takılırsa asılı kalmaz, `TimeoutError` ile düşer (atlanmaz). Watchdog'un kendisi `test_ws_watchdog_breaks_a_stuck_receive` ile test edilir.

## v2.6.3 — 2026-12-09 (main'e çıktı)

- **Düzeltme — Daily Player isim önerileri:** öneri listesi `top: 88px` ile sabitlenmişti (Duel'de alanın çok altına/Guess düğmesinin üstüne düşüyordu); artık alanı saran `.dp-combo` içinde `top: 100%`. Tek harfte de öneri çıkar (`/daily/players?q=l` → önek/kelime başı eşleşmesi, en çok 8; 2+ harfte içerme eşleşmesi aynen). Test: `test_search_is_accent_insensitive...`, `arcade.test.mjs`.

- **Games QA turu (canlı v2.6.0 bulguları):**
  - Menü: Lineup Builder tüm oyun sayfalarında da aktif görünüyordu (`exclude` isActive'e iletilmiyordu) → Sidebar + MobileDrawer düzeltildi, tek aktif öğe; her oyuna ayrı ikon (Higher/Lower, Chemistry, Daily Player, Deal or Dunk, Predictions).
  - Breadcrumb: "Predictions / Predictions" → "Predictions", "Predictions / My lists | Community | Shared list".
  - Oyun kartlarında sezon etiketi (Higher/Lower, Deal, Daily Player cevabı, Chemistry + Draft): kart `card.SEASON` taşır, PlayerCard `interactive=false` iken gösterir (`hidden` içinde "season" maskeler); Players/Compare/Profil varsayılanı değişmedi. Küçük kartlarda "gp"/ad/meta yazıları okunur taban boyuta çekildi.
  - Chemistry bulmacası: 10 oyuncuda ≥4 arketip ve ≥3 pozisyon şartı (tohumlu yeniden deneme; canlıda 8/10 Engine-SG idi) + sağda "Your five" paneli.
  - Predictions: MVP merdiveninde küçük kart + "Race at a glance" yan paneli; ilk gün hareket kolonu ("-") gizli; mobil Mine sekmeleri tek satır, slot ızgarası 3 sütun.
  - Dead space: oyun sayfası genişliği 880 → 1120px, Higher/Lower kartları masaüstünde büyük, Daily Player'a "nasıl okunur" paneli.
  - Sync: `src/build_season.py` artık `team_standings` dosyasını da üretir (best-effort; Predictions takım-galibiyet ağırlığı + konferans için).

- **M4 Deal or Dunk Showdown:** Deal or Dunk sayfasında "Showdown" sekmesi — 2–4 kişi aynı 26 kutuluk tahtayı eşzamanlı ve ayrı ayrı oynar (sunucu-otoriter; kapalı kutu değeri hiçbir görünümde yok). Rakipler yalnızca ilerlemeyi (faz/tur/açılan kutu sayısı/bitirdi mi) görür; herkes bitince ya da 8 dk dolunca (kalanlar otomatik oynatılır) herkesin son oyuncusu, değeri, yolu ve skoru açılır; en yüksek skor kazanır, eşitlik paylaşılır. Oda oyunu adı: `deal-showdown` (`src/arcade/deal_showdown.py`).
- **Düzeltme:** M3 Duel'in `.dd-grid` CSS sınıfı Deal tahtasıyla çakışıyordu → `.du-grid` olarak yeniden adlandırıldı (Deal kutu ızgarası eski haline döndü).

- **M3 Daily Player Duel:** Daily Player sayfasında "Duel" sekmesi — 2–4 kişi aynı gizli oyuncuyu ayrı ayrı arar (8 tahmin, toplam 4 dk). Kendi tahminlerin tam geri bildirimle, rakiplerinki yalnızca renk ızgarası olarak görünür (ad/değer/ok yok). Çözen = 9 − tahmin sayısı puan, eşitlikte önce çözen kazanır; ilk çözümden sonra kalanlara 20 sn. Cevap kartı oyun bitene dek hiçbir görünümde yok. Oda oyunu adı: `daily-duel` (`src/arcade/dp_duel.py`).

- **M2 Higher/Lower Race:** Higher/Lower sayfasında "Race" sekmesi — 2–4 kişi aynı 10 turluk zinciri aynı anda oynar (12 sn/tur). Doğru = 100 puan + hız bonusu (en çok 50). Başkalarının seçimi ve doğru cevap/değerler tur açılana dek istemciye gitmez; süre ve puan sunucuda. Bağlantısız oyuncu turu bekletmez. Oda oyunu adı: `hl-race` (`src/arcade/hl_race.py`).

## v2.6.1 — 2026-12-08 (main'e çıktı)

### Düzeltildi
- Oyun sayfaları kaymıyordu (kabuk `<main>` overflow-hidden): `arcade.css`'e `main.pa-grid:has(> .ax) { overflow-y: auto; }`. Sürüm branch'inde yapıldı.

## v2.6.0 — 2026-12-08 (main'e çıktı)

### Eklendi
- **Predictions — kendi listelerin:** MVP top 10, All-Star (Doğu/Batı 2×12), All-NBA (3×5) listeni kur (`/basketball/game/predictions/mine/:kind`). Masaüstünde oyuncu havuzundan (arama + pozisyon/arketip/takım filtresi) slotlara sürükle-bırak, slotlar arası yer değiştirme, havuza geri bırakma; mobilde sürükleme yok — slota dokun → arama sayfası → seç; klavyeyle slotta Enter. Girişli kullanıcı kaydeder (`user_predictions`), paylaşım linki (`/predictions/list/:userId/:kind`), Primary Arch ile örtüşme skoru, topluluk konsensüsü (`/predictions/community/:kind`). API: `/api/prediction-lists/{pool|mine|shared|consensus}`; aynı oyuncu iki slotta olamaz, slot sayısı ve All-Star konferansı sunucuda doğrulanır.

- **Predictions (veri destekli):** `/basketball/game/predictions` — MVP Ladder (top 10, günlük snapshot ile ▲/▼), All-Star (Doğu/Batı, 2 guard + 3 forvet + 7 yedek), All-NBA 1./2./3. takım, DPOY/ROY/6MOY/MIP mini merdivenleri. Skor ağırlıkları tek dosyada (`config/predictions.py`); 65 maç kuralı sabit eşik değil, "kalan maçla ulaşılabilir mi" projeksiyonu; havuz eşikleri takımların oynadığı maça göre ölçeklenir. Endpoint'ler `/api/predictions/{mvp|all-star|all-nba|awards}`, günlük cache.

## v2.5.2 — 2026-12-08 (main'e çıktı)

### Değişti — Oyunlarda gerçek PlayerCard
- PlayerCard ölçeklenebilir ve oyun moduna açıldı (varsayılanlar aynı — Players/Compare/PlayerProfile kart ekran görüntüleri öncesi/sonrası piksel-eşit): `size` ("xs" | "sm" | "md" varsayılan | "lg", gerçek yerleşim ölçeği `--pcs`, transform değil), `interactive={false}` (link/expand/tilt yok, tıklama yalnızca `onClick`, klavye Enter/Space), `selected`, `disabled`, `hidden` (true veya alan listesi: name, photo, arch, rating, pts, reb, ast, team, toppct — gizli alanın verisi DOM'a hiç yazılmaz).
- Higher/Lower (sm, yan yana telefonda da sığar), Chemistry (xs havuz + sonuçta iki beşli), Daily Player (cevap kartı lg, oyun sürerken "?" kart), Deal or Dunk sıfırdan: 26 kutu xs kart, banker teklifi / son kart lg, Lineup beşlisi sm kartlar. Oyuna özel sahte kart bileşenleri silindi.
- API: kartlar `card` alanı (PlayerCard şekli) taşır; sorulan/gizli alan ASLA gönderilmez: HL'de sorulan metrik (overall_score / PTS), Chemistry'de overall_score hiç, Deal'da kapalı/kendi kutunun overall_score'u (değeri belirler), Daily Player'da cevap kartı yalnızca oyun bitince.
- Chemistry donma düzeltmesinin games kopyası (yeniden-giriş koruması) main'deki yapısal düzeltme lehine bırakıldı; regresyon testi ona uyarlandı.

## v2.5.0 — 2026-12-08 (main'e çıktı)

### Eklendi
- **Deal or Dunk — Classic** (`/basketball/game/deal`): 26 kutu, her birinde bir oyuncu-sezon (arketip rozeti açık,
  değer gizli); değer overall persantilinden 1-1000 eğriyle (`1 + 999·pct^4`: birkaç yıldız çok değerli, çoğu düşük)
  ve kutular tabakalı seçilir (1 süper yıldız, 2 yüksek, 4 iyi, 8 orta, 11 düşük). Biri senin kutun; turlar 6,5,4,3,2,
  1,1,1,1. Her turdan sonra banker somut bir oyuncu-sezon teklif eder (değeri ≈ kalan kutuların beklenen değeri ×
  tur katsayısı, 0.35 → 0.95): "The Banker offers 1996-97 Dennis Rodman (Anchor) — Deal or Dunk?". Deal oyunu bitirir
  ve kutuyu açar, Dunk devam eder; son iki kutuda Swap / Keep. Skor = elindeki oyuncunun değeri. Sunucu durumlu:
  yeni `deal_sessions` tablosu (init_db ile otomatik), kapalı kutu değerleri hiçbir yanıtta yok, bitince tüm tahta
  açılır; girişli günlük oyun tek oturum (devam edilir, bitince tekrar oynanmaz). Günlük + Practice, liderlik tablosu,
  paylaşım `Deal or Dunk · took the deal in round 5 · 742 pts`.
  API: `POST /api/arcade/deal/start|act`, `GET /api/arcade/deal/state`.
- **Deal or Dunk — Lineup modu** (`/basketball/game/deal`, "Lineup" sekmesi): 5 kısa tur (PG, SG, SF, PF, C); her turda
  o pozisyondan 10 kutu (tur planı 3,2,1,1,1, pozisyon içi persantile göre tabakalı seçim), aynı banker mantığı
  (teklif aynı pozisyondan). Her tur sonunda o turun tahtası açılır, "Next position" ile devam. Final skor = elde
  kalan 5 oyuncunun lineup uyum skoru (Chemistry ile aynı `_lineup_role_score` motoru, ×100) — toplam değer DEĞİL;
  ekranda "yalnızca değer kovalamak kaybettirebilir" uyarısı sürekli görünür. Sonuçta "par" (bu kutulardan 300
  rastgele lineup'ın medyanı) gösterilir. Günlük Lineup, günün Classic oyunu bitince açılır (girişlide sunucu 409
  ile zorlar, misafirde yalnız arayüz). Ayrı liderlik tablosu/kayıt (`deal-lineup`), paylaşım
  `Deal or Dunk Lineup · 87.4 lineup score · par 79.1`.
  API: `deal/start` artık `variant` (classic|lineup) alır, `deal/act` yeni `next` eylemini bilir.

## v2.4.0 — 2026-12-07 (main'e çıktı)

### Eklendi
- **Chemistry Puzzle** (`/basketball/game/chemistry`, commit 0eb82e2): günlük 10 oyuncu, en uyumlu beşliyi seç.
  Günlük = güncel NBA sezonu (ampirik affinity ile), Practice = tohumdan tarihsel sezon. Sunucu C(10,5)=252
  kombinasyonu puanlar; sonuç ekranı senin beşlin vs en iyi beşli, uyan/çakışan arketip çiftleri, paylaşım metni.
  API: `GET /api/arcade/chem/puzzle`, `POST /api/arcade/chem/submit`.
- **Daily Player** (`/basketball/game/daily-player`): günün gizli oyuncusunu 8 tahminde bul. Cevap havuzu tanınır
  oyuncular (1983+; kendi sezonunun üst %10 overall'ı, overall >= 0.62, 3+ uygun sezon; ~214 oyuncu), peak sezonla
  temsil. Ad otomatik tamamlama TÜM oyuncularda, aksansız. 7 sütun geri bildirimi: arketip, modifier, on yıl, takım,
  pozisyon, boy, peak overall (yeşil/sarı/gri + ok). Cevap yalnızca doğru bilince ya da 8. yanlışta açılır; tahmin
  geçmişi imzalı token'da (HMAC, `JWT_SECRET`) taşınır. Puan n. tahminde 9-n, bilemezse 0; paylaşım ad içermeyen emoji
  ızgarası. Günlük tek kayıt + Practice, misafir localStorage + seri.
  API: `GET /api/arcade/daily/players|start`, `POST /api/arcade/daily/guess`.

### Değişti
- **Chemistry skoru min-max normalize**: puan artık günün 252 beşlisi içinde en kötü = 0, en iyi = 100
  (önceden "en iyinin %'si": ham motor skorları dar aralıkta olduğu için rastgele beşli bile ~%75-90 alıyordu ve oyun
  ayırt etmiyordu). Paylaşım metni (`Chemistry 94% 🧪 · 5/5 archetypes`) ve liderlik tablosu normalize skoru
  kullanır; yanıtta ham oran `raw_pct` olarak kalır. Bu commit'ten önce kaydedilmiş günlük sonuçlar eski ölçekte.

### Bilinen eksik
- Deal or Dunk: misafirin günlük oyunu yalnızca localStorage'daki oturum kimliğiyle sürer; kimlik silinirse aynı günün
  tahtası yeniden oynanabilir (liderlik tablosu yalnız girişlilere yazar, onlarda sunucu tek oturum zorlar).
  Lineup: skorlar dar aralıkta (lineup uyumu ~70-90), bu yüzden "par" ile birlikte gösterilir; min-max normalizasyon
  10^5 kombinasyonu puanlamayı gerektirdiğinden yapılmadı.
- Daily Player: boy ve modifier yalnızca 2013-14+ sezon dosyalarında var; peak sezonu 2013 öncesi olan oyuncularda
  (havuzun ~%50'si boy, ~%67'si modifier) bu iki sütun "no data" çıkar. Eski token tekrar kullanılarak ek tahmin
  denenebilir (sunucu durumsuz). İlk istek soğuk kayıt kurulumu nedeniyle ~4 sn.

### Chemistry canlı donma düzeltmesi (games kopyası; main yapısal düzeltmesi v2.5.0 ile çıktı)
- Chemistry (günlük) ilk istekte dakikalarca sürüp 524/500 veriyordu: `_blended_affinity_matrix` → `_load_lineups_with_archs` → `_load_real_lineups` → `_affinity_or_none` döngüsü (RecursionError `except` içinde yutuluyordu, her seviye tekrar çalışıyordu). Yeniden-giriş koruması + sonucun önbelleğe alınması eklendi; soğuk ilk istek ~2.5 sn, sonrası anlık. Etkilediği diğer yerler: Deal Lineup, Lineups sayfası, /api/affinity (hepsi aynı fonksiyon).

### Oyunlarda gerçek PlayerCard (v2.5.2 ile çıktı)
- PlayerCard ölçeklenebilir ve oyun moduna açıldı (varsayılanlar aynı — Players/Compare/PlayerProfile kart ekran görüntüleri öncesi/sonrası piksel-eşit): `size` ("xs" | "sm" | "md" varsayılan | "lg", gerçek yerleşim ölçeği `--pcs`, transform değil), `interactive={false}` (link/expand/tilt yok, tıklama yalnızca `onClick`, klavye Enter/Space), `selected`, `disabled`, `hidden` (true veya alan listesi: name, photo, arch, rating, pts, reb, ast, team, toppct — gizli alanın verisi DOM'a hiç yazılmaz).
- Higher/Lower (sm, yan yana telefonda da sığar), Chemistry (xs havuz + sonuçta iki beşli), Daily Player (cevap kartı lg, oyun sürerken "?" kart), Deal or Dunk sıfırdan: 26 kutu xs kart, banker teklifi / son kart lg, Lineup beşlisi sm kartlar. Oyuna özel sahte kart bileşenleri silindi.
- API: kartlar `card` alanı (PlayerCard şekli) taşır; sorulan/gizli alan ASLA gönderilmez: HL'de sorulan metrik (overall_score / PTS), Chemistry'de overall_score hiç, Deal'da kapalı/kendi kutunun overall_score'u (değeri belirler), Daily Player'da cevap kartı yalnızca oyun bitince.

### Eklendi — M0 çok oyunculu oda altyapısı (v2.6.0 ile çıktı)
- Sunucu-otoriter oda motoru (`src/arcade/rooms.py`, saf Python): lobby → playing → round_reveal → finished; 2–4 oyuncu, host başlatır, hazır kontrolü, misafir takma adı (temizlenir, odada tekil), sunucu saatiyle tur süresi, 60 sn aynı token ile yeniden bağlanma, host devri, 30 dk boşta temizlik, oda tavanı (300), token başına mesaj hız sınırı. İstemciye her zaman OYUNCUYA ÖZEL görünüm gider (token ve gizli sürücü verisi yok). Oyunlar `Driver` arayüzüyle takılır (M1-M4).
- API (`api/arcade_rooms.py`): `POST /api/arcade/rooms`, `POST /rooms/{kod}/join`, `GET /rooms/{kod}` (önizleme, token yok), WebSocket `/api/arcade/ws/{kod}?token=`. Oda özeti `arcade_rooms` tablosuna (token/gizli veri yok); açılışta bitmemiş odalar `abandoned`. HTTP hız sınırı WebSocket'i etkilemez (test var).
- Frontend: `hooks/useRoom.js` (otomatik yeniden bağlanma), `lib/rooms.js`, `RoomLobby.jsx` (oda kur/katıl, davet bağlantısı `?room=KOD`, hazır/başlat). Vite dev proxy'sine `/api` için `ws: true` eklendi.
- Henüz oynanabilir oyun yok: lobi "coming soon" gösterir; sürücüler M1'de (Chemistry Draft).

### Eklendi — M1 Chemistry Draft (v2.6.0 ile çıktı)
- Chemistry sayfasında yeni "Multiplayer" sekmesi: 2–4 oyuncu, havuz N×5+4 oyuncu (tek sezon), yılan draft (1..N, N..1…), her seçim 20 sn; süre dolarsa ya da sıradaki oyuncu 3 sn'den uzun bağlantısızsa sunucu en iyi kalan oyuncuyu (overall) otomatik seçer. Davet bağlantısı (`?room=KOD`) sekmeyi doğrudan açar.
- Kazanan: her takımın `lineup_score`'u (lineup-compat formülü); skorlar havuzdan tohumlu 300 rastgele beşli + final takımları üzerinde min-max normalize (0–100), en yüksek ham skor kazanır (eşitlik paylaşılır). Sonuç ekranında herkesin beşlisi kart olarak, çift notlarıyla; sonuç yalnızca draft bitince gönderilir, havuz görünümünde skor yok.
- Sürücü: `src/arcade/draft.py` (rooms.Driver), `api/arcade_rooms.py`'de `chemistry-draft` olarak kayıtlı. Testler: `tests/test_arcade_draft.py` (8).
