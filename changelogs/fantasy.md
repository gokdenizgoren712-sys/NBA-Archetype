# CHANGELOG — `fantasy` branch (changelogs/fantasy.md)

Kapsam: Fantasy basketbol — projeksiyonlar, draft, canlı skor ve formatlar
(api/fantasy*.py, config/fantasy_*.py, data/*fantasy*).

Bu dosya `fantasy` branch'indeki güncelleme notlarını tutar (v2.1.0'da kökteki
CHANGELOG.md'den buraya taşındı; kökteki dosya artık `main`'in birleşik sürüm notları). Her commit, aynı notları
commit mesajında da taşır. `main`'e sürüm PR'ı açılırken "Yayınlanmamış" bölümü
yeni bir sürüm başlığına (tarih + sürüm) taşınır.

Format: her giriş **Eklendi / Değişti / Düzeltildi / Kaldırıldı** başlıkları altında.

## [Yayınlanmamış]

## v2.20.1 — 2027-01-02

### Düzeltildi

- **Yayından sonra boş kalan Fantasy bölümleri:** yeni yayın maç kaydı dosyasını siliyor, ama "saatte bir çek" kaydı kalıcı diskte durduğu için dosya bir saate kadar geri gelmiyordu. Dosya yoksa bekleme artık 10 dakika (`api/fantasy_live.py`); dosya varken saatlik düzen aynı.

## v2.20.0 — 2027-01-02 (main'e çıktı)

### Değişti — marka rehberi 2.0 (fantasy sayfaları)
- `--fz-*` renkleri ve JSX'teki sabit griler/yeşil/kırmızı/altın ortak değişkenlere bağlandı. Altın üstü yazı `--on-accent`, altın parlamalar kalktı.
- Takasta verdiğin taraf fuşya, aldığın turkuaz; haftalık eşleşmede sen/rakip aynı çift (adlar yazılı). Mock'ta yeşil oyuncu rengi mor oldu.
- Beyaz dolu düğmeler çerçeveli ikincil. Emoji/metin karakterleri (💬 ✕ ▲▼ → ‹ › ⋯ ×) çizgi simge oldu.
- Dokunma alanı 44 px, yazı en az 12 px, kontrol köşesi 4 / panel 6; mono yalnız etiket ve sayıda.

### Düzeltildi
- 390/360 px'te taşmalar: ana sayfa draft sırası ızgarası (düğmeler üst üste biniyordu), oyuncu sayfası model/simülasyon tablosu. ADP'de iki etiketli satır sütunları kaydırmıyor.
- Soluk yazılar (mock boş pick numaraları, seçili plan satırı) 4,5 kontrastın üstüne çıkarıldı.

## v2.7.18 — 2026-12-14 (main'e çıktı)

### Eklendi — i18n (Faz 4 backend): asistan ve Yahoo `lang`
- **`POST /api/fantasy-assistant/chat`** opsiyonel `lang` ("en" | "tr", varsayılan "en"; büyük/küçük harf ve ilk 2 harf, bilinmeyen/boş → en). `llm.chat_system(lang)`: sistem isteminde "plain English" yerine TR için
  "Answer in Turkish (natural, casual 'sen' tone; keep player names, stat abbreviations and archetype names in English)". Dil farklıysa sistem bloğu farklı → önbellek öneki ayrı (bağlam bloğu aynı). Boş-yanıt yedek
  mesajı da dile göre ("Bir cevap oluşturamadım — soruyu biraz farklı sorabilir misin?"). Araç açıklamaları/model girdileri İngilizce kalır.
- **`GET /api/fantasy/yahoo/connect?lang=`**: Yahoo authorize `language` = `en-us` | `tr-tr` (bilinmeyen → `en-us`).
- Testler +4 (TR talimatı + ayrı önbellek öneki, bilinmeyen dil → EN, yerelleştirilmiş yedek mesaj, authorize dili). Ağ/LLM çağrısı yok. `pages/fantasy/*` UI metinlerine dokunulmadı (frontend dalı çeviriyor).

## v2.7.8 — 2026-12-13 (main'e çıktı)

### Düzeltildi — Yahoo 403 kök nedeni: Fantasy API erişimi ayrı onay ister + guid yedeği
- **Kök neden (Yahoo belgesi, sports.yahoo.com/developer/access)**: Fantasy Sports API erişimi ayrı başvuru ister ("Each application is reviewed by the Yahoo Fantasy Sports team… read access only"); onaysız
  uygulamanın token'ı çalışır ama `fantasysports.yahooapis.com` 403 verir. Başvuru Gökdeniz'de; onay gelene kadar kullanıcıya dürüst mesaj: "Yahoo hasn't approved this app for Fantasy data yet. Use screenshots meanwhile."
- **guid yedeği**: `get_token` yanıtındaki `xoauth_yahoo_guid` Yahoo belgesinde "deprecated" → yoksa bağlantı yine kurulur (guid NULL), ilk başarılı `users;use_login=1` yanıtındaki guid benimsenir; başka Primary Arch
  hesabında bağlıysa bu bağlantı geri alınır (409 "That Yahoo account is already connected to another Primary Arch account."). Testler +1.
- Not (belge): authorize/get_token belgesinde PKCE ve `scope` parametresi yok (izin uygulama ayarından gelir); token alımı çalıştığı için zararsız, dokunulmadı.

## v2.7.7 — 2026-12-13 (main'e çıktı)

### Düzeltildi — Yahoo canlı log: 403 + "502'yi ağ geçidi yutuyor"
- **Canlı log**: Yahoo'ya OAuth/token değişimi başarılı, ama `users;use_login=1/games;game_codes=nba;seasons=2026/leagues` çağrısı **403 Forbidden** döndü (`yahoo api status=403 path=users`) → bu bir izin/erişim sorunu,
  ayrıştırma değil. Önlem: 403'te kullanıcıya eyleme dönük mesaj ("Yahoo refused access (403). … Fantasy Sports → Read … disconnect and reconnect."), Yahoo'nun hata gövdesinin ilk 300 karakteri loglanır
  (`body=…`), istek başlığından `Accept: application/json` kaldırıldı (yalnız `format=json`), açık `User-Agent` eklendi.
- **Neden "Request failed (502)" görünüyordu**: uygulamanın 502 yanıtları Railway ağ geçidince kendi sayfasıyla değiştiriliyor (JSON mesaj kayboluyor). Yukarı akış (Yahoo / LLM) hataları artık **424** döner
  (mesaj istemciye ulaşır); 401 yine 409'a, 429 429'a eşlenir. Asistanın LLM hatası da 502 → 424. Testler güncellendi (+1: 403 mesajı + gövde logu).

### Düzeltildi/Eklendi — Yahoo canlı ilk deneme: 502 teşhisi
- Canlıda "Yahoo is connected" + lig listesi "Request failed (502)" (gövdesiz 502 = ağ geçidinden; uygulamamızın kendi hataları JSON `detail` taşır). Kök neden LOGSUZ doğrulanamadı; olası: deploy/yeniden başlatma
  penceresi ya da Yahoo yanıt şeklinin belgeden farklı olması. Önlem: (1) her Yahoo çağrısı `yahoo api status=… path=… ms=…` loglanır (token/kod yok); (2) ayrıştırma hatası artık JSON 502
  ("Yahoo sent data we couldn't read yet…") döner ve loga yanıtın YALNIZ anahtar yapısı yazılır (`yahoo … not understood: … shape={…}` — değer yok) → canlıda şekil farkı tek bakışta görülür; (3) httpx zaman aşımı 15 sn
  (bağlanma 5 sn); (4) istemci gövdesiz 502/503/504'te "The server didn't answer … try again in a minute" der; League Assistant'ta "Try loading leagues again" düğmesi. Testler: pytest +2, node güncel.

## v2.7.6 — 2026-12-13 (main'e çıktı)

### Eklendi — Yahoo kapsam eki (ana ekran kartı, dördüncü roster kaynağı, return-to, Ayarlar)
- **Fantasy ana ekranı** (`/basketball/fantasy`): belirgin `YahooCard` — bağlı değilse "Connect your Yahoo league"; bağlıysa lig adı + son senkron + "Open League Assistant". Anahtarlar yoksa kart hiç görünmez.
- **"Yahoo roster" kaynağı** (`useRosterSource` / `RosterSourceBar`): Simülatör, Takas ve Bu hafta'da dördüncü kaynak. `GET /api/fantasy/yahoo/roster?size=N` kullanıcının içe aktarılmış takımının eşleşen
  oyuncularını döner; format kadro boyutundan büyükse DEĞERE göre en iyi N alınır (dışarıda kalanlar çubukta yazar), eşleşen sayısı yetmezse kaynak pasif ("Only k of N Yahoo players could be matched"). Yahoo roster kullanılabilirse varsayılan kaynak odur.
- **Giriş → otomatik Yahoo onayı (return-to)**: giriş yapmamış biri düğmeye basarsa mevcut giriş/kayıt ekranına `?next=/basketball/fantasy/league-assistant?connect=yahoo` ile gider (güvenli yol, `safeNextPath`); dönünce
  sayfa `?connect=yahoo`'yu görür, giriş yapılmışsa doğrudan Yahoo onayına yönlendirir (parametre önce temizlenir → döngü yok). "Sign in with Yahoo" ile hesap açma YOK (OpenID izni alınmadı).
- **Tek Yahoo hesabı ↔ tek Primary Arch hesabı**: `yahoo_connections.guid` benzersiz; başka hesapta bağlı bir Yahoo hesabı bağlanmaya çalışılırsa callback `?yahoo=error&reason=in_use` ("That Yahoo account is already connected to another Primary Arch account."), mevcut bağlantı korunur.
- **Ayarlar → Connections**: "Connected accounts: Yahoo Fantasy — Disconnect" satırı (bağlı değilse "Connect" → Fantasy ana ekranı). Testler: pytest +2 (guid kuralı, roster ucu), node +1.

## v2.7.5 — 2026-12-13 (main'e çıktı)

### Düzeltildi (sürümde)
- Hesap silinince `fa_leagues.yahoo_user_id` boşaltılır ve `yahoo_oauth_pending` satırları silinir (`_delete_account`); şema bekçisi testi bunu yakaladı.

### Eklendi — League Assistant: "Connect Yahoo league" (Yahoo Fantasy Sports API, OAuth 2.0, `fspt-r`)
- Sitenin giriş yöntemi DEĞİL: mevcut hesaba bağlanan bir lig kaynağı; ekran görüntüsü yolu yedek olarak durur. **YAHOO_CLIENT_ID / YAHOO_CLIENT_SECRET yoksa özellik
  kapalı** (status.configured=false, uçlar 503, düğme gizli, test/CI etkilenmez). Redirect URI varsayılan `https://primaryarch.net/api/fantasy/yahoo/callback`
  (`YAHOO_REDIRECT_URI` ile değişir; `YAHOO_FRONTEND_URL` dönüş kökü).
- **Uçlar** (`api/fantasy_yahoo.py`, `/api/fantasy/yahoo/*`): `GET /connect` (giriş gerekli; **{url} döner** — tarayıcı gezintisi Authorization başlığı taşıyamadığından istemci
  adrese kendisi gider), `GET /callback` (kimlik imzalı state'ten; her sonuç `…/league-assistant?yahoo=connected|error` yönlendirmesi), `GET /status`, `GET /leagues` (güncel sezon
  Yahoo NBA ligleri), `POST /leagues/import`, `POST /sync/{id}` ("Sync now": 5 dk'dan sık atlanır, `force=true` zorlar; yalnız bağlayan kişi), `GET /leagues/{id}/summary`, `POST /disconnect`.
- **Güvenlik**: state = HMAC imzalı, kullanıcıya bağlı, 10 dk, tek kullanımlık (DB nonce) + **PKCE S256** (verifier sunucuda). Access/refresh token **Fernet ile şifreli**
  (`yahoo_connections`; anahtar JWT_SECRET'tan türetilir — sır döndürülürse kullanıcı yeniden bağlanır), süresi dolunca (ya da 401'de) otomatik refresh. Kod/token/secret
  loglanmaz; uvicorn erişim günlüğü `?code=&state=` değerlerini maskeler (filtre). Yahoo 401'i istemciye 401 olarak DÖNMEZ (409, çünkü site 401'de oturumu kapatır). `cryptography` requirements'a eklendi.
- **Eşleme**: Yahoo takım/kadro → `fa_teams`/`fa_roster` (ekran görüntüsü akışıyla AYNI biçim; sohbet/trade/waiver mantığı değişmedi), oyuncular mevcut `NameIndex` ile, eşleşmeyenler yanıtta
  listelenir. Scoring ayarı → `9-cat | 8-cat | roto | points` (özel kategori seti uyarıyla 9-cat). Bağlayan kişinin takımı `my_team_id` olur. Matchup (haftalık), son hareketler, `percent_owned`
  (`yahoo_pct_owned` günlük anlık görüntü) saklanır; biri başarısız olsa kadro senkronu bozulmaz. Günde bir otomatik yenileme (arka plan işi, tur başına ≤5 lig; `YAHOO_AUTO_SYNC=0` kapatır).
- **Sohbet**: Yahoo bağlıysa bağlamda `yahoo` bloğu (bu haftanın matchup'ı, son lig hareketleri) ve waiver adaylarında gerçek `owned_pct` / `owned_change_7d`. **Content Studio** "geçen hafta"
  waiver yükselenleri: Yahoo ownership verisi varsa gerçek değişimle sıralanır (yoksa üretim proxy'si).
- **Frontend**: "Connect Yahoo league" (İngilizce), Yahoo lig seçici + "Import league", son senkron zamanı, "Sync now", "Disconnect Yahoo", dönüş mesajları (`?yahoo=`), eşleşmeyen oyuncular.
- **CANLIDA DENENMEDİ**: bulut ortamından api.login.yahoo.com / fantasysports.yahooapis.com'a erişim yok; testler Yahoo'nun belgedeki iç içe JSON şekline göre ELLE yazılmış sahte yanıtlarla
  (`tests/test_fantasy_yahoo.py` +15, node +3). Doğrulanmamış varsayımlar: JSON ağaç şekilleri (özellikle matchup/transactions/percent_owned), `players;player_keys=…/percent_owned` yolu,
  PKCE'nin Yahoo'da kabulü, `users;use_login=1/games;game_codes=nba;seasons=2026` sorgusu ve sezon yılı (2026-27 → "2026"). İlk canlı denemede `sync` yanıtındaki `warnings` / `unmatched` bakılmalı.

## v2.7.3 — 2026-12-13 (main'e çıktı)

### Eklendi — Admin Content Studio: Fantasy "geçen hafta" tablosu
- **`GET /api/admin/content/fantasy-week?week=YYYY-Www[&refresh=1]`** (yalnız admin; `week` yoksa son TAMAMLANMIŞ fantezi haftası, Pzt→Paz ET,
  `{season}__fantasy_weeks` takvimi; All-Star birleşik hafta iki ISO haftasını da karşılar) ve **`/fantasy-week/weeks`** (seçilebilir haftalar, anlık görüntü var mı).
  Yanıt genel tablo sözleşmesi: `{title, week, range, generated_at, sections:[{id, title, columns:[{key,label,type}], rows, note?}]}`; kolon tipleri
  `rank|text|int|num|pct`. LLM çağrısı yok; hesap `src/fantasy/week_table.py` (maç bazlı `{season}__player_gamelogs.parquet`, sunucuda saatlik güncellenir).
- **Bölümler**: `fp_leaders` (haftanın en çok fantezi puanı — Yahoo H2H puanlama: PTS 1, REB 1.2, AST 1.5, STL 3, BLK 3, TO −1; ESPN'in varsayılanı farklı),
  `cat_leaders` (haftalık 9-cat değer: rotasyon havuzunda kategori z toplamı, FG%/FT% hacim etkisi, TO ters), `over` / `under` (gerçek puan − taban × oynanan maç;
  taban = haftadan önceki sezon ortalaması (≥6 maç), yoksa projeksiyon), `risers` (waiver yükselenleri — sahiplik verisi yok → proxy: haftadan önceki puan/maç sırası >100 olup
  puan/maç ve dakikası en çok artanlar), `schedule` (takım başına bu hafta oynanan maç + sonraki haftanın maç sayısı / B2B / lig ortalamasına göre avantaj).
- **Pazartesi otomatik anlık görüntü**: `api/fantasy_week.py` arka plan işi (fantasy_live düzeni) son tamamlanmış hafta için Pazartesi 08:00 ET'den sonra (loglar haftanın sonuna
  ulaştıysa) `fantasy_week_snapshots` tablosuna yazar; tamamlanmış hafta bir kez hesaplanıp saklanır, `refresh=1` yeniden hesaplar; tamamlanmamış hafta saklanmaz. Kapatmak:
  `FANTASY_WEEK_SNAPSHOTS=0` / `RANKIT_BACKGROUND_JOBS=0`. Testler `tests/test_fantasy_week.py` (+13, sahte veri; stats.nba.com'a erişim yok).
- Sınırlar: gerçek loglarla bulutta denenemedi (erişim yok); "over/under" tabanı sezon ortalaması olduğundan sezon başında projeksiyona düşer; waiver "yükselen" sahiplik değil üretim proxy'si.

## v2.6.3 — 2026-12-09 (main'e çıktı)

### Eklendi — Tek maç simülatörü (NBA Kupa finali videosu)
- **`python -m src.fantasy.matchup --home TEAM --away TEAM --sims 50000 --neutral --as-of 2026-12-08 [--out "A,B"] [--questionable "X:0.5"]`**
  (`src/fantasy/matchup.py`). Takım adı/kısaltma serbest ("BOS", "Boston", "Celtics"). Rapor + JSON + Türkçe özet + 4 PNG →
  `docs/matchup/<AWAY>@<HOME>_<as-of>/` (`report.md`, `result.json`, `ozet_tr.txt`, grafikler: fark dağılımı, toplam sayı baremleri,
  kazanma %, oyuncu PRA). 50.000 simülasyon **~1 sn** (tüm komut ~2 sn).
- **Takım katmanı**: B-Ref ORtg/DRtg/Pace (önbellek `data/2026-27__team_ratings.json`, `--refresh-ratings` ile tek istek; as-of etiketli),
  lige doğru küçültme, saha avantajı yalnız `--neutral` değilse; fark ~ N, toplam ~ N (σ'lar backtest'ten), uzatma ≈ %6 (ölçülü bant),
  uzatma puanları. **Oyuncu katmanı**: projeksiyon per-dakika oranları, 10 kişilik rotasyon (240 dk), `--out` / Bernoulli `--questionable`,
  eksik oyuncunun puan payı takımın beklenen puanını düşürür (yedekler %75'ini geri alır; savunma etkisi modellenmedi), takım puanı
  oyuncular arasında Gamma ağırlıklarıyla bölüşülür (tutarlı toplam), REB/AST/STL/BLK/3PM negatif binom (world.DISPERSION).
- **Çıktı**: kazanma %, skor/fark/toplam medyan + P10–P90, toplam (5 barem) ve fark (±2.5…9.5) geçme olasılıkları, uzatma %, her oyuncu için
  PTS/REB/AST/3PM/PRA medyan + P10–P90 + x.5 barem merdiveni (üst olasılığı), "dikkat edilecek oyuncular" (kazanma korelasyonu × PRA sd ve en oynak).
- **Backtest** (`--backtest` → `data/matchup_backtest.json`, takım katmanı, son 10 sezon, ~12.000 maç, yalnız maç öncesi sezon-içi sonuçlar):
  kazanma Brier **0.216** (yazı-tura 0.250, ev-oranı sabiti 0.246), log-loss 0.621 (0.693), kalibrasyon bin'leri ±0.02 içinde;
  toplam sayı MAE **14.8** (sezon ortalaması 16.9); fark MAE 10.5 (sıfır 11.9). Ölçülen: n0=5, HFA 2.2, σ_fark 13.4, σ_toplam 18.7, ρ≈0.
  **Oyuncu katmanı backtest EDİLEMEDİ** (geçmiş oyuncu maç logu yok) — dakika/kullanım payları projeksiyondan, gürültülü.
- Örnek raporlar: `docs/matchup/SAS@BOS_2026-12-08`, `docs/matchup/HOU@BOS_2026-12-08` (bugünkü iki aday; finalistler belli değil —
  Cuma `--home/--away` ile tek komut). Testler: `tests/test_fantasy_matchup.py` (+10). matplotlib yalnız grafikler için (`pip install matplotlib`).

### Değişti — Asistan takasları: kabul edilebilirlik + serbest takas soruları
- **Kök neden**: model yalnız önceden hesaplanmış `trade_candidates` görüyordu ve öneriler rakibin kabulünü hesaba katmıyordu.
- **Yeni takas motoru** (`src/fantasy_assistant/trades.py`, `TradeDesk`): her takas İKİ TARAFIN gözünden değerlendirilir. Birim = VOR
  (yedek seviyesi gerçek lig boyutuna göre: 12 takım × 13), `STAR_EXP=1.5` yıldız primi HER İKİ taraf için; rakip kendi gözünden
  kazanır/kaybeder. İhtiyaç ayarı (çarpan 0.92–1.10): kategori formatında takımın kategori toplamları lig içinde sıralanır, zayıf
  kategoriler daha çok ağırlık alır; puan formatında POS_GROUP (G/F/C) derinliği. Fazla oyuncu alan taraf kadrosunun en zayıfını bırakır.
  Girilmemiş takımların oyuncuları "serbest" sayılmaz (aksi halde ekleme kazancı şişiyordu).
- **Kabul**: `p = lojistik(rakip_kazancı/0.05)`; etiket likely (p≥0.5) / possible (≥0.2) / long shot (≥0.05) / unlikely. **unlikely (lopsided)
  hiçbir öneri listesinde çıkmaz**; sıralama = bizim kazancımız × p. Her öneride `my_gain`, `partner_gain`, `acceptance`, `accept_prob`.
  Sezon içi `trade_ideas` çıktısı da aynı filtreden geçer (`rescore`). Eşikler sezgisel, backtest edilmedi.
- **Model araçları** (`llm.chat_answer`): `evaluate_trade(give, get, partner_team?)` (iki taraf skoru + kabul + zayıf kategoriler + bırakma
  notları; isimler aksan/küçük harf/tek kelime soyad toleranslı, bulunamazsa `did_you_mean` → model kullanıcıya sorar) ve
  `find_trades(target_player?, partner_team?, give_player?, position_or_category?)` (kısıtlı arama, kabul edilebilir adaylar).
  Hesap deterministik; model yalnız açıklar. Paylaşılan ligde "ben" = üyenin `my_team_id`'si. Sistem promptu: belirli takas →
  evaluate_trade, yeni fikir → find_trades, kabul etmeyecek takası önerme, etiketi söyle.
- **Maliyet**: araç turu en fazla 3 (son çağrı `tool_choice: none`), Sonnet effort low; araçlar + sistem + bağlam önbellek önekinde
  (canlıda tüm tur çağrılarında cache_read=4126). HER API yanıtı faturalanır; yalnız ilki kotadan sayılır; her ek çağrıdan önce aylık/günlük
  bütçe kapısı tekrar kontrol edilir (aşılırsa 429). Canlı duman testi (3 takas sorusu): 12 çağrı, ~$0.03, toplam ~$0.05.
- Testler +10 (kabul filtresi, evaluate iki taraf, find kısıtları, araç döngüsü sahte istemciyle, tur sınırı, faturalama, bütçe kapısı).

### Değişti — League assistant masaüstü/mobil yerleşim
- **Masaüstü (≥1024px)**: sol = lig/takımlar (ana sütun; kadrolar çok sütunlu ızgara, ekran görüntüsü yükleme, üyeler; kendi içinde
  kayar), sağ = sohbet paneli (360–460px, sabit; mesaj listesi iç kaydırma, giriş kutusu altta sabit). `.fz` kendi kaydırmasını
  yaptığı ve `<main>` overflow-hidden olduğu için split sayfa `.fz`'nin kalan yüksekliğini (bar 56px) doldurur; sayfa kesilmez.
  Sağda boş alan kalmaz; lig yokken de panel görünür ("Create or join a league to start chatting").
- **Dar ekran (<1024px)**: takımlar tam genişlik; sohbet sağ alttan "Ask assistant" yüzen düğmesi → tam ekran sheet
  (✕ kapat; `visualViewport` ile klavyeyle giriş kutusu görünür kalır; hedefler ≥44px; sohbet durumu kapanınca kaybolmaz).
- Lig varken "Add your league" formu "+ Add another league" altına katlandı (takımlar öne çıksın).
- Giriş yapılmamış / coming soon durumları eski dar tek sütun düzeninde kalır.

## v2.5.1 — 2026-12-08 (main'e çıktı)

### Eklendi — Davet linkinde giriş sonrası dönüş
- Mevcut `?next=` mekanizması (Login/Register/GoogleSignIn, `lib/safeNext.js` — yalnız site-içi yol; `//`, `/\`, şema, kontrol
  karakteri reddedilir) kullanıldı, yeni mekanizma yazılmadı. Asistan sayfasındaki "Sign in" artık
  `/login?next=/basketball/fantasy/league-assistant?join=KOD` açar (`assistantNext`; kod yalnız `[A-Za-z0-9_-]{6,64}` ise eklenir);
  girişten sonra sayfa kodla açılır ve otomatik katılır. `SignInPrompt`'a opsiyonel `next` eklendi. Node +1 test.

### Eklendi — Paylaşılan lig (Fantasy Assistant)
- **Üyelik**: `fa_league_members` (league_id, user_id, role owner|member, my_team_id, joined_at). Lig oluşturan owner. Davet kodu
  (`fa_leagues.invite_code`, 12 karakter ~72 bit, `secrets.token_urlsafe`): `POST /leagues/join {code}` (idempotent; geçersiz/iptal
  → 404; lig başı 20 üye), `POST /leagues/{id}/invite` (yeni kod, eskisi anında geçersiz), `DELETE …/invite` (iptal). Kodu yalnız owner
  görür. `GET /leagues` üye olunan ligleri `role` + `my_team_id` ile döner; `GET /leagues/{id}` `members` (yalnız username) döner.
- **Ortak kadrolar**: her üye takım ekleyebilir/güncelleyebilir (ekran görüntüsü → taslak → onay); `fa_teams.updated_by/updated_at`
  ("updated 2 days ago by X"). Lig silme, takım silme, davet yönetimi yalnız owner (üyeye 403); üye olmayana her uçta 404.
- **is_mine artık ÜYE başına**: `PUT /leagues/{id}/my-team {team_id|null}` ve `PUT …/team` içindeki `is_mine` (= sahiplen). Bir takım
  tek üyeye ait; başkasındaysa 409 ve hiçbir şey kaydedilmez. Sahiplenen takım silinirse bırakılır.
- **Chat kişisel**: "benim takımım" = o üyenin `my_team_id`'si (seçmediyse 409 + "Pick which team is yours first"); geçmiş istemcide,
  kullanıcıya özel (sunucuda ortak sohbet yok). Waiver havuzu tüm kadrolardan. Kota/bütçe soran/yükleyen KİŞİYE (değişmedi).
- **Migration** (`init_db`, idempotent): mevcut ligler için owner üyeliği + `is_mine` → `my_team_id` (yalnız üyeliği olmayan ligler;
  tekrar çalıştırmak kullanıcının sonraki seçimini ezmez). Eski `fa_teams.is_mine` sütunu artık okunmuyor (geri dönüş için duruyor).
- **Frontend**: "Invite — copy link" / yeni link / kapat (owner), üye listesi, takım kartında "updated … by X", "This is my team" /
  "Not my team" üye bazında, başkasının takımı kartta kullanıcı adıyla; `?join=KOD` linkiyle gelen girişsiz kullanıcı giriş sonrası
  otomatik katılır (kod sessionStorage'da, URL'den temizlenir). Testler: pytest +8 (üye olmayan, kodla katılım, iptal/yenileme,
  iki üye ayrı sohbet, sahiplenme çakışması, owner-only, migration), node +3.

## v2.5.0 — 2026-12-08 (main'e çıktı)

### Eklendi
- **`scripts/fa_live_smoke.py`**: Fantasy Assistant'ın GERÇEK Anthropic API ile canlı duman testi (geçici DB, uygulamanın
  kendi TestClient/llm yolu, anahtar yalnız `ANTHROPIC_API_KEY="$FA_TEST_ANTHROPIC_KEY" python scripts/fa_live_smoke.py`
  ile tek komuta verilir; çağrı başı usage/USD yazar, bütçe tavanı 0.50$). a) PNG ekran görüntüsü (Haiku, 13 oyuncu,
  kısaltılmış + aksanlı isim) + bulanık görselle Sonnet yeniden deneme; b) 2 takımlı lig chat + cache_read kontrolü.
- `llm.describe_error()`: 502 loglarında istisna türü + HTTP `status_code` + API hata type/message (anahtar maskeli).

### Düzeltildi
- **Okunamayan ekran görüntüsü**: Haiku + Sonnet ikisi de oyuncu çıkaramazsa boş taslak yerine `422 {code:"unreadable",
  message:"Couldn't read this screenshot — try a sharper, full-screen capture of the roster page."}`; bu istek kotadan
  sayılmaz (harcama `llm_usage`'da kalır, `counts=0`). +1 test.
- **Prompt caching hiç çalışmıyordu**: cache breakpoint yalnız kısa `CHAT_SYSTEM`'e (~250 token) konmuştu, Sonnet'in min.
  önbellek uzunluğunun altında → `cache_read=0`. Lig bağlamı artık sistem bloğunun SONUNDA (cache breakpoint onda),
  geçmiş + soru ardından; canlıda 2. çağrıda `cache_read_input_tokens=3201`, çağrı maliyeti ~$0.0103 → ~$0.0033.
- `stop_reason` `refusal`/`max_tokens`/`pause_turn` olduğunda uyarı loglanır (boş yanıt zaten nazik yedek mesaja düşer).
- Canlı test sonucu: `output_config.format` json_schema, `effort: "low"`, model id'leri (`claude-haiku-5-5`,
  `claude-sonnet-5-5`), görsel base64/media_type şekli doğrulandı — değişiklik gerekmedi. Mock testleri yeni bağlam
  yerleşimine göre güncellendi (+2 test).

## v2.4.0 — 2026-12-07 (main'e çıktı)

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

### Düzeltildi
- `tests/test_fantasy_assistant.py` paylaşılan IP hız-sınırı kovasını (`api.main._RL`) doldurup sonraki modülde (`test_fantasy_phase2`) 429 ürettiriyordu; kova artık testten önce/sonra temizleniyor (ayrıca `tests/conftest.py`'de her test öncesi sıfırlama).

## v2.3.0 — 2026-12-07 (main'e çıktı)

### Eklendi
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

### Bilinen eksik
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
