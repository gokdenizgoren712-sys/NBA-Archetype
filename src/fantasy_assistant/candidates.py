# -*- coding: utf-8 -*-
"""Deterministik aday üretimi: waiver sıralaması + trade adayları. Model bunlardan SEÇER, sayı üretmez.

df: api.fantasy._valued() çıktısı (PLAYER_ID, PLAYER_NAME, TEAM, ELIGIBLE, ARCHETYPE, VALUE, RANK).
Trade: mümkünse mevcut v2.2.0 trade_ideas (sell_high/buy_low sinyalleri, ROS/STD değer); sezon içi veri yoksa
yalnız VALUE'dan VOR tabanlı 1×1/2×1 yedek üretici (aynı yıldız primi mantığı)."""

from __future__ import annotations

from itertools import combinations

import pandas as pd

STAR_EXP = 1.5
MIN_GAIN = 0.05
FAIR_SLACK = 1.10        # rakibin gözünde verdiklerimiz alınanın %10 eksiğine kadar "adil"


def format_key(scoring: str | None) -> str:
    s = (scoring or "").lower().replace("_", "-").replace(" ", "-")
    if "point" in s:
        return "yahoo_h2h_points"
    if "roto" in s:
        return "yahoo_roto_9cat"
    if "8" in s:
        return "yahoo_h2h_8cat"
    return "yahoo_h2h_9cat"


def _brief(r) -> dict:
    return {"player_id": int(r["PLAYER_ID"]), "name": r["PLAYER_NAME"], "team": r.get("TEAM"),
            "pos": r.get("ELIGIBLE"), "archetype": r["ARCHETYPE"] if isinstance(r.get("ARCHETYPE"), str) else None,
            "rank": int(r["RANK"]), "value": round(float(r["VALUE"]), 2)}


def _index(df: pd.DataFrame) -> pd.DataFrame:
    return df.drop_duplicates("PLAYER_ID").set_index("PLAYER_ID", drop=False)


def waiver_ranking(df: pd.DataFrame, rosters: dict, mine: list[int], limit: int = 8) -> list[dict]:
    """Havuz = df − ligdeki tüm kadrolar. Her aday için bırakılacak en zayıf oyuncumuz ve değer farkı."""
    d = _index(df)
    taken = {p for r in rosters.values() for p in r}
    free = d[~d.index.isin(taken)].sort_values("VALUE", ascending=False).head(limit)
    mine_rows = d.loc[[p for p in mine if p in d.index]].sort_values("VALUE")
    drop = _brief(mine_rows.iloc[0]) if len(mine_rows) else None
    out = []
    for _, r in free.iterrows():
        b = _brief(r)
        b["drop"] = drop
        b["gain"] = round(b["value"] - drop["value"], 2) if drop else None
        out.append(b)
    return out


def _fallback_trades(d: pd.DataFrame, rosters: dict, mine_key, names: dict, limit: int) -> list[dict]:
    n_pool = max(1, sum(len(r) for r in rosters.values()))
    vals = d["VALUE"].sort_values(ascending=False)
    repl = float(vals.iloc[min(n_pool, len(vals) - 1)])
    v = (d["VALUE"] - repl).clip(lower=0.0)
    unit = float(v.sort_values(ascending=False).iloc[min(len(rosters), len(v)) - 1]) or 1.0
    u = v / unit
    give_pool = [p for p in sorted((p for p in rosters.get(mine_key, []) if p in d.index), key=lambda p: -u[p])[:8] if u[p] > 0]
    cands = []
    for partner, roster in rosters.items():
        if partner == mine_key:
            continue
        get_pool = [p for p in sorted((p for p in roster if p in d.index), key=lambda p: -u[p])[:6] if u[p] > 0]
        for n_give in (1, 2):
            for g in combinations(give_pool, n_give):
                g_lin, g_star = sum(u[p] for p in g), sum(u[p] ** STAR_EXP for p in g)
                for t in get_pool:
                    if g_lin * FAIR_SLACK < u[t]:
                        continue                              # rakip için adil görünmüyor
                    gain = u[t] ** STAR_EXP - g_star
                    if gain >= MIN_GAIN:
                        cands.append((gain, g, t, partner))
    out, seen = [], set()
    for gain, g, t, partner in sorted(cands, key=lambda x: -x[0]):
        key = (frozenset(g), t)
        if key in seen or any(t == o["_t"] for o in out):
            continue
        seen.add(key)
        out.append({"_t": t, "partner": names.get(partner, str(partner)), "shape": f"{len(g)}x1", "kind": "value",
                    "gain": round(float(gain), 2), "give": [_brief(d.loc[p]) for p in g], "get": [_brief(d.loc[t])]})
        if len(out) >= limit:
            break
    for o in out:
        o.pop("_t")
    return out


def trade_candidates(df: pd.DataFrame, rosters: dict, mine_key, names: dict, ideas: dict | None = None,
                     limit: int = 6) -> list[dict]:
    """ideas: src.fantasy.trade_ideas.trade_ideas(...) çıktısı (slot anahtarlı) ya da None → VALUE yedeği."""
    d = _index(df)
    if ideas and ideas.get("ideas"):
        out = []
        for i in ideas["ideas"][:limit]:
            if not all(p in d.index for p in i["give"] + i["get"]):
                continue
            out.append({"partner": names.get(i["partner"], str(i["partner"])), "shape": i["shape"], "kind": i["kind"],
                        "gain": i["ros_gain"], "give": [_brief(d.loc[p]) for p in i["give"]],
                        "get": [_brief(d.loc[p]) for p in i["get"]]})
        if out:
            return out
    return _fallback_trades(d, rosters, mine_key, names, limit)
