# -*- coding: utf-8 -*-
"""ADP kıyası uç noktası — /api/fantasy/adp-compare (hesap: src/fantasy/adp_compare.py).

Yahoo sezon öncesi ADP'si ↔ sezon başından bugüne gerçekleşen değer sırası ↔ güncellenmiş projeksiyon sırası.
Kaynak maç logları sunucudaki sezon içi güncelleme işinin (api/fantasy_live.py → src/fantasy/update.py) her turda
yenilediği data/{season}__player_gamelogs.parquet; deploy'a girmez (ilk tur ~45 sn sonra yazar). Dosya yoksa 503.
Sonuç format + basis + min_gp + iki dosyanın mtime'ı anahtarıyla bellekte tutulur.
"""

from __future__ import annotations

import json
import threading
from collections import OrderedDict
from typing import Optional

import pandas as pd
from fastapi import APIRouter, HTTPException, Query

from config.fantasy_formats import LIMITS
from src.fantasy.adp_compare import compare
from src.fantasy.reference import adp_snapshot_date
from src.fantasy.projections import PTS_WEIGHTS

from .fantasy import DATA_DIR, MAX_LIMIT, SEASON, _filter, _fold, _load, _num, _preset, _valued  # noqa: F401

router = APIRouter()

GAMELOGS = DATA_DIR / f"{SEASON}__player_gamelogs.parquet"
VERDICTS = ("steal", "on_track", "bust", "undrafted", "small_sample")
SIGNALS = ("sell_high", "buy_low")
# Anahtar → (sütun, varsayılan "büyükten küçüğe"). edge: en büyük sürpriz önce.
SORT_KEYS = {"edge": ("EDGE", True), "adp": ("adp", False), "std_rank": ("STD_RANK", False),
             "ros_rank": ("ROS_RANK", False), "rank_diff": ("RANK_DIFF", True), "gp": ("GP", True),
             "fp_game": ("FP_GAME", True), "mpg": ("PROJ_MPG", True)}
_CACHE_MAX = 16
_lock = threading.Lock()
_cache: "OrderedDict[str, dict]" = OrderedDict()
_logs: dict = {"mtime": None, "df": None}


def _gamelogs() -> pd.DataFrame:
    if not GAMELOGS.exists():
        raise HTTPException(503, "Season-to-date game logs are not available yet. They refresh hourly once the season is under way.")
    m = GAMELOGS.stat().st_mtime
    with _lock:
        if _logs["mtime"] != m:
            _logs.update({"mtime": m, "df": pd.read_parquet(GAMELOGS)})
        return _logs["df"]


def _computed(fmt: dict, basis: str, min_gp: Optional[int]) -> dict:
    st = _load()
    cur = _gamelogs()
    key = json.dumps([fmt, basis, min_gp, st["mtime"], _logs["mtime"]], sort_keys=True, default=str)
    with _lock:
        if key in _cache:
            _cache.move_to_end(key)
            return _cache[key]
    if cur is None or len(cur) == 0 or int((cur["MIN"] > 0).sum()) == 0:
        raise HTTPException(503, "No games have been played yet this season.")
    res = compare(cur, _valued(fmt, (), "total"), st["proj"], fmt, st["team_weeks"], SEASON, basis=basis, min_gp=min_gp)
    rows = res["rows"]
    rows["RANK_DIFF"] = rows["adp"] - rows["STD_RANK"]
    rows["FP_GAME"] = sum(rows[k] * w for k, w in PTS_WEIGHTS.items() if k in rows.columns)
    res["as_of"] = str(cur.loc[cur["MIN"] > 0, "GAME_DATE"].max())
    with _lock:
        _cache[key] = res
        while len(_cache) > _CACHE_MAX:
            _cache.popitem(last=False)
    return res


