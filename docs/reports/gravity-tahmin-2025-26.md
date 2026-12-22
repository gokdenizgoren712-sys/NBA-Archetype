# Gravity tahmini — 2025-26 (prototip, canlıya bağlı değil)

Listede 234/582 oyuncu; hedef = listedekiler arası persantil; canlı bileşik 0.6·AVGGRAVITY + 0.4·OFFBALL (hedef ile canlı score_Gravity korelasyonu 1.0); eşik 0.86 (gerçekte geçen 33 oyuncu).

## Doğrulama (oyuncu bazlı out-of-fold, 5-katlı ×5 tohum)

| Varyant | Hedef | Pearson | Spearman | Medyan |persantil hata| | Artık SD | Üst %20 ort. hata | Kalibrasyon eğimi |
|---|---|--:|--:|--:|--:|--:|--:|
| A (24 özellik) | AVGGRAVITYSCORE | 0.882 | 0.882 | 0.089 | 0.136 | -0.086 | 0.996 |
| A (24 özellik) | OFFBALL | 0.887 | 0.886 | 0.084 | 0.133 | -0.097 | 0.996 |
| B (28 özellik) | AVGGRAVITYSCORE | 0.887 | 0.888 | 0.089 | 0.133 | -0.087 | 0.993 |
| B (28 özellik) | OFFBALL | 0.892 | 0.893 | 0.09 | 0.13 | -0.093 | 0.992 |
| C (31 özellik) | AVGGRAVITYSCORE | 0.886 | 0.887 | 0.088 | 0.134 | -0.085 | 0.991 |
| C (31 özellik) | OFFBALL | 0.892 | 0.894 | 0.087 | 0.131 | -0.092 | 0.991 |

### Bileşik ve eşik (canlı Gravity eşiği)

| Varyant | Pearson | Medyan hata | Artık SD | Eşik doğruluğu | Kesinlik (precision) | Duyarlılık (recall) | Tahmin geçen | 3-and-D ile r (gerçek / tahmin) |
|---|--:|--:|--:|--:|--:|--:|--:|---|
| A | 0.887 | 0.083 | 0.132 | 0.902 | 0.75 | 0.455 | 20 | 0.552 / 0.57 |
| B | 0.893 | 0.088 | 0.129 | 0.906 | 0.72 | 0.545 | 25 | 0.552 / 0.599 |
| C | 0.892 | 0.091 | 0.13 | 0.91 | 0.731 | 0.576 | 26 | 0.552 / 0.597 |

Yanlış pozitif / negatif (eşik 0.86):

- **A** (mutlak eşik): FP ['Brandon Miller', 'Brice Sensabaugh', 'LaMelo Ball', 'Nickeil Alexander-Walker', 'Tre Johnson']; FN ['AJ Green', 'Brandon Ingram', 'Cade Cunningham', 'Cam Spencer', "De'Aaron Fox", 'DeMar DeRozan', 'Deni Avdija', 'Desmond Bane', 'James Harden', 'Kevin Durant', 'Kevin Huerter', 'Luke Kennard']
- **A** (sıra-tabanlı: tahminde en üst 33): kesinlik 0.727, duyarlılık 0.727; FP ['Brandon Miller', 'Brice Sensabaugh', 'Collin Gillespie', 'Derrick White', 'Isaiah Joe', 'LaMelo Ball', 'Max Christie', 'Nickeil Alexander-Walker', 'Tre Johnson']; FN ['AJ Green', 'Brandon Ingram', 'DeMar DeRozan', 'Deni Avdija', 'Kevin Durant', 'Kevin Huerter', 'Luke Kennard', 'Reed Sheppard', 'Victor Wembanyama']
- **B** (mutlak eşik): FP ['Brandon Miller', 'Collin Gillespie', 'Isaiah Joe', 'LaMelo Ball', 'Max Christie', 'Nickeil Alexander-Walker', 'Tre Johnson']; FN ['AJ Green', 'Brandon Ingram', 'Cade Cunningham', "De'Aaron Fox", 'DeMar DeRozan', 'Deni Avdija', 'Duncan Robinson', 'Jaylen Brown', 'Kevin Durant', 'Kevin Huerter', 'Luke Kennard', 'Reed Sheppard']
- **B** (sıra-tabanlı: tahminde en üst 33): kesinlik 0.667, duyarlılık 0.667; FP ['Brandon Miller', 'Brice Sensabaugh', 'Collin Gillespie', 'Derrick White', 'Isaiah Joe', 'Khris Middleton', 'LaMelo Ball', 'Max Christie', 'Nickeil Alexander-Walker', 'Payton Pritchard', 'Tre Johnson']; FN ['AJ Green', 'Brandon Ingram', 'Cade Cunningham', 'DeMar DeRozan', 'Deni Avdija', 'Kevin Durant', 'Kevin Huerter', 'Luke Kennard', 'Reed Sheppard', 'Tim Hardaway Jr.', 'Victor Wembanyama']
- **C** (mutlak eşik): FP ['Brandon Miller', 'Collin Gillespie', 'Isaiah Joe', 'LaMelo Ball', 'Max Christie', 'Nickeil Alexander-Walker', 'Tre Johnson']; FN ['AJ Green', 'Brandon Ingram', 'Cade Cunningham', "De'Aaron Fox", 'DeMar DeRozan', 'Deni Avdija', 'Jaylen Brown', 'Kevin Durant', 'Kevin Huerter', 'Luke Kennard', 'Reed Sheppard', 'Simone Fontecchio']
- **C** (sıra-tabanlı: tahminde en üst 33): kesinlik 0.667, duyarlılık 0.667; FP ['Brandon Miller', 'Brice Sensabaugh', 'Collin Gillespie', 'Collin Sexton', 'Derrick White', 'Isaiah Joe', 'LaMelo Ball', 'Max Christie', 'Nickeil Alexander-Walker', 'Payton Pritchard', 'Tre Johnson']; FN ['AJ Green', 'Brandon Ingram', 'Cade Cunningham', 'DeMar DeRozan', 'Deni Avdija', 'Kevin Durant', 'Kevin Huerter', 'Luke Kennard', 'Reed Sheppard', 'Tim Hardaway Jr.', 'Victor Wembanyama']

