# CHANGELOG — `basketball` branch (changelogs/basketball.md)

Kapsam: Basketbol veri hattı, skor motoru, arketipler ve API (src/, config/, api/)

Bu dosya `basketball` branch'indeki güncelleme notlarını tutar (v2.1.0'da kökteki
CHANGELOG.md'den buraya taşındı; kökteki dosya artık `main`'in birleşik sürüm notları). Her commit, aynı notları
commit mesajında da taşır. `main`'e sürüm PR'ı açılırken "Yayınlanmamış" bölümü
yeni bir sürüm başlığına (tarih + sürüm) taşınır.

Format: her giriş **Eklendi / Değişti / Düzeltildi / Kaldırıldı** başlıkları altında.

## [Yayınlanmamış]

## v2.7.1 — 2026-12-12 (main'e çıktı)

### Eklendi
- **G-League günlük sezon senkronu (sunucuda).** stats.nba.com bulut geliştirme ortamından zaman aşımı veriyor, Railway
  erişiyor; bu yüzden `gleague__2026-27__player_scores.parquet` hiç üretilemedi. Yeni `api/gleague_season_sync.py`
  (kalıp: `nba_season_sync.py`, günde bir, hata → 6 saat sonra tekrar) ayrı süreçte `src/build_gleague.py` çalıştırır:
  G-League çek → birleştir → BPM proxy → `build_score_table(league="gleague")` → volume'a atomik yazım. NBA sezon işiyle
  AYNI kilidi paylaşır (`nba_season_sync.is_running()` bu turu da gösterir); PBP işçisi (`api/pbp_sync.py`) ikisinde de
  maçlar arasında bekler.
- Sezon başı davranışı: normal sezon geç başlar, Base tablosu boşken tur "no games yet" notuyla BAŞARILI kaydedilir, dosya
  yazılmaz. Havuz koruması SEZON-GÖRELİ (sabit oyuncu/maç eşiği yok): yayındaki dosyanın yarısının altına düşen tur
  (kısmi çekim) dosyayı değiştirmez; Base/Advanced/Usage tablolarından biri hiç gelmediyse tur hata verir.
- `GET /api/rankit/sync-health` → `providers.gleague_season` (son çalışma, satır sayısı, hata). Yönetici:
  `POST /api/admin/trigger-gleague-refresh`.
- `tests/test_gleague_season_sync.py`: 18 test (sunucu işi, ortak kilit, build orkestrasyonu, okuma yolu; ağ yok).

### Değişti
- G-League okuma yolu (`api/main.py` `_load_gleague_scores`, `_league_seasons`): önce volume (`season_data.SEASON_DIR`), sonra
  repo `data/` (`season_data.path`/`dirs`). Önbellek anahtarı (yol, mtime): sunucudaki iş dosyayı yenileyince kendiliğinden
  yeniden okunur, `cache_clear` gerekmez (`/api/admin/clear-cache` yine çalışır). Sezon listesi iki yerin birleşimi.
- `src/fetch_gleague.py`: veri klasörü `NBA_DATA_DIR` ile değiştirilebilir (tanımsızsa eskisi gibi repo `data/`).

### Düzeltildi
- Her açılışta basılan "EKSİK kritik data: gleague__2026-27__player_scores.parquet" uyarısı: dosya repoda değil sunucuda
  üretilir, kritik dosya listesinden çıkarıldı (2025-26 olan kaldı).

## v2.7.0 — 2026-12-12 (main'e çıktı)

### Eklendi
- **PBP / maç kaydı veri katmanı (bayrak KAPALI)** — plan `docs/plans/pbp-veri-katmani.md`. Yeni paket `src/pbp/`
  (`store`, `fetch`, `backfill`, `validate`, `derive`) ve Railway işçisi `api/pbp_sync.py`. Önce oyuncu/takım maç kaydı
  (1946+), sonra oyun olayı + rotasyon (1996-97+) güncel sezondan geriye; kaldığı yerden devam eder, çıktı volume'da
  (`season_data/pbp/`), repoya girmez. `PBP_BACKFILL=1` yoksa hiçbir şey çalışmaz; `PBP_BACKFILL_LIMIT=N` toplam N maçta
  durur (sync-health `limit_reached`). Hız ~0.8–1 sn/istek, 5→10→20→60 sn geri çekilme, 5 maç üst üste hata → 15 dk soğuma.
- `GET /api/rankit/sync-health` yanıtına `pbp` bölümü: durum, sezon bazında ilerleme, mutabakat (mismatch sayısı/yüzdesi),
  son hata, tahmini bitiş ve **volume disk kullanımı/boş alan** (bayrak kapalıyken de döner).
- `POST /api/admin/pbp/start` ve `/pause` (yönetici). İşçi `nba_season` günlük turu sürerken maçlar arasında bekler.
- Mutabakat: olaylardan oyuncu PTS/FGA/REB = kutu skoru; rotasyonda her an takım başına 5 oyuncu ve dakika ±1.
  `src/pbp/derive.py`: `lineup_stints`, `player_minutes` (türetmelerin iskeleti).
