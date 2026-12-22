# Arketip v2 — veriden türeyen karışım arketipleri (E1)

**Karar (Gökdeniz, 2026-12-22 12:15, dispatcher aktarımı):** "Benim hazırladığım 40 oyunculuk liste artık ancient kaldı; modelin yapması gereken oyuncuları kendi içinde parçalayıp arketiplere yerleşimlerini görebilmek, elimizdeki yeni yapıyla beraber." → `TAGS.xlsx` artık HEDEF DEĞİL (eşik ayarlama işi kapandı; rol oyuncusu etiket seti gerekmiyor). Son çıktı "Gravity Engine" gibi **SIFAT + İSİM** tamlaması.
Kapsam: PROTOTİP + rapor. **Canlıda hiçbir şey değişmez** (primary_arch, score_*, eşikler, API aynen). Ad kararını Gökdeniz verir.

## Tasarım
1. **Tarz ≠ kalite.** Model girdisi yalnız "ne yapıyor" metrikleri: kullanım, şut türü/bölgesi payları, yaratım/pas, perde, kesme, post/boya teması, savunma işi, boy-kilo, hareket. Kalite (TS%, OFF/DEF/NET rating, PIE, BPM, xPts/PoE, RAPM) tarza GİRMEZ; "ne kadar iyi" ayrı sütunda gösterilir.
2. **Persantil tabanı** (proje ilkesi): her metrik sezon içi havuz persantiline çevrilir → sezonlar arası taşınabilir.
3. **Karışım modeli** (oyuncu = %60 X + %25 Y …): üç aday — arketipsel analiz (AA, simplex), NMF (çift kodlu), yumuşak GMM — AYNI kriterle karşılaştırılır; **K elle değil**: (a) tutulan-hücre yeniden kurma hatası (rastgele %10 hücre maskelenir, model dışındaki hücreyi tahmin eder), (b) bootstrap kararlılığı (arketipler Macar eşlemesiyle eşlenir, ortalama kosinüs + oyuncu-karışım korelasyonu). Seçim kuralı `select_k`: kararlılık ≥ eşik olan K'ler arasında hatası en düşüğün 1-SE içindeki EN KÜÇÜK K.
4. **Hücum ve savunma ayrı karışımlar** da denenir; savunma metrikleri (sayısal: blok/top çalma/deflection/contest/boy) şema/eşleşme bilgisi taşımaz → zayıfsa raporda açıkça yazılır.
5. **Çok sezon, SABİT arketipler:** `fit` havuzlanmış sezonlarla BİR KEZ öğrenir (volume'da `season_data`/data'daki `{sezon}__merged(_bref)` dosyaları, tracking 2013-14+), sonraki sezonlar `place()` ile yerleştirilir (arketip matrisi dondurulur). Repoda yalnız 2025-26 ham girdisi var → sezonlar arası tutarlılık burada ölçülemez; kod + sentetik çok-sezon testi hazır, rapor volume'da `python -m src.archetype_v2_report --seasons 2013-14:2025-26` ile üretilir.
6. **Tamlama:** İSİM = karışımdaki baskın arketip; SIFAT = oyuncuyu AYNI isimdeki oyunculardan ayıran grup-içi belirgin sapma (lig geneline göre değil); grubun zaten tanımı olan özellik sıfat olamaz; belirgin sapma yoksa yalın isim; 2. arketip > %30 → melez; en fazla 2 sıfat; sıfat bootstrap'ta/ardışık sezonda kararlı değilse verilmez. Sıfat adayları mevcut sözlükten (Gravity, Pressure, Heliocentric, Three-Level, Pick-and-Roll, Slashing, Stretch…); Gravity için AVGGRAVITYSCORE / AVGOFFBALLPERIMETERGRAVITYSCORE (doluluk + sezon raporda).
7. **Doğrulama (etiketsiz):** sezonlar arası tutarlılık (volume), lineup NET'i karışım vs bugünkü primary_arch (örneklem dışı, takım-gruplu CV), bootstrap kararlılığı.
8. **Geçiş etkisi listesi:** primary_arch/score_* kullanan yerler (yalnız liste, değişiklik yok) — rapor §Geçiş.

## Dosyalar
- `src/archetype_v2.py` — özellikler, 3 model, K seçimi, yerleştirme, tamlama.
- `src/archetype_v2_report.py` — rapor üretici → `docs/reports/e1-arketip-v2-*.{md,json}`.
- `tests/test_archetype_v2.py` — sentetik veride geri kazanım, kararlılık, çok sezon sabitliği, tamlama kuralları.

## Devir notu
(Bağlam dolarsa buraya durum yazılır.)
