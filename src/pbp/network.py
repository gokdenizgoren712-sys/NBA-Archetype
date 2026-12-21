# -*- coding: utf-8 -*-
"""F4 — Asist ağı. Asist bilgisi pbp'de `description` içinde: "... (3 PTS) (Curry 5 AST)" (pasör yalnız SOYADI).
Soyadı → personId eşlemesi AYNI maçta AYNI takımın oyuncularından kurulur; aynı soyadlı iki oyuncu varsa kenar atlanır
(yanlış atfetmektense eksik bırak). SAF fonksiyonlar."""
from __future__ import annotations

import re

import pandas as pd

from .validate import event_points

_AST = re.compile(r"\(([^()]*?)\s+(\d+)\s+AST\)")
EDGE_COLS = ["game_id", "team_id", "passer_id", "scorer_id", "pts"]


def parse_assister(description) -> str | None:
    """"(Curry 5 AST)" → "Curry"; asist yoksa None."""
    if not isinstance(description, str):
        return None
    m = _AST.search(description)
    return m.group(1).strip() if m else None


_SUFFIX = {"jr.", "sr.", "ii", "iii", "iv", "v"}


def surname_keys(full_name: str) -> set[str]:
    """"Jaren Jackson Jr." → {"jackson jr.", "jackson"}; tek kelimelik ad → kendisi."""
    toks = str(full_name).strip().lower().split()
    if not toks:
        return set()
    rest = toks[1:] or toks
    keys = {" ".join(rest)}
    if len(rest) > 1 and rest[-1] in _SUFFIX:
        keys.add(" ".join(rest[:-1]))
    return keys


def roster_from_players(players: pd.DataFrame) -> dict[tuple, dict]:
    """gamelog_player (GAME_ID, TEAM_ID, PLAYER_ID, PLAYER_NAME) → (maç, takım) → {soyadı: personId | None (çakışma)}.
    NOT: diskteki pbp'de playerName sütunu YOK (store._compact atar) → eşleme kutu skoru kaydından yapılır."""
    roster: dict[tuple, dict] = {}
    if players is None or players.empty:
        return roster
    for g, t, pid, name in zip(players["GAME_ID"].astype(str).str.zfill(10), players["TEAM_ID"].astype(int),
                               players["PLAYER_ID"].astype(int), players["PLAYER_NAME"]):
        names = roster.setdefault((g, t), {})
        for k in surname_keys(name):
            names[k] = None if (k in names and names[k] != pid) else pid
    return roster


def assist_edges(pbp: pd.DataFrame, players: pd.DataFrame | None = None) -> pd.DataFrame:
    """Asistli sayılar: game_id, team_id, passer_id, scorer_id, pts. Pasör eşlenemezse/belirsizse satır atılır."""
    if pbp is None or pbp.empty or "description" not in pbp.columns:
        return pd.DataFrame(columns=EDGE_COLS)
    d = pbp.copy()
    d["pts"] = event_points(d)
    d = d[(d["pts"] > 0) & (d["actionType"].astype(str) != "Free Throw")]
    d["_ast"] = d["description"].map(parse_assister)
    d = d.dropna(subset=["_ast"])
    if d.empty:
        return pd.DataFrame(columns=EDGE_COLS)
    d["gameId"] = d["gameId"].astype(str).str.zfill(10)
    d["_scorer"] = pd.to_numeric(d["personId"], errors="coerce").fillna(0).astype(int)
    d["_team"] = pd.to_numeric(d["teamId"], errors="coerce").fillna(0).astype(int)
    roster = roster_from_players(players)
    passers = [roster.get((g, t), {}).get(a.strip().lower()) for g, t, a in zip(d["gameId"], d["_team"], d["_ast"])]
    out = pd.DataFrame({"game_id": d["gameId"].values, "team_id": d["_team"].values,
                        "passer_id": passers, "scorer_id": d["_scorer"].values, "pts": d["pts"].values})
    out = out.dropna(subset=["passer_id"])
    out = out[(out["scorer_id"] > 0) & (out["passer_id"] != out["scorer_id"])]
    out["passer_id"] = out["passer_id"].astype(int)
    return out.reset_index(drop=True)


def aggregate_edges(edges: pd.DataFrame) -> pd.DataFrame:
    """Sezon ağı: passer → scorer başına asist sayısı, getirdiği sayı, maç sayısı."""
    if edges.empty:
        return pd.DataFrame(columns=["team_id", "passer_id", "scorer_id", "ast", "pts", "games"])
    return edges.groupby(["team_id", "passer_id", "scorer_id"], as_index=False).agg(
        ast=("pts", "size"), pts=("pts", "sum"), games=("game_id", "nunique"))


def archetype_network(net: pd.DataFrame, arch: dict[int, str]) -> pd.DataFrame:
    """Pasör arketipi → bitirici arketipi: asist ve sayı toplamı + pasörün asistlerinin yüzde kaçı bu arketipe gitti.
    Arketipi bilinmeyen oyuncu içeren kenar atlanır."""
    cols = ["passer_arch", "scorer_arch", "ast", "pts", "share_of_passer"]
    if net.empty or not arch:
        return pd.DataFrame(columns=cols)
    d = net.assign(passer_arch=net["passer_id"].map(arch), scorer_arch=net["scorer_id"].map(arch)).dropna(
        subset=["passer_arch", "scorer_arch"])
    if d.empty:
        return pd.DataFrame(columns=cols)
    g = d.groupby(["passer_arch", "scorer_arch"], as_index=False)[["ast", "pts"]].sum()
    g["share_of_passer"] = (g["ast"] / g.groupby("passer_arch")["ast"].transform("sum")).round(4)
    return g[cols]
