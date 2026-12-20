# -*- coding: utf-8 -*-
"""F3 — Beşli / ikili / üçlü net rating, on/off, kapatan beşli, arketip uyum ölçümü. SAF fonksiyonlar.

Zaman: rotasyon IN/OUT_TIME_REAL = maç başından 1/10 sn; pbp olayı → common.seconds_elapsed(period, kalan)*10.
Mantık: iki takımın tüm giriş/çıkışları + periyot sınırları + son-5-dk başlangıcı kırılım noktası; her ardışık
(a, b] dilimde iki takımın beşlisi sabit. Olaylar dilime (a, b] aralığına göre atanır. Tahmini top sayısı:
FGA + 0.44·FTA + TOV − OREB. Net rating = (verilen − yenilen sayı) / ortalama top × 100.
"""
from __future__ import annotations

from itertools import combinations

import numpy as np
import pandas as pd

from . import common, derive
from .validate import event_points

TENTH = 10.0
Q4_END = 4 * 720 * 10
CLUTCH_START = Q4_END - common.CLUTCH_SECONDS * 10
SEG_COLS = ["game_id", "team_id", "players", "secs", "pts_for", "pts_against", "poss_for", "poss_against",
            "clutch", "closing"]
STAT = ["secs", "pts_for", "pts_against", "poss_for", "poss_against"]


def prepare_events(pbp_game: pd.DataFrame) -> pd.DataFrame:
    """Tek maçın pbp'si → olay çerçevesi: t (1/10 sn), team_id, pts, poss (tahmini top), score_home/away."""
    d = pbp_game.copy()
    d["_c"] = d["clock"].map(common.parse_clock)
    d["period"] = pd.to_numeric(d["period"], errors="coerce")
    d = d.dropna(subset=["_c", "period"]).sort_values("actionNumber", kind="stable")
    d["t"] = [common.seconds_elapsed(int(p), c) * TENTH for p, c in zip(d["period"], d["_c"])]
    at = d["actionType"].astype(str)
    sub = d["subType"].fillna("").astype(str).str.lower() if "subType" in d.columns else pd.Series("", index=d.index)
    fga = at.isin(["Made Shot", "Missed Shot"]).astype(float)
    fta = (at == "Free Throw").astype(float)
    tov = (at == "Turnover").astype(float)
    oreb = ((at == "Rebound") & sub.str.startswith("off")).astype(float)
    d["poss"] = fga + 0.44 * fta + tov - oreb
    d["pts"] = event_points(d).astype(float)
    for c in ("scoreHome", "scoreAway"):
        d[c] = pd.to_numeric(d[c], errors="coerce").ffill().fillna(0)
    d["team_id"] = pd.to_numeric(d["teamId"], errors="coerce").fillna(0).astype(int)
    # skor ileri doldurması actionNumber sırasıyla yapıldı; dilimleme searchsorted kullandığı için ZAMANA göre sırala
    return d.sort_values("t", kind="stable")[["t", "team_id", "pts", "poss", "scoreHome", "scoreAway", "period"]].reset_index(drop=True)


def _home_team(ev: pd.DataFrame, teams: list[int]) -> int | None:
    up = ev[(ev["scoreHome"].diff().fillna(0) > 0) & ev["team_id"].isin(teams)]
    return int(up["team_id"].mode().iloc[0]) if len(up) else None


