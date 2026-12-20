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
    """Son maç sonrası franchise Elo'su — YALNIZ en son sezonda maçı olan (aktif) franchise'lar, güncel kodlarla.
    Feshedilmiş takımlar (Anderson Packers vb.) burada yok, tarih uçlarında (elo/team, leaderboard) kalır."""
    g = _load("elo_games")
    if g.empty:
        return {"rows": [], "as_of": None}
    latest = g["SEASON_START"].max()
    cur = g[g["SEASON_START"] == latest]
    active = set(cur["HOME_FR"]) | set(cur["AWAY_FR"])
    last = {}
    for r in g.itertuples(index=False):
        last[r.HOME_FR] = r.HOME_ELO_POST
        last[r.AWAY_FR] = r.AWAY_ELO_POST
    rows = sorted(({"franchise": f, "elo": round(float(v), 1)} for f, v in last.items() if f in active),
                  key=lambda x: -x["elo"])[:limit]
    return {"rows": rows, "as_of": str(g["GAME_DATE"].max()), "season": _season_label(latest)}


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


@router.get("/elo/champions")
def elo_champions():
    """Şampiyonun (playoff'un son maçını kazanan) sezon sonu Elo'su ve o sezonki lig sırası."""
    games = _load("games")
    return {"rows": hist.champion_elo(_elo_obj(), hist.champions_from_games(games))}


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


# ── F2: kazanma olasılığı, Worth Watching, Heartbreak, en büyük şutlar, Closers ─────────

import json  # noqa: E402
import re  # noqa: E402

from src.pbp import common, f2  # noqa: E402

_SEASON_RE = re.compile(r"^\d{4}-\d{2}$")


def _season_of_game(game_id: str) -> str | None:
    """NBA maç kimliği 00SYY... (S: tür, YY: sezon başlangıç yılının son 2 hanesi)."""
    if not re.fullmatch(r"\d{10}", game_id):
        return None
    yy = int(game_id[3:5])
    start = 1900 + yy if yy >= 46 else 2000 + yy
    return common.season_label(start)


def _season_file(season: str, name: str) -> pd.DataFrame:
    p = _dir() / f"{season}__{name}.parquet"
    if not p.exists():
        raise api_error(503, "history.no_data", "History data is not built yet — try again later")
    return _read(str(p), p.stat().st_mtime)


def _json_file(name: str) -> dict:
    p = _dir() / name
    if not p.exists():
        raise api_error(503, "history.no_data", "History data is not built yet — try again later")
    return json.loads(p.read_text(encoding="utf-8"))


def _latest_f2_season() -> str:
    m = _json_file("_f2_meta.json")
    seasons = m.get("seasons_built") or []
    if not seasons:
        raise api_error(503, "history.no_data", "History data is not built yet — try again later")
    return sorted(seasons)[-1]


def _season_arg(season: str | None) -> str:
    if season is None:
        return _latest_f2_season()
    if not _SEASON_RE.match(season):
        raise api_error(400, "history.invalid_season", "Season must look like 2025-26")
    return season


def _ww_row(r) -> dict:
    """Sonucu açıklamayan Worth Watching satırı: puan + etiketler (skor/kazanan YOK)."""
    return {"game_id": r["game_id"], "worth_watching": float(r["worth_watching"]), "tags": f2.tags(r)}


@router.get("/wp/model")
def wp_model():
    """Kazanma olasılığı modeli: katsayılar + walk-forward Brier ve kalibrasyon (sezon s, s'den önceki sezonlarla eğitilmiş)."""
    m = _json_file("_all__wp_model.json")
    return {"features": m["model"]["features"], "coef": m["model"]["coef"], "intercept": m["model"]["intercept"],
            "trained_games": m["model"]["games"], "trained_at": m.get("trained_at"), "walk_forward": m["walk_forward"]}


@router.get("/worth-watching/{game_id}")
def worth_watching(game_id: str):
    """Worth Watching? 1–10 — sonucu açıklamadan. NBA maç kimliğiyle (RankIt `provider_match_id` ile aynı)."""
    season = _season_of_game(game_id)
    if season is None:
        raise api_error(400, "history.invalid_game_id", "Game id must be a 10-digit NBA game id")
    m = _season_file(season, "game_metrics")
    hit = m[m["game_id"] == game_id]
    if hit.empty:
        raise api_error(404, "history.game_not_found", "Game not found")
    r = hit.iloc[0]
    return {**_ww_row(r), "season": season, "coverage": {"used": int(r["coverage_used"]), "games": int(r["coverage_games"])}}


@router.get("/worth-watching/rankit/{match_id}")
def worth_watching_rankit(match_id: int):
    """RankIt maç kimliği (rankit_matches.id) → NBA game_id (provider='nba') → Worth Watching."""
    from .db import get_conn
    with get_conn() as conn:
        row = conn.execute("SELECT provider, provider_match_id FROM rankit_matches WHERE id=?", (match_id,)).fetchone()
    if not row or row[0] != "nba" or not row[1]:
        raise api_error(404, "history.game_not_found", "Game not found")
    return worth_watching(str(row[1]))


