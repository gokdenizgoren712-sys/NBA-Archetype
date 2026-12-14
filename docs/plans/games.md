# Games — durum ve plan

Dal: `games` (ana yol haritası: `docs/plans/ROADMAP.md`, bu dosya yalnız Games payı).
Son güncelleme: 2026-12-12.

## Yapılanlar

| Tarih | Commit / sürüm | İş |
|---|---|---|
| 12-07 | 6ec21f6 · v2.3.0 | Higher/Lower günlük oyunu + arcade altyapısı (`src/arcade/`, `api/arcade.py`) |
| 12-07 | 0eb82e2, 3eeb521 | Chemistry Puzzle (günlük); skor min-max normalize (en kötü=0, en iyi=100) |
| 12-07 | 19d887a | Daily Player (günün gizli oyuncusu) |
| 12-07 | 40f2b6a, a60d426 | Deal or Dunk (Classic + Lineup modu) |
| 12-08 | e720ac0 | Chemistry/Affinity soğuk istek donması düzeltildi (özyineleme + önbellek) |
| 12-08 | 617a3d1 · v2.5.2 | Oyunlarda gerçek PlayerCard (size/interactive/selected/disabled/hidden) |
| 12-08 | 80a0aa5 | M0 çok oyunculu oda altyapısı (REST + WS, lobi, yeniden bağlanma) |
| 12-08 | b1d9122 | M1 Chemistry Draft (yılan draft) |
| 12-08 | fe2405f | Predictions A: MVP Ladder, All-Star, All-NBA, Awards (veri destekli) |
| 12-08 | 8bed762 · v2.6.0 | Predictions B+C: kendi listelerin, paylaşım, topluluk konsensüsü |
| 12-08 | 333c62f | M2 Higher/Lower Race |
| 12-08 | e14694f | M3 Daily Player Duel |
| 12-08 | 5c32991 | M4 Deal or Dunk Showdown |
| 12-08 | 180c729 | QA turu: tek aktif menü öğesi + oyun başına ikon, breadcrumb, kart sezon etiketi, Chemistry çeşitlilik şartı, dead space, standings sync |
| 12-08 | 5b19a97 | origin/main (v2.6.1 kaydırma hotfix) alındı |

M2–M4 + QA turu v2.6.2'de çıkacak (dispatcher).

## Açık işler

| İş | Not |
|---|---|
| Canlı doğrulama (v2.6.3 sonrası yeni deploy) | Oda kalıcılığı: deploy sırasında açık odada bağlantı kopup geri gelmeli; misafir tek günlük oturum çerezi; Daily boy ipucu eski sezonlarda dolu mu |
| Modifier verisi 2013 öncesi yok | Tarihsel veride izleme/hustle yok → Daily "Modifier" ipucu eski oyuncularda "no data"; çözüm için box-score tabanlı proxy modifier gerekir |
| Misafir günlük tekrar oynama | Çerez + IP değiştiren (VPN) kararlı kişi hâlâ yeniden oynayabilir; kalıcı çözüm girişli oynatma |
| `/daily/start` ile taze 8 tahmin | Daily Player'da yeni oyun başlatma kısıtlanmadı (misafir kimliği Daily'ye uygulanmadı) |
| Çok-instance | Oda kalıcılığı tek süreç varsayar; yatay ölçekte oda durumu paylaşımlı olmaz |
| Predictions mine sürükle-bırak | Canlıda yeniden QA edilmedi |
| `2026-27__team_standings.parquet` | Günlük sync üretecek; yoksa sync özetinde `standings_error` |

## Son yapılanlar (v2.6.3 sonrası)

| Commit | İş |
|---|---|
| 4a5a437 | N1: Daily Player token tek kullanımlık nonce (`dp_nonces`) |
| 50efc03 | Oda kalıcılığı (`arcade_room_state`, açılışta geri yükleme) |
| be00dca | Online modlarda offline/reconnecting rozeti + 5 sn kalp atışı, pencere 180 sn |
| bc94be2 | Deal or Dunk misafir günlük tek oturum (imzalı çerez + IP tavanı) |
| (bu commit) | Daily boy verisi (B-Ref dizini) + önbellek ısıtma |

## Cap Space (12-13)
Günlük bütçe-beşli oyunu: 25 kart (5 maaş bandı × 5), serbest 5 seçim, Big Games motoruyla ev sahibine karşı 0–100. Motor dosyaları big-games'ten dosya düzeyinde alındı (cards/match/match_ai/capspace) ve burada değiştirilmez. Tahta ayrı süreçte hesaplanır + `capspace_days`'e yazılır. Ayrıntı: changelogs/games.md.

## Kararlar / kurallar

- Sabit GP eşiği yok; havuz/uygunluk persantil ve sezon-göreli.
- Gizli alan istemciye asla gönderilmez (oda görünümleri oyuncu-başına; rakipler yalnız renk ızgarası görür).
- Çok oyunculu oyunlar sunucu-otoriter; saat enjekte edilebilir, mesaj sınırı 30/10 sn/token.
- Lineup/duo için main'in lineup fix'i tercih edilir (çakışmada main kazanır).
- Kart sezonu yalnız oyun modunda (`interactive=false`); Players/Compare/Profil varsayılanı değişmez.
- Tüm kullanıcı-karşı metin İngilizce; commit Türkçe + "Güncelleme notları".
- Yalnız `games` dalında çalış; PR/main merge yok (sürümü dispatcher çıkarır).

## Önemli dosyalar

| Alan | Dosya |
|---|---|
| Oda motoru | `src/arcade/rooms.py`, `api/arcade_rooms.py` (WS `/api/arcade/ws/{kod}`) |
| Sürücüler | `src/arcade/{draft,hl_race,dp_duel,deal_showdown}.py` |
| Tek oyunculu oyunlar | `src/arcade/{higher_lower,chemistry,daily_player,deal}.py`, `api/arcade.py` |
| Predictions | `config/predictions.py`, `src/predictions.py`, `api/predictions.py`, `api/prediction_lists.py` |
| Sezon sync | `src/build_season.py`, `api/nba_season_sync.py` |
| Frontend | `frontend/src/pages/daily/*`, `components/PlayerCard.*`, `components/shell/{nav.js,Sidebar,MobileDrawer}` |
| Testler | `tests/test_arcade_*.py`, `tests/test_predictions.py`, `tests/test_prediction_lists.py`, `frontend/tests/{arcade,predictions}.test.mjs` |
| Changelog | `changelogs/games.md` |
