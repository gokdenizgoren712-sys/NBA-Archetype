# Arketip v2 — canlıya geçiş PLANI

Yalnız plan; kod yok, canlıda hiçbir şey değişmez. Kaynaklar: `docs/plans/arketip-v2.md` (prototip), `docs/reports/e1-arketip-v2-2025-26.md`, `docs/reports/arketip-v2-donemler.md` (dönem doğruluğu). Yeni gruplama = yayımlanan K=5 karışım (Ecosystem, Anchor, Engine, Spacer, Finisher önerisi; ad kararı Gökdeniz'in) + canlı 13 sıfat ("SIFAT + İSİM" tamlaması).

## 1. Bugünkü `primary_arch`'ı kullanan her yer

**Üretim (tek kaynak):** `src/score_compat.py` `_pick_arch` → `primary_arch` (+ `arch_overrides.json` onaylı düzeltmeleri, z-skor yeniden atama). Her `{sezon}__player_scores.parquet` içinde sütun olarak durur; aşağıdakilerin hepsi o sütunu okur.

| Yer | Dosya | Nasıl kullanıyor | v2'ye geçişte |
|---|---|---|---|
| Oyuncu kartı / profil | `api/main.py` (`/players`, `/players/{ad}/scores`, historical `/player/.../scores`; G-League, NCAA, EuroLeague uçları), `PlayerCard.jsx`, `PlayerProfile.jsx`, `Profile.jsx` | rozet + renk (`ARCH_COLORS`) + metin | ek alan, sonra etiket |
| Sıralama / liste filtresi | `/players?arch=`, `/historical/.../players?arch=`, G-League/NCAA/EuroLeague `arch=`; `_arch_options` (satır ~1332) | `df["primary_arch"] == arch` | filtre değerleri değişir (12 → 5 + sıfat) |
| Explore haritası | `Explore.jsx` | filtre, renk, "en yakın" | 12 renk → 5 renk |
| Karşılaştırma | `Compare.jsx` | rozet | etiket |
| Lineup / duo uyumu | `src/score_compat.py` `_duo_role_score` (satır 574), `_lineup_role_score` (709), `top_lineup_combos` (809), `top_lineup_combos_positional` (1047, 1080); `Lineups.jsx`, `LineupGame.jsx`; `src/affinity.py`, `src/run_affinity.py`; `config/roles.py AFFINITY_MATRIX` | **12×12 arketip-arketip uyum matrisi** (duo skorunun %30'u) | bkz. §3 |
| Tahminler | `src/predictions.py` | rozet metni + `primary_arch` NaN filtresi | etiket |
| Karşılaştırılabilirler | `src/comparables.py` | 12 boyutlu `score_*` vektörü (primary değil), `entry_arch` yalnız görüntü | `entry_arch` etiketi |
| Çok yönlülük | `src/versatility.py` | "aktif mi" booleanları + primary_arch alanı | alan |
| Fantasy | `src/fantasy/publish.py` (`PLAYER_ID → primary_arch` sözlüğü), `docs/plans/fantasy.md` | yayına giden rozet | etiket (sözleşme: ek alan) |
| İçerik Stüdyosu | `src/content/tables.py` (rozet sözlüğü), `api/content_studio.py` | tablolarda rozet | etiket |
| Arcade oyunları | `src/arcade/chemistry.py` (beşlide kaç farklı arketip, çekirdekle aynı arketip, uyum çiftleri, paylaşım metni "N/5 archetypes"), `cards.py`, `deal.py`, `draft.py`, `duel.py` (`class_group`, deste kuralları), `franchise.py`, `franchise_jokers.py`, `higher_lower.py`, `match.py`, `capspace.py`, `daily_player.py`; frontend `game/*`, `arcade/basketball/*`, `game/positions.js` (`ARCH_POSITIONS[primary_arch]`) | kart yüzü, **oyun kuralı** (çeşitlilik/uyum bonusu, deste sınıfı), pozisyon tahmini | **kural değişir**: bkz. §3 |
| Oyun içi anlık görüntüler | `duel.py SNAPSHOT_FIELDS` | kayıtlı kartta `primary_arch` | eski kayıt eski etiketle kalır |
| Doğrulama/rapor araçları | `validation_report.py`, `validate_ground_truth.py`, `reality_checks.py` ("tek noun'a yığılmıyor ≤%25", "GP≥20'nin primary_arch'ı var"), `threshold_diff.py`, `live_rule_report.py`, `export_excel.py`, `position_fallback*.py`, `defense_score*.py`, `gravity_*.py`, `pbp/common.py` | kontrol/rapor | `reality_checks` yeni gruplamaya uyarlanmalı (5 grup ≤%25 kuralı çalışmaz: grup payları %17-28) |
| Sözlük/yasal metinler | `Glossary.jsx`, `ContactDisclaimer.jsx`, `WelcomePage.jsx`, `PeoplePage.jsx` | arketip açıklamaları/örnekleri | metin güncellenir (EN/TR) |
| Tarihsel katalog | `enrich_historical.py`, `data/historical__labeled.parquet` | 1983+ boolean etiketler | v2 tarihsel veriye dönem doğrulamasından sonra |

Her yerin tam listesi için: `grep -rn primary_arch api src frontend/src config` (bu plan tarihinde ~55 dosya, 31 yer yalnız `api/main.py`'de).

## 2. Aşamalar

**Aşama 0 — veri (kod yok):** eski sezon ham tabloları gelsin (§4); K=5 uzayı havuzlu sezonlarla yeniden öğrenilmeden önce karar verilmesi gerekir (bkz. §6).

**Aşama 1 — ek alan (etiket DEĞİŞMEZ):** `/players` ve oyuncu skorlarına yan yana ek alanlar: `group_v2` (baskın grup), `group_v2_mix` (5 grup payı), `group_v2_adjectives` (≤2), `group_v2_name` ("SIFAT + İSİM" ya da yalın isim), `group_v2_hybrid` (2. grup >%30), `group_v2_confidence` (dönem/dakika). Bayrak `ARCHETYPE_V2_ENABLED` varsayılan KAPALI (savunma puanı ve yedek pozisyonla aynı kalıp: bayrak kapalıyken yeni sütun yok, yanıt birebir aynı; testle kilitli). Kart: mevcut `primary_arch` rozetinin ALTINA küçük "New grouping" satırı (İngilizce kullanıcı metni, i18n anahtarlı). Filtre/sıralama/Explore/lineup/oyunlar bu aşamada `primary_arch` ile çalışmaya devam eder. Bu aşamada ölçülecek: kullanıcı/gözle kontrol, karışımın kararlılığı (§5).

**Aşama 2 — filtre ve Explore'a seçenek:** liste filtresine "grouping: classic | new" anahtarı (varsayılan classic); Explore renk modu. `primary_arch` hâlâ canlı.

**Aşama 3 — asıl etiket:** `primary_arch` yerine v2 ismi (ya da `primary_arch` sütunu korunur, `arch_label` yeni alan olur; öneri: SÜTUN KORUNUR). Yani eski `primary_arch` 12-noun hesabı olarak yaşar (lineup/overall ona dayanıyor, §3), kullanıcıya görünen etiket `display_arch` olur. Böylece lineup/oyunlar bir seferde kırılmaz. Geri dönüş: bayrağı kapat.

**Aşama 4 — oyunlar ve lineup'ın v2'ye geçişi:** yalnız §3'teki ölçütler sağlanırsa; ayrı karar.

Her aşama ayrı sürüm, ayrı bayrak, ayrı geri alma.

## 3. overall ve lineup hesabı `primary_arch`'a nerede bağlı; geçişte değişir mi?

- **overall_score:** `primary_arch`'a BAĞLI DEĞİL. `overall = 0.60·comp_score + 0.40·BPM`; `comp_score` yalnız `score_*` (12 çekirdek noun skoru, persantil) ve evidence/GP ağırlığından gelir. `primary_arch` aynı skorlardan sonra seçilir (satır 311-362), overall'a girmez (kod: overall hesabı satır ~394-483, `primary_arch` yalnız 311-362 ve 493+). **Aşama 1-3'te overall DEĞİŞMEZ** (testle kilitlenecek: bayrak açık/kapalı overall birebir aynı, savunma puanı testindeki kalıp).
- **tier/sıralama:** overall'dan türer, aynı sebeple değişmez.
- **Duo/lineup uyumu:** iki katman: (a) 11 boyutlu rol vektörü `rv` = `score_*`'dan (primary'ye bağlı değil: coverage %40 + complement %30); (b) **affinity %30**: `get_affinity(arch1, arch2)` = 12×12 `config/roles.AFFINITY_MATRIX` (elle) ya da 2025-26 için ampirik matris (`data/2025-26__affinity_matrix.parquet`), anahtar `primary_arch`. `_lineup_role_score` ve `top_lineup_combos*` de arketip-indeksli. Yani **lineup skorunun yaklaşık %30'u primary_arch'a bağlı**. Etiketi (Aşama 3) görünür etiket yapıp hesabı 12-noun `primary_arch`'tan sürdürürsek lineup DEĞİŞMEZ. v2'ye gerçek geçiş için 5×5 (ya da karışım ağırlıklı) yeni uyum matrisi gerekir; bu bir YENİ MODEL, geçiş değil.
- **Kanıt eksikliği:** E1 raporu: lineup NET (örneklem dışı, takım-gruplu CV, n=333) karışım R²≈−0.04, bugünkü primary sayımı ≈−0.01, `score_*` toplamı +0.07 → yeni gruplama lineup'ı İYİLEŞTİRMİYOR. Bu yüzden lineup/oyun hesabını v2'ye bağlamak için gerekçe yok; öneri: lineup'ı `primary_arch` (12) ile sürdür.
- **Arcade:** `chemistry.py` ("5 farklı arketip" çeşitlilik kuralı, çekirdekle aynı arketip cezası/bonusu, `get_affinity` çiftleri), `duel.py` `class_group`, `positions.js` `ARCH_POSITIONS` doğrudan 12 noun adına bağlı; 5 gruba geçiş oyun dengesini/kuralları değiştirir (oynanmış oyunlar, günlük oyunlar, paylaşım metni "N/5 archetypes"). Aşama 3'te bunlar 12-noun `primary_arch` ile KALIR; kartın yüzündeki etiket yeni olabilir ama kural eski adı kullanır. Kullanıcıya iki farklı ad göstermemek için karar gerekir (§6).
- **Karşılaştırılabilirler** (`comparables.py`): 12 boyutlu `score_*` kosinüsü, primary'ye bağlı değil → değişmez.
- **Tahmini Gravity, savunma puanı, yedek pozisyon:** primary_arch'ı değiştirmezler (bayrak kilidi testleri var). **Yedek pozisyon kuralı açılırsa** POSITION → `NOUN_POSITION_MASK` → `primary_arch` değişir (2026-27: 43 oyuncunun arketipi); v2 geçişi bundan bağımsız ama ikisi aynı sürümde ölçülmemeli.

## 4. Eski sezon ham verisi gelince: doğrulama ve geçiş ölçütü

Ham tablolar (2013-14…2024-25, `season_data/raw_history/`, 192 istek) onaylandı. Geldikten sonra, TEK model + aktarım (dönem başına ayrı model yok):
1. **Tamlık:** her sezon için `manifest.json` ok/empty/missing_columns; boş çıkan uç noktalar (ör. 2013-14 Hustle/Synergy) için o sezonun özellik kümesi `arketip-v2-donemler` tablosundaki daha küçük küme (35/17 özellik) kullanır; güven alanı buna bağlı.
2. **Gerçek dönem kayması doğrulaması** (bugün yalnız yapay): aynı oyuncu 2013-14'te tam özellikle bulunan grup vs 17-özellikli tahmin; baskın grup uyumu ≥ %85 (dönem raporundaki 1996+ sınırı).
3. **Sezonlar arası tutarlılık** (`run_multi`): K=5 her sezonda seçilen K'ya eşit mi (`K_equals_5_share`), ardışık sezon kararlılığı (`consecutive_stability`), grup payları kayması (şekil kayması: Spacer boş/dolu), profil eşleşmesi (`profile_match_to_pooled`).
4. **Aynı oyuncunun ardışık sezon tutarlılığı:** 2 ardışık sezonda ≥700 dakika oynayan oyuncuların baskın grubu aynı olma oranı (referans: bugünkü `primary_arch` için aynı sayı; v2 daha kötü olmamalı).
5. **Sıfat kararlılığı:** sıfatların sezonlar arası sürekliliği (bugün doğrulanmadı, bkz. arketip-v2.md devir notu 3).
6. **Gravity:** yalnız Gravity listesi olan sezonlarda; eski sezonda sıfat adayı olmaz.
**Geçiş ölçütü (öneri, Gökdeniz onaylar):** (a) maddeler 2-4 sağlanır; (b) bootstrap baskın-grup tutarlılığı ≥ 0.69 (bugünkü ölçüm, tamlama %47.5 melez) altına düşmez; (c) hiçbir grup havuzun %10'undan az / %40'ından çok değil (şu an %17-28); (d) dönem güveni "tahmini" olan sezonlarda rozet gösterilir.

## 5. Sezon başında (az maç) grup oynaklığı için kural

Persantil sezon-içi sıra verdiği için ilk haftalarda küçük havuz + az dakika = oynak grup. Öneri:
- **Dakika/kanıt eşiği:** v2 grubu yalnız `evidence != low` (GP×MIN ≥ 700 × sezon oranı) oyuncuya verilir; altı: grup yok ("not enough minutes"), mevcut `primary_arch` davranışı aynı kalır.
- **Önceki sezonla harman:** sezonun ilk ~20 maçında (ya da ekip maçı <%25) karışım = dakika ağırlıklı (bu sezon, geçen sezon) harman; geçen sezon ağırlığı kanıt oranıyla doğrusal azalır, evidence=high olunca 0. Yeni gelenler (geçen sezonu yok) yalnız bu sezon, güven "med".
- **Histerezis:** baskın grup, yalnız yeni baskın payı eskisinden ≥0.10 fazla olunca değişsin (haftalık "grup değiştirdi" sıçramasını önler). Sıfat kararlı aralık: bootstrap ≥ %60 şartı + önceki gün aktifse eşik −0.05 (ayrı eşik, çıkış eşiği).
- **Havuz:** persantil havuzu sezon ortasında bile yalnız `evidence != low` oyuncular; dondurulmuş K=5 uzayı yeniden öğrenilmez (sezonlar arası sabit).
- **Gösterim:** ilk 20 maçta kartta "early season" notu (savunma puanındaki `early_season` ile aynı dil).
- Bu kuralların hepsi ölçülebilir: ham veri gelince eski sezonlarda ilk 20 maç anlık görüntüsü simüle edilir (maç kaydı `leaguegamelog` ile) — şimdilik tahmin, ölçülmedi.

## 6. Gökdeniz'in vermesi gereken kararlar

1. **Ad:** 5 grubun adları (öneri: Ecosystem, Anchor, Engine, Spacer, Finisher). 12 çekirdek nounla ad çakışması (Engine, Anchor, Spacer, Finisher, Ecosystem zaten çekirdek noun): kullanıcı aynı kelimeyi iki farklı anlamda görecek (örn. bugünkü "Finisher" ≠ v2 "Finisher"). Ya yeni adlar ya da eski 12'yi emekli etme kararı.
2. **Model:** NMF K=5 mı (öneri), AA mı? K=5 sabit mi, yoksa eski sezon verisiyle yeniden K seçilsin mi?
3. **Eski 12 noun ne olur:** (a) iç hesap olarak kalır (lineup/oyunlar/affinity ona dayalı; önerim), kullanıcıya görünen etiket v2; ya da (b) tamamen emekli (lineup affinity ve oyun kuralları yeniden yazılır, E1'de bunu haklı çıkaran kanıt yok).
4. **Kullanıcıya iki gruplama gösterilsin mi** (bir süre yan yana: "Engine (classic) / Ecosystem (new)") ve ne kadar süre?
5. **Oyunlar:** chemistry/duel/draft kuralları 5 gruba mı geçsin yoksa 12 noun ile mi kalsın (oyun dengesi, oynanmış kayıtlar, günlük oyun sürekliliği).
6. **Tarihsel katalog (1983+):** v2 yalnız 1996+ mı (özellik kapsamı), 1983-96 'tahmini' rozetiyle mi?
7. **Sıfat kapsamı:** karta 13 sıfat mı (hesaplanabilirlik dönemine göre değişir: 1996+ için yalnız 3 tam), yoksa yalnız son sezon/2015+ için mi sıfat?
8. **Hibrit (2. grup >%30)** gösterimi (%47.5 oyuncu): "Ecosystem / Engine" mı yoksa yalnız baskın ad mı.
9. **Geçiş ölçütü** (§4): bu eşikler uygun mu?
10. **Yedek pozisyon kuralı** (onaylandı) ve v2 geçişinin aynı sürümde ölçülmemesi; sürüm sırası.

## 7. Ölçüm sonuçları (sunucu, 2013-14…2024-25 ham tablolar + 2025-26; v2.15.12-14; yeni ölçüm/eşik yok)

Ölçütler §4'teki gibi, gevşetilmedi. Kaynak: sync-health `raw_history.validation` (+ `?detail=era_analysis`, `?detail=era_players`).

| Ölçü | Sonuç | Ölçüt | Durum |
|---|---|---|---|
| Grup payları (her sezon) | hepsinde %10-40 | %10-40 | geçti |
| 2013+ (35 özellik) uyum | .913-.961 | ≥ .85 | geçti |
| 1996+ (17 özellik) uyum | .804-.890, ort .843; 13 sezonun 8'inde < .85 (2013-14…2017-18, 2019-20, 2020-21, 2021-22) | ≥ .85 | sınırda / geçmedi |
| Ardışık sezon aynı baskın grup | v2 .79, primary_arch (12) .62 | v2 daha kötü olmasın | geçti ama kıyas adil değil (5 sınıf) |
| Şansa göre düzeltilmiş (kappa) | v2 .728, primary 12 .565, primary→5 indirgenmiş .636 | — | v2 adil kıyasta da önde |
| Bootstrap baskın-grup tutarlılığı (tek sezon) | 13 sezonun 10'unda < .69; ort .669, en düşük .539 | ≥ .69 | geçmedi |
| Ortak uzay bootstrap (oyuncu-kümeli) | K=5 .636 · K=4 .686 · K=6 .555 · K=7 .519 | ≥ .69 | geçmedi (hiçbir K) |
| Ortak uzay, sezon dışarıda | .705 | ≥ .69 | geçti |
| Ortak uzay, ayrılmış kümede yeniden kurma kazancı (taban: ortalama) | .176 | — | zayıf |
| Ortak uzay vs bugünkü uzay | 2025-26'da baskın grubu **%39** değişiyor; kappa .718 (bugünkü .728) | — | ortak uzay bir şey kazandırmıyor |
| Pay farkı < .05 (belirsiz) | oyuncuların %21'i; ≥ .05'te uyum .917; belirsizde iki adlı etiketle (1996+) .938 | — | belirsizlik bu %21'de toplanıyor |
| Maç olayları (pbp) katkısı | −.003 | — | yol kapandı |
| Sıfat kararlılığı (ardışık, ikisi birden aynı) | bugünkü z-kuralı .41, histerezis .60, combo (yüzdelik+histerezis, All-Around ancak başka aday yoksa) .467; oyuncuların %48'i sıfatsız | — | zayıf |
| All-Around | yüzdelik sıralamasıyla .14 → .11 | — | seçim kuralıyla azalıyor, kaybolmuyor |

**Yorum (kısa):**
- Gruplar bir **eğilim** olarak sağlam (kappa şansın çok üstünde, sezonlar arası ve dönemler arası makul), ama **tek başına sert etiket olacak kadar sağlam değil**: bootstrap ölçütü hem tek sezonda hem ortak uzayda geçilmedi, ortak uzay da bunu düzeltmedi (K=4 bile .686).
- Belirsizlik rastgele değil, dar bir bölgede toplanıyor: pay farkı < .05 olan %21. Orada tek ad yerine iki adlı etiket yazmak 1996+ için uyumu .938'e çıkarıyor; net olanlarda uyum .917.
- Sıfatlar grup adından daha zayıf halka: en iyi seçim kuralıyla bile iki sıfat ardışık sezonda yalnız %47-60 aynı kalıyor, oyuncuların yarısı sıfatsız.
- Tanım ve eşikler (Gökdeniz'in canlı tanımları) bu ölçümlerde değiştirilmedi; ölçütler gevşetilmedi.

**Karar Gökdeniz'de; bu bölüm bir öneri taşımıyor.** §6'daki 8 (melez gösterimi) ve 7 (sıfat kapsamı) kararları bu sayılara göre yeniden okunmalı; geçiş ölçütü (§6/9) şu an iki satırda (tek sezon bootstrap, ortak uzay bootstrap) sağlanmıyor. Sonrası için bekleniyor.
