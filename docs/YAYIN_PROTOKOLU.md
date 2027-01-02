# Yayın protokolü: `main`'e kod nasıl çıkar

2 Ocak 2027. Kod yazan iki kişi var: Gökdeniz ve Emir. `main`'e giren kod birkaç dakika içinde canlıya çıkar
(Railway). Bu yüzden `main`'e doğrudan push yok.

## Kısaca

kendi dalın → testler → PR → CI yeşil → ana oturum denetler ve birleştirir → canlı kontrol

## Roller

| Kim | Ne yapar |
|---|---|
| Emir ve oturumları | Kendi dalında çalışır, PR açar. Birleştirmez |
| Alan oturumları (games, fantasy, basketball, rankit, frontend, social) | Yalnız kendi dalına push eder, ana oturuma SHA ve test sonucu bildirir. PR açmaz |
| Ana oturum (Gökdeniz) | Denetler, dalları toplar, sürüm PR'ını açar, birleştirir, canlıyı kontrol eder. Ana oturum da PR'sız çıkmaz |

## Adımlar

1. **Başla.** Güncel `main`'i al, yeni dal aç (`emir-<konu>`; Claude'un açtığı `claude/...` dalı da olur). Bir dal = bir iş.
   Aynı dosyaya iki kişi dokunacaksa önce not panosuna yaz.
2. **Yaz.** Her commit "Güncelleme notları" taşır. Notlar `changelogs/<alan>.md` içinde "[Yayınlanmamış]" altına da girer.
   Sürüm numarası, kök `CHANGELOG.md` ve `About.jsx` girişini yalnız ana oturum yazar; iki sürüm böyle çakışmaz.
3. **Dene.** PR'dan önce:
   - `python -m pytest tests -q`
   - `cd frontend && node --test tests/*.test.mjs tests/*.test.js && npm run build`
   - Arayüz değiştiyse 1280 ve 390 px ekran görüntüsü.
   Kırmızı testi atlamak ya da gevşetmek yok.
4. **Güncelle.** `main` bu arada ilerlediyse dalına al, testleri yeniden koş.
5. **PR aç** (hedef `main`). Şunları yaz: ne değişti, nasıl denendi, neyi denemedin, canlıda neye bakılacak, geri alma notu.
6. **Denetim.** Ana oturum farkı okur, CI'nin dört işinin de yeşil olduğuna bakar. Düzeltme gerekirse PR'a yazar.
7. **Birleştirme ve sürüm.** Ana oturum birleştirir, sonra alan dallarını `main` ile günceller.
8. **Canlı kontrol.** Site açılıyor mu, `/api/health`, `/api/rankit/sync-health` ve değişen sayfa. Bitmeden yeni sürüm çıkmaz.

## Önce Gökdeniz'e sorulacaklar

- Arketip ağırlıkları, eşikler, genel puan, sıfat kuralları
- Veritabanında silme, sütun kaldırma ya da geri alınamayan değişiklik
- Giriş, yetki, admin rolleri
- Ödeme, abonelik, reklam
- Gizlilik metni, kullanım şartları, kullanıcı verisinin yeni bir yere gitmesi
- Yeni ücretli servis ya da yeni Railway değişkeni
- `big-games` dalı: iki oyun bitmeden `main`'e girmez

## Asla

- `main`'e doğrudan ya da zorla (force) push
- Başkasının dalının geçmişini değiştirmek
- Anahtar, parola, veritabanı adresi ya da kişisel veriyi depoya, PR'a veya nota yazmak. Bu depo herkese açıktır
- Anahtar yanlışlıkla gittiyse: silmek yetmez, önce anahtarı iptal et, sonra haber ver

## Canlı bozulursa

1. Yeni özellik durur. Son PR için GitHub'da **Revert** ile geri alma PR'ı açılır; ana oturum hemen birleştirir.
2. Ana oturuma ulaşılamıyorsa ve site kapalıysa Emir geri alma PR'ını CI yeşilken kendisi birleştirebilir; panoya yazar.
   Yalnız geri alma için geçerlidir, yeni düzeltme normal yoldan gelir.
3. Geri alma veritabanı değişikliğini geri getirmez. Böyle bir sürümde önce Gökdeniz'e sorulur.

## GitHub koruması (2 Ocak 2027'de açıldı)

`main koruması` kuralı, istisnasız herkese uygulanır: PR zorunlu, dalın güncel `main` üstünde olması zorunlu, dört CI işi
zorunlu (Backend tests / Frontend tests, builds, secret guard / Dependency advisories / Secret scan), force push ve silme
kapalı. Onay sayısı 0: GitHub kişiye kendi PR'ını onaylatmaz. Kimin birleştireceğini kural değil, bu belge belirler.
CI iş adı değişirse kuraldaki ad da değişmeli, yoksa hiçbir PR birleşemez.
