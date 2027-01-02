# CHANGELOG — `social` branch (changelogs/social.md)

Kapsam: Sosyal medya içerik verisi (Alp) — plan ve kararlar.

## [Yayınlanmamış]

### Eklendi
- Content Studio paylaşım kartı (PNG): her tabloda "Share image". Top 5 listesi ya da tek satır kartı; 1080×1350, 1080×1920 (Story/Reels, güvenli alanlı), 1080×1080; önizleme, düzenlenebilir başlık, isteğe bağlı RankIt ortak markası. Tarayıcıda çizilir (yazılar yüklendikten sonra), dış istek yok. Ortak markada iki işaret kendi renginde ve eşit boyda; aynı sütundaki ondalıklar tutarlı.
- Content Studio "Posts" sekmesi: gönderi takvimi (liste ve haftalık görünüm), durum, sorumlu, Instagram linki, site verisi bağlantısı, sonuç rakamları, takipçi kaydı. Yalnız admin; başkasının araya giren düzenlemesi ezilmez (409 + uyarı).
- CSV içe/dışa aktarma: ekibin Excel sütun başlıkları tanınır, kaydetmeden önce önizleme, aynı dosya ikinci kez yüklenince kayıt çoğalmaz, boş hücre mevcut değeri silmez (uydurma başlık yalnız yeni kayıtta, bilinmeyen format notun sonuna eklenir). "Tarih + Takipçi" dosyası takipçi kaydı olarak alınır; "Post" sütunu olmayan başka dosya reddedilir.
- Her tabloda ve paylaşım kartında "Create post": kaynak bilgisi dolu taslak.

## v2.7.3 — 2026-12-13 (main'e çıktı)

### Eklendi
- `docs/plans/social.md`: Alp için salt-okunur veri oturumu kararı ve admin Content Studio önerisi.
- `docs/plans/social.md`: Content Studio onaylandı; Pazar "Last week" ve Pazartesi fantasy haftalık tabloları eklendi, iş basketball + fantasy dallarına dağıtıldı.
