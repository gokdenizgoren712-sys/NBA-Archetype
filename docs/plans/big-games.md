# Big Games — durum ve plan

Dal: `big-games` (entegrasyon, planlayıcı) ← `big-games-dev` (işçi). Ana yol haritası: `docs/plans/ROADMAP.md`.
Plan + tasarım dili (kullanıcı onaylı): https://claude.ai/artifact/JY6BYUdKErpvKR1mjkNgGy
Son güncelleme: 2026-12-12.

**Dağıtım kuralı:** iki oyunun TAMAMI bitmeden main'e çıkmaz. PR yok, main'e merge yok. Main'i ara ara
`big-games`'e merge ederek güncel tut (çakışmada main'in `api/main.py` lineup düzeltmesi kazanır).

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
| **D1** | Düello single: deste kurucu (serbest havuz + maaş tavanı), AI 3 zorluk, maç sahası (masaüstü DnD + mobil dokun-seç), uydurma takım adları/rozetleri | İşçi | Backend bitti (D1a), ön yüz kuyrukta (D1b) |
| **D2** | `DuelDriver` (M0 odası, 1v1 özel oda, 30 sn hamle → AI, 60 sn kopma → AI, gizli beşli eşzamanlı açılış) | İşçi | — |
| **D3** | `duel_ratings` Elo + 3–4 kişi turnuva + günlük meydan okuma (hamle kaydından yeniden hesap) + Tarih modu ("Chicago '96") | İşçi | — |
| **R1** | Roguelike 5 sezon single: draft (3'ten 1, comparables ipucu) → kadro tahtası → 82 maç simü → 16 takım playoff → sezon sonu | İşçi (motor: planlayıcı) | — |
| **R2** | Joker kartlar (uyum matrisinden türetilen bonus, ≤5 slot), pazar, takas, 3 karar anı | İşçi | — |
| **R3** | 10 sezon, gerçek-sonraki-sezon yaşlanması (yoksa yaş eğrisi), meta ağaç (seçenek açar), günlük tohumlu koşu | İşçi | — |
| **R4** | Ortak Draft Ligi (`LeagueDriver`, 2–4 kişi) + Aynı Tohum Yarışı | İşçi | — |
| **QA** | Denge CI tam set, 2 tarayıcı Playwright düello, mobil 390px, 3 build; dispatcher'a teslim | Planlayıcı + işçi | — |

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

- 10.000 bot maçında sınıf grubu (taşıyıcı/bitirici/savunma/sistem) kazanma oranı %45–55.
- Efsane-ağırlıklı deste vs. uyumlu Rotasyon destesi ≤ %65.
- Hiçbir joker koşuların > %30'unda seçilmez.
- Orta bot 10 sezonda ort. 1–2 şampiyonluk; 0 şampiyonluk oranı ≤ %25.
- Dönem başına ortalama statü farkı ≤ 3 puan.

## İş paketleri

| İş | Faz | Dal/commit | Durum |
|---|---|---|---|
| İŞ-01 kart üretici | G0a | 884e270 | Alındı 12-12 |
| İŞ-02 Düello single backend (teams, duel, API) | D1a | dd205e4 | Alındı 12-12 |
| İŞ-03 denge testi + bigg_tune + replay kart anlık görüntüsü | G0c | big-games-dev | Gönderildi 12-12 |
| İŞ-05 Düello single ön yüzü | D1b | — | Kuyrukta |
| İŞ-04 tarihsel rozet tahmini | G0c | — | Kuyrukta |
| G0b maç motoru + AI | G0b | big-games (planlayıcı) | Bitti 12-12 — prototip kartlarla, maaşı eşit destelerde sınıf oranı 0.46–0.56, maç ~24 ms |

## Fikirler / sonra (mevcut fazların önüne geçmez)

- **"$20 Challenge" → çalışma adı "Cap Space" (öneri: Alp; kullanıcı düzeltmesi 12-13).** "$20" temsili: bir BÜTÇE
  HAVUZU var; her kart tipinden 5 fiyatlı seçenek sunulur, oyuncu her tipten birini seçip bütçeyi aşmadan en iyi
  beşliyi kurar. Hızlı günlük oyun ("şu parayla nasıl bir beşli kurarsın"); takas kararı: yıldıza para basarsan
  diğer slotlar ucuz kalır.
  - **Kart tipi = pozisyon slotu (PG/SG/SF/PF/C), öneri.** Sınıf grupları dengesiz (system yalnız ~6 kart) ve beşli
    için doğal değil; pozisyon tüm kartlarda normalize (CLAUDE.md), 5 slot = 5 kart. Arketip çeşitliliği tohumlu
    seçimle sağlanır (aynı slotta 5 farklı primary_arch tercih edilir).
  - **5 seçeneğin fiyatı:** `cards.SALARY_ANCHORS` bantlarından birer kart — ≈ bench (4–6), rotasyon (7–10),
    starter (11–15), yıldız (16–22), süperstar (23–30). Fiyat = kartın kendi `salary`'si (elle yok).
  - **Bütçe:** o günün 5 slotundaki orta (starter) seçeneklerin toplamının ~%80'i; her gün tohumlu
    (`common.rng("capspace", day)`). Çözülebilirlik garantisi: en ucuz 5'in toplamı ≤ bütçe, ve en pahalı 5 > bütçe
    (yoksa tohum ilerletilir). Herkes aynı 25 kartı görür.
  - **Skor:** G0b maç motoruyla, o günün sabit "ev sahibi" beşlisine (havuzdan tohumlu, uydurma takım adlı) karşı
    sabit 20 tohum × 4 çeyrek simülasyonunun ortalama sayı farkı → 0–100'e ölçek (gün içi teorik en iyi/en kötü
    beşliye göre min-max, Chemistry Puzzle'daki gibi). Deterministik: aynı beşli = aynı skor; sunucu hesaplar.
    Yan bilgi: beşlinin fit/KİM/uyum dökümü ("neden bu skor").
  - **Günlük + paylaşım:** günde bir gönderim, liderlik tablosu (arcade_runs, mode='daily'), paylaşım kartı:
    5 kart küçük + bütçe çubuğu + skor + "harcanan / bütçe".
  - **Görüş — bağımsız günlük oyun olarak ÖNCE çıkmalı (Games tarafında, Chemistry/Deal yanında).**
    Artı: Big Games kapısını (iki oyun bitmeden main yok) beklemez, haftalar önce yayınlanır; tek ekran, düşük risk;
    kart üretici + maç motorunu gerçek trafikle erken sınar (fiyat/denge geri bildirimi Düello'ya döner); sosyal
    paylaşım için uygun. Eksi: `cards.py` + `match.py` (+ `common` bağımlılıkları) main'e Big Games'ten önce gitmeli
    → dispatcher'ın "parça çıkışı" istisnası gerekir (yalnız backend modülleri + testleri; Düello/Roguelike UI ve
    uçları big-games'te kalır); denge sabitleri daha kesinleşmeden canlıya çıkar (Cap Space yalnız beşli gücü ve
    statüleri kullandığı için Düello'nun tavan/yorgunluk ayarlarından etkilenmez). Uygun zaman: İŞ-03 denge testi
    yeşil olduktan sonra (G0 tamam), D1 ön yüzüyle paralel bir işçi işi (~1 iş paketi).
  - Big Games içinde kalırsa: D3'e günlük meydan okuma varyantı + R3'e "kısıtlı bütçe" koşu modifikatörü.

## Açık riskler

- **Tarihsel kartlarda rozet yok** → tarihsel sezonda Efsane destesi uyumlu Rotasyon'a karşı %3–27 (modern %32–51);
  karışık havuzda tarihsel kartlar zayıf kalır. Çözüm planı: modifier skorlarını kutu istatistiğinden modern
  sezonlarda öğrenilen modelle tahmin (İŞ-04).

- Tarihsel (1983–2013) kartlarda OBPM/DBPM ve modifier yok → BPM bölünmesi tahmini; rozet yok. Denge testinde dönem farkı ölçülecek.
- Oda durumu bellekte (tek Railway instance); uzun roguelike koşusu odada değil, `arcade_runs` benzeri tabloda tutulmalı.
