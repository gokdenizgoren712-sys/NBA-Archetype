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

## Bulgular (2025-26, 343 oyuncu ≥700 dk; ayrıntı: docs/reports/e1-arketip-v2-2025-26.md)
- **Süreklilik var, sert küme yok:** tutulan-hücre hatası K arttıkça sürekli düşüyor (dirsek yok) ama karışım kararlılığı K=3–5'ten sonra 0.6–0.7'ye düşüyor. Kararlılık+1-SE kuralı: tam model AA K=2 / GMM K=3 / NMF K=5; seçilen **NMF K=5** (dispatcher'ın ön denemesindeki k=5 ile uyumlu). Hücum-tek: K=4 (üçü de), savunma-tek: K=2–3 → **savunma metrikleri zayıf** (blok/çalma/deflection/contest/boy sayısal üretim; şema bilgisi yok), tek başına güvenilir savunma arketipi yok.
- **Adil olmayan not:** NMF'nin tutulan-hücre hatası AA/GMM'den düşük çıkıyor ama NMF yeniden kurmada oyuncu başına serbest ölçek kullanıyor (ek serbestlik). Karşılaştırma bu yüzden eşit koşullu değil; AA daha yorumlanabilir (arketip = gerçek oyuncu karışımı) ama K≥3'te kararlılığı düşük (0.74). Karar Gökdeniz/dispatcher'da.
- **5 arketip (NMF):** A1 yüksek kullanım/öz-yaratım (en yakın Ecosystem/Creator), A2 boya-post/ribaund büyük (Anchor/Hub), A3 top-taşıyıcı/hareketli kısa guard (Engine/Spacer arası), A4 köşe/spot-up şutör (Spacer), A5 boya bitirici/rim (Finisher/Rim Runner). Çok kaba: ince ayrım sıfat + melezle geliyor.
- **Tamlama:** oyuncuların %61'i sıfat alıyor, %47.5'i melez (2. arketip >%30), bootstrap'ta baskın arketip tutarlılığı ort. 0.69 (yani melezlerde isim oynak), 525 sıfat adayından 160'ı bootstrap kararlılığına takılıp düşürüldü. Gravity kapsamı havuzda %68 (AVGGRAVITYSCORE).
- **Lineup NET (örneklem dışı, takım-gruplu CV, n=333 beşli ≥40 dk):** karışım R²≈−0.04, bugünkü primary sayımı ≈−0.01, bugünkü score_* toplamı +0.07 → karışım bugünkü yapıyı İYİLEŞTİRMİYOR (hepsi ≈0: beşli NET bileşimle açıklanamıyor, kalite/gürültü baskın). Yeni arketipin "daha iyi uyum" kanıtı yok.
- **Sezonlar arası tutarlılık ölçülemedi** (repoda tek sezon ham girdi). Kod hazır: `python -m src.archetype_v2_report --seasons 2013-14:2025-26` (volume).
- 60 yerine 49 oyuncu tabloda (kalan isimler havuz dışı/sakat ya da pozisyon sınırı).

## İkinci tur (2026-12-22 12:55, dispatcher) — rapor §5b
- **Gravity eksikliği:** NBA.com GravityLeaders yalnız GP≥58 oyuncuları döndürüyor (veri olan en düşük GP 58, olmayan en yüksek 57; havuzda 0 istisna). Dakika/ID eşleşmesi değil, maç sayısı filtresi (Curry 43 maç). Doldurulamaz → tabloda "VERİ YOK: Gravity" (≠ "belirgin sapma yok").
- **Persantil tabanı:** `ADJ_MIN_PCT=0.75` varsayılan. 0 / 0.70 / 0.75 / 0.80: sıfat alan oyuncu %85 / 80 / 76 / 69. AD "Heliocentric" 0.70'te düşüyor, Curry "Pick-and-Roll" 0.70'te düşüyor; LeBron "Slashing" 0.80'de düşüyor.
- **Pick-and-Roll ikiye ayrıldı:** Pick-and-Roll (PNR_BH_POSS_PCT, top taşıyan) + Screener (screen_pm).
- **Savunma sıfatları:** Point-of-Attack (stl/deflection/charge) ve Hustle (loose ball/box-out) kararlı (bootstrap ≈%96); Rim Protecting kararsız (40 adaydan 13 kaldı, %54). Caruso "Point-of-Attack Hustle Engine".
- **Boy-kilo:** ağırlık 1.0→0.5→0 yapılınca kanat/forvetlerde Anchor payı 0.229→0.226→0.223: A2'ye kanat payı boydan değil post teması + ribaund + box-out'tan geliyor. Boy-kilo çıkarmak Durant/LeBron/MPJ/Gordon'u değiştirmiyor.
- **Bootstrap sıklığı** tabloda sütun (isim + her sıfat).

## Üçüncü tur (2026-12-22 13:04, Gökdeniz düzeltmesi) — sıfatlar CANLI özellikler
- `ADJECTIVES` kaldırıldı. Sıfat = canlı `MODIFIER_TAGS` (13 özellik: Heliocentric, Pressure, Shotmaker, Three-Level, Scoring, Speed, All-Around, Gravity, Stretch, Slashing, Pick-and-Roll, 3-and-D, Playmaking); puan = `player_scores` içindeki canlı `score_<modifier>` (tanım kopyalanmaz, pozisyon maskesi ve 'min' modu dahil). Tarz modeline girmez (testle kilitli). Canlı `score_Gravity` veri yokken nötr 0.50 doldurur; raporda NaN ('VERİ YOK').
- Seçim kuralı aynı (grup-içi z≥1.0, taban 0.75, grup tanımı elenir, bootstrap ≥%60, ≤2). Ek varyant: canlı `percentile_threshold` şartı ("aktif-eşikli") → tamlamadaki sıfat kartta görünen özelliklerin alt kümesi. Tabloda "Kartta görünen alt küme mi?" + aktif-eşikli varyant sütunu.
- 'min' modlu özellikler: All-Around'da 0.75 tabanı adayları 85→13'e düşürüyor (canlı eşik 0.45 → 85); Three-Level'da 67→39 (canlı eşik 42). Taban yerine sıfat başına canlı eşik daha doğru.
- Canlıda olmayan Screener/Point-of-Attack/Rim Protecting/Hustle ana tablodan çıktı, rapor §5c "öneri".
- 2. tur tamlama sütunu yan yana (`docs/reports/e1-r2-tamlama.json` kayıt).

## Devir notu
Prototip tamam (kod+test+rapor). Açık: (1) volume'da çok sezonlu koşu (sezonlar arası tutarlılık, Gravity sezon kapsamı); (2) model seçimi (NMF K=5 vs AA) ve ad kararı Gökdeniz'de; (3) tamlama sıfatlarının kararlılığı sezonlar arasında doğrulanmadı; (4) canlıya geçiş yok — §Geçiş listesi yalnız liste.

## Canlıya geçiş sırası (Gökdeniz, 2026-12-23)

**Karar:** bütün hazırlık bitmeden yeni gruplama canlıya ÇIKMAZ. Karar anı gelince dispatcher her şeyi baştan, sade dille anlatır (yapı nasıl çalışıyor,
kimin etiketi nasıl değişiyor, sonuçlar, riskler, verilecek kararlar); Gökdeniz ondan sonra karar verir, sonra canlıya çıkılır.

1. 2013-14…2024-25 ham verisi sunucuda toplanır (v2.15.11 işi; `sync-health` → `raw_history`).
2. Yapı gerçek eski sezonlarda sınanır, oyuncu tablosu yenilenir.
3. Geçiş planı hazırlanır: `docs/plans/arketip-v2-gecis.md` (Basketball).
4. Baştan anlatım + karar: grup adları (öneri: Engine, Force, Connector, Spacer, Finisher), eski sezonlar, geçiş biçimi.
5. Onaydan sonra: önce kartta bugünkü arketipin yanında, sonra asıl etiket.
