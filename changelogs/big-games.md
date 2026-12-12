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
