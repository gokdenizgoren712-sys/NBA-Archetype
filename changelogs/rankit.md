# CHANGELOG — `rankit` branch (changelogs/rankit.md)

Kapsam: RankIt ürünü ve oyun/sıralama özellikleri

Bu dosya `rankit` branch'indeki güncelleme notlarını tutar (v2.1.0'da kökteki
CHANGELOG.md'den buraya taşındı; kökteki dosya artık `main`'in birleşik sürüm notları). Her commit, aynı notları
commit mesajında da taşır. `main`'e sürüm PR'ı açılırken "Yayınlanmamış" bölümü
yeni bir sürüm başlığına (tarih + sürüm) taşınır.

Format: her giriş **Eklendi / Değişti / Düzeltildi / Kaldırıldı** başlıkları altında.

## [Yayınlanmamış]

## v2.2.0 — 2026-12-07 (main'e çıktı)

### Eklendi
- Admin "Add a match": katalog kapsamı dışındaki tek bir maçı (ör. 2004-05 Rockets 81-80 Spurs, Throwback Thursday) ekleyen KALICI yol. `POST /api/rankit/admin/import-match` (`api/rankit_import.py`) + RankItSyncPanel'de form. Elle girilir ya da Sofascore olay kimliğiyle çekilir (elle alan sağlayıcının üstüne yazar); Sofascore yanıt vermezse 502 ve "elle gir" mesajı. `dry_run` hiçbir şey yazmaz, maçın İstanbul / Houston / New York'ta hangi tarihle görüneceğini döner.
- Kadro (oynayan oyuncular) girilirse POTM / respect açılır: kadro `rankit_match_lineup_players`'a, oyuncu kimliğiyle yazılır.
- `rankit_matches.date_only`: başlama saati bilinmeyen eski maçlar yalnız tarihle gösterilir. `starts_at` öğlen UTC'ye sabitlenir, arayüz UTC takvim gününü yazar; ABD akşam maçı Türkiye'de ertesi güne kaymaz, uydurma saat de çıkmaz. API maç nesnesine `date_only` alanı eklendi.
- Testler: `tests/test_rankit_import.py` (17), `frontend/tests/import-match-body.test.mjs`, `format-when.test.mjs` (saat dilimi).

### Düzeltildi
- POTM / respect seçicisi basketbol ve elle eklenen maçlarda hiç açılmıyordu (kök neden: arayüz yalnız FotMob `lineups`'ından oyuncu seçiyordu; kadro yoksa API sezon kadrosunu kabul ederken arayüz seçiciyi gizliyordu, üstelik sebebini söylemiyordu). `GET /matches/{id}` artık `players_state` (`lineup` / `roster` / `none`) ve oyuncularda `team_id` döner; arayüz kadro yoksa sezon kadrosundan seçtirir, hiç oyuncu yoksa nedenini yazar (boş ekran yok). Testler: `tests/test_rankit_potm_state.py`, `played-players.test.mjs`.
- Takım adıyla aranınca geçmiş maçlar çıkmıyordu. İki ayrı sebep:
  - Web "All {takım} matches" `match_sort=hottest` ile arıyordu. Isı yalnızca 20+ puanlı maçlarda dolu, geri kalanı NULL ve eşit; eşitlik `starts_at DESC` ile bozulduğu için en uzak gelecek maçlar başa geçip ilk 20'yi dolduruyordu. Eşitlikte artık şimdiye yakınlık (iki yanda da maç kalır); puanlı maçlar yine önde.
  - Takım ve oyuncu sayfası `ORDER BY starts_at DESC LIMIT 30` kullanıyordu: sezon fikstürü mayısa uzadığı için 30 satırın hepsi oynanmamış maçtı. `matches` artık SON OYNANANLAR (yeniden eskiye), yeni `upcoming_matches` SIRADAKİLER (canlı önde, yakından uzağa). Telefon ve web takım/oyuncu ekranına "Upcoming" bölümü eklendi.
  - Telefondaki varsayılan arama sıralaması (şimdiye yakınlık) zaten iki yanı da gösteriyordu; testle sabitlendi.
- Elle eklenen maç, senkronlu katalog varken aramada görünmezdi (`/search`, Home, Discover `provider IS NOT NULL` süzer). Import hiçbir zaman provider'ı boş bırakmaz: elle `manual`, Sofascore `sofascore`.


## v2.1.0 — 2026-12-06 (main'e çıktı)

### Eklendi
- `rankit` branch'i `main`'den (2a00b92, v2.3.0 sonrası) açıldı.
- Bu CHANGELOG.md dosyası eklendi.
- Ölçekleme planı taslağı: `frontend/src/rankit/product/scaling-plan.md` (20 referans telefon, boyut sınıfları, Faz 0–6; kod değişikliği yok).
- `rankit-tokens.css`: tek kaynaklı güvenli alan tokenları (`--ri-safe-*`).
- Yazı tokenları (`--ri-fs-*`, DESIGN.md'nin beş rolü), boşluk ve kabuk tokenları (`--ri-space-*`, `--ri-header-h`, `--ri-nav-h`).
- `scripts/rankit-zoom-check.cjs`: %100/%130 yazı ölçeğinde ekran görüntüsü + taşma raporu.
- `tests/css-units.mjs`: CSS boyut testlerini birimden bağımsız yapan yardımcı.

### Düzeltildi
- Mobil: header status bar ile, alt nav gesture bar ile çakışıyordu (Honor 600'de görüldü). `viewport-fit=cover` + kök `.rankit-app` güvenli alan payı; tam ekran katmanlar kendi payını alıyor.
- Mobil: bildirimler, raf ve üye sayfası status bar payı almıyordu.
- Mobil (%130 yazı): header marka satırı butonlara taşıyordu; Rank sheet başlığı kapatma butonunun altına giriyordu.

### Düzeltildi (CI)
- Site derlemesinde `viewport-fit=cover` vardı, CI `check-build.mjs site` kırmızıydı (site mobil
  Safari'de çentiğe taşmasın diye yasak). `index.html`'den çıkarıldı; mobil paketlere (sideload /
  store) `vite.config.js` mobileViewport eklentisi zaten ekliyor — üç kanal da kontrolden geçiyor.

### Değişti
- Android: sistem yazı boyutuna %130'a kadar uyuluyor, üstü sınırlanıyor (`MainActivity` textZoom).
- Mobil yazı boyutları px → rem (telefon stylesheet'leri + satır içi stiller, MatchCard hariç). %100'de görünüm birebir aynı, sistem yazı boyutu büyüyünce kutular da büyür.
- Ölçekleme planı kararlarla güncellendi (iOS var, Fold iç ekranı web'e yakın).