def _row(r) -> dict:
    played = bool(r["GP"])
    pg = {"pts": _num(r.get("PTS"), 1), "reb": _num(r.get("REB"), 1), "ast": _num(r.get("AST"), 1),
          "stl": _num(r.get("STL"), 1), "blk": _num(r.get("BLK"), 1), "tov": _num(r.get("TOV"), 1),
          "fg3m": _num(r.get("FG3M"), 1), "fg_pct": _num(r.get("FG%"), 3), "ft_pct": _num(r.get("FT%"), 3)} if played else None
    pid = r.get("PLAYER_ID")
    return {
        "player_id": None if pd.isna(pid) else int(pid), "name": r["PLAYER_NAME"],
        "team": r.get("TEAM") if isinstance(r.get("TEAM"), str) else None,
        "eligible": [p for p in str(r.get("ELIGIBLE") or "").split(",") if p and p != "nan"],
        "archetype": r.get("ARCHETYPE") if isinstance(r.get("ARCHETYPE"), str) else None,
        "adp": _num(r["adp"], 1), "pct_drafted": _num(r.get("pct_drafted"), 0),
        "adp_reliable": bool(r["reliable"]) if not pd.isna(r.get("reliable")) else None,
        "status": r.get("tag") or None if isinstance(r.get("tag"), str) else None,
        "gp": int(r["GP"]), "team_gp": int(r["TEAM_GP"]) if not pd.isna(r["TEAM_GP"]) else None,
        "gp_share": _num(r.get("GP_SHARE"), 3), "mpg": _num(r.get("PROJ_MPG"), 1) if played else None,
        "per_game": pg, "fp_game": _num(r.get("FP_GAME"), 1) if played else None,
        "std_rank": _num(r["STD_RANK"], 0), "std_rank_total": _num(r.get("STD_RANK_TOTAL"), 0),
        "std_rank_per_game": _num(r.get("STD_RANK_PG"), 0), "ros_rank": _num(r.get("ROS_RANK"), 0),
        "rank_diff": _num(r.get("RANK_DIFF"), 1), "edge": _num(r.get("EDGE"), 3),
        "verdict": r["VERDICT"], "signal": r["SIGNAL"] if isinstance(r.get("SIGNAL"), str) else None,
        "cause": r["CAUSE"] if isinstance(r.get("CAUSE"), str) else None,
    }


