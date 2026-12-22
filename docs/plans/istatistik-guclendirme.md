# İstatistiksel güçlendirme planı (HQE "2K reytinglerini istatistikle yeniden kurdum" videosundan)

Kaynak: HQE, "I Rebuilt NBA 2K's Ratings Using Only Statistics" (youtu.be/E73M3LVGg58), 2026-12-22 transkriptten incelendi.
Gökdeniz'in isteği: hepsi planlansın, **arka planda veri işlememizi en çok güçlendirenden** başlansın.

## Sınırlar (değişmez — CLAUDE.md onaylı kararlar)
- Doğrulama Katman 1 (bileşen F1) + Katman 2 (kompozit Jaccard) AYNEN kalır. Bu plandaki ölçümler **ek rapor**dur; canlı formülü (imza ağırlıkları, eşikler, MIN_PRIMARY, overall_score 0.60/0.40) değiştiren her adım önce ölçüm + öneri olarak gelir, **Gökdeniz onayı olmadan canlıya girmez**.
- Persantil tabanı korunur; hardcode yok. Yeni NBA-only metrikler MODERN_ONLY_METRICS'e girer, fallback ligleri etkilemez.
- Ağır hesap (RAPM, xPts) `api/pbp_derive.py` türetme adımı olarak Railway'de koşar (ham pbp yalnız volume'da).

## Öncelik sırası (veri işleme gücüne katkıya göre)

### A — Doğruluk güvenceleri (her şeyin temeli; önce bunlar)
**A1. Değişmezlik (invariant) test paketi** — `tests/test_invariants.py`
- Monotonluk: sentetik oyuncunun imza metriklerinden biri `higher=True` yönünde iyileşince o noun skoru ve overall_score DÜŞMEMELİ (tersi de). Tüm 12 noun + modifier'lar, NBA modern + fallback imzalar.
- Ölçek değişmezliği: tüm ham metrikleri pozitif sabitle çarpmak persantilleri/skorları değiştirmemeli.
- Lig taşınabilirliği: aynı persantil profili NBA/NCAA/G-League/EuroLeague'de aynı (mevcut olmayan metrikler hariç) skoru vermeli.
- Pozisyon maskesi: NOUN_POSITION_MASK dışındaki pozisyon primary_arch alamaz; POSITION kısa kod değilse test kırılır.
- Kart/maaş: `cards.salary_for` overall persantilinde monoton (zaten iddia ediliyor, test yok).
- Çıktı: geçen/kalan tablo; kalan her vaka ayrı bulgu (düzeltme ayrı commit, onaylı kararsa öneri).

**A2. Sızıntı (leakage) denetimi**
- `engine.optimize_thresholds` 40 oyuncuda in-sample: leave-one-out / 5-fold ile **örneklem dışı F1 ve Jaccard** raporu (run_validation çıktısına iki sütun: in-sample vs out-of-sample). Fark büyükse eşikler aşırı uyumlu.
- Prospect (`src/prospect.py`) ve Comparables: her girdinin "o sezon bitiminde bilinen" veri olduğu denetimi. Prospect P5 backtest'i: draft yılına kadar olan veriyle grade → sonraki 3 sezon NBA BPM/dakika Spearman (mevcut 0.20 iddiası örneklem dışı mı?).
- Sezon içi (Aralık) tahminlerde sezon-sonu persantil kullanan yer var mı: build_season/score tablosu tarih kesimi.

**A3. Kanıt miktarı + büzme (shrinkage)**
- Her noun skoru için kanıt: dakika, ilgili deneme sayısı (FGA/3PA/FTA/pas/şut-bölgesi) → `evidence: low|med|high`.
- Az kanıtta persantili lig ortancasına doğru empirik Bayes büzme (k = metrik gürültüsünden), `*_raw` korunarak. Kart tarafındaki `UNRATED_PCT_CAP` ile tutarlı hale getir.
- Ölçüm: sezon ortası skorların sezon sonu skoru yordaması (büzmeli vs büzmesiz) — iyileşmiyorsa girmez.

