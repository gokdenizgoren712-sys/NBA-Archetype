# CHANGELOG — Primary Arch (`main`)

`main` = canlı site (Railway her push'ta deploy eder). Bu dosya `main`'e çıkan
sürümlerin birleşik notlarıdır. Çalışma branch'leri kendi notlarını
`changelogs/<branch>.md` dosyasında tutar (rankit, basketball, frontend, fantasy, games, beyin):
dört branch'in kökte ayrı `CHANGELOG.md` taşıması her birleştirmede çakışma
çıkarıyordu, bu yüzden branch notları kendi dosyalarına ayrıldı.

Sürüm çıkarken: her branch'in `changelogs/<branch>.md` "[Yayınlanmamış]" bölümü
buraya yeni sürüm başlığı altında toplanır, branch dosyasında da sürüm başlığına taşınır.

## v2.21.0 — 2027-01-02

### Eklendi

- **Eşlik uygulamasında 18 yaş onayı:** girişte bir kez sorulur, onaysız giriş verilmez. Hesap ve uygulama başına tutulur. RankIt etkilenmez.
- **Kişi ve giriş bileti:** `GET /api/companion/{app}/me`, `POST /ticket`, `/ticket/check`, `/people/gone`. Dış sunucu oturum anahtarını görmez; iki dakikalık tek kullanımlık biletle yalnız rastgele kimlik ve takma ad alır.
- Gizlilik sayfasına (TR + EN) ortak takım ve yaş onayı eklendi.

## v2.20.2 — 2027-01-02

### Değişti

- **Eşlik uygulamalarının gizlilik sayfası (TR + EN):** reklam (AdMob), Premium ve yalnız cihazda duran takım bilgileri eklendi; reklamlı sürüm testçiye ulaşmadan önce yayında.

## v2.20.1 — 2027-01-02

### Düzeltildi

- **Yayından sonra boş kalan Fantasy bölümleri:** yeni yayın maç kaydı dosyasını siliyor, ama "saatte bir çek" kaydı kalıcı diskte durduğu için dosya bir saate kadar geri gelmiyordu. Dosya yoksa bekleme artık 10 dakika (`api/fantasy_live.py`); dosya varken saatlik düzen aynı.

## v2.20.0 — 2027-01-02

Marka rehberi 2.0: site, oyunlar, fantasy ve RankIt aynı zemin, yazı tipi ve renkleri kullanır.

### Düzeltildi

- **Yanlış bakım ekranı:** veri henüz hazır değilken (ör. yayından sonraki ilk dakika, sezon maç kaydı yokken) bazı uçlar kodsuz 503 dönüyordu ve site bunu bakım sanıp bütün sayfayı kapatıyordu. Uçlardan gelen kodsuz 503 artık `service.not_ready` kodu alır (`api/errors.py`); gerçek bakım (`MAINTENANCE_MODE`) değişmedi.

### frontend

#### Değişti

- **Marka rehberi temeli:** üçüncü yazı tipi JetBrains Mono (küçük etiket, tarih, alt alta sayılar, kod); bütün `monospace` yazıları tek değişkene bağlandı (`--font-mono`).
- **Ortak renk değişkenleri** (`index.css`): rakip çifti `--you` fuşya, `--opp` turkuaz ve futbol karşılıkları, vurgu üstü yazı, çizgi, lig renkleri, mavi ve kırmızının koyu zemin tonu.
- **İkinci tur:** Compare'de oyuncu değiştirme kutusu kendi sütununda kalır; telefonda alt bilgi tek satır; Explore haritasında eksen yazıları üst üste binmez; cümleler Outfit'e alındı; rol etkisi grafiği ve yönetim grileri ortak renklerde.

### games

#### Değişti
- **Marka rehberi 2.0 — oyun alanı** (yalnız oyun dosyaları; index.css/kabuk değişmedi): "sen" fuşya (`--you`/`--you-text`), "rakip" turkuaz (`--opp`); koltuk/rakip renkleri `sport-theme.css`te tek yerde, avatar yazısı `-ink`ten. B notu artık rakip rengini ödünç almıyor (`--sb-grade-b`). `--sb-good/bad` #4ADE80/#F87171. Altın dolgu üstü yazı `var(--on-accent)`.
- Günlük oyun sayfa başlıkları sitenin `.pa-h1` stiline (Rajdhani 700, büyük harf, 54/34 px). Köşeler: kontrol 4, panel 6; hap/2–3 px'ler 4. Kart dışı 12 px altı yazılar 12; dokunma alanları 44. Franchise açılışında tek dolu altın düğme (ilk açık mod), ötekiler altın çerçeveli (`.ax-btn.outline`).
- **Mono denetimi + küçük yazılar (2. tur):** JetBrains Mono yalnız etiket/sayı/kod/tarihte kaldı; cümle, düğme ve durum metinleri (tagchip, g-status, vs-status, oda dönemi, mod meta, conn-pill, lb-modes, gs-hint) Outfit'e alındı. LineupGame.jsx eski grileri rehber renklerine (#A8A8B2/#8A8A94/#F2F2F4); leaderboard 11 px → 12, mod düğmesi 44. Franchise açılışında bölüm başlığı boşluğu.
- Arayüzdeki emojiler (👑 ★ 🔒 ve ödül satırı 🏅🌟⭐🛡🔥🏆) çizgi simgeye çevrildi; ödül metinleri emojisiz (engineText eşleşmesi eski emojili metni de kabul eder, TR/EN i18n birlikte). Paylaşım metni emojileri ve oyuncu kartı aynen kaldı. GameIcons çizgi 1,5.

### fantasy

#### Değişti — marka rehberi 2.0 (fantasy sayfaları)
- `--fz-*` renkleri ve JSX'teki sabit griler/yeşil/kırmızı/altın ortak değişkenlere bağlandı. Altın üstü yazı `--on-accent`, altın parlamalar kalktı.
- Takasta verdiğin taraf fuşya, aldığın turkuaz; haftalık eşleşmede sen/rakip aynı çift (adlar yazılı). Mock'ta yeşil oyuncu rengi mor oldu.
- Beyaz dolu düğmeler çerçeveli ikincil. Emoji/metin karakterleri (💬 ✕ ▲▼ → ‹ › ⋯ ×) çizgi simge oldu.
- Dokunma alanı 44 px, yazı en az 12 px, kontrol köşesi 4 / panel 6; mono yalnız etiket ve sayıda.

#### Düzeltildi
- 390/360 px'te taşmalar: ana sayfa draft sırası ızgarası (düğmeler üst üste biniyordu), oyuncu sayfası model/simülasyon tablosu. ADP'de iki etiketli satır sütunları kaydırmıyor.
- Soluk yazılar (mock boş pick numaraları, seçili plan satırı) 4,5 kontrastın üstüne çıkarıldı.

### rankit

#### Marka rehberi 2.0 uyumu (RankIt)
**Değişti**
- Bordo/kahve zemin gitti: zemin #0B0B0B, panel #131313, kutu #1A1A1A, yükselmiş #222, çizgi #262626, yazı #F2F2F4 / #A8A8B2 / #8A8A94 (rol değişkenleri `--ri-bg/panel/box/raised/line/ink`, `rankit-tokens.css`). Altın vurgu aynı; altın üstü yazı `--on-accent` (#14110A). Gölge/iskelet/üst-alt çubuk saydamlıkları da değişkenden.
- Olumlu #3fb08c → `--good`; hata #f5402e → `--ri-bad` #F87171 (ısı gradyanı #f5402e kalır, `--ri-heat-hot`). Liste vurguları altın/nötr (mor yok).
- 12px altı etiketler 12px (`--ri-fs-label`); kart/oyuncu kartı biçimi (FROZEN) aynen. JetBrains Mono yalnız küçük etiket/tarih/yığılı sayı; cümle ve düğmelerden çıktı. `rankit.css` kendi `--font-mono` tanımını bırakıp `index.css`'inkini kullanır.
- Maç kartında takım rengi yoksa gri yerine spor çifti (basketbol #DC1B99/#54E2E7, futbol #AE44FE/#5DCDFA).
- Android: splash (#0B0B0B + altın RankIt işareti + "BY PRIMARY ARCH") tüm boyutlarda, eski mavi mipmap'ler yeni işaretle, ikon zemini düz #FFB11B / işaret #14110A (degrade yok), `capacitor.config.json` backgroundColor #0B0B0B. APK üretilmedi.
- DESIGN.md yeni renklere güncellendi (kontrast ≥4.65). Testler: 11px kuralları 12'ye ve pinli renkler yeni jetonlara çekildi; başka test gevşetilmedi.

## v2.19.0 — 2026-12-29

### Eklendi
- **Companion uygulamalar için Google Play aboneliği (sunucu tarafı, varsayılan KAPALI):** `api/billing.py`. `POST /api/companion/{app}/billing/right` satın almayı Google'a sorar, gerekiyorsa hemen onaylar, isteğe bağlı hesaba bağlar ve 30 gün internetsiz geçerli imzalı (ES256) hak döner; `GET /api/companion/billing/keys` açık anahtar; `POST /api/billing/google/rtdn` Google bildirimi (Google imzalı kimlik denetimiyle). Saatlik onay, günlük bitiş ve iade denetimi. Her uygulamanın aboneliği ayrıdır. Bir satın alma tek hesaba bağlanır, 30 günde en çok 10 kurulumda geçer; hesap silinince bağ kalkar. Google cevap vermezse "hak yok" denmez, 503 döner. Açmak için `BILLING_ON=1` ve değişkenlerin tamamı gerekir; eksik olanların adı `sync-health.billing` içinde. Veri dışa aktarımına `subscriptions` eklendi. Yeni tablolar: `billing_purchases`, `billing_installs`, `billing_events`.

### frontend
- **Site reklamı altyapısı (Google AdSense), VARSAYILAN KAPALI**: `VITE_ADSENSE_CLIENT` + `VITE_ADSENSE_SLOT` derlemede dolu değilse Google'a tek istek gitmez. Açılınca yalnız blog yazısı, oyuncu profili, sözlük ve hakkında sayfasının sonunda; oyun, giriş, yönetim, yasal sayfa, RankIt ve mobil paketlerde yok. Reklam gelmezse/engellenirse alan kapanır. İzin sorulan bölgede alt bilgide "Ad choices"; gizlilik sayfasında (EN + TR) reklam bölümü yalnız açıkken görünür. AdSense panelinde "Auto ads" KAPALI kalmalı.
- **`/ads.txt` ve `/app-ads.txt`**: `ADS_PUBLISHER_ID` (pub-…) verilince Google'ın istediği satır, yokken 404 (eskiden ikisi de sitenin ana sayfasını döndürüyordu).
- **`index.html` eski adresi gösteriyordu**: sabit canonical (nba-archetypes.onrender.com) her sayfada ikinci canonical oluyordu; kaldırıldı. Paylaşım görseli/adresi ve başlık primaryarch.net / Primary Arch.

## v2.18.1 — 2026-12-28

### Kaldırıldı

- RankIt telefon menüsü: seçili sekmenin üstündeki altın çizgi kalktı. Seçili sekme altın renk ve büyüyen simgeyle belli olur.

## v2.18.0 — 2026-12-28

### basketball
- Eklendi: hesaba farklı e-postalı Google hesabı da bağlanabilir (mevcut şifreyle; hesabın e-postasına bildirim gider). Google girişi artık değişmeyen Google kimliğiyle eşleşir; başka hesaba bağlı Google reddedilir.
- Değişti: eşlik uygulamalarında oturum yenileme cevabı ağda kaybolursa 60 saniye içinde yeniden denenebilir, kullanıcı çıkarılmaz.

### frontend
- Eklendi: Ayarlar'da bağlı Google adresi, şifre adımı ve bağlantıyı kesme; uygulamadan gelen giriş ekranında isteğe bağlı "Google'ı da bağla".
- Eklendi: /nerdy-privacy (Primary Arch taktik tahtası uygulamalarının gizlilik sayfası, EN + TR).

## v2.17.1 — 2026-12-28

### basketball
- Eklendi: eşlik uygulamaları için dönen oturum yenileme anahtarı ve çıkış ucu; web ve RankIt oturumu değişmedi.
- Değişti: belge eşitleme sayacı hiç geri gitmez; çok eski kopya tam listeyi yeniden alır.

### frontend
- Düzeltildi: yasal sayfalarda ziyaretçiye görünen bitmemiş editör notları kaldırıldı; geri gelmesin diye test eklendi.
- Düzeltildi: telefonda alt bilgi bağlantıları kesilmiyor, alt satıra geçiyor.

## v2.17.0 — 2026-12-27

### basketball
- Eklendi: eşlik uygulamaları için ortak hesapla giriş devri (uygulamaya bağlı tek kullanımlık kod, PKCE zorunlu) ve belge eşitleme uçları (`/api/companion/{app}/docs`). `COMPANION_APPS` ayarı boşken yalnız RankIt çalışır.
- Eklendi: eşitlenen belgeler hesap silinince silinir, veri dışa aktarımına girer.

### frontend
- Eklendi: "sitede giriş, uygulamaya dön" ekranı (`/app-auth`); şifre sıfırlamadan sonra da aynı ekrana dönülür. RankIt girişi değişmedi.

## v2.16.1 — 2026-12-27

### basketball
- Düzeltildi: oyuncu ve gerçek lineup uçlarında sıfat, dönen verinin gerçek sezonundan alınır.

### frontend
- Düzeltildi: oyuncu sayfasında "Found in N lineups" notu telefonda kartın altında; 768–1023 px'te ad ile puan üst üste binmiyor.

## v2.16.0 — 2026-12-27

### basketball
- Eklendi: NBA oyuncularının arketip adının önünde, 1983-84'ten bugüne, canlı özelliklerinden en çok öne çıkanı sıfat olarak yer alır ("Gravity Engine"). Arketip, puan, eşik ve uyum hesapları değişmez. Veri yetmezse sıfat yazılmaz. Kapatma anahtarı: `TRAIT_LABELS_ENABLED=0`.

### frontend
- Eklendi: sıfatlı etiket kartlarda, oyuncu sayfasında, karşılaştırmada ve Explore'da; ikinci sıfat yalnız oyuncu sayfasında. 2013-14 öncesi için veri notu ve sözlükte açıklama (EN/TR).

## v2.15.15 — 2026-12-24

### basketball
- Eklendi: arketip adının önüne canlı özelliklerden tek sıfat koyma denemesinin raporları (1983-84'ten bugüne; yalnız rapor, sitede görünen etiket değişmez).
- Eklendi: 1996-97…2012-13 için NBA.com'un 5 temel oyuncu tablosu sunucuda toplanır (85 istek) ve hangi özelliklerin o yıllar için güvenilir olduğu ölçülür. Sonuç sync-health'te `raw_history.older` ve `raw_history.trait`.
- Değişti: arketip v2 ölçüm sonuçları geçiş planı belgesine işlendi.

## v2.15.14 — 2026-12-23

### basketball
- Eklendi: arketip v2 grupları tek sezon yerine tam verili bütün sezonlardan birlikte öğrenilip ölçülür (grup sayısı 4-7 karşılaştırması, yeni sıfat seçim kuralı, iki grup arasında kalan oyuncular). Yalnız rapor.

## v2.15.13 — 2026-12-23

### basketball
- Eklendi: arketip v2 ölçümleri (sıfat seçimi, şansa göre düzeltilmiş kararlılık, bootstrap, 1996-2012 eğrisi, savunma puanı katkıları). Yalnız rapor.
- Değişti: eski sezon doğrulaması web sürecinden ayrı, düşük öncelikli bir süreçte koşar.
- Düzeltildi: maç olaylarının katkı ölçümü 30 gün beklemek yerine aynı doğrulama sürecinde koşar.

## v2.15.12 — 2026-12-23

### basketball
- Eklendi: arketip v2 için eski sezon doğrulaması sunucuda hesaplanır (yalnız rapor, canlı etiketler değişmez).
- Belge: arketip v2 geçiş planı.

### frontend
- Eklendi: oyuncu sayfasında ayrı "Defense" bloğu.

## v2.15.11 — 2026-12-23

### basketball
- Eklendi: ayrı savunma puanı (0-100, sezon içi yüzdelik). Genel puan ve hesabı değişmedi.
- Değişti: Basketball-Reference pozisyonu alınamayınca oyuncunun geçen sezonki gerçek pozisyonu kullanılır. 2026-27'de bazı oyuncuların pozisyonu, arketipi ve genel puanı bu yüzden değişir; imzalar ve eşikler aynı.
- Eklendi: 2013-14…2024-25 ham tablolarını sunucuda yavaşça toplayan iş (ayrı klasör, canlı sayfaları etkilemez).
- Eklendi: Basketball-Reference 403 dönerse 7 gün istek atılmaz.
- Eklendi: arketip v2 dönem raporu (yalnız rapor).
- Düzeltildi: sezon başında kadro önerileri boş geliyor, rol grafiği hata veriyordu; maç eşiği artık sezonun ilerleyişine göre ölçeklenir.

### frontend
- Eklendi: oyuncu kartında ayrı "Defense" satırı.

## v2.15.10 — 2026-12-22

### basketball
- Eklendi: `sync-health providers.nba_season.build`: Basketball-Reference hatası, pozisyon kaynağı ve sayıları. Puanlar değişmedi.
- Eklendi: güncel sezonun ham tablosu B-Ref düşse bile saklanır; yedek pozisyon kuralının "ya olsaydı" raporu sunucuda üretilir (kural canlıya bağlı değil).
- Eklendi: genel puana savunma denemesi raporu (yalnız rapor).
- Düzeltildi: RAPM maç kapsamında payda ham maç kaydından alınır (2024-25'te %100'ü aşıyordu).

## v2.15.9 — 2026-12-22

### basketball
- Eklendi: 2025-26'da NBA.com Gravity listesinde olmayan ve P ≥ 0,80 kuralını geçen oyuncuya (şu an yalnız Curry) tahmini Gravity özelliği; `estimated_modifiers` ile işaretli. Overall, arketipler, imzalar ve eşikler değişmedi.
- Eklendi: `/api/historical/{sezon}/player/{ad}/scores` zengin sezonlarda `modifier_scores` ve `active_modifiers` döner.

### frontend
- Eklendi: oyuncu kartının Mods sekmesinde tahmini özelliğin yanında "est." / "tahmini" işareti ve açıklaması.
- Güvenlik: `es-toolkit` 1.47.1 → 1.54.0 (GHSA-mc5p-3gj7-h877; recharts üzerinden gelen dolaylı bağımlılık).

## v2.15.8 — 2026-12-22

### basketball
- Değişti: RAPM ve kadro dilimleri, tek kusuru dakika uyuşmazlığı olan maçları sıkı şartlarla kabul eder (`src/pbp/minutes_rule.py`). Simülasyona göre 2003-04…2006-07'de 2.431 maç geri döner; bu sezonların RAPM'i ve sonraki sezonların önselleri yeniden hesaplanır. Skor motoru, imzalar ve eşikler değişmedi.
- Eklendi: `sync-health gravity_history.steps` (son çalışma zamanı ve kısa hata).

## v2.15.7 — 2026-12-22

### basketball
- Eklendi: `rotation_study` ölçümü (pozitif kontrol, kutu yuvarlaması, kural simülasyonu, RAPM duyarlılığı). Doğrulama kuralı ve canlı RAPM değişmedi.

### frontend
- Düzeltildi: RAPM maç notu gerçek maç sayısını yazar.

## v2.15.6 — 2026-12-22

### basketball
- Eklendi: `/api/history/rapm` `fit` içinde `schedule_games`, `used_games`, `used_pct`.
- Eklendi: C1 raporu (`docs/reports/c1-rapm-tahmin.md`): arketip skorlarından sonraki sezon RAPM tahmini. Yalnız rapor.
- Eklendi: arketip v2 çok sezonlu koşusu, sunucuda (`gravity_history.e1_multi`). Yalnız rapor.

### frontend
- Düzeltildi: RAPM lider tablosunda sıra 1..N; eksik kapsamlı sezonlarda "Based on X of Y games" notu.
- Değişti: telefonda alt çubuk tek satır (~110 px → 44 px).

## v2.15.5 — 2026-12-22

### basketball
- Eklendi: RAPM sezon kapsamı (takvim maçının kaçı girdi, neden) sync-health'te; rotasyon dakika uyuşmazlığı ölçümü (`rotation_audit`). Doğrulama kuralı ve toleransı değişmedi.
- Eklendi: Gravity tahmini etki listesi (`docs/reports/gravity-etki-2025-26.md`) ve güncel sezon sınaması. Canlı puanlara bağlı değil.

## v2.15.4 — 2026-12-22

### basketball
- Düzeltildi: RAPM türetmesi ortak kilit doluyken 30 dk yerine 60 sn sonra yeniden dener; Gravity geçmiş çekimi önüne geçmez.
- Eklendi: RAPM fit süre denetimi ve ayrıntılı süreler; F1–F4 kalp atışı; kilidi hangi işin tuttuğu sync-health'te.
- Eklendi: listede olmayan oyuncular için Gravity tahmin prototipi ve raporu (`docs/reports/gravity-tahmin-2025-26.md`). Canlı puanlara bağlı değil.

## v2.15.3 — 2026-12-22

### basketball
- Eklendi: listede görülen her oyuncunun son Gravity değeri volume'da birikir (`gravity_last_seen`); puana bağlı değil.
- Eklendi: geçmiş sezon Gravity ölçümü sunucuda hesaplanır, sync-health `gravity_history.measure`.
- Eklendi: RAPM kalp atışı (`rapm_progress.heartbeat`); fit en çok 4 BLAS iş parçacığı kullanır.
- Değişti: arketip v2 prototipinde sıfatlar canlı özellik eşiklerini kullanır (yalnız rapor).

## v2.15.2 — 2026-12-22

### basketball
- Eklendi: geçmiş sezon GravityLeaders çekimi (sunucuda, sezon başına tek istek, volume'a); sync-health `gravity_history`. Yalnız ölçüm için, puanlara dokunmaz.
- Eklendi: arketip v2 prototipi (`src/archetype_v2.py`) ve raporu (`docs/reports/e1-arketip-v2-2025-26.md`). Canlı yola bağlı değil.
- Karar (Gökdeniz): TAGS.xlsx artık hedef değil; CLAUDE.md güncellendi. Canlı eşikler, imzalar ve etiketler değişmedi.

## v2.15.1 — 2026-12-22

### basketball
- Düzeltildi: RAPM türetmesi sezon ortasında da kaydedip çıkabiliyor; koşu başına toplam bütçe 15 dk (sezon içinde en çok +5 dk), ortak kilit uzun süre tutulmuyor.
- Eklendi: RAPM adım süreleri sync-health `pbp.derived.rapm_progress.last_season` içinde (yavaşlık teşhisi).
- Değişti: `run_validation.py` öğrenilen eşik dosyasını yalnız `--write` ile yazar.
- Rapor: A2-3, kullanıcının gördüğü eşik kuralının ölçümü. Canlı eşikler ve imzalar değişmedi.

## v2.15.0 — 2026-12-22

### frontend
- Eklendi: Lab → Shot Quality (liderler + oyuncu; PoE ± standart hata, hata payı içindeki farklar soluk).
- Eklendi: Shot Map'te "vs expected points" renk seçeneği; az şutlu kutular soluk.
- Eklendi: Lab → RAPM (liderler + oyuncu); veri dolana kadar "veri hazır değil" gösterir.
- Eklendi: oyuncu kartında kanıt rozeti (`evidence`).

### basketball
- Düzeltildi: RAPM türetmesi sezon başına kaydediyor, yeniden başlayınca kaldığı yerden sürüyor; koşu başına 12 dk bütçe, ilerleme sync-health `pbp.derived.rapm_progress`.
- Eklendi: `evidence` alanı `/api/players` ve `/api/players/{name}/scores` yanıtında.
- Eklendi (yalnız araç/rapor): lig kuantiline göre eşik öğrenme, prospect backtest altyapısı, A2-2 varyant / B2 etki / C2 / D2 raporları.
- Değişmedi: canlı eşikler (`config/learned_thresholds.json`), imzalar, overall. Yeni eşikler kullanıcı onayı bekliyor.

## v2.14.0 — 2026-12-22

### basketball (istatistiksel güçlendirme: A1–A3, B1–B3)
- Eklendi: RAPM, hücum/savunma ayrı (`/api/history/rapm`); `/api/history/seasons` artık `rapm` listesini de verir.
- Eklendi: beklenen şut değeri ve PoE (`/api/history/shot-quality`, `/leaders`; `/shot-map` kutularında `xpts_diff`).
- Eklendi: skor tablosunda `evidence` (low/med/high) alanı, yalnız gösterim.
- Eklendi: değişmezlik test paketi; sızıntı, büzme ve çift sayım raporları (`docs/reports/`).
- Değişmedi: imza ağırlıkları, eşikler, MIN_PRIMARY, overall formülü.
- Not: deploy sonrası RAPM ve xPts tüm sezonlar için bir kez türetilir (ilk tur uzun).

## v2.13.1 — 2026-12-21

### basketball
- Düzeltildi: PBP yeniden türetme yeni deploy'dan sonra 1 saatlik deneme penceresi yüzünden tetiklenmiyordu (Free Throws 503, Time Machine kadroları boş). `needs_rebuild` `_all__rosters` eksikliğini de görüyor; `run_once`'ta çift F4 koşusu kaldırıldı.

## v2.13.0 — 2026-12-21

### frontend (History + Lab sayfaları)
- Eklendi: History F2 sekmeleri (Worth Watching, Craziest, Heartbreak, Biggest Shots, Closers, Champions Elo), F4 (Rivalries, Milestones, Revenge), F5 (Holidays, Time Machine).
- Eklendi: Analyze → Lab bölümü: Lineups, Duos & Trios, On-Off, Closing Lineups, Archetype Fit, Assist Network, Signature Moves, Shot Map, Nemesis, Free Throws.
- Değişti: sezon seçiciler yalnız türetilmiş sezonları listeler (`/api/history/seasons`).

### basketball (PBP F5)
- Eklendi: Free Throw Lab (`/free-throws*`), Holiday games (`/holidays*`), Time Machine veri katmanı (`/time-machine/team`, `/matchup`; dönemler arası "eğlence tahmini").
- Eklendi: `GET /api/history/seasons`.
- Not: F4 adım listesi değiştiği için F4 tüm sezonlar için yeniden türetilir; kadrolar (`_all__rosters`) ilk türetme turunda oluşur.

## v2.12.0 — 2026-12-21

### basketball (PBP F4)
- Eklendi: asist ağı + arketip asist ağı (`/api/history/assist-network`, `/archetypes`).
- Eklendi: Signature Moves (şut alt türü) + altıgen şut haritası (`/signature-moves`, `/shot-map`).
- Eklendi: Rivalries, Nemesis/Revenge, Milestone Watch (`/rivalries`, `/nemesis`, `/revenge`, `/milestones/*`) — 1946+ maç kaydından.
- Düzeltildi: closers / en büyük şutlarda boş oyuncu adı (gamelog_player'dan).
- Değişti: Worth Watching tarihsel yüzdelik bileşiği (üst uçta 9.9 doyması giderildi). `DERIVE_VERSION`=3 → tüm sezonlar otomatik yeniden türetilir.

## v2.11.0 — 2026-12-20

### Eklendi (frontend) — History bölümü
- Analyze altında **History** (`/basketball/history/{elo,scorigami,margins,one-of-one}`): güncel Elo sıralaması + franchise zaman çizgisi + tüm zamanların zirveleri; Scorigami ızgarası (bir kez görülen skorlar altın) + skor sorgulama; Margins histogramı + en büyük/en yakın; One of One filtrelenebilir liste. TR/EN.

### Düzeltildi (frontend)
- Bakım sayfası yalnız gerçek bakımda açılır: kodlu 503'ler (history.no_data, assistant.unavailable, capspace.board_building…) sayfanın kendi durumuna düşer (`lib/maintenance.js`).

### Eklendi (basketball) — PBP F2
- Kazanma olasılığı modeli (lojistik; fark/√kalan süre, fark, ön-maç Elo, OT; walk-forward Brier/kalibrasyon) + `/api/history/wp/model`, `worth-watching` (1–10, sonucu söylemez; RankIt maç kimliğiyle `/worth-watching/rankit/{id}`), `craziest`, `heartbreak`, `biggest-shots` (WPA), `closers` (+arketip), `elo/champions`.
- Türetme `DERIVE_VERSION` değişince otomatik yeniden koşar.

### Eklendi (basketball) — PBP F3
- Beşliler ve on/off (rotasyon + olaylardan dilim bazlı; yalnız pbp ve rotasyonu doğrulanmış maçlar, `coverage`): `/api/history/lineups` (clutch dahil), `duos`, `trios`, `on-off` (+arketip filtresi), `closing-lineups`.
- `/api/history/archetype-fit?kind=duo|trio`: arketip ikili/üçlülerinin ampirik net rating'i (0'a çekilmiş) + elle yazılmış AFFINITY_MATRIX ile sıra korelasyonu — AYRI ölçüm tablosu, global varsayılana karışmaz.

### Düzeltildi (basketball)
- `/api/history/elo/current` yalnız aktif 30 franchise; tarihsel kod zinciri genişledi (UTH→UTA, SAN→SAS, PHO→PHX, CHO→CHA…).

### Eklendi (big-games)
- Card Duel / Franchise / oda hataları kodlu (`duel.*`, `franchise.*`, `cards.*`, `room.*`, +115 kod, TR/EN).
- Admin **Arcade balance** (`/admin/arcade-balance`, `GET /api/admin/arcade-balance?days=7|30`): Franchise şampiyonluk dağılımı/0 oranı, joker oranları, Card Duel sınıf kazanma; karar A bantlarına göre işaretli.

## v2.10.0 — 2026-12-20

### Eklendi (basketball) — PBP özellikleri F0 + F1 (plan: docs/plans/pbp-veri-katmani.md §12)
- **F0 altyapı:** `api/pbp_derive.py` türetme işçisi (günde bir, `nba_season` kilidi, çıktı `season_data/pbp/derived/`), `POST /api/admin/pbp/derive`, admin parquet dışa aktarma (`/api/admin/pbp/export`, `/export/derived`), `src/pbp/common.py` (oyun saati, clutch, sezon→arketip). sync-health `pbp.derived`.
- **F1 takım tarihi** (`/api/history/*`, herkese açık): Elo 1946+ (liderlik peak/end, güncel, franchise geçmişi; SEA→OKC gibi zincirler), Scorigami (tüm skorlar, sorgu, o gün ilk kez görülenler), Margins (histogram, en büyük/en yakın), One of One (tek kez görülen sayı-ribaund-asist çizgileri). Türetme koşmadıysa 503 `history.no_data`.
- Canlı veriye karşı henüz çalıştırılmadı (sahte veriyle test); ilk türetme deploy'dan ~15 dk sonra.

### Değişti (frontend)
- 4 yeni hata kodunun TR/EN karşılığı (`history.*`, `pbp.export_empty`).

## v2.9.3 — 2026-12-20

### Düzeltildi
- **Franchise ön yüz bayrağı derlemeye ulaşmıyordu:** `Dockerfile`'da `VITE_FRANCHISE` build ARG'ı yoktu; Railway değişkeni bundle'a gömülmüyordu. ARG + ENV eklendi. Franchise Roguelike açılışı: Railway'de `FRANCHISE_ENABLED=1` + `VITE_FRANCHISE=1`.

## v2.9.2 — 2026-12-19

### Değişti (frontend)
- **Sunucu hata mesajları Türkçe (i18n Faz 6 ön yüz):** `i18n/apiError.js` `errorText(t, body)` tek noktada; `code` varsa `err.<code>` (params ile), yoksa/genel kodsa `detail`'e düşer. `errors.en.js`/`errors.tr.js` 171 anahtar (`tests/api-error.test.mjs` error_codes.json ile parity). Giriş/kayıt/şifre/ayarlar/hesap silme, oyunlar, tahminler, Fantasy ve Guess bağlandı. Admin/RankIt/Card Duel/Franchise kapsam dışı. Bilinen: `{what}` gibi sunucu kaynaklı parametre adları TR cümlede İngilizce kalır; 4 kodun backend detail'i Türkçe/ham (backend'de İngilizceleştirilecek).

## v2.9.1 — 2026-12-19

### Değişti (frontend)
- **Yasal sayfalar Türkçe:** Gizlilik Politikası, Kullanım Koşulları, Topluluk Kuralları, Ortaklık Bildirimi, İletişim ve Sorumluluk Reddi iki dilde (`legal.*` sözlüğü + `pages/legal/legalTr.jsx`). İngilizce metin ve tarihler aynı; TR başında "çelişki halinde İngilizce metin geçerlidir" notu. Çeviri hukuki inceleme görmedi.

### Eklendi (basketball)
- **API hata kodları (i18n Faz 6 backend):** kullanıcıya dönen hatalar `{detail (aynen), code, params?}` (`api/errors.py`, 174 kod `api/error_codes.json`'da); Pydantic 422 → `validation.invalid_input`. Kapsam dışı: RankIt, admin, Card Duel/Franchise uçları. Bekçi test `tests/test_api_error_codes.py`. Ön yüz çevirisi sonraki sürümde.

## v2.9.0 — 2026-12-19

### Değişti (big-games)
- **Card Duel Türkçe:** `/basketball/game/duel` artık `TRANSLATED_ROUTES`'ta; tüm sekmeler, sınıf/taktik/nadirlik adları, maç günlüğü ve erişilebilirlik etiketleri iki dilde (`tests/duel-tr-leftovers.test.mjs`).

### Gizli (bayrakla kapalı, kodu tamam)
- **Franchise Roguelike R1–R4 tamamı:** 10 sezonluk kampanya, jokerler (52), pazar/takas/karar anları, saha avantajı, MVP/All-League + hanedan, Front Office meta ağacı, Daily / Era 80s–10s / $20 modları, Aynı Tohum Yarışı (imzalı, tohum gizli yarış kodu, replay doğrulamalı), 2–4 kişilik Ortak Draft Ligi (yılan draft, insan-insan takas, süre aşımları, kopana AI).
- Açmak için Railway'de birlikte: `FRANCHISE_ENABLED=1` (backend) + `VITE_FRANCHISE=1` (ön yüz derlemesi). Yeni tablolar `CREATE TABLE IF NOT EXISTS`, migration yok.
- Denge hedefleri (kullanıcı kararı A): 10 sezonda ort. 1–2 şampiyonluk, 0 oranı ≤%45; joker max ≤%35 (5 sezon) / ≤%55 (10 sezon). Ölçüm: ort. 1,06, joker max %46, 0 oranı %52 (N=50, ±%7).
- Bilinen: 3–4 insanlı lig ve kopma tarayıcıda denenmedi (testte var); TR'de nadirlik etiketleri küçük harf.

## v2.8.0 — 2026-12-19

### Eklendi (games / big-games)
- **Card Duel** (`/basketball/game/duel`): gerçek oyuncu kartlarıyla maaş tavanı altında 12 kartlık deste, 4 çeyreklik gizli beşli + taktik düellosu; sunucu-otoriter tohumlu motor. Modlar: Vs AI (3 zorluk, 5 hazır deste), Play a friend (kodlu oda, 30 sn hamle süresi, kopanın yerine AI), Ranked (Elo, çeyreklik sezon, eşleştirme kuyruğu, liderlik), Cup (3–4 kişilik eleme, izleyici görünümü), Daily (ortak 40 kartlık havuz, günde tek deneme, replay doğrulamalı skor), History (10 basamaklı şampiyon merdiveni, "Chicago '96").
- Yeni tablolar: `duel_ratings`, `duel_daily`, `duel_ladder` (+ boş `franchise_runs`); ilk açılışta `CREATE TABLE IF NOT EXISTS` ile oluşur.

### Gizli (bayrakla kapalı)
- Franchise Roguelike: kodu main'de, `FRANCHISE_ENABLED` (frontend `constants/features.js` + Railway env) kapalı — menüde yok, rota `/basketball/game`'e yönlenir, API uçları 404, ısıtma çalışmaz. Kart Düellosu sayfaları şimdilik İngilizce.

## v2.7.26 — 2026-12-19

### Değişti (frontend)
- Sert köşe dili site genelinde geri getirildi: kartlar ve paneller 6px, butonlar/inputlar/chip'ler 4px, yuvarlak öğeler yuvarlak. 38 dosyada sabit değerler token'a çevrildi; oyuncu ticaret kartı ve RankIt istisna. DESIGN.md güncellendi; 6px üstü köşeyi yakalayan regresyon testi eklendi.

## v2.7.25 — 2026-12-19

### Düzeltildi (frontend)
- Cap Space: kart altındaki OFF/DEF/CHM satırı üç eşit hücre (sayı üstte, etiket altta); telefonda taşmıyor, yandaki kartın satırıyla birleşmiyor. Deal or Dunk kutu değeri, Higher/Lower değeri ve HL Race satır adı dar ekranda taşmıyor.

## v2.7.24 — 2026-12-16

### Düzeltildi (frontend)
- Lineup oyunu dönem seçimi: ≤700px'te kartlar tek sütun, başlık yıl etiketine binmiyor (≤1100px kuralı ≤700px kuralını eziyordu). Small Ball açıklamasının Türkçesi düzeltildi.

## v2.7.23 — 2026-12-16

### Eklendi (frontend)
- Türkçe arayüz Faz 6 (cila): Blog arayüzü (yazı gövdeleri İngilizce), dialog erişilebilirlik etiketleri, Higher/Lower paylaşım metni, `og:locale` tr_TR/en_US. TR taşma taraması 9 rotada temiz. Böylece site arayüzü baştan sona iki dilde; kalanlar: sunucu hata mesajları (basketball), RankIt/admin/yasal metinler kapsam dışı.

## v2.7.22 — 2026-12-16

### Eklendi (frontend)
- Türkçe arayüz Faz 5c/3: Lineup oyununun tek kişilik ve arkadaşla modu, draft ekranları, sonuç/sezon ekranları, sezon simülasyonu, draft analizi, playoff tablosu, şampiyon penceresi ve paylaşım kartı iki dilde. Motor metinleri (ödül, tur adı, uyarı) hesap koduna dokunmadan `game/engineText.js` ile çevrilir. Tüm oyun rotaları artık Türkçe.

## v2.7.21 — 2026-12-15

### Eklendi (frontend)
- Dil düğmesi her yerde: mobil üst çubukta her sayfada 🌐 + öteki dilin kodu (tek dokunuşla geçiş); masaüstünde küre simgeli, yüksek kontrastlı EN·TR.
- Türkçe arayüz Faz 5b + 5c (kısmi): Predictions, tahmin listeleri, Guess; Lineup oyunu mod seçimi ve kuralları, Online Opponent, Same Screen ve ortak karşılaşma ekranları iki dilde. Tek kişilik/arkadaşla mod ve sezon simülasyonu sonraki sürümde.

## v2.7.20 — 2026-12-15

### Eklendi (frontend)
- Türkçe arayüz Faz 5a: günlük oyunlar (Higher/Lower + Race, Chemistry + Draft, Daily Player + Duel, Deal or Dunk + Showdown, Cap Space), oda lobisi, liderlik tablosu ve günlük oyun şeridi iki dilde. Paylaşım metinleri ve sunucu metinleri Faz 6'ya kadar İngilizce.

## v2.7.19 — 2026-12-14

### Eklendi (frontend)
- Türkçe arayüz Faz 4: Fantasy'nin tamamı (ana ekran, League Assistant, Rankings, ADP, oyuncu, Draft Plan, Mock, Simulator, Trade, Week, Schedule, Saved, Methodology) iki dilde. Asistan isteği ve Yahoo bağlantısı seçili dili taşır, asistan Türkçe cevap verir. Sunucu metinleri (takas gerekçesi, roster notları, hata detail'leri) Faz 6'ya kadar İngilizce.

## v2.7.18 — 2026-12-14

### Eklendi
- (games) **Cap Space**: yeni günlük oyun. Beş maaş kademesindeki 25 oyuncudan tek bütçeyle beşini seç, beşlin günün ev takımına karşı oynasın. Tahta ayrı süreçte kurulur ve önceden ısıtılır; liderlik tablosu. Ortak maç motoru Big Games'in birikimsiz yorgunluk ve küçük kadro faul düzeltmeleriyle güncel.
- (fantasy) Asistan sohbeti `lang` (en|tr) alır, Türkçe seçiliyse Türkçe cevap verir; Yahoo bağlantısı dile göre açılır.

### Değişti
- (frontend) Kullanılmayan RadarProfile, RoleBreakdown, PlayerNameInput bileşenleri silindi.

## v2.7.17 — 2026-12-14

### Eklendi (frontend)
- Türkçe arayüz Faz 3b: Explore, Compare, Affinity, Lineups (+RoleImpactChart), Fundamentals/Glossary/About, Methodology, Leaderboard iki dilde; 6 NBA dönemi için Türkçe etiket ve özet. About'taki sürüm geçmişi İngilizce kalır.

## v2.7.16 — 2026-12-14

### Düzeltildi (basketball)
- PBP rotation v8: maçta bir takım zaten kaynak sorunlu ise ve öteki takımın bozuk dönemleri yalnız n<5 ise o takım da kaynak verisi eksik sayılır. Tek başına n<5 hâlâ mismatch. RULES_VERSION=8.

## v2.7.15 — 2026-12-14

### Eklendi (frontend)
- Türkçe arayüz Faz 3a: Oyuncular, oyuncu profili, G-League/NCAA/EuroLeague oyuncu listeleri ve oyuncu kartı iki dilde; 12 çekirdek arketip için Türkçe kısa tanım (`i18n/archetype.tr.js`). Sunucudan gelen metinler (prospect güçlü/zayıf yanlar, hata mesajları) Faz 6'ya kadar İngilizce.

## v2.7.14 — 2026-12-14

### Düzeltildi (basketball)
- PBP rotation v7: takım verisi eksik eşiği %60 (iki takım ayrı; ikisi de eksikse maç komple kaynak sınıfı). Yeni "kaynak OUT hatası" sınıfı (aynı anda >5 kişi + dakika kutudan fazla, 48'de tıkanma). Sayaçlar `sync-health.pbp.source_missing_kinds {team, out}`. RULES_VERSION=7.

## v2.7.13 — 2026-12-14

### Eklendi (frontend)
- Türkçe arayüz Faz 2: Home, giriş/kayıt/şifre/e-posta onayı, Ayarlar (4 sekme), Profil, Hesap silme, Google girişi iki dilde; tarihler dile göre.
- Çevrilmemiş rotalarda içerik `lang="en"` (TR'de "FİLTERS" gibi noktalı İ biter); `En` ve `rich` yardımcıları; çevrilmiş dosyalarda sabit İngilizce metin bekçisi testi.

## v2.7.12 — 2026-12-14

### Eklendi (frontend)
- Türkçe arayüz Faz 1: EN·TR düğmesi (üst çubuk + mobil menü), varsayılan dil kayıtlı seçim > tarayıcı > EN, `<html lang>`; `t(key, vars)`, çoğul, `fmtNumber/fmtPct/fmtDate`; kabuk (Sidebar, MobileDrawer, PageBar, Footer, 404, hata ekranları, TermsBanner) Türkçe. EN/TR anahtar eşliği testi. Plan: `docs/plans/i18n.md`.

### Düzeltildi
- (frontend) MobileDrawer'da kullanıcı kartına tıklama `navigate` tanımsız olduğu için patlıyordu.
- (basketball) PBP: kural sürümü değişince açılıştaki revalidate artık koşar (v5/v6 atlanıyordu); açılış hatası `sync-health.pbp.startup_error`'da görünür.

## v2.7.11 — 2026-12-13

### Düzeltildi (basketball)
- PBP rotation: aynı oyuncunun çakışan/örtüşen giriş-çıkış aralıkları birleştirilir (çift satır veren 2023-24 maçları).
- "Kaynak verisi eksik" sınıfı: bir takımın rotation verisi kaynakta yoksa mismatch sayılmaz, `sync-health.pbp.source_missing` ayrı sayar. RULES_VERSION=6.

## v2.7.10 — 2026-12-13

Birleşen branch: `basketball`.

### Değişti
- **PBP teşhisi (kural aynı)**: kalan 20 mismatch maç için ayrıntı genişletildi — pbp: tekrar eden actionNumber/actionId, en sapan oyuncunun
  puan getiren olay satırları; rotation: taraf başına satır, boş zamanlı satırlar, sahadaki oyuncu sayısı dağılımı, takım başına not5,
  kutu skorunda olup rotasyonda olmayan oyuncular. `RULES_VERSION=5` → ağsız yeniden doğrulama ayrıntıyı yeniden yazar.

Ayrıntılar: `changelogs/basketball.md`.

## v2.7.9 — 2026-12-13

Birleşen branch: `basketball`.

### Düzeltildi
- **PBP PTS v4**: kaçan atış/FT tespiti açıklamayı büyük harfe çevirip "MISS" önekine bakıyordu; "Missi 5' Driving Layup" gibi
  'Miss…' soyadlı oyuncuların tüm puanları 0 sayılıyordu (tam geri doldurmada 143 maç). Artık yalnız büyük harfli "MISS " öneki.
  `RULES_VERSION=4` → saklı maçlar ağsız yeniden doğrulanır. `mismatch_samples` her kural grubundan örnek gösterir (6 örnek).

Ayrıntılar: `changelogs/basketball.md`.

## v2.7.8 — 2026-12-13

Birleşen branch: `fantasy`.

### Değişti
- **Yahoo onay bekleniyor**: Yahoo Fantasy Sports API ayrı başvuru/onay istiyor (sports.yahoo.com/developer/access); onaysız uygulamada
  lig çağrıları 403. Kullanıcıya artık "Yahoo hasn't approved this app for Fantasy data yet. Use screenshots meanwhile." (424); onay gelince
  kendiliğinden kalkar. `xoauth_yahoo_guid` (deprecated) yoksa bağlantı kurulur, guid ilk `users;use_login=1` yanıtından benimsenir.

Ayrıntılar: `changelogs/fantasy.md`.

## v2.7.7 — 2026-12-13

Birleşen branch: `fantasy`.

### Düzeltildi
- **Yahoo canlı ilk deneme**: OAuth çalışıyor, lig listesi çağrısı Yahoo'dan 403 döndü. Yukarı akış hataları artık 502 yerine 424
  (Railway ağ geçidi 502 gövdesini yutuyordu, kullanıcı "Request failed (502)" görüyordu); 403'te eyleme dönük mesaj; Yahoo çağrı
  ve hata gövdesi logu (token yok); kısa zaman aşımı; "Try loading leagues again" düğmesi.

Ayrıntılar: `changelogs/fantasy.md`.

## v2.7.6 — 2026-12-13

Birleşen branch: `fantasy`.

### Eklendi
- **Yahoo her yerde**: Fantasy ana ekranında Yahoo kartı (bağlan / bağlı lig + son senkron + League Assistant), Simülatör / Takas /
  Bu hafta'da dördüncü kadro kaynağı "Yahoo roster" (`GET /api/fantasy/yahoo/roster`), girişsiz basılırsa giriş → otomatik Yahoo
  onayı, Ayarlar → Connections'ta "Yahoo Fantasy — Disconnect". Bir Yahoo hesabı tek Primary Arch hesabına bağlanır.

Ayrıntılar: `changelogs/fantasy.md`.

## v2.7.5 — 2026-12-13

Birleşen branch: `fantasy`.

### Eklendi
- **League Assistant: "Connect Yahoo league"** (Yahoo Fantasy Sports API, OAuth 2.0 + PKCE, `fspt-r`): mevcut hesaba bağlanan lig
  kaynağı; lig seçimi + içe aktarma (takımlar, kadrolar, puanlama, matchup, hareketler, sahiplik %), "Sync now", günde bir otomatik
  yenileme, bağlantıyı kesme. Token'lar şifreli. `YAHOO_CLIENT_ID`/`YAHOO_CLIENT_SECRET` yoksa kapalı. Canlıda henüz denenmedi.

Ayrıntılar: `changelogs/fantasy.md`.

## v2.7.4 — 2026-12-13

Birleşen branch: `basketball`.

### Düzeltildi
- **PBP PTS v3**: puan yalnız olaydan türetilir (shotValue yoksa description '3PT' → 3, değilse 2; Heave 3; FT 'MISS' değilse 1),
  skor farkı yedeği kaldırıldı. Revalidate durumu değişmeyen mismatch maçların ayrıntısını da yeniler. `RULES_VERSION=3`.

Ayrıntılar: `changelogs/basketball.md`.

## v2.7.3 — 2026-12-13

Birleşen branch'ler: `basketball` (içinde `fantasy` ve `social`), `frontend`.

### Eklendi
- **Admin Content Studio** (`/admin/content`, yalnız admin): Last night ve Last week (Pazar→Cumartesi ET, her Pazar donmuş
  anlık görüntü) tabloları + CSV; Fantasy sekmesi `GET /api/admin/content/fantasy-week` (+`/weeks`, Pazartesi 08:00 ET anlık
  görüntü, 5 bölüm). Ağ/LLM yok, mevcut veriyi okur.
- `api/content_sync.py`: günlük leaguegamelog (oyuncu+takım) çekimi volume'a; `sync-health.providers.content_gamelog`.
- `docs/plans/social.md`: Alp'in salt-okunur veri oturumu kararı ve Content Studio kapsamı.

### Düzeltildi
- **PBP PTS kuralı**: `pointsTotal` maç toplam skoru çıktı; artık Made Shot → shotValue, FT → 1 (MISS değilse), eski
  çekimlerde skor farkı. `RULES_VERSION=2` → saklı maçlar açılışta ağsız yeniden doğrulanır.

### Değişti
- **Ana giriş sayfası kaydırmasız**: kart çizimleri kaldırıldı, kartın tamamı tıklanır; kısa ekranda/telefonda ikincil metin gizlenir.

Ayrıntılar: `changelogs/basketball.md`, `changelogs/fantasy.md`, `changelogs/social.md`, `changelogs/frontend.md`.

## v2.7.2 — 2026-12-13

Birleşen branch: `basketball`.

### Eklendi
- **PBP mismatch teşhisi**: her uyuşmazlık kural/oyuncu/kutu vs olay değeri/ham şema ayrıntısı taşır;
  `sync-health.pbp.mismatch_samples` + `mismatch_rules`; yönetici `GET /api/admin/pbp/mismatches`, `/game/{id}`.
- **Yeniden doğrulama (ağ yok)**: `POST /api/admin/pbp/revalidate`, `requeue-mismatch`; açılışta otomatik revalidate ve
  `PBP_REQUEUE_MISMATCH=N` ile N maçı bir kez yeniden çekme (admin oturumu gerekmez).
- `sync-health.pbp.disk.projection`: tam geri doldurma için gereken alan.

### Değişti
- PBP disk biçimi: türetilebilir sütunlar atıldı, küçük tipler, zstd 9 (≈%13 küçük, bilgi kaybı yok).

### Düzeltildi
- `pbp.mismatch_pct` maç bazlı (önceki %50 gösterimi yanlıştı).

Ayrıntılar: `changelogs/basketball.md`.

## v2.7.1 — 2026-12-12

Birleşen branch'ler: `games`, `basketball`.

### Eklendi
- **G-League günlük sync** (basketball): Railway her gün G-League sezonunu çeker → skor tablosu → volume
  (`api/gleague_season_sync.py`, `src/build_gleague.py`; NBA sync'iyle ortak kilit). Okuma yolu önce volume, sonra repo.
  `sync-health` → `providers.gleague_season`; yönetici `POST /api/admin/trigger-gleague-refresh`. Normal sezon başlamadan
  "no games yet" ile başarılı biter, dosya yazmaz.

### Değişti
- **Guess → Predictions "Season picks"** (games): `/basketball/game/predictions/guess[/:roomId]`; eski `/basketball/guess`
  linkleri yönlenir, localStorage ve `api/guess.py` değişmedi. Sol menüde Play altındaki Guess kalktı.

### Düzeltildi
- **Predictions kendi listen slotları** (games): kartlar slottan taşıyor/çakışıyordu (129px kart, 92px slot), yerleşince
  slot zıplıyordu, × düğmesi rozeti kapatıyordu → kart slot genişliğine uyar, boş/dolu aynı boyut, numara ve × yerinde.
- Açılıştaki "EKSİK kritik data: gleague__2026-27" uyarısı (dosya artık sunucuda üretiliyor).

Ayrıntılar: `changelogs/{games,basketball}.md`.

## v2.7.0 — 2026-12-12

Birleşen branch'ler: `games`, `basketball`, `rankit`, `fantasy`.

### Eklendi
- **PBP / maç kaydı veri katmanı** (basketball, bayrak KAPALI): `src/pbp/` + Railway işçisi `api/pbp_sync.py`; `PBP_BACKFILL=1`
  ile açılır, `PBP_BACKFILL_LIMIT=N` N maçta durur. Çıktı volume'da (`season_data/pbp/`). `GET /api/rankit/sync-health` → `pbp`
  bölümü (ilerleme, mutabakat, ETA, volume disk). `POST /api/admin/pbp/start|pause`. Plan: `docs/plans/pbp-veri-katmani.md`.
- **Oda kalıcılığı** (games): Race/Duel/Showdown/Draft odaları `arcade_room_state` tablosunda; deploy sonrası tahta geri gelir.
- **Bağlantı rozeti** (games): 5 sn kalp atışı; kopan oyuncuya "offline · reconnecting…", kendi kopmanda sarı şerit;
  yeniden bağlanma penceresi 180 sn.
- **Daily Player boy verisi** (games): B-Ref oyuncu dizininden `data/bref_player_heights.parquet`; boyu boş kayıt 853 → 33.
  Açılışta Daily/HL/Deal önbellek ısıtma.

### Düzeltildi
- **N1** (games): Daily Player tahmin token'ı tek kullanımlık nonce taşır (tekrar → 409).
- **Deal or Dunk misafir** (games): imzalı httpOnly çerez + IP özeti tavanı; localStorage silmek günlük tahtayı sıfırlamaz.
- **RankIt DFL-Supercup** (rankit): FotMob'un "Super Cup" adı kabul edilir.
- WS testlerinin aralıklı takılması (games): tek paylaşımlı olay döngüsü + 30 sn watchdog.

Ayrıntılar: `changelogs/{games,basketball,rankit}.md`.

## v2.6.4 — 2026-12-09

Birleşen branch: `rankit`.

### Düzeltildi
- **RankIt futbol senkronu teşhisi**: hata mesajı artık sayfa yolunun sonucunu da taşıyor (`last response: 401; page: <kod>`),
  böylece Railway'den FotMob sayfasının da engellenip engellenmediği görülür.
- **Eski "upcoming" maçlar** kapanmıyordu: kapatma turun sonunda NBA zaman aşımından sonra çalışıyordu; artık futbol turundan hemen
  sonra da çalışır. `/sync-health` `catalog.past_upcoming_by_provider` döner (yalnız `fotmob` kapanır).

Ayrıntılar: `changelogs/rankit.md`.

## v2.6.3 — 2026-12-09

Birleşen branch'ler: `basketball`, `games`, `fantasy`, `rankit`, `beyin`.

### Eklendi
- **Online oyun modları** (games): Higher/Lower **Race**, Daily Player **Duel**, Deal or Dunk **Showdown** — 2–4 kişi, sunucu-otoriter
  (gizli değerler istemciye gitmez). Oda oyunları: `hl-race`, `daily-duel`, `deal-showdown`.
- **NCAA (828) ve EuroLeague (237) 2026-27 verisi** (basketball); lig sayfaları en yeni sezonla açılır. G-League 2026-27 henüz yok.
- **Tek maç simülatörü** (fantasy, NBA Kupa finali videosu için): `python -m src.fantasy.matchup --home X --away Y --sims 50000 --neutral`
  → kazanma %, skor/fark/toplam baremleri, oyuncu baremleri, dikkat edilecek oyuncular, Türkçe özet + 4 grafik (`docs/matchup/`).
  Takım katmanı backtest: Brier 0.216 (yazı-tura 0.250), toplam MAE 14.8; oyuncu katmanı backtest edilmedi.
- **Fantasy asistanı takasları**: iki taraflı takas motoru + kabul olasılığı (likely/possible/long shot; unlikely gösterilmez),
  `evaluate_trade` / `find_trades` araçları ile serbest takas soruları (en çok 3 araç turu).
- `docs/plans/ROADMAP.md` + alan planları (`docs/plans/<alan>.md`) ve beyin notları (`knowledge/<alan>-durum.md`).

### Değişti
- Games QA: tek aktif menü öğesi + oyun başına ikon, breadcrumb düzeltmeleri, kartlarda sezon etiketi, Chemistry bulmacasında
  ≥4 arketip/≥3 pozisyon, Predictions yan paneli, oyun sayfası genişliği 1120px; `build_season.py` `team_standings` üretir.
- Fantasy League Assistant: masaüstünde solda takımlar, sağda sabit sohbet; mobilde yüzen düğme + sheet.
- `.gitignore`: lig skor dosyaları sezon bağımsız allowlist; beyin oturum günlükleri (`daily/`, `receipts/`, `knowledge/v3/`) git dışı.

### Düzeltildi
- **RankIt futbol senkronu** (FotMob 2026-12-02'den beri 401): `/api/data/*` imzalı istek istiyor; imza taklit edilmeden aynı veri
  herkese açık sayfadaki `__NEXT_DATA__`'dan okunuyor (katalog, canlı skor, kadro, olaylar). Ayrıca 6 saatten eski "upcoming"
  maçlar skorsuz `finished` olur; `/sync-health` `catalog.past_upcoming` döner.
- **Daily Player isim önerileri** sabit `top: 88px` yüzünden bazı ekranlarda alanın çok altına düşüyordu; artık alanın hemen altında,
  tek harften itibaren (en çok 8).

Ayrıntılar: `changelogs/{basketball,games,fantasy,rankit,beyin}.md`.

## v2.6.2 — 2026-12-08

Birleşen branch: `beyin`.

### Eklendi
- **AvenoxBeyin 3.23.0 (ikinci beyin)**: ajanlar için kaynak bağlantılı Markdown hafızası. `beyin.py`, `.claude/scripts/beyin_v3_*`,
  5 skill (beyin, beyin-doktor, beyin-guncelle, beyin-kontrol, veri-cek), companion klasörü, `knowledge/` notları.
  Claude Code hook'ları `.claude/settings.local.json`'da (SessionStart, UserPromptSubmit, araç kullanımı, PreCompact,
  SessionEnd) — tüm oturumlarda çalışır; yollar bulut oturumunun `/home/user/NBA-Archetype` yoluna bağlı.
  `CLAUDE.md`/`AGENTS.md`'ye `beyin-v3` yönetilen bölümü eklendi. Site davranışı değişmedi.

Ayrıntılar: `changelogs/beyin.md`.

## v2.6.1 — 2026-12-08

Doğrudan sürüm branch'inde düzeltme.

### Düzeltildi
- **Oyun sayfaları kaymıyordu**: Predictions, Chemistry, Higher/Lower, Daily Player ve Deal or Dunk'ta içerik ekranın
  altında kesiliyordu (kabuktaki `<main>` `overflow-hidden`, bu sayfaların kendi kaydırma kabı yoktu). Kaydırma
  `<main>`'e verildi (`arcade.css`).

## v2.6.0 — 2026-12-08

Birleşen branch: `games`.

### Eklendi
- **Predictions** (`/basketball/game/predictions`): veri destekli MVP Ladder (günlük ▲/▼), All-Star (Doğu/Batı),
  All-NBA 1./2./3. takım ve DPOY/ROY/6MOY/MIP merdivenleri. Ağırlıklar `config/predictions.py`'de; 65 maç kuralı
  sabit eşik değil, kalan maçla ulaşılabilirlik projeksiyonu. API `/api/predictions/{mvp|all-star|all-nba|awards}`,
  günlük cache, `prediction_snapshots` tablosu.
- **Predictions — kendi listelerin**: MVP top 10, All-Star (Doğu/Batı) ve All-NBA listeni kur; masaüstünde
  oyuncu kartı havuzundan sürükle-bırak, mobilde slota dokun → ara → seç. Girişli kayıt (`user_predictions`), paylaşım
  linki, Primary Arch ile örtüşme skoru, topluluk konsensüsü. API `/api/prediction-lists/*`, sunucu doğrulamalı.
- **Çok oyunculu odalar (M0)**: sunucu-otoriter oda motoru, REST + WebSocket `/api/arcade/ws/{kod}`, lobi,
  yeniden bağlanma, `arcade_rooms` tablosu.
- **Chemistry Draft (M1)**: 2–4 kişilik online yılan draft, 20 sn tur + otomatik seçim, gizli skor sızmaz.

Ayrıntılar: `changelogs/games.md`.

## v2.5.2 — 2026-12-08

Birleşen branch: `games`.

### Değişti
- **Oyunlarda sitenin gerçek oyuncu kartı**: `PlayerCard` artık `size` (xs/sm/md/lg; gerçek yerleşim, transform yok),
  `interactive={false}`, `selected`, `disabled` ve `hidden` (alan listesi; gizli veri DOM'a yazılmaz, "?" maskesi) alıyor.
  Higher/Lower, Chemistry, Daily Player ve Deal or Dunk bu karta geçti, oyuna özel sahte kartlar kaldırıldı. API'ler
  `card` alanı taşır; sorulan/gizli alanlar gönderilmez. Players/Compare/Profil'deki varsayılan kart görünümü değişmedi.

Ayrıntılar: `changelogs/games.md`.

## v2.5.1 — 2026-12-08

Birleşen branch'ler: `fantasy`; Chemistry düzeltmesi doğrudan sürüm branch'inde.

### Eklendi
- **Fantasy League Assistant — paylaşılan lig**: ligi kuran davet linki paylaşır (yenilenebilir/kapatılabilir, lig başı
  20 üye); üyeler ortak kadrolar üzerinden KENDİ sorularını sorar (sohbet kişisel, "benim takımım" üye bazında). Kadroyu
  her üye güncelleyebilir ("updated … by X"); silme ve davet yönetimi yalnız kurucuda; üye olmayana erişim yok. Davet
  linkiyle gelen girişsiz kullanıcı girişten sonra lige otomatik döner (yalnız site içi `next`). Mevcut ligler otomatik
  taşınır (kurucu üyeliği + "my team").

### Düzeltildi
- **Chemistry günlük bulmacası canlıda 500 veriyordu**: güncel sezonda (Aralık, en çok ~21 maç) sabit 35 maç şartı havuzu
  boşaltıyordu. Eşik artık sezonun ilerleyişine göre ölçekli; havuz yetmezse tarihsel sezona düşer.

Ayrıntılar: `changelogs/fantasy.md`.

## v2.5.0 — 2026-12-08

Birleşen branch'ler: `games`, `fantasy`; düzeltme doğrudan sürüm branch'inde.

### Eklendi
- **Games / Deal or Dunk** (`/basketball/game/deal`): 26 kutuda oyuncu-sezonlar, banker her tur somut bir oyuncu
  teklif eder ("The Banker offers 1996-97 Dennis Rodman — Deal or Dunk?"); son iki kutuda Swap/Keep. **Lineup modu**:
  PG→C 5 tur, final skor beş oyuncunun lineup uyumu (toplam değer değil), "par" ile kıyas. Yeni `deal_sessions`
  tablosu otomatik; kapalı kutu değerleri yanıtlarda yok.

### Düzeltildi
- **Chemistry Puzzle canlıda açılmıyordu** (ilk istek Cloudflare 524, sonra 500): `api/main.py`'de lineup fit skoru →
  harmanlı affinity → lineup arketipleri → lineup fit skoru döngüsü, RecursionError'a kadar tüm lineup'ları yüzlerce
  kez yeniden skorluyordu. Arketip çifti dakikaları fit'siz ayrı önbelleğe alındı; soğuk istek ~0.3 sn. Lineups ve
  Affinity sayfalarının ilk açılışı da hızlandı. Harmanlanan matris değişmedi.
- **Fantasy League Assistant**: prompt caching artık gerçekten çalışıyor (2. mesaj ~3 kat ucuz); okunamayan ekran
  görüntüsünde net "try a sharper capture" mesajı (422) ve kota sayılmıyor; hata logları HTTP durum kodu ve API
  mesajını (anahtar maskeli) gösteriyor. Gerçek API ile duman testi: `scripts/fa_live_smoke.py`.

Ayrıntılar: `changelogs/games.md`, `changelogs/fantasy.md`.

## v2.4.0 — 2026-12-07

Birleşen branch'ler: `games` (Games), `fantasy` (Fantasy Assistant).

### Eklendi
- **Games / Chemistry Puzzle** (`/basketball/game/chemistry`): günlük 10 oyuncudan en uyumlu beşliyi seç; sunucu 252
  beşlinin hepsini puanlar, skor günün beşlileri içinde 0–100 (en kötü–en iyi). Günlük + Practice (tarihsel sezon).
- **Games / Daily Player** (`/basketball/game/daily-player`): günün gizli oyuncusunu 8 tahminde bul; 7 sütun ipucu
  (arketip, modifier, on yıl, takım, pozisyon, boy, peak overall), emoji ızgarası paylaşımı.
- **Fantasy / League Assistant** (`/basketball/fantasy/league-assistant`): kullanıcının gerçek fantasy ligi için
  sohbet asistanı. Takım ekran görüntüsünden kadro okuma (Claude Haiku 5.5, gerekirse Sonnet 5.5), onaylanan kadrolar
  saklanır; trade/waiver adaylarını bizim kod hesaplar, Sonnet 5.5 seçip gerekçe yazar. Maliyet limiti: aylık
  `MONTHLY_BUDGET_USD` (vars. $40, %95'te durur), günlük bütçe/15, kişi başı 100 mesaj + 20 görüntü. `ANTHROPIC_API_KEY`
  yoksa "coming soon". Yeni tablolar (`fa_*`, `llm_usage`) otomatik.

### Düzeltildi
- Testler: aynı IP'den gelen TestClient istekleri bellekteki hız sınırını (120/dk) aşıp ilgisiz testlere 429
  döndürüyordu; `tests/conftest.py` her testten önce sayacı sıfırlıyor.

### Bilinen eksik
- Daily Player: 2013-14 öncesi peak sezonlarda boy/modifier "no data".
- Oyunlar henüz sitenin oyuncu kartlarını kullanmıyor (sıradaki iş).

Ayrıntılar: `changelogs/games.md`, `changelogs/fantasy.md`.

## v2.3.0 — 2026-12-07

Birleşen branch'ler: `fantasy` (Games).

### Eklendi
- **Games / Higher-Lower** (`/basketball/game/higher-lower`): iki oyuncu-sezon kartı; "Higher overall score?",
  "More of a <Archetype>?", "More points per game?", "Higher BPM?". Günlük 10 soru (herkese aynı, paylaşım ızgarası)
  ve Endless (ilk yanlışta biter). Havuz 1983+ NBA; zorluk turla artar.
- **Arcade altyapısı:** `src/arcade/`, `api/arcade.py` (`/api/arcade/*`), `arcade_runs` tablosu (otomatik), Games
  ana sayfasında ve menüde "Daily games". Sonraki günlük oyunlar (Chemistry Puzzle, günlük gizli oyuncu, Deal or Dunk)
  bunun üstüne geliyor.

### Bilinen eksik
- Günlük modda bir tur yeniden sorgulanarak cevaba önceden bakılabiliyor (skor sunucuda hesaplandığı için liderlik
  bozulmuyor ama hile mümkün). Sunucu oturumuyla kapatılacak.

Ayrıntılar: `changelogs/fantasy.md`.

## v2.2.4 — 2026-12-07

Birleşen branch'ler: `rankit`.

### Düzeltildi
- **rankit:** Çok sözcüklü aramada 4 haneli yıl artık maçın OYNANDIĞI yılla da eşleşiyor ("Spurs Seattle 2005"
  2005 playoff serisini bulur); sezonun başladığı yıl ("2004") ve "2004-05" yazımı da çalışıyor.

Ayrıntılar: `changelogs/rankit.md`.

## v2.2.3 — 2026-12-07

Birleşen branch'ler: `rankit`.

### Düzeltildi
- **rankit:** Web hızlı puanlama (kartta R) POTM'a yol vermiyordu: puan verilince "LOG & CHOOSE" düğmesi
  kaydeder ve maç panelini (Community + oyuncu seçici) açar. Canlı maç yanıtlarıyla seçici testleri eklendi.

Ayrıntılar: `changelogs/rankit.md`.

## v2.2.2 — 2026-12-07

Birleşen branch'ler: `rankit`.

### Düzeltildi
- **rankit:** POTM seçicisi NBA / tarihsel maçlarda açılıyor ama oyuncu listesi BOŞ görünüyordu: `PlayersPicker`
  yalnız `STARTED` / `CAME ON` rollerini listeliyordu, sezon kadrosu oyuncularının rolü `ROSTER`. Artık üç rol de
  listeleniyor; web ve telefon aynı bileşeni kullandığı için ikisi birden düzeldi.
- **rankit (CI):** Güncelleme bandının APK indirme bağlantısı store paketine giriyordu; artık derlemede düşüyor.
- **rankit:** Hızlı puanlama POTM sormuyordu; sonuç ekranına "Player of the match and respect are under Edit." ipucu.

### Eklendi
- **rankit:** Android sideload: açılışta yeni sürüm varsa üstte "Update" bandı. APK 0.7.2-alpha (versionCode 15)
  — derlenip admin RankItReleases'ten yüklenmesi gerekiyor (bulutta Android SDK yok).

Ayrıntılar: `changelogs/rankit.md`.

## v2.2.1 — 2026-12-07

Birleşen branch'ler: `rankit`.

### Eklendi
- **rankit:** Tarihsel NBA playoff maçları: 1983-84 → 2024-25, 3290 maç, 42 sezon
  (`data/nba_hist_playoffs.parquet`). Deploy sonrası sunucu açılışında `stage='Playoffs'` ile kendiliğinden
  içe aktarılır. Veri stats.nba.com bulut IP'lerini engellediği için lokalde
  `src/fetch_playoff_schedules.py` ile üretildi; `fetch_schedules.fetch_season_schedule` artık `season_type` alıyor.

Ayrıntılar: `changelogs/rankit.md`.

## v2.2.0 — 2026-12-07

Birleşen branch'ler: `rankit`, `fantasy`.

### Eklendi
- **rankit:** Tarihsel NBA kataloğu: 1983-84'ten 2024-25'e normal sezonun 47.882 maçı RankIt'te
  kendiliğinden (`api/rankit_hist_import.py`, `data/nba_hist_games.parquet`; sunucu açılışında arka planda bir
  kez koşar). Dönem takımları (Seattle SuperSonics, New Jersey Nets...) bugünkü franchise'a bağlı, takım
  sayfasında sezon seçici, sezon kadrosuyla POTM, çok sözcüklü arama ("Rockets Spurs 2004").
- **rankit:** Admin "Add a match" (`POST /api/rankit/admin/import-match`): katalog dışındaki tek bir maçı
  elle ya da Sofascore olay kimliğiyle ekleme; kadro girilirse POTM açılır. Saati bilinmeyen eski maçlar
  yalnız tarihle gösteriliyor (`date_only`).
- **fantasy:** Takas önerileri (Trade ideas): Sell high / Buy low sinyallerinden 1×1 ve paket takaslar
  (2 ver 1 al, 1 ver 2 al, 3 ver 2 al, 2 ver 3 al), `POST /api/fantasy/trade/ideas`.

### Düzeltildi
- **rankit:** Takım adıyla aramada ve takım/oyuncu sayfalarında geçmiş maçlar çıkmıyordu (liste gelecek
  fikstürle doluyordu). Son oynananlar ve sıradakiler artık ayrı listeler.
- **rankit:** POTM seçicisi basketbol ve elle eklenen maçlarda açılmıyordu. Kadro yoksa sezon kadrosu,
  hiç oyuncu yoksa nedenini yazan bir metin gösteriliyor.

Ayrıntılar: `changelogs/rankit.md`, `changelogs/fantasy.md`.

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
