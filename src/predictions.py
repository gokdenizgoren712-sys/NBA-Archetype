# -*- coding: utf-8 -*-
"""Predictions motoru — saf pandas, ağ/DB yok. Girdi: sezon skor tablosu (+ takım sıralaması, +önceki sezon isimleri).

Uygunluk sabit maç eşiğine DEĞİL takımın oynadığı maça bağlı (config/predictions.py): havuz = takım maçlarının
POOL_GP_SHARE'i + dakika tabanı; 65 maç kuralı = "kalan maçlarla 65'e ULAŞABİLİR mi" (`can_reach`), tempo = "bu hızla 65'i
geçer mi" (`on_pace`). Bileşenler havuz içi persantil; ağırlıklar config'de.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from config import predictions as cfg


def _pos5(df: pd.DataFrame) -> pd.Series:
    from score_compat import assign_pos5
    return assign_pos5(df)


def team_games(df: pd.DataFrame, standings: pd.DataFrame | None) -> dict[str, int]:
    """Takımın oynadığı maç: sıralama (W+L) varsa o, yoksa takım oyuncularının en yüksek GP'si."""
    out: dict[str, int] = {}
    if standings is not None and len(standings) and {"TeamSlug", "WINS", "LOSSES"} <= set(standings.columns):
        by_slug = {r["TeamSlug"]: int(r["WINS"]) + int(r["LOSSES"]) for _, r in standings.iterrows()}
        for abbr, (_, slug) in cfg.TEAMS.items():
            if slug in by_slug and by_slug[slug] > 0:
                out[abbr] = by_slug[slug]
    mx = df.groupby("TEAM_ABBREVIATION")["GP"].max()
    for abbr, g in mx.items():
        out.setdefault(abbr, int(g))
    return out


def team_record(standings: pd.DataFrame | None) -> dict[str, tuple[int, int]]:
    out: dict[str, tuple[int, int]] = {}
    if standings is None or not len(standings) or "TeamSlug" not in standings.columns:
        return out
    by_slug = {r["TeamSlug"]: (int(r["WINS"]), int(r["LOSSES"])) for _, r in standings.iterrows()}
    for abbr, (_, slug) in cfg.TEAMS.items():
        if slug in by_slug:
            out[abbr] = by_slug[slug]
    return out


def prepare(df: pd.DataFrame, standings: pd.DataFrame | None = None) -> pd.DataFrame:
    """Uygunluk + projeksiyon sütunları ekler (tüm oyuncular, filtre yok)."""
    d = df.copy()
    d = d[d["TEAM_ABBREVIATION"].isin(cfg.TEAMS)].copy()
    d["POS5"] = _pos5(d)
    tg = team_games(d, standings)
    rec = team_record(standings)
    d["team_gp"] = d["TEAM_ABBREVIATION"].map(tg).fillna(d["GP"].max()).clip(lower=1)
    left = (cfg.SEASON_GAMES - d["team_gp"]).clip(lower=0)
    d["proj_gp"] = d["GP"] + left * (d["GP"] / d["team_gp"])
    d["can_reach"] = (d["GP"] + left) >= cfg.AWARD_MIN_GAMES
    d["on_pace"] = d["proj_gp"] >= cfg.AWARD_MIN_GAMES
    d["avail"] = (d["proj_gp"] / cfg.AWARD_MIN_GAMES).clip(upper=1.0)
    d["conf"] = d["TEAM_ABBREVIATION"].map(lambda t: cfg.TEAMS[t][0])
    d["team_win"] = d["TEAM_ABBREVIATION"].map(lambda t: (rec[t][0] / max(1, sum(rec[t]))) if t in rec else np.nan)
    d["team_w"] = d["TEAM_ABBREVIATION"].map(lambda t: rec.get(t, (None, None))[0])
    d["team_l"] = d["TEAM_ABBREVIATION"].map(lambda t: rec.get(t, (None, None))[1])
    d["in_pool"] = (d["GP"] >= cfg.POOL_GP_SHARE * d["team_gp"]) & (d["MIN"] >= cfg.POOL_MIN_MPG)
    return d


def _pct(s: pd.Series) -> pd.Series:
    return s.rank(pct=True, na_option="keep").fillna(0.0)


