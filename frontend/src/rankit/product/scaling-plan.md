# RankIt — Ölçekleme (scaling) yeniden kurgu planı

Parent: [mobile.md](mobile.md) · Visual system: [../DESIGN.md](../DESIGN.md)
**Tarih:** 2026-12-05 · **Durum:** Faz 1 + Faz 2 kodda (cihaz doğrulaması bekliyor) · **Branch:** `rankit`

Amaç: RankIt'i tek bir ölçüye (bugün 375×812) göre değil, en yaygın 20
telefonun ekran yapısına ve işletim sistemi davranışına göre yeniden kurgulamak.
Bunu telefon telefon değil, **boyut sınıfları** üzerinden yapacağız. 20 cihaz
bu sınıfları seçmek ve test etmek için kullanılan referans listesi.

## 0. Kararlar (2026-12-05, Gökdeniz)

| Soru | Karar |
|---|---|
| Asıl sorun | **Honor 600**: header üstteki status bar (bildirim çubuğu) ile çakışıyor. En acil olan bu |
| iOS | **Var**: iOS uygulaması planda. iPhone satırları web için değil, native uygulama için de test edilir |
| Yazı boyutu | **b**: sistem yazı boyutuna %130'a kadar uy, üstünü sınırla |
| Fold iç ekranı | **Web'e daha yakın**: 600dp+ genişlikte telefon düzenini germek yerine web düzenine (`RankItWeb`) yaklaş |

### Faz 1: yapılanlar (2026-12-05)

- `index.html`: `viewport-fit=cover`.
- `rankit-tokens.css` (yeni): `--ri-safe-top/right/bottom/left`, önce Capacitor'ın enjekte
  ettiği `--safe-area-inset-*`, yoksa `env()`.
- `.rankit-app` kökü dört kenarda güvenli alan payı alıyor. Header, ana içerik ve nav
  barların arasında kalıyor, bar alanlarını kökün arka planı dolduruyor.
- Kökün padding kutusunu kaplayan katmanlar kendi payını alıyor: standing, people/member,
  find, settings, composer, hunt, skins, drawer, sheet'ler, floating search, toast.
- Akıştaki içerikte çift pay kaldırıldı (profile6 `.ri-main`, collectible result, people body).
- Tüm `env(safe-area-inset-*)` kullanımları tokenlara taşındı (rankit / v030 / mobile css).
- `MainActivity`: `setTextZoom(min(fontScale×100, 130))`.
- Doğrulama: Playwright 412×915, üst 36px / alt 24px enjekte inset ile Home, Profile ve Rank
  sheet ekranlarında çakışma yok, çift pay yok. 381/381 test geçiyor. Kalan: Honor 600 üzerinde
  gerçek APK ile kontrol.

### Faz 2: yapılanlar (2026-12-05)

- `rankit-tokens.css`: DESIGN.md'nin beş yazı rolü rem tokenı (`--ri-fs-label/body/title/headline/display`
  = 11/12/13/21/31px), boşluk ölçeği (`--ri-space-xs…xl`), kabuk ölçüleri (`--ri-header-h` 64,
  `--ri-nav-h` 73).
- Altı telefon stylesheet'inde (`rankit*.css`) tüm `font-size`, `font:` kısaltması ve `line-height`
  px değerleri rem'e çevrildi (rol değerleri token, diğerleri N/16 rem). Kalan px font: 0.
- Header/nav yükseklikleri ve `calc(100% - 137px)` gibi kabuk hesapları token'dan.
- Satır içi `fontSize` sayıları rem'e çevrildi: States, CompanionPanel, CompetitionMatches.
  **MatchCard hariç**: DESIGN.md'de frozen ve kaynağı testlerle sabitlenmiş.
- %130'da bulunan taşmalar düzeltildi: header marka alt satırı butonlara taşıyordu (kesiliyor),
  Rank sheet başlığı kapatma butonunun altına giriyordu.
- Faz 1'den kalan: bildirimler, raf, üye sayfası (fixed katmanlar) status bar payı almıyordu, eklendi.
- Testler birimden bağımsız: `tests/css-units.mjs` CSS'i px'e çevirip aynı boyut kurallarını denetliyor
  (11px tabanı artık rem değerlerinde de yakalanıyor).
- Doğrulama: `scripts/rankit-zoom-check.cjs`, 360×780. %100'de önce/sonra ekran görüntüleri
  9 ekranda birebir aynı. %130'da yatay scroll yok, yeni taşma yok. 381/381 test geçiyor.
