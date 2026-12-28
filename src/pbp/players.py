# -*- coding: utf-8 -*-
"""F4 — Oyuncu maç kaydından (gamelog_player) türeyen keşif tabloları: Nemesis (oyuncu × rakip), Revenge (eski takıma karşı ilk maç),
Milestone Watch (kariyer toplamları). SAF fonksiyonlar. Takımlar franchise etiketiyle birleştirilir (history.franchise)."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from .history import franchise

RAW_COLS = ["PLAYER_ID", "PLAYER_NAME", "TEAM_ABBREVIATION", "GAME_ID", "GAME_DATE", "MATCHUP", "PTS", "REB", "AST",
            "MIN", "STL", "BLK", "FG3M", "SEASON", "SEASON_TYPE"]
STATS = ["PTS", "REB", "AST", "STL", "BLK", "FG3M"]
MILESTONES = {"PTS": [10000, 15000, 20000, 25000, 30000, 35000, 40000], "REB": [5000, 7500, 10000, 12500, 15000],
              "AST": [3000, 5000, 7500, 10000, 12500], "STL": [1000, 1500, 2000, 2500],
              "BLK": [1000, 1500, 2000, 2500, 3000], "FG3M": [1000, 1500, 2000, 2500, 3000, 3500],
              "GP": [500, 750, 1000, 1250, 1500]}


def prepare(log: pd.DataFrame) -> pd.DataFrame:
    """Rakip (MATCHUP son kısaltma) ve franchise etiketleri; tarih sıralı. Eksik sütunlar NaN."""
    if log is None or log.empty:
        return pd.DataFrame(columns=RAW_COLS + ["OPP", "TEAM_FR", "OPP_FR"])
    d = log.copy()
    for c in RAW_COLS:
        if c not in d.columns:
            d[c] = np.nan
    d["GAME_DATE"] = d["GAME_DATE"].fillna("").astype(str).str[:10]
    d["GAME_ID"] = d["GAME_ID"].fillna("").astype(str)
    d["OPP"] = d["MATCHUP"].fillna("").astype(str).str.split().str[-1].fillna("")
    d["TEAM_FR"] = d["TEAM_ABBREVIATION"].map(franchise)
    d["OPP_FR"] = d["OPP"].map(franchise)
    return d.sort_values(["PLAYER_ID", "GAME_DATE", "GAME_ID"], kind="stable").reset_index(drop=True)


def vs_team(d: pd.DataFrame) -> pd.DataFrame:
    """Oyuncu × rakip franchise: maç ve toplamlar (yalnız normal sezon; playoff ayrı gürültü)."""
    r = d[d["SEASON_TYPE"].fillna("Regular Season") == "Regular Season"]
    g = r.groupby(["PLAYER_ID", "OPP_FR"], as_index=False).agg(
        player=("PLAYER_NAME", "last"), games=("GAME_ID", "nunique"), pts=("PTS", "sum"), reb=("REB", "sum"), ast=("AST", "sum"))
    return g


def revenge_games(d: pd.DataFrame) -> pd.DataFrame:
    """Oyuncunun ESKİ takımına karşı maçları: rakip franchise, oyuncunun bu maçtan ÖNCE forma giydiği ama şimdiki
    olmayan bir franchise. first=True: o eski takıma karşı ilk maç (revenge game)."""
    cols = ["PLAYER_ID", "PLAYER_NAME", "GAME_ID", "GAME_DATE", "SEASON", "SEASON_TYPE", "TEAM_FR", "OPP_FR", "PTS", "REB", "AST",
            "MIN", "first"]
    rows = []
    for pid, g in d.groupby("PLAYER_ID", sort=False):
        played_for: set[str] = set()
        met: set[str] = set()
        for r in g.itertuples(index=False):
            if r.OPP_FR in played_for and r.OPP_FR != r.TEAM_FR:
                rows.append((pid, r.PLAYER_NAME, r.GAME_ID, r.GAME_DATE, r.SEASON, r.SEASON_TYPE, r.TEAM_FR, r.OPP_FR, r.PTS,
                             r.REB, r.AST, r.MIN, r.OPP_FR not in met))
                met.add(r.OPP_FR)
            played_for.add(r.TEAM_FR)
    return pd.DataFrame(rows, columns=cols)


def career_totals(d: pd.DataFrame) -> pd.DataFrame:
    """Normal sezon kariyer toplamları (rekor sayımı playoff'u içermez) + son sezonun maç başı ortalaması.
    Eksik istatistik (eski sezonlarda STL/BLK/3PM yok) o maçlarda 0 sayılır → `first_season_<stat>` ile hangi sezondan sonra
    güvenilir olduğu yanıtta söylenir."""
    r = d[d["SEASON_TYPE"].fillna("Regular Season") == "Regular Season"].copy()
    if r.empty:
        return pd.DataFrame(columns=["PLAYER_ID", "player", "gp", "first_season", "last_season"] + [s.lower() for s in STATS])
    g = r.groupby("PLAYER_ID").agg(player=("PLAYER_NAME", "last"), gp=("GAME_ID", "nunique"),
                                   first_season=("SEASON", "min"), last_season=("SEASON", "max"), team=("TEAM_ABBREVIATION", "last"))
    for s in STATS:
        g[s.lower()] = r.groupby("PLAYER_ID")[s].sum(min_count=1).fillna(0)
        first = r[r[s].notna()].groupby("PLAYER_ID")["SEASON"].min()
        g[f"first_season_{s.lower()}"] = first
    latest = r["SEASON"].max()
    cur = r[r["SEASON"] == latest]
    gp_cur = cur.groupby("PLAYER_ID")["GAME_ID"].nunique()
    for s in STATS:
        g[f"recent_{s.lower()}"] = (cur.groupby("PLAYER_ID")[s].sum() / gp_cur).round(2)
    g["active"] = g["last_season"] == latest
    return g.reset_index()


def next_milestone(total: float, stat: str):
    for m in MILESTONES.get(stat.upper(), []):
        if total < m:
            return m
    return None


def games_needed(gap: float, per_game) -> int | None:
    return int(math.ceil(gap / per_game)) if per_game and per_game > 0 else None


def team_rosters(d: pd.DataFrame) -> pd.DataFrame:
    """Gerçek kadrolar: sezon × franchise × oyuncu (normal sezon): maç, dakika, sayı/ribaunt/asist toplamı. Takım değiştirenin her takımı ayrı satır."""
    cols = ["SEASON", "TEAM_FR", "PLAYER_ID", "player", "gp", "min", "pts", "reb", "ast"]
    r = d[d["SEASON_TYPE"].fillna("Regular Season") == "Regular Season"]
    if r.empty:
        return pd.DataFrame(columns=cols)
    r = r.assign(MIN=pd.to_numeric(r["MIN"], errors="coerce").fillna(0))
    g = r.groupby(["SEASON", "TEAM_FR", "PLAYER_ID"], as_index=False).agg(
        player=("PLAYER_NAME", "last"), gp=("GAME_ID", "nunique"), min=("MIN", "sum"), pts=("PTS", "sum"),
        reb=("REB", "sum"), ast=("AST", "sum"))
    return g[cols]
