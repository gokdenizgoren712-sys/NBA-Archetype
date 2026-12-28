# B2 — Çift sayım denetimi (2025-26)

|r| ≥ 0.8 metrik çiftleri ve tek metriğin noun skoru varyansındaki payı (bayrak: > 50%). Pay = Cov(w·p, S)/Var(S); ağırlık = imzadaki niyet. Korele çiftler etkin ağırlığı şişirir.

Şişme = pay/ağırlık (≥1.5 ve pay ≥0.30 → 'şişmiş'). Ters yönlü çift = ham metrikler birlikte hareket ederken imza biri için yüksek, diğeri için düşük değeri ödüllendiriyor (etki birbirini götürür; niyet kontrolü gerekir).

| Noun | En yüksek pay metrik | Pay | Ağırlığı | Şişme | Baskın (>%50) | Yüksek korele çift | Ters yönlü çift |
|---|---|---|---|---|---|---|---|
| Engine | TIME_OF_POSS | 0.17 | 0.14 | 1.21 |  | 7 | 0 |
| Ecosystem | AST_PCT | 0.19 | 0.20 | 0.95 |  | 7 | 0 |
| Hub | PASSES_MADE | 0.34 | 0.25 | 1.34 |  | 5 | 2 |
| Connector | SCREEN_ASSISTS | 0.18 | 0.20 | 0.91 |  | 3 | 0 |
| Creator | DRIVES | 0.32 | 0.22 | 1.44 |  | 5 | 3 |
| Anchor | BLK | 0.29 | 0.22 | 1.30 |  | 0 | 0 |
| Spacer | FG3_PCT | 0.35 | 0.28 | 1.26 |  | 1 | 0 |
| Finisher | FG_PCT | 0.30 | 0.18 | 1.68 ⚑ |  | 0 | 0 |
| Force | REB | 0.25 | 0.22 | 1.13 |  | 1 | 0 |
| Initiator | DIST_MILES | 0.27 | 0.18 | 1.51 |  | 2 | 1 |
| Stopper | STL | 0.42 | 0.29 | 1.45 |  | 1 | 0 |
| Rim Runner | FG_PCT | 0.29 | 0.22 | 1.34 |  | 0 | 0 |
| Heliocentric | USG_PCT | 0.39 | 0.38 | 1.03 |  | 2 | 0 |
| Pressure | FTA | 0.39 | 0.28 | 1.39 |  | 1 | 0 |
| Shotmaker | PULL_UP_PTS | 0.29 | 0.22 | 1.32 |  | 1 | 0 |
| Three-Level | PTS_ZONE_MIDRANGE | 0.36 | 0.33 | 1.08 |  | 0 | 0 |
| Scoring | PTS | 0.48 | 0.28 | 1.70 ⚑ |  | 1 | 0 |
| Speed | AVG_SPEED | 0.61 | 0.55 | 1.12 | ⚑ | 0 | 0 |
| All-Around | PTS | 0.22 | 0.20 | 1.09 |  | 0 | 0 |
| Gravity | AVGGRAVITYSCORE | 0.60 | 0.60 | 1.00 | ⚑ | 1 | 0 |
| Stretch | FG3A | 0.27 | 0.20 | 1.35 |  | 2 | 0 |
| Slashing | CUT_POSS_PCT | 0.60 | 0.55 | 1.09 | ⚑ | 0 | 0 |
| Pick-and-Roll | PNR_BH_POSS_PCT | 0.59 | 0.55 | 1.07 | ⚑ | 0 | 0 |
| 3-and-D | FG3_PCT | 0.24 | 0.18 | 1.36 |  | 3 | 0 |
| Playmaking | AST | 0.27 | 0.24 | 1.12 |  | 6 | 0 |

## Yüksek korelasyonlu çiftler

- **Engine:** USG_PCT–USG_TEAM_REL (+0.98), FGM–FGA (+0.97), TIME_OF_POSS–AST (+0.93), TIME_OF_POSS–DRIVES (+0.90), TIME_OF_POSS–FGA (+0.83), DRIVES–AST (+0.83), DRIVES–FGA (+0.80)
- **Ecosystem:** POTENTIAL_AST–AST (+0.98), AST–PASSES_MADE (+0.93), POTENTIAL_AST–PASSES_MADE (+0.93), PTS–PASSES_MADE (+0.84), POTENTIAL_AST–SECONDARY_AST (+0.83), SECONDARY_AST–PASSES_MADE (+0.82), SECONDARY_AST–AST (+0.82)
- **Hub:** POTENTIAL_AST–AST (+0.98), PASSES_MADE–AST (+0.93), PASSES_MADE–POTENTIAL_AST (+0.93), POTENTIAL_AST–DRIVES (-0.85), AST–DRIVES (-0.83)
- **Connector:** REB–DREB (+0.97), AST–PASSES_MADE (+0.93), REB–OREB (+0.82)
- **Creator:** DRIVES–DRIVE_FGA (+0.97), AST–TIME_OF_POSS (-0.93), DRIVES–TIME_OF_POSS (-0.90), DRIVE_FGA–TIME_OF_POSS (-0.87), DRIVES–AST (+0.83)
- **Spacer:** FG3A–FG3M (+0.98)
- **Force:** FTA–FGM (+0.84)
- **Initiator:** PASSES_MADE–TIME_OF_POSS (-0.92), DIST_MILES–PASSES_MADE (+0.88)
- **Stopper:** STL–DEFLECTIONS (+0.91)
- **Heliocentric:** FGA–FGM (+0.97), TIME_OF_POSS–FGA (+0.83)
- **Pressure:** FTA–FTM (+0.98)
- **Shotmaker:** FGM–PTS (+0.99)
- **Scoring:** PTS–FGA (+0.98)
- **Gravity:** AVGGRAVITYSCORE–AVGOFFBALLPERIMETERGRAVITYSCORE (+0.98)
- **Stretch:** PTS–FGM (+0.99), FG3A–FG3M (+0.98)
- **3-and-D:** FG3A–FG3M (+0.98), STL–DEFLECTIONS (+0.91), FG3_PCT–CATCH_SHOOT_FG3_PCT (+0.84)
- **Playmaking:** AST–POTENTIAL_AST (+0.98), AST–PASSES_MADE (+0.93), PASSES_MADE–POTENTIAL_AST (+0.93), SECONDARY_AST–POTENTIAL_AST (+0.83), PASSES_MADE–SECONDARY_AST (+0.82), AST–SECONDARY_AST (+0.82)
