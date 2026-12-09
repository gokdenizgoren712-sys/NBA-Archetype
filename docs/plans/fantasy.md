# Fantasy League Assistant — durum ve plan

Son güncelleme: 2026-12-09 · Dal: `fantasy` · Ayrıntılı notlar: `changelogs/fantasy.md` · Önceki fantasy fazları (projeksiyon, draft,
canlı skor, simülatör): [`docs/FANTASY_PLAN.md`](../FANTASY_PLAN.md) (ana yol haritasına dokunulmadı).

## Yapılanlar

| Sürüm / commit | İçerik |
|---|---|
| v2.4.0 (main) | **Fantasy League Assistant**: gerçek (ESPN/Yahoo/Sleeper) lig için chatbot. Takım ekran görüntüsü → Haiku 5.5 ile yapılandırılmış JSON → isim eşleştirme (aksan/kısaltma/Jr.) → TASLAK → kullanıcı onayı → sohbet. Waiver sıralaması ve trade adayları deterministik; model yalnız seçer ve açıklar. Bütçe/kota sistemi. Frontend: `/basketball/fantasy/league-assistant`. |
| v2.5.0 | İlk GERÇEK API denemesi (`scripts/fa_live_smoke.py`). **Prompt caching düzeltmesi** (önceden hiç `cache_read` yoktu; lig bağlamı sistem bloğunun sonuna taşındı, canlıda 2. çağrıda 3201 token okuma). Güvenli hata logu (`llm.describe_error`: status + API type/message, anahtar maskeli). `stop_reason` uyarıları. Okunamayan ekran görüntüsü → `422 {code:"unreadable"}` ve kota sayılmaz. |
| v2.5.1 | **Paylaşılan lig**: üyelik (`fa_league_members`, owner/member), davet linki (12 karakter kod; yenile/iptal), ortak kadrolar ("updated … by X"), "This is my team" ÜYE başına (bir takım tek üyede), kişisel sohbet, üye olmayana 404, owner-only silme. İdempotent migration (`init_db`). Giriş sonrası dönüş: mevcut `?next=` mekanizması (`lib/safeNext.js`) + `?join=KOD`. |
| `05117be` | Asistan yerleşimi: sol takımlar/üyeler, sağda sabit sohbet paneli (≥1024px); dar ekranda yüzen düğme → tam ekran sheet. |
| v2.6.3 | **Takas motoru** (`src/fantasy_assistant/trades.py`): iki taraflı değerlendirme, kabul etiketi (likely/possible/long shot/unlikely), lopsided öneriler elenir, `evaluate_trade` / `find_trades` model araçları (tur ≤3). **Tek maç simülatörü** (`python -m src.fantasy.matchup`): B-Ref ORtg/DRtg/Pace + oyuncu projeksiyonu, 50.000 sim ~1 sn, rapor/JSON/Türkçe özet/4 PNG (`docs/matchup/`); takım katmanı backtest Brier 0.216 (yazı-tura 0.250), toplam MAE 14.8 (16.9). |

## Açık işler

- **Cuma (2026-12-11) NBA Kupa finali**: finalistler belli olunca tek komut — `python -m src.fantasy.matchup --home X --away Y --sims 50000 --neutral --as-of <tarih> --refresh-ratings --out "..." --questionable "..."`; o gün güncel ratings ve sakatlık listesi kontrol edilir.
- Maç simülatörü: oyuncu katmanı backtest edilemedi (geçmiş maç logu yok); sakatlıkta savunma etkisi modellenmedi; matplotlib yalnız grafikler için elle kurulur.
- Bilinen eksikler: mobilde yüzen "Ask assistant" düğmesi footer linklerinin bir kısmını örtüyor; mobil klavye (`visualViewport`)
  yalnız emülasyonda denendi, gerçek cihazda denenmedi; `FantasyLeagueAssistant.jsx` eslint `set-state-in-effect` hatası eskiden beri var.
- Takas eşikleri (STAR_EXP, ihtiyaç çarpanı 0.92–1.10, `ACCEPT_SCALE`, etiket sınırları) sezgisel — gerçek takas sonuçlarına karşı backtest yok.
- Sunucu tarafı kalıcı sohbet geçmişi yok (geçmiş istemcide, istek başına gönderilir); istenirse ayrı iş.
- Giriş yapılmamış kullanıcı için `?join=` akışı gerçek tarayıcıda uçtan uca denenmedi (birim testleri ve emülasyon var).

## Kararlar (değiştirme)

- Ekran görüntüsü: **Haiku 5.5**; eşleşme oranı < %70 ise AYNI görsel bir kez **Sonnet 5.5** ile yeniden denenir (kotaya tek istek sayılır). Görsel SAKLANMAZ.
- Sohbet: **Sonnet 5.5, effort `low`**, prompt cache (araçlar + sistem + lig bağlamı önekte). Araç turu en fazla 3; her API yanıtı faturalanır, yalnız ilki kota sayar; ek çağrılardan önce bütçe kapısı tekrar.
- Bütçe: **aylık $40 tavan** (%95'te durur), **günlük = bütçe/15**, **kullanıcı başı aylık 100 sohbet + 20 ekran görüntüsü** (env ile ayarlanır). Fiyatlar tek yerde: `src/fantasy_assistant/pricing.py`.
- **Hesap deterministik, model açıklar**: model yalnız aday/araç sonuçlarındaki oyuncu ve sayıları kullanır, yeni sayı üretmez.
- Paylaşılan lig: üye olmayan 404 (varlık sızdırılmaz); silme/davet yönetimi yalnız owner; sohbet ve takım seçimi KİŞİSEL; kota/bütçe soran kişiye.
- Takas: kabul edilemeyecek ("unlikely") öneri listelerde ÇIKMAZ; sıralama = bizim kazancımız × kabul olasılığı; yıldız primi (`STAR_EXP`) iki taraf için de.
- **Test anahtarı `FA_TEST_ANTHROPIC_KEY`**: asla yazdırma/loglama/commit; `echo`/`env`/`printenv` yok; varlığı yalnız `test -n "$FA_TEST_ANTHROPIC_KEY" && echo set`;
  `ANTHROPIC_API_KEY` oturum genelinde export EDİLMEZ, yalnız tek komut için: `ANTHROPIC_API_KEY="$FA_TEST_ANTHROPIC_KEY" python scripts/fa_live_smoke.py`. Canlı test bütçesi küçük (~$0.10).

## Önemli dosyalar

- Backend: `api/fantasy_assistant.py` (uçlar, üyelik, bağlam, araç döngüsü bağlantısı), `api/db.py` (`fa_*` tabloları + migration).
- Mantık: `src/fantasy_assistant/` — `llm.py` (Anthropic çağrıları, araç döngüsü, `describe_error`), `trades.py` (`TradeDesk`, kabul, araçlar), `candidates.py` (waiver + trade adayları), `matching.py` (isim eşleştirme), `budget.py`, `pricing.py`.
- Frontend: `frontend/src/pages/fantasy/FantasyLeagueAssistant.jsx`, `fantasy.css` (`.fa-*`), `frontend/src/lib/fantasyAssistant.js`, `frontend/tests/fantasy-assistant.test.mjs`.
- Testler: `tests/test_fantasy_assistant.py`; canlı duman testi: `scripts/fa_live_smoke.py`.
- Notlar: `changelogs/fantasy.md` (`## [Yayınlanmamış]`).
