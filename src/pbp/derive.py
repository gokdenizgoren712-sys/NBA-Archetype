# -*- coding: utf-8 -*-
"""Ham PBP/rotasyondan TÜRETİLEN küçük tablolar (repoya girebilecek boyutta).

Bugün: beşli dönemleri (stint). Sıradakiler plan §6'da (docs/plans/pbp-veri-katmani.md):
  * kazanma olasılığı modeli katsayıları   (olaylar: fark, kalan süre, top, periyot)
  * on/off, clutch, kapatan beşli          (stint + olaylar)
  * asist ağı, arketip katmanı             (olaylar + data/*__player_scores)
Her biri ayrı fonksiyon + ayrı test olarak eklenir; bu dosya iskelet.

Zaman birimi: rotasyondaki IN/OUT_TIME_REAL = maç başından beri 1/10 saniye.
"""
from __future__ import annotations

import pandas as pd

TENTHS_PER_MIN = 600.0
ON_COURT = 5


def lineup_stints(rotation: pd.DataFrame) -> pd.DataFrame:
    """Rotasyon giriş/çıkışlarından takım başına beşli dönemleri.

    Dönüş sütunları: GAME_ID, TEAM_ID, START, END (1/10 sn), PLAYERS (sıralı tuple),
    N_ON_COURT. Her ardışık aralıkta oyuncu kümesi değişince yeni dönem başlar;
    sıfır uzunluklu aralıklar atlanır. N_ON_COURT != 5 olan dönem rotasyon
    verisinde boşluk/çakışma demektir (validate.check_rotation bunu sayar).
    """
    cols = ["GAME_ID", "TEAM_ID", "START", "END", "PLAYERS", "N_ON_COURT"]
    if rotation is None or rotation.empty:
        return pd.DataFrame(columns=cols)
    rows = []
    for (gid, tid), g in rotation.dropna(subset=["IN_TIME_REAL", "OUT_TIME_REAL"]).groupby(["GAME_ID", "TEAM_ID"]):
        ins = g["IN_TIME_REAL"].to_numpy(dtype=float)
        outs = g["OUT_TIME_REAL"].to_numpy(dtype=float)
        pids = g["PERSON_ID"].to_numpy()
        points = sorted(set(ins) | set(outs))
        cur_set, cur_start = None, None
        for a, b in zip(points, points[1:]):
            if b <= a:
                continue
            on = tuple(sorted(int(p) for p, i, o in zip(pids, ins, outs) if i <= a < o))
            if on != cur_set:
                if cur_set is not None:
                    rows.append((gid, int(tid), cur_start, a, cur_set, len(cur_set)))
                cur_set, cur_start = on, a
        if cur_set is not None:
            rows.append((gid, int(tid), cur_start, points[-1], cur_set, len(cur_set)))
    return pd.DataFrame(rows, columns=cols)


def player_minutes(rotation: pd.DataFrame) -> pd.DataFrame:
    """Rotasyondan oyuncu başına dakika (GAME_ID, PERSON_ID, MIN). Kutu skoruyla kıyas için."""
    if rotation is None or rotation.empty:
        return pd.DataFrame(columns=["GAME_ID", "PERSON_ID", "MIN"])
    r = rotation.dropna(subset=["IN_TIME_REAL", "OUT_TIME_REAL"]).copy()
    r["MIN"] = (r["OUT_TIME_REAL"] - r["IN_TIME_REAL"]).clip(lower=0) / TENTHS_PER_MIN
    return r.groupby(["GAME_ID", "PERSON_ID"], as_index=False)["MIN"].sum()
