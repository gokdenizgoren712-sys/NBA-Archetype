# -*- coding: utf-8 -*-
"""F2 — WP'den türeyen özellikler: WPA (en büyük şutlar), maç metrikleri (Heartbreak, çılgınlık), Worth Watching 1–10,
Closers/clutch (oyuncu → API'de arketip). SAF fonksiyonlar: durum çerçevesi + model girer, çerçeve/sözlük çıkar."""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import common, winprob

def with_wp(states: pd.DataFrame, model: dict) -> pd.DataFrame:
    """Durumlara wp (olay SONRASI ev kazanma olasılığı), wp_before ve wpa (olayı yapan takım açısından) ekler."""
    if states.empty:
        return states.assign(wp=[], wp_before=[], wpa=[], home_scored=[])
    d = states.sort_values(["game_id", "action_number"]).reset_index(drop=True)
    d["wp"] = winprob.predict(model, d["margin"], d["t_reg"], d["period"], d["elo"])
    # olay öncesi: aynı maçın önceki durumu; ilk olay için 0-0, tam süre, aynı Elo
    prior = winprob.predict(model, np.zeros(len(d)), np.full(len(d), 48 * 60.0), np.ones(len(d)), d["elo"])
    d["wp_before"] = d.groupby("game_id")["wp"].shift(1)
    d["wp_before"] = d["wp_before"].fillna(pd.Series(prior, index=d.index))
    d["home_scored"] = (d["home"] > d["pre_home"])
    delta = d["wp"] - d["wp_before"]
    d["wpa"] = np.where(d["home_scored"], delta, -delta)
    d["pre_margin"] = d["pre_home"] - d["pre_away"]
    return d


def game_metrics(d: pd.DataFrame) -> pd.DataFrame:
    """Maç başına metrikler (d = with_wp çıktısı)."""
    rows = []
    for gid, g in d.groupby("game_id", sort=False):
        margin = g["margin"].to_numpy()
        home_won = bool(g["home_won"].iloc[0])
        final_margin = abs(int(margin[-1]))
        sign = np.sign(margin)
        nz = sign[sign != 0]
        lead_changes = int((np.diff(nz) != 0).sum()) if len(nz) > 1 else 0
        wp_win = g["wp"].to_numpy() if home_won else 1 - g["wp"].to_numpy()
        wp_lose = 1 - wp_win
        win_margin = margin if home_won else -margin
        late = (g["t_reg"].to_numpy() <= common.CLUTCH_SECONDS) & (g["period"].to_numpy() >= 4)
        dwp = np.abs(g["wp"].diff().fillna(g["wp"] - g["wp_before"]).to_numpy())
        rows.append({
            "game_id": gid, "home_won": int(home_won), "final_margin": final_margin,
            "ot": int(g["period"].max() > 4), "periods": int(g["period"].max()), "lead_changes": lead_changes,
            "max_deficit_winner": int(max(0, -win_margin.min())), "min_wp_winner": round(float(wp_win.min()), 4),
            "excitement": round(float(dwp.sum()), 3), "clutch_swing": round(float(dwp[late].sum()), 3),
            "heartbreak": round(100 * float(wp_lose[late].max()) if late.any() else 0.0, 1),
            "events": int(len(g))})
    return pd.DataFrame(rows)


# Bileşik: her özellik TARİHSEL dağılımdaki yüzdeliğine çevrilir (üst uçta doymayı önler: sabit tavan yok), ağırlıklı toplanır.
# işaret: +1 büyük = iyi, -1 küçük = iyi (kapanış farkı, kazananın en düşük WP'si).
FEATURE_SIGN = {"excitement": 1, "final_margin": -1, "lead_changes": 1, "min_wp_winner": -1, "clutch_swing": 1}
FEATURE_WEIGHT = {"excitement": 0.35, "final_margin": 0.20, "lead_changes": 0.10, "min_wp_winner": 0.15, "clutch_swing": 0.10}
OT_WEIGHT = 0.10


def feature_quantiles(m: pd.DataFrame, n: int = 201) -> dict[str, list[float]]:
    """Özellik başına (n) nicelik — tüm tarihsel maçlardan; artımlı sezon turlarında aynen yeniden kullanılır."""
    return {f: [float(x) for x in np.quantile(m[f].dropna(), np.linspace(0, 1, n))] for f in FEATURE_SIGN if len(m[f].dropna())}


def _pct(values, q: list[float], sign: int) -> np.ndarray:
    p = np.interp(np.asarray(values, dtype=float), q, np.linspace(0, 1, len(q)))
    return p if sign > 0 else 1 - p


