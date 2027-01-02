# CHANGELOG — `frontend` branch (changelogs/frontend.md)

Kapsam: React/Vite arayüzü — Primary Arch marka kimliği (frontend/)

Bu dosya `frontend` branch'indeki güncelleme notlarını tutar (v2.1.0'da kökteki
CHANGELOG.md'den buraya taşındı; kökteki dosya artık `main`'in birleşik sürüm notları). Her commit, aynı notları
commit mesajında da taşır. `main`'e sürüm PR'ı açılırken "Yayınlanmamış" bölümü
yeni bir sürüm başlığına (tarih + sürüm) taşınır.

Format: her giriş **Eklendi / Değişti / Düzeltildi / Kaldırıldı** başlıkları altında.

## [Yayınlanmamış]

## v2.20.2 — 2027-01-02

### Değişti

- **Eşlik uygulamalarının gizlilik sayfası (TR + EN):** reklam (AdMob), Premium ve yalnız cihazda duran takım bilgileri eklendi. Reklamlı sürüm testçiye ulaşmadan önce yayına girer.

## v2.20.0 — 2027-01-02 (main'e çıktı)

### Değişti

- **Marka rehberi temeli:** üçüncü yazı tipi JetBrains Mono (küçük etiket, tarih, alt alta sayılar, kod); bütün `monospace` yazıları tek değişkene bağlandı (`--font-mono`).
- **Ortak renk değişkenleri** (`index.css`): rakip çifti `--you` fuşya, `--opp` turkuaz ve futbol karşılıkları, vurgu üstü yazı, çizgi, lig renkleri, mavi ve kırmızının koyu zemin tonu.
- **İkinci tur:** Compare'de oyuncu değiştirme kutusu kendi sütununda kalır; telefonda alt bilgi tek satır; Explore haritasında eksen yazıları üst üste binmez; cümleler Outfit'e alındı; rol etkisi grafiği ve yönetim grileri ortak renklerde.

## v2.19.0 — 2026-12-29 (main'e çıktı)

### Eklendi
- **Marka 2.0 ikinci tur**: Compare'da sezon + arama satırı kendi sütununda kalır (1024/1280/1440 taşma yok); mobil alt bilgi tek satır (kısa "Guidelines/Affiliate", telif gizli, 44 px); Explore haritası eksen yazıları dar ekranda kenara alındı (üst üste binmez); mono yalnız etiket: `Percentile within…` / `.pp-h`, `.lu-h` notları ve sıralama kutusu Outfit; RoleImpactChart 12 px altı yazılar 12 px, maviler `--blue-text`; admin eski griler `--text-*`.
- **Marka rehberi 2.0 (site, oyunlar/fantasy/RankIt/admin hariç)**: og-image yeniden (1200x630, renkli logo, Rajdhani, "Read the game by archetype", primaryarch.net; kaynak `design/og-image.html`, üretim `node scripts/build-og-image.mjs`); favicon 16-32 px için dolu yapı, kural 6-42; Compare'da iki oyuncu hep `--you`/`--opp` (arketip rengi yalnız arketip etiketinde, yazı `--you-text`); G League/NCAA/EuroLeague/NBA renkleri `--lg-*`'dan (nav.js, PaIcon.jsx, LeaguePlayers.jsx); eski gri hex'ler (#b4afa8/#8b857e/#f2efea/#5a5650) `--text-*`'a; kart dışı 12 px altı yazılar 12 px; mono yalnız etiket/tarih/sayı (düğmeler ve not cümleleri Outfit; mono ağırlıkları 400/500); dokunma hedefi 44 (giriş bağlantıları, dil düğmesi mobil, Explore segmentleri, History çipi, Lineups/Fundamentals çipleri); kullanılmayan BrandIcons simgeleri ve LeagueIcons.jsx silindi; kart notundaki ⚠ kaldırıldı.
- **Site reklamı altyapısı (Google AdSense), VARSAYILAN KAPALI**: `VITE_ADSENSE_CLIENT` + `VITE_ADSENSE_SLOT` derlemede dolu değilse Google'a tek istek gitmez. Açılınca yalnız blog yazısı, oyuncu profili, sözlük ve hakkında sayfasının sonunda; oyun, giriş, yönetim, yasal sayfa, RankIt ve mobil paketlerde yok. Reklam gelmezse/engellenirse alan kapanır. İzin sorulan bölgede alt bilgide "Ad choices"; gizlilik sayfasında (EN + TR) reklam bölümü yalnız açıkken görünür. AdSense panelinde "Auto ads" KAPALI kalmalı.
- **`/ads.txt` ve `/app-ads.txt`**: `ADS_PUBLISHER_ID` (pub-…) verilince Google'ın istediği satır, yokken 404 (eskiden ikisi de sitenin ana sayfasını döndürüyordu).

### Düzeltildi
- **`index.html` eski adresi gösteriyordu**: sabit canonical (nba-archetypes.onrender.com) her sayfada ikinci canonical oluyordu; kaldırıldı. Paylaşım görseli/adresi ve başlık primaryarch.net / Primary Arch.

