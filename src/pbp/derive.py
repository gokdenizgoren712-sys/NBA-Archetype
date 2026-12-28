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

import numpy as np
import pandas as pd

TENTHS_PER_MIN = 600.0
ON_COURT = 5


def merge_overlaps(rotation: pd.DataFrame) -> pd.DataFrame:
    """Aynı oyuncunun çakışan/bitişik giriş-çıkış aralıklarını tek aralığa birleştirir.

    Kaynak bazı maçlarda (2023-24 Kasım–Aralık) bir takımın satırlarını çift/örtüşen verir: aynı anda 6-7 kişi sahada,
    rotasyon dakikası kutunun ~2 katı. Birleştirme meşru veride hiçbir şeyi değiştirmez (gerçek aralıklar çakışmaz)."""
    if rotation is None or rotation.empty:
        return rotation
    keep = [c for c in rotation.columns if c not in ("IN_TIME_REAL", "OUT_TIME_REAL")]
    ok = rotation.dropna(subset=["IN_TIME_REAL", "OUT_TIME_REAL"])
    fast = _merge_overlaps_fast(ok, rotation, keep)
    if fast is not None:
        return fast
    rows = []
    for key, g in ok.groupby(["GAME_ID", "TEAM_ID", "PERSON_ID"], sort=False):
        base = g.iloc[0][keep].to_dict()
        cur_in = cur_out = None
        for i, o in sorted(zip(g["IN_TIME_REAL"], g["OUT_TIME_REAL"])):
            if cur_in is None:
                cur_in, cur_out = i, o
            elif i <= cur_out:
                cur_out = max(cur_out, o)
            else:
                rows.append({**base, "IN_TIME_REAL": cur_in, "OUT_TIME_REAL": cur_out})
                cur_in, cur_out = i, o
        rows.append({**base, "IN_TIME_REAL": cur_in, "OUT_TIME_REAL": cur_out})
    out = pd.DataFrame(rows, columns=list(rotation.columns))
    return out.astype({c: rotation[c].dtype for c in ("TEAM_ID", "PERSON_ID") if c in out.columns})


def _merge_overlaps_fast(ok: pd.DataFrame, rotation: pd.DataFrame, keep: list):
    """Çakışma/bitişiklik YOKSA (meşru verinin %99+'ı) vektörel yol: grup sırası (ilk görülme) + giriş zamanına göre sıralı aynı
    satırlar. Yavaş yolun çıktısıyla aynı (sıra ve değerler); en az bir çakışma varsa None → yavaş yola düş."""
    if ok.empty:
        return None
    keys = ["GAME_ID", "TEAM_ID", "PERSON_ID"]
    gid = ok.groupby(keys, sort=False).ngroup().to_numpy()
    ins = ok["IN_TIME_REAL"].to_numpy(dtype=float)
    outs = ok["OUT_TIME_REAL"].to_numpy(dtype=float)
    order = np.lexsort((ins, gid))
    g_s, i_s, o_s = gid[order], ins[order], outs[order]
    same = g_s[1:] == g_s[:-1]
    run_out = pd.Series(o_s).groupby(g_s).cummax().to_numpy()          # grup içi şimdiye kadarki en geç çıkış
    if (same & (i_s[1:] <= run_out[:-1])).any():
        return None                                                    # çakışan/bitişik aralık var
    out = ok.iloc[order].reset_index(drop=True)
    if len(keep) > len(keys):                                          # ek sütunlar: yavaş yol grubun İLK satırını taşır
        first = ok.groupby(keys, sort=False)[keep].transform("first").iloc[order].reset_index(drop=True)
        out[keep] = first[keep]
    return out.astype({c: rotation[c].dtype for c in ("TEAM_ID", "PERSON_ID") if c in out.columns})[list(rotation.columns)]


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
    rotation = merge_overlaps(rotation)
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
    r = merge_overlaps(rotation).dropna(subset=["IN_TIME_REAL", "OUT_TIME_REAL"]).copy()
    r["MIN"] = (r["OUT_TIME_REAL"] - r["IN_TIME_REAL"]).clip(lower=0) / TENTHS_PER_MIN
    return r.groupby(["GAME_ID", "PERSON_ID"], as_index=False)["MIN"].sum()