def game_segments(rotation_game: pd.DataFrame, pbp_game: pd.DataFrame) -> pd.DataFrame:
    """Bir maçtan takım-beşli dilimleri (SEG_COLS). Beşli 5 kişi değilse o dilim atlanır."""
    stints = derive.lineup_stints(rotation_game)
    stints = stints[stints["N_ON_COURT"] == 5]
    teams = sorted(stints["TEAM_ID"].unique().tolist())
    if len(teams) != 2 or pbp_game is None or pbp_game.empty:
        return pd.DataFrame(columns=SEG_COLS)
    ev = prepare_events(pbp_game)
    if ev.empty:
        return pd.DataFrame(columns=SEG_COLS)
    home = _home_team(ev, teams)
    end_game = float(stints["END"].max())
    cuts = set(stints["START"]) | set(stints["END"]) | {float(CLUTCH_START)}
    cuts |= {7200.0 * k for k in range(1, 5)} | {float(Q4_END + 3000 * k) for k in range(1, 12)}
    cuts = sorted(c for c in cuts if 0 <= c <= end_game)
    t = ev["t"].to_numpy()
    per_team = {tm: {"ts": t[ev["team_id"].to_numpy() == tm],
                     "pts": np.cumsum(ev["pts"].to_numpy()[ev["team_id"].to_numpy() == tm]),
                     "poss": np.cumsum(ev["poss"].to_numpy()[ev["team_id"].to_numpy() == tm])} for tm in teams}
    by_team = {tm: stints[stints["TEAM_ID"] == tm][["START", "END", "PLAYERS"]].to_numpy() for tm in teams}
    # skor farkı zaman çizgisi (dilim başlangıcında): son skor olayından
    sh, sa = ev["scoreHome"].to_numpy(), ev["scoreAway"].to_numpy()
    gid = str(stints["GAME_ID"].iloc[0])
    rows = []

    def total(tm, key, x):
        i = np.searchsorted(per_team[tm]["ts"], x, side="right")
        return 0.0 if i == 0 else float(per_team[tm][key][i - 1])

    for a, b in zip(cuts, cuts[1:]):
        if b <= a:
            continue
        lineup = {}
        for tm in teams:
            hit = [r[2] for r in by_team[tm] if r[0] <= a < r[1]]
            lineup[tm] = hit[0] if hit else None
        if any(v is None for v in lineup.values()):
            continue
        i = np.searchsorted(t, a, side="right")
        hs, as_ = (sh[i - 1], sa[i - 1]) if i else (0.0, 0.0)
        for tm, opp in ((teams[0], teams[1]), (teams[1], teams[0])):
            margin = (hs - as_) * (1 if tm == home else -1)
            late = a >= CLUTCH_START and abs(margin) <= common.CLUTCH_MARGIN
            rows.append((gid, tm, lineup[tm], (b - a) / TENTH,
                         total(tm, "pts", b) - total(tm, "pts", a), total(opp, "pts", b) - total(opp, "pts", a),
                         total(tm, "poss", b) - total(tm, "poss", a), total(opp, "poss", b) - total(opp, "poss", a),
                         bool(late), False))
    seg = pd.DataFrame(rows, columns=SEG_COLS)
    if seg.empty:
        return seg
    # kapanış beşlisi: takımın oyundaki SON diliminin beşlisi (dilimler zaman sıralı eklenir)
    for tm in teams:
        idx = seg[seg["team_id"] == tm].index
        if len(idx):
            seg.loc[idx[-1], "closing"] = True
    return seg


def aggregate_lineups(segs: pd.DataFrame) -> pd.DataFrame:
    """Dilimler (çok maç) → beşli başına toplam. Sütunlar: team_id, players, games, STAT, c_* (clutch), closing_games."""
    if segs.empty:
        return pd.DataFrame(columns=["team_id", "players", "games"] + STAT + ["c_" + c for c in STAT] + ["closing_games"])
    s = segs.copy()
    for c in STAT:
        s["c_" + c] = np.where(s["clutch"], s[c], 0.0)
    s["closing_games"] = s["closing"].astype(int)
    agg = s.groupby(["team_id", "players"], as_index=False).agg(
        games=("game_id", "nunique"), closing_games=("closing_games", "sum"),
        **{c: (c, "sum") for c in STAT}, **{"c_" + c: ("c_" + c, "sum") for c in STAT})
    return agg