@router.get("/worth-watching")
def worth_watching_day(date: str | None = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$"), season: str | None = None,
                       min_score: float = Query(0, ge=0, le=10), limit: int = Query(30, ge=1, le=200)):
    """Bir günün maçları ya da sezonun en izlenesi — skor/kazanan YOK. Takım kısaltmaları var (spoiler değil)."""
    games = _load("games")
    if date:
        day = games[games["GAME_DATE"] == date]
        if day.empty:
            return {"date": date, "games": []}
        start = int(date[:4]) if int(date[5:7]) >= 8 else int(date[:4]) - 1
        m = _season_file(common.season_label(start), "game_metrics")
        m = m[m["game_id"].isin(day["GAME_ID"])]
    else:
        m = _season_file(_season_arg(season), "game_metrics")
    m = m[m["worth_watching"] >= min_score].sort_values("worth_watching", ascending=False).head(limit)
    teams = games.set_index("GAME_ID")[["GAME_DATE", "HOME", "AWAY"]]
    rows = []
    for r in m.to_dict("records"):
        t = teams.loc[r["game_id"]] if r["game_id"] in teams.index else None
        rows.append({**_ww_row(r), "date": None if t is None else t["GAME_DATE"],
                     "home": None if t is None else t["HOME"], "away": None if t is None else t["AWAY"]})
    return {"date": date, "season": season, "games": rows}


def _top_games(season: str, col: str, limit: int, ascending: bool = False) -> list[dict]:
    m = _season_file(season, "game_metrics").sort_values(col, ascending=ascending).head(limit)
    games = _load("games").set_index("GAME_ID")
    out = []
    for r in m.to_dict("records"):
        g = games.loc[r["game_id"]] if r["game_id"] in games.index else None
        out.append({"game_id": r["game_id"], "date": None if g is None else g["GAME_DATE"],
                    "home": None if g is None else g["HOME"], "away": None if g is None else g["AWAY"],
                    "home_pts": None if g is None else int(g["HOME_PTS"]), "away_pts": None if g is None else int(g["AWAY_PTS"]),
                    col: float(r[col]), "worth_watching": float(r["worth_watching"]), "tags": f2.tags(r)})
    return out


@router.get("/craziest")
def craziest(season: str | None = Query(None), limit: int = Query(20, ge=1, le=100)):
    """Sezonun en çılgın maçları (kazanma olasılığındaki toplam hareket). Sonuç açıklanır — spoiler uyarısı arayüzde."""
    s = _season_arg(season)
    return {"season": s, "games": _top_games(s, "excitement", limit)}


@router.get("/heartbreak")
def heartbreak(season: str | None = Query(None), limit: int = Query(20, ge=1, le=100)):
    """Heartbreak Index: kaybeden takımın son 5 dakikadaki en yüksek kazanma olasılığı (0-100)."""
    s = _season_arg(season)
    return {"season": s, "games": _top_games(s, "heartbreak", limit)}


@router.get("/biggest-shots")
def biggest_shots(season: str | None = Query(None), limit: int = Query(20, ge=1, le=100)):
    """Sezonun en büyük WPA'lı skor olayları."""
    s = _season_arg(season)
    e = _season_file(s, "wpa_events").copy()
    e["abs"] = e["wpa"].abs()
    e = e.sort_values("abs", ascending=False).head(limit).drop(columns="abs")
    return {"season": s, "shots": _records(e)}


@router.get("/closers")
def closers(season: str | None = Query(None), limit: int = Query(25, ge=1, le=200),
            min_clutch_pts: int = Query(10, ge=0), archetype: str | None = Query(None, max_length=40),
            sort: str = Query("wpa", pattern="^(wpa|pts)$")):
    """Clutch (son 5 dk, ±5): oyuncu başına puan ve WPA, o sezonun primary_arch rozetiyle; archetype= süzgeci."""
    s = _season_arg(season)
    c = _season_file(s, "closers")
    c = c[c["clutch_pts"] >= min_clutch_pts].copy()
    amap = common.load_archetype_map(s)
    c["archetype"] = c["person_id"].map(amap)
    if archetype:
        c = c[c["archetype"].fillna("").str.lower() == archetype.lower()]
    c = c.sort_values("clutch_wpa" if sort == "wpa" else "clutch_pts", ascending=False).head(limit)
    return {"season": s, "archetypes_available": bool(amap), "players": _records(c)}


@router.get("/closers/archetypes")
def closers_by_archetype(season: str | None = Query(None), min_clutch_pts: int = Query(10, ge=0)):
    """Arketip başına clutch toplamı: hangi arketip son dakikalarda değer üretiyor."""
    s = _season_arg(season)
    c = _season_file(s, "closers")
    c = c[c["clutch_pts"] >= min_clutch_pts].copy()
    c["archetype"] = c["person_id"].map(common.load_archetype_map(s))
    g = c.dropna(subset=["archetype"]).groupby("archetype").agg(
        players=("person_id", "nunique"), clutch_pts=("clutch_pts", "sum"), clutch_wpa=("clutch_wpa", "sum")).reset_index()
    g["wpa_per_player"] = (g["clutch_wpa"] / g["players"]).round(4)
    g["clutch_wpa"] = g["clutch_wpa"].round(4)
    return {"season": s, "archetypes": _records(g.sort_values("wpa_per_player", ascending=False))}
