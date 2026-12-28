# -*- coding: utf-8 -*-
"""Deterministik aday üretimi: waiver sıralaması + trade adayları. Model bunlardan SEÇER, sayı üretmez.

df: api.fantasy._valued() çıktısı (PLAYER_ID, PLAYER_NAME, TEAM, ELIGIBLE, ARCHETYPE, VALUE, RANK).
Trade: mümkünse mevcut v2.2.0 trade_ideas (sell_high/buy_low sinyalleri, ROS/STD değer); sezon içi veri yoksa
yalnız VALUE'dan VOR tabanlı 1×1/2×1 yedek üretici (aynı yıldız primi mantığı)."""

from __future__ import annotations

import pandas as pd

from .trades import MIN_GAIN, TradeDesk  # noqa: E402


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


def waiver_ranking(df: pd.DataFrame, rosters: dict, mine: list[int], limit: int = 8, owned: dict | None = None) -> list[dict]:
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
        if owned and b["player_id"] in owned:                       # Yahoo bağlıysa gerçek sahiplik (yükselen = yöneticiler ekliyor)
            b["owned_pct"], b["owned_change_7d"] = owned[b["player_id"]]["pct"], owned[b["player_id"]].get("change_7d")
        b["gain"] = round(b["value"] - drop["value"], 2) if drop else None
        out.append(b)
    return out


def trade_candidates(df: pd.DataFrame, rosters: dict, mine_key, names: dict, ideas: dict | None = None,
                     limit: int = 6, cats: list[str] | None = None) -> list[dict]:
    """İki taraflı değerlendirme + kabul filtresi (src/fantasy_assistant/trades.py): rakibin kabul etmeyeceği ("unlikely") takas çıkmaz;
    her öneride my_gain / partner_gain / acceptance / accept_prob var. ideas: sezon içi trade_ideas çıktısı → aynı filtreden geçer;
    yoksa ya da hepsi elenirse VALUE tabanlı üretici."""
    desk = TradeDesk(df, rosters, names, mine_key, cats)
    if ideas and ideas.get("ideas"):
        out = desk.rescore(ideas["ideas"], limit)
        if out:
            return out
    return desk.candidates(limit)
