# CHANGELOG — `rankit` branch (changelogs/rankit.md)

Kapsam: RankIt ürünü ve oyun/sıralama özellikleri

Bu dosya `rankit` branch'indeki güncelleme notlarını tutar (v2.1.0'da kökteki
CHANGELOG.md'den buraya taşındı; kökteki dosya artık `main`'in birleşik sürüm notları). Her commit, aynı notları
commit mesajında da taşır. `main`'e sürüm PR'ı açılırken "Yayınlanmamış" bölümü
yeni bir sürüm başlığına (tarih + sürüm) taşınır.

Format: her giriş **Eklendi / Değişti / Düzeltildi / Kaldırıldı** başlıkları altında.

## [Yayınlanmamış]

## v2.1.0 — 2026-12-06 (main'e çıktı)

### Eklendi
- `rankit` branch'i `main`'den (2a00b92, v2.3.0 sonrası) açıldı.
- Bu CHANGELOG.md dosyası eklendi.
- Ölçekleme planı taslağı: `frontend/src/rankit/product/scaling-plan.md` (20 referans telefon, boyut sınıfları, Faz 0–6; kod değişikliği yok).
- `rankit-tokens.css`: tek kaynaklı güvenli alan tokenları (`--ri-safe-*`).
- Yazı tokenları (`--ri-fs-*`, DESIGN.md'nin beş rolü), boşluk ve kabuk tokenları (`--ri-space-*`, `--ri-header-h`, `--ri-nav-h`).
- `scripts/rankit-zoom-check.cjs`: %100/%130 yazı ölçeğinde ekran görüntüsü + taşma raporu.
- `tests/css-units.mjs`: CSS boyut testlerini birimden bağımsız yapan yardımcı.

### Düzeltildi
- Mobil: header status bar ile, alt nav gesture bar ile çakışıyordu (Honor 600'de görüldü). `viewport-fit=cover` + kök `.rankit-app` güvenli alan payı; tam ekran katmanlar kendi payını alıyor.
- Mobil: bildirimler, raf ve üye sayfası status bar payı almıyordu.
- Mobil (%130 yazı): header marka satırı butonlara taşıyordu; Rank sheet başlığı kapatma butonunun altına giriyordu.

### Düzeltildi (CI)
- Site derlemesinde `viewport-fit=cover` vardı, CI `check-build.mjs site` kırmızıydı (site mobil
  Safari'de çentiğe taşmasın diye yasak). `index.html`'den çıkarıldı; mobil paketlere (sideload /
  store) `vite.config.js` mobileViewport eklentisi zaten ekliyor — üç kanal da kontrolden geçiyor.

### Değişti
- Android: sistem yazı boyutuna %130'a kadar uyuluyor, üstü sınırlanıyor (`MainActivity` textZoom).
- Mobil yazı boyutları px → rem (telefon stylesheet'leri + satır içi stiller, MatchCard hariç). %100'de görünüm birebir aynı, sistem yazı boyutu büyüyünce kutular da büyür.
- Ölçekleme planı kararlarla güncellendi (iOS var, Fold iç ekranı web'e yakın).