- 32 test (`tests/test_pbp_{validate,backfill,sync}.py`, sahte endpoint yanıtları; canlıya bağlı test yok).
- `docs/plans/pbp-veri-katmani.md` §9: uygulama durumu, ortam değişkenleri, ilk 50 maçlık deneme sırası, doğrulanmamış varsayımlar.
- `docs/plans/pbp-veri-katmani.md`: oyun olayı (1996+) + oyuncu/takım maç kaydı (1946+) veri katmanı planı. stats.nba.com bulut ortamından erişilemiyor (ölçüldü), geri doldurma Railway işçisinde.

## v2.6.3 — 2026-12-09 (main'e çıktı)

### Eklendi
- NCAA (Torvik, 828 oyuncu) ve EuroLeague (237 oyuncu) **2026-27** verisi: `data/ncaa__2026-27__player_scores.parquet`,
  `data/euroleague__2026-27__player_scores.parquet`. NCAA'da MIN_GP=10 kapısı sezon başında havuzu küçültüyor, sezon
  ilerledikçe büyür. G-League 2026-27 çekilemedi (stats.nba.com bu ortamdan zaman aşımı; normal sezon Aralık sonunda başlıyor).

### Değişti
- G-League/NCAA/EuroLeague sayfaları en yeni sezonla açılıyor (eskiden 2025-26'da kalıyordu, `LeaguePlayers.jsx`).
- `.gitignore`: lig skor dosyaları sezon bağımsız allowlist'te (`data/{lig}__*__player_scores.parquet`); startup kritik
  dosya listesine 2026-27 eklendi.

## v2.1.0 — 2026-12-06 (main'e çıktı)

### Eklendi
- `basketball` branch'i `main`'den (2a00b92, v2.3.0 sonrası) açıldı.
- Bu CHANGELOG.md dosyası eklendi.
- `tests/test_position_normalize.py`: pozisyon eşleme, B-Ref'siz 12 arketip, sezon başı sıralama testleri.

### Düzeltildi
- **Güncel sezonda sadece 5 arketip çıkıyordu** (Stopper/Creator/Connector/Initiator/Ecosystem).
  Sunucu derlemesinde B-Ref pozisyonu yoktu, POSITION uzun formda kaldı ("Guard", "Center");
  `NOUN_POSITION_MASK` kimseyi tanımadı ve maskeli 7 arketip (Engine, Hub, Anchor, Spacer,
  Finisher, Force, Rim Runner) herkeste 0.3x cezaya düştü. `build_score_table` artık maskeden
  önce pozisyonu PG/SG/SF/PF/C'ye çeviriyor; tek kaynak `score_compat.assign_pos5`.
- **Sezon başında 490 oyuncudan sadece 26'sı sıralanıyordu.** 700/1400 dk eşikleri artık
  oynanan maç oranıyla (lider GP / 82) ölçekleniyor; 82 maçlık tam sezonda çıktı aynı.
- **Fantasy Rankings ile oyuncu sayfaları farklı arketip gösteriyordu** (ilk 33'ün 27'si).
  Fantasy etiketi artık güncel sezonun `player_scores` dosyasından canlı okunuyor.

### Düzeltildi (SPA)
- **Bilinmeyen `/api/*` yolları 200 + index.html dönüyordu** (frontend/dist varken SPA yedek
  rotası her şeyi yakalıyordu). Artık JSON 404; kaldırılan `/api/football/*` uçları da 404.
  Test: `tests/test_spa_static_paths.py`.

### Kaldırıldı
- **Futbol arketip bölümü backend'den kaldırıldı** (frontend tarafı `frontend` branch'inde;
  iki branch `main`'e BİRLİKTE çıkmalı, yoksa eski frontend olmayan uçları çağırır):
  `api/football_ws.py`, `api/main.py`'deki tüm `/api/football/*`, `/api/admin/football*`
  uçları (oyuncular, profil, çark oyunu, XI uyumu, kimya, h2h odaları, sezon simi, foto
  atfı/yerleşimi, sözlük geri bildirimi), `src/football/`, `config/football_*.py`,
  `data/football__*` skor/real-XI/affinity parquet'leri ve foto manifestleri, futbol testleri.
- `/api/leaderboard/me` artık yalnız `sport=basketball` kabul ediyor; `/api/rosters`
  futbol kadrosu kaydetmiyor; `/api/auth/me` `saved_roster_count` eski futbol satırlarını saymıyor.
- Admin › Data kaynak listesinden "Football · five leagues" satırı.

### Değişti
- RankIt futbol maç kataloğu için `src/football/fetch_fotmob.py` → `src/fetch_fotmob.py`
  taşındı (RankIt'e dokunulmadı; arketip oranlarını hesaplayan `derive()` çıkarıldı).
- DB'deki futbol tabloları (`football_h2h_*`, `football_photo_layout` vb.) ve eski
  `saved_rosters` futbol satırları SİLİNMEDİ — kullanıcı verisi, yalnız artık kullanılmıyor.
- `PRODUCT.md`: site basketbol-only, üç giriş (Basketball Analysis / Games / RankIt).