def _top_label(p: float) -> str:
    return f"top {max(1, int(round((1 - p) * 100)))}%"


def composite(pool: pd.DataFrame, weights: dict) -> pd.DataFrame:
    """Havuz içi persantil bileşenleri + ağırlıklı skor (0-100)."""
    p = pool.copy()
    p["c_overall"] = _pct(p["overall_score"])
    p["c_bpm"] = _pct(p["BPM"]) if "BPM" in p else 0.0
    have_team = p["team_win"].notna().any()
    p["c_team"] = _pct(p["team_win"]) if have_team else 0.5          # sıralama verisi yoksa nötr
    w = dict(weights)
    p["pred_score"] = 100.0 * (w["overall"] * p["c_overall"] + w["bpm"] * p["c_bpm"] + w["team"] * p["c_team"] + w["avail"] * p["avail"])
    return p


def why(row: pd.Series) -> str:
    """Gerekçe: arketip + öne çıkan persantiller (+ takım ve tempo)."""
    bits = [f"{row['primary_arch']}", f"overall {int(round(row['overall_score'] * 100))} ({_top_label(row['c_overall'])})"]
    if pd.notna(row.get("BPM")):
        bits.append(f"BPM {row['BPM']:+.1f} ({_top_label(row['c_bpm'])})")
    if pd.notna(row.get("team_w")):
        bits.append(f"team {int(row['team_w'])}-{int(row['team_l'])}")
    bits.append("on pace for 65+ games" if row["on_pace"] else f"on pace for {int(round(row['proj_gp']))} games")
    return " · ".join(bits)


def card(row: pd.Series) -> dict:
    pc = {"PLAYER_NAME": row["PLAYER_NAME"], "TEAM_ABBREVIATION": row["TEAM_ABBREVIATION"], "POSITION": row["POS5"],
          "primary_arch": row["primary_arch"], "GP": int(row["GP"]), "overall_score": round(float(row["overall_score"]), 3)}
    for k in ("PTS", "REB", "AST"):
        if k in row.index and pd.notna(row[k]):
            pc[k] = round(float(row[k]), 1)
    return pc


def _item(row: pd.Series, rank: int | None = None) -> dict:
    out = {"name": row["PLAYER_NAME"], "team": row["TEAM_ABBREVIATION"], "pos": row["POS5"], "arch": row["primary_arch"],
           "conf": row["conf"], "score": round(float(row["pred_score"]), 1), "gp": int(row["GP"]),
           "on_pace": bool(row["on_pace"]), "can_reach": bool(row["can_reach"]), "why": why(row), "card": card(row)}
    if rank is not None:
        out["rank"] = rank
    return out


def eligible(d: pd.DataFrame, need_reach: bool = True) -> pd.DataFrame:
    e = d[d["in_pool"] & d["overall_score"].notna() & d["primary_arch"].notna()]
    return e[e["can_reach"]] if need_reach else e


def mvp_ladder(d: pd.DataFrame, size: int = cfg.LADDER_SIZE) -> list[dict]:
    pool = composite(eligible(d), cfg.WEIGHTS["mvp"])
    top = pool.sort_values(["pred_score", "PLAYER_NAME"], ascending=[False, True]).head(size)
    return [_item(r, i + 1) for i, (_, r) in enumerate(top.iterrows())]


def all_star(d: pd.DataFrame) -> dict:
    """Konferans başına: 2 guard + 3 frontcourt starter + 7 yedek (PG/SG → guard, SF/PF/C → frontcourt)."""
    pool = composite(eligible(d, need_reach=False), cfg.WEIGHTS["all_star"])
    out = {}
    for conf in ("East", "West"):
        c = pool[pool["conf"] == conf].sort_values(["pred_score", "PLAYER_NAME"], ascending=[False, True])
        g = c[c["POS5"].isin(cfg.GUARD_POS)].head(cfg.STARTER_GUARDS)
        f = c[c["POS5"].isin(cfg.FRONT_POS)].head(cfg.STARTER_FRONT)
        starters = pd.concat([g, f]).sort_values("pred_score", ascending=False)
        bench = c[~c["PLAYER_NAME"].isin(starters["PLAYER_NAME"])].head(cfg.RESERVES)
        out[conf] = {"starters": [_item(r) for _, r in starters.iterrows()], "reserves": [_item(r) for _, r in bench.iterrows()]}
    return out