def net_rating(pts_for, pts_against, poss_for, poss_against):
    poss = (np.asarray(poss_for, float) + np.asarray(poss_against, float)) / 2
    return np.where(poss > 0, (np.asarray(pts_for, float) - np.asarray(pts_against, float)) / np.where(poss > 0, poss, 1) * 100, np.nan)


def expand(lineups: pd.DataFrame, k: int) -> pd.DataFrame:
    """Beşlileri k'lı (2=ikili, 3=üçlü, 1=oyuncu) kombinasyonlara açıp topla. 'group' = sıralı tuple."""
    if lineups.empty:
        return pd.DataFrame(columns=["team_id", "group"] + STAT)
    rows = []
    cols = ["team_id", "players"] + STAT
    for tm, players, *vals in lineups[cols].itertuples(index=False, name=None):
        for g in combinations(players, k):
            rows.append((tm, g, *vals))
    df = pd.DataFrame(rows, columns=["team_id", "group"] + STAT)
    return df.groupby(["team_id", "group"], as_index=False)[STAT].sum()


def on_off(lineups: pd.DataFrame) -> pd.DataFrame:
    """Oyuncu başına on (sahadayken) ve off (takımın toplamı − on). Takım toplamı tüm beşlilerden."""
    on = expand(lineups, 1)
    if on.empty:
        return pd.DataFrame()
    on["person_id"] = on["group"].map(lambda g: int(g[0]))
    team_tot = lineups.groupby("team_id")[STAT].sum()
    out = on.drop(columns="group").merge(team_tot, left_on="team_id", right_index=True, suffixes=("", "_team"))
    for c in STAT:
        out["off_" + c] = out[c + "_team"] - out[c]
        out = out.rename(columns={c: "on_" + c})
    out = out.drop(columns=[c + "_team" for c in STAT])
    on_net = net_rating(out["on_pts_for"], out["on_pts_against"], out["on_poss_for"], out["on_poss_against"])
    off_net = net_rating(out["off_pts_for"], out["off_pts_against"], out["off_poss_for"], out["off_poss_against"])
    out["on_net"], out["off_net"] = np.round(on_net, 2), np.round(off_net, 2)
    out["on_off"] = np.round(on_net - off_net, 2)
    return out


def archetype_fit(groups: pd.DataFrame, arch: dict[int, str], k: int) -> pd.DataFrame:
    """İkili/üçlü gruplarını arketip anahtarına indirger ('A|B' sıralı; aynı arketip iki kez olabilir).
    Her grup top-ağırlıklı toplanır. Arketipi bilinmeyen oyuncusu olan grup atlanır (coverage = bilinen/tüm)."""
    if groups.empty or not arch:
        return pd.DataFrame(columns=["kind", "key", "secs", "poss", "pts_diff", "n_groups"])
    kind = {2: "duo", 3: "trio"}[k]
    keys, keep = [], []
    for g in groups["group"]:
        a = [arch.get(int(p)) for p in g]
        ok = all(a)
        keep.append(ok)
        keys.append("|".join(sorted(a)) if ok else None)
    d = groups[keep].copy()
    d["key"] = [k_ for k_, ok in zip(keys, keep) if ok]
    d["poss"] = (d["poss_for"] + d["poss_against"]) / 2
    d["pts_diff"] = d["pts_for"] - d["pts_against"]
    out = d.groupby("key", as_index=False).agg(secs=("secs", "sum"), poss=("poss", "sum"), pts_diff=("pts_diff", "sum"),
                                              n_groups=("key", "size"))
    out.insert(0, "kind", kind)
    return out


def shrunk_net(pts_diff, poss, prior_poss: float = 500.0, prior_net: float = 0.0):
    """Net rating (100 topa), küçük örneği prior_poss top ağırlığıyla prior_net'e çeker."""
    pts_diff, poss = np.asarray(pts_diff, float), np.asarray(poss, float)
    return (pts_diff + prior_net / 100 * prior_poss) / (poss + prior_poss) * 100
