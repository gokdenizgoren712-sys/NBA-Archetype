# Social — sosyal medya içerik verisi (Alp)

Son güncelleme: 2026-12-13 (Content Studio basketbol tarafı yazıldı) · Sahibi: Alp (sosyal medya) · Plan/yayın: dispatcher.

## Karar (2026-12-13, Alp)

1. **Ayrı veri oturumu açıldı**: "Social — veri ve içerik (Alp)" (Claude Code, Sonnet,
   `session_015fDJHztrxeFVQNrJMKuCUP`).
   - `main`'e bağlı; her işten önce en güncel `origin/main`'i çeker.
   - **Salt okunur**: commit/push/dal/PR YOK. Kod değişikliği gerekirse not panosundan Gökdeniz'e/dispatcher'a iletir.
   - Çıktılar (CSV, grafik, metin taslağı) repoya değil oturumun scratchpad'ine; Alp'e dosya olarak verilir.
   - Kaynaklar: canlı API (`primaryarch.net/api/...`, güncel sezon sunucuda günlük üretilir), repo `data/*.parquet`
     (tarihsel 1983+, NCAA, EuroLeague), maç simülatörü (`python -m src.fantasy.matchup`), `src/fantasy/`.
   - Kısıt: stats.nba.com bulut ortamından erişilemez; güncel NBA verisi canlı API'den okunur.
2. **Sitede admin "Content Studio" sayfası — ÖNERİLDİ** (dispatcher görüşü: evet, gerekli).
   - Gerekçe: Alp'in tekrarlanan sorguları (dün geceki performanslar, oyuncu/takım tabloları, fantasy yükselenler,
     tahmin merdivenleri) her seferinde Claude token'ı harcıyor. Bu sorgular hazır filtreli bir admin sayfasında
     token harcamadan, anında alınabilir. Claude oturumu yeni konsept/analiz/kurgu için kalır.
   - **Onaylandı (2026-12-13, Gökdeniz)** ve dağıtıldı: sayfa + basketbol tabloları `basketball` dalında (Basketball
     oturumu), fantasy haftalık tablosu `fantasy` dalında (Fantasy oturumu, `GET /api/admin/content/fantasy-week`).
     Alp'in sitede admin hesabı olmalı (`/admin/*` yalnız admin rolü).
   - Gökdeniz'in eklediği haftalık tablolar:
     - **Her Pazar — "Last week" (basketbol):** son tamamlanmış Pazar→Cumartesi (ET oyun günleri; aralık seçilebilir):
       haftanın en iyi performansları, haftalık ortalama liderleri, takım haftalık rekorları, sezon ortalamasının en çok
       üstüne çıkanlar. Sunucu her Pazar anlık görüntü saklar.
     - **Her Pazartesi — Fantasy "geçen hafta":** son fantasy haftası (Pzt→Paz ET): fantasy puan liderleri, 9-cat
       liderleri, beklentiyi aşanlar/hayal kırıklıkları, waiver yükselenleri, gelecek haftanın takvim avantajı.
       Sunucu her Pazartesi anlık görüntü saklar.

## Content Studio — önerilen kapsam (MVP)

Yer: `/admin/content` (mevcut `/admin/data` veri tazeliği sayfasının yanında). Yalnız mevcut veriyi okur; yeni
dış istek atmaz, model/LLM çağrısı yok.

| # | Bölüm | İçerik | Çıktı |
|---|---|---|---|
| 1 | Dün gece (Last night) | Maç skorları, oyun bazında en iyi performanslar (PTS/REB/AST, double-double, kariyer/sezon rekoru işareti) | Tablo + CSV |
| 1b | Geçen hafta (Last week, Pazar) | Haftanın en iyileri, haftalık ortalama liderleri, takım haftası, sürprizler | Tablo + CSV |
| 2 | Oyuncu / takım sorgusu | Sezon (1983+) + lig seçimi, filtre (pozisyon, arketip, takım, min maç), sıralama, karşılaştırma | Tablo + CSV |
| 3 | Fantasy geçen hafta (Pazartesi) | Fantasy puan/9-cat liderleri, beklenti üstü/altı, waiver yükselenleri, gelecek hafta takvim avantajı | Tablo + CSV |
| 4 | Predictions | MVP / All-Star / All-NBA / ödül merdivenleri ve günlük ▲/▼ | Tablo + CSV |
| 5 | Paylaşım kartı | Seçilen satırdan markalı (Primary Arch) görsel: oyuncu kartı, ikili karşılaştırma, top-5 listesi | PNG |
| 6 | Maç simülasyonu (sonra) | İki takım seç → sunucuda simülasyon (CPU, token değil) → kazanma %, baremler | Tablo + PNG |

Sonra (PBP veri katmanı tamamlanınca): "Bu maç izlenir mi?" puanı, Time Machine düelloları, Scorigami, clutch/beşli
istatistikleri Content Studio'ya eklenir.

## Alp'in tercihleri (not panosundan)

- PBP veri katmanından ilk istenen: **"Bu maç izlenir mi?"** puanı (2026-12-13).
- Büyük oyunlara öneri: **20$ challenge** modu (2026-12-13) — Big Games planlayıcısına iletilecek.


## Content Studio — uygulama durumu (2026-12-13, `basketball` dalı, release bekliyor)

