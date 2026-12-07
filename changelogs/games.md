# CHANGELOG — `games` branch (changelogs/games.md)

Kapsam: Games — günlük oyunlar (Higher/Lower, Chemistry Puzzle, Daily Player, Deal or Dunk) ve ortak arcade
altyapısı (api/arcade.py, src/arcade/, frontend/src/pages/daily/, `arcade_runs` tablosu).

Bu dosya `games` branch'indeki güncelleme notlarını tutar. Her commit, aynı notları commit mesajında da taşır.
`main`'e sürüm PR'ı açılırken "Yayınlanmamış" bölümü yeni bir sürüm başlığına (tarih + sürüm) taşınır.

Format: her giriş **Eklendi / Değişti / Düzeltildi / Kaldırıldı** başlıkları altında.

## [Yayınlanmamış]

### Eklendi
- **Chemistry Puzzle** (`/basketball/game/chemistry`, commit 0eb82e2): günlük 10 oyuncu, en uyumlu beşliyi seç.
  Günlük = güncel NBA sezonu (ampirik affinity ile), Practice = tohumdan tarihsel sezon. Sunucu C(10,5)=252
  kombinasyonu puanlar; sonuç ekranı senin beşlin vs en iyi beşli, uyan/çakışan arketip çiftleri, paylaşım metni.
  API: `GET /api/arcade/chem/puzzle`, `POST /api/arcade/chem/submit`.

### Değişti
- **Chemistry skoru min-max normalize**: puan artık günün 252 beşlisi içinde en kötü = 0, en iyi = 100
  (önceden "en iyinin %'si": ham motor skorları dar aralıkta olduğu için rastgele beşli bile ~%75-90 alıyordu ve oyun
  ayırt etmiyordu). Paylaşım metni (`Chemistry 94% 🧪 · 5/5 archetypes`) ve liderlik tablosu normalize skoru
  kullanır; yanıtta ham oran `raw_pct` olarak kalır. Bu commit'ten önce kaydedilmiş günlük sonuçlar eski ölçekte.
