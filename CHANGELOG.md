# CHANGELOG — Primary Arch (`main`)

`main` = canlı site (Railway her push'ta deploy eder). Bu dosya `main`'e çıkan
sürümlerin birleşik notlarıdır. Çalışma branch'leri kendi notlarını
`changelogs/<branch>.md` dosyasında tutar (rankit, basketball, frontend, fantasy):
dört branch'in kökte ayrı `CHANGELOG.md` taşıması her birleştirmede çakışma
çıkarıyordu, bu yüzden branch notları kendi dosyalarına ayrıldı.

Sürüm çıkarken: her branch'in `changelogs/<branch>.md` "[Yayınlanmamış]" bölümü
buraya yeni sürüm başlığı altında toplanır, branch dosyasında da sürüm başlığına taşınır.

## v2.1.0 — 2026-12-06

Birleşen branch'ler: `frontend`, `basketball`, `fantasy`, `rankit`.

### Eklendi
- **frontend:** Üç girişli ana ekran — Basketball Analysis / Games / RankIt. Kenar çubuğu
  ve mobil menüde Analysis / Games bölüm anahtarı; Fantasy Basketball Games altında.
- **fantasy:** ADP vs actual (`/basketball/fantasy/adp`, `GET /api/fantasy/adp-compare`) —
  sezon öncesi ADP ile sezon başından bugüne değer; Steal / Bust / Waiver gem kararları,
  Sell high / Buy low sinyalleri.
- **rankit:** Mobil güvenli alan, yazı ve kabuk tokenları; %130 yazı ölçeği kontrol betiği;
  ölçekleme planı taslağı.

### Düzeltildi
- **basketball:** Güncel sezonda yalnız 5 arketip çıkıyordu → 12 arketip (pozisyon PG/SG/SF/PF/C'ye
  normalize ediliyor). Sezon başında sıralama eşikleri oynanan maç oranıyla ölçekleniyor.
  Fantasy Rankings ile oyuncu sayfaları aynı arketipi gösteriyor.
- **rankit:** Mobilde status/gesture bar çakışmaları, %130 yazıda taşmalar.
- **basketball:** Bilinmeyen `/api/*` yolları 200 + index.html yerine JSON 404 dönüyor.
- **frontend:** Güvenlik — `dompurify` 3.5.1 (yüksek önemli SAFE_FOR_TEMPLATES atlatması).
- **rankit:** Site derlemesinden `viewport-fit=cover` çıkarıldı (yalnız mobil paketlerde).

### Düzeltildi (CI)
- Site derlemesinde `viewport-fit=cover` vardı, CI `check-build.mjs site` kırmızıydı (site mobil
  Safari'de çentiğe taşmasın diye yasak). `index.html`'den çıkarıldı; mobil paketlere (sideload /
  store) `vite.config.js` mobileViewport eklentisi zaten ekliyor — üç kanal da kontrolden geçiyor.

### Değişti
- **rankit:** Android'de sistem yazı boyutu %130'a kadar uygulanıyor; mobil yazılar px → rem.
- **basketball:** RankIt'in FotMob çekicisi `src/fetch_fotmob.py`'ye taşındı.
- Eski `/football/*` linkleri ana ekrana yönleniyor.
- Branch notları kökteki `CHANGELOG.md` yerine `changelogs/<branch>.md`'de.

### Kaldırıldı
- **frontend + basketball:** Futbol arketip bölümü tamamen (sayfalar, oyun, API uçları, kod,
  veri, testler). RankIt'e dokunulmadı; DB'deki eski futbol tabloları/kadroları silinmedi.

Ayrıntılar: `changelogs/frontend.md`, `changelogs/basketball.md`, `changelogs/fantasy.md`,
`changelogs/rankit.md`.
