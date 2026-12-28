# CHANGELOG — `basketball` branch (changelogs/basketball.md)

Kapsam: Basketbol veri hattı, skor motoru, arketipler ve API (src/, config/, api/)

Bu dosya `basketball` branch'indeki güncelleme notlarını tutar (v2.1.0'da kökteki
CHANGELOG.md'den buraya taşındı; kökteki dosya artık `main`'in birleşik sürüm notları). Her commit, aynı notları
commit mesajında da taşır. `main`'e sürüm PR'ı açılırken "Yayınlanmamış" bölümü
yeni bir sürüm başlığına (tarih + sürüm) taşınır.

Format: her giriş **Eklendi / Değişti / Düzeltildi / Kaldırıldı** başlıkları altında.

## [Yayınlanmamış]

## v2.18.0 — 2026-12-28 (main'e çıktı)

### Eklendi
- **Farklı e-postalı Google hesabı bağlama:** `/api/account/google/link` artık e-postası farklı Google hesabını da bağlar (`users.google_sub` benzersiz + `google_email`; idempotent geçiş). Şifreli hesapta farklı e-postalı bağlama için mevcut şifre gerekir (giriş sayacıyla ortak hız sınırı), hesabın e-postası ve `email_verified` değişmez, hesabın e-postasına bildirim gider. Bu Google hesabı başka bir hesaba aitse 409 `auth.google_in_use` (hesaplar birleştirilmez). `/api/auth/google` önce `sub` ile, bulunamazsa e-postayla eşleşir (ilk e-posta eşleşmesinde `sub` yazılır); kayıtlı `sub`'ı olan hesapta aynı e-postayla farklı Google gelirse 403 `auth.google_account_mismatch`. Ban ve `google_blocked` her iki yolda aynı; unlink `sub`/adresi temizler. `/api/account` yanıtına `google_email`, veri dışa aktarımın profiline `google_linked`/`google_email` eklendi.
- **Companion app yenileme: kısa tekrar penceresi:** yenileme yanıtı ağda kaybolursa istemci eski anahtarla yeniden deneyebilir. Harcanmış anahtar, kullanımından sonraki 60 sn içinde ve zincirde ondan sonraki anahtar hiç kullanılmamışken gelirse aile iptal EDİLMEZ; o kullanılmamış anahtar iptal edilip yenisi verilir. Pencere dışı ya da sonraki anahtar kullanılmışsa aile iptal (401) davranışı aynı; aile süre sınırı uzamaz; karar tek yazma kilidinde (eşzamanlı iki istek güvenli).

## v2.17.1 — 2026-12-28 (main'e çıktı)

### Eklendi
- **Companion app oturum yenileme (yalnız companion uygulamalar; web ve mevcut uygulama oturumu DEĞİŞMEDİ):** mevcut mobil akış yenileme sunmuyordu (7 günlük anahtar), bu yüzden yalnız companion uygulamalar için `POST /api/companion/{app}/auth/refresh` ve `/auth/logout` eklendi. Takas (`mobile-exchange`) companion uygulamada ayrıca `refresh_token` + `expires_in` + `refresh_expires_in` döner; yenileme anahtarı kullanılınca döner (60 gün kayar, ilk girişten en çok 180 gün), DB'de yalnız SHA-256 özeti tutulur, şifre değişince (token_version)/çıkışta/hesap silinince geçersizdir; eski anahtar ikinci kez kullanılırsa tüm aile iptal olur (401).
- **Companion belge sayacı kalıcı:** `rev` ve `seq` artık hesap+uygulama başına hiç geri gitmeyen sayaçtan (`companion_counters`) verilir; 90 günlük silme izi temizlense de baştan başlamaz (mevcut satırlardan başlatan, idempotent geçiş her açılışta). Temizlik `purged_through` kaydeder; bunun altında kalan `since` ile gelen istemciye 410 `companion.resync_required` (params.floor) döner, istemci `since=0` ile tam listeyi alır (sayfalarda `floor` taşınır).

## v2.17.0 — 2026-12-27 (main'e çıktı)

### Eklendi
- **Ortak hesap: eşlik (companion) uygulamalar için giriş devri + belge eşitleme:** `/api/auth/mobile-code` ve `mobile-exchange` isteğe bağlı `app` alanı alır (izinli uygulamalar env `COMPANION_APPS`=`kimlik=scheme,...`; boşsa yalnız mevcut uygulama; bilinmeyen app 400; scheme asla istemciden alınmaz). Kod üretildiği uygulamaya bağlıdır (`mobile_auth_codes.app`, güvenli migration) ve takasta eşleşmelidir; mevcut uygulama dışındakilerde PKCE challenge ZORUNLU. Mevcut uygulamanın akışı ve deep link'i birebir aynı. `/api/companion/{app}/docs` (oturum zorunlu, yalnız kendi verisi): liste (`since` seq imleciyle artımlı), oku, PUT (`base_rev` iyimser kilit; çakışmada 409 + sunucudaki rev, sessiz ezme yok), DELETE (mezar taşı, 90 gün). Sınırlar: belge 512 KB, hesap+uygulama başına 500 belge / 25 MB, kullanıcı başına hız sınırı. Hesap silinince belgeler CASCADE ile gider, veri dışa aktarımına girer. CORS değişmedi (mevcut MOBILE_ORIGINS).

### Düzeltildi
- **Belge eşitleme:** aynı anda gelen iki istekten biri diğerinin değişikliğini ezemez (yazma ve silme tek kilit altında).

## v2.16.1 — 2026-12-27 (main'e çıktı)

### Düzeltildi
- **Sıfat sezonu:** `/api/players` `season` parametresini yok saydığı için güncel sezon oyuncusuna eski sezonun sıfatı yazılabiliyordu; gerçek lineup ucu güncel sezon yerine kendi sezonunun sıfatını alıyor.

## v2.16.0 — 2026-12-27 (main'e çıktı)

### Eklendi
- **Sıfatlı etiketler CANLI (ek alanlar `trait_adj` / `trait_adj2` / `trait_est`; Gökdeniz onayı 2026-12-27):** NBA arketip dönen yanıtlara (/api/players, /players/{ad}/scores, /similar, /historical/{sezon}(+player scores), /player/career, /teams/{t}/players, /game/players, /explore/pca, lineup/affinity GET uçları) kart sıfatı, 2. sıfat ve tahmin bayrağı eklenir; primary_arch, skorlar, eşikler, overall, uyum, filtreler, active_modifiers DEĞİŞMEZ. Kural: v2 + `plus` yasakları (Anchor×Playmaking dahil), Ecosystem A, All-Around yok, Gravity aktifse birinci (tahminiyse `trait_est`), histerezis (c). Dönem listeleri kodda SABİT: 2013-14+ tam skor; 1996-97…2012-13 Playmaking/Shotmaker/Three-Level/Scoring/Stretch; 1983-95 Scoring/Playmaking/Stretch. Üretim önceden: `src/build_trait_labels.py` → `data/trait_labels.parquet` (1983-95 + 2013-26, repoda), 1996-2012 sunucuda raw_history'den ayrı süreçte `trait_labels/live_old.parquet`, güncel sezon nba_season yenilemesi sonrası `live_current.parquet` (histerezis girdisi: aynı sezonun önceki çalıştırması, yoksa önceki sezon etiketi → günlük oynamaz). İstek anında ağır hesap yok (mtime anahtarlı önbellek); dosya yoksa sıfatsız, hata yok; havuz dışı oyuncu sıfatsız. `TRAIT_LABELS_ENABLED=0` → hiçbir alan eklenmez (yanıt eski haliyle aynı). `sync-health.trait_labels_live`. G-League/NCAA/EuroLeague'de alan yok.

### Değişti
- **Sıfatlı etiket yanıtları iş parçacığında ve önbellekle:** büyük liste yanıtı olay döngüsünü bekletmez; aynı gövde yeniden ayrıştırılmaz. Yanıtın arketipi sıfatın üretildiği arketipten farklıysa sıfat gösterilmez. Eksik canlı etiket dosyaları açılıştan ~15 dk sonra üretilir.

## v2.15.15 — 2026-12-24 (main'e çıktı)

