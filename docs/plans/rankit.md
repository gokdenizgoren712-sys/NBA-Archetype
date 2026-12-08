# RankIt — Durum ve Plan (rankit dalı)

**Güncelleme:** 2026-12-08 · **Dal:** `rankit` · **Sürüm notları:** [`changelogs/rankit.md`](../../changelogs/rankit.md) (tek kaynak, tekrarlanmaz)
Ana yol haritası: [`ROADMAP.md`](ROADMAP.md) (bu dosya ona dokunmaz).
Eski/üst belgeler: [`RANKIT_STATUS_AND_ROADMAP.md`](../RANKIT_STATUS_AND_ROADMAP.md) (Ağustos durum), [`RANKIT_STORE_LAUNCH_PLAN.md`](../RANKIT_STORE_LAUNCH_PLAN.md), [`RANKIT_STORE_BLOCKERS_PLAN.md`](../RANKIT_STORE_BLOCKERS_PLAN.md), [`scaling-plan.md`](../../frontend/src/rankit/product/scaling-plan.md).

## 1. Yapılanlar

| Sürüm | Ne | Commit |
|---|---|---|
| v2.1.0 (2026-12-06) | Ölçekleme Faz 1–2: güvenli alan (`viewport-fit=cover`, `--ri-safe-*`), Honor 600 status/gesture bar çakışması, %130 yazı ölçeği sınırı, yazı/boşluk/kabuk tokenları, `rankit-zoom-check.cjs` | ac96eb4, b09b9a7, 3ffe09d |
| v2.2.0 | Admin tek maç aktarımı (`/admin/import-match`, `date_only` tarihli eski maçlar); POTM seçicisi basketbol/elle maçta açılıyor; takım adıyla aramada geçmiş maçlar; tarihsel NBA kataloğu 1983-84→2024-25 (47.882 maç, sezon kadroları, franchise sayfaları, sezon süzgeci) | 63d1c07, b5cf73e, ba29f3b, 796d62e |
| v2.2.1 | Playoff aktarım yolu + `data/nba_hist_playoffs.parquet` (3290 maç, lokalde `src/fetch_playoff_schedules.py`) | a79024c |
| v2.2.2 | POTM kök neden: `PlayersPicker` `ROSTER` rolünü çizmiyordu (liste boş); yeni sürüm bandı (yalnız sideload); APK **0.7.2-alpha / versionCode 15**; store paketinde bant bağlantısı derlemede düşer | 67948a5, ad9d7b1 |
| v2.2.3–2.2.4 | QuickRate "LOG & CHOOSE", canlı yanıtla `votablePlayers` testleri, 5 akışlı POTM e2e; aramada 4 haneli yıl maçın oynandığı yılla da eşleşir | 9c7cd66, 055c290 |

Doğrulama altyapısı: `frontend/scripts/check-build.mjs site|sideload|store` (üç kanal), `frontend/scripts/rankit-potm-e2e.cjs`, `rankit-zoom-check.cjs`; testler `tests/test_rankit_*.py`, `frontend/tests/*.test.mjs`.

## 2. Açık işler

**Kullanıcıda (Gökdeniz):**
- Yerel APK 0.7.2-alpha / 15 derlenip yayınlanacak (bu ortamda Android SDK yok). Arayüz APK'nın içinde paketli: site düzeltmeleri telefona yeni APK ile gider. Sideload kullanıcıları güncelleme bandıyla uyarılır.
- Honor 600 ve gerçek cihaz doğrulaması (safe-area, %130 yazı); `MainActivity.java` derlemesi doğrulanmadı.
- Canlıda gerçek hesapla POTM akışı denenmedi (yalnız yerel e2e).

**Ölçekleme:** Faz 3–6 bekliyor (ayrıntı scaling-plan.md): 600dp+ fold/tablet için web düzenine yaklaşma, iOS (Mac/Xcode gerekir), kalan boyut sınıfı taraması.

**Mağaza:** engellerin kod tarafı için bkz. RANKIT_STORE_BLOCKERS_PLAN.md (A–E paketleri); Play 14 günlük kapalı test takvimi belirleyici. Mağaza paketinde "Update RankIt" ve APK indirme bağlantısı OLMAMALI (`check-build.mjs store` bunu zorlar).

**Veri:** tarihsel playoff dosyası sonrası yeni sezon eklenirse `src/fetch_playoff_schedules.py` lokalde koşar (stats.nba.com bulut IP'sinde zaman aşımı); tarihsel kayıtlarda box score yok, POTM sezon kadrosundan.

## 3. Kararlar
- Ölçekleme: boyut sınıfları üzerinden (telefon telefon değil); iOS planlı; yazı boyutu %130'a kadar uyar; fold iç ekranı web'e daha yakın (2026-12-05, Gökdeniz).
- Tarihsel maçlar `date_only=1`, `starts_at` öğlen UTC; arayüz UTC takvim gününü yazar (saat dilimi kayması yok).
- Roster için maç başına satır yazılmaz (`rankit_season_rosters`, ~15 bin satır; ~1 milyon olurdu).
- POTM: puanlama şart (`_require_rated`); lineup yoksa sezon kadrosu (`players_state='roster'`).
- Mağaza paketinde sideload-only içerik derlemede ayrıştırılır (`IS_STORE_BUILD`), çalışma zamanında değil.
- Çalışma düzeni: işler `rankit`'te; PR/merge/sürüm dispatcher'da; her commit güncelleme notu + `changelogs/rankit.md`.

## 4. Önemli dosyalar
- Backend: `api/rankit.py` (maç/POTM/arama/takım sayfası), `api/rankit_hist_import.py`, `api/rankit_import.py`, `api/db.py`.
- Frontend: `frontend/src/rankit/redesign/PlayersPicker.jsx`, `redesign/playedPlayers.js`, `web/QuickRate.jsx`, `web/Inspector.jsx`, `updateCheck.js`, `rankit-tokens.css`.
- Android: `frontend/android/app/build.gradle`, `frontend/scripts/check-build.mjs`.
- Veri: `data/nba_hist_games.parquet`, `data/nba_hist_playoffs.parquet`.
