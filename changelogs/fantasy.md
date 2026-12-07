# CHANGELOG — `fantasy` branch (changelogs/fantasy.md)

Kapsam: Fantasy basketbol — projeksiyonlar, draft, canlı skor ve formatlar
(api/fantasy*.py, config/fantasy_*.py, data/*fantasy*).

Bu dosya `fantasy` branch'indeki güncelleme notlarını tutar (v2.1.0'da kökteki
CHANGELOG.md'den buraya taşındı; kökteki dosya artık `main`'in birleşik sürüm notları). Her commit, aynı notları
commit mesajında da taşır. `main`'e sürüm PR'ı açılırken "Yayınlanmamış" bölümü
yeni bir sürüm başlığına (tarih + sürüm) taşınır.

Format: her giriş **Eklendi / Değişti / Düzeltildi / Kaldırıldı** başlıkları altında.

## [Yayınlanmamış]

### Düzeltildi
- `tests/test_fantasy_assistant.py` paylaşılan IP hız-sınırı kovasını (`api.main._RL`) doldurup sonraki modülde (`test_fantasy_phase2`) 429 "Too many requests" ürettiriyordu; kova artık testten önce/sonra temizleniyor, `dependency_overrides.clear()` yerine yalnız kendi override'larımız kaldırılıyor.

### Eklendi
- **Fantasy Assistant — frontend (Aşama B)** (`/basketball/fantasy/league-assistant`, menüde "League assistant";
  mevcut canlı draft "Assistant" sayfası ayrı kalır): lig oluştur (platform + puanlama), takım ekran görüntüsü yükle,
  TASLAK kadro tablosunu düzelt/onayla ("This is my team", satır sil/ekle, eşleşmeyenler "No match"; düzenlenen isim
  sunucuda yeniden eşlenir), kayıtlı kadrolar, sohbet paneli (öneri butonları, son 6 mesaj), kalan kota göstergesi,
  limit/hata mesajları sunucudan nazikçe gösterilir. `status.configured === false` ise "coming soon"; girişsiz → giriş daveti.
  İstemci + saf yardımcılar: `src/lib/fantasyAssistant.js`; test: `frontend/tests/fantasy-assistant.test.mjs` (7).
- **Fantasy Assistant — backend (Aşama A)** (`api/fantasy_assistant.py`, `src/fantasy_assistant/`, `/api/fantasy-assistant/*`):
  kullanıcının GERÇEK (ESPN/Yahoo/Sleeper) ligi için chatbot. Giriş zorunlu. Akış: lig oluştur → `POST /screenshot`
  (Claude Haiku 5.5, yapılandırılmış JSON çıktısı: takım adı + oyuncular; isimler aksan/büyük-küçük harf/Jr./"Soyad, Ad"/
  "J. Tatum" normalizasyonuyla oyuncu havuzumuza eşlenir; eşleşme oranı < %70 ise aynı görsel BİR kez Sonnet 5.5 ile
  denenir ve daha iyi taslak seçilir; sonuç TASLAK, görsel saklanmaz) → `PUT /leagues/{id}/team` (onaylı/düzeltilmiş
  kadro; id yoksa sunucu yeniden eşler, yalnız bir takım `is_mine`) → `POST /chat`.
  Chat'te hesap deterministiktir: waiver havuzu = havuz − ligdeki tüm kadrolar (en zayıf oyuncumuzla fark dahil), trade
  adayları v2.2.0 `trade_ideas` (sezon içi veri yoksa VALUE/VOR tabanlı 1×1–2×1 yedeği). Sonnet 5.5'e (effort "low",
  önbellekli sabit sistem promptu, son 6 mesaj) yalnız kısa JSON bağlam + soru gider; model seçer ve gerekçe yazar.
- **Maliyet limiti** (`src/fantasy_assistant/budget.py`, fiyatlar tek yerde `pricing.py`): her çağrının `response.usage`'ından
  USD hesaplanıp `llm_usage`'a yazılır (Haiku 5.5 $0.10/$0.50, Sonnet 5.5 $2/$10, cache read Sonnet $0.10, MTok başına).
  `MONTHLY_BUDGET_USD` (vars. 40): ay harcaması %95'e varınca yeni çağrı yok ("resets on the 1st"); günlük sınır
  bütçe/15; kişi başı aylık kota 100 chat + 20 ekran görüntüsü (`FA_CHAT_QUOTA`, `FA_SCREENSHOT_QUOTA`). Sonnet yeniden
  denemesi kota saymaz (`counts=0`) ama bütçeye tabidir. Limit aşımı 429 `{code, message}`; çağrı yapılmaz.
- `GET /status` → `{configured, month_spend_pct, user_quota_left, models: {screenshot, chat}}` (yalnız model id'leri); `ANTHROPIC_API_KEY` yoksa diğer uçlar 503
  "assistant not configured" (site normal çalışır; anahtar hiçbir yanıtta/logda yok).
- Tablolar (`init_db`): `fa_leagues`, `fa_teams`, `fa_roster`, `llm_usage`. `requirements.txt`: `anthropic`.
- Testler: `tests/test_fantasy_assistant.py` (27: fiyat, %95/günlük/kota/ay dönüşü, isim eşleştirme, aday üretimi, 503,
  taslak/yeniden deneme/faturalama, sohbet bağlamı, izolasyon; Anthropic istemcisi MOCK).
- **Games / Higher-Lower** (`/basketball/game/higher-lower`): iki oyuncu-sezon kartı, tek soru — "Higher overall score?",
  "More of a <Archetype>?", "More points per game?", "Higher BPM?" (dört tür dönüşümlü). Doğru bilince sağ kart sola
  kayar, yeni kart gelir. Günlük mod: İstanbul gününe göre sunucuda deterministik tohumlu 10 soru (X/10, emoji ızgarası
  paylaşımı); Endless: ilk yanlışta biter, skor = seri. Zorluk turla artar (persantil farkı daralır), eşit/aynı
  görünen değer çıkmaz, aynı oyuncu bir oyunda iki kez gelmez. Havuz: 1983+ NBA, GP≥40 ve maç başı ≥20 dk.
- **Arcade altyapısı** (sonraki günlük oyunlar için ortak): `src/arcade/` (tohum, gün anahtarı, saf oyun mantığı),
  `api/arcade.py` (`/api/arcade/hl/round|answer`, `/runs`, `/status`, `/leaderboard`), `arcade_runs` tablosu
  (`init_db` ile otomatik; günlük modda kullanıcı+oyun+gün için tek kayıt — kısmi UNIQUE indeks).
  Cevaplar sunucuda kalır: tur yanıtı değer içermez, değerler yalnızca cevaptan sonra döner; skor sunucuda seçimlerden
  yeniden hesaplanır. Misafirler localStorage'da oynandı/seri/son sonuç tutar; girişliler liderlik tablosuna yazılır.
  Games ana sayfasında "Daily games" kartları, sol menüde "Daily games" grubu. `/api/leaderboard` değişmedi.
- Testler: `tests/test_arcade_higher_lower.py` (14), `frontend/tests/arcade.test.mjs` (5).
- **Games / Chemistry Puzzle** (`/basketball/game/chemistry`): günlük 10 oyuncu, en uyumlu beşliyi seç. Puzzle
  İstanbul gününe göre tohumlu (garanti iyi bir beşli + çoğu çekirdekle aynı arketipte çakışan oyuncular); günlük =
  güncel NBA sezonu (ampirik affinity matrisiyle, `/api/lineup-compat` ile aynı formül), Practice = tohumdan seçilen
  tarihsel sezon (varsayılan öncül). Sunucu C(10,5)=252 kombinasyonun hepsini puanlar (önbellekli); sonuç ekranı
  "mümkün olan en iyinin %'si", beşlinin 252 içindeki sırası, senin beşlin ile en iyi beşli yan yana, uyan/çakışan
  arketip çiftleri ve paylaşım metni (`Chemistry 94% 🧪 · 5/5 archetypes`). Günlük tek deneme (girişli: tek kayıt,
  misafir: localStorage + seri); en iyi beşli ve skorlar yalnızca gönderimden sonra döner.
  API: `GET /api/arcade/chem/puzzle`, `POST /api/arcade/chem/submit`; `/status` Chemistry için kayıtlı sonucu
  (`detail`) da döner, `/leaderboard` oyuna göre mod seçer (Chemistry: daily / practice).
- Testler: `tests/test_arcade_chemistry.py` (11), `frontend/tests/arcade.test.mjs` (+1).
- **Games / Daily Player** (`/basketball/game/daily-player`): günün gizli oyuncusunu 8 tahminde bul. Cevap havuzu =
  tanınır oyuncular (1983+; kendi sezonunun üst %10 overall'ına girmiş, overall >= 0.62 ve 3+ uygun sezon; ~214
  oyuncu), her oyuncu "peak sezonuyla" temsil edilir. Ad otomatik tamamlama TÜM oyuncular üzerinde, aksansız
  (`Dončić` = `doncic`). Her tahmin 7 sütunda geri bildirim verir: birincil arketip (yeşil aynı / sarı cevabın ilk-3
  arketipinde), modifier (aynı mantık), on yıl (ok + bitişik on yıl sarı), takım (yeşil peak takımı / sarı kariyer
  takımı), pozisyon (komşu sarı), boy (ok, ±1 inç sarı), peak overall (ok, ±3 sarı). Cevap yalnızca doğru bilince ya
  da 8. yanlışta açılır. Tahmin geçmişi imzalı token'da (HMAC, `JWT_SECRET`) taşınır: sunucu durum tutmaz, istemci
  sayıyı uyduramaz. Puan: n. tahminde bilirse 9-n (1-8), bilemezse 0. Paylaşım ad içermeyen emoji ızgarası
  (`Daily Player 4/8`). Günlük + Practice (rastgele oyuncu), girişli günlük tek kayıt, misafir localStorage + seri.
  API: `GET /api/arcade/daily/players|start`, `POST /api/arcade/daily/guess`.
- Testler: `tests/test_arcade_daily_player.py` (16), `frontend/tests/arcade.test.mjs` (+1).

### Bilinen eksik
- Daily Player: boy ve modifier verisi yalnızca 2013-14+ sezon dosyalarında var. Peak sezonu 2013 öncesi olan
  oyuncularda (cevap havuzunun ~%50'si boy, ~%67'si modifier) bu iki sütun "no data" (⬜) çıkar; yedek veri
  kaynağı eklenene kadar kısıt. Eski bir token tekrar kullanılarak aynı tahmin sayısında başka tahminler
  "denenebilir" (sunucu durumsuz); skor yine token zincirinden hesaplanır, liderlik eğlence amaçlıdır.
  İlk istek soğuk kayıt kurulumu nedeniyle ~4 sn sürer (sonra önbellekten).
- Chemistry: motor skorları dar aralıkta (rastgele beşliler bile en iyinin ~%75-90'ı), bu yüzden "% of best" yüksek
  çıkar; sıra (X / 252) ayrımı daha iyi gösterir ve ekranda birlikte verilir.
- Günlük oyunda cevap yeniden oynatılarak (aynı tur tekrar sorgulanıp) "gözetlenebilir"; skor yine sunucuda
  hesaplandığı için liderlik tablosu etkilenmez ama bir oyuncu önceden bakıp seçim yapabilir. Kalıcı çözüm sunucu
  oturumu gerektirir.

## v2.2.0 — 2026-12-07 (main'e çıktı)

### Eklendi
- **Paket takas önerileri**: Trade ideas artık 1×1'in yanında 2 ver 1 al, 1 ver 2 al, 3 ver 2 al ve 2 ver 3 al paketleri
  de öneriyor (tek takas ortağıyla). Sıra toplanamadığı için paketler yedek seviyesinin üstündeki değeri (VOR) toplar;
  rakip değerleri doğrusal toplar ("adil görünür" ölçüsü), biz sezonun kalanında yıldıza daha çok değer biçeriz
  (STAR_EXP=1.5): iki orta oyuncu bir yıldız etmez. Fazla oyuncu alınan paketlerde kadrodan bırakılacak en zayıf
  oyuncuların değeri kazançtan düşülür. Her şekilden en fazla 4 öneri (oyuncu başına şekil içinde 2); arayüzde
  "1 for 1 / 2 for 1 / 1 for 2 / 3 for 2 / 2 for 3" filtresi, kartlarda çok oyunculu iki taraf. Karta dokununca tüm
  oyuncular analizöre yüklenir.
- `adp_compare` satırlarına `ROS_VALUE` eklendi; `/trade/ideas` yanıtına `shapes` ve `unit_note`; öneri alanları
  `give` / `get` artık oyuncu listesi (önceden tek id).
- Testler: paket kuralları, "iki orta oyuncu yıldız almaz", fazla oyuncunun maliyeti, API'de beş şeklin hepsi ve
  önerinin analizöre doğrudan verilmesi.
- **Takas önerileri** (Trade sayfası, "Trade ideas" paneli): ADP kıyasındaki Sell high / Buy low sinyallerinden
  1'e 1 takas adayları. Mantık algı farkı: rakip oyuncuyu şimdiki sırasına göre, biz sezonun kalanına (ROS) göre
  değerlendiririz — verilen oyuncunun şimdiki sırası alınanınkinden kötü değil (%10 pay), alınanın ROS sırası daha iyi.
  Satılacak oyuncu sell_high ise öne çıkar; değilse "ucuza al" önerisi olarak yine listelenir. Karta dokununca seçim
  analizöre yüklenir, kararı mevcut sezon simülasyonu verir. Kadro satırlarında Sell high / Buy low etiketleri.
  Telefonda ilk 3 öneri + "Show more".
- `src/fantasy/trade_ideas.py` (trade_ideas, signal_map) ve `POST /api/fantasy/trade/ideas` (takas sayfasıyla aynı kadro
  kaynağı: picks / roster + league_seed; sezon içi veri yoksa 503 → panel gizlenir).
- Testler: öneri eşleştirme kuralları + API uçtan uca (sentetik sezon).

## v2.1.0 — 2026-12-06 (main'e çıktı)

### Eklendi
- **ADP vs actual** (`/basketball/fantasy/adp`): Yahoo sezon öncesi ADP'si (2026-10-05 anlık görüntüsü) ile sezon
  başından bugüne gerçekleşen değer sırası ve güncellenmiş projeksiyon (ROS) sırası yan yana. Her oyuncuya karar:
  Steal / On track / Bust / Waiver gem (ADP'siz ama ilk 150) / Small sample; ayrıca Sell high / Buy low sinyali
  (şimdiki sıra ↔ ROS ayrışması) ve hayal kırıklığında "Missed games" (maç kaçırma mı, üretim mi) nedeni.
  Totals (oynanan maçı sayar) / Per game (yalnız üretim, min. maç kapısı) seçimi, pozisyon / arama / sıralama filtreleri.
- `src/fantasy/adp_compare.py`: maç loglarından projeksiyon şeklinde gerçekleşen tablo kurar, mevcut değerleme
  motoruyla (valuation.value_players) formatın kendi ölçüsünde sıralar. Karar göreli: log2((ADP+15)/(sıra+15)), eşik ±0.5.
- `GET /api/fantasy/adp-compare` (api/fantasy_adp.py): format, teams, basis, min_gp, verdict, signal, position, team,
  search, sort, dir, limit, offset. Kaynak: sunucunun saatlik sezon içi işinin yazdığı
  `data/2026-27__player_gamelogs.parquet`; yoksa 503. Sonuç dosya mtime'larıyla önbellekte.
- `reference.adp_snapshot_date()`: ADP dosyasının başlığındaki anlık görüntü tarihi.
- Fantasy ana sayfası: sezon başladıysa "Draft assistant" kısayolunun yerini "ADP vs actual" alır; menüye ve
  breadcrumb'a eklendi.
- Testler: tests/test_fantasy_adp_compare.py (kararlar, sinyaller, uçtan uca sentetik sezon, API 503/sıralama/filtre).
- `fantasy` branch'i `main`'den (2a00b92, v2.3.0 sonrası) açıldı.
- Bu CHANGELOG.md dosyası eklendi.