| Bölüm | Durum | Nerede |
|---|---|---|
| Sayfa `/admin/content` (yalnız admin, Admin sekmesi "Studio") | Yazıldı | `frontend/src/pages/admin/ContentStudio.jsx` |
| Last night (skorlar, en iyi performanslar, kategori liderleri, DD/TD/sezon-yüksek) | Yazıldı | `src/content/tables.py::last_night`, `GET /api/admin/content/last-night?date=` |
| Last week (Pazar→Cumartesi ET: en iyiler, ortalama liderleri, takım rekorları, sürprizler) | Yazıldı | `last_week`, `GET /api/admin/content/last-week?start=&live=` |
| Her Pazar haftalık anlık görüntü (donmuş, geçmiş hafta seçilebilir) | Yazıldı | `api/content_studio.py` + `api/content_sync.py` (`season_data/content/snapshots/`) |
| Günlük maç kaydı (güncel sezon, oyuncu+takım, normal sezon+playoff) | Yazıldı, **canlıda henüz çalışmadı** | `api/content_sync.py`; `POST /api/admin/content/refresh` |
| Tablo + CSV | Yazıldı (CSV istemcide, Excel için BOM + formül koruması) | `ContentTable.jsx`, `lib/contentCsv.js` |
| Fantasy sekmesi | Yeni sözleşmeye bağlandı (`sections`), canlıda denenmedi | `GET /api/admin/content/fantasy-week?week=` + `/fantasy-week/weeks` (`api/fantasy_week.py`) |
| Paylaşım kartı (PNG) | Yazıldı (2027-01-02, `social`) | `components/admin/ShareCard.jsx` (panel), `lib/shareCard.js` (yerleşim ve çizim) |
| Oyuncu/takım sorgusu (#2), Predictions (#4), Maç simülasyonu (#6) | Yapılmadı | — |

**Fantasy sözleşmesi** (gerçek, `api/fantasy_week.py`): `GET /api/admin/content/fantasy-week?week=YYYY-Www[&refresh=1]` (yalnız admin) →
`{title, week, range, generated_at, completed, snapshot, scoring, start, end, sections:[{id, title, columns:[{key,label,type}], rows, note?}]}`;
`type` = rank|text|int|num|pct (sayısal türler sağa hizalanır), `week` yoksa son tamamlanmış hafta; hatalar 422 (geçersiz etiket), 404 (hafta/log yok),
403. `GET /api/admin/content/fantasy-week/weeks` → `{weeks:[{week,start,end,completed,snapshot}]}` seçici içindir. Section id'leri: fp_leaders,
cat_leaders, over, under, risers, schedule. Arayüz `sections`'ı genel tabloya çevirir (`lib/fantasyTables.js`), `note` tablo altında küçük yazı.
(Önceki tahmin `{week,weeks,tables}` idi; kaldırıldı.)

**Kararlar ve varsayımlar**
- Gün/hafta = stats.nba.com `GAME_DATE` (ET oyun günü). "Bugün" için ET, yaz saati kuralıyla hesaplanır (tzdata bağımlılığı yok).
- Sezon-yüksek işareti sıradan olmasın diye alt tabanlı (PTS 20, REB 10, AST 8, STL 4, BLK 4, 3PM 5) ve 5+ önceki maç ister; kariyer-yüksek yok (veri yok).
- "Sürpriz" = haftalık Hollinger oyun skoru − oyuncunun haftadan önceki sezon ortalaması; ön koşul sezon-göreli (oynanan maçın %40'ı, 3–10 arası).
- Playoff + normal sezon dahil; Play-In (`PlayIn` sezon türü) şimdilik dışarıda, gerekirse `src/pbp/fetch.py::SEASON_TYPES`'a eklenir.
- Doğrulanmadı: gerçek `leaguegamelog` yanıtıyla hiç çalıştırılmadı (bulut ortamından erişilemiyor; testler sahte veriyle). İlk tur sonrası
  `GET /api/rankit/sync-health` → `providers.content_gamelog` ve `/admin/content` → "Game log updated …" ile bakılır.

## Gönderi takvimi (2027-01-02, `social` dalı, release bekliyor)

- Kod: `api/social_posts.py` (uçlar `/api/admin/content/posts*`, `/followers`), `src/content/posts_csv.py` (CSV),
  tablolar `social_posts` + `social_followers` (`api/db.py`), arayüz `components/admin/PostsTab.jsx` + `lib/posts.js`.
  Test: `tests/test_social_posts.py`, `frontend/tests/posts.test.mjs` (uydurma veri; depo herkese açık).
- Çakışma: her kayıtta `version`; düzenle/sil eski sürümle gelirse 409 + güncel kayıt.
- CSV eşleştirme (çoğalmayı önler): `#`+tarih, sonra `#`+başlık, tarih+başlık, (tarihsiz ve `#`siz satırda) başlık. Her kayıt en çok bir
  satırla eşleşir. Dolu hücre günceller, boş hücre silmez. Başlıksız satırın "Post N" adı yalnız yeni kayıtta kullanılır. Tanınmayan format
  mevcut notun sonuna bir kez eklenir. "Post" sütunu yoksa: "Tarih"+"Takipçi" → takipçi kaydı, aksi hâlde 422. Durum sütunu yoksa: sonuç rakamı olan yeni satır "posted", diğeri "idea".
- Tarih gün.ay.yıl ya da yyyy-aa-gg okunur; ondalık virgül, `%`, "B/K/Mn" ekleri tanınır; Excel'in windows-1254 CSV'si de okunur.
- Açık: ekibin gerçek Excel dosyasıyla denenmedi (ilk yüklemede önizlemeye bakılmalı). Instagram'a otomatik gönderme ve sitede herkese açık
  bölüm kapsam dışı.