### B — Yeni sinyal (PBP verisiyle)
**B1. Beklenen şut değeri (xPts) + Points over Expectation**
- `src/pbp/shots.py` üzerine: atış başına beklenen sayı = f(mesafe/altıgen bölge, subType, 2/3, sezon). Sızıntısız: lig tablosu rolling (önceki maçlar) ya da önceki sezon + sezon içi karışım.
- Oyuncu: xPts/şut, PoE/100 şut, şut zorluğu yükü, catch&shoot vs pull-up (subType'tan).
- Türetme adımı `F4_STEPS`'e "xpts"; uç `/api/history/shot-quality` (+ shot-map'e `xpts_diff`).
- Arketip etkisi: Shooter/Finisher/Shot Creator imzalarına **aday** metrik — önce F1 etkisi ölçülür, öneri Gökdeniz'e.

**B2. Çift sayım (multicollinearity) denetimi**
- Her noun imzasında metrik çiftleri korelasyonu (STL–DEFLECTIONS, AST–POTENTIAL_AST, PTS–USG…). |r| > 0.8 raporlanır; öneri: ağırlık bölüştürme ya da residual.
- Thybulle testi: tek metrik bir noun skorunun > %50'sini taşıyorsa bayrak.

**B3. RAPM (O/D)**
- `src/pbp/lineups.game_segments` 5v5 segment + sayı + possession var → oyuncu ±1 dizayn, ridge (λ CV), O ve D ayrı; geçen sezon RAPM'e doğru prior.
- `_all__rapm.parquet`, uç `/api/history/rapm?season&player`. 1996-97+ (rotation mismatch maçları hariç).

### C — Doğrulama ve ağırlıklandırma (B3'e bağlı)
**C1. Katman 3 (ek) doğrulama: etki yordaması** — bu sezonun arketip skorları + overall_score → sonraki sezon RAPM (non-negatif ridge, örneklem dışı). Hangi noun etkiyi yordar, hangisi yalnız stil; overall blend (0.60/0.40) alternatiflere karşı. **Rapor + öneri.**
**C2. Sezonlar arası Bayesian dengeleme** — önceki sezon(lar) prior, ağırlık = f(dakika, yaş, trend). Ölçüm: Aralık skorlarının sezon sonu + sonraki sezon yordaması; prospect yaş eğrisiyle tutarlı.

### D — Ürün katmanı (A–C'den sonra)
**D1. Primary Arch Rating** — OVR 40–99 + özellik notları (60 = ortanca rotasyon oyuncusu, 80 = p90, 99 = tepe; kanıt yoksa boş). Görüntüleme katmanı, skor motorunu değiştirmez; `cards.stat_of` ile hizalı.
**D2. Gerçeklik kontrolleri** — ~15 maddelik denetim listesi; sadece rapor, elle düzeltme yok.
**D3. Frontend** — özellik kartı + kanıt rozeti, shot map'te xPts farkı, RAPM sekmesi (Lab).
**D4. İçerik (Alp)** — "Primary Arch Rating vs 2K" reeli; 2K verisi toplanmaz, yalnız kamuya açık birkaç örnek elle, Gökdeniz onayıyla.

## Sıra ve sahip
| Sıra | İş | Oturum | Bağımlılık |
|---|---|---|---|
| 1 | A1 invariant testleri | Basketball | — |
| 2 | A2 sızıntı denetimi + örneklem dışı F1 | Basketball | — |
| 3 | B3 RAPM türetmesi | Basketball | — |
| 4 | B1 xPts / PoE | Basketball | — |
| 5 | A3 kanıt + büzme | Basketball | A1 |
| 6 | B2 çift sayım raporu | Basketball | — |
| 7 | C1 etki yordaması raporu | Basketball | B3 |
| 8 | C2 sezonlar arası dengeleme | Basketball | A3, C1 |
| 9 | D1 PA Rating + D2 gerçeklik kontrolleri | Basketball | A–C |
| 10 | D3 sayfalar | Frontend | ilgili uçlar canlıda |
| 11 | D4 içerik | Social (Alp, salt okuma) | D1 canlıda |

Her iş ayrı commit, "Güncelleme notları", yeni hata kodları errors.en/tr'de, tam pytest; sadece kendi dalına push, SHA bildir. Formülü değiştiren her öneri: önce ölçüm tablosu → dispatcher → Gökdeniz.

---

## Uygulama notları (Basketball oturumu, 2026-12-22)

