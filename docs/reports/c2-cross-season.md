# C2 — Sezonlar arası yumuşatma ölçümü: t+1 sezonu yordama

11 ardışık sezon üçlüsü (t-1, t, t+1), 12 çekirdek noun. Δ = tahminci − ham x_t; **pozitif Δρ ve negatif ΔMSE = iyileşme**. Hedef ≥1500 dk. blend_λ: dakika-ağırlıklı harman (önceki sezon ağırlığı λ); trend_β: yalnız ≤24 yaş, x_t + β(x_t − x_t-1).

| Tahminci | Grup | ΔSpearman | SE | ΔMSE | ρ artan üçlü | MSE azalan üçlü |
|---|---|---|---|---|---|---|
| blend_0.25 | all | +0.0051 | 0.0007 | -0.00063 | 10/11 | 11/11 |
| blend_0.5 | all | +0.0043 | 0.0011 | -0.00063 | 10/11 | 10/11 |
| blend_1.0 | all | -0.0014 | 0.0015 | -0.00021 | 6/11 | 7/11 |
| trend_0.25 | all | -0.0072 | 0.0010 | +0.00058 | 0/11 | 0/11 |
| trend_0.5 | all | -0.0163 | 0.0018 | +0.00149 | 0/11 | 0/11 |
| blend_0.25 | has_prior | +0.0059 | 0.0008 | -0.00070 | 11/11 | 11/11 |
| blend_0.5 | has_prior | +0.0050 | 0.0012 | -0.00070 | 10/11 | 10/11 |
| blend_1.0 | has_prior | -0.0015 | 0.0017 | -0.00024 | 6/11 | 7/11 |
| trend_0.25 | has_prior | -0.0079 | 0.0011 | +0.00064 | 0/11 | 0/11 |
| trend_0.5 | has_prior | -0.0178 | 0.0019 | +0.00166 | 0/11 | 0/11 |
| blend_0.25 | young | +0.0044 | 0.0013 | -0.00047 | 10/11 | 9/11 |
| blend_0.5 | young | +0.0036 | 0.0018 | -0.00040 | 9/11 | 8/11 |
| blend_1.0 | young | -0.0006 | 0.0025 | +0.00006 | 4/11 | 6/11 |
| trend_0.25 | young | -0.0222 | 0.0029 | +0.00158 | 0/11 | 0/11 |
| trend_0.5 | young | -0.0468 | 0.0050 | +0.00409 | 0/11 | 0/11 |
