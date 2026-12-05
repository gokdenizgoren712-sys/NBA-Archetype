# CHANGELOG — `rankit` branch

Kapsam: RankIt ürünü ve oyun/sıralama özellikleri

Bu dosya `rankit` branch'indeki güncelleme notlarını tutar. Her commit, aynı notları
commit mesajında da taşır. `main`'e sürüm PR'ı açılırken "Yayınlanmamış" bölümü
yeni bir sürüm başlığına (tarih + sürüm) taşınır.

Format: her giriş **Eklendi / Değişti / Düzeltildi / Kaldırıldı** başlıkları altında.

## [Yayınlanmamış]

### Eklendi
- `rankit` branch'i `main`'den (2a00b92, v2.3.0 sonrası) açıldı.
- Bu CHANGELOG.md dosyası eklendi.
- Ölçekleme planı taslağı: `frontend/src/rankit/product/scaling-plan.md` (20 referans telefon, boyut sınıfları, Faz 0–6; kod değişikliği yok).
- `rankit-tokens.css`: tek kaynaklı güvenli alan tokenları (`--ri-safe-*`).

### Düzeltildi
- Mobil: header status bar ile, alt nav gesture bar ile çakışıyordu (Honor 600'de görüldü). `viewport-fit=cover` + kök `.rankit-app` güvenli alan payı; tam ekran katmanlar kendi payını alıyor.

### Değişti
- Android: sistem yazı boyutuna %130'a kadar uyuluyor, üstü sınırlanıyor (`MainActivity` textZoom).
- Ölçekleme planı kararlarla güncellendi (iOS var, Fold iç ekranı web'e yakın).
