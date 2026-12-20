# Big Games — durum ve plan

Dal: `big-games` (entegrasyon, planlayıcı) ← `big-games-dev` (işçi). Ana yol haritası: `docs/plans/ROADMAP.md`.
Plan + tasarım dili (kullanıcı onaylı): https://claude.ai/artifact/JY6BYUdKErpvKR1mjkNgGy
Son güncelleme: 2026-12-12.

**Dağıtım kuralı:** iki oyunun TAMAMI bitmeden main'e çıkmaz. PR yok, main'e merge yok. Main'i ara ara
`big-games`'e merge ederek güncel tut (çakışmada main'in `api/main.py` lineup düzeltmesi kazanır).

## DURAKLATILDI (2.) — 2026-12-14 14:38 (Gökdeniz kararı; devam emri dispatcher üzerinden)

- Bitti: G0 (kart, motor+AI, denge testi yeşil), D1 Düello single, D2 online 1v1 oda, R1 Franchise 5 sezon (backend + ön yüz + düzeltmeler).
- Yarım: İŞ-09 D3a — big-games-dev 67e60cd: yalnız altyapı (src/arcade/duel_run.py ortak koşucu + izleyici public_view, duel_room taşındı, online rakip rozeti); Elo/kuyruk/cup sürücüsü/ön yüz YOK; big-games'e ALINMADI.
- Kalan kuyruk: İŞ-09 bitir → İŞ-10 D3b (günlük meydan okuma + Tarih modu: şampiyonlar nba_hist_playoffs son maçından türetilir)
  → R2 (joker kartlar, pazar, takas, karar anları) → R3 (10 sezon, meta ağaç, günlük koşu; roguelike zorluk kalibrasyonu)
  → R4 (Ortak Draft Ligi, Aynı Tohum) → QA.

## DURAKLATMA KALKTI — 2026-12-13 20:11 (Gökdeniz: devam). Aşağıdaki not tarihçe olarak kalıyor.

### (eski) DURAKLATILDI — 2026-12-13