### A1 — bitti (1b4e869)
`tests/test_invariants.py`, 236 test. Geçenler: bileşen monotonluğu (modern + fallback, her metrik × yön), imza ağırlıkları (toplam 1, pozitif), ölçek değişmezliği, lig taşınabilirliği (NBA/G-League/NCAA/EuroLeague aynı noun skoru), POSITION kısa kodu ve maske, overall'ın BPM ve noun monotonluğu, `salary_for`/`stat_of` monotonluğu. **Kırılan değişmezlik yok** (sentetik veride).
- **Bulgu A1-1 (veri artığı, formül değil):** repodaki 11 NBA sezon çıktısında (2013-14…2021-22, 2023-24, 2024-25) 27 oyuncunun POSITION'ı uzun-form ("Forward", "Guard-Forward"). Maskeli noun'larda 0.3× ceza uygulanmış olabilir. Güncel `build_score_table` bunu üretmiyor. Çözüm: o sezonların yeniden üretilmesi. Testte `xfail(strict=False)`.
- **Gözlem A1-2 (maske yumuşak):** NOUN_POSITION_MASK sert dışlama değil 0.3× ceza; "maske dışı pozisyon primary_arch olamaz" sentetik 240 oyuncuda tutuyor ama garanti değil (fallback geçişinde tüm noun'lar <0.3 olursa maskeli noun seçilebilir). Onaylı tasarım — sadece not.

### A2 — örneklem dışı doğrulama (rapor: docs/reports/a2-leakage-2025-26.md)
Araç: `python -m src.validation_report` (canlı skorlar `build_score_table`, 39 ground-truth oyuncu, 11 doğrulanabilir bileşen). Üç protokol: `subset` (optimizer'ın raporladığı: q 40 oyuncunun kuantili), `league` (bugünkü canlı: q subset'te öğrenilir, lig kuantili olarak uygulanır), `league_native` (q doğrudan lig kuantiline göre öğrenilir).

| Protokol | örneklem-içi F1 | LOO F1 | 5-fold F1 | Jaccard (in / LOO) |
|---|---|---|---|---|
| subset (rapor edilen) | 0.478 | 0.410 | 0.387 | 0.138 / 0.121 |
| league (CANLI) | 0.227 | 0.227 | 0.220 | 0.070 / 0.070 |
| league_native (öneri) | 0.374 | 0.358 | 0.325 | 0.084 / 0.083 |
| elle eşik (signatures, lig-kuantil protokolü) | 0.213 | | | 0.069 |

- **Bulgu A2-1 (aşırı uyum):** subset protokolünde örneklem-içi 0.478 → LOO 0.410 / 5-fold 0.387; ~0.07–0.09 F1 şişkin. n_true 2–7 olduğundan bileşen bazında varyans çok yüksek.
- **Bulgu A2-2 (ASIL SORUN — protokol uyumsuzluğu):** `optimize_thresholds` q'yu 40 elit oyuncunun skor kuantili olarak öğreniyor ve raporluyor, ama `learned_thresholds.json` canlıda `s.quantile(thr)` ile TÜM LİG kuantili olarak uygulanıyor. 40 oyuncu ligin en iyileri olduğundan aynı q çok farklı kesim veriyor: raporlanan 0.478 F1 canlıda 0.227. Ek: `run_validation.py` skorları ve persantilleri yalnız 40 oyuncu üzerinde hesaplıyor (`df[df.PLAYER_NAME.isin(gt)]` predict'ten ÖNCE), yani Katman 1/2 tablosu canlı persantil havuzunu kullanmıyor.
- **Öneri (Gökdeniz onayı gerek, UYGULANMADI):** eşiği lig kuantiline göre öğren (`league_native`): lig-kuantil protokolüde +0.13–0.15 makro F1 (0.227 → 0.374 örneklem-içi, 0.358 LOO). `learned_thresholds.json` yeniden üretilir; MIN_PRIMARY/imzalar/overall'a dokunmaz.
- **Gözlem A2-3 (ground truth küçük):** 39 oyuncu, bileşen başına 2–7 pozitif; negatifler "etiketlenmemiş = yok" varsayımı. Doğrulama gücü düşük; ölçümler yönü gösterir, kesin sayı değildir.
- **Prospect/Comparables sızıntı denetimi (statik):** (i) Comparables benzerliği yalnız giriş-sezonu 12-arketip vektörüne bakıyor; `peak_bpm`/outcome benzerliğe girmiyor → sızıntı yok. Ama **A2-4 sağ-sansür + hayatta kalma yanlılığı:** havuz `GP≥30` ve `min_seasons≥2` ile süzülüyor, hâlâ oynayan oyuncuların peak_bpm'i eksik → sonuç dağılımı iyimser. `groupby(PLAYER_NAME)` aynı isimli oyuncuları birleştirir (veri kalitesi). (ii) Prospect floor ağırlıkları (W_OBPM/PTS/PROD/SOS) P5 cetvelinde AYNI örneklemde ayarlanıp 0.14→0.20 raporlanmış: **A2-5 ayar örneklemi = rapor örneklemi** (holdout yok); 0.20 iyimser olabilir. Gerçek örneklem-dışı backtest (draft yılı → sonraki 3 sezon BPM/dk) geçmiş NCAA sezonları (Torvik) + draft listesi gerektirir; bu ortamda NCAA yalnız 2025-26/2026-27 var → **A2b olarak ayrı iş** (barttorvik.com ve basketball-reference.com izinli; veri çekimi sonra yapılabilir).
- **Sezon-içi (Aralık) sızıntı:** `build_score_table` persantilleri o anki lig tablosundan, eşik ölçeği lider-GP/82'den; sezon-sonu veri kullanılmıyor → sızıntı bulunmadı. (Playoff harmanı yalnız playoff dosyası varsa.)

