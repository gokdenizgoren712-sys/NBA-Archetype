# Social — sosyal medya içerik verisi (Alp)

Son güncelleme: 2026-12-13 · Sahibi: Alp (sosyal medya) · Plan/yayın: dispatcher.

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
   - Durum: kapsam aşağıda; Gökdeniz onayı + Alp önceliklendirmesi sonrası `games`/`frontend`+`basketball`
     oturumlarına dağıtılacak. Alp'in sitede admin hesabı olmalı (`/admin/*` yalnız admin rolü).

## Content Studio — önerilen kapsam (MVP)

Yer: `/admin/content` (mevcut `/admin/data` veri tazeliği sayfasının yanında). Yalnız mevcut veriyi okur; yeni
dış istek atmaz, model/LLM çağrısı yok.

| # | Bölüm | İçerik | Çıktı |
|---|---|---|---|
| 1 | Dün gece | Maç skorları, oyun bazında en iyi performanslar (PTS/REB/AST, double-double, kariyer/sezon rekoru işareti) | Tablo + CSV |
| 2 | Oyuncu / takım sorgusu | Sezon (1983+) + lig seçimi, filtre (pozisyon, arketip, takım, min maç), sıralama, karşılaştırma | Tablo + CSV |
| 3 | Fantasy | Haftanın yükselenleri/düşenleri, waiver adayları, projeksiyon | Tablo + CSV |
| 4 | Predictions | MVP / All-Star / All-NBA / ödül merdivenleri ve günlük ▲/▼ | Tablo + CSV |
| 5 | Paylaşım kartı | Seçilen satırdan markalı (Primary Arch) görsel: oyuncu kartı, ikili karşılaştırma, top-5 listesi | PNG |
| 6 | Maç simülasyonu (sonra) | İki takım seç → sunucuda simülasyon (CPU, token değil) → kazanma %, baremler | Tablo + PNG |

Sonra (PBP veri katmanı tamamlanınca): "Bu maç izlenir mi?" puanı, Time Machine düelloları, Scorigami, clutch/beşli
istatistikleri Content Studio'ya eklenir.

## Alp'in tercihleri (not panosundan)

- PBP veri katmanından ilk istenen: **"Bu maç izlenir mi?"** puanı (2026-12-13).
- Büyük oyunlara öneri: **20$ challenge** modu (2026-12-13) — Big Games planlayıcısına iletilecek.
