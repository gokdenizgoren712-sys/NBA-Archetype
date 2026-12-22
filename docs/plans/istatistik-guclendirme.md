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