## Örnek oyuncular (A/B/C tahmini, %90 aralık, eşiği geçme olasılığı)

| Oyuncu | Listede | GP | Gerçek (varsa) | A | B | C |
|---|---|--:|---|---|---|---|
| Stephen Curry | hayır | 43 | — | 0.982 [0.764–1.0] P=0.821 | 0.988 [0.775–1.0] P=0.839 | 0.99 [0.777–1.0] P=0.843 |
| Anthony Davis | hayır | 20 | — | 0.451 [0.233–0.668] P=0.001 | 0.43 [0.217–0.643] P=0.0 | 0.425 [0.211–0.638] P=0.0 |
| Trae Young | hayır | 15 | — | 0.908 [0.691–1.0] P=0.643 | 0.94 [0.727–1.0] P=0.731 | 0.957 [0.743–1.0] P=0.772 |
| Darius Garland | hayır | 45 | — | 0.849 [0.631–1.0] P=0.467 | 0.87 [0.657–1.0] P=0.53 | 0.867 [0.654–1.0] P=0.522 |
| Jayson Tatum | hayır | 16 | — | 0.931 [0.713–1.0] P=0.703 | 0.872 [0.66–1.0] P=0.538 | 0.865 [0.652–1.0] P=0.516 |
| Kevin Durant | evet | 78 | 0.996 | 0.791 [0.573–1.0] P=0.3 | 0.813 [0.6–1.0] P=0.357 | 0.813 [0.6–1.0] P=0.359 |
| Jalen Brunson | evet | 74 | 0.926 | 0.883 [0.665–1.0] P=0.568 | 0.88 [0.667–1.0] P=0.561 | 0.874 [0.66–1.0] P=0.542 |

Listede olmayan 348 oyuncu: medyan GP 31.0, medyan dakika 15.2 (listedekilerde 24.9). Modele göre eşiği geçecek tahmin sayısı A/B/C: {'A': 18, 'B': 19, 'C': 18}.

## Sınırlamalar

- Hedef sezon-içi listedekiler arasındaki persantil; listede olmayanlar (az maç/sakat/düşük dakika) farklı kitle, model orada doğrulanmadı.
- Model ridge (tek sezon, n=234); belirsizlik OOF artık SD'sinden (normal varsayım).
- Üst uç yanlılığı: tahminler ortalamaya çekilir (üst %20'de ortalama hata negatif); mutlak eşikte duyarlılık düşer, sıra-tabanlı eşik bunu ayırır.
- 3-and-D ile korelasyon: gerçek Gravity r≈0.55, tahmin r≈0.57–0.60; eski proxy r=0.865 idi, yani tahmin 3-and-D'den bağımsız değil ama o ölçüde örtüşmüyor; yine de tahmin gerçekten biraz daha 3-and-D'ye benziyor (özellikle B/C: isabet ve sonuç metrikleri).
