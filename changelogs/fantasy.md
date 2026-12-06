# CHANGELOG — `fantasy` branch (changelogs/fantasy.md)

Kapsam: Fantasy basketbol — projeksiyonlar, draft, canlı skor ve formatlar
(api/fantasy*.py, config/fantasy_*.py, data/*fantasy*).

Bu dosya `fantasy` branch'indeki güncelleme notlarını tutar (v2.1.0'da kökteki
CHANGELOG.md'den buraya taşındı; kökteki dosya artık `main`'in birleşik sürüm notları). Her commit, aynı notları
commit mesajında da taşır. `main`'e sürüm PR'ı açılırken "Yayınlanmamış" bölümü
yeni bir sürüm başlığına (tarih + sürüm) taşınır.

Format: her giriş **Eklendi / Değişti / Düzeltildi / Kaldırıldı** başlıkları altında.

## [Yayınlanmamış]

### Eklendi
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