- Bilinen sınır: gerçek WebView textZoom px metni de büyütür. MatchCard px kaldığı için kart metni
  büyür ama kart geometrisi büyümez. Cihazda %130'la kontrol edilecek. `web/*.css` (web yüzeyi)
  bu fazda çevrilmedi, Faz 5 (Fold/web) ile birlikte.

---

## 1. Bugünkü durum (kodda ölçülen)

| Bulgu | Nerede | Sonuç |
|---|---|---|
| Uygulama yalnız Android (Capacitor 8, minSdk 24 / targetSdk 36), iOS projesi yok | `capacitor.config.json`, `android/` | iPhone'lar yalnız web sürümünü (`/rankit/app`) görür |
| `viewport` etiketinde `viewport-fit=cover` yok | `index.html:6` | WebView'da `env(safe-area-inset-*)` büyük olasılıkla 0 döner |
| targetSdk 36 → Android 15+ edge-to-edge zorunlu, Android 16'da kapatılamaz | `variables.gradle` | İçerik status bar ve gesture bar altına girebilir |
| Header 64px sabit, üst safe-area payı yok | `rankit.css:31` | Kamera deliği / status bar ile çakışma riski |
| Bottom nav 73px sabit, alt safe-area payı yok | `rankit.css:42` | 3 tuşlu navigasyonlu veya gesture bar'lı cihazlarda alt bar örtüşmesi |
| `MainActivity` boş, inset/textZoom yönetimi yok | `MainActivity.java` | Sistem yazı boyutu WebView metnini büyütür, kutular px olduğu için büyümez |
| Tipografi tamamen px: 433× `11px`, 176× `12px`, 92× `13px` | `src/rankit/*.css` | Sistem yazı boyutu 1.3× olunca 11px → ~14px, sabit yükseklikli satırlar taşar |
| Breakpoint'ler yalnız genişlik: 350 / 360 / 370 / 390 / 419 / 700 | `rankit*.css` | Yükseklik sınıfı yok, kısa ekran ve klavye açık hali ele alınmıyor |
| 5 stylesheet birbirini eziyor, sıra bağlayıcı | `mobile.md` | Her ölçek düzeltmesi beş dosyada çakışma riski taşıyor |
| Ölçüm tek viewport'ta yapılmış: 375×812 | `mobile.md` | Bu bir iPhone ölçüsü, en yaygın Android ölçüleri (360/384/393/412) test edilmemiş |

---

## 2. Referans cihaz listesi (20)

Kaynak sinyali: Counterpoint 2026 Q1–Q3 küresel listeleri (iPhone 17 ailesi,
Galaxy A07/A17, S26 Ultra hacmi taşıyor), Türkiye'de satışta Samsung,
aktif kullanımda Apple önde (StatCounter, Ekim 2026). Türkiye'ye özel bir
**model** sıralaması yayımlanmış değil. Bu yüzden liste "en yaygın ekran
yapıları"nı temsil ediyor, kesin bir satış sırası değil.

Viewport = varsayılan ekran boyutu ayarında CSS px (dp). Değerler **yaklaşık**,
Faz 0'da gerçek cihazda/emülatörde `window.innerWidth/innerHeight` ile doğrulanacak.

