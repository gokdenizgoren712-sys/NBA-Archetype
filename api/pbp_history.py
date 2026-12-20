"""F1 — Takım tarihi API'si: Elo, Scorigami, Margins, One of One. /api/history/*

Yalnız TÜRETİLMİŞ dosyaları okur (season_data/pbp/derived/, src/pbp/derived.py üretir); ağ yok.
Dosya yoksa 503 history.no_data (ilk türetme turu bitene kadar). Okuma (yol, mtime) anahtarında önbellekli.
Pozisyon ve oyuncu arketipi bu fazda yok (F2+); sorgular yalnız takım/skor/oyuncu-çizgisi.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import pandas as pd
from fastapi import APIRouter, Query

from src.pbp import derived as drv
from src.pbp import history as hist

from .errors import api_error

router = APIRouter(prefix="/api/history", tags=["history"])

CHAMPIONS_NOTE = "champion Elo: şampiyon listesi henüz verilmedi (F2'de playoff sonuçlarından türetilecek)"


def _dir() -> Path:
    from .pbp_derive import derived_dir
    return derived_dir()


def invalidate() -> None:
    _read.cache_clear()


@lru_cache(maxsize=16)
def _read(path: str, mtime: float) -> pd.DataFrame:
    return pd.read_parquet(path)


def _load(name: str) -> pd.DataFrame:
    p = _dir() / f"_all__{name}.parquet"
    if not p.exists():
        raise api_error(503, "history.no_data", "History data is not built yet — try again later")
    return _read(str(p), p.stat().st_mtime)


def _meta() -> dict:
    return drv.read_meta(_dir()) or {}


def _season_label(start: int) -> str:
    return f"{int(start)}-{(int(start) + 1) % 100:02d}"


def _records(df: pd.DataFrame) -> list[dict]:
    return hist._records(df)


# ── Elo ─────────────────────────────────────────────────────────────────────

def _elo_obj() -> dict:
    return {"games": _load("elo_games"), "seasons": _load("elo_seasons")}


@router.get("/elo/leaderboard")
def elo_leaderboard(kind: str = Query("peak", pattern="^(peak|end)$"), limit: int = Query(25, ge=1, le=200)):
    """Tüm zamanların en yüksek Elo'lu takım-sezonları (zirve ya da sezon sonu)."""
    return {"kind": kind, "rows": hist.elo_leaderboard(_elo_obj(), kind, limit), "meta": _meta_slim()}


@router.get("/elo/current")
def elo_current(limit: int = Query(40, ge=1, le=100)):
    """Son maç sonrası franchise Elo'su (güncel sıralama)."""
    g = _load("elo_games")
    last = {}
    for r in g.itertuples(index=False):
        last[r.HOME_FR] = r.HOME_ELO_POST
        last[r.AWAY_FR] = r.AWAY_ELO_POST
    rows = sorted(({"franchise": f, "elo": round(float(v), 1)} for f, v in last.items()),
                  key=lambda x: -x["elo"])[:limit]
    return {"rows": rows, "as_of": str(g["GAME_DATE"].max()) if len(g) else None}


@router.get("/elo/team/{franchise}")
def elo_team(franchise: str):
    """Bir franchise'ın sezon sonu / zirve Elo serisi (franchise kısaltmasıyla: LAL, GSW, BKN…)."""
    s = _load("elo_seasons")
    sub = s[s["FRANCHISE"].str.upper() == franchise.upper()].sort_values("SEASON_START")
    if sub.empty:
        raise api_error(404, "history.team_not_found", "Franchise not found")
    return {"franchise": sub.iloc[0]["FRANCHISE"],
            "seasons": [{"season": _season_label(r.SEASON_START), "end_elo": float(r.END_ELO),
                         "peak_elo": float(r.PEAK_ELO), "peak_date": r.PEAK_DATE}
                        for r in sub.itertuples(index=False)]}


# ── Scorigami ───────────────────────────────────────────────────────────────

@router.get("/scorigami")
def scorigami(unique_only: bool = False, limit: int = Query(200, ge=1, le=5000)):
    """Skor ızgarası: her (kazanan, kaybeden) çifti kaç kez görüldü. unique_only: yalnız bir kez görülenler."""
    t = _load("scorigami")
    pairs = t[t["count"] == 1] if unique_only else t
    pairs = pairs.sort_values(["count", "winner"], ascending=[False, False]).head(limit) if not unique_only \
        else pairs.sort_values("first_date", ascending=False).head(limit)
    return {"games": int(t["count"].sum()), "distinct": int(len(t)), "unique": int((t["count"] == 1).sum()),
            "pairs": _records(pairs), "meta": _meta_slim()}


@router.get("/scorigami/lookup")
def scorigami_lookup(winner: int = Query(..., ge=1, le=300), loser: int = Query(..., ge=0, le=300)):
    """Bu skor daha önce görüldü mü? count=0 → yeni scorigami."""
    if loser >= winner:
        raise api_error(400, "history.invalid_score", "Winner score must be higher than loser score")
    t = _load("scorigami")
    hit = t[(t["winner"] == winner) & (t["loser"] == loser)]
    if hit.empty:
        return {"winner": winner, "loser": loser, "count": 0, "scorigami": True}
    r = hit.iloc[0]
    return {"winner": winner, "loser": loser, "count": int(r["count"]), "scorigami": False,
            "first_date": r["first_date"], "first_game_id": r["first_game_id"]}


@router.get("/scorigami/new")
def scorigami_new(date: str | None = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$")):
    """Verilen günde (ET) ilk kez görülen skorlar. Gün verilmezse en son maç günü."""
    g = _load("games")
    day = date or (str(g["GAME_DATE"].max()) if len(g) else "")
    return {"date": day, "new": hist.new_scorigamis(g, day) if day else []}


# ── Margins ─────────────────────────────────────────────────────────────────

@router.get("/margins")
def margins(limit: int = Query(25, ge=1, le=200), season: str | None = Query(None, pattern=r"^\d{4}-\d{2}$")):
    """Fark dağılımı + en büyük farklı / en yakın maçlar (sezona filtrelenebilir). Geri dönüşler F2."""
    g = _load("games")
    if season:
        g = g[g["SEASON"] == season]
    out = hist.margins(g, limit)
    out["season"] = season
    return out


# ── One of One ──────────────────────────────────────────────────────────────

@router.get("/one-of-one")
def one_of_one(limit: int = Query(50, ge=1, le=500), min_pts: int | None = Query(None, ge=0),
               player: str | None = Query(None, min_length=2, max_length=60)):
    """Oyuncu PTS-REB-AST çizgisi 1946'dan beri YALNIZ bir kez görülmüş maçlar (en yüksek puandan)."""
    t = _load("one_of_one")
    if min_pts is not None:
        t = t[t["pts"] >= min_pts]
    if player:
        t = t[t["player"].str.contains(player, case=False, regex=False)]
    t = t.sort_values(["pts", "date"], ascending=[False, False])
    return {"total": int(len(t)), "lines": _records(t.head(limit)), "meta": _meta_slim()}


def _meta_slim() -> dict:
    m = _meta()
    return {k: m.get(k) for k in ("first_season", "last_season", "last_game_date", "built_at") if k in m}
