# -*- coding: utf-8 -*-
"""F2 — Kazanma olasılığı (WP) modeli: durum (fark, kalan süre, periyot, ön-maç Elo) → ev takımın kazanma olasılığı.

Durum örnekleri PBP'den: her puan olayından sonraki skor + o andaki kalan süre. Lojistik regresyon, az sayıda
özellik (yorumlanabilir, hızlı, JSON'a sığar). Top kimde bilgisi pbp'den güvenilir çıkmadığı için modelde YOK (plan §12'den sapma,
bilinçli: yanlış olasılık yerine eksik özellik). Walk-forward: sezon s'yi s'den ÖNCEKİ sezonlarla eğitip test et.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from . import common

FEATURES = ["z", "margin", "elo", "ot", "elo_x_time"]


def game_states(pbp: pd.DataFrame, elo_logit: dict[str, float] | None = None) -> pd.DataFrame:
    """Olay çerçevesi → durum çerçevesi (yalnız skor DEĞİŞTİREN olaylar + her maçın başlangıcı).
    Sütunlar: game_id, seq, period, clock_left, t_reg (normal sürenin kalanı; OT'de periyodun kalanı), home, away,
    margin (ev-dep), elo (ön-maç ev Elo logit'i), + olayın ham satırı için idx (pbp indeksi)."""
    if pbp is None or pbp.empty:
        return pd.DataFrame()
    d = pbp.copy()
    d["_clock"] = d["clock"].map(common.parse_clock)
    d = d.dropna(subset=["_clock"])
    d["period"] = pd.to_numeric(d["period"], errors="coerce")
    d = d.dropna(subset=["period"])
    d["period"] = d["period"].astype(int)
    d["_gid"] = d["gameId"].astype(str)
    d = d.sort_values(["_gid", "actionNumber"], kind="stable")
    for c in ("scoreHome", "scoreAway"):
        d[c] = pd.to_numeric(d[c], errors="coerce")
        d[c] = d.groupby("_gid")[c].ffill().fillna(0)
    prev_h = d.groupby("_gid")["scoreHome"].shift(1).fillna(0)
    prev_a = d.groupby("_gid")["scoreAway"].shift(1).fillna(0)
    d["_changed"] = (d["scoreHome"] != prev_h) | (d["scoreAway"] != prev_a)
    d["_pre_h"], d["_pre_a"] = prev_h, prev_a
    s = d[d["_changed"]].copy()
    s["t_reg"] = [common.seconds_remaining_regulation(p, c) for p, c in zip(s["period"], s["_clock"])]
    out = pd.DataFrame({"game_id": s["_gid"].values, "action_number": s["actionNumber"].values,
                        "period": s["period"].values, "clock_left": s["_clock"].values, "t_reg": s["t_reg"].values,
                        "home": s["scoreHome"].values, "away": s["scoreAway"].values,
                        "pre_home": s["_pre_h"].values, "pre_away": s["_pre_a"].values,
                        "team_id": s["teamId"].values if "teamId" in s.columns else np.nan,
                        "person_id": s["personId"].values if "personId" in s.columns else np.nan,
                        "idx": s.index.values})
    out["margin"] = out["home"] - out["away"]
    out["elo"] = out["game_id"].map(elo_logit or {}).fillna(0.0)
    final = out.groupby("game_id")["margin"].transform("last")           # sıralı: son durum = maç sonucu
    out["home_won"] = (final > 0).astype(int)
    out = out[final != 0]                                                # beraberlik/veri hatası atılır
    return out.reset_index(drop=True)


def features(margin, t_reg, period, elo) -> np.ndarray:
    margin, t_reg, period, elo = (np.asarray(x, dtype=float) for x in (margin, t_reg, period, elo))
    ot = (period > 4).astype(float)
    t = np.where(ot > 0, t_reg, t_reg)                       # OT'de t_reg zaten periyodun kalanı
    z = margin / np.sqrt(np.maximum(t, 0) + 1.0)
    frac = np.where(ot > 0, 0.0, np.clip(t_reg / (48 * 60), 0, 1))
    return np.column_stack([z, margin, elo, ot, elo * frac])


def final_result(states: pd.DataFrame) -> pd.Series:
    """game_id → ev kazandı (1/0)."""
    return states.drop_duplicates("game_id").set_index("game_id")["home_won"]


def fit(states: pd.DataFrame, max_rows: int = 1_500_000, seed: int = 7) -> dict | None:
    """Lojistik regresyon → {"coef": [...], "intercept": b, "features": [...], "n": N}. Yeterli veri yoksa None."""
    from sklearn.linear_model import LogisticRegression
    if states is None or states.empty:
        return None
    d = states
    if len(d) < 50 or d["home_won"].nunique() < 2:
        return None
    if len(d) > max_rows:
        d = d.sample(max_rows, random_state=seed)
    X = features(d["margin"], d["t_reg"], d["period"], d["elo"])
    lr = LogisticRegression(C=10.0, max_iter=300)
    lr.fit(X, d["home_won"].values)
    return {"coef": [float(c) for c in lr.coef_[0]], "intercept": float(lr.intercept_[0]),
            "features": FEATURES, "n": int(len(d)), "games": int(d["game_id"].nunique())}


def predict(model: dict, margin, t_reg, period, elo=0.0) -> np.ndarray:
    margin = np.atleast_1d(np.asarray(margin, dtype=float))
    n = len(margin)
    X = features(margin, np.broadcast_to(np.asarray(t_reg, dtype=float), (n,)),
                 np.broadcast_to(np.asarray(period, dtype=float), (n,)), np.broadcast_to(np.asarray(elo, dtype=float), (n,)))
    z = X @ np.asarray(model["coef"]) + model["intercept"]
    return 1.0 / (1.0 + np.exp(-z))


def brier_and_calibration(model: dict, states: pd.DataFrame, bins: int = 10) -> dict:
    d = states
    if d.empty:
        return {"brier": None, "n": 0, "calibration": []}
    p = predict(model, d["margin"], d["t_reg"], d["period"], d["elo"])
    t = d["home_won"].values
    cal = []
    edges = np.linspace(0, 1, bins + 1)
    for i in range(bins):
        m = (p >= edges[i]) & (p < edges[i + 1] if i < bins - 1 else p <= 1)
        if m.sum():
            cal.append({"p_mean": round(float(p[m].mean()), 4), "observed": round(float(t[m].mean()), 4), "n": int(m.sum())})
    return {"brier": round(float(np.mean((p - t) ** 2)), 5), "n": int(len(d)), "calibration": cal}


def walk_forward(states_by_season: dict[str, pd.DataFrame], min_train: int = 3) -> list[dict]:
    """Sezon s için s'den ÖNCEKİ sezonlarla eğit → s'de Brier + kalibrasyon. min_train sezondan azsa atlanır."""
    seasons = sorted(states_by_season)
    out = []
    for i, s in enumerate(seasons):
        if i < min_train:
            continue
        train = pd.concat([states_by_season[x] for x in seasons[:i]], ignore_index=True)
        model = fit(train)
        if model is None:
            continue
        res = brier_and_calibration(model, states_by_season[s])
        res["season"] = s
        res["baseline_brier"] = baseline_brier(states_by_season[s])
        out.append(res)
    return out


def baseline_brier(states: pd.DataFrame) -> float | None:
    """Referans: hep 0.5 tahmin eden model (Brier 0.25). Gerçek model bundan düşük olmalı."""
    return 0.25 if len(states) else None


def logit(p: float) -> float:
    p = min(max(p, 1e-4), 1 - 1e-4)
    return math.log(p / (1 - p))
