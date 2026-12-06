# CHANGELOG — `basketball` branch

Kapsam: Basketbol veri hattı, skor motoru, arketipler ve API (src/, config/, api/)

Bu dosya `basketball` branch'indeki güncelleme notlarını tutar. Her commit, aynı notları
commit mesajında da taşır. `main`'e sürüm PR'ı açılırken "Yayınlanmamış" bölümü
yeni bir sürüm başlığına (tarih + sürüm) taşınır.

Format: her giriş **Eklendi / Değişti / Düzeltildi / Kaldırıldı** başlıkları altında.

## [Yayınlanmamış]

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