| # | Cihaz | OS (2026 sonu) | Viewport ~ | Sınıf | Not |
|---|---|---|---|---|---|
| 1 | Galaxy A07 4G | Android 15–16 / One UI 7–8 | 360×800 | S | HD+, en yüksek hacimli Android |
| 2 | Galaxy A17 4G/5G | Android 15–16 | 384×832 | M | |
| 3 | Galaxy A16 / A15 | Android 14–16 | 384×832 | M | Kurulu tabanda çok yaygın |
| 4 | Galaxy A06 / A05s | Android 14–15 | 360×800 | S | Düşük RAM, eski WebView |
| 5 | Galaxy A26 / A36 / A56 | Android 15–16 | 384×832 | M | |
| 6 | Galaxy S26 / S25 | Android 16 / One UI 8 | 360×780 | S | Küçük amiral gemisi **dar** |
| 7 | Galaxy S26 Ultra | Android 16 | 384×832 | M | |
| 8 | Galaxy Z Flip7/8 | Android 16 | 412×~960 | L-tall | Çok uzun, dar oran |
| 9 | Galaxy Z Fold7/8 | Android 16 | dış ~390×~880 / iç ~700×~780 | M + Fold | Açılınca tablet benzeri, katlanınca dar |
| 10 | Redmi Note 14/15 (4G/5G) | Android 15–16 / HyperOS | 393×873 | M | Türkiye'de güçlü |
| 11 | Redmi 14C/15C, Redmi A5 | Android 14–15 | 360×800 | S | Giriş segmenti |
| 12 | Poco X7 / F7 | Android 15–16 | 393×873 | M | |
| 13 | Oppo A5 / Realme C75 | Android 15 / ColorOS | 360×802 | S | |
| 14 | **Honor 600** / X8c / X9c | Android 15–16 / MagicOS | 393×873 (600: ölçülecek) | M | **Kullanıcının cihazı: status bar çakışması burada görüldü** |
| 15 | Tecno Spark / Infinix Hot | Android 14–15 / HiOS | 360×800 – 412×938 | S–L | Özelleştirilmiş WebView güncellemeleri yavaş |
| 16 | Pixel 9a / 10 | Android 16 | 412×915 | L | Stok Android referansı |
| 17 | iPhone 17 / 17 Pro | iOS 26 | 402×874 | M | Dynamic Island |
| 18 | iPhone 17 Pro Max / 18 Pro Max | iOS 26 | 440×956 | L | Dynamic Island |
| 19 | iPhone 16 / 16e / 15 | iOS 18–26 | 393×852 / 390×844 | M | 16e çentikli |
| 20 | iPhone 13 / 14 / SE | iOS 18–26 | 390×844 / SE 375×667 | M / S-short | SE çok kısa, alt home indicator yok |

### İşletim sistemi davranışı (ölçeği bozan asıl şeyler)

1. **Ekran boyutu (Samsung "Ekran yakınlaştırma", Android "Display size"):**
   dp genişliğini değiştirir. 384'lük bir A-serisi en büyük ayarda **~320dp**'ye iner.
   Bu yüzden en dar sınıf 360 değil **320**.
2. **Yazı boyutu (font scale):** Android 14+ en çok %200'e kadar, doğrusal olmayan
   ölçekleme. WebView metni sistem ayarıyla büyütür, px kutular büyümez → taşma.
   Samsung kullanıcılarında %115–130 yaygın.
3. **Edge-to-edge (Android 15+ zorunlu):** status bar ve navigasyon çubuğu artık
   uygulamanın üstünde. Inset'ler CSS'e doğru aktarılmazsa header ve nav kaybolur.
4. **Navigasyon modu:** gesture bar (~16–24dp) veya 3 tuş (~48dp). Alt boşluk sabit
   olamaz.
5. **Klavye:** WebView yeniden boyutlanınca `100dvh` kabuk küçülür, nav klavyenin
   üstüne çıkar. Kısa ekranlarda (SE, A07 klavye açıkken ~420px) form görünmez kalır.
6. **WebView sürümü:** düşük segment ve Transsion cihazlarda Chromium güncellemeleri
   gecikir. `dvh`, container query, `env()` desteği sürüme bağlı (minSdk 24 = Android 7).

---

## 3. Hedef: boyut sınıfları

| Sınıf | Genişlik (dp) | Kim | Davranış |
|---|---|---|---|
| **XS** | 320–359 | Ekran büyütmeli A-serisi, Fold dış ekran (eski) | Tek sütun, ikincil metinler gizli, kompakt kartlar |
| **S** | 360–383 | A07, A06, S26, Redmi C, Oppo/Realme | **Tasarım tabanı.** Her şey burada eksiksiz çalışmalı |
| **M** | 384–411 | A16/A17/A5x, S26 Ultra, Redmi Note, iPhone 16–17 | Varsayılan düzen |
| **L** | 412–479 | Pixel, Flip, Pro Max | Daha geniş kartlar, sabit max-width yok |
| **Fold / tablet** | 600+ | Fold iç ekran | İki sütun (liste + detay) veya 520px merkez sütun |

| Yükseklik sınıfı | Yükseklik (dp) | Davranış |
|---|---|---|
| **short** | < 700 | SE, klavye açık, bölünmüş ekran: header küçülür, nav gizlenebilir |
| **normal** | 700–880 | Varsayılan |
| **tall** | > 880 | Flip, Pro Max: ekstra içerik, boşluk dağıtılır |

---

## 4. Mimari kararlar

1. **Safe-area tek kaynaktan.** `viewport-fit=cover` eklenir. Capacitor 8'in
   SystemBars / inset yönetimi doğrulanır (env() çalışmıyorsa CSS değişkeni
   enjekte eden yol). Tek bir token seti olur: `--ri-safe-top/bottom/left/right`.
   Header `calc(56px + safe-top)`, nav `calc(64px + safe-bottom)`.