def composite(m: pd.DataFrame, fq: dict[str, list[float]]) -> pd.Series:
    """Ham 'izlemeye değer' bileşiği (~0-1). Sonucu (kim kazandı) KULLANMAZ; yalnız oyunun seyri."""
    out = np.zeros(len(m))
    for f, sign in FEATURE_SIGN.items():
        if f in fq:
            out += FEATURE_WEIGHT[f] * _pct(m[f].to_numpy(), fq[f], sign)
    return pd.Series(out + OT_WEIGHT * m["ot"].to_numpy(), index=m.index)


def quantiles_of(comp: pd.Series, n: int = 101) -> list[float]:
    return [float(x) for x in np.quantile(comp.dropna(), np.linspace(0, 1, n))] if len(comp.dropna()) else []


def worth_watching(comp, quantiles: list[float]):
    """1–10: bileşiğin tarihsel dağılımdaki yüzdeliği. Medyan maç ≈ 5.5."""
    if not quantiles:
        return np.full(np.shape(comp), np.nan)
    pct = np.interp(np.asarray(comp, dtype=float), quantiles, np.linspace(0, 1, len(quantiles)))
    return np.round(1 + 9 * pct, 1)


def tags(row) -> list[str]:
    """Sonucu açıklamayan etiketler (skor/kazanan yok)."""
    t = []
    if row["ot"]:
        t.append("overtime" if row["periods"] == 5 else "multiple_overtimes")
    if row["lead_changes"] >= 8:
        t.append("many_lead_changes")
    if row["min_wp_winner"] <= 0.10:
        t.append("big_comeback")
    if row["final_margin"] <= 3:
        t.append("decided_in_final_possessions")
    if row["clutch_swing"] >= 1.2:
        t.append("wild_finish")
    if row["final_margin"] >= 25:
        t.append("blowout")
    return t


def wpa_events(d: pd.DataFrame, pbp: pd.DataFrame, min_abs: float = 0.10) -> pd.DataFrame:
    """Büyük WPA'lı skor olayları (en büyük şutlar). Oyuncu adı/açıklama ham pbp'den (idx)."""
    e = d[d["wpa"].abs() >= min_abs].copy()
    if e.empty:
        return pd.DataFrame(columns=["game_id", "period", "clock_left", "person_id", "team_id", "wpa", "wp_after",
                                     "player", "description", "margin_before"])
    cols = [c for c in ("playerName", "description") if c in pbp.columns]
    info = pbp.loc[e["idx"].values, cols].reset_index(drop=True)
    out = pd.DataFrame({"game_id": e["game_id"].values, "period": e["period"].values,
                        "clock_left": e["clock_left"].values, "person_id": e["person_id"].values,
                        "team_id": e["team_id"].values, "wpa": e["wpa"].round(4).values,
                        "wp_after": e["wp"].round(4).values, "margin_before": e["pre_margin"].values,
                        "player": info.get("playerName", pd.Series([""] * len(e))).values,
                        "description": info.get("description", pd.Series([""] * len(e))).values})
    return out


def closers(d: pd.DataFrame, pbp: pd.DataFrame) -> pd.DataFrame:
    """Oyuncu başına clutch (son 5 dk, ±5 — olay ÖNCESİ fark) puan ve WPA toplamı."""
    if d.empty:
        return pd.DataFrame(columns=["person_id", "player", "clutch_pts", "clutch_wpa", "clutch_scores", "clutch_games"])
    from .validate import event_points
    pts = event_points(pbp).reindex(d["idx"].values).fillna(0).astype(int).values
    flag = [common.is_clutch(p, c, m) for p, c, m in zip(d["period"], d["clock_left"], d["pre_margin"])]
    c = d[np.array(flag)].copy()
    c["pts"] = pts[np.array(flag)]
    c = c[(c["person_id"] > 0) & (c["pts"] > 0)]
    if c.empty:
        return pd.DataFrame(columns=["person_id", "player", "clutch_pts", "clutch_wpa", "clutch_scores", "clutch_games"])
    names = pbp.loc[c["idx"].values, "playerName"].values if "playerName" in pbp.columns else [""] * len(c)
    c["player"] = names
    g = c.groupby("person_id").agg(player=("player", "last"), clutch_pts=("pts", "sum"), clutch_wpa=("wpa", "sum"),
                                   clutch_scores=("pts", "size"), clutch_games=("game_id", "nunique")).reset_index()
    g["person_id"] = g["person_id"].astype(int)
    g["clutch_wpa"] = g["clutch_wpa"].round(4)
    return g