### Eklendi
- **Sunucu işi: 1996-97…2012-13 gerçek NBA.com tablolarıyla sıfat doğrulaması (YALNIZ ölçüm, canlıya bağlı değil):** `src/raw_history.py` — eski sezonlar için YALNIZ 5 tablo (Base, Advanced, Usage, Misc, Scoring; takip/hustle/synergy/gravity İSTENMEZ; 17×5 = 85 istek), aynı nazik hız/kilit/anahtar (`RAW_HISTORY_BACKFILL`); site reddederse tur DURUR (WAIT_HOURS), dolanma yok. 2013+ manifest/sezon kümesi ve arketip v2 doğrulaması DEĞİŞMEDİ (yeni sezonlar onu tetiklemez). `src/trait_labels_validate.py` — ayrı süreçte (nice 10, tek BLAS iş parçacığı, 30 dk zaman aşımı, atomik yazım): gerçek-tablo metrik kümesiyle kısıtlı skor ↔ 2013-26 TAM skor kesinliği (kabul ≥ .80, en kötü sezon, <.70 sezon işareti), kabul edilen özelliklerle 1996-97…2012-13 etiketleri, dikiş/sıfatsız oran/kararlılık, ~60 tanınan oyuncu (sezon | sıfat | 2. sıfat; bugünkü etiketle isim+takım eşleşmesi: tarihsel PLAYER_ID md5(slug), NBA id değil). `/api/rankit/sync-health` → `raw_history.older` + `raw_history.trait`; `?detail=trait_labels` tam satırlar. Three-Level'ın bölge puanları Scoring tablosundan türetilir (PTS × pay, score_compat ile aynı; ek istek yok). Testler gerçek-şekilli sahte tablolarla uçtan uca.
- **Sıfatlı etiket raporu v3.1: 1983-84…2012-13 (v3'ün düzeltmesi; YALNIZ rapor, canlıya bağlı değil):** `src/sifatli_etiket_v3.py` — eski sezonlarda kısıtlı skor artık ham sütunlardan TÜRETİLEN metriklerle (FGM, FG3M, FTM, TS, PCT_PTS_3PT, takım toplamlı USG/AST_PCT; TOV yok) ve Stretch'in canlı PF/C pozisyon maskesiyle hesaplanır; v3'ün 'yalnız Playmaking' sonucu eksik metrik setindendi (kesinlik: Scoring .25→.97, Stretch .24→.83, Playmaking .84→.91). 2013-26'da tam skorla doğrulama (kesinlik ≥ .80, veri kapsamı kapısı; imza eşiği aynen) → kabul: Scoring, Stretch, Playmaking. Ağırlık payları, canlı tarihsel yolun (sabit 0.70) bugün ekranda boş göründüğü gözlemi, 0.70 etkisi, dikiş, dönem tabloları, öneri. Ek yasaklar yalnız ÖNERİ (onaylı/+öneri iki sürüm; Anchor×Playmaking eklendi). CSV'ye v3 sütunları.
- **Sıfatlı etiket raporu v2 (Gökdeniz'in 4 düzeltmesi; YALNIZ tablo, canlıya bağlı değil):** kart etiketi en çok tek sıfat (2. sıfat ayrı alan), Gravity aktifse hep birinci (tahmini = ayrı bayrak), açık uyumsuzluk listesi (nedenli, `BAN`/`POS_BAN`), All-Around yok; Ecosystem için A (sade) / B (gevşek) yan yana. `docs/reports/sifatli-etiketler.md` v2 bölümü, CSV'de v2 sütunları. v1 aynen duruyor.
- **Sıfatlı etiket prototipi (YALNIZ RAPOR, canlıya bağlı değil):** `src/sifatli_etiket.py` — isim = canlı `primary_arch`, sıfat = canlı aktif özellikler (en çok 2; tekrar çiftleri veri>%60/metrik örtüşmesi ile çıkarılır; 3 seçim kuralı: lig yüzdeliği / arketip-içi fark / +histerezis). Rapor `docs/reports/sifatli-etiketler.md`, CSV `docs/reports/sifatli-etiketler.csv`; 2026-27 herkese açık API'den (kısmi sezon). Tanım/eşik/formül/config değişmedi.

## v2.15.14 — 2026-12-23 (main'e çıktı)

### Eklendi
- **Arketip v2 ORTAK UZAY çalışması (yalnız rapor; canlı tanım/eşik/formül DEĞİŞMEZ; `VALIDATION_VERSION=4`, aynı ayrı süreçte):** gruplar yalnız 2025-26'dan değil, 42 özelliği tam sezonların havuzundan öğrenilir (yüzdelik sezon içinde, sezonlar eşit ağırlık; oyuncu bazlı küme-bootstrap). K=4..7 ölçü tablosu (bootstrap baskın-grup tutarlılığı ≥.69, profil kosinüsü, oyuncu bazlı ayrılmış kümede yeniden kurma hatası, bir sezon dışarıda bırakma); K sonuca bakarak seçilmez, yayımlanan K=5 kalır. Ortak uzayla kappa, grup payları, 1996+/2013+ uyumu (ridge sezon-dışarıda) bugünkü uzayla yan yana; 2025-26'da baskın grubu değişen oyuncular. Sıfat: yeni `combo` kuralı (kendi yüzdeliği + zincirleme histerezis + All-Around yalnız başka aday yoksa). Belirsiz oyuncu (pay farkı <.05): iki adlı melez; kapsam ve "gerçek baskın yazılan iki addan biri" oranı. `?detail=era_players` artık yeni kurallarla (`label`, `share`, `hybrid`) + bugünkü etiket (`label_now`). Süre bütçesi (k_table 360 sn) aşılırsa `truncated` yazar. `make_labels` yeni isteğe bağlı `rank="combo"`, `hybrid_margin` (varsayılan davranış aynı).

## v2.15.13 — 2026-12-23 (main'e çıktı)

### Düzeltildi
- **Arketip v2 doğrulaması web sürecinden ayrıldı:** artık `python -m src.archetype_v2_validate` ayrı süreçte (`subprocess`, zaman aşımı 30 dk, çocuk `nice 10`, tek BLAS iş parçacığı: OMP/OPENBLAS/MKL=1) koşar; web sürecinin GIL/CPU'sunu tutmaz. Sonuç ve status dosyası atomik yazılır (tmp + replace); çocuk hata verir/zaman aşımına uğrarsa önceki sağlam sonuç silinmez, hata `status.error`'a yazılır, 6 saat kuralı ve kilit aynı. `status`'a `seconds` ve `peak_mb` eklendi. Yerel ölçüm (12 sezon, tam boy 582×301 tablo): ~28 sn, en yüksek bellek ~239 MB.

### Eklendi
- **Arketip v2 doğrulamasına ek analizler (yalnız rapor; canlı tanım/eşik/formül DEĞİŞMEZ; `VALIDATION_VERSION=3`):** (1) sıfat SEÇİM kuralı karşılaştırması tüm havuzda (aday kümesi sabit; bugünkü z sırası | kendi yüzdeliği | yaygınlığa göre ağırlıklı | geçen sezonla histerezis): boş kalan oran, sıfat yaygınlığı, ardışık sezon kararlılığı, "All-Around" seçilince kaybedilenler; (2) şansa göre düzeltilmiş (Cohen kappa) ardışık sezon uyumu, 12 noun'un 5 gruba indirgenmiş kıyası; (3) sezon başına bootstrap baskın-grup tutarlılığı (ölçüt ≥0.69); (4) 17 özellikle "yalnız net baskınlıkta etiketle" kapsam/uyum eğrisi + era_pbp varlığı; (5) savunma puanı (sinyal A) sezon sezon sıra + katkı katkı açıklama, son iki sezon farkı, PG↔SG pozisyon maskesinin üst sınırı. `make_labels` yeni isteğe bağlı `rank/freq/prior` (varsayılan davranış aynı). sync-health `raw_history.validation.analysis` kısa özet; tam çıktı `?detail=era_analysis`.

## v2.15.12 — 2026-12-23 (main'e çıktı)

### Eklendi
- **`GET /api/rankit/sync-health?detail=era_players`:** ~60 tanınan oyuncunun sezon sezon arketip v2 etiketi `[{player, season, label, share}]` olarak ayrıca döner (admin token gerekmez; başka veri yok). Parametresiz ve bilinmeyen `detail` değerinde yanıt aynı. Oyuncu hücresi artık `{label, share}` (VALIDATION_VERSION=2: sunucu eski sonucu yeniden hesaplar).
- **Arketip v2 eski sezon doğrulama adımı (yalnız rapor, canlıya bağlı DEĞİL):** `src/archetype_v2_validate.py`. Ham tarihsel tablolar (`raw_history/`) tamamlanan sezonlar için sunucuda hesaplanır, `archetype_v2/_era_validation.json`'a yazılır ve `sync-health` → `raw_history.validation`'dan okunur (ham dosyalar inmediği için özet burada). İçerik: özellik kapsamı (≥%90; eksikler maskelenir), grup payları (ölçüt %10-%40), 17/35 özellikli yerleştirmenin tam yerleştirmeyle baskın-grup uyumu (ölçüt ≥%85), ardışık sezon tutarlılığı (yan yana bugünkü `primary_arch`), ~60 tanınan oyuncunun sezon sezon "SIFAT + İSİM" etiketi (Gravity eski sezonda yok). Ölçülmeyenler raporda yazılı (bootstrap, sıfat sezon kararlılığı). Yalnız tamamlanan sezon kümesi değişince çalışır. Plan: docs/plans/arketip-v2-gecis.md §4.

### Düzeltildi
- **Arketip v2 doğrulaması çekim bitmiş/bekliyorken de çalışır:** doğrulama ayrı fonksiyona alındı (`validate_if_needed`), işçi her uyanışta (çekim yapılmasa da) bakar; ilk bakış 15 dk sonra (çekim gecikmesi 55 dk aynı). Gerekir: tamamlanmış sezon var ve (sonuç yok | sezon kümesi değişti | `VALIDATION_VERSION` değişti). Hata sonrası en erken 6 saat sonra yeniden. sync-health `raw_history.validation` küçüldü (oyuncu tablosu yalnız sayı; tam çıktı `GET /api/admin/raw-history/validation`, admin).

## v2.15.11 — 2026-12-23 (main'e çıktı)

### Eklendi
- **Yedek pozisyon kuralı build_season'a bağlandı (BAYRAK KAPALI: `POSITION_FALLBACK_ENABLED=1`) + B-Ref 403 beklemesi:** bayrak açılınca B-Ref pozisyonu olmayan oyuncuya geçen sezonlardaki gerçek B-Ref pozisyonu yazılır (yalnız PLAYER_ID; gerçek pozisyon ezilmez; yeni gelenler nba_api çıkarımında kalır). `position_source.previous_bref` ayrı sayılır, `merged_bref` dosyasında `bref_pos_source`/`bref_pos_from` ile işaretlenir. sync-health `nba_season.build.position_fallback_report.top_changed`: 'ya olsaydı' ilk 40'tan yalnız pozisyonu/arketipi değişenler. B-Ref 403 verirse volume'a `bref_block.json` yazılır ve 7 gün B-Ref'e istek atılmaz (`bref_block` sync-health'te; aşama `blocked_wait`). Savunma puanı: `previous_bref` pozisyonu B-Ref sayılır.
- **Savunma puanı yalnız A (bayrak hâlâ KAPALI):** `defense_score` artık yalnız arketip skorlarından öğrenilmiş sinyal (A, `data/defense_score_v2.json`, katsayılar aynı); DBPM/B-Ref şartı ve `DEFENSE_SCORE_ALLOW_PROXY` kalktı. Proxy/B-Ref'siz sezonda puan verilir (`defense_note=early_season`, güven en çok `med`). `defense_score_pos` yalnız pozisyonu B-Ref'ten gelen oyuncuda, değilse `null` + yeni alan `defense_pos_note`. AB karşılaştırma olarak yalnız rapor modülünde.
- **Geçmiş sezon ham tablo toplama işi (BAYRAK KAPALI, canlıyı etkilemez):** `src/raw_history.py` + `api/raw_history_sync.py`. `RAW_HISTORY_BACKFILL=1` verilmedikçe işçi başlamaz, admin ucu (`POST /api/admin/trigger-raw-history`) çalışmaz, klasör oluşmaz. Açılınca 2024-25…2013-14 için sezon başına 16 tablo (Base/Advanced/Usage/Misc/Scoring, Hustle, 6 takip, Bios, PlayerIndex, 2 Synergy = 192 istek) `season_data/raw_history/{sezon}/` altına yazılır; nba_season ile aynı kilit, tur başına en çok 40 istek, kaldığı yerden devam, ilk hatada durur ve 6-48 saat bekler (force da atlamaz), boş/eksik kolonlu yanıt manifest'e kaydedilir, ilerleme `sync-health.raw_history`. Canlı sezon yükleyicileri bu dosyaları görmez (testle kilitli).
- **Savunma puanı 2. tur (yalnız rapor, canlı DEĞİŞMEZ):** `docs/reports/savunma-puani.md` içine 'A ana aday' bölümü: A'ya DBPM karıştırmanın katkısı yok (AB−A −0.012), A BPM bileşenleri olmadan aynı (sıralama korelasyonu 0.989), DEF_RATING ekleyince sezon dışı r² +0.057 (takıma bağlı olduğu için eklenmedi), B-Ref'siz kurulu tabloda A düşmüyor (pozisyon-içi sıra güvenilmez), ilk 30 / pozisyon başına ilk 5 / altı oyuncunun sırası. `src/defense_score_report.py` yeni işlevler.
- **Arketip v2 dönem raporu (yalnız rapor, canlı DEĞİŞMEZ):** `src/archetype_v2_era.py` + `docs/reports/arketip-v2-donemler.{md,json}`: yayımlanan K=5 uzayı 1983+/1996+/2013+/2015+ özellik kümeleriyle yerleştirilince baskın grup doğruluğu (%83/%85/%92/%93), grup başına doğruluk, 13 sıfatın hangi dönemde hesaplanabildiği, dönem kayması kontrolleri ve ham tablo üretim planı (çekim başlatılmadı). pbp'den ek özellik kümesi + gravity_history zincirine `era_pbp` raporlama adımı (depo yoksa atlar, klasör oluşturmaz; sonuç sync-health `steps.era_pbp` ve `archetype_v2/_era_pbp.json`).
- **Savunma puanı (hazırlık, KAPALI):** ayrı 0-100 puan (`src/defense_score.py`, katsayılar `data/defense_score_v1.json`, üretim `python -m src.defense_score --train`): arketip savunma sinyali + DBPM karışımı, yalnız yeterli dakikası olan oyuncular arasında sezon içi persantil; `defense_score` (tümüne göre), `defense_score_pos` (pozisyon içi), `defense_confidence`, `defense_note` (low_minutes / proxy_dbpm / no_dbpm). Alanlar `DEFENSE_SCORE_ENABLED=1` bayrağıyla açılır; kapalıyken yanıtlarda hiç yok. Gerçek B-Ref DBPM yoksa (proxy) puan üretilmez. overall, overall_pct, tier, primary_arch ve sıralamalar değişmez (testle kilitli). Rapor: `docs/reports/savunma-puani.{md,json}`.

### Değişti
- **Üç özellik AÇILDI (Gökdeniz onayı 2026-12-23):** yedek pozisyon kuralı, savunma puanı ve geçmiş sezon ham tablo çekimi artık varsayılan açık. Kapatma: `POSITION_FALLBACK_ENABLED=0`, `DEFENSE_SCORE_ENABLED=0`, `RAW_HISTORY_BACKFILL=0`. Son tur yedek kuralsız üretildiyse sunucu açılışta sezonu bir kez yeniden üretir.

### Düzeltildi
- **Sezon başında boş kalan hesaplar:** `/api/role-stats` 500 veriyor, kadro önerileri boş geliyordu; sabit 35 (duo/benzer oyuncu: 20) maç eşiği artık sezonun ilerleyişine göre küçülür (`score_compat.scaled_min_gp`). Tamamlanmış sezonda eşik aynı.

## v2.15.10 — 2026-12-22 (main'e çıktı)

### Eklendi
- **B-Ref düşünce görünürlük (Aşama 1, puanları değiştirmez):** `sync-health providers.nba_season.build` artık son turun `bref_error` (maskeli, HTTP durumuyla), `bref_stage` (positions/advanced/merge), `bref_matched`, `standings_error`, `position_source` (bref/nba_api sayısı), `position_counts`, `merged_written` ve bitiş zamanını verir (`api/nba_season_sync.health`, volume'da `_nba_season_last.json`). Ham birleşik tablo `{sezon}__merged.parquet` artık B-Ref düşse bile volume'a yazılır; `predict_current` ve `e1_multi` ham tablo seçerken merged_bref ile merged'den DAHA YENİSİNİ kullanır ve hangi dosyayı kullandığını adım durumunda yazar (`raw_file`, `raw_files`). Yedek pozisyon kuralının (son bilinen B-Ref pozisyonu, PLAYER_ID ile) 'ya olsaydı' raporu her turda `season_data/position_fallback/{sezon}.json`'a ve özet olarak sağlığa yazılır; kural HENÜZ puana BAĞLI DEĞİL (`src/position_fallback.py`).
- **Genel puana savunma denemesi (yalnız rapor, canlıya bağlı değil):** `src/overall_defense_trial.py` — 4 seçenek (arketip savunma sinyali, DBPM, ikisinin karışımı, geçen sezon D-RAPM'i); ağırlık ve ridge yalnız önceki sezon geçişlerinden, sezon-bırak sinyalle, ileri zincirde ölçüldü (RAPM'le RAPM sızıntısı açıkça belirtildi). Öneri A+B w=0,4: savunma yordaması r² 0,036→0,102, toplam RAPM +0,019, hücum yordaması 0,307→0,226. Rapor: docs/reports/overall-savunma-denemesi.{md,json}.

### Düzeltildi
- **RAPM kapsam paydası:** türetilmiş maç tablosu ev/deplasman eşleşmeyen maçı eliyordu, bu yüzden 2024-25'te `used_games` (1313) `schedule_games`'i (1309) aşıyordu. Payda artık ham takım maç kaydındaki ayrık maç sayısı (fark `schedule_source: team_log`, `not_in_games_frame*` ile görünür); izlenip ham kayıtta olmayan maç `used_not_in_team_log*` ile ayrı bildirilir. Hiçbir maç RAPM'e eklenip çıkarılmadı.

## v2.15.9 — 2026-12-22 (main'e çıktı)

### Eklendi
- **2025-26 tahmini Gravity özelliği (onaylı, dar kapsam):** NBA.com Gravity listesinde olmayan ve P(eşik) ≥ 0,80 kuralını geçen oyuncu (şu an 1) Gravity özelliğini alır; `estimated_modifiers: ["Gravity"]` / `gravity_estimated` işaretiyle ayrı görünür, `active_modifiers` ve `modifier=Gravity` filtresi bulur. Tahmin parquet'e yazılmaz (`data/2025-26__gravity_estimates.json`, API okurken kaplar); gerçek NBA değeri varsa kaplanmaz; overall/primary_arch ve diğer oyuncular değişmez (tüm tablo önce/sonra testli). Tarihsel zengin sezon /scores artık `modifier_scores`/`active_modifiers` da döner. Duo +0,011…+0,024, beşli +0,008. 2026-27 bağlı değil. Rapor: docs/reports/gravity-canli-2025-26.md. Kod: src/gravity_estimate.py.

## v2.15.8 — 2026-12-22 (main'e çıktı)

### Eklendi
- **Dakika uyuşmazlığı kabul kuralı (RAPM/F3 maç seçimi):** `src/pbp/minutes_rule.py` — rotasyonu YALNIZ dakika yüzünden `mismatch` olan (notta başka kural yok) ve pbp'si `done` olan maç; sahada hep 5 kişi + takım oranı 0,99–1,01 + sahada-olmayana yazılan olay yok (olaysız maç kabul edilmez) + en büyük fark ≤ 2,5 dk ise RAPM/F3'e girer. Simülasyon (`rotation_study`) ile üretim AYNI `accept_game` fonksiyonunu kullanır. Saklanan doğrulama durumu ve `RULES_VERSION` değişmez; kabul okuma anında uygulanır, sonuç `derived/{sezon}__minutes_rule.json`'da önbelleklenir. Etkilenen sezonların F3'ü yeniden üretilir, RAPM ilk etkilenen sezondan itibaren prior zinciri boyunca yeniden fit edilir (gözlemler önbellekte; yeniden çekim yok). Kapsam: `accepted_by_minutes_rule` sezon başına ayrı, `used_games` yeni sayıyı verir; `/api/history/rapm` fit alanında ve `sync-health pbp.derived` (`minutes_rule`, `rapm_progress.coverage`) görünür. Zincir yarıda kesilirse (son etkilenen sezondan sonra bile) kalan sezonlar sonraki turda tamamlanır.

### Düzeltildi
- **gravity_history sağlık:** `predict_current` ve `e1_multi` adımlarının son çalışma zamanı ve kısa hata metni artık `sync-health gravity_history.steps` altında (dosya yolu/anahtar benzeri dizgi maskelenir); adım atlandıysa nedeni `skipped`.

## v2.15.7 — 2026-12-22 (main'e çıktı)

### Eklendi
- **Rotasyon dakika kuralı çalışması v2 (ölçer, kural ve RULES_VERSION DEĞİŞMEDİ):** `src/pbp/rotation_study.py` — hakem için pozitif kontrol (30/60/120 sn kayma, stint takası) ve rotasyon–pbp Substitution örtüşmesi (bağımsızlık testi), not_in_rotation dökümü, kutu yuvarlaması (tüm sezonlar) ve kutu↔pbp ucu, önerilen kuralın SİMÜLASYONU (5 kişi tam + takım oranı 0,99–1,01 + sahada-değil olay yok + en büyük fark ≤2,5 dk; her sezonda kaç min-mismatch maç kabul edilirdi), kabul edilecek maçlar eklenince RAPM duyarlılığı (2003-04…2006-07). Sunucuda RAPM+audit sonrası koşar; `sync-health pbp.derived.rotation_study`.

## v2.15.6 — 2026-12-22 (main'e çıktı)

### Eklendi
- **E1 çok sezonlu koşu (yalnız rapor):** `src/archetype_v2_multi.py` (`python -m src.archetype_v2_multi --seasons 2013-14:2025-26`): hangi sezonlarda 42 tarz özelliğinin tamamı var, sezon başına K seçimi (K=5 payı), sabit uzayda ardışık sezon kararlılığı, grup profili eşleşmesi ve dominant grup ↔ RAPM O/D betimleyici R². Ham sezon tablosu olmayan sezon 'raw: false' diye işaretlenir. Sunucuda gravity_history turunda koşar; sonuç `sync-health gravity_history.e1_multi`.
- **C1 RAPM tahmin raporu (yalnız rapor, canlıya bağlı DEĞİL):** `src/rapm_forecast.py` (`python -m src.rapm_forecast`): önceki sezonun arketip skorları + overall/BPM → sonraki sezon RAPM (O/D/toplam), ileri zincir değerlendirme (2019-20…2025-26), taban çizgileri (geçen RAPM, BPM, overall), otokorelasyon/sızıntı kontrolü. RAPM herkese açık endpoint'ten sezon başına tek istekle çekilip `docs/reports/c1-rapm-public-min2500.csv.gz`'e kaydedildi. Rapor: `docs/reports/c1-rapm-tahmin.{md,json}`.
- **`/api/history/rapm` kapsam alanları:** `fit` artık `schedule_games`, `used_games`, `used_pct` içerir (RAPM'e giren maç / takvim maçı); eski fit'lerde sqlite kapsam özetinden doldurulur. Ham `coverage` bloğu yanıta çıkmaz.

## v2.15.5 — 2026-12-22 (main'e çıktı)

### Eklendi
- **Rotasyon dakika kuralı ölçümü (kural DEĞİŞMEDİ):** `src/pbp/rotation_audit.py` — `min` kuralıyla elenen maçlar ile temiz maçların örneğini ağsız karşılaştırır: sapan oyuncu sayısı, fark büyüklüğü/yönü, takım toplam dakikası, 5-kişi ihlali, tek takım/ay yoğunlaşması, 10 örnek ve bağımsız hakem (pbp olayını yapan oyuncu rotasyona göre sahada mı). RAPM bitince kalan bütçeyle koşar; sonuç `sync-health pbp.rotation_audit`. `sync-health pbp.derived.rapm_progress.coverage` artık TÜM sezonları sqlite'tan hesaplar (mevcut fit'lerde coverage olmasa da görünür).
- **RAPM sezon kapsamı teşhisi:** `src/pbp/coverage.py` (`python -m src.pbp.coverage [--season 2003-04]`): takvim maçının kaçı RAPM'e girdi (pbp VE rotasyon `done`), dışarıda kalanlar neden (mismatch kuralı, source_missing, empty…), ay/takım/sezon-türü bazında oran ve eleme sistematik mi. RAPM istatistiğine (`_rapm_meta.json` stats[sezon].coverage) ve `sync-health pbp.derived.rapm_progress.coverage` altına yazılır.
- **Gravity tahmin etki listesi + dış sınama (canlıya bağlı DEĞİL):** `src/gravity_impact.py` (`python -m src.gravity_impact`): P(eşik)≥0.80 kuralıyla kimler kazanır (dakika, GP, P), nötr 0.50 yerine tahmin girince duo/lineup puanı değişimi, OOF kalibrasyonu ve dakikaya göre hata. Sunucuda güncel sezon için 2025-26'da eğitilen model güncel sezonun listelenen oyuncularında sınanır ve `sync-health.gravity_history.predict_current` altında yayımlanır. Rapor: `docs/reports/gravity-etki-2025-26.{md,json}`.

## v2.15.4 — 2026-12-22 (main'e çıktı)

### Eklendi
- **Gravity tahmin prototipi (canlıya bağlı DEĞİL):** `src/gravity_predict.py` (`python -m src.gravity_predict`): listede olmayan oyuncular için iki Gravity sütununu takip/şut istatistiklerinden tahmin eden ridge (A: hacim/tarz, B: +isabet, C: +sonuç), oyuncu bazlı out-of-fold doğrulama, eşik doğruluğu, üst uç yanlılığı, 3-and-D korelasyonu, örnek oyuncular ve belirsizlik. Rapor: `docs/reports/gravity-tahmin-2025-26.{md,json}`.
- **F1–F4 kalp atışı, Gravity deneme sınırı, güncel sezon ölçümü:** `pbp_derive` F1/F2/F4/F3 adımlarında da kalp atışı (`step: f1…rapm_start`). Geçmiş Gravity çekiminde aynı sezon için hata en çok 3 tur denenir (`error_final`, JSON olmayan yanıt = veri yok). `gravity_history.measure` güncel sezonu (`merged_bref` Gravity + GP) da çiftlere katar (2025-26 ↔ 2026-27: korelasyon, medyan fark, güncel GP dağılımı, geçen sezon listede olup şimdi olmayanlar).
- **RAPM fit teşhisi ve süre denetimi:** fit artık (c,λ) kombinasyonları arasında sert süre sınırını denetler (aşılırsa temiz çıkar, ortak kilidi tutmaz), her kombinasyonda kalp atışı verir (`fit_combo/fit_combos`), süre ayrıntısını (normal/solve/predict ms, çözüm sayısı) ve UYGULANAN BLAS thread sayısını sezon adım sürelerine (`last_season.ms.fit_detail`, `.blas`) yazar; `sync-health` ayrıca `blas_now` gösterir.

### Düzeltildi
- `pbp_derive` ortak kilit doluyken 30 dk yerine 60 sn sonra yeniden dener; `gravity_history` bekleyen türetmenin önüne geçmez; sync-health kilidi hangi işin tuttuğunu yazar.

## v2.15.3 — 2026-12-22 (main'e çıktı)

### Eklendi
- **RAPM kalp atışı + BLAS thread sınırı:** koşu bitmeden de görünsün diye `sync-health.pbp.rapm_progress.heartbeat` (sezon, adım: read_rotation/read_pbp/prep/slicing/observations/fit/write, maç ilerlemesi, koşu başlama saati, adım süresi, son atıştan beri sn) ve `effective_cpus`. RAPM fit'i konteynerin gerçek CPU payı (cgroup) ve en çok 4 ile sınırlı BLAS thread'iyle çalışır (48 çekirdekli makinede küçük kotada aşırı abonelik riski). Yerel ölçüm betiği: `src/scratch/bench_rapm_fit.py`.
- **Gravity son-görülen değer birikimi (puana bağlı DEĞİL):** `src/gravity_last_seen.py`: güncel sezon senkronu her tur listede görülen oyuncunun son Gravity değerini (tarih, GP, sezon, sezon-içi persantil) volume'da `gravity_last_seen.parquet` içinde biriktirir; oyuncu listeden düşse de satırı kalır. Geçmiş Gravity ölçümü sunucuda çekimden sonra hesaplanır (`gravity_history/_measure.json`: ardışık sezon korelasyonu, medyan fark, n, 1/2 sezon ara) ve `sync-health.gravity_history.measure` altında görünür; veri yoksa 'ölçülecek şey yok'. Arketip v2 prototipinde tamlama varsayılanı: global taban yerine sıfat başına canlı eşik.

## v2.15.2 — 2026-12-22 (main'e çıktı)

### Eklendi
- **Geçmiş Gravity çekimi (ölçüm için veri toplama, puanlara dokunmaz):** `api/gravity_history_sync.py` + `src/gravity_history.py`: sunucuda (nba_season ile aynı kilit) 2013-14'ten bir önceki sezona kadar GravityLeaders'ı sezon başına tek istek, düşük hızla çekip volume'a (`season_data/gravity_history/`) yazar. `/api/rankit/sync-health` → `gravity_history` (sezon, satır, min GP, hata; sıfır satır ≠ hata). Yönetici: `POST /api/admin/trigger-gravity-history`.
- **Arketip v2 üçüncü tur (E1, canlıda değişiklik YOK):** tamlama sıfatları artık canlı `MODIFIER_TAGS` özellikleri ve canlı `score_<modifier>` puanı (tanım kopyalanmıyor); canlı `percentile_threshold` şartlı varyant, 'min' modlu özelliklerde (All-Around/Three-Level) taban davranışı ölçümü; Screener/Point-of-Attack/Rim Protecting/Hustle ayrı 'öneri' bölümüne alındı; 2. tur tamlama yan yana. Rapor §5, §5b, §5c.
- **Arketip v2 ikinci tur (E1, canlıda değişiklik YOK):** sıfat için lig persantili tabanı (`ADJ_MIN_PCT=0.75`), Pick-and-Roll → Pick-and-Roll + Screener, savunma sıfatları (Point-of-Attack / Rim Protecting / Hustle), Gravity için 'VERİ YOK' (NBA.com GP≥58 filtresi), tabloda bootstrap sıklığı, boy-kilo varyant ölçümü. Rapor §5b.
- **Arketip v2 prototipi (E1, canlıda değişiklik YOK):** `src/archetype_v2.py` + `src/archetype_v2_report.py` (`python -m src.archetype_v2_report`): tarz-yalnız (kalite hariç) persantil özellikleri, AA/NMF/GMM karışım modelleri, tutulan-hücre hatası + bootstrap kararlılığıyla K seçimi, hücum/savunma ayrı karışım, çok sezon için dondurulmuş arketip uzayı (`ArchetypeSpace.fit/place`), SIFAT+İSİM tamlaması (grup-içi sapma, melez, kararlılık filtresi), lineup NET doğrulaması. Rapor: `docs/reports/e1-arketip-v2-2025-26.{md,json}`, plan: `docs/plans/arketip-v2.md`. CLAUDE.md: TAGS.xlsx artık hedef değil.

## v2.15.1 — 2026-12-22 (main'e çıktı)

### Eklendi
- **A2-3 ölçüm raporu (kullanıcının gördüğü eşik kuralı):** `python -m src.live_rule_report` → `docs/reports/a2-3-kullanici-kurali-2025-26.{md,json}`. Canlı eşik/formül DEĞİŞMEDİ. A2-2'deki "canlı protokol" ifadesi düzeltildi (kuantil kuralı kullanıcıya yansımıyor; API/versatility ham skor ≥ elle eşik, primary_arch ham skor ≥ max(learned, 0.88)); rapor/CLAUDE.md/docstring'lere düzeltme notu.

## v2.15.0 — 2026-12-22 (main'e çıktı)

> Not: A2-2'nin yeni eşikleri bu sürümde CANLIYA ALINMADI; `config/learned_thresholds.json` eski değerlerde (kullanıcı onayı bekliyor). Aşağıdaki A2-2 maddesinin yalnız ölçüm/araç kısmı geçerli.

## v2.14.0 — 2026-12-22 (main'e çıktı)

### Eklendi
- **`evidence` (low/med/high) API'de**: `GET /api/players` liste kartında ve `GET /api/players/{name}/scores` yanıtında. Sezon dosyasında kolon yoksa (A3 öncesi/yeniden üretilmemiş) GP×MIN'den aynı eşiklerle türetilir (`score_compat.evidence_labels` tek tanım; build_score_table da bunu kullanır); GP/MIN de yoksa alan null. Skor/eşik değişmedi.
- **C2 — Sezonlar arası yumuşatma ölçümü** (`src/cross_season_report.py`, `docs/reports/c2-cross-season.md`): t-1 ile dakika-ağırlıklı harman ve genç oyuncuda trend ekstrapolasyonunun t+1 sezonunu yordamadaki örneklem-dışı kazancı (11 sezon üçlüsü × 12 noun). Harman (önceki sezon ağırlığı 0.25): Δρ +0.005 (10/11 üçlü), ΔMSE −0.0006 (11/11) — tutarlı ama çok küçük (ham ρ≈0.86); trend ekstrapolasyonu her üçlüde zarar. Yalnız ölçüm; canlı skor değişmedi.
- **A2-2 varyant ölçümü, B2 öneri etkisi, D2 gerçeklik kontrolleri** (`docs/reports/a2-2-varyant-ve-b2-etki.md`, `d2-reality-2025-26.md`; `src/reality_checks.py`, `validation_report.signature_edit_effect`, `threshold_diff.label_match`): yalnız ölçüm/rapor, canlı davranış değişmedi. Etiketinde çekirdek noun olan 22 oyuncuda primary eşleşmesi: eski 11, yeni eşikler 6, varyant (primary eski + aktif-mi yeni) 11; B2 önerilerinin hiçbiri ölçülebilir kazanç vermiyor; D2: 17 kontrolden 16 OK.
- **A2b — Prospect backtest altyapısı** (`src/fetch_draft.py`, `src/prospect_backtest.py`, önbellekler `data/draft__2010..2021.parquet` ve `data/2010-11..2024-25__bref_advanced.parquet` (gitignore'lu; `python src/fetch_draft.py` ve `src/fetch_bref.py` ile yeniden üretilir): B-Ref draft listeleri + sezonluk gerçek BPM/MP; ilk 3 NBA sezonunun dakika-ağırlıklı BPM'i (oynamayana −3.0 replacement; hayatta kalma yanlılığı yok), pick'ten bağımsız (partial) Spearman ve floor ağırlıklarının eğitim yıllarında aranıp holdout'ta mevcut sabitlerle kıyaslanması hazır. **Torvik geçmiş sezonları bu bulut ortamından 'Human Verification' (HTTP 405) ile kapalı → backtest koşulamadı;** Railway/yerelde `python src/fetch_ncaa.py --season 20XX-YY` cache'i dolunca `python -m src.prospect_backtest` çalışır. Prospect sabitleri DEĞİŞMEDİ.
- **A3 — Kanıt rozeti + büzme ölçümü** (`src/evidence_report.py`, `docs/reports/a3-shrinkage.md`): `build_score_table` çıktısına `evidence` (low/med/high; toplam dakika eşikleri 700/1400 × sezon oranı = overall'daki eşiklerle aynı) eklendi — yalnız gösterim, skoru değiştirmez. Ek büzmenin (N/(N+k) ile lig ortasına) ertesi sezon skorunu yordamayı iyileştirip iyileştirmediği 12 sezon çiftinde ölçüldü: az-kanıt grubunda r 0/12 çiftte iyileşti (Δr −0.005…−0.025), yeniden kalibrasyonsuz MSE ≤2/12 → plan kuralı gereği büzme GİRMEDİ (canlıda zaten dakika-bazlı overall büzmesi var).
- **B2 — Çift sayım denetimi** (`src/collinearity_report.py`, `docs/reports/b2-collinearity-2025-26.md`): her noun imzasında |r|≥0.8 metrik çiftleri, metrik başına noun varyansı payı ("Thybulle testi"), şişme (pay/ağırlık) ve ters yönlü korele çiftler. İmzalar DEĞİŞMEDİ; bulgular rapor + öneri.
- **B1 — Beklenen şut değeri (xPts) + Points over Expectation.** `src/pbp/xpts.py`: atış başına beklenen sayı = P(isabet | altıgen bölge × 2/3 × atış grubu) × değer; hiyerarşik büzme (hücre → pota mesafe bandı → grup), oyuncunun KENDİ atışları beklentiden çıkarılır (leave-player-out, sızıntısız). Atış grupları subType'tan: rim / pullup (alt sınır) / jump (catch-and-shoot karışık) / other — PBP'de savunucu mesafesi ve şut saati yok. F4 adımı `xpts` (`{sezon}__shot_xpts`, `__shot_xpts_hex`); `/api/history/shot-quality` (xPts, PoE/100 + SE, atış zorluğu, grup kırılımı, persantil), `/shot-quality/leaders`, `/shot-map` kutularına `xpts_diff`. **build_f4 iyileştirmesi:** sürüm aynı kalıp yalnız adım eklenince tüm sezonlarda yalnız EKSİK adım koşar (asist ağı yeniden kurulmaz); en yeni sezonda tüm adımlar yenilenir.
- **Aday metrik ölçümü (`validation_report.candidate_effect`, CLI `--candidate poe_per100|xpts_per_shot`):** bir metriği noun imzasına payla ekleyip F1/Jaccard farkını (3 protokol × in-sample/LOO/5-fold) ölçer; canlı imza DEĞİŞMEZ. Saf gürültü kontrolü: delta ≈ 0 (−0.02…+0.002). Gerçek xPts ölçümü canlı veriyle (Railway) koşturulmalı.
- **B3 — RAPM (hücum/savunma ayrı).** `src/pbp/rapm.py`: F3'ün 5v5 dilimlerinden hücum/savunma gözlemleri (100 top başına sayı, ağırlık = tahmini top), oyuncu başına O ve D sütunu, ridge (λ ve geçen sezon prior ölçeği oyun-bazlı 5-fold CV ile seçilir). Sözleşme: O = hücumda 100 top başına eklenen sayı, D = savunmada ÖNLENEN sayı (pozitif iyi), RAPM = O + D; ev sahası modellenmez. Türetme: `build_rapm` (`_all__rapm.parquet`, `_rapm_meta.json` λ/prior/CV R² ile), F3 artık `{sezon}__rapm_obs.parquet` yazıyor (dilimler tekrar hesaplanmasın), `needs_rebuild` RAPM'i de görüyor, worker F3'ten sonra koşturuyor. Uçlar: `GET /api/history/rapm?season&player&team&archetype&min_poss&sort=rapm|o|d`; `/api/history/seasons` yanıtına `rapm` listesi eklendi. Sentetik veride gerçek O/D'yi r≈0.86 geri kazanıyor; gerçek veri üzerinde CV R² ilk türetmeden sonra `_rapm_meta.json`'da.
- **A2 — Sızıntı denetimi** (`src/validation_report.py`, `python -m src.validation_report`; rapor `docs/reports/a2-leakage-2025-26.md`): eşik öğrenmesi için örneklem-içi vs leave-one-out / 5-fold F1+Jaccard, üç protokol (subset / canlı league / league_native). Bulgular: rapor edilen makro F1 0.478 → LOO 0.410; ASIL sorun optimizer'ın q'yu 40 oyuncunun kuantiliyle öğrenip canlıda lig kuantili olarak uygulaması (canlı makro F1 0.227); `eşiği lig kuantiline göre öğren` önerisi (0.358 LOO) Gökdeniz onayına bekliyor — canlı formül/`learned_thresholds.json` DEĞİŞMEDİ. Prospect/Comparables için statik sızıntı denetimi planın uygulama notlarında.
- **A1 — Değişmezlik (invariant) test paketi** (`tests/test_invariants.py`, istatistik güçlendirme planı): bileşen monotonluğu (modern+fallback imzalarda her metrik × yön, 200+ vaka), imza ağırlıkları (toplam 1, pozitif), ölçek değişmezliği, lig taşınabilirliği (NBA/G-League/NCAA/EuroLeague aynı skor), pozisyon kısa kodu + maske, overall'ın BPM/noun monotonluğu, `salary_for`/`stat_of` monotonluğu. Canlı formüle dokunulmadı. **Bulgu A1-1:** repodaki 11 eski NBA sezon çıktısında 27 oyuncunun POSITION'ı uzun-form (yeniden üretilmeli); testte `xfail` olarak belgeli.

## v2.13.1 — 2026-12-21 (main'e çıktı)

### Düzeltildi
- **pbp_derive kilit beklemesi:** ortak kilit başka işteyken (ör. gravity_history) pbp_derive 30 dk uyumak yerine ~1 dk sonra yeniden dener; gravity_history başlangıç gecikmesi 40 dk ve bekleyen pbp türetmesi varken öne geçmez. `sync-health` `pbp.derived.running` artık yalnız pbp_derive tutuyorsa True; `lock_owner` kilidi hangi işin tuttuğunu yazar (content_sync için de).
- **RAPM teşhis + toplam bütçe:** `build_rapm` her sezonun adım sürelerini (rotasyon/pbp okuma, hazırlık, dilimleme, gözlem, fit, yazma; ms + satır/parça sayıları) `stats[sezon].ms` altında tutar; sync-health `pbp.derived.rapm_progress.last_season` + `cpu_count` gösterir, `run_once` özeti `pre_rapm_ms` (F1–F4 süresi) içerir. pbp yalnız dilimlemenin okuduğu 13 sütunla okunur (sütun budama). Toplam koşu bütçesi 15 dk (F1–F4 dahil; RAPM'e kalan süre) + SEZON İÇİ sert sınır (kalan+5 dk): aşılırsa o ana kadarki maç dilimleri `rapm_segs_partial.parquet`'e yazılıp temiz çıkılır, sonraki koşu kaldığı maçtan sürer (tek yavaş sezon kilidi uzun tutamaz, ilerleme kaybolmaz).
- **`run_validation.py` varsayılan olarak `config/learned_thresholds.json`'u EZMEZ:** yazmak için açık `--write` bayrağı gerekir (dosya canlı `_pick_arch` eşiğini etkiler).
- **RAPM türetmesi kontrol noktalı + zaman bütçeli + hızlandırıldı:** (1) `build_rapm` her sezon bitince `_all__rapm.parquet` + meta'yı atomik yazar; yeniden başlayınca aynı RAPM_VERSION ile biten sezonlar atlanır (eskiden tek seferde 31 sezon, ara kayıt yoktu; deploy/restart hepsini sıfırlıyordu). `seasons=[son]` çağrısı eksik sezonları da tamamlar. (2) Koşu başına 12 dk bütçe (`RAPM_BUDGET_SECONDS`): dolunca temiz çıkar, kilidi bırakır; ilerleme varsa bir sonraki turda 1 saat beklemeden sürer. `needs_rebuild` → `rapm incomplete (x/y)`; sync-health `pbp.derived.rapm_progress {done,total,next}`. (3) Hız: `merge_overlaps` çakışmasız (meşru) veride vektörel yol (maç dilimleme ~44→20 ms/maç), `rapm.design` vektörel (fit ~5.5→2.9 s/sezon); sonuçlar eskisiyle aynı (eşdeğerlik testleri). Kesilip sürdürülen koşu = kesintisiz koşu testi.
- **A2-2 — Eşikler lig kuantiline göre öğreniliyor** (`learned_thresholds.json` yeniden üretildi, `run_validation.py` canlı protokole hizalandı): eskiden q 40 elit oyuncunun kuantili olarak öğrenilip canlıda tüm lig kuantili olarak uygulanıyordu (raporlanan F1 0.48, canlıda 0.23). Şimdi canlı skor tablosu üzerinden, lig kuantiliyle öğrenilir; LOO/5-fold F1 + Jaccard raporlanır. NBA 2025-26'da 27 oyuncunun (%4.6) primary_arch'ı değişir (Engine 100→74, Ecosystem 6→26). Tablo: `docs/reports/a2-2-esik-degisimi.md`. İmza ağırlıkları, MIN_PRIMARY ve overall değişmedi.
- **PBP yeniden türetme yeni deploy'dan sonra tetiklenmiyordu.** "Eksik/eski çıktı" yolu son denemeden 1 saat bekliyordu; bir önceki deploy'un denemesi (21:33) yeni sürümü (22:00) 22:45'e kadar engelliyordu. Artık deneme BU süreç başlamadan önceyse (yeni deploy = yeni kod) bekletmiyor; aynı süreçte hata döngüsü koruması (1 saat) duruyor.
- `needs_rebuild` artık `_all__rosters.parquet` eksikliğini de görüyor (Time Machine kadroları; F1 meta sürümü aynı kalsa da).
- `run_once` F4'ü iki kez koşturuyordu (birleştirme artığı): tek blok.

## v2.13.0 — 2026-12-21 (main'e çıktı)

### Eklendi
- **F5 — Time Machine (veri katmanı).** Gerçek kadrolar (`_all__rosters`: sezon × franchise × oyuncu) + Elo tabanlı dönem-arası karşılaştırma. `/api/history/time-machine/team?team=CHI:1995-96` (rekor, sezon sonu/zirve Elo, dakikaya göre kadro + arketip rozeti),
  `/time-machine/matchup?a=&b=&rating=peak|end&best_of=` (tek maç ve seri olasılığı). Elo her dönemin kendi içinde göreli → yanıtta `cross_era` ve açıklayıcı `note` var; Big Games motoru bu dalda olmadığı için oyun mantığına BAĞLANMADI (arayüz bu uçlardan kurulur). Yeni hata kodu `history.invalid_team_season`.
- **F5 — Holiday games.** `history.holiday_games/holiday_records` (Noel, Şükran Günü = Kasım 4. Perşembe, MLK = Ocak 3. Pazartesi, Yılbaşı, sezon açılışı; yalnız normal sezon). `/api/history/holidays`, `/holidays/{holiday}` (maçlar, `season=`) ve `/holidays/{holiday}/records` (franchise W-L).
- **F5 — Free Throw Lab.** `src/pbp/freethrows.py`: serbest atış atış sırasına ("1of2", "2of2", "technical"…) ve clutch'a (son 5 dk, fark ≤5) göre; `F4_STEPS`'e "free_throws" adımı.
  `/api/history/free-throws` (oyuncu: genel, sıra, clutch, lig karşılaştırması), `/free-throws/league`, `/free-throws/leaders` (`clutch=true`).
- `GET /api/history/seasons`: F1/F2/F3/F4 için türetilmiş sezon listeleri (+ F3/F4 arketip sezonları, first/latest); sezon seçiciler yalnız dolu sezonları gösterebilsin.

## v2.12.0 — 2026-12-21 (main'e çıktı)

### Eklendi
- **F4 — Rivalries, Nemesis/Revenge, Milestone Watch (maç kaydından, pbp gerekmez).** `src/pbp/players.py` + `history.head_to_head/top_rivalries`; `build_f1` artık `_all__vs_team|revenge|career` da üretir.
  `/api/history/rivalries` (+`/{a}/{b}` kafa kafaya: galibiyet, seri, playoff serileri, son maçlar), `/nemesis` (oyuncu: rakip başına sayı farkı) ve `/nemesis/team/{team}`, `/revenge` (eski takıma karşı ilk maç; `date`/`season`),
  `/milestones/watch` (aktif oyuncular, son sezon ortalamasıyla dönüm noktasına kaç maç) ve `/milestones/alltime`. Franchise zinciri `history.FRANCHISE` ile; normal sezon toplamları (playoff hariç); eski sezonlarda eksik STL/BLK/3PM 0 sayılır.
- **F4 — Signature Moves + şut haritası.** `src/pbp/shots.py`: şut alt türü (subType) oyuncu bazında; şut haritası sivri uçlu altıgen kutular (`HEX_SIZE` 24 = 2,4 ft, koordinat 1/10 ft, pota (0,0), saha dışı atışlar atılır).
  `/api/history/signature-moves` (oyuncu: pay/isabet/lig isabeti), `/signature-moves/leaders?move=`, `/signature-moves/list`, `/shot-map` (kutu başına atış/isabet/lig ortalaması/fark). Yeni hata kodları `history.player_required|player_not_found|move_not_found` (frontend sözlükleri dahil).
- **F4 — asist ağı + arketip ağı.** `src/pbp/network.py`: asist `description` içindeki "(Soyadı N AST)"tan okunur, pasör AYNI maç+takımın kutu skoru kaydından (gamelog_player) soyadıyla eşlenir; aynı soyadlı iki oyuncu varsa kenar atlanır.
  `derived.build_f4` (sezon başına tek pbp geçişi, adım kayıt defteri `F4_STEPS`; gece yalnız güncel sezon). `/api/history/assist-network` (team/player/min_ast) ve `/assist-network/archetypes` (pasör arketipi → bitirici arketipi, pasör payı).
### Düzeltildi
- **Closers / en büyük şutlarda oyuncu adı boştu.** Diskteki pbp'de `playerName` yok (store._compact atıyor); adlar artık gamelog_player'dan dolduruluyor (F2 türetmesi `DERIVE_VERSION`=3 ile zaten yeniden koşar).

### Değişti
- **Worth Watching ölçeği açıldı.** Bileşik artık sabit tavanlı ham değerlerle değil, her özelliğin (çılgınlık, final farkı, lider değişimi, geri dönüş, clutch hareketi) TARİHSEL yüzdeliğiyle hesaplanır
  (ağırlıklar: çılgınlık .35, final farkı .20, geri dönüş .15, lider değişimi .10, clutch .10, uzatma +.10); canlıda 9.9'a doyan üst uç ayrışır. `DERIVE_VERSION`=3 → dağıtım sonrası F2/F3 otomatik yeniden türetilir.

## v2.11.0 — 2026-12-20 (main'e çıktı)

### Eklendi
- **PBP özellik katmanı F3 (beşli / ikili / üçlü / on-off / kapatan beşli / arketip uyum ölçümü).** `src/pbp/lineups.py`: rotasyon giriş/çıkışları + periyot sınırları + son-5-dk başlangıcı
  kırılım noktası → her dilimde iki takımın beşlisi sabit; sayı ve tahmini top (FGA + 0.44·FTA + TOV − OREB) olaylardan dilime atanır. `derived.build_f3[_season]`
  (ilk tur tüm sezonlar, sonra gece güncel sezon; yalnız pbp VE rotasyonu doğrulanmış maçlar, `coverage` yanıtta; mismatch/empty maçlar dışarıda).
  - `/api/history/lineups` (+`clutch=true`), `/duos`, `/trios`, `/on-off` (+`archetype=`), `/closing-lineups`, `/archetype-fit?kind=duo|trio&from_season&to_season&min_poss&prior_poss`.
  - **Arketip uyum ölçümü AYRI tablo:** ikili/üçlü arketip anahtarına göre top-ağırlıklı net rating (küçük örnek `prior_poss` ile 0'a çekilir); ikili için elle yazılmış
    `config/roles.py` AFFINITY_MATRIX değeri yalnız karşılaştırma sütunu (`hand_affinity`) + sıra korelasyonu olarak döner, global varsayılana KARIŞMAZ.
    Yalnız arketip eşlemesi (player_scores.primary_arch) olan sezonlar dahil (`seasons`).
  - Yeni hata kodu `history.season_not_found` (frontend sözlükleri dahil). Türetme işçisi: F3 çıktısı yoksa/eskiyse günlük saati beklemeden yeniden türetir.

### Değişti
- **Türetme işçisi sürüm izler.** `derived.DERIVE_VERSION` (=2): derived meta/model sürümü farklıysa ya da F2 çıktısı/modeli yoksa işçi açılış gecikmesinden sonra günlük saati beklemeden yeniden türetir (admin token gerekmeden dağıtım sonrası otomatik); eski model sürümü F2'yi baştan eğitir.

### Düzeltildi
- **`/api/history/elo/current` yalnız aktif franchise'ları gösterir.** En son sezonda maçı olan 30 takım, güncel kodlarla; feshedilmiş takımlar (AND vb.) tarih uçlarında kalır. Franchise zincirine eksik tarihsel kodlar eklendi (UTH→UTA, SAN→SAS, PHO→PHX, NYN/BRK→BKN, CHO→CHA, CHP/CHZ→WAS…); Elo serileri bu kodlarda artık tek zincir.

### Eklendi
- **PBP özellik katmanı F2 (kazanma olasılığı).** `src/pbp/winprob.py` (lojistik WP modeli: fark/√kalan süre, fark, ön-maç Elo, OT; walk-forward Brier + kalibrasyon),
  `src/pbp/f2.py` (WPA, maç metrikleri, Heartbreak, Worth Watching 1–10, closers), `derived.build_f2` (ilk tur tüm sezonlar + model eğitimi, sonra gece yalnız güncel sezon;
  yalnız pbp'si DOĞRULANMIŞ (done) maçlar, `coverage` yanıtta). Top kimde bilgisi modelde YOK (pbp'den güvenilir çıkmıyor; bilinçli sapma).
  - `/api/history/wp/model` (katsayılar + walk-forward), `/worth-watching/{game_id}` (sonuç/skor SIZMAZ: puan + etiketler),
    `/worth-watching/rankit/{match_id}` (rankit_matches.provider='nba' → provider_match_id = NBA game_id), `/worth-watching?date=|season=`,
    `/craziest`, `/heartbreak`, `/biggest-shots`, `/closers` (+oyuncu başına arketip rozeti, `archetype=` süzgeci), `/closers/archetypes`, `/elo/champions` (şampiyon Elo'su).
  - Yeni hata kodları: `history.invalid_season`, `history.invalid_game_id`, `history.game_not_found` (frontend errors.en/tr.js dahil).

## v2.10.0 — 2026-12-20 (main'e çıktı)

### Eklendi
- **PBP özellik katmanı F0 + F1 (takım tarihi, yalnız maç kaydından).** Plan: `docs/plans/pbp-veri-katmani.md` §12.
  - F0: `GET /api/admin/pbp/export?season=&table=pbp|rotation|gamelog_player|gamelog_team` (parquet indirir, admin) ve
    `/api/admin/pbp/export/derived?name=`; türetme işçisi `api/pbp_derive.py` (günde bir, nba_season_sync ile aynı kilit,
    `POST /api/admin/pbp/derive`), çıktı `season_data/pbp/derived/`; sync-health `pbp.derived`; ortak yardımcılar `src/pbp/common.py`
    (oyun saati, clutch = son 5 dk ±5, sezon→arketip eşlemesi).
  - F1 (`src/pbp/history.py`, `api/pbp_history.py`, public `/api/history/*`): `elo/leaderboard`, `elo/current`, `elo/team/{franchise}`
    (1946'dan franchise zinciriyle Elo), `scorigami` (+`/lookup`, `/new`), `margins`, `one-of-one`. Veri henüz türetilmediyse 503 `history.no_data`.
  - Yeni hata kodları: `history.no_data`, `history.team_not_found`, `history.invalid_score`, `pbp.export_empty`.

## v2.9.1 — 2026-12-19 (main'e çıktı)

### Eklendi
- **API hata yanıtlarına sabit `code` ve `params` (i18n Faz 6, backend).** Kullanıcıya gösterilen hatalar `api_error(status, code, detail, **params)` ile (`api/errors.py`)
  döner: `{"detail": "<mevcut İngilizce metin AYNEN>", "code": "auth.invalid_credentials", "params": {...}}`; `detail` değişmez (RankIt APK ve eski istemciler onu okur),
  dinamik kısımlar (oyuncu adı, sezon, sayı) `params`'ta. 174 kod, alan önekli (auth, account, blog, players, lineups, rosters, game, corrections, fantasy, assistant, guess, arcade, capspace).
  Pydantic 422 hataları `code: "validation.invalid_input"` alır (detail listesi aynı). Kod → metin → params → durum listesi `api/error_codes.json`'da (frontend sözlüğü buradan kurulur).
  Kapsam: main.py (admin hariç), fantasy*, guess, arcade (Big Games düello/franchise uçları hariç). Kapsam dışı: rankit*, /api/admin/*, arcade_duel_modes.
  Mevcut `{code, message}` gövdeli hatalar (fantasy asistanı, franchise) aynen kaldı. Bekçi test: `tests/test_api_error_codes.py` (her çağrı listede, her kod kullanımda, params eşleşir).

## v2.7.16 — 2026-12-14 (main'e çıktı)

### Düzeltildi
- **Rotation: aynı maçta bir takım kaynak sorunluysa öteki takımın eksik (n<5) dönemleri de kaynak sayılır (v7 sonrası kalan 11 maçın deseni).** Yalnız hiç n>5 dönem yoksa
  ve maçta zaten kaynak sorunlu takım yakalanmışsa; tek başına n<5 (kaynak sorunu yoksa) hâlâ mismatch. `RULES_VERSION` "8". Canlıya karşı çalıştırılmadı.

## v2.7.14 — 2026-12-14 (main'e çıktı)

### Düzeltildi
- **Rotation kaynak sınıfları canlı örneklere göre sıkılaştırıldı (40 maç).** (B) "takım verisi eksik" eşiği %10 → %60 (takımın rotasyon dakikası < kutunun %60'ı),
  iki takım için ayrı uygulanır; iki takım da eksikse maç komple kaynak sınıfı. (A) Yeni "kaynak OUT hatası": bir takımda aynı anda 5'ten fazla kişi görünüyor
  VE aynı takımda oyuncu rotasyon dakikası kutudan fazla (OUT zamanı maç sonuna uzamış, 48.0'da tıkanır) → mismatch değil, `empty` + not `source_missing_out:<takım>`;
  tahminle OUT zamanı kırpılmadı. `sync-health.pbp.source_missing_kinds` {team, out} ayrı sayar. `RULES_VERSION` "7". Canlıya karşı çalıştırılmadı.

## v2.7.12 — 2026-12-14 (main'e çıktı)

### Düzeltildi
- **Açılışta otomatik revalidate kural sürümü değişince koşmuyordu (v5/v6 hiç koşmadı).** Koşul "ayrıntısız mismatch var mı" idi; ayrıntılar bir kez
  dolunca kural değişse bile atlanıyordu. Artık sürüm değişince mismatch varsa HER ZAMAN yeniden doğrulanır; mismatch yoksa sürüm işlenir.
- Açılış görevi hata verirse `sync-health.pbp.startup_error`'da görünür (log'a erişim olmadan teşhis). Regresyon testi eklendi. Canlıya karşı çalıştırılmadı.

## v2.7.11 — 2026-12-13 (main'e çıktı)

### Düzeltildi
- **Rotation: kaynak çift/örtüşen satır verdiğinde mutabakat (2023-24 Kas–Ara, ~19 maçın bir kısmı).** Aynı oyuncunun çakışan giriş/çıkış aralıkları
  birleştirilir (`derive.merge_overlaps`): aynı anda 6-7 kişi görünmesi ve rotasyon dakikasının kutunun ~2 katı çıkması bitmeli. Meşru veride değişiklik yok.
- **Kaynak verisi eksik sınıfı.** Kutuda dakikası olup rotasyonda neredeyse hiç karşılığı olmayan takım (< %10) "kaynak verisi eksik" sayılır: durum
  `empty`, not `source_missing:<takım id>`; `mismatch_pct` dışında; `sync-health.pbp.source_missing` ayrı sayar. Başka gerçek sorun da varsa mismatch kalır.
  `POST /api/admin/pbp/requeue-mismatch?table=rotation&status=source_missing` bu maçları bir kez yeniden çektirir.
- `RULES_VERSION` "6": açılışta ağsız revalidate. Revalidate çıktısında `to_source_missing`. Canlıya karşı çalıştırılmadı.

## v2.7.10 — 2026-12-13 (main'e çıktı)

### Eklendi
- **PBP mismatch teşhisi genişletildi (kalan 1 PTS + 19 rotation maçı için).** pbp detayına tekrar eden `actionNumber`/`actionId` sayısı ve
  en çok sapan oyuncunun puan getiren olay satırları; rotation detayına SIDE başına satır, boş zaman satırı, azami çıkış zamanı, sahadaki-kişi
  dağılımı, takım başına not5 sayısı, bozuk dönemdeki oyuncu id'leri ve kutuda olup rotasyonda olmayan oyuncu sayısı. `RULES_VERSION` "5"
  (kural değişmedi; açılışta ağsız yeniden doğrulama ayrıntıyı yenileyip yeni alanlarla yazar). Kök neden bu örneklerden bulunacak; canlıya karşı çalıştırılmadı.

## v2.7.9 — 2026-12-13 (main'e çıktı)

### Düzeltildi
- **PBP PTS: soyadı "Miss…" ile başlayan oyuncular (Yves Missi) 0 puan sayılıyordu.** Kaçan atış tespiti açıklamayı `.upper()` yapıp
  "MISS" önekine bakıyordu; "Missi 5' Layup" de eşleşiyordu. Canlıda 143 maçta (%3.7) tek oyuncu (box 6/5, olaylar 0) mismatch'in kök nedeni.
  Artık yalnız büyük harfli "MISS " öneki (kaçan atış biçimi) sayılır. `RULES_VERSION` "4": açılışta ağsız yeniden doğrulama.
- **`mismatch_samples` çeşitli:** her (tablo, kural) grubundan en yeni örnek önce gelir (tek kural havuzu kaplamıyor, rotation not5/min örneği de görünür);
  sync-health 2 yerine 6 örnek gösterir. Canlıya karşı çalıştırılmadı.

## v2.7.4 — 2026-12-13 (main'e çıktı)

### Düzeltildi
- **PBP PTS: skor farkı yedeği kaldırıldı (canlıda 29 maç hâlâ mismatch).** Depolanmış maçlarda `shotValue` yok ve skor sütunları
  float/seyrek; skor farkına güvenilmez. Yeni kural yalnız olaydan türetir: atış (Made Shot ya da isFieldGoal=1 + shotResult 'Made',
  Heave dahil) → shotValue varsa o, yoksa description'da '3PT' → 3 değilse 2 (Heave 3); Free Throw → 'MISS' ile başlamıyorsa 1.
  Test, canlı sütun listesiyle (shotValue yok, float skorlar, teknik FT, Heave) kuruldu. `RULES_VERSION` "3": açılışta ağsız yeniden doğrulama.
- **Revalidate, durumu değişmeyen mismatch maçların ayrıntısını/notunu artık yeniliyor.** Ayrıntı bütçesi (20) dolu olduğundan eski
  kuralın değerleri (ör. Pritchard box 4 / events 210) sync-health'te kalıyordu; ayrıntısı zaten dolu maçlar bütçeden sayılmadan yenilenir.
  Canlıya karşı çalıştırılmadı.

## v2.7.3 — 2026-12-13 (main'e çıktı)

### Eklendi
- **Admin Content Studio (`/admin/content`, yalnız admin).** Alp'in tekrarlanan veri ihtiyaçları Claude token'ı harcamadan
  sitedeki admin sayfasından: yalnız mevcut veriyi okur, dış istek ve LLM çağrısı yok. Admin sekmelerinde "Studio".
  - **Last night:** son NBA oyun gününün (ET) skorları, en iyi performanslar (Hollinger oyun skoru sırası; PTS/REB/AST/STL/BLK/3PM,
    DD/TD, sezon-yüksek işareti "SH"), kategori liderleri, dönüm noktaları; oyuncu arketip rozeti; gün seçilebilir. Tablo + CSV.
  - **Last week (her Pazar yayın için):** Pazar→Cumartesi (ET oyun günleri; varsayılan son tamamlanmış hafta, herhangi bir
    tarihle seçilebilir): haftanın en iyi performansları, haftalık ortalama liderleri (min maç şartı sezon-göreli: haftada en
    çok maç oynayan takımın %60'ı), takım haftalık rekorları (W-L, net), sürprizler (haftalık oyun skoru, oyuncunun haftadan
    ÖNCEKİ sezon ortalamasının en çok üstünde; sezon-göreli önceki-maç şartı). Tablo + CSV. Her Pazar sunucu son tamamlanmış
    haftanın donmuş anlık görüntüsünü saklar (`season_data/content/snapshots/`); geçmiş haftalar seçilebilir, `?live=true` canlı hesaplar.
  - **Fantasy sekmesi:** Fantasy dalının `GET /api/admin/content/fantasy-week` ucunu okur (sözleşme: `docs/plans/social.md`).
  - Paylaşım kartı (PNG) için bileşen yeri ayrıldı (`components/admin/ShareCard.jsx`, sözleşme dosyada); sonraki tur.
- `api/content_sync.py`: güncel sezonun oyuncu + takım maç kaydını (leaguegamelog P/T, normal sezon + playoff, 4 istek) sunucuda günde bir
  çeker, volume'a yazar (`season_data/content/`); tur UTC 09:00'dan sonra, dosya yoksa hemen, hata → 1 saat sonra. NBA sezon işiyle AYNI kilit;
  PBP işçisi bu turda da bekler. Sütun şeması değişirse ya da maç yoksa hiçbir dosyaya dokunmaz. Yönetici: `POST /api/admin/content/refresh`.
  `sync-health.providers.content_gamelog`.
- Testler: `tests/test_content_studio.py` (22; saf tablolar, sahte istemciyle iş, admin uçları), `frontend/tests/content-studio.test.mjs` (5).

### Değişti
- **Content Studio Fantasy sekmesi gerçek sözleşmeye bağlandı:** `fantasy-week` yanıtının `sections` alanı genel tabloya çevrilir (type'a göre hizalama, `note` tablo altında), hafta seçici `fantasy-week/weeks` ile dolar (tamamlandı/kayıtlı işareti). Canlıda denenmedi.

### Düzeltildi
- **PBP mutabakatında PTS kuralı (kök neden canlı veriyle bulundu).** `pointsTotal` oyuncu puanı değil, o andaki MAÇ toplam skoru
  (scoreHome+scoreAway); eski kural oyuncu başına `max(pointsTotal)` aldığı için tüm oyuncular ≈ maç skoru çıkıyor, 50/50 maç
  `mismatch` oluyordu (FGA ve REB zaten birebir tutuyordu). Yeni kural (`validate.event_points`): `shotValue` varsa Made Shot →
  shotValue, Free Throw → 'MISS' ile başlamıyorsa 1; `shotValue` yoksa (eski çekimler) skor farkı yedeği. `RULES_VERSION` "2":
  sunucu açılışta depolanmış maçları yeniden ÇEKMEDEN otomatik yeniden doğrular. Canlıya karşı çalıştırılmadı.

## v2.7.2 — 2026-12-13 (main'e çıktı)

### Eklendi
- **PBP mismatch teşhisi + yeniden doğrulama.** İlk 50 maçlık canlı denemede pbp maçlarının tamamı `mismatch` çıktı
  (rotasyon 50/50 tuttu); bulut ortamından stats.nba.com'a erişilemediği için sebep canlı veriden okunacak. Her mismatch
  artık `detail` taşır: hangi kural (PTS/FGA/REB; rotasyonda not5/min), hangi oyuncu, kutu skoru vs olaylardan çıkan
  değer, ham olay şeması (endpoint'in döndürdüğü sütunlar, actionType dağılımı, isFieldGoal/pointsTotal değerleri, ilk
  olaylar, her önemli actionType'tan örnek satır). İlk 20 mismatch için sqlite'a yazılır (`store.MAX_DETAILS`).
  `GET /api/rankit/sync-health` → `pbp.mismatch_samples` (2 örnek) ve `pbp.mismatch_rules` (kural başına kaç maç).
  Yönetici: `GET /api/admin/pbp/mismatches`, `GET /api/admin/pbp/game/{id}` (saklı ham satırlar + kutu skoru).
- **Yeniden doğrulama (ağ yok).** Mismatch maçların ham verisi diskte saklı; kural düzelince yeniden çekmeden
  `POST /api/admin/pbp/revalidate[?season=&all=true&limit=]` ya da `python -m src.pbp.revalidate` durumu günceller
  (mismatch→done / `all` ile done→mismatch). `POST /api/admin/pbp/requeue-mismatch` veri değiştiyse yeniden çekim içindir.
  Sonuç `sync-health.pbp.revalidate`'te; geri doldurma turu koşarken reddedilir.
- `sync-health.pbp.disk`: tablo başına bayt, maç başı bayt (`bytes_per_game_total`) ve tam geri doldurma için
  **projeksiyon** (`projection.additional_bytes_needed`, `fits_in_free_space`, `suggested_volume_bytes`).
- `playbyplayv3` `shotValue` sütunu da saklanır (pointsTotal şüpheli çıkarsa yedek puan türetmesi için).
- **Açılış görevleri (admin oturumu gerekmez).** `PBP_BACKFILL=1` iken işçi her turdan önce: (1) ayrıntısı boş saklı
  mismatch'leri BİR KEZ revalidate eder (ağ yok); (2) yeni env `PBP_REQUEUE_MISMATCH=N` (varsayılan 0) >0 ise N pbp mismatch
  maçını BİR KEZ yeniden çekilmek üzere kuyruğa alır (limite sayılmaz, kuyruğun başına geçer). İşaretler volume'daki
  `_auto.json`'da; restart'ta tekrar etmez, N ya da `validate.RULES_VERSION` değişince yeniden çalışır. Sonuç:
  `sync-health.pbp.auto_revalidate` ve `sync-health.pbp.requeue {n, env_n, done_at}`. Görev hata verirse tur durmaz.
- 23 test (`tests/test_pbp_mismatch_tools.py`).

### Değişti
- **PBP disk kullanımı** (`src/pbp/store.py`): olay tablosunda başka sütunlardan birebir türetilebilen `teamTricode`,
  `playerName`, `playerNameI` artık diske yazılmaz (teamId/personId + gamelog'dan gelir); sayılar küçük tiplere
  (`int8/int16/int32`, boş olabilenler `Int16`) indirilir, düşük çeşitlilikli metin kategori, zstd seviye 3→9.
  Bilgi kaybı yok: değer sığmıyorsa/kesirliyse sütuna dokunulmaz (test), `description` (asist/blok/çalma yalnız orada)
  KALIR. Gerçekçi sentetik maçta ölçülen kazanç ≈ %13; eski biçimli parçalar yeni biçimle aynı dosyada birleşir.
  Bu tek başına tam geri doldurmayı küçük volume'a SIĞDIRMAZ; gereken boyut `sync-health.pbp.disk.projection`'da.

### Düzeltildi
- `pbp.mismatch_pct` yanlış gösteriyordu: payda pbp+rotation birimleri ve `empty` maçlardı (pbp 50/50 mismatch iken %50).
  Artık MAÇ bazlı (herhangi bir tablosu tutmayan / kutu skoruyla gerçekten doğrulanmış maç), tablo bazlısı
  `mismatch_pct_by_table`. Doğrulanamayan (`unverified`) ve boş maçlar paydaya girmez; `verification` sayıları ayrı.

## v2.7.1 — 2026-12-12 (main'e çıktı)

### Eklendi
- **G-League günlük sezon senkronu (sunucuda).** stats.nba.com bulut geliştirme ortamından zaman aşımı veriyor, Railway
  erişiyor; bu yüzden `gleague__2026-27__player_scores.parquet` hiç üretilemedi. Yeni `api/gleague_season_sync.py`
  (kalıp: `nba_season_sync.py`, günde bir, hata → 6 saat sonra tekrar) ayrı süreçte `src/build_gleague.py` çalıştırır:
  G-League çek → birleştir → BPM proxy → `build_score_table(league="gleague")` → volume'a atomik yazım. NBA sezon işiyle
  AYNI kilidi paylaşır (`nba_season_sync.is_running()` bu turu da gösterir); PBP işçisi (`api/pbp_sync.py`) ikisinde de
  maçlar arasında bekler.
- Sezon başı davranışı: normal sezon geç başlar, Base tablosu boşken tur "no games yet" notuyla BAŞARILI kaydedilir, dosya
  yazılmaz. Havuz koruması SEZON-GÖRELİ (sabit oyuncu/maç eşiği yok): yayındaki dosyanın yarısının altına düşen tur
  (kısmi çekim) dosyayı değiştirmez; Base/Advanced/Usage tablolarından biri hiç gelmediyse tur hata verir.
- `GET /api/rankit/sync-health` → `providers.gleague_season` (son çalışma, satır sayısı, hata). Yönetici:
  `POST /api/admin/trigger-gleague-refresh`.
- `tests/test_gleague_season_sync.py`: 18 test (sunucu işi, ortak kilit, build orkestrasyonu, okuma yolu; ağ yok).

### Değişti
- G-League okuma yolu (`api/main.py` `_load_gleague_scores`, `_league_seasons`): önce volume (`season_data.SEASON_DIR`), sonra
  repo `data/` (`season_data.path`/`dirs`). Önbellek anahtarı (yol, mtime): sunucudaki iş dosyayı yenileyince kendiliğinden
  yeniden okunur, `cache_clear` gerekmez (`/api/admin/clear-cache` yine çalışır). Sezon listesi iki yerin birleşimi.
- `src/fetch_gleague.py`: veri klasörü `NBA_DATA_DIR` ile değiştirilebilir (tanımsızsa eskisi gibi repo `data/`).

### Düzeltildi
- Her açılışta basılan "EKSİK kritik data: gleague__2026-27__player_scores.parquet" uyarısı: dosya repoda değil sunucuda
  üretilir, kritik dosya listesinden çıkarıldı (2025-26 olan kaldı).

## v2.7.0 — 2026-12-12 (main'e çıktı)

### Eklendi
- **PBP / maç kaydı veri katmanı (bayrak KAPALI)** — plan `docs/plans/pbp-veri-katmani.md`. Yeni paket `src/pbp/`
  (`store`, `fetch`, `backfill`, `validate`, `derive`) ve Railway işçisi `api/pbp_sync.py`. Önce oyuncu/takım maç kaydı
  (1946+), sonra oyun olayı + rotasyon (1996-97+) güncel sezondan geriye; kaldığı yerden devam eder, çıktı volume'da
  (`season_data/pbp/`), repoya girmez. `PBP_BACKFILL=1` yoksa hiçbir şey çalışmaz; `PBP_BACKFILL_LIMIT=N` toplam N maçta
  durur (sync-health `limit_reached`). Hız ~0.8–1 sn/istek, 5→10→20→60 sn geri çekilme, 5 maç üst üste hata → 15 dk soğuma.
- `GET /api/rankit/sync-health` yanıtına `pbp` bölümü: durum, sezon bazında ilerleme, mutabakat (mismatch sayısı/yüzdesi),
  son hata, tahmini bitiş ve **volume disk kullanımı/boş alan** (bayrak kapalıyken de döner).
- `POST /api/admin/pbp/start` ve `/pause` (yönetici). İşçi `nba_season` günlük turu sürerken maçlar arasında bekler.
- Mutabakat: olaylardan oyuncu PTS/FGA/REB = kutu skoru; rotasyonda her an takım başına 5 oyuncu ve dakika ±1.
  `src/pbp/derive.py`: `lineup_stints`, `player_minutes` (türetmelerin iskeleti).
- 32 test (`tests/test_pbp_{validate,backfill,sync}.py`, sahte endpoint yanıtları; canlıya bağlı test yok).
- `docs/plans/pbp-veri-katmani.md` §9: uygulama durumu, ortam değişkenleri, ilk 50 maçlık deneme sırası, doğrulanmamış varsayımlar.
- `docs/plans/pbp-veri-katmani.md`: oyun olayı (1996+) + oyuncu/takım maç kaydı (1946+) veri katmanı planı. stats.nba.com bulut ortamından erişilemiyor (ölçüldü), geri doldurma Railway işçisinde.

## v2.6.3 — 2026-12-09 (main'e çıktı)

### Eklendi
- NCAA (Torvik, 828 oyuncu) ve EuroLeague (237 oyuncu) **2026-27** verisi: `data/ncaa__2026-27__player_scores.parquet`,
  `data/euroleague__2026-27__player_scores.parquet`. NCAA'da MIN_GP=10 kapısı sezon başında havuzu küçültüyor, sezon
  ilerledikçe büyür. G-League 2026-27 çekilemedi (stats.nba.com bu ortamdan zaman aşımı; normal sezon Aralık sonunda başlıyor).

### Değişti
- G-League/NCAA/EuroLeague sayfaları en yeni sezonla açılıyor (eskiden 2025-26'da kalıyordu, `LeaguePlayers.jsx`).
- `.gitignore`: lig skor dosyaları sezon bağımsız allowlist'te (`data/{lig}__*__player_scores.parquet`); startup kritik
  dosya listesine 2026-27 eklendi.

## v2.1.0 — 2026-12-06 (main'e çıktı)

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

### Düzeltildi (SPA)
- **Bilinmeyen `/api/*` yolları 200 + index.html dönüyordu** (frontend/dist varken SPA yedek
  rotası her şeyi yakalıyordu). Artık JSON 404; kaldırılan `/api/football/*` uçları da 404.
  Test: `tests/test_spa_static_paths.py`.

### Kaldırıldı
- **Futbol arketip bölümü backend'den kaldırıldı** (frontend tarafı `frontend` branch'inde;
  iki branch `main`'e BİRLİKTE çıkmalı, yoksa eski frontend olmayan uçları çağırır):
  `api/football_ws.py`, `api/main.py`'deki tüm `/api/football/*`, `/api/admin/football*`
  uçları (oyuncular, profil, çark oyunu, XI uyumu, kimya, h2h odaları, sezon simi, foto
  atfı/yerleşimi, sözlük geri bildirimi), `src/football/`, `config/football_*.py`,
  `data/football__*` skor/real-XI/affinity parquet'leri ve foto manifestleri, futbol testleri.
- `/api/leaderboard/me` artık yalnız `sport=basketball` kabul ediyor; `/api/rosters`
  futbol kadrosu kaydetmiyor; `/api/auth/me` `saved_roster_count` eski futbol satırlarını saymıyor.
- Admin › Data kaynak listesinden "Football · five leagues" satırı.

### Değişti
- RankIt futbol maç kataloğu için `src/football/fetch_fotmob.py` → `src/fetch_fotmob.py`
  taşındı (RankIt'e dokunulmadı; arketip oranlarını hesaplayan `derive()` çıkarıldı).
- DB'deki futbol tabloları (`football_h2h_*`, `football_photo_layout` vb.) ve eski
  `saved_rosters` futbol satırları SİLİNMEDİ — kullanıcı verisi, yalnız artık kullanılmıyor.
- `PRODUCT.md`: site basketbol-only, üç giriş (Basketball Analysis / Games / RankIt).
