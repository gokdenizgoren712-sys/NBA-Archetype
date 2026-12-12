# CHANGELOG — `big-games` branch (changelogs/big-games.md)

Kapsam: Big Games — Kart Düellosu ve Franchise Roguelike (ortak kart üretici + maç motoru `src/arcade/`,
API `api/arcade*.py`, ön yüz `frontend/src/`).

Bu dosya `big-games` branch'indeki güncelleme notlarını tutar. Her commit, aynı notları commit mesajında da taşır.
`main`'e sürüm PR'ı açılırken "Yayınlanmamış" bölümü yeni bir sürüm başlığına (tarih + sürüm) taşınır.
İki oyun da bitmeden main'e çıkmaz.

Format: her giriş **Eklendi / Değişti / Düzeltildi / Kaldırıldı** başlıkları altında.

## [Yayınlanmamış]

### Eklendi
- Big Games faz planı ve durum dosyası (`docs/plans/big-games.md`).
- **Kart üretici (G0a, İŞ-01):** `src/arcade/cards.py` — skor tablosundan oyuncu-sezon kartı. HÜC/SAV/KİM statüleri sezon-içi
  persantilden (1–99), nadirlik overall persantilinden (legend/star/starter/rotation/bench; statü tavanı + rozet limiti),
  aktif modifier rozetleri, `salary.js costOf` eğrisinin Python portu (quantile eşlemeli). Tarihsel sezonlar (modern dosyası
  olmayan) `estimated=True`, rozetsiz. API: `GET /api/arcade/cards` ve `/api/arcade/cards/{id}`. Testler: `tests/test_bigg_cards.py`.

- Kart üreticiye `player_id` ve ham `scores` (12 noun + modern sezonda 13 modifier, 0..1) alanları eklendi (maç motoru girdisi).