2. **Tipografi tokenları rem ile.** 11/12/13px'lik yüzlerce sabit yerine 6–7 adımlı
   bir ölçek (`--ri-text-2xs … --ri-text-2xl`), `rem` + `clamp()`. Sistem yazı
   boyutu büyüyünce kutular da büyür. 11px gövde metni → en az 12px (okunabilirlik).
3. **Sabit yükseklik yok.** Satır, kart ve buton yükseklikleri `min-height`'a geçer.
   Dokunma hedefi en az 44px.
4. **Kart düzeni container query ile.** Maç kartı, takım bandı, lineup grid ekran
   genişliğine değil kendi genişliğine göre karar verir. Böylece Fold iç ekranı ve
   web aynı bileşeni kullanır.
5. **Yükseklik sorguları ve klavye.** `@media (max-height: 700px)` ile short sınıfı.
   Klavye açıkken bottom nav gizlenir (`visualViewport` veya Capacitor Keyboard).
6. **Yazı boyutu politikası: KARAR b.** %130'da tavan (`MainActivity` → `WebSettings.setTextZoom`).
   iOS'ta karşılığı: Dynamic Type `-webkit-text-size-adjust` ile aynı %130 tavanı (iOS fazında).
7. **CSS sırasını sadeleştir.** Ölçekleme tokenları `rankit-tokens.css` adlı yeni bir
   dosyada, ilk sırada. Beş dosyadaki çakışan boyut kuralları bu iş sırasında
   tokenlara taşınır (yeni bir altıncı override katmanı eklenmez).

---

## 5. Fazlar

| Faz | İş | Çıktı / kabul |
|---|---|---|
| **0 — Ölçüm** | Referans matrisi: 320×640, 360×800, 360×780, 384×832, 393×873, 412×915, 412×960, 440×956, 375×667, 700×780 (Fold) × yazı ölçeği 1.0 / 1.3 / 2.0 × klavye açık/kapalı. Playwright ekran görüntüsü betiği + 1 gerçek Samsung A-serisi (yazı %130, ekran büyütme max) | Ekran × sınıf hata tablosu. Hangi ekranın nerede kırıldığı ölçülmüş olur |
| **1 — Kabuk** | `viewport-fit=cover`, safe-area tokenları, header/nav inset, edge-to-edge doğrulama (Android 15/16 emülatör, gesture + 3 tuş) | Hiçbir cihazda status/nav bar çakışması yok |
| **2 — Tokenlar** | Tipografi + boşluk ölçeği (rem/clamp), textZoom politikası (`MainActivity`) | 11px sabit sayısı ~0, %130'da taşma yok |
| **3 — Ekranlar** | Öncelik sırası: Discover/maç kartı → maç detayı/puanlama sheet'i → Companion → profil/koleksiyon → auth/onboarding. Sabit yükseklik → min-height, container query | Her ekran S ve XS sınıfında eksiksiz |
| **4 — Kısa ekran + klavye** | short sınıfı, klavye açıkken nav gizleme, sheet'lerde `max-height` dvh/svh | SE ve A07'de klavye açıkken form ve gönder butonu görünür |
| **5 — Fold / geniş** | KARAR: web'e yakın. 600dp+ genişlikte web bileşenleri (`web/`) ve web ızgarası kullanılır | Fold iç ekranında boş ya da gerilmiş görünüm yok |
| **iOS** | `npx cap add ios` (Mac + Xcode gerekir), status bar stili, home indicator, Dynamic Island. Safe-area tokenları iOS'ta `env()` üzerinden zaten çalışıyor | iPhone 13 → 17 Pro Max ve SE'de çakışma yok |
| **6 — Regresyon kapısı** | Faz 0 matrisi `tests/` altına kalıcı test olarak girer (taşma ve sınır kutusu kontrolü: yatay scroll yok, hedef ≥44px, metin kesilmesi yok) | Her PR'da otomatik koşar |

Tahmini sıra: 0 → 1 en acil (edge-to-edge Android 16'da zorunlu), 2 ve 3 en büyük iş.

---

## 6. Açık sorular

1. Honor 600'deki APK hangi commit'ten derlenmişti? Capacitor 8 (2026-10-05'ten beri)
   eski WebView'da inset'leri kendisi uygular. Çakışma görüldüyse ya APK daha eskiydi ya da
   MagicOS inset'leri farklı raporluyor. Yeni APK ile tekrar bakılacak.
