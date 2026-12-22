# A3 — Büzme (shrinkage) ölçümü: ertesi sezon skorunu yordama

12 ardışık sezon çifti, 12 çekirdek noun. Tahminci: t sezonu skoru (ham ya da N/(N+k) ile lig ortasına büzülmüş); hedef: t+1 sezonu aynı noun skoru (≥1500 dk). Fark = r(büzmeli) − r(ham); pozitif = iyileşme. 'Az kanıt' = N<800 dk.

Ek: `ΔMSE az-kanıt` = (büzmeli − ham skor − hedef)² ortalaması farkı, YENİDEN KALİBRASYONSUZ (negatif = büyüklük kalibrasyonu iyileşiyor; sıralama değil).

| k (dk) | Δr havuz | SE | Δr az-kanıt | SE | az-kanıtta r iyileşen çift | ΔMSE az-kanıt | MSE iyileşen çift |
|---|---|---|---|---|---|---|---|
| 250 | +0.0019 | 0.0006 | -0.0052 | 0.0013 | 0/12 | -0.00426 | 2/12 |
| 500 | +0.0007 | 0.0008 | -0.0111 | 0.0021 | 0/12 | -0.00204 | 2/12 |
| 1000 | -0.0024 | 0.0010 | -0.0184 | 0.0030 | 0/12 | +0.00295 | 0/12 |
| 2000 | -0.0075 | 0.0012 | -0.0252 | 0.0037 | 0/12 | +0.00915 | 0/12 |

Ham skorun ertesi sezonu yordaması: havuz r≈0.8555, az-kanıt r≈0.8093. En iyi k=250.

## Noun bazında (en iyi k)

| Noun | Δr havuz | Δr az-kanıt |
|---|---|---|
| Anchor | -0.0037 | -0.0084 |
| Connector | +0.0134 | -0.0202 |
| Creator | +0.0025 | +0.0053 |
| Ecosystem | +0.0070 | -0.0050 |
| Engine | -0.0009 | +0.0065 |
| Finisher | -0.0021 | -0.0004 |
| Force | +0.0029 | -0.0243 |
| Hub | -0.0025 | -0.0224 |
| Initiator | +0.0064 | +0.0039 |
| Rim Runner | -0.0024 | -0.0067 |
| Spacer | -0.0041 | +0.0108 |
| Stopper | +0.0059 | -0.0014 |