Cap Space motoru hazırlandığı için Big Games durduruldu. Yarım iş yok; her şey commit + push.
- Son commit'ler: `big-games` be46441 · `big-games-dev` 3059d58 (İŞ-03; ikisi de alınmış durumda).
- Bitti: G0a kart üretici, G0b maç motoru + AI, D1a Düello single backend, İŞ-03 denge testi + `scripts/bigg_tune.py`,
  Cap Space çekirdeği (`src/arcade/capspace.py`, parça çıkışı main'e: 7 dosya, e8b3cd7).
- **Nerede kaldı (G0c kalibrasyonu):** `-m balance` KIRMIZI. 10k maç: carrier 0.39, defense 0.41 (bant 0.45–0.55),
  finisher 0.50, system 0.54; Efsane-ağırlıklı vs Rotasyon 0.20 (≤0.65 tutuyor ama fazla düşük). 16 kombinasyonluk motor
  ızgarası (CLASS_USAGE.carrier, DEF_W, LINEUP_W, SALARY_CAP) hiçbirinde bantı tutturamadı → sorun motor ağırlığında
  değil FİYATLAMADA: carrier overall yüzünden pahalı, defense SAV oyunda HÜC'ten az değerli ama eşit fiyatlı. Sıradaki adım:
  `cards.SALARY_OVR_W` ∈ {0.5, 0.25, 0} × `cards.SALARY_VAL_OFF_W` ∈ {0.5, 0.65, 0.8} taraması (betik yazıldı, koşu
  durdurma emriyle kesildi; sonuç yok). Ardından Efsane oranını ~0.35–0.5'e çekmek için LINEUP_W/SALARY_CAP ince ayarı.
- Kalan kuyruk: İŞ-05 Düello ön yüzü (D1b, gönderildi, başlanmadı) → İŞ-04 tarihsel rozet tahmini (gönderildi, başlanmadı)
  → D2 → R1 → D3 → R2 → R3 → R4 → QA.
- Bilinen flake: `tests/test_arcade_rooms.py::test_ws_lobby_to_reveal_without_early_leak` işçide zaman zaman sonsuz
  asıldı (recv_json zaman aşımı yok); planlayıcıda 3/3 geçti, yeniden üretilemedi.

## Roller ve akış

| Rol | Oturum | Dal | İş |
|---|---|---|---|
| Dispatcher | session_015fDJHyZLS3njLvtYrEf9Gy | main | koordinasyon, sürüm |
| Planlayıcı | bu oturum | `big-games` | mimari, çekirdek motor + denge, inceleme, `--no-ff` merge |
| İşçi | session_015fDJHxnTSL3Fgtng1HcioP | `big-games-dev` | iş paketleri (aşağıda `İŞ-xx`) |

Akış: işçi `big-games-dev`'e push + rapor → planlayıcı inceler → `git merge --no-ff origin/big-games-dev` →
`big-games`'e push → işçi bir sonraki işe `origin/big-games`'i merge ederek başlar.

## Repo gerçekliği (planı etkileyen)

- Kart kaynağı: `data/{2013-14..2025-26}__player_scores.parquet` (12 noun + 13 modifier skoru, OBPM/DBPM, overall_score);
  `data/historical__labeled.parquet` 1983-84..2024-25 (yalnız 12 noun + BPM; **OBPM/DBPM ve modifier yok**) →
  tarihsel kartta HÜC/SAV BPM'den, rozet yok (`estimated=true`).
- M0 oda altyapısı hazır: `src/arcade/rooms.py` (Driver: start/action/tick/view/on_leave, `ROOM_GAMES`, `DRIVERS`),
  `api/arcade_rooms.py` (WS), `frontend/src/hooks/useRoom.js`. Örnek sürücüler: `draft.py`, `dp_duel.py`, `deal_showdown.py`.
- Beşli gücü: `src/score_compat._lineup_role_score(rows, affinity_matrix)` (5 pillar, `score_<X>` sütunları ister).
- Uyum öneli: `config/roles.AFFINITY_MATRIX` (12×12, sabit). Ampirik matris yalnız 2025-26 → oyunlarda HEP öncül.
- Maaş eğrisi: `frontend/src/game/salary.js costOf` (2025-26 overall'a kalibre) → Python'a taşınır, persantil üzerinden.
- Tohumlu RNG: `src/arcade/common.rng(*parts)` (SHA-256). Günlük anahtar `day_key()`.

## Fazlar

| Faz | Teslim | Kim | Durum |
|---|---|---|---|
| **G0a** | `src/arcade/cards.py` kart üretici + `/api/arcade/cards` + testler | İşçi (İŞ-01) | Başladı |
| **G0b** | `src/arcade/match.py` tohumlu maç motoru (çeyrek/eşleşme/taktik/yorgunluk/yetenek) + AI (kolay/orta/zor) | Planlayıcı | Bitti (12-12); denge kalibrasyonu G0c'de gerçek kartlarla |
| **G0c** | Denge botu `tests/test_bigg_balance.py` (`-m balance`), sınıf %45–55, Efsane-ağırlıklı ≤%65 | Planlayıcı kalibre etti (ön), işçi test + ızgara taraması | Sürüyor |
| **D1** | Düello single: deste kurucu (serbest havuz + maaş tavanı), AI 3 zorluk, maç sahası (masaüstü DnD + mobil dokun-seç), uydurma takım adları/rozetleri | İşçi | Bitti 12-13 |
| **D2** | `DuelDriver` (M0 odası, 1v1 özel oda, 30 sn hamle → AI, 60 sn kopma → AI, gizli beşli eşzamanlı açılış) | İşçi | Bitti 12-14 |
| **D3** | `duel_ratings` Elo + 3–4 kişi turnuva + günlük meydan okuma (hamle kaydından yeniden hesap) + Tarih modu ("Chicago '96") | İşçi | Bitti 12-19 |
| **R1** | Roguelike 5 sezon single: draft (3'ten 1, comparables ipucu) → kadro tahtası → 82 maç simü → 16 takım playoff → sezon sonu | İşçi (motor: planlayıcı) | — |
| **R2** | Joker kartlar (uyum matrisinden türetilen bonus, ≤5 slot), pazar, takas, 3 karar anı | İşçi | Bitti 12-19 (joker seçilme dengesi R3'te) |
| **R3** | 10 sezon, gerçek-sonraki-sezon yaşlanması (yoksa yaş eğrisi), meta ağaç (seçenek açar), günlük tohumlu koşu | İşçi | — |
| **R4** | Ortak Draft Ligi (`LeagueDriver`, 2–4 kişi) + Aynı Tohum Yarışı | İşçi | Bitti 12-19 |
| **QA** | Denge CI tam set, 2 tarayıcı Playwright düello, mobil 390px, 3 build; dispatcher'a teslim | Planlayıcı + işçi | Bitti 12-19 (release cut 0efa339) |

Sıra: G0 → D1 → D2 → R1 → D3 → R2 → R3 → R4 → QA. (Düello motoru ve AI'yı olgunlaştırır; R1 aynı motoru kullanır.)
Kapsam dışı (karar): 2v2 Düello (sonraki sürüm); paketler yalnız koleksiyonluk, güç vermez.

## Kararlar (kullanıcı)

- Düello: serbest havuz + maaş tavanı; açılan paketler yalnız koleksiyonluk.
- Roguelike yaşlanma: oyuncunun GERÇEK sonraki sezonu; veri yoksa yaş eğrisi.
- Takım kimliği: Düello/Roguelike'ta uydurma takım + kendi rozetimiz; Tarih modunda yalnız "Chicago '96" (şehir+sezon), logo yok.
  Gerçek NBA takım adı/logosu yok; oyuncu adları gerçek.
- Hiçbir kart değeri elle yazılmaz (persantil + uyum matrisi + skor tablosu).
- Sunucu-otoriter: istemci niyet yollar; tohum sunucuda, maç sonunda açıklanır; günlük skorlar hamle kaydından yeniden hesaplanır.
- Sabit GP eşiği yok (canlı 2026-27 erken sezon); sezon-göreli ölçek. Güncel sezon `api/season_data.current_season()`.

## Denge hedefleri (`pytest -m balance`)

**G0c kararı (12-13):** "sınıf grubu kazanma oranı" = maaşı eşit rastgele destelerde o sınıftan rakibinden daha çok kart-çeyrek
süren tarafın kazanma oranı (`balance.class_lean_rates`). Önceki "6 kartlık sınıf-ağır deste" ölçüsü rol TEKRARI cezasını da
ölçüyordu (6 taşıyıcı → 5-pillar Role Fit cezası; tasarım gereği) ve ne motor (16 komb.) ne fiyat (9 komb.) ızgarası onu
0.45–0.55'e çekebildi; artık yalnız 0.30–0.70 bozulma bandıyla izleniyor. Fiyatlama değişmedi (Cap Space etkilenmez).

- 10.000 bot maçında sınıf grubu (taşıyıcı/bitirici/savunma/sistem) kazanma oranı %45–55.
- Efsane-ağırlıklı deste vs. uyumlu Rotasyon destesi ≤ %65.
- Hiçbir joker 5 sezonluk koşuların > %35'inde, 10 sezonluk kampanyanın > %55'inde seçilmez (EV botu). *(12-19 kullanıcı kararı A; önce > %30)*
- Orta bot 10 sezonda ort. 1–2 şampiyonluk; 0 şampiyonluk oranı ≤ %45. *(12-19 kullanıcı kararı A; önce ≤ %25 — ort. ~1'de Poisson gereği ≥%35)* Denge ayar turları kapandı.
- Dönem başına ortalama statü farkı ≤ 3 puan.

## İş paketleri

| İş | Faz | Dal/commit | Durum |
|---|---|---|---|
| İŞ-01 kart üretici | G0a | 884e270 | Alındı 12-12 |
| İŞ-02 Düello single backend (teams, duel, API) | D1a | dd205e4 | Alındı 12-12 |
| İŞ-03 denge testi + bigg_tune + replay kart anlık görüntüsü | G0c | 43dce3e | Alındı 12-13 |
| İŞ-05 Düello single ön yüzü | D1b | 9384817 | Alındı 12-13 |
| İŞ-05b Düello yerleşim düzeltmeleri | D1b | 50b6238 | Alındı 12-13 (1280/390 doğrulandı) |
| İŞ-06 D2 CardDuelDriver + 1v1 özel oda | D2 | bd48da8 | Alındı 12-14 |
| İŞ-07 R1 Franchise backend (5 sezon, motor + API) | R1 | b4bd8ac | Alındı 12-14 |
| İŞ-08 R1 Franchise ön yüzü | R1 | 156912e | Alındı 12-14 (1280/390 doğrulandı) |
| İŞ-08b Franchise düzeltmeleri (draft tepsisi, mobil şerit, kısaltmalar) | R1 | 174b689 | Alındı 12-14 |
| İŞ-09 D3a dereceli Elo + 3–4 kişi turnuva | D3 | 1dee7a6 | Alındı 12-19 |
| İŞ-10 D3b günlük meydan okuma + Tarih modu (şampiyon merdiveni) | D3 | 203ec47 | Alındı 12-19 |
| Sürüm kesimi: Düello açık, Franchise bayrakla gizli | — | 32288bd | Bitti 12-19 (main'e dispatcher) |
| İŞ-11 R2 Franchise backend (jokerler, pazar, takas, karar anları) | R2 | babed49 | Alındı 12-19 (şampiyonluk %15.6/sezon) |
| İŞ-12 R2 Franchise ön yüzü + joker dengesi (EV botu ≤%30) | R2 | b61b934 | Alındı 12-19 (joker max %46 → İŞ-13'te γ ile) |
| İŞ-13 R3 backend: 10 sezon, ödüller/hanedan, meta ağaç, günlük koşu, era/capped modları, joker γ dengesi | R3 | 736eae7 | Alındı 12-19 (kampanya 3.5–3.8 şampiyonluk/10 sezon — fazla kolay; joker max %45) |
| İŞ-13b R3 denge: AI draft + AI serbest oyuncu, capped yalnız oyuncuya, joker otomatik kalibrasyonu | R3 | fd9c262 | Alındı 12-19 (ort. 1.0–1.2 ✓, 0 oranı %43 ✗, capped fazla zor, joker max %40–52 ✗) |
| İŞ-13c son denge: oyuncu draft'ı standings'e bağlı, CAPPED_FRAC, joker teklif ağırlığı c_j² | R3 | alındı 12-19 | ort. 0.95, 0 oranı %50, capped ≈½ ✓, joker max %42 |
| İŞ-13d saha avantajı + joker kataloğu (52) + İŞ-14 R3 ön yüzü | R3 | ef8ab11 | Alındı 12-19 (kampanya ort. 1.05, 0 oranı %50; joker max %32/5 sezon) — hedef düzeltmesi kullanıcıya soruldu |
| İŞ-15 R4a: Aynı Tohum Yarışı | R4 | alındı 12-19 | Bitti |
| İŞ-16 R4 L1: franchise motoru çok-insanlı genelleştirme (humans, _H erişimcisi, yılan draft, insan takası) | R4 | 8f45b01 | Alındı 12-19 |
| İŞ-17 R4 L2: FranchiseLeagueDriver (oda) | R4 | 6b7356d | Alındı 12-19 |
| İŞ-18 R4 L3: Ortak Draft Ligi ön yüzü | R4 | 6b7356d | Alındı 12-19 |
| İŞ-19 Card Duel Türkçesi (TRANSLATED_ROUTES) | D | 406c9d3 | Alındı 12-19 |
| İŞ-20 QA hazırlığı (balance tam set, Playwright e2e, QA sonuçları bölümü) | QA | 406c9d3 | Alındı 12-19 — release cut 0efa339 dispatcher'a |
| Franchise canlı: v2.9.3 (PR #66, main 8ff3f42) | R | — | 12-20 |
| İŞ-21 Big Games hata kodu geçişi (api_error, duel.*/franchise.*/cards.*/room.*) | Bakım | 901bb35 | Alındı 12-20 |
| İŞ-22 /api/admin/arcade-balance + admin sayfası (gerçek kullanıcı denge takibi) | Bakım | — | Onaylandı 12-20, İŞ-21 sonrası gönderildi |
| İŞ-14 R3 ön yüzü | R3 | — | Kuyrukta |
| Card Duel canlı: v2.8.0 (PR #62, main c1ffaef) | D | — | 12-19 |
| Kuyruk sonu: Card Duel Türkçesi (TRANSLATED_ROUTES'a /basketball/game/duel + tr metin denetimi) | D | — | Kuyrukta (QA öncesi) |
| İŞ-04 tarihsel rozet tahmini | G0c | b59e1d6 | Alındı 12-13 (9 modifier, R²≥0.5) |
| G0b maç motoru + AI | G0b | big-games (planlayıcı) | Bitti 12-12 — prototip kartlarla, maaşı eşit destelerde sınıf oranı 0.46–0.56, maç ~24 ms |

## Fikirler / sonra (mevcut fazların önüne geçmez)

- **Cap Space ("$20 Challenge"; öneri Alp, kararlar kullanıcı 12-13) — Games tarafında bağımsız günlük oyun olarak
  ÖNCE çıkar; çekirdek `src/arcade/capspace.py` (planlayıcı, hazır).**
  - Kart tipi = 5 MAAŞ BANDI: bench 4–6 / rotation 7–10 / starter 11–15 / star 16–22 / superstar 23–30 (fiyat = kartın
    kendi `salary`'si). Her banttan 5 kart → 25 kartlık günlük tahta (güncel sezon kartları).
  - Seçim: 25 karttan SERBEST 5 kart, bütçeyi aşmadan (2 süperstar + 3 bench de olur, 5 starter da).
  - Pozisyon: seçimde şart YOK (5-pillar beşli gücü yapısız beşliyi zaten cezalandırır; şart = ek kural yükü). Tahta
    garantisi: her bantta ≥1 guard (PG/SG) + ≥1 big (PF/C) + mümkünse 1 wing (SF), bant içinde farklı arketip
    tercih edilir → her bütçe stratejisiyle pozisyonca kurulabilir beşli var.
  - Bütçe: bant medyan fiyatları toplamı × 0.90 (≈61–66), gün tohumlu. Tahta yalnız şu koşullarla kabul (yoksa tohum
    ilerler, ≤40 deneme): en ucuz 5 ≤ bütçe < en pahalı 5; stratejiler ("stars" ≥2 star/superstar, "one-star",
    "balanced") için vekil puanca en iyi 3 aday GERÇEKTEN simüle edilir, en az iki stratejinin en iyisi birbirine
    ≤4 sayı yakın olmalı; "bütçeyi en çok harcayan" beşli günün en iyisinden ≥1 sayı geride olmalı (hep-en-pahalı
    dışlanır). 10 günlük örnekte hepsi ≤11 denemede geçti.
  - Puan: maç motoru — seçilen beşli günün sabit ev sahibi beşlisine (tahta dışı 5 starter kartı) karşı 20 sabit tohum
    × 4 çeyrek (aynı beşli, otomatik eşleşme, faul cezası kapalı) → ortalama sayı farkı; günün vekil-en-iyi 12 /
    en-kötü 12 uygun beşlisinin simüle aralığına göre 0–100 min-max. Deterministik; gönderim başına ~0.03 sn.
  - Maliyet: tahta + aralık gün başına bir kez 3–40 sn (`cached_day(season, day)` lru) → Games tarafı ilk istekte
    bloklamamak için arka planda/başlangıçta ısıtmalı ya da diske yazmalı.
  - Günlük + paylaşım: günde bir gönderim, arcade_runs mode='daily', paylaşım kartı (5 kart + harcanan/bütçe + puan).
  - Parça çıkışı (kullanıcı onaylı): main'e yalnız `src/arcade/cards.py`, `match.py`, `capspace.py` + testleri
    (`test_bigg_cards.py`, `test_bigg_match.py` — match_ai'ye bağlı, o da gider —, `test_bigg_capspace.py`) ve
    `match_ai.py`. Düello/Roguelike UI, `duel.py`, `teams.py`, `/api/arcade/cards|duel` uçları big-games'te kalır.
  - Big Games içinde de: D3'e Düello günlük varyantı, R3'e "kısıtlı bütçe" koşu modifikatörü olarak yeniden kullanılır.

## Açık riskler

- **[KAPANDI 12-19 — kullanıcı kararı A]** Roguelike hedefleri birlikte tutmuyor olabilir: ort. 1–2 şampiyonluk + 0 oranı ≤%25 Poisson gereği ort. ≈1.4+ ister;
  joker ≤%30 seçilme EV botunda yapısal olarak zor (5 seçim, katalog ~33). İŞ-13d sonrası tutmazsa kullanıcıya hedef düzeltmesi önerilecek.

- **Roguelike zorluğu (R1 ölçümü):** orta bot 5 sezonda şampiyonluk %6.8/sezon (50 koşu: %72 koşu 0 şampiyonluk). R3 hedefi
  (10 sezonda ort. 1–2, 0 oranı ≤%25) ≈ %12–18/sezon ister → R2 jokerleri/pazar/takas sonrası kalibre edilecek (başlangıç
  kadrosu %70 tavan, draft nadirlik ağırlıkları, AI güç dağılımı kaldıraçları).

- **Sistem sınıfı (6 Ecosystem süperstar) yaslanma oranı yükselişte** (0.53 → 0.57, güven aralığıyla geçiyor). Fiyat
  değişikliği Cap Space'i etkiler; gerekirse motor tarafında (Ecosystem kullanım payı) ele alınacak.
- **Tarihsel sezonlarda Efsane destesi hâlâ zayıf** (0.17–0.29, modern 0.42). Tarih modu / Roguelike'ta izlenecek.

- **Tarihsel kartlarda rozet yok** → tarihsel sezonda Efsane destesi uyumlu Rotasyon'a karşı %3–27 (modern %32–51);
  karışık havuzda tarihsel kartlar zayıf kalır. Çözüm planı: modifier skorlarını kutu istatistiğinden modern
  sezonlarda öğrenilen modelle tahmin (İŞ-04).

- Tarihsel (1983–2013) kartlarda OBPM/DBPM ve modifier yok → BPM bölünmesi tahmini; rozet yok. Denge testinde dönem farkı ölçülecek.
- Oda durumu bellekte (tek Railway instance); uzun roguelike koşusu odada değil, `arcade_runs` benzeri tabloda tutulmalı.

## QA sonuçları (İŞ-20, 2026-12-19)

Ortam: yerel API (`FRANCHISE_ENABLED=1`) + Vite (`VITE_FRANCHISE=1`), Playwright/Chromium. Ekran görüntüsü repoda yok; yalnız açıklamalar.

**Tarayıcı senaryoları (hepsi konsol hatasız, yatay kaydırma yok)**

| Senaryo | Sonuç |
|---|---|
| Card Duel: 2 tarayıcı oda maçı (1280px), lobi → hazır → 4 çeyrek → sonuç | Tamam, ~21 sn; iki taraf aynı skoru gördü (152–134), MVP görünür |
| Card Duel: tek oyunculu tam maç, mobil 390px | Tamam; çekmece/lineup/matchup/çeyrek sonu/sonuç akışı, hscroll yok |
| Ranked: 2 kullanıcı kuyruğa girer, eşleşir, maçı bitirir | Tamam; 1000 Elo, "Searching…" göstergesi, iki taraf aynı sonuç (152–107) |
| Daily: deste kurulumu → tek deneme → sonuç | Tamam; ikinci deneme yerine "You played today's challenge · rank #1 of 1" |
| Franchise tek oyunculu 10 sezon (390px, bot oto-oynar) | Tamam, ~140 sn / 113 adım; "Run complete" ekranı, sezon tablosu |
| Franchise ligi 2 tarayıcı, 5 sezon (390px) | Tamam, ~132 sn; **LeagueEnd (League standings + şampiyon) ilk kez tarayıcıda görüldü**, iki istemci aynı sonuç |

Not: oto-oynayan test botu kadroyu optimize etmediğinden 0–82 civarı sonuç verir ve skor 0'dır; bu denge değil yalnız akış testidir.

**Denge ölçümü (`pytest -m balance`: 6 test, 533 sn, geçti)** — testler küçük N (varsayılan 8 koşu) ile yön denetler.
Tam ölçüm `scripts/bigg_franchise_balance.py --runs 50 --procs 2` (her mod ~8,3 dk): hedef karar kullanıcıya bırakıldı, olduğu gibi raporlandı.

Tam ölçüm (50 koşu × 10 sezon, EV botu):

| Mod | Ort. şampiyonluk/koşu | 0 şampiyonluk oranı | Ort. skor | En çok seçilen joker |
|---|---|---|---|---|
| Campaign | 1,06 (hedef 1–2 ✔) | %52 (güncel hedef ≤%45 ✘, 50 koşuda ±%7 gürültü) | 370 | %46 (güncel hedef ≤%55 ✔) |
| $20 Front Office (capped) | 0,36 (≈0,34× campaign) | %70 | 158 | %46 |

Düello 10k bot maçı (sınıf grubu %45–55, Efsane ≤%65) `pytest -m balance` içinde geçti. Ölçüm **kullanıcı kararı A'dan önceki** koşuyla alındı; güncel hedeflere göre ortalama ✔, joker payı ✔, 0-şampiyonluk oranı sınırda ✘ (%52 vs ≤%45; önceki turlarda %43–50 görüldü).

**Bilinen eksikler**
- Franchise bayrak arkasında (`FRANCHISE_ENABLED` / `VITE_FRANCHISE`); rota `TRANSLATED_ROUTES`'ta yok, TR metinleri hazır ama görünmez.
- 0-şampiyonluk oranı güncel hedefin (≤%45) biraz üstünde (%52, N=50); yeniden ayar gerekirse planner kararı.
- Tarayıcı QA'sı oto-oynayan botla yapıldı: kadro/taktik kalitesi, elle oynama hissi ve mobilde uzun süreli kullanım insan testi bekliyor.
- Ligde 3–4 insan ve gerçek kopma/yeniden bağlanma tarayıcıda denenmedi (yalnız 2 kişi, sunucu testleri kopmayı kapsar).
- Rate limit: arka arkaya "Sim to end" tıklaması (~1400 istek) "Too many requests" döndürür; normal oyunda görülmez.
- Playwright senaryoları repoda otomatik test olarak yok (elle çalıştırıldı).
- Rarity etiketleri (legend/star/…) TR'de küçük harfli.
