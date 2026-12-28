# Primary Arch — Durum ve Yol Haritası (dispatcher)

Son güncelleme: 2026-12-08 · Sahibi: dispatcher oturumu ("Primary Arch Railway deployments").
Alan planları: `docs/plans/<alan>.md` (her alan oturumu kendi dosyasını günceller). Sürüm notları: kök `CHANGELOG.md`
ve `changelogs/<dal>.md`.

## Çalışma modeli

- **Dispatcher** plan yapar, işi alan oturumlarına dağıtır, tüm dalları birleştirip main'e sürüm çıkarır (onay sormadan).
- **Alan oturumları** yalnız kendi dalına push eder, PR açmaz, main'e merge etmez; her işten sonra dispatcher'a rapor verir.
- Railway `main`'i otomatik deploy eder. Her commit "Güncelleme notları" taşır; notlar ayrıca `changelogs/<dal>.md`
  `## [Yayınlanmamış]` altına yazılır. Her sürümde kök `CHANGELOG.md` + `frontend/src/pages/About.jsx` girişi.

| Oturum | Dal | Kapsam |
| --- | --- | --- |
| Games | `games` | Günlük oyunlar, çok oyunculu odalar (M0–M4), Predictions |
| Fantasy | `fantasy` | Fantasy League Assistant, fantasy araçları |
| Basketball | `basketball` | Arketip modeli, veri, sezon sync |
| Rankit | `rankit` | RankIt uygulaması (web + Android) |
| Frontend | `frontend` | Ortak arayüz/kabuk |
| Big Games | `big-games` (+ `big-games-dev`) | Franchise Roguelike + Kart Düellosu — başladı; planlayıcı Opus, işçi Sonnet |
| (beyin) | `beyin` | AvenoxBeyin ikinci beyin kurulumu |

## Yapılanlar (2026-12-06 → 12-08)

| Sürüm | PR | İçerik |
| --- | --- | --- |
| v2.6.2 | #31 | AvenoxBeyin 3.23.0 (ikinci beyin, tüm oturumlarda hook) |
| v2.6.1 | #30 | Oyun sayfaları kaymıyordu (kabuk `<main>` overflow) — düzeltildi |
| v2.6.0 | #29 | Predictions A (MVP/All-Star/All-NBA/ödüller) + kullanıcı listeleri (B+C), M0 odalar, M1 Chemistry Draft |
| v2.5.2 | #28 | Tüm oyunlarda gerçek PlayerCard |
| v2.5.1 | #27 | Paylaşılan fantasy ligi, Chemistry erken-sezon GP düzeltmesi |
| v2.5.0 | #26 | Deal or Dunk (Classic + Lineup), affinity özyineleme düzeltmesi |
| v2.4.0 | #25 | Chemistry, Daily Player, Fantasy League Assistant |
| v2.3.0 | #24 | Higher/Lower vb. |

Ayrıntı: `CHANGELOG.md`.

## Sıradaki sürüm: v2.6.3 (hazırlanıyor)

- `games`: M2 Higher/Lower Race, M3 Daily Player Duel, M4 Deal or Dunk Showdown; canlı QA düzeltmeleri (sol menü ikon +
  tek aktif öğe, breadcrumb, kartlarda sezon etiketi, masaüstü boş alanlar 1120px + yan paneller, mobil sekmeler,
  Chemistry havuz çeşitliliği, `{sezon}__team_standings.parquet` sync).
- `fantasy`: asistan yerleşimi (takımlar solda, sohbet sağda sabit; mobilde yüzen düğme + sheet).
- `beyin`: skill aynaları, günlük klasörlerinin `.gitignore`'a alınması, bu yol haritası.
- Deploy sonrası: Games, Race/Duel/Showdown'u canlı WS'te iki tarayıcıyla test eder.

## Açık işler

| Alan | İş | Durum |
| --- | --- | --- |
| Basketball | PBP backfill: 50 maçlık deneme yapıldı (rotation 50/50 ok, pbp 50/50 mutabakat uyuşmazlığı; ~12.5 KB/maç, 720 birim/saat) | Mismatch teşhisi + disk sıkıştırma dağıtıldı; LIMIT=50 kalır. Tam backfill ~0.5 GB → volume büyütülmeli |
| Basketball | Oyun olayı + oyuncu maç kaydı veri katmanı (`docs/plans/pbp-veri-katmani.md`): Railway işçisiyle geri doldurma, NBA Miner tarzı istatistiklerin temeli | 2026-12-12 başlıyor |
| Big Games | Franchise Roguelike + Kart Düellosu (plan: https://claude.ai/artifact/JY6BYUdKErpvKR1mjkNgGy) | **Başladı (2026-12-12)**: Opus planlayıcı + Sonnet işçi (`big-games-dev` → `big-games`); bitmeden main'e çıkmaz |
| Rankit | APK 0.7.2-alpha / 15 derlendi; siteye yükleme | Kullanıcıda |
| Not panosu | POTM notu | Alp onayı bekleniyor |
| Social | Alp için salt-okunur veri oturumu açıldı; admin Content Studio önerildi (`docs/plans/social.md`) | Gökdeniz onayı + Alp önceliği bekleniyor |
| Fantasy | `FA_TEST_ANTHROPIC_KEY` artık gerekmezse Console'dan silinebilir | Kullanıcıda |

## Kalıcı kararlar

- Maliyet: aylık ~2000 TL → global $40/ay tavan, günlük tavan = bütçe/15, kullanıcı başına 100 sohbet + 20 ekran görüntüsü.
- Fantasy asistanı: ekran görüntüsü Haiku 5.5, sohbet Sonnet 5.5 (effort low, prompt cache). Hesap deterministik, model açıklar.
- Anahtarlar: test anahtarı yalnız `FA_TEST_ANTHROPIC_KEY`; `ANTHROPIC_API_KEY` oturum geneline asla export edilmez;
  anahtarlar yazdırılmaz/commit edilmez. Üretim anahtarı Railway'de.
- Predictions: sabit GP eşiği yok; 65 maç kuralı kalan-maç projeksiyonu. Canlı sezon 2026-27; yerel veri 2025-26.
- Big Games kararları: Düello serbest havuz + maaş tavanı (paketler yalnız koleksiyonluk); Roguelike kart yaşlanması =
  gerçek sonraki sezon, yoksa yaş eğrisi; 2v2 sonra; uydurma takımlar + rozetler, Tarih modunda "Chicago '96", logo yok.
- AvenoxBeyin: hook yolları `/home/user/NBA-Archetype`'a bağlı (bulut oturumları); `daily/`, `receipts/`,
  `knowledge/v3/` git dışında; kalıcı bilgi `knowledge/` notlarında.