### B3 — RAPM (401dc4a)
`src/pbp/rapm.py` + `derived.build_rapm` + `/api/history/rapm`. Hücum/savunma gözlemleri F3 dilimlerinden; y = 100 top başına sayı, ağırlık = tahmini top; oyuncu başına O sütunu (+1) ve D sütunu (+1, katsayı = yenen fazla sayı, raporda işareti çevrilir: D pozitif = iyi). Ridge, prior = geçen sezon RAPM'inin c katı (c ve λ oyun-bazlı 5-fold CV'de seçilir; prior yoksa c=0). Ev sahası modellenmez. Sentetik O/D geri kazanımı r≈0.86 (14 takım, 900 maç). Gerçek veride: `_rapm_meta.json` stats.<sezon>.{lam, prior_scale, r2}. Deploy sonrası ilk tam inşa ağır (obs dosyası olmayan sezonlarda dilimler yeniden hesaplanır). Sınırlar: ~1996-97 öncesi pbp/rotasyon yok → RAPM yok; mismatch maçları (done olmayanlar) dışarıda.

### B1 — xPts / PoE (bu commit)
`src/pbp/xpts.py`, F4 adımı `xpts`, `/api/history/shot-quality`, `/shot-quality/leaders`, shot-map `xpts_diff`. Leave-player-out büzülmüş hücre tablosu (M_CELL=20, M_PARENT=60, band=2 ft). Doğrulama: sentetik veride +15pp isabet artışı PoE/100'de +25 üstü, kalan oyuncular ortalaması ~0; Σpts≈Σxpts (<%4). **Sızıntı notu:** beklenti sezonun TÜM atışlarından (oyuncunun kendisi hariç) → betimleyici ölçü; ileriye dönük tahmin için kayan tablo ayrı iş. **Aday metrik:** Spacer/Shotmaker imzasına `poe_per100` veya `xpts_per_shot` eklemek canlı veriyle `python -m src.validation_report --candidate poe_per100 --nouns Spacer,Shotmaker --weight 0.15` ile ölçülür (Railway); sonuç Gökdeniz'e öneri olarak gider, imza değişmez.

