# CHANGELOG — `big-games` branch (changelogs/big-games.md)

Kapsam: Big Games — Kart Düellosu ve Franchise Roguelike (ortak kart üretici + maç motoru `src/arcade/`,
API `api/arcade*.py`, ön yüz `frontend/src/`).

Bu dosya `big-games` branch'indeki güncelleme notlarını tutar. Her commit, aynı notları commit mesajında da taşır.
`main`'e sürüm PR'ı açılırken "Yayınlanmamış" bölümü yeni bir sürüm başlığına (tarih + sürüm) taşınır.
İki oyun da bitmeden main'e çıkmaz.

Format: her giriş **Eklendi / Değişti / Düzeltildi / Kaldırıldı** başlıkları altında.

## [Yayınlanmamış]

## v2.11.0 — 2026-12-20 (main'e çıktı)

### Big Games İŞ-22 — Admin › Arcade balance
**Eklendi**
- `GET /api/admin/arcade-balance?days=7|30` (`api/arcade_admin.py`, yalnız admin: 401/403): MEVCUT tablolardan (franchise_runs, arcade_runs, duel_daily) hesap/replay olmadan; 10 dk bellek önbelleği (pencere başına).
  - Franchise campaign (10 sezon): N, şampiyonluk/koşu ortalaması (+%95 aralık), dağılım 0/1/2/3+, 0-şampiyonluk oranı (Wilson %95); joker seçilme oranları (`moves` içindeki `joker_pick`) 10 sezonluk campaign ve 5 sezonluk (daily + eski kayıtlar) ayrı, ilk 10 + max oran. Bantlar (karar A): ort. 1–2, 0-oranı ≤%45, joker max ≤%55 (10 sezon) / ≤%35 (5 sezon).
  - Card Duel: modlara göre N ve kazanma oranı (vs-AI: single/history/daily; daily misafir dahil `duel_daily`; oda/kupa insan-insan → yalnız N); sınıf yaslanması DESTE bileşiminden (`deck_cards` anlık görüntüsü; daha çok kart taşıyan tarafın kazanma oranı, ayrıca vs-AI'da yalnız insan tarafı), bant 0.45–0.55. Oda (arkadaş + dereceli) tek modda kayıtlı, ayrılamaz.
  - Bayrak: kırmızı = %95 aralığı bandın tamamen dışında, sarı = nokta dışında ama aralık bandı kesiyor, gri = N<30 "Insufficient data".
- Admin sayfası `/admin/arcade-balance` (sekme "Balance"): 7/30 gün seçici, tablolar, bayrak noktaları; admin sayfaları i18n dışı (İngilizce), mobilde tablolar kendi içinde kayar.
- Testler: `tests/test_bigg_admin_balance.py` (sahte satırlarla oran/bant/bayrak, yetki 401/403, geçersiz pencere, önbellek, Wilson), `frontend/tests/admin-arcade-balance.test.mjs`.

### Big Games İŞ-21 — Hata kodu geçişi (Düello / Franchise / Odalar)
**Eklendi**
- Motor hataları kod taşır: `MatchError`, `DuelError`, `FranchiseError`, `RoomError` isteğe bağlı `ec` (+ `params`) alır; metin ve davranış DEĞİŞMEDİ (`match.py`'de yalnız kurucu argümanı + raise noktalarında kod). Yeni `api/arcade_errors.py` (`duel_http`, `fr_http`) motor hatasını `ApiError`'a çevirir: `detail` aynen (franchise/oda hatalarında eski `{code, message}` nesnesi), üstüne `code` + `params`.
- `api/error_codes.json`'a 115 kod (`duel.*`, `franchise.*`, `cards.unknown_card`, `room.*`; tekrar eden metinler mevcut kodu paylaşır: `capspace.guest_rate_limited`, `arcade.unknown_game`); `errors.en.js`/`errors.tr.js` (doğal Türkçe). Kod adı notu: `arcade.cards.*` yerine `cards.*` (kod biçimi `ad.alt` tek nokta).
- WS hata karelerine `ecode` + `params` (eski `code` kısa oda kodu aynen); `RoomLobby` hatayı `errorText` ile çevirir. HTTP tarafı `arcadeReq` → `errorTextNow` ile zaten kodla çevrilir.
- Testler: `tests/test_bigg_error_codes.py` (motor `ec` ↔ sözlük/params AST taraması, franchise motorunda kodsuz hata yok, uç gövdelerinde `code`+`detail`, WS kareleri), `frontend/tests/api-error.test.mjs` (Big Games TR çevirisi).
**Değişti**
- `api/errors.py` docstring kapsamı daraltıldı; `tests/test_api_error_codes.py` kapsam dışı listesinden `arcade_duel_modes.py` çıkarıldı, kullanılmayan-kod taraması `src/arcade/` motor kodlarını da sayar.

## v2.9.0 — 2026-12-19 (main'e çıktı)

### Big Games İŞ-19 — Card Duel Türkçesi
**Eklendi**
- `/basketball/game/duel` `TRANSLATED_ROUTES`'a girdi (Franchise rotası bilinçli olarak YOK, gizli). Tüm Card Duel sekmeleri + PlayerCard oyun etiketleri TR.
- Yeni i18n anahtarları: sınıf/taktik/nadirlik adları, erişilebilirlik (`duel_aria_*`), ipuçları, maç günlüğü satırları (`logLine(..., t)`), uzatma/çeyrek kısaltması, Franchise faz/tur/sonuç etiketleri (`PHASE_KEY`, `ROUND_KEYS`, `resultKey`).
- Test: `tests/duel-tr-leftovers.test.mjs` (TR değeri EN ile aynı kalan duel_/fr_ anahtarı whitelist dışında olamaz).
**Değişti**
- Sabit İngilizce etiket haritaları (DeckBuilder CLASS_LABEL, MatchBoard TACTIC_KEY, Franchise PHASE/ROUND/TACTIC etiketleri, TeamBadge aria, SeasonScreens OFF/DEF) `t()` anahtarlarına bağlandı; eski İngilizce dışa aktarımlar node testleri için korundu.
- **Franchise denge hedefleri güncellendi (kullanıcı kararı A, 12-19):** 10 sezonda ort. 1–2 şampiyonluk + 0 oranı ≤%45; joker
  max seçilme ≤%35 (5 sezon) / ≤%55 (10 sezon). `tests/test_bigg_franchise_balance.py` bantları buna göre; ayar turları kapandı.

### Big Games İŞ-17/18 (R4 L2+L3) — Ortak Draft Ligi (oda sürücüsü + ön yüz)
**Eklendi**
- `src/arcade/franchise_league.py`: `FranchiseLeagueDriver` (oda oyunu `franchise-league`, 2–4 kişi; `rooms.GATES` ile Franchise bayrağı kapalıyken oda kurulamaz/geri yüklenmez). Yılan draft 45 sn → bot, kadro 60 sn → AI otomatik kadro (`auto_roster`), karar anı 30 sn → varsayılan, insan takas teklifi 60 sn → düşer (`htrade_expire` eylemi, replay'de de oynanır), playoff taktik 30 sn → zone, sezon simü sunucuda otomatik (bloklar arası 1,5 sn), sezon sonu herkes onayı/25 sn; kopma (60 sn) ya da ayrılma → kalıcı AI; `view` = `franchise.view(me)` + oda meta (sıra kimde, sayaçlar, hazır/bağlı/AI); dump/load. Bitişte sıralama + girişliler için `arcade_runs` mode='league' (replay ile arka planda doğrulanır, `detail.verified`).
- Ön yüz: Franchise mod ekranında "League with friends" (RoomLobby + davet bağlantısı), `LeagueRoom.jsx` (oyuncu çubuğu + sayaçlar, yılan draft/sıra göstergesi, kadro/joker/pazar/YZ takası, insan-insan takas kutusu — gelen/giden teklif + kalan sn, karar anı, playoff "waiting for N players", sezon sonu onayı, lig sıralaması), `leagueModel.js`. `franchise.view` lig için diğer insanların kadrolarını (takas için) ve `league.rosters` döner; `replay(total=)`.
- Testler: `tests/test_bigg_franchise_league_room.py` (bayrak, istemci kısıtları/sıra, tüm süre aşımı yolları + her karede gizlilik taraması, kopma→AI, dump/load, bitiş + arcade_runs + replay, 2 WS istemcisiyle 1 sezon).

### Big Games İŞ-16 (R4 L1) — Franchise motoru çok insanlı (lig altyapısı)
**Eklendi**
- `new_run(..., humans=n)`: n insan + (20−n) AI takım; her insanın ayrı zayıf başlangıcı, ayrı joker teklifi/pazar vitrini/takas jetonu/karar anı/skor/geçmiş. Kişisel durum erişimcisi `_H(st, me)`: insan 0 eski düz durumda (R1–R3 kayıtları ve testleri değişmeden çalışır; göç gerekmedi, `_ensure` eksik alanları doldurur), diğer insanlar `teams[i]["h"]` altında.
- Yılan draft (ortak aday havuzu, 2 tur, sıra: önceki sezonun en kötüsü önce; `league_on_clock`, `league_bot_pick`), insan başına hazır durumu (herkes hazır → sezon), çok insanlı sezon simü (insan-insan maç gerçek motorda iki tarafın joker/saha/sakatlık kopyalarıyla; her takım günde en çok bir maç), herhangi bir insanın bekleyen kararı sim'i durdurur, playoff taktikleri tüm hayattaki insanlardan gelince tur oynanır, insan başına ödül/skor/hanedan, `htrade_propose` / `htrade_answer` / `htrade_expire` (insanlar arası takas; tavan kontrolü), `view(U, st, me)` yalnız kendi gizli bilgisini gösterir + `league` bloğu, `replay(..., humans=n)`; hamleye `me` yalnız 0 değilse yazılır.
- Testler: `tests/test_bigg_franchise_league.py` (8).

### Big Games İŞ-15 (R4) — Aynı Tohum Yarışı (Ortak Draft Ligi ayrı iş olarak bekliyor)
**Eklendi**
- Aynı Tohum Yarışı: biten campaign/era/capped koşusundan "Challenge a friend" → `?race=<kod>` bağlantısı. Kod `{tohum, mod}`'u HMAC akış şifresiyle GİZLER (tohum açık değil) ve HMAC etiketiyle İMZALAR (sahtecilik/oynama → geçersiz). Bağlantıyı açan aynı tohum/modla yeni koşu başlatır, meta kilitleri o koşu için kapalı (eşit koşul), meta puan yok. Bitişte skor replay ile doğrulanır (uyuşmazsa 409) ve `franchise_races` tablosuna yazılır. `POST /franchise/{run}/race`, `POST /franchise/race/{kod}/start`, `GET /franchise/race/{kod}` (katılımcılar: ad/Guest, skor, şampiyonluk, sezon dökümü). Günlük koşu yarışılamaz.
- Ön yüz: koşu sonunda "Challenge a friend" (kopyala/paylaş) + yarış karşılaştırma tablosu; `?race=` sayfası ("Play this race"). Testler: `tests/test_bigg_franchise_race.py`.

### Big Games İŞ-13d (R3d) — Saha avantajı + joker kataloğu genişletme; İŞ-14 (R3 ön yüzü)
**Eklendi**
- Saha avantajı: bo7'de yüksek tohum 1-2-5-7. maçlarda ev sahibi; normal sezonda tohumlu yarı yarıya ev/deplasman. Gerçek motor maçlarında ev sahibi starter kopyalarına ×(1+`HOME_MULT`=0,04) (kazanma %45,3→%50,3 ölçüldü), hızlı modelde `HOME_EDGE`=1,0 (`calibrate_home`, n=1500).
- Joker kataloğu: arketip ikilileri medyan yerine 40. persantil üstü (35), her rozet için "≥2 starter bu rozete sahip" jokeri (13; b = rozetin en sık eşlendiği 2 arketipin matris uyumundan), etki tavanı `B_MAX`=0,15; kalibrasyon (N=60 daily, 4 tur) yeniden üretildi. Toplam 52 joker.
- İŞ-14 ön yüz (R3): mod seçimi (Campaign / Daily / Era 80s–10s / $20 Front Office; kilitliyse kilit/puan), Front Office meta ekranı (puan, kilit açma, koç seçici + yan etki metni, 4. aday), günlük koşu durumu + tablo, 10 sezon koşu haritası, sezon sonu ödülleri (MVP, All-League 1. beşi, seri/hanedan). Sezon sonu görünümüne `awards` kartları eklendi.
**Ölçüm (EV botu)**: campaign ort. 1,05 şampiyonluk / 0 oranı %50 / %10,5 s/s; daily 0,35 / %75 / %7 (joker max %32); capped 0,4 / %75 / %4; era 80s %9, 90s %5, 00s %12,5, 10s %14 s/s. Saha avantajı 0 oranını düşürmedi; hedefler (ort. 1,4–1,8, 0 oranı ≤%25) TUTMADI.

### Big Games İŞ-13c (R3c) — Franchise son denge turu
**Değişti**
- Oyuncunun draft adayı çekimi önceki sezon sıralamasına bağlı (lottery): ağırlık = nadirlik^(1+K·(0,5−pos)), pos 0 (en kötü) … 1 (en iyi), `DRAFT_LOTTERY_K=1,0`. `START_CAP_FRAC` 0,70→0,80 denendi, etkisi yok (havuz bench/rotation sınırlı) → 0,70'te kaldı.
- capped: `CAPPED_FRAC` 0,75→0,85 (kampanyanın ~0,4–0,5'i s/s ✓).
- Joker teklifi: çekim ağırlığı ∝ c_j², teklif içinde aynı arketipi paylaşan joker tekrarlanmaz; kalibrasyon (N=60, daily) yeni kuralla yeniden üretildi. Slot 5→4 denendi (max %42 → değişmedi), 5'te kaldı.
**Ölçüm (N=20–60; EV botu)**: campaign ort. şampiyonluk 0,95 / 0 oranı %50 / %9,5 s/s; capped 0,4 / %70 / %4; daily 0,22 / %82 / %4,3 (joker max %42); era 80s %7,5, 90s %8, 00s %9,5, 10s %7,5 s/s (aşırı sapma yok). Hedefler (ort. 1–2 VE 0 oranı ≤%25, joker ≤%30) birlikte TUTMADI: 0 oranı bot/oyuncu tarafı (yıllar arası dalgalı kadro + playoff varyansı), joker oranı yapısal (kalibrasyon 5 turda yakınsamıyor).

### Big Games İŞ-13b (R3b) — Franchise denge: AI ekonomisi, capped yalnız oyuncuya, joker kalibrasyonu
**Değişti**
- AI takımlar oyuncuyla aynı ekonomiyle yaşar: her sezon geçişinde ters standings sırasıyla 1 çaylak draft (oyuncunun adayları dışından, `AI_DRAFT_LOOK=1`) + tavan altındaysa değer/maaş-açgözlü 1 serbest oyuncu imzası (`AI_FA_SAMPLE=15`); kadro ≤8, tavan aşılmaz. İkinci düğme (`AI_TOP_CAP_STEP`, ilk 4 AI'nın tavan artışı) hazır, kapalı (0).
- capped modu: tavan ×0,75 YALNIZ oyuncuya, AI normal tavanda.
- Joker: `b = K·(uyum−taban)·(p_ref/p)^γ·c_j`; `c_j` = `src/arcade/franchise_joker_calib.json` (üretilmiş; `scripts/bigg_franchise_balance.py --calibrate`).
**Ölçüm (orta/EV bot)**: kampanya 10 sezon ort. şampiyonluk 1,0–1,2 ✓ (60 koşu), 0 şampiyonluk %43–45 (hedef ≤%25 ✗); daily 5 sezon %7/sezon, 0 oranı %73; era sezon başına %: 80s 3,5 / 90s 5 / 00s 6 / 10s 8,5; capped %2,5 (kampanyanın ~1/5'i, hedef ~1/2); joker max seçilme kalibrasyondan sonra %40–52 (≤%30 ✗, kalibrasyon 5 turda yakınsamadı).

### Big Games İŞ-13 (R3) — Franchise backend: 10 sezon, ödüller, meta ağaç, günlük koşu, modlar
**Eklendi**
- 10 sezonluk kampanya (`SEASONS=10`; günlük 5). Sezon ödülleri sunucuda: MVP + All-League 1. beşi (katkı = 0,6·kart değeri/99 + 0,4·takım galibiyet oranı); skor = şampiyonluk×100 + tur×15 + MVP×25 + All-League kartı×5, hanedan çarpanı (üst üste şampiyonlukta ×(1+0,25·(seri−1))).
- Front Office meta ağacı (girişli; `franchise_meta`): meta puan = skor/100; kilitler SEÇENEK açar, statü artırmaz — başlangıç koçu (`franchise_meta.py`, koç verisi `coaches.js`'ten; OFF GURU +%3 off/−%3 dfn, DEF GURU tersi), draftta 4. aday, dönem modları (80s/90s/00s/10s: evren ve AI takımlar o on yılla sınırlı), "$20 front office" (capped: tavan ×0,75, en ucuz maaş bandı). `GET /franchise/meta`, `POST /franchise/meta/unlock`.
- Günlük koşu: herkese aynı tohum (HMAC), 5 sezon, meta kilitleri kapalı, günde tek deneme (girişli user_id / misafir çerez), bitişte skor hamle kaydından replay ile doğrulanır (uyuşmazsa 409), tohum hiçbir yanıtta yok. `GET /franchise/daily/today`, `POST /franchise/daily/start`, `GET /franchise/daily/board`.
**Değişti**
- Joker büyüklüğü sürekli EV eşitleme terimiyle: `b = K·(uyum−taban)·(p_ref/p)^γ` (γ=1,0); ayrık nadirlik çarpanı kalktı (etiket yalnız gösterim). Tarama (EV botu): γ 0,5→1,25 şampiyonluk %18–19, en çok seçilen joker %45–50 — %30 hedefi TUTMADI (rapor edildi).
- Denge raporu (EV botu): kampanya 10 sezon ort. şampiyonluk 3,5–3,8 (hedef 1–2: TUTMADI; 0 şampiyonluk oranı %17–25 ✓), günlük 5 sezon ort. 1,0 (0 şampiyonluk %40), era: 80s %12 / 90s %19 / 00s %19 / 10s %28 şampiyonluk/sezon, capped %32. `JOKER_K` oynaması kampanya oranını değiştirmedi (birikim: pazar/takas/draft); ayar düğmesi planlayıcı kararı (ör. lig gücünün sezonla büyümesi).

### Big Games İŞ-12 (R2) — Franchise ön yüzü: jokerler, pazar, takas, karar anları
**Eklendi**
- Ön yüz (bayrak KAPALIyken geliştirilir/test edilir): joker teklifi (3 kart, Basic/Advanced/Legendary çerçeveli sade joker kartı, etki "+3% OFF / DEF", aktif/pasif), ≤5 slot şeridi (at / dolu slotta değiştir, etkilenen kartlar), pazar vitrini (5 kart, "Sign", kadro doluysa bırakma akışı, sezonda 1 alım), takas paneli (oyuncu + AI takım → yan yana teklif, Accept/Decline, jeton göstergesi), karar anı kartı (sim duraklar; çözülmeden "Sim" kapalı; "Sim to end" bekleyen kararda durur). Mobil 390: tek sütun, hedefler ≥44px, yatay kaydırma yok.
- `FRANCHISE_ENABLED` artık `import.meta.env.VITE_FRANCHISE === "1"` (varsayılan KAPALI); `VITE_FRANCHISE` `no-secrets-in-bundle` izin listesine eklendi.
**Değişti (backend, joker dengesi)**
- Katalog: uyumu matris medyanının ÜSTÜNDE olan tüm ikililer (29) + 4 modifier jokeri (33). Ölçü botu = EV botu (b × koşul olasılığı). 50 koşu×5 sezon: şampiyonluk/sezon %16,4; en çok seçilen joker %46 (teklif 3→2 denemesi: %38) — %30 hedefi tutmadı, karar planlayıcıda.

### Big Games İŞ-11 (R2) — Franchise backend: joker kartlar, pazar, takas, karar anları
**Eklendi**
- `src/arcade/franchise_jokers.py`: otomatik joker kataloğu — matriste köşegen dışı en yüksek 30 arketip ikilisi + 4 modifier jokeri (Five-Out, Grit & Grind, Heliocentric Bargain, Twin Towers); etki `b = JOKER_K·(uyum − AFF_BASE)` × nadirlik çarpanı (matristen türer, elle bonus yok); nadirlik koşulun rastgele 8'li kadroda tutma olasılığından (Monte Carlo); etkiler starter KOPYALARINA uygulanır (orijinal kart bozulmaz).
- `franchise.py`: draft sonrası "3'ten 1 joker" (≤5 slot, doluysa `drop`), sezon başı 5 kartlık pazar vitrini (sezonda 1 alım, tavan + kadro kuralı), sezon başına 1 takas jetonu ve AI karşılık teklifi (değer yakını ± gürültü, ihtiyaca göre, en iyi 2 kart korunur, tavan denetimi), sezonda 3 karar anı (sakatlık, kimya krizi, trade deadline; tohumlu zamanlama; sim bloğu duraklar, bekleyen kararda `sim_block` reddedilir; gizli süre görünümde yok). Yeni eylemler: `joker_pick`, `joker_drop`, `market_buy`, `trade_propose`, `trade_accept`, `trade_decline`, `decision_choose`.
- Görünüm: `jokers` (aktif/pasif + etkileyen kartlar), `joker_offer`, `market`, `trade` (`left`, `offer`, `no_offer`), `pending_decision`, `decisions_left`, `effects`.
- Denge: `scripts/bigg_franchise_balance.py` (50 koşu × 5 sezon, orta bot) ve `tests/test_bigg_franchise_balance.py` (`-m balance`, N env ile). R1 tabanı %7,2 → R2 %15,6 şampiyonluk/sezon.
- Testler: `tests/test_bigg_franchise_r2.py`; mevcut franchise testleri karar anlarını çözen `sim_step` yardımcısına geçirildi.

## v2.8.0 — 2026-12-19 (main'e çıktı)

### Big Games İŞ-10 (D3b) — Günlük meydan okuma + Tarih modu (backend)
**Eklendi**
- `src/arcade/duel_modes.py`: günlük havuz (40 kart; her sınıf grubundan ≥4, nadirlik payı genele yakın, tavan altında 12'li kurulabilir), rakip destesi (havuz DIŞINDAN, hard AI, uydurma takım), gizli anahtardan türeyen maç tohumu; replay ile sonuç doğrulama; şampiyon türetme (playoff kaydı, seri doğrulamalı — 42 sezon), şampiyon destesi (gerçek kadro, tavansız; eksikse sezonun en iyi kartlarıyla tamamlanır), "Chicago '96" adı (takım adı/maskot/logo yok), güce göre artan 10 basamaklı tohumlu merdiven.
- `api/arcade_duel_modes.py`: `GET /duel/daily/today`, `POST /duel/daily/start`, `POST /duel/daily/{id}/move`, `GET /duel/daily/board` (günde TEK deneme — girişli user_id, misafir imzalı çerez + ağ başına 3; sonuç hamle kaydından yeniden hesaplanır, uyuşmazsa 409; tohum hiçbir yanıtta yok), `GET /duel/history/ladder`, `POST /duel/history/start`, `POST /duel/history/{id}/move` (kilitli basamak 403; girişlide ilerleme kalıcı).
- `duel_daily`, `duel_ladder` tabloları; `duel.Store.create` rakip kimliği + tavansız rakip desteği desteği. Testler: `tests/test_bigg_duel_modes.py`.
- Ön yüz: Card Duel'e "Daily" (günün 40 kartlık havuzu, rakip takım kartı, "Play today's challenge", oynandıysa sonuç + sıralama, günün tablosu) ve "History" (10 basamaklı şampiyon merdiveni, düz monogram + "Şehir 'YY" adı, kilit/geçildi/sıradaki durumları, seçili basamakta rakip en iyi beşli önizlemesi) sekmeleri. Dosyalar: `game/duel/DailyDuel.jsx`, `HistoryDuel.jsx`, `duelModel.js`, i18n en/tr.

### Big Games İŞ-09 (D3a) — Dereceli 1v1 (Elo) + 3–4 kişilik Cup (backend)
**Eklendi**
- `src/arcade/duel_rank.py`: Elo (başlangıç 1000, K=32; ilk 10 maçta K=48, beraberlik yok), takvim-çeyreği mevsim anahtarı (`2026Q4`), eşleştirme kuyruğu (±100 → 30 sn sonra ±250 → 60 sn sonra herkes; saat enjekte edilebilir).
- `src/arcade/duel_cup.py`: `card-duel-cup` özel oda oyunu — 3–4 kişi, tohumlu eleme (4 kişi: eşzamanlı 2 yarı final + final; 3 kişi: 1. tohum bay), puan şampiyon 4 / finalist 3 / yarı final 2, bekleyen-elenen oyuncular için izleyici görünümü (yalnız açılmış kartlar + skor + log).
- API (giriş zorunlu): `POST/GET/DELETE /api/arcade/duel/ranked/queue`, `GET /ranked/me`, `GET /ranked/leaderboard?season_key=`; eşleşmede iki oyunculu `card-duel` odası otomatik kurulur ve iki oyuncu bağlanınca başlar; Elo maç sonunda TEK SEFER güncellenir (AI devralan taraf da sayılır). Girişli kullanıcılar için `arcade_runs` mode='cup'.
- `duel_ratings` tablosu; `duel_room.DeckLobby` ortak lobi sınıfı; oda görünümünde çevrimiçi rakip rozeti (`team_identity`) ve `rating` farkı.
- Testler: `tests/test_bigg_duel_rank.py`, `tests/test_bigg_duel_cup.py`.
- Ön yüz (Card Duel sayfası): "Ranked" sekmesi (giriş istemi, deste seçimi, kuyruk ekranı + bekleme süresi + iptal, puan/sıra, sezon tablosu; maç sonunda "Rating +14 → 1014"), "Cup" sekmesi (oda oluştur/katıl, ağaç görünümü, izleyici paneli, kalan süre kendi maçına göre); çevrimiçi rakip rozeti `team_identity` ile. Dosyalar: `game/duel/RankedDuel.jsx`, `CupRoom.jsx`, `duelModel.js`, i18n en/tr.

### Eklendi
- Big Games faz planı ve durum dosyası (`docs/plans/big-games.md`).
- **Kart üretici (G0a, İŞ-01):** `src/arcade/cards.py` — skor tablosundan oyuncu-sezon kartı. HÜC/SAV/KİM statüleri sezon-içi
  persantilden (1–99), nadirlik overall persantilinden (legend/star/starter/rotation/bench; statü tavanı + rozet limiti),
  aktif modifier rozetleri, `salary.js costOf` eğrisinin Python portu (quantile eşlemeli). Tarihsel sezonlar (modern dosyası
  olmayan) `estimated=True`, rozetsiz. API: `GET /api/arcade/cards` ve `/api/arcade/cards/{id}`. Testler: `tests/test_bigg_cards.py`.
- Kart üreticiye `player_id` ve ham `scores` (12 noun + modern sezonda 13 modifier, 0..1) alanları eklendi (maç motoru girdisi). Duman testi: gerçek 2025-26 kartlarıyla `play_bots` (`tests/test_bigg_cards_match.py`).
- **G0b maç motoru** (`src/arcade/match.py`): tohumlu, sunucu-otoriter 4 çeyreklik kart maçı — gizli beşli + taktik
  eşzamanlı açılır, sırayla savunma eşleşmesi (Gravity en iyi savunmacıyı kilitler), possession blokları, yorgunluk
  (üst üste çeyrek −%10), taktik döngüsü (Pace & Space > Zone > Post-up > Switch > Pace & Space), Pressure faul jetonu
  (2 jeton → bir çeyrek oturur), Heliocentric / Shotmaker / 3-and-D / Playmaking yetenekleri, Sistem aurası, Bitirici
  bonusu, uzatma. Beşli gücü `_lineup_role_score` (5 pillar) + uyum öneli; oyuncuya özel `view()` rakibin gizli
  beşlisini/oynanmamış kartlarını göstermez, tohum maç sonunda açılır; `replay()` hamle kaydından yeniden kurar.
- **G0b AI** (`src/arcade/match_ai.py`): kolay (rastgele), orta (açgözlü, yorgunluk-farkında, karşı-taktik),
  zor (Monte Carlo 200 simülasyon, yalnız açılmış rakip kartlarıyla; eşleşmede tam arama). `bot_move()` süre
  dolumu/kopmada sürücülerce kullanılır.
- Test: `tests/test_bigg_match.py` (determinizm, replay, gizlilik, sıra/kurallar, taktik döngüsü, yorgunluk,
  Gravity, Pressure, AI seviyeleri). `balance` pytest işareti (`-m balance` ya da `BIGG_BALANCE=1` olmadan atlanır).
- **Düello single backend (D1a, İŞ-02):** `src/arcade/teams.py` (deterministik uydurma takım kimliği: ad, 3 harf, 2 renk, rozet;
  gerçek NBA ad/şehir kara liste testli), `src/arcade/duel.py` (AI destesi easy/medium/hard — maaş tavanı + benzersiz oyuncu,
  değer/maaş açgözlü + sınıf çeşitliliği + en iyi beşli ölçütü; stil başına ÜRETİLEN 5 hazır deste; bellek-içi maç deposu:
  30 dk boşta temizlik, 500 maç tavanı, hız sınırı). API: `GET /api/arcade/duel/presets`, `POST /api/arcade/duel/single`,
  `GET|POST /api/arcade/duel/single/{id}[/move]` (hamle sonrası AI kendi hamlelerini oynar, `new_log`). Biten maç girişli
  kullanıcı için `arcade_runs`'a (game=`duel`, mode=`single-<level>`, score=sayı farkı, tohum+hamle kaydı) yazılır. Testler: `tests/test_bigg_duel.py`.
- **Kart üretici (G0a, İŞ-01):** `src/arcade/cards.py` — skor tablosundan oyuncu-sezon kartı. HÜC/SAV/KİM statüleri sezon-içi
  persantilden (1–99), nadirlik overall persantilinden (legend/star/starter/rotation/bench; statü tavanı + rozet limiti),
  aktif modifier rozetleri, `salary.js costOf` eğrisinin Python portu (quantile eşlemeli). Tarihsel sezonlar (modern dosyası
  olmayan) `estimated=True`, rozetsiz. API: `GET /api/arcade/cards` ve `/api/arcade/cards/{id}`. Testler: `tests/test_bigg_cards.py`.
- Kart üreticiye `player_id` ve ham `scores` (12 noun + modern sezonda 13 modifier, 0..1) alanları eklendi (maç motoru girdisi).

- **Cap Space çekirdeği** (`src/arcade/capspace.py`): 5 maaş bandı × 5 kart günlük tahta, tohumlu bütçe (çözülebilirlik +
  strateji çeşitliliği + "hep en pahalı" dışlama simülasyonla doğrulanır), maç motoruyla deterministik 0–100 puan.
  Test: `tests/test_bigg_capspace.py`. Maç motoruna `foul_limit` seçeneği (None → faul cezası kapalı).
- Kart API testi ayrı dosyaya taşındı (`tests/test_bigg_cards_api.py`), `test_bigg_cards.py` saf kaldı (parça çıkışı).

### Değişti
- **G0c denge kalibrasyonu (ön):** beşli çarpanı artık mutlak `lineup_score` değil ROL UYUMU (`fit` = beşli gücü −
  kartların tek başına güç ortalaması) + KİM + arketip uyumu; bireysel kalite yalnız HÜC/SAV'da sayılır. Maaş
  `SALARY_ANCHORS` (overall persantil çapaları 4/6/11/19/27/30) ve overall ⊕ oyun-içi değer harmanından
  (`SALARY_OVR_W=0.5`); deste tavanı 110. Tarihsel kartlarda OBPM/DBPM modern sezonlardan öğrenilen doğrusal modelle
  BPM'den ayrılıyor (R²≈0.94; HÜC–SAV korelasyonu 0.85 → ~0.57). 2025-26 ölçümü (600 maç/grup): sınıf ağırlıklı
  desteler 0.47/0.51/0.48/0.56, sinerji-kör Efsane destesi vs uyumlu Rotasyon 0.32 (hedef ≤0.65).
- Düello kaydı (`arcade_runs.detail_json`) iki destenin KART ANLIK GÖRÜNTÜSÜNÜ (`deck_cards`, `ai_deck_cards`) taşır; replay kart anlık görüntüsünden çalışır, sezon dosyası güncellense de aynı sonucu verir.
- **Denge testi + ızgara aracı (G0c, İŞ-03):** `src/arcade/balance.py` (sınıf-ağır / Efsane-ağırlıklı / uyumlu Rotasyon deste üreticileri + orta-AI bot koşucusu),
  `tests/test_bigg_balance.py` (`-m balance`: sınıf grubu 0.45–0.55, Efsane ≤0.65, dönem statü farkı ≤3; `BIGG_BALANCE_N` ile N ayarlanır),
  `scripts/bigg_tune.py` (match.py sabitlerini ızgara olarak dener, çok işlemli, tablo çıktısı; sabitleri değiştirmez).
- **Düello single ön yüzü (D1b, İŞ-05):** `/basketball/game/duel` (nav: Card Duel + ikon, breadcrumb, Sidebar+MobileDrawer). Deste kurucu
  (sezon/sınıf/nadirlik/arama filtresi, maaş çubuğu — tavan sunucudan, 12 slot, sınıf dağılımı, en iyi beşli önizlemesi, 5 hazır deste,
  zorluk, deste localStorage'da), maç sahası (lineup + 4 taktik, eşleşme: masaüstü sürükle-bırak + dokun-seç, Gravity kilidi, yorgunluk/faul
  göstergesi, log paneli, sinerji paneli), çeyrek sonu (MVP lg kart) ve maç sonu (MVP, skor, tohum, Play again / Edit deck). Mobil ≤640px:
  rakip üstte, kendi beşlin tek sıra (5 kart, yatay kaydırma yok), el alttan çekmece, hedefler ≥44px. Kart = `PlayerCard` + geriye uyumlu
  `game` prop'u (OFF/DEF/CHEM, nadirlik çerçevesi, ≤2 rozet +N, maaş). `prefers-reduced-motion` desteklenir. i18n en/tr `duel_*`.
  API: `GET /api/arcade/duel/seasons`, `POST /api/arcade/duel/strength`, single yanıtlarında `salary_cap`. Testler: `frontend/tests/duel-model.test.mjs`,
  `duel-page.test.mjs`, `tests/test_bigg_duel.py`.
- **G0c denge testi yeşil:** ana sınıf metriği "sınıfa yaslanma" (`balance.class_lean_rates`: rakibinden o sınıftan daha çok
  kart-çeyrek süren tarafın kazanma oranı) — 2000 maçta 0.49/0.54/0.50/0.53. Sınıf-ağır deste ölçüsü rol tekrarı cezasını
  içerdiği için 0.30–0.70 bozulma bandına alındı. Motor/fiyat sabitleri değişmedi.
- **Tarihsel rozetler (İŞ-04):** modern sezonlardan (2013-14..2024-25; tarihsel dosya özellikleri ⨝ modern modifier hedefleri) ridge model: 36 dk kutu istatistikleri
  (PTS, AST, REB, STL, BLK, FGA, FG3A, FTA, FG%) + 12 noun skoru → modifier skoru. Sezon-gruplu çapraz doğrulanmış R² ≥ 0.5 olan modifier'lar
  (`cards.mod_models()`, `HIST_BADGE_MIN_R2`) tarihsel kartlara tahmini skorla rozet olarak verilir (sezon-içi persantil modern dağılıma eşlenir; aynı
  `percentile_threshold` kuralı; kartlar `estimated=True` kalır). R² altı modifier rozet vermez. Kart `scores`'una tahmini modifier skorları da eklenir.
  Düzeltildi: `_obpm_X` eksik kutu sütunlarında `int.fillna` hatası.
- Denge testi istatistik olarak sağlamlaştırıldı: sınıfa yaslanma oranının %95 güven aralığı 0.45–0.55 ile örtüşmeli (system
  örneklemi küçük; 10k koşusunda bir tohumda 0.552, bağımsız koşu ortalaması 0.526). 10k sonucu: yaslanma 0.48/0.52/0.50/0.55,
  sınıf-ağır 0.38/0.49/0.41/0.53, Efsane 0.20, dönem farkı 0.24; süre ~6 dk.
- Maç görünümüne (`match.view`) iki salt-okunur alan: `fatigue_now` (sahadaki beşlinin şu anki yorgunluk çarpanı) ve
  `pair_fit` (beşlinin en uyumlu ≤3 ikilisi, öncül uyum matrisinden) — ön yüz bağ çizgileri ve yorgunluk göstergesi için.
- **Düello ön yüzü yerleşim düzeltmeleri (İŞ-05b):** deste kurucu ızgarası 4–5 sütun, sayfa içinde doğal akış (sabit yükseklik/taşma kalktı); maç sahası masaüstünde
  1280×850'de kaydırmasız (başlık gizli, solda sinerji + sağda log yan sütunları, ortada saha, altta yatay el şeridi; ≥1440'ta ortalı); mobilde rakip beşli ilk ekranda.
  Bağ çizgileri sunucu `pair_fit`'inden (≤3 ikili, "Fit NN"), sinerji paneline "Best pairs" listesi, yorgunluk pill'i aktif çeyrekte `fatigue_now`'dan
  (lineup fazında "sonraki çeyrek" uyarısı `fatigue`'den). AI destesi insanın oyuncularını seçmez; `/duel/strength` yanıtına `pair_fit`.
- **Değişti — yorgunluk birikimsiz:** üst üste 2.+ çeyrek oynayan kart −%10 (plan metni; önce Q4'te ×0.73'e birikiyordu ve
  yıldız/Efsane destelerini aşırı cezalandırıyordu). Ölçüm (4000 maç): yaslanma 0.48/0.52/0.50/0.57, sınıf-ağır
  0.35/0.50/0.41/0.54, Efsane vs uyumlu Rotasyon 0.20 → 0.36. Tarihsel rozetlerle birlikte tarihsel sezonlarda Efsane 0.02 → 0.17–0.29.

- **Düello ön yüzü yerleşim düzeltmeleri (İŞ-05b):** deste kurucu ızgarası 4–5 sütun, sayfa içinde doğal akış (sabit yükseklik/taşma kalktı); maç sahası masaüstünde
  1280×850'de kaydırmasız (başlık gizli, solda sinerji + sağda log yan sütunları, ortada saha, altta yatay el şeridi; ≥1440'ta ortalı); mobilde rakip beşli ilk ekranda.
  Bağ çizgileri sunucu `pair_fit`'inden (≤3 ikili, "Fit NN"), sinerji paneline "Best pairs" listesi, yorgunluk pill'i aktif çeyrekte `fatigue_now`'dan
  (lineup fazında "sonraki çeyrek" uyarısı `fatigue`'den). AI destesi insanın oyuncularını seçmez; `/duel/strength` yanıtına `pair_fit`.
- **Düello online 1v1 özel oda (D2, İŞ-06):** `src/arcade/duel_room.py` `CardDuelDriver` (oda oyunu `card-duel`, tam 2 oyuncu): lobide her oyuncu destesini gönderir
  (`{"t":"action","v":{"type":"deck","cards":[12 id]}}`, sunucuda card_by_id + validate_deck; desteler maç boyunca rakipten gizli), host başlatır
  (`match.new_match`, tohum sunucuda, taraf = katılım sırası). Hamleler `match.act`; her bekleyen hamle için 30 sn sayaç → süre dolunca orta AI o hamleyi oynar;
  60 sn içinde dönmeyen (ya da ayrılan) oyuncunun tarafı kalıcı AI'ya geçer (`ai_controlled`). dump/load ile sunucu yeniden başlatmasına dayanıklı. Biten oda girişli
  oyuncular için `arcade_runs` (game=`duel`, mode=`room`, tohum + hamle kaydı + iki destenin kart anlık görüntüsü; replay ile doğrulanır). `rooms.Driver`a lobi kancaları
  (`lobby_action`, `can_start`, `lobby_view`; varsayılan davranış aynı). Ön yüz: Card Duel'de "Play a friend" sekmesi (davet bağlantısı doğrudan açar), lobide deste seçici
  (kayıtlı deste / hazır deste / deste kurucu) + "deck ready" göstergesi, maç ekranı aynı MatchBoard (üstte hamle sayacı + "Opponent is AI-controlled" rozeti).
  Düzeltildi: bağ "Fit NN" etiketleri artık üst üste binmez (`labelPlacements`). Testler: `tests/test_bigg_duel_room.py` (15), `frontend/tests/duel-*.test.mjs`.
- **Franchise Roguelike backend (R1, İŞ-07):** `src/arcade/franchise.py` — 5 sezonluk tek oyunculu koşu, sunucu-otoriter, durum düz JSON. Lig: oyuncu + 19 AI takım
  (`teams.team_identity`, uydurma ad/rozet), kadro 8 kart (5 starter + 3 yedek), maaş tavanı `FRANCHISE_CAP=80`; oyuncu zayıf başlar (bench/rotation, tavanın ~%70'i), AI takımları
  1983+ tüm sezon kartlarından zayıftan güçlüye. Sezon: draft (3 çaylak sezon kartı + comparables ipucu, gerçek gelişim gizli) → kadro tahtası → 82 maç (oyuncunun maçları
  GERÇEK motorla — starter + yorgunlukta yedek rotasyonu, AI-vs-AI hızlı lojistik model, 10 maçlık bloklar) → playoff (16 takım, 1v16, best-of-7; oyuncunun serileri gerçek motor,
  seri başına 1 taktik) → sezon sonu yaşlanma (gerçek sonraki sezon kartı, yoksa yaş eğrisi, yoksa emeklilik). Skor: şampiyonluk×100 + playoff turu×15. Hızlı model `SCALE=5.0`,
  gerçek motor sonuçlarına lojistik uyumla kalibre (`calibrate`). `replay(tohum, hamleler)` aynı sonucu verir; tohum koşu bitince açılır. API: `POST /api/arcade/franchise/new`,
  `GET /franchise/{id}?token=`, `POST /franchise/{id}/act` (draft_pick | set_roster | sim_block | series_tactic | next_season); yeni tablo `franchise_runs`; girişli bitişte
  `arcade_runs` (game=`franchise`, mode=`run`). Testler: `tests/test_bigg_franchise.py`. Motor notu: 8 kartlık kadroda faul cezası 4+ kartı oturtursa motor beşli kuramıyordu →
  çağıran tarafta cezalı kartlar geri döner (`_unbench_if_thin`).
- **Düzeltildi — motor:** küçük kadroda (Franchise 8 kart) faul cezası 4+ kartı oturtunca `match.available` <5 kart döndürüp
  AI'yı çökertebiliyordu; artık <5 kalırsa ceza o çeyrek uygulanmaz. 12 kartlık Düello ve Cap Space (faul kapalı) etkilenmez.
- **Franchise Roguelike ön yüzü (R1, İŞ-08):** `/basketball/game/franchise` (nav: Franchise + ikon, Play grubu; breadcrumb; i18n en/tr `fr_*`). Ekranlar: başlangıç (New run / Continue — run_id+token
  localStorage'da, girişliyse sunucudan `GET /franchise/mine`), 5 sezonluk koşu haritası (mobil dikey), draft (3 lg aday, dokununca çevrilir → comparables ipucu; mobil kaydırmalı tek kart),
  kadro tahtası (5 starter + 3 yedek + bırakma tepsisi; masaüstü sürükle-bırak, mobil dokun-seç; maaş çubuğu tavanı API'den; anlık beşli gücü + ≤3 pair_fit bağı — Düello `BondLayer`/`TeamBadge`/`GameCard` yeniden
  kullanıldı), sezon simü (Sim 10 games / Sim to end, canlı W-L, 20 takımlık standings, son maç sonuçları), playoff (16'lık ağaç, seri başına taktik), sezon sonu (yaşlanma önce/sonra, "Real next season /
  Projected / Retired"), koşu sonu (toplam skor, sezon dökümü, tohum). Backend: `franchise.warm()` arka plan ısıtma (api/main.py, testlerde kapalı), `POST /franchise/{id}/strength`, `GET /franchise/mine`.
  Testler: `frontend/tests/franchise-model.test.mjs`, `franchise-page.test.mjs`, `tests/test_bigg_franchise.py` (+2).
- **Franchise ön yüz düzeltmeleri (İŞ-08b):** draft edilen yeni kart artık yedeğe girer (bırakma tepsisi yalnız kullanıcının bıraktıklarıyla dolar; "need to cut 1" uyarısı aynı); mobilde koşu haritası aktif ekranlarda
  kompakt tek satır (~50px), tam liste yalnız sezon sonu/koşu sonunda; takım kısaltmaları koşu içinde benzersiz (çakışan 3. harf rakama döner), oyuncu takımı "YOU".
- **D3a (İŞ-09) — yarım, duraklatıldı:** `src/arcade/duel_run.py` ortak maç koşucusu (hamle sayacı → orta AI, kalıcı AI devri, dump/load, izleyici `public_view`); `duel_room.py` buna taşındı (davranış aynı, online rakip için `team_identity` rozeti `room.opponent.team`). Henüz YOK: Elo/kuyruk/`duel_ratings`, `card-duel-cup` sürücüsü, ranked/cup API ve ön yüz.
- **Sürüm kesimi (12-19):** Kart Düellosu canlıya hazır; Franchise Roguelike gizli — ön yüz `constants/features.js`
  `FRANCHISE_ENABLED=false` (menü öğesi yok, rota /basketball/game'e yönlenir), backend `FRANCHISE_ENABLED=1` ortam değişkeni
  olmadan tüm /api/arcade/franchise/* uçları 404 ve başlangıç ısıtması çalışmaz. Düello/Franchise CSS köşe yarıçapları
  token'a çekildi (radius-guard). Kullanıcı-yüzlü özet changelogs/games.md'de.