## v2.18.0 — 2026-12-28 (main'e çıktı)

### Eklendi
- **Google hesabı bağlama (e-postası farklı olabilir)**: Ayarlar > Bağlantılar'da "Bağlı: <adres>" gösterilir; hesabın e-postası farklıysa not düşülür; "Bağlantıyı kes" etiketi. E-postası farklı Google'da şifreli hesap şifre adımı görür (şifre alanı, Google'ı bağla / Vazgeç); yanlış şifre, çok deneme, başka hesapta kullanımda, zaten başka Google bağlı, e-posta uyuşmazlığı hataları EN+TR metinlerle gösterilir.
- **`/app-auth`: "Google'ı da bağla" önerisi**: ana düğmenin altında, isteğe bağlı; aynı ekranda bağlanır, ardından uygulamaya devam edilebilir; zaten bağlıysa bağlı adres gösterilir (`google_email` yoksa öneri çıkmaz). `/rankit/mobile-auth` akışına dokunulmadı.
- **`/nerdy-privacy` (Football Nerdy / Basketball Nerdy gizlilik politikası)**: girişsiz, noindex, alt bilgide/yasal menüde bağlantısı ve sitemap kaydı YOK. EN + TR. Taslaktaki [DOLDUR]/⚖ işaretleri, "açılınca eklenecek" ve "yayımlamadan önce" bölümleri ile giriş notu çıkarıldı; bilinmeyen (yasal ad, ülke, dayanak, kayıt süresi sayısı, yaş, yanıt süresi) alanlar metne konmadı; yürürlük tarihi 28 Aralık 2026 (sürümde düzeltilecek), IP/istek kayıtları "standart sunucu günlüğü" olarak listelendi. Veri sorumlusu: Primary Arch (sitedeki gizlilik sayfası gibi). Google bağlama cümlesi eklendi. Test: sayfada DOLDUR/⚖/PLACEHOLDER kalmasın, hiçbir yerden bağlanmasın.

## v2.17.1 — 2026-12-28 (main'e çıktı)

### Düzeltildi
- **Yasal sayfalar**: kullanıcıya görünen bitmemiş "[PLACEHOLDER: …]" / "[YER TUTUCU: …]" editör notları kaldırıldı (Gizlilik 4, Şartlar 2, Ortaklık bildirimi 1 — boş kalan paragraf dahil —, İletişim'deki veri kaynağı cümlesi; EN + TR). Yeni hukuki iddia eklenmedi. Test: kullanıcıya görünen kaynaklarda `PLACEHOLDER` / `TODO` / `FILL IN` / `YER TUTUCU` notu girmesin.
- **Ortak alt bilgi, telefon (≤767 px)**: bağlantılar yatay kayan şeritte kesik görünüyordu (360 px'te "Community guidelines" yarım kalıyordu); artık sarıyor, hiçbir bağlantı kesilmiyor (360/390: iki satır, ≥768 değişmedi). EN + TR.


## v2.17.0 — 2026-12-27 (main'e çıktı)

### Eklendi
- **Eşlik uygulamaları için "sitede giriş → uygulamaya dön" ekranı (`/app-auth?app=<id>&challenge=<43 karakter>`)**: `/rankit/mobile-auth` akışının genel hali; RankIt yolu ve davranışı değişmedi. Oturum yoksa mevcut giriş/kayıt (Google, şifre, şifre sıfırlama) sonrası app + challenge korunarak bu ekrana dönülür (şifre sıfırlama e-postası başka sekmede açılırsa 1 saatlik yerel kayıtla). Oturum varsa hangi hesapla devam edileceği gösterilir, "başka hesap kullan" düğmesi vardır; kod yalnız düğmeye basınca istenir. Dönüş adresi yalnız sunucunun verdiği `deep_link` (web/script scheme'leri reddedilir; URL'den adres alınmaz). Eksik/bozuk bağlantı, bilinmeyen uygulama, ağ/sunucu hatası, kodun süresinin dolması ve "uygulama açılmadı / kurulu olmayabilir" halleri açık mesaj + yeniden dene ile. Uygulama adı yazılmaz (genel metin). Yeni hata kodları `auth.unknown_app`, `auth.app_pkce_required` sözlükte (backend dalı birleşince json'a düşer). Dosyalar: `pages/AppAuth.jsx`, `lib/appAuth.js`. TR/EN.


## v2.16.1 — 2026-12-27 (main'e çıktı)

### Düzeltildi
- **Oyuncu sayfası, telefon**: "Found in N lineups · sezon" notu kartın sağındaki dar bir sütuna sıkışıyordu; artık kartın altında tam genişlikte, ortalı.
- **Oyuncu sayfası, 768–1023 px (kenar çubuğu açık)**: kart + başlık yan yana sığmıyordu (ad ile puan çakışıyor, sağ taraf kesiliyordu); bu aralıkta tek sütuna (başlık → kart → gövde) alındı. 360/390/768/1440 px, EN/TR kontrol edildi; 1440 px değişmedi.

## v2.16.0 — 2026-12-27 (main'e çıktı)

### Eklendi
- **Arketip etiketine sıfat ("Gravity Engine")**: NBA yanıtlarındaki `trait_adj` / `trait_adj2` / `trait_est` alanlarıyla etiket `{sıfat} {arketip}` görünür (yardımcı: `lib/trait.js`, bileşen: `components/ArchLabel.jsx`). Alan yoksa/null ise bugünkü görünüm birebir. Kartta tek sıfat; `trait_adj2` yalnız oyuncu sayfasında "Also: …"; `trait_est` → ayrı "est."/"tahmini" işareti (metne gömülü değil; kartta/profilde dokunma-klavye ile açılır). Filtre/renk/URL/sözlük anahtarları `primary_arch` ile çalışmaya devam eder. 2013-14 öncesi sezon seçiminde (Players, Compare) tek satır not; Glossary'de kısa açıklama. Gösterildiği yerler: oyuncu kartı (yüz, radar özeti, benzerler, kariyer satırları), oyuncu sayfası (rozet, ikinci sıfat, benzer oyuncular, SEO açıklaması), Compare (seçici + başlık), Explore (harita ipucu + seçili oyuncu). Kart meta satırı uzun etikette sarar. TR/EN.

## v2.15.12 — 2026-12-23 (main'e çıktı)

### Eklendi
- **Oyuncu sayfasında ayrı "Defense" bloğu**: karttaki satırla aynı bileşen (`DefenseRow`, `defenseView`) oyuncu sayfasında (`/basketball/players/{ad}`) açıklama kutusunun altında, RATING/RANK/GAMES üçlüsünün dışında ayrı küçük blok olarak gösterilir; alan yoksa blok hiç görünmez. TR/EN.

## v2.15.11 — 2026-12-23 (main'e çıktı)

### Eklendi
- **Oyuncu kartında ayrı "Defense" puanı satırı (hazırlık)**: `defense_score` (+ varsa `defense_score_pos` → "Among SG: 99", `early_season` → "Early season" etiketi, `low_minutes` → "Not enough minutes") genel puandan ayrı küçük satır olarak radar sekmesinde gösterilir; açıklama: "Percentile among this season's players. Separate from the overall rating." API bayrağı kapalıyken alan yanıtta yok → satır hiç görünmez (testli). Başka nedenle null ise de satır yok. TR/EN.

## v2.15.9 — 2026-12-22 (main'e çıktı)

### Eklendi
- **"Tahmini" özellik işareti**: API `estimated_modifiers` içindeki özellik (2025-26 Gravity, şimdilik yalnız Curry) oyuncu kartının Mods sekmesinde etiketin ve çubuğun yanında "est." / "tahmini" işaretiyle gösterilir; işaret bir düğmedir (dokunma/klavye ile açılır, aria-expanded) ve açıklama metnini ("NBA.com doesn't list a Gravity value … our estimate.") gösterir. Alan yoksa (eski yanıt) hiçbir şey değişmez. TR/EN.

## v2.15.7 — 2026-12-22 (main'e çıktı)

### Düzeltildi
- RAPM maç notu gerçek `fit.used_games` değerini kullanır (yüzdeden hesaplayınca 1 maç kayıyordu).

## v2.15.6 — 2026-12-22 (main'e çıktı)

### Değişti
- **Mobil footer tek satır (~44px)**: sabit-yükseklikli kabukta akışa alınamadığı için (her sayfa kendi içinde kaydırır; footer bilinçli olarak hep görünür) 3-4 satıra sarıp ~110px yer kaplıyordu; mobilde tek satırda yatay kaydırılır hale geldi.
- **RAPM**: lider tablosu gösterilen listede 1..N numaralanır (süzgeç sonrası sıra atlamıyor); `fit.schedule_games` + `fit.used_pct` (<%90) varsa "Based on N of M games" notu, alan yoksa not yok. TR/EN.

## v2.15.0 — 2026-12-22 (main'e çıktı)

### Düzeltildi
- **Shot Quality / RAPM tabloları (390 px)**: seçili sıralama ölçütü oyuncu adının hemen yanına alındı, diğer kolonlar mobilde gizlenir; toplam PoE, PoE/100 ile aynı ölçüte (2·SE) bağlı soluklaşır; not paragrafı ile sıralama düğmeleri arasına boşluk eklendi; sıralama düğmeleri mobilde kesilmek yerine alt satıra sarar.

### Eklendi
- **Lab → Shot Quality** (`/basketball/lab/shot-quality`): sezon liderleri (PoE/100, toplam PoE, en kolay/en zor şut diyeti, en az şut filtresi) ve oyuncu görünümü (xPts/şut, lige göre şut zorluğu, PoE yüzdelik dilimi, şut türü kırılımı). PoE/100 her zaman `± SE` ile gösterilir; fark 2·SE içindeyse soluk ("hata payının içinde") çizilir, kesinmiş gibi sunulmaz. TR/EN.
- **Shot Map → "vs expected points" renk seçeneği**: kutular `xpts_diff` (şut başına beklenen sayıya göre fark) ile renklenir; 8 şutun altındaki kutular soluk çizilir (1 şutta ±1.9 normal), üzerine gelince "az şut — güvenilir değil" notu çıkar. Seçici yalnız `xpts_diff` alanı olan yanıtlarda görünür. TR/EN.
- **Lab → RAPM** (`/basketball/lab/rapm`): sezon liderleri (takım, arketip, en az pozisyon, RAPM / hücum / savunma sıralaması) ve oyuncu görünümü (tüm sezonları). Model uyumu (CV R²) notla gösterilir; veri yokken (503 `history.no_data`) mevcut "veri hazır değil" durumu çıkar. Sezon listesi `/api/history/seasons` → `rapm`. TR/EN. **Canlı veriyle henüz doğrulanmadı** (yalnız mock).
- **Oyuncu kartında kanıt rozeti**: skor yanıtındaki `evidence` (low/med/high) radar sekmesinde küçük, sakin bir rozet olarak gösterilir; `low` için "Sınırlı dakika" açıklaması çıkar. Alan API yanıtında yoksa (şu an `/players/{name}/scores` döndürmüyor) ya da bilinmeyen değerse rozet hiç görünmez. TR/EN.

## v2.13.0 — 2026-12-21 (main'e çıktı)

### Değişti
- **Sezon seçicileri yalnız türetilmiş sezonları listeler**: History/Lab sayfaları `/api/history/seasons`'ı kullanır (F2 sayfaları→f2, Lab F3→f3, Archetype Fit→f3_archetypes, F4→f4, asist arketip görünümü→f4_archetypes, F1 tabanlı→f1). Liste boşsa ya da uç yoksa tüm NBA sezonlarına düşer.
- `history.invalid_team_season` hata çevirisi eklendi (TR/EN); json'a düşene kadar parite testinde bekleyen kod olarak tanımlı.

### Eklendi
- **History F5**: Holidays (Noel, Şükran Günü, MLK, Yılbaşı, sezon açılışı maçları, sezon süzgeci + franchise rekorları) ve Time Machine (iki takım-sezonu: gerçek kadro, Elo, tek maç ve seri olasılığı; her zaman "eğlence tahmini" uyarısı, dönemler arası eşleşmede cross_era notu).
- **Lab F5**: Free Throws (oyuncu: genel/clutch/clutch dışı, atış sırasına göre isabet ve lige göre fark; liderler: clutch süzgeci, lig özeti).
- Hata sözlüğüne `history.player_required`, `history.player_not_found`, `history.move_not_found` TR/EN eklendi (api/error_codes.json ile eşleşir).
- **History F4 sekmeleri**: Rivalries (en iyi rekabetler + herhangi iki takım için kafa kafaya, playoff serileri, son maçlar), Milestones (bir sonraki kariyer rakamına kaç maç kaldığı + tüm zamanların liderleri) ve Revenge (eski takımına karşı maçlar, gün/sezon, yalnız ilk karşılaşma süzgeci).
- **Lab F4 sayfaları**: Assist Network (oyuncu kenarları + arketip ısı matrisi), Signature Moves (oyuncuya ve hamleye göre, lige göre isabet), Shot Map (altıgen şut haritası, boyut = sıklık, renk = lige göre isabet farkı, dokunma/hover okuma) ve Nemesis (oyuncunun en çok zorlandığı / en çok bulduğu rakipler; takıma göre en çok yakanlar). TR/EN, `TRANSLATED_ROUTES`'ta. Testler: `tests/history.test.mjs`.
- **History F2 sekmeleri**: Worth Watching (sonucu açıklamayan 1–10 puan + etiketler, gün/sezon süzgeci, model açıklaması), Craziest, Heartbreak (spoiler uyarılı), Biggest Shots, Closers (oyuncu + arketip toplamı, arketip süzgeci) ve Champions Elo (`/api/history/*`). Sezon seçici; veri türetilmediyse boş durum, sezon yoksa "bu sezon için veri yok".
- **Lab (PBP F3)**: Analyze altında yeni bölüm, `/basketball/lab/{lineups,duos-trios,on-off,closing-lineups,archetype-fit}`. Beşli (clutch ve dakika/net sıralı), ikili/üçlü, on-off (arketip süzgeci), kapanış beşlileri ve ölçülmüş arketip uyumu (elle yazılmış matrisle sıra korelasyonu, ayrı gösterilir). Her tabloda doğrulanmış maç kapsamı notu.
- TR/EN (`history.*.js`, `lab.*.js`), `TRANSLATED_ROUTES`, 6/4px köşe dili. Çok sekmeli başlıklarda sekme şeridi kaydırılır ve etkin sekme görünür kalır. Testler: `tests/history.test.mjs`.

## v2.11.0 — 2026-12-20 (main'e çıktı)

### Düzeltildi
- **Bakım sayfası yalnız gerçek bakımda açılır**: önceden `/api` altındaki her 503 (yalnız `/api/history/*` hariç) site geneli "Birazdan döneceğiz" sayfasını açıyordu. Artık gövdesinde `code` olmayan (ya da `code:"maintenance"`) 503 bakım sayılır; kodlu 503'ler (`history.no_data`, `assistant.unavailable`, `capspace.board_building`…) sayfanın kendi hata/boş durumuna düşer. JSON olmayan (proxy/ara katman) 503 bakım sayılmaya devam eder. Karar mantığı `lib/maintenance.js`, "Check again" yoklaması da aynı kuralı kullanır; `/api/history/` istisnası kaldırıldı. Testler: `tests/maintenance.test.mjs`.

## v2.9.2 — 2026-12-19 (main'e çıktı)

### Eklendi
- **History bölümü (PBP F1)**: Analyze altında "History" girişi ve dört sayfa (`/basketball/history/{elo,scorigami,margins,one-of-one}`): Elo (güncel sıralama, franchise zaman çizgisi grafiği, tüm zamanların en yüksek sezonları), Scorigami (kazanan×kaybeden skor ızgarası, yalnız bir kez görülenler vurgulu, skor sorgulama), Margins (fark histogramı, en büyük/en yakın maçlar, sezon filtresi), One of One (oyuncu/asgari sayı filtreli liste). `/api/history/*` istemcisi `lib/history.js`; veri türetilmediyse `history.no_data` 503'ü boş durum ekranı gösterir. TR/EN (`history.*.js`), `TRANSLATED_ROUTES`'ta, 6/4px köşe kuralına uyar. Testler: `tests/history.test.mjs`.

### Düzeltildi
- **Bakım sayfası yanlış tetiklenmesi**: `/api/history/*` 503 yanıtı (veri henüz hazır değil) artık site geneli "Birazdan döneceğiz" bakım sayfasını açmıyor.

### Değişti
- **Sunucu hata mesajları Türkçe (i18n Faz 6 ön yüz)**: backend'in `{detail, code, params}` hata gövdesi tek noktada çevriliyor (`i18n/apiError.js` `errorText`): `code` varsa `err.<code>` (params ile), sözlükte yoksa / code yoksa / genel kodsa (`fantasy|arcade|capspace.invalid_request`, `rosters.profile_save_failed`: dinamik sunucu metni) `detail`'e düşer; `validation.invalid_input` için genel metin. `errors.en.js` + `errors.tr.js` `api/error_codes.json`'daki 174 kodun 170'ini kapsar. Giriş/kayıt/ayarlar/hesap silme/Google, Lineup/Online/With a Friend ve `lib/{arcade,predictions,fantasyAssistant}`, `fantasyApi`, Guess istemcileri bu yoldan geçer. Eski `{detail:{code,message}}` gövdeleri (fantasy asistanı, franchise), Card Duel/Franchise/RankIt/admin hataları aynen eski davranışta. Parity + ayrıştırıcı testleri: `tests/api-error.test.mjs`.

## v2.9.1 — 2026-12-19 (main'e çıktı)

### Değişti
- **Yasal sayfalar Türkçe**: Gizlilik Politikası, Kullanım Koşulları, Topluluk Kuralları, Ortaklık Bildirimi ve İletişim ve Sorumluluk Reddi (+ ortak kabuk) iki dilde; başlıklar/menü/iletişim formu sözlükten (`legal.*`), uzun gövdeler `pages/legal/legalTr.jsx`'te (İngilizce metin değişmedi, tarih alanları aynı). TR sayfa başında "Bu çeviri bilgilendirme amaçlıdır; çelişki halinde İngilizce metin geçerlidir." notu. Beş rota `TRANSLATED_ROUTES`'ta; hesap silme sayfası zaten çevrilmişti. Çeviri hukuki inceleme görmedi.

## v2.7.26 — 2026-12-19 (main'e çıktı)

### Değişti
- **Sert köşe dili geri getirildi (site geneli)**: kart/panel/sheet `var(--radius-frame)` 6px, kontroller (buton, input, chip, segment, rozet kutusu) `var(--radius)` 4px, yuvarlak öğeler (avatar, nokta, pill, halka) 50%/999px; 38 dosyada sabit px ve Tailwind `rounded-lg/xl/2xl/3xl` token'a çevrildi. İstisna: oyuncu ticaret kartı (`.pcard*`) ve RankIt. `DESIGN.md` 6/4px kararına güncellendi; `tests/radius-guard.test.mjs` istisna dışında 6px üstü radius'u kırmızı yakar. Arama kutusu (`.aura-search`, 32→200px genişler) 999px pill olarak bırakıldı (50% elips yapıyordu).

## v2.7.25 — 2026-12-19 (main'e çıktı)

### Düzeltildi
- **Düzeltme — Cap Space rating satırı + günlük oyun taşma sertleştirmesi**: kart altındaki OFF/DEF/CHM satırı 3 eşit hücreli ızgara (büyük sayı üstte, etiket altta; komşu kartla birleşme/taşma yok; 360–1440 px, EN/TR doğrulandı). Deal or Dunk kutu değeri, Higher/Lower değeri ve HL Race satır adı dar ekranda kırılıp taşmıyor. Chemistry/Daily Player/lobi ekranları sahte API ile açılamadığı için yalnız CSS incelemesi yapıldı.

## v2.7.24 — 2026-12-16 (main'e çıktı)

## v2.7.23 — 2026-12-16 (main'e çıktı)

## v2.7.22 — 2026-12-16 (main'e çıktı)

## v2.7.21 — 2026-12-15 (main'e çıktı)

## v2.7.20 — 2026-12-15 (main'e çıktı)

## v2.7.19 — 2026-12-14 (main'e çıktı)

### Eklendi
- **Düzeltme — dönem kartları (TR, mobil)**: ≤700px'te dönem kartları tek sütun (1100px kuralı eziyordu), başlığa yıl etiketi için sağ boşluk; Small Ball açıklaması "Önce saha genişliği".
- **Türkçe arayüz — Faz 6 (cila)**: Blog liste/yazı kromu (`/blog` kapsamda; yazı gövdeleri İngilizce kalır), Dialog kapat aria etiketi, Higher/Lower paylaşım metinleri (`lib/arcade.js` geriye dönük uyumlu parametreler), SEO `og:locale` (tr_TR/en_US). `hreflang` eklenmedi: dil tek URL'de istemci durumu. 390/1440 px'te Türkçe taşma taraması temiz. Backend hata kodları kapsam dışı (basketball dalı).
- **Türkçe arayüz — Faz 5c/3b (Lineup Builder tamamlandı + With a Friend)**: `SeasonSimPanel`, `DraftAnalysis`, `PlayoffBracketView`, `ChampionModal` iki dilde (`gm.ssp.`/`gm.da.`/`gm.br.`/`gm.ch2.`); sezon/playoff motorunun ürettiği görünür metinler (ödüller, etiket notları, tur adları, uyarılar, aylar) hesap koduna dokunmadan render anında `game/engineText.js` ile sözlüğe eşleniyor. `/basketball/game/single` ve `/basketball/game/friend` kapsama alındı — oyunların tamamı Türkçe.
- **Türkçe arayüz — Faz 5c/3a (Lineup Builder tek oyuncu: sonuç + draft bileşenleri)**: `LineupGame` (hub, sonuç, paylaşım kartı canvas'ı dahil, tweet metni), `BasketballDraft`/`DraftScreen`/`PoolPanel`/`BoardPanel`, `PillarBars`, `ResultStage`, `SeasonResult`, `CoachPicker`, `LeaderboardPanel/Card` iki dilde (`gm.sg.`/`gm.bd.`/`gm.res.`/`gm.sr.`…). Sezon motoru metinleri, `SeasonSimPanel`, `DraftAnalysis` ve bracket 5c/3b'de; `/basketball/game/single` rotası o zamana kadar İngilizce.
- **Dil düğmesi görünür**: Üst çubukta mobilde her sayfada tek kompakt düğme (🌐 + öteki dilin kodu, tek dokunuşla geçiş); masaüstünde EN · TR segmentine küre simgesi, daha yüksek kontrast ve seçili dil vurgusu eklendi. İlk ziyarette dil seçimi değişmez.
- **Türkçe arayüz — Faz 5c/2b (Same Screen + Versus bileşenleri)**: Same Screen sayfası ve ortak iki oyunculu bileşenler (`VersusUi`, `VersusBasketball`, `SetupHub`, `EraStep`, `BoardPreview`, çark örtüsü, `PlayerDetailModal`, oyuncu etiketleri) iki dilde (`gm.vs.`/`gm.era.`/`gm.tag.`/`gm.ss.`/`gm.bp.`); `/basketball/game/same-screen` kapsama alındı. With a Friend sayfası da çevrildi (`gm.wf.`) ama bonus paneli (`SeasonSimPanel`) 5c/3'te çevrilene kadar rotası İngilizce kalır.
- **Türkçe arayüz — Faz 5c/2a (Online Opponent + oda bileşenleri)**: Online Opponent (The Board, Live, eşleşme) ve ortak oda bileşenleri (`RoomUi`: oda kur/katıl, kod paylaşımı, giriş kapısı, koltuklar) iki dilde (`gm.on.`/`gm.room.`). With a Friend ve Same Screen ekranları sıradaki parçada; rotaları kapsama alınana kadar İngilizce.
- **Türkçe arayüz — Faz 5c/1 (oyun modu seçimi)**: `/basketball/game` (dört mod kartı), mod kuralları penceresi (`ModeAboutModal`, 4 mod × akış/farklar/puanlama) ve `RulesSheet` iki dilde (`gm.sel.`/`gm.about.`/`gm.rs.`). Mod adları (Spin & Build, Same Screen, With a Friend, Online Opponent) ürün adı olarak aynı kalır. Kadro Kurucu oyun ekranları sıradaki parçalarda.
- **Türkçe arayüz — Faz 5b/1 (Tahminler)**: Predictions (MVP/All-Star/All-NBA/Ödüller), liste kurucu, paylaşılan liste ve Topluluk tahminleri iki dilde (`gm.pr.` anahtarları); rotalar `TRANSLATED_ROUTES`'ta. Ödül başlıkları ve sunucu "why" satırları İngilizce kalır (Faz 6). Guess (sezon tahminleri: Üst/Alt, konferans sıralaması, şampiyon, oda paylaşımı, özet metni) de iki dilde; `/basketball/game/predictions/guess` kapsamda.
- **Türkçe arayüz — Faz 5a (günlük oyunlar)**: Higher/Lower (+Race), Uyum Bulmacası (+Draft), Günün Oyuncusu (+Düello), Deal or Dunk (+Showdown), Cap Space, oda lobisi, skor tabloları ve günlük oyun şeridi iki dilde (`i18n/games.{en,tr}.js`, `gm.` öneki). Bu sayfalar `TRANSLATED_ROUTES`'ta ve parite testinin sabit-metin korumasında; `/basketball/game` (Kadro Kurucu seçimi) 5c'ye kadar İngilizce. Sunucudan gelen soru/ipucu metinleri ve paylaşım metinleri (`lib/arcade.js`) Faz 6'ya kadar İngilizce. Kaynak-metin regex testleri görünen metni artık `games.en.js` sözlüğünde arar.
- **Türkçe arayüz — Faz 4 (Fantasy, TAMAM)**: tüm `pages/fantasy/*` sayfaları EN/TR — Rankings, ADP, Oyuncu, Draft planı, Mock (tek kişilik + arkadaşlarla), Simülatör, Takas, Bu hafta, Fikstür, Kayıtlı, Yöntem (tam metin), Draft asistanı ve 4a'daki ortak parçalar (`i18n/fantasy.{en,tr}.js`, `fz.` öneki). `/basketball/fantasy/*` artık `TRANSLATED_ROUTES`'ta; tüm Fantasy dosyaları parite testinin sabit-metin korumasında; `ordinal` TR'de `3.` biçiminde. Sunucudan gelen metinler (takas gerekçesi, kadro notları, doğrulama uyarıları, `detail` hataları) Faz 6'daki backend hata/metin kodlarına kadar İngilizce kalır; plan etiketleri anahtara göre çevrilir. Arketip adları İngilizce.

## v2.7.18 — 2026-12-14 (main'e çıktı)

### Kaldırıldı
- Hiçbir yerde kullanılmayan `RadarProfile`, `RoleBreakdown` ve `PlayerNameInput` bileşenleri silindi (grep: src ve tests içinde import yok).

## v2.7.17 — 2026-12-14 (main'e çıktı)

### Eklendi
- **Türkçe arayüz — Faz 3b (araçlar ve öğrenme sayfaları)**: Explore (harita), Compare, Affinity, Lineups (Sezon rol etkisi dahil), Glossary
  (12 çekirdek arketip, modlar ve 6 NBA dönemi), About, Methodology ve Leaderboard iki dilde. Sözlük `i18n/pages3b.*`.
  Explore/Fundamentals sekme başlıkları dile göre. About'taki sürüm geçmişi bilerek İngilizce.

## v2.7.15 — 2026-12-14 (main'e çıktı)

### Eklendi
- **Türkçe arayüz — Faz 3a (oyuncu listeleri ve profil)**: Players, PlayerProfile, PlayerCard, G League / NCAA / EuroLeague listeleri
  iki dilde; ortak `Listing` ve `States` bileşenleri artık dile göre (kendi kökünde `lang` taşır, çevrilmemiş sayfalarda da doğru görünür).
  Sözlükler `i18n/players.*` ve `i18n/archetype.*` (12 arketip kısa tanımı TR; EN tarafı `ARCHETYPE_BLURB` ile aynı olmak zorunda, test denetler).
- Prospect kademeleri, genel kademeler ve oyuncu çıktı etiketleri (Superstar, Rotation…) Türkçe görünür; API değerleri değişmedi.

### Değişti
- Sayılar ve yüzdeler dile göre biçimlenir ("ilk %5" / "top 5%"); `toLocaleString("en-US")` kaldırıldı.

## v2.7.13 — 2026-12-14 (main'e çıktı)

### Eklendi
- **Türkçe arayüz — Faz 2 (giriş yolu)**: Home, giriş, kayıt, şifre unuttum/sıfırla, e-posta onayı, Ayarlar (4 sekme), Profil ve
  Hesap silme sayfaları ile Google girişi iki dilde. Tarihler dile göre. Sözlükler `i18n/home.*`, `i18n/account.*`.
- Noktalı "İ" sorununa çözüm: çevrilmemiş sayfalarda içerik alanı `lang="en"` alır (`i18n/coverage.js`), çevrilmiş sayfada bilerek
  İngilizce kalan terimler `<En>` ile sarılır. `i18n/rich.jsx` çevrilmiş cümleye bağlantı gömer.
- Parity testine çevrilen dosyalarda sabit İngilizce metin bekçisi ve `contentLang` testi eklendi (477 test).

### Değişti
- `home-sections` ve `moderation-ui` testleri metni kaynak koddan değil İngilizce sözlükten okuyor (metin sözlüğe taşındı).

## v2.7.12 — 2026-12-14 (main'e çıktı)

### Eklendi
- **Türkçe arayüz — Faz 1 (altyapı + kabuk)** (`docs/plans/i18n.md`): kalıcı EN · TR düğmesi (üst çubuk ve mobil menü),
  varsayılan dil kayıtlı seçim > tarayıcı dili (`tr*`) > EN, `<html lang>` dile göre güncelleniyor. Menü, breadcrumb, üst
  çubuk, hesap menüsü, alt bilgi, 404, 500, bakım sayfası ve şartlar bandı Türkçe. `t(key, vars)`, çoğul (`tp`), sayı/yüzde/tarih
  biçimleyicileri (`fmtNumber/fmtPct/fmtDate`). Sözlükler alana göre bölündü (`i18n/shell.{en,tr}.js`, `core.js`, `index.js`).
- `tests/i18n-parity.test.mjs` (12 test): EN/TR anahtar eşliği, boş değer ve yer tutucu denetimi, menü etiketlerinin kapsamı.

### Değişti
- `LanguageContext`: bilinmeyen dil kodu artık EN'e düşüyor (eskiden TR'ye düşüyordu); eksik anahtar geliştirmede bir kez uyarıyor.
- Sayfa içeriği henüz çevrilmedi (Faz 2–5): Türkçe seçiliyken İngilizce kalan metinde CSS büyük harf "İ" noktalı çıkabilir, sayfa çevrilince düzelir.

### Düzeltildi
- Mobil menüde kullanıcı kartına dokunmak `navigate is not defined` hatası veriyordu.

## v2.7.3 — 2026-12-13 (main'e çıktı)

### Değişti
- **Ana giriş sayfası kaydırmasız** (Gökdeniz isteği): üç karttaki çizgi sanatı kaldırıldı, kartın tamamı tıklanır (düğme de
  duruyor). Kısa ekranda (≤900px yükseklik, masaüstü) özellik açıklamaları ve çipler, telefonda giriş paragrafı ve özellik
  listesi gizlenir. Ölçüldü: 1440×900, 1280×720 ve 390×844'te `scrollHeight == clientHeight`; karta tıklama doğru sayfaya gider.

## v2.1.0 — 2026-12-06 (main'e çıktı)

### Eklendi
- Yeni ana ekran: üç giriş kartı — **Basketball Analysis**, **Games**, **RankIt**
  (`pages/Home.jsx`, eski `SportSelect.jsx` yerine). Games eskiden futbolun durduğu
  ikinci kartta; RankIt alttaki şeritten üçüncü karta çıktı. Kartlar subgrid ile hizalı.
- Kenar çubuğu / mobil menü artık spor değil bölüm anahtarı: **Analysis / Games**.
  Analysis: Scout (NBA, G League, NCAA, EuroLeague), Analyze (Explore, Lineups), Learn.
  Games: Play (Lineup Builder, Guess, Leaderboard), Fantasy (Fantasy Basketball).
- Breadcrumb başı bölüm adı ("Basketball Analysis" / "Games").
- `tests/home-sections.test.mjs`: bölümler, ana ekran ve futbol yönlendirmesi testi.
- `DESIGN.md` tek spor / tek aksana göre güncellendi (futbol teal'i, futbol CTA'sı çıkarıldı).
- `frontend` branch'i `main`'den (2a00b92, v2.3.0 sonrası) açıldı.
- Bu CHANGELOG.md dosyası eklendi.

### Düzeltildi
- Güvenlik: `dompurify` 3.4.17 → 3.5.1 (GHSA-qm7q-q8h9-jg8q, GHSA-hrxw-jjj6-2g2j — SAFE_FOR_TEMPLATES
  atlatması; blog yazısı HTML'ini temizleyen paket). CI "Dependency advisories" `main`'de de kırmızıydı.

### Kaldırıldı
- Futbol sitenin her yerinden kaldırıldı: `pages/football/`, `game/football/`,
  `FootballDraft`, `VersusFootball`, `ShapeStep`, `FootballPlayerCard`, futbol sözlüğü,
  futbol API çağrıları, futbol ikonları/teması, admin "Photos" (futbol foto yerleşimi) sayfası.
- Leaderboard'dan Football sekmesi, Profile'dan "Football squads" sekmesi.
- Kullanılmayan futbol CSS'i (`game/game.css`), futbol frontend testleri.
- RankIt'e dokunulmadı (futbol maçlarını puanlamaya devam ediyor).

### Değişti
- Eski `/football/*` linkleri ana ekrana (`/`) yönleniyor.
- Not: backend'deki futbol uçları `basketball` branch'inde ayrıca kaldırılıyor;
  iki branch `main`'e birlikte çıkmalı.
