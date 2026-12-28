# -*- coding: utf-8 -*-
"""Predictions — Primary Arch veri destekli MVP Ladder / All-Star / All-NBA / ödül merdivenleri.

/api/predictions/{mvp|all-star|all-nba|awards}. Sezon = season_data.current_season() (sabit yazılmaz). Günlük önbellek
(gün + dosya mtime anahtarı). Veri yoksa boş + `message`. MVP için günlük anlık görüntü (prediction_snapshots) → rising/falling.
Mantık src/predictions.py, ağırlıklar config/predictions.py.
"""

from __future__ import annotations

import json
import sys
from functools import lru_cache
from pathlib import Path

import pandas as pd
from fastapi import APIRouter, HTTPException

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT, ROOT / "src"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from src import predictions as pr  # noqa: E402
from src.arcade.common import day_key  # noqa: E402

from . import season_data  # noqa: E402
from .db import get_conn  # noqa: E402

router = APIRouter(prefix="/api/predictions", tags=["Predictions"])
KINDS = ("mvp", "all-star", "all-nba", "awards")


def _mtime(p: Path) -> float:
    return p.stat().st_mtime if p.exists() else 0.0


@lru_cache(maxsize=4)
def _read(path: str, _mtime_key: float) -> pd.DataFrame:
    return pd.read_parquet(path)


def _frame(season: str, name: str) -> pd.DataFrame | None:
    p = season_data.season_file(season, name)
    return _read(str(p), _mtime(p)) if p.exists() else None


def _previous_season(season: str) -> str | None:
    olds = [s for s in season_data.scored_seasons() if s < season]
    return max(olds) if olds else None


def _seen_before(season: str) -> set:
    names: set = set()
    hist = ROOT / "data" / "historical__labeled.parquet"
    if hist.exists():
        h = _read(str(hist), _mtime(hist))
        names |= set(h.loc[h["SEASON"] < season, "PLAYER_NAME"]) if "SEASON" in h.columns else set()
    for s in season_data.scored_seasons():
        if s < season:
            f = _frame(s, "player_scores")
            if f is not None:
                names |= set(f["PLAYER_NAME"])
    return names


def _movement(kind: str, season: str, today: str, items: list[dict]) -> None:
    """Önceki günün anlık görüntüsüne göre `move` (+yükseldi / -düştü / None yeni) yazar; bugünün görüntüsünü saklar."""
    ranks = {i["name"]: i["rank"] for i in items}
    try:
        with get_conn() as c:
            row = c.execute("SELECT payload_json FROM prediction_snapshots WHERE kind=? AND season=? AND day<? ORDER BY day DESC LIMIT 1",
                            (kind, season, today)).fetchone()
            prev = json.loads(row["payload_json"]) if row else None
            c.execute("INSERT INTO prediction_snapshots(kind, season, day, payload_json) VALUES (?,?,?,?) "
                      "ON CONFLICT(kind, season, day) DO UPDATE SET payload_json=excluded.payload_json",
                      (kind, season, today, json.dumps(ranks)))
    except Exception:
        prev = None
    for i in items:
        i["move"] = None if prev is None or i["name"] not in prev else prev[i["name"]] - i["rank"]
        i["is_new"] = prev is not None and i["name"] not in prev


@lru_cache(maxsize=16)
def _compute(kind: str, season: str, day: str, sig: tuple) -> dict:
    scores = _frame(season, "player_scores")
    base = {"kind": kind, "season": season, "day": day, "message": None, "team_record": False}
    if scores is None or not len(scores):
        return {**base, "message": "Season data isn't available yet.", "items": [], "data": None}
    standings = _frame(season, "team_standings")
    d = pr.prepare(scores, standings)
    base["team_record"] = bool(d["team_win"].notna().any())
    if not base["team_record"]:
        base["message"] = "Team records aren't available for this season yet — the team-wins weight is neutral."
    if kind == "mvp":
        items = pr.mvp_ladder(d)
        _movement("mvp", season, day, items)
        return {**base, "items": items}
    if kind == "all-star":
        return {**base, **pr.all_star(d)}
    if kind == "all-nba":
        return {**base, **pr.all_nba(d)}
    prev_s = _previous_season(season)
    prev = _frame(prev_s, "player_scores") if prev_s else None
    return {**base, "awards": pr.awards(d, prev, _seen_before(season))}


def _sig(season: str) -> tuple:
    return tuple(_mtime(season_data.season_file(season, n)) for n in ("player_scores", "team_standings"))


@router.get("/{kind}")
def get_prediction(kind: str):
    if kind not in KINDS:
        raise HTTPException(404, f"Unknown prediction '{kind}'")
    season = season_data.current_season()
    return _compute(kind, season, day_key(), _sig(season))