## Devir notu (2026-12-22, Basketball oturumu)
Bitti: plan (9a0f8d7), A1 (1b4e869), A2 (ddfe201), B3 (401dc4a), B1 (aşağıdaki commit). Sırada (plan sırası): A3 kanıt + büzme, B2 çift sayım raporu, C1 etki yordaması (B3'e bağlı: gerçek RAPM canlıda dolunca), C2, D1/D2.
Canlıda doğrulanacaklar: RAPM CV R²/λ/süre; PBP subType gerçek değerleri (shot_group eşlemesi), xPts PoE dağılımı (lider listesinde mantıklı isimler mi), ilk tam inşa süresi.
Onay bekleyen ÖNERİ: eşiği lig kuantiline göre öğren (A2-2).
Bilinen kısıtlar: A2b (P5 örneklem-dışı backtest) için geçmiş NCAA + draft verisi gerek (Torvik/B-Ref allowlist'te). RAPM'de ev sahası yok. xPts'te savunucu mesafesi/şut saati yok.

### A3 — kanıt + büzme (ölçüm: docs/reports/a3-shrinkage.md)
- **Eklendi (gösterim, formül değil):** `evidence` sütunu (low/med/high; eşikler overall'daki 700/1400 dk × sezon oranı). `low` ⇔ overall_score hesaplanmadı.
- **Ölçüm:** t sezonu noun skorunu N/(N+k) ile lig ortasına büzüp t+1 sezonunun (≥1500 dk) aynı noun skorunu yordama; 12 ardışık sezon çifti × 12 noun. Az-kanıt (N<800 dk) grubunda r hiçbir çiftte iyileşmedi (k=250: Δr −0.005; k=2000: −0.025); havuzda ~0. MSE (kalibrasyonsuz) yalnız 2/12 çiftte iyileşti. Ham skor zaten kararlı (r≈0.81 az-kanıtta, 0.86 havuzda). **Karar: ek büzme GİRMEZ** (plan kuralı "iyileşmiyorsa girmez"); canlıda zaten overall'da 700–1400 dk kısmi güven büzmesi var. `UNRATED_PCT_CAP` ile tutarlılık: `evidence=low` kartta "unrated" ile aynı kümedir.
- **Sınır:** sezon-ortası → sezon-sonu yordaması (planın ilk önerdiği ölçüm) için sezon-içi anlık görüntüler gerekir, repoda yok; ardışık sezon yordaması vekil olarak kullanıldı.

### B2 — çift sayım denetimi (rapor: docs/reports/b2-collinearity-2025-26.md)
Sonuçlar (2025-26): tek metrik >%50 pay (baskın): Speed (AVG_SPEED 0.61), Gravity (0.60), Slashing (CUT_POSS_PCT 0.60), Pick-and-Roll (PNR_BH_POSS_PCT 0.59) — ağırlık da ≥0.55, yani tasarım gereği tek-metrik tanımlı modifier'lar, çift sayım değil. **Şişmiş (pay/ağırlık ≥1.5):** Scoring (PTS 0.48 pay vs 0.28 ağırlık = 1.70; PTS–FGA r=0.98), Finisher (FG_PCT 1.68). Sınırda: Initiator DIST_MILES 1.51, Stopper STL 1.45 (STL–DEFLECTIONS r=0.91), Creator DRIVES 1.44.
En sert çift sayımlar (|r|≥0.97): Spacer FG3A–FG3M (0.98), Pressure FTA–FTM (0.98), Shotmaker/Stretch FGM–PTS (0.99), Engine/Heliocentric FGM–FGA (0.97), Engine USG_PCT–USG_TEAM_REL (0.98), Ecosystem/Hub/Playmaking AST–POTENTIAL_AST (0.98), Connector REB–DREB (0.97), Gravity AVGGRAVITYSCORE–AVGOFFBALL… (0.98), Creator DRIVES–DRIVE_FGA (0.97).
**Ters yönlü çiftler (niyet kontrolü gerek):** Creator AST/DRIVES ödüllendirilip TIME_OF_POSS cezalandırılıyor ama ham r=+0.90/+0.93 → etki kısmen birbirini götürüyor; Initiator PASSES_MADE–TIME_OF_POSS (−0.92 imza-yönünde), Hub AST/POTENTIAL_AST yüksek iyi + DRIVES düşük iyi (−0.83/−0.85). "Pas veren, topa hükmetmeyen" tanımı bilinçli olabilir — ağırlıkları değiştirme ÖNERİSİ değil, kullanıcı niyet teyidi.
**Öneri (UYGULANMADI, onay gerekir):** korele çiftleri tek metriğe indir ya da ağırlığı böl (ör. FG3A/FG3M yerine FG3M + FG3_PCT; PTS/FGA yerine PTS + TS_PCT); en yüksek etkili 5 vaka: Scoring PTS, Finisher FG_PCT, Spacer FG3A–FG3M, Pressure FTA–FTM, Engine USG ikilisi. Her biri F1/Jaccard etkisiyle (validation_report) ölçülmeden canlıya girmemeli.

### Dispatcher ek işleri (A2 raporu sonrası, Gökdeniz onaylı)
- **A2-2 (c1b493b):** eşikler lig kuantiline göre öğrenildi; tablo `docs/reports/a2-2-esik-degisimi.md`. NBA 2025-26: 27 oyuncu (%4.6) primary_arch değişti. 2026-27 ve diğer ligler için girdi yalnız volume'da → `python -m src.threshold_diff --old <eski.json> --season 2026-27 --league <lig>`.
- **A1-1 — ENGELLİ:** 11 eski sezonun (2013-14…2024-25) `player_scores` dosyalarını yeniden üretmek için ham girdiler (`{sezon}__hist_merged/merged`) repoda yok (yalnız 2025-26 merged_bref var; diğerleri volume/stats.nba.com). Çıktıdaki sütunlar imza metriklerinin bir kısmını (AST_PCT, OREB_PCT, PCT_PTS_3PT…) taşımıyor → yerinde yeniden skorlama da mümkün değil. Sütunu elle düzeltmek skorları (maske cezası uzun-form yüzünden uygulanmış) düzeltmez, yanıltıcı olur → YAPILMADI, xfail kaldı. Etki küçük: 27 oyuncu-sezon, hepsi köşe oyuncu (medyan 8 maç); yalnız 2'sinde overall_score var (PJ Hairston 2015-16: 0.16, CJ Miles 2018-19: 0.29). Mevcut `build_score_table` bu durumu zaten düzgün işliyor (assign_pos5). Yeniden üretim, ham girdilerin olduğu ortamda (`src/fetch_historical.py` → `enrich_historical.py`) yapılmalı.
- **A2b — KISMEN:** draft listeleri (2010-2021) ve sezonluk B-Ref BPM/MP önbelleğe alındı, harness hazır ve sentetik testli. Torvik (barttorvik.com) bu ortamdan "Human Verification" sayfasıyla (HTTP 405) kapalı; bot doğrulamasını aşmaya çalışmadım. Torvik geçmiş sezon ham JSON'ları (`data/ncaa__torvik_raw__{yıl}.json`) Railway/yerelde çekilince `python -m src.prospect_backtest --from 2010 --to 2021 --split 2016` raporu üretir. Not: dispatcher "NBA BPM/dakika Spearman" dedi; burada ilk 3 sezon MP-ağırlıklı BPM + pick'ten bağımsız (partial) Spearman kullanıldı — grade'in draft sırasının ötesinde bilgi taşıyıp taşımadığını gösterir.

### A2-3 — kullanıcının gördüğü kural (ölçüm: docs/reports/a2-3-kullanici-kurali-2025-26.md)
- A2-2'deki "canlı protokol" yanlış etiketliydi: kullanıcıya yansıyan kural ham skor ≥ elle eşik (API active_modifiers, versatility) ve primary_arch için ham skor ≥ max(learned, 0.88); kuantil kuralı yalnız predict_components `positives`'inde (tabloya yazılmıyor). A2-2 kazancı (0.23→0.44) kullanıcıya yansımaz; "karma varyant" önerisi geri çekildi.
- Bugünkü gerçek kural: makro F1 0.245 (aktif mi, ham≥elle) / 0.217 (core→primary), Jaccard 0.078/0.087. Eşikleri HAM skorda öğrenince: örneklem-içi 0.499, LOO 0.397, 5-fold 0.375 F1; Jaccard 0.112/0.083/0.090 (örneklem dışı kazanç küçük). Elit-40 yanlılığı raporda (Engine/Shotmaker/3-and-D yukarı, Scoring/Creator/Rim Runner/Stretch aşağı). Canlı eşik/formül DEĞİŞMEDİ. Araç: `python -m src.live_rule_report`.

### C2 — sezonlar arası yumuşatma (ölçüm: docs/reports/c2-cross-season.md)
11 üçlü (t-1,t,t+1) × 12 noun, hedef ≥1500 dk. **Harman** (önceki sezon ağırlığı λ·N_{t-1}): λ=0.25 → Δρ +0.005 (SE 0.001; 10/11 üçlü), ΔMSE −0.0006 (11/11); λ=0.5 benzer; λ=1.0 kazanç yok. **Genç trend ekstrapolasyonu** (x_t+β·Δ): 0/11 üçlüde iyi, ρ −0.007…−0.047 → girmez, yaş-eğrisi "gençler yükselir" varsayımını bu veri desteklemiyor. **Karar önerisi:** harman istatistiksel olarak tutarlı ama pratikte ihmal edilebilir (ham ρ≈0.86; kazanç ~%0.6) → A3 kuralı gereği EKLENMEZ; ürün tarafı isterse yalnız göstermelik "3 sezonluk ortalama" olarak sunulabilir. Canlı skor değişmedi.
