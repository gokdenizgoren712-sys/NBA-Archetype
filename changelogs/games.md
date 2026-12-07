# CHANGELOG — `games` branch (changelogs/games.md)

Kapsam: Games — günlük oyunlar (Higher/Lower, Chemistry Puzzle, Daily Player, Deal or Dunk) ve ortak arcade
altyapısı (api/arcade.py, src/arcade/, frontend/src/pages/daily/, `arcade_runs` tablosu).

Bu dosya `games` branch'indeki güncelleme notlarını tutar. Her commit, aynı notları commit mesajında da taşır.
`main`'e sürüm PR'ı açılırken "Yayınlanmamış" bölümü yeni bir sürüm başlığına (tarih + sürüm) taşınır.

Format: her giriş **Eklendi / Değişti / Düzeltildi / Kaldırıldı** başlıkları altında.

## [Yayınlanmamış]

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
- Daily Player: boy ve modifier yalnızca 2013-14+ sezon dosyalarında var; peak sezonu 2013 öncesi olan oyuncularda
  (havuzun ~%50'si boy, ~%67'si modifier) bu iki sütun "no data" çıkar. Eski token tekrar kullanılarak ek tahmin
  denenebilir (sunucu durumsuz). İlk istek soğuk kayıt kurulumu nedeniyle ~4 sn.