def all_nba(d: pd.DataFrame) -> dict:
    """Pozisyonsuz 15 → 3×5. Uygunluk: kalan maçlarla 65'e ulaşılabilir (can_reach); on_pace tempo işareti."""
    pool = composite(eligible(d), cfg.WEIGHTS["all_nba"])
    top = pool.sort_values(["pred_score", "PLAYER_NAME"], ascending=[False, True]).head(15)
    items = [_item(r) for _, r in top.iterrows()]
    return {"first": items[:5], "second": items[5:10], "third": items[10:15]}


def awards(d: pd.DataFrame, prev: pd.DataFrame | None = None, seen_before: set | None = None) -> dict:
    """DPOY / 6MOY / MIP / ROY mini merdivenleri. Veri yoksa ilgili ödül boş liste + `note`."""
    n = cfg.AWARD_LADDER_SIZE
    out: dict[str, dict] = {}
    base = eligible(d)

    def ladder(frame: pd.DataFrame) -> list[dict]:
        t = frame.sort_values(["pred_score", "PLAYER_NAME"], ascending=[False, True]).head(n)
        return [_item(r, i + 1) for i, (_, r) in enumerate(t.iterrows())]

    # DPOY
    p = base.copy()
    arch = p[["score_Anchor", "score_Stopper"]].max(axis=1) if {"score_Anchor", "score_Stopper"} <= set(p.columns) else p["overall_score"]
    stocks = (p.get("STL", 0) + p.get("BLK", 0)) if "STL" in p else pd.Series(0.0, index=p.index)
    w = cfg.DPOY_WEIGHTS
    p["c_overall"], p["c_bpm"] = _pct(p["overall_score"]), _pct(p["BPM"]) if "BPM" in p else 0.0
    p["pred_score"] = 100 * (w["arch"] * _pct(arch) + w["dbpm"] * _pct(p["DBPM"]) + w["stocks"] * _pct(stocks) + w["avail"] * p["avail"])
    out["dpoy"] = {"title": "Defensive Player", "items": ladder(p)}
    # 6MOY: takım içi dakika sıralamasında ilk 5 dışı
    rank_in_team = d.groupby("TEAM_ABBREVIATION")["MIN"].rank(ascending=False, method="first")
    bench = composite(base[rank_in_team.reindex(base.index) > 5], cfg.SIXTH_WEIGHTS | {"team": 0.0})
    out["sixth"] = {"title": "Sixth Man", "items": ladder(bench)}
    # MIP: önceki sezona göre overall artışı
    if prev is not None and len(prev):
        before = prev.drop_duplicates("PLAYER_NAME").set_index("PLAYER_NAME")["overall_score"]
        m = base[base["PLAYER_NAME"].isin(before.index)].copy()
        m["delta"] = m["overall_score"].to_numpy() - before.reindex(m["PLAYER_NAME"]).to_numpy()
        m["c_overall"], m["c_bpm"] = _pct(m["overall_score"]), _pct(m["BPM"]) if "BPM" in m else 0.0
        w = cfg.MIP_WEIGHTS
        m["pred_score"] = 100 * (w["delta"] * _pct(m["delta"]) + w["overall"] * m["c_overall"] + w["avail"] * m["avail"])
        out["mip"] = {"title": "Most Improved", "items": ladder(m)}
    else:
        out["mip"] = {"title": "Most Improved", "items": [], "note": "Needs last season's data."}
    # ROY: önceki hiçbir sezonda görülmemiş oyuncular
    if seen_before:
        r = base[~base["PLAYER_NAME"].isin(seen_before)]
        out["roy"] = {"title": "Rookie of the Year", "items": ladder(composite(r, cfg.ROY_WEIGHTS | {"team": 0.0})) if len(r) else [],
                      "note": None if len(r) else "No eligible rookies yet."}
    else:
        out["roy"] = {"title": "Rookie of the Year", "items": [], "note": "Needs earlier seasons to spot rookies."}
    return out