@router.get("/adp-compare")
def fantasy_adp_compare(
    format: str = Query("yahoo_h2h_9cat"),
    teams: Optional[int] = Query(None, ge=LIMITS["teams"][0], le=LIMITS["teams"][1]),
    basis: str = Query("total", pattern="^(total|per_game)$", description="total counts games played; per_game ranks production only"),
    min_gp: Optional[int] = Query(None, ge=1, le=82, description="per_game: minimum games (default: 25% of team games, at least 5)"),
    verdict: Optional[str] = Query(None, pattern="^(steal|on_track|bust|undrafted|small_sample)$"),
    signal: Optional[str] = Query(None, pattern="^(sell_high|buy_low)$"),
    position: Optional[str] = Query(None, pattern="^(PG|SG|SF|PF|C|pg|sg|sf|pf|c)$"),
    team: Optional[str] = Query(None, max_length=4),
    search: Optional[str] = Query(None, max_length=60),
    sort: Optional[str] = Query(None, max_length=12, description="edge, adp, std_rank, ros_rank, rank_diff, gp, fp_game, mpg"),
    dir: Optional[str] = Query(None, pattern="^(asc|desc)$"),
    limit: int = Query(100, ge=1, le=MAX_LIMIT),
    offset: int = Query(0, ge=0),
):
    fmt = _preset(format, teams)
    res = _computed(fmt, basis, min_gp)
    df = res["rows"]
    counts = {v: int((df["VERDICT"] == v).sum()) for v in VERDICTS}
    sig_counts = {s: int((df["SIGNAL"] == s).sum()) for s in SIGNALS}
    if verdict:
        df = df[df["VERDICT"] == verdict]
    if signal:
        df = df[df["SIGNAL"] == signal]
    if position:
        pos = position.upper()
        df = df[df["ELIGIBLE"].fillna("").astype(str).str.split(",").apply(lambda xs: pos in xs)]
    if team:
        df = df[df["TEAM"] == team.upper()]
    if search:
        q = _fold(search)
        df = df[df["PLAYER_NAME"].map(_fold).str.contains(q, regex=False)]
    if sort and sort not in SORT_KEYS:
        raise HTTPException(422, f"Unknown sort '{sort}'. Options: {', '.join(SORT_KEYS)}")
    if sort:
        col, desc = SORT_KEYS[sort]
        if dir:
            desc = dir == "desc"
        df = df.sort_values(col, ascending=not desc, kind="mergesort", na_position="last")
        out_sort, out_dir = sort, "desc" if desc else "asc"
    else:
        # Varsayılan: ADP sırası (draft tahtası gibi), ADP'siz "waiver gem"ler gerçekleşen sıralarıyla sonda.
        df = df.assign(_k=df["adp"].fillna(10_000 + df["STD_RANK"].fillna(0))).sort_values("_k", kind="mergesort")
        out_sort, out_dir = "adp", "asc"
    page = df.iloc[offset: offset + limit]
    return {
        "season": SEASON, "format": fmt, "basis": basis, "as_of": res["as_of"],
        "team_games": _num(res["team_games"], 1), "min_gp": res["min_gp"], "undrafted_cut": _num(res.get("undrafted_cut"), 0),
        "counts": counts, "signals": sig_counts, "total_players": int(len(res["rows"])), "matched": int(len(df)),
        "offset": offset, "limit": limit, "sort": out_sort, "direction": out_dir,
        "adp_snapshot": adp_snapshot_date(SEASON),
        "notes": ["ADP is Yahoo's preseason average draft position (snapshot date above).",
                  "Season-to-date rank uses only games played so far, valued with the same engine as our projections.",
                  "Rest-of-season rank is our updated projection: the preseason prior blended with the games played."],
        "players": [_row(r) for _, r in page.iterrows()],
    }


# ── Takas önerileri (Sell high / Buy low → takas analizörü) ─────────────────

from src.fantasy.trade_ideas import signal_map, trade_ideas  # noqa: E402

from .fantasy_draft import SimBody, _board, _check_slot, _league_rosters, _player, _resolve  # noqa: E402


@router.post("/trade/ideas")
def fantasy_trade_ideas(body: SimBody):
    """Takas sayfasıyla aynı kadro kaynağı (picks / roster + league_seed). Kadrodaki oyuncuların sinyalleri ve
    paket öneriler (1×1, 2×1, 1×2, 3×2, 2×3); kararı /trade/analyze verir. Sezon içi veri yoksa 503 (sayfa paneli gizler)."""
    fmt = _resolve(body.format, body.teams)
    b = _board(fmt, body.basis)
    _check_slot(b, body.slot)
    rosters, mode = _league_rosters(b, body)
    res = _computed(fmt, "total", None)
    rows = res["rows"]
    rostered = {p for r in rosters.values() for p in r}
    out = trade_ideas(rows, rosters, body.slot, n_pool=b.teams * b.rounds, teams=b.teams)
    info = lambda x: {**_player(b, x["player_id"]), **x} if x["player_id"] in b.row else x   # noqa: E731
    for i in out["ideas"]:
        i["give_info"], i["get_info"] = [info(x) for x in i["give_info"]], [info(x) for x in i["get_info"]]
    return {"season": SEASON, "slot": body.slot, "mode": mode, "as_of": res["as_of"],
            "signals": {str(k): v for k, v in signal_map(rows, rostered).items()},
            "sell_high": [info(x) for x in out["sell_high"]], "buy_low": [info(x) for x in out["buy_low"]],
            "ideas": out["ideas"], "shapes": out["shapes"], "unit_note": out["unit_note"]}
