"""F1 — Takım tarihi API'si: Elo, Scorigami, Margins, One of One. /api/history/*

Yalnız TÜRETİLMİŞ dosyaları okur (season_data/pbp/derived/, src/pbp/derived.py üretir); ağ yok.
Dosya yoksa 503 history.no_data (ilk türetme turu bitene kadar). Okuma (yol, mtime) anahtarında önbellekli.
Pozisyon ve oyuncu arketipi bu fazda yok (F2+); sorgular yalnız takım/skor/oyuncu-çizgisi.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import pandas as pd
from fastapi import APIRouter, Path, Query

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


def _meta_json(name: str) -> dict:
    """Meta dosyası yoksa/bozuksa boş sözlük (sezon listesi ucu 503 vermesin)."""
    try:
        p = _dir() / name
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    except Exception:                                   # noqa: BLE001
        return {}


@router.get("/seasons")
def seasons():
    """Türetilmiş sezon listeleri (sezon seçiciler yalnız dolu sezonları göstersin): F1..F4 + arketip sezonları."""
    f1 = _meta()
    f2, f3, f4 = _meta_json("_f2_meta.json"), _meta_json("_f3_meta.json"), _meta_json("_f4_meta.json")
    rp = _meta_json("_rapm_meta.json")
    f1_seasons: list[str] = []
    p = _dir() / "_all__games.parquet"
    if p.exists():
        d = _read(str(p), p.stat().st_mtime)
        if "SEASON" in d.columns:
            f1_seasons = sorted({str(x) for x in d["SEASON"].dropna() if str(x)})
    return {"f1": f1_seasons, "f2": sorted(f2.get("seasons_built", [])), "f3": sorted(f3.get("seasons_built", [])),
            "f3_archetypes": sorted(f3.get("archetype_seasons", [])), "f4": sorted(f4.get("seasons_built", [])),
            "f4_archetypes": sorted(f4.get("archetype_seasons", [])), "rapm": sorted(rp.get("seasons_built", [])),
            "latest": (f1_seasons or [f1.get("last_season")])[-1], "first": (f1_seasons or [f1.get("first_season")])[0]}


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


# ── F3: beşli / ikili / üçlü / on-off / kapatan beşli / arketip uyum ölçümü ─────────

import numpy as np  # noqa: E402

from src.pbp import lineups as lu  # noqa: E402


def _f3_meta() -> dict:
    return _json_file("_f3_meta.json")


def _f3_season(season: str | None) -> str:
    built = _f3_meta().get("seasons_built") or []
    if not built:
        raise api_error(503, "history.no_data", "History data is not built yet — try again later")
    if season is None:
        return sorted(built)[-1]
    if not _SEASON_RE.match(season):
        raise api_error(400, "history.invalid_season", "Season must look like 2025-26")
    if season not in built:
        raise api_error(404, "history.season_not_found", "No lineup data for this season")
    return season


def _with_net(df: pd.DataFrame, pre: str = "") -> pd.DataFrame:
    d = df.copy()
    d["minutes"] = (d[pre + "secs"] / 60).round(1)
    d["net_rating"] = np.round(lu.net_rating(d[pre + "pts_for"], d[pre + "pts_against"], d[pre + "poss_for"],
                                             d[pre + "poss_against"]), 2)
    return d


def _team_filter(d: pd.DataFrame, team: str | None) -> pd.DataFrame:
    return d[d["team"].fillna("").str.upper() == team.upper()] if team else d


def _lineup_rows(d: pd.DataFrame, cols: list[str], limit: int, sort: str) -> list[dict]:
    key = {"net": "net_rating", "minutes": "minutes"}.get(sort, "net_rating")
    d = d.dropna(subset=["net_rating"]).sort_values(key, ascending=False).head(limit)
    return _records(d[cols])


@router.get("/lineups")
def lineups(season: str | None = Query(None), team: str | None = Query(None, max_length=4), min_minutes: float = Query(50, ge=0),
            limit: int = Query(25, ge=1, le=200), sort: str = Query("net", pattern="^(net|minutes)$"),
            clutch: bool = False):
    """Beşli net rating (100 topa). clutch=true: yalnız son 5 dk ±5 dilimleri. Rotasyonu/pbp'si doğrulanmamış maçlar dışarıda (coverage)."""
    s = _f3_season(season)
    d = _season_file(s, "lineups")
    d = _team_filter(d, team)
    if clutch:
        d = d.assign(**{c: d["c_" + c] for c in lu.STAT})
    d = _with_net(d)
    d = d[d["minutes"] >= min_minutes]
    cols = ["team", "players", "names", "games", "minutes", "pts_for", "pts_against", "net_rating", "closing_games"]
    return {"season": s, "clutch": clutch, "coverage": _f3_meta()["coverage"].get(s), "lineups": _lineup_rows(d, cols, limit, sort)}


def _groups(kind: str, season, team, player, min_minutes, limit, sort):
    s = _f3_season(season)
    d = _team_filter(_season_file(s, kind), team)
    if player:
        d = d[d["names"].str.contains(player, case=False, regex=False)]
    d = _with_net(d)
    d = d[d["minutes"] >= min_minutes]
    cols = ["team", "group", "names", "minutes", "pts_for", "pts_against", "net_rating"]
    return {"season": s, "coverage": _f3_meta()["coverage"].get(s), kind: _lineup_rows(d, cols, limit, sort)}


@router.get("/duos")
def duos(season: str | None = Query(None), team: str | None = Query(None, max_length=4),
         player: str | None = Query(None, min_length=2, max_length=60), min_minutes: float = Query(200, ge=0),
         limit: int = Query(25, ge=1, le=200), sort: str = Query("net", pattern="^(net|minutes)$")):
    """İkili net rating (birlikte sahadayken)."""
    return _groups("duos", season, team, player, min_minutes, limit, sort)


@router.get("/trios")
def trios(season: str | None = Query(None), team: str | None = Query(None, max_length=4),
          player: str | None = Query(None, min_length=2, max_length=60), min_minutes: float = Query(100, ge=0),
          limit: int = Query(25, ge=1, le=200), sort: str = Query("net", pattern="^(net|minutes)$")):
    """Üçlü net rating."""
    return _groups("trios", season, team, player, min_minutes, limit, sort)


@router.get("/on-off")
def on_off(season: str | None = Query(None), team: str | None = Query(None, max_length=4),
           min_minutes: float = Query(300, ge=0), limit: int = Query(25, ge=1, le=300),
           sort: str = Query("on_off", pattern="^(on_off|on_net)$"), archetype: str | None = Query(None, max_length=40)):
    """On/off: oyuncu sahadayken ve dışındayken takım net rating'i. archetype= süzgeci o sezonun primary_arch'ına göre."""
    s = _f3_season(season)
    d = _team_filter(_season_file(s, "onoff"), team).copy()
    d["on_minutes"] = (d["on_secs"] / 60).round(1)
    d = d[d["on_minutes"] >= min_minutes]
    amap = common.load_archetype_map(s)
    d["archetype"] = d["person_id"].map(amap)
    if archetype:
        d = d[d["archetype"].fillna("").str.lower() == archetype.lower()]
    d = d.dropna(subset=[sort]).sort_values(sort, ascending=False).head(limit)
    cols = ["person_id", "name", "team", "archetype", "on_minutes", "on_net", "off_net", "on_off"]
    return {"season": s, "coverage": _f3_meta()["coverage"].get(s), "players": _records(d[cols])}


@router.get("/closing-lineups")
def closing_lineups(season: str | None = Query(None), team: str | None = Query(None, max_length=4),
                    limit: int = Query(25, ge=1, le=100)):
    """Maçı kapatan beşliler (takımın son diliminde sahada olan beşli), en sık kapatandan."""
    s = _f3_season(season)
    d = _with_net(_team_filter(_season_file(s, "lineups"), team))
    d = d[d["closing_games"] > 0].sort_values("closing_games", ascending=False).head(limit)
    cols = ["team", "players", "names", "closing_games", "games", "minutes", "net_rating"]
    return {"season": s, "coverage": _f3_meta()["coverage"].get(s), "lineups": _records(d[cols])}


@router.get("/archetype-fit")
def archetype_fit(kind: str = Query("duo", pattern="^(duo|trio)$"), from_season: str | None = Query(None, pattern=r"^\d{4}-\d{2}$"),
                  to_season: str | None = Query(None, pattern=r"^\d{4}-\d{2}$"), min_poss: float = Query(2000, ge=0),
                  prior_poss: float = Query(500, ge=0)):
    """ÖLÇÜLMÜŞ arketip uyumu: birlikte sahada olan ikili/üçlünün (arketip anahtarına göre) top-ağırlıklı net rating'i,
    küçük örnek prior_poss ile 0'a çekilmiş. AYRI tablo: config/roles.py'deki elle yazılmış AFFINITY_MATRIX'e
    KARIŞTIRILMAZ; ikili için karşılaştırma sütunu (hand_affinity) ve sıra korelasyonu verilir.
    Yalnız arketip eşlemesi olan sezonlar (archetype_seasons) dahil."""
    meta = _f3_meta()
    seasons = [s for s in sorted(meta.get("archetype_seasons") or [])
               if (not from_season or s >= from_season) and (not to_season or s <= to_season)]
    frames = []
    for s in seasons:
        p = _dir() / f"{s}__arch_fit_{kind}s.parquet"
        if p.exists():
            frames.append(_read(str(p), p.stat().st_mtime))
    if not frames:
        raise api_error(503, "history.no_data", "History data is not built yet — try again later")
    d = pd.concat(frames, ignore_index=True).groupby("key", as_index=False).agg(
        secs=("secs", "sum"), poss=("poss", "sum"), pts_diff=("pts_diff", "sum"), n_groups=("n_groups", "sum"))
    d["raw_net"] = np.round(d["pts_diff"] / d["poss"].where(d["poss"] > 0) * 100, 2)
    d["net_rating"] = np.round(lu.shrunk_net(d["pts_diff"], d["poss"], prior_poss), 2)
    d = d[d["poss"] >= min_poss].sort_values("net_rating", ascending=False)
    out = {"kind": kind, "seasons": seasons, "min_poss": min_poss, "prior_poss": prior_poss}
    if kind == "duo" and len(d):
        from config.roles import get_affinity
        hand = [get_affinity(*k.split("|")) for k in d["key"]]
        d["hand_affinity"] = [round(h, 3) for h in hand]
        r = d[["net_rating", "hand_affinity"]].corr(method="spearman").iloc[0, 1] if len(d) > 2 else None
        out["rank_correlation_with_hand_matrix"] = None if r is None or pd.isna(r) else round(float(r), 3)
    d["minutes"] = (d["secs"] / 60).round(0)
    out["pairs" if kind == "duo" else "trios"] = _records(d.drop(columns=["pts_diff", "secs"]))
    return out


# ── F4: keşif (asist ağı, hamleler, şut haritası, rivalries, nemesis, milestone) ─────────

def _f4_meta() -> dict:
    return _json_file("_f4_meta.json")


def _f4_season(season: str | None) -> str:
    built = _f4_meta().get("seasons_built") or []
    if not built:
        raise api_error(503, "history.no_data", "History data is not built yet — try again later")
    if season is None:
        return sorted(built)[-1]
    if not _SEASON_RE.match(season):
        raise api_error(400, "history.invalid_season", "Season must look like 2025-26")
    if season not in built:
        raise api_error(404, "history.season_not_found", "No lineup data for this season")
    return season


@router.get("/assist-network")
def assist_network(season: str | None = Query(None), team: str | None = Query(None, max_length=4),
                   player: str | None = Query(None, min_length=2, max_length=60), min_ast: int = Query(20, ge=1),
                   limit: int = Query(30, ge=1, le=300)):
    """Pasör → bitirici asist ağı (sezon). player= pasör ya da bitirici adında geçen kenarlar. Pasör, açıklamadaki
    soyadından eşlenir; aynı soyadlı iki oyuncu olan maçlar atlanır (coverage: kenar sayısı = eşlenebilen asist)."""
    s = _f4_season(season)
    d = _team_filter(_season_file(s, "assists"), team)
    if player:
        m = (d["passer"].fillna("").str.contains(player, case=False, regex=False)
             | d["scorer"].fillna("").str.contains(player, case=False, regex=False))
        d = d[m]
    d = d[d["ast"] >= min_ast].sort_values("ast", ascending=False).head(limit)
    return {"season": s, "coverage": _f4_meta()["coverage"].get(s), "edges": _records(
        d[["team", "passer_id", "passer", "scorer_id", "scorer", "ast", "pts", "games"]])}


@router.get("/assist-network/archetypes")
def assist_network_archetypes(season: str | None = Query(None), min_ast: int = Query(30, ge=0)):
    """Arketip ağı: hangi arketip hangi arketipe pas veriyor (pasörün asistlerinin payı)."""
    s = _f4_season(season)
    p = _dir() / f"{s}__assist_arch.parquet"
    if not p.exists():
        return {"season": s, "archetypes_available": False, "pairs": []}
    d = _read(str(p), p.stat().st_mtime)
    d = d[d["ast"] >= min_ast].sort_values("ast", ascending=False)
    return {"season": s, "archetypes_available": True, "pairs": _records(d)}


@router.get("/signature-moves")
def signature_moves(season: str | None = Query(None), player: str | None = Query(None, min_length=2, max_length=60),
                    person_id: int | None = Query(None, ge=1), min_fga: int = Query(5, ge=1),
                    limit: int = Query(12, ge=1, le=50)):
    """Bir oyuncunun şut alt türleri (Step Back, Driving Layup…): atış payı, isabet, sayı + lig ortalaması isabeti.
    Oyuncu adı (içerir) ya da person_id; birden çok oyuncu eşleşirse en çok şut atan seçilir (`matches` listesi döner)."""
    s = _f4_season(season)
    m = _season_file(s, "moves")
    league = m.groupby("subtype")[["fga", "fgm"]].sum()
    league_pct = (league["fgm"] / league["fga"]).round(4).to_dict()
    if person_id is None and not player:
        raise api_error(400, "history.player_required", "Provide a player name or person_id")
    sel = m[m["person_id"] == person_id] if person_id else m[m["player"].fillna("").str.contains(player, case=False, regex=False)]
    if sel.empty:
        raise api_error(404, "history.player_not_found", "Player not found")
    tot = sel.groupby("person_id")["fga"].sum().sort_values(ascending=False)
    pid = int(tot.index[0])
    mine = sel[sel["person_id"] == pid]
    total = float(mine["fga"].sum())
    mine = mine[mine["fga"] >= min_fga].sort_values("fga", ascending=False).head(limit)
    rows = [{"move": r.subtype, "fga": int(r.fga), "fgm": int(r.fgm), "share": round(r.fga / total, 4),
             "fg_pct": round(r.fgm / r.fga, 4), "league_fg_pct": league_pct.get(r.subtype), "pts": int(r.pts)}
            for r in mine.itertuples(index=False)]
    return {"season": s, "person_id": pid, "player": str(sel[sel["person_id"] == pid]["player"].iloc[0]),
            "total_fga": int(total), "moves": rows,
            "matches": [{"person_id": int(i), "fga": int(v)} for i, v in tot.head(5).items()] if len(tot) > 1 else []}


@router.get("/signature-moves/leaders")
def signature_move_leaders(move: str = Query(..., min_length=2, max_length=60), season: str | None = Query(None),
                           min_fga: int = Query(30, ge=1), limit: int = Query(15, ge=1, le=100),
                           sort: str = Query("fga", pattern="^(fga|fg_pct|pts)$")):
    """Bir hamlede (alt tür) sezonun liderleri. move= alt tür adı (büyük/küçük harf duyarsız, tam eşleşme)."""
    s = _f4_season(season)
    m = _season_file(s, "moves")
    d = m[m["subtype"].str.lower() == move.lower()]
    if d.empty:
        raise api_error(404, "history.move_not_found", "Move not found")
    d = d[d["fga"] >= min_fga].copy()
    d["fg_pct"] = (d["fgm"] / d["fga"]).round(4)
    d = d.sort_values(sort, ascending=False).head(limit)
    return {"season": s, "move": d["subtype"].iloc[0] if len(d) else move,
            "players": _records(d[["person_id", "player", "fga", "fgm", "fg_pct", "pts"]])}


@router.get("/signature-moves/list")
def signature_move_list(season: str | None = Query(None), min_fga: int = Query(50, ge=1)):
    """Sezondaki tüm şut alt türleri: toplam atış, isabet (lig)."""
    s = _f4_season(season)
    g = _season_file(s, "moves").groupby("subtype")[["fga", "fgm", "pts"]].sum().reset_index()
    g = g[g["fga"] >= min_fga].copy()
    g["fg_pct"] = (g["fgm"] / g["fga"]).round(4)
    g = g.rename(columns={"subtype": "move"})
    return {"season": s, "moves": _records(g.sort_values("fga", ascending=False))}


@lru_cache(maxsize=4)
def _league_hex(path: str, mtime: float) -> pd.DataFrame:
    d = pd.read_parquet(path, columns=["q", "r", "fga", "fgm"])
    g = d.groupby(["q", "r"], as_index=False)[["fga", "fgm"]].sum()
    g["league_pct"] = g["fgm"] / g["fga"]
    return g[["q", "r", "league_pct"]]


@router.get("/shot-map")
def shot_map(season: str | None = Query(None), player: str | None = Query(None, min_length=2, max_length=60),
             person_id: int | None = Query(None, ge=1), min_fga: int = Query(1, ge=1)):
    """Oyuncu şut haritası (altıgen): her kutuda atış, isabet, lig ortalaması ve fark. Koordinat 1/10 ft, pota (0,0).
    Oyuncu adı (içerir) ya da person_id; birden çok eşleşmede en çok atış atan seçilir."""
    from src.pbp import shots as sh
    s = _f4_season(season)
    p = _dir() / f"{s}__shot_hex.parquet"
    if not p.exists():
        raise api_error(503, "history.no_data", "History data is not built yet — try again later")
    d = _read(str(p), p.stat().st_mtime)
    if person_id is None and not player:
        raise api_error(400, "history.player_required", "Provide a player name or person_id")
    sel = d[d["person_id"] == person_id] if person_id else d[d["player"].fillna("").str.contains(player, case=False, regex=False)]
    if sel.empty:
        raise api_error(404, "history.player_not_found", "Player not found")
    tot = sel.groupby("person_id")["fga"].sum().sort_values(ascending=False)
    pid = int(tot.index[0])
    mine = sel[sel["person_id"] == pid]
    mine = mine[mine["fga"] >= min_fga].merge(_league_hex(str(p), p.stat().st_mtime), on=["q", "r"], how="left")
    mine = mine.assign(fg_pct=(mine["fgm"] / mine["fga"]).round(4), league_pct=mine["league_pct"].round(4))
    mine["diff"] = (mine["fg_pct"] - mine["league_pct"]).round(4)
    cols = ["hx", "hy", "fga", "fgm", "fg_pct", "league_pct", "diff"]
    px = _dir() / f"{s}__shot_xpts_hex.parquet"
    if px.exists():                                         # B1: kutu başına atış başı sayı − beklenen sayı (leave-player-out)
        xh = _read(str(px), px.stat().st_mtime)
        xh = xh[xh["person_id"] == pid][["q", "r", "pts", "xpts"]].rename(columns={"pts": "_pts", "xpts": "_xpts"})
        mine = mine.merge(xh, on=["q", "r"], how="left")
        mine["xpts_diff"] = ((mine["_pts"] - mine["_xpts"]) / mine["fga"]).round(4)
        cols.append("xpts_diff")
    return {"season": s, "person_id": pid, "player": str(sel[sel["person_id"] == pid]["player"].iloc[0]), "hex_size": sh.HEX_SIZE,
            "units": "1/10 ft, hoop at (0,0)", "total_fga": int(mine["fga"].sum()), "total_fgm": int(mine["fgm"].sum()),
            "hexes": _records(mine[cols])}


# ── F4: Rivalries · Nemesis/Revenge · Milestone Watch (maç kaydı tabloları, _all__*) ─────────

from src.pbp import players as pl  # noqa: E402


@router.get("/rivalries")
def rivalries(min_games: int = Query(100, ge=1), limit: int = Query(20, ge=1, le=100)):
    """En iyi rekabetler: çok oynanmış ve dengeli franchise çiftleri (+playoff serisi sayısı)."""
    return {"rivalries": hist.top_rivalries(_load("games"), min_games, limit)}


@router.get("/rivalries/{team_a}/{team_b}")
def rivalry(team_a: str = Path(..., max_length=4), team_b: str = Path(..., max_length=4), recent: int = Query(10, ge=0, le=50)):
    """İki franchise arası kafa kafaya (kısaltmalar: LAL BOS GSW …; eski kodlar güncel franchise'a çevrilir)."""
    r = hist.head_to_head(_load("games"), team_a.upper(), team_b.upper(), recent)
    if not r["games"]:
        raise api_error(404, "history.team_not_found", "Franchise not found")
    return r


def _find_player(df: pd.DataFrame, player: str | None, person_id: int | None, col: str = "player"):
    if person_id is None and not player:
        raise api_error(400, "history.player_required", "Provide a player name or person_id")
    sel = df[df["PLAYER_ID"] == person_id] if person_id else df[df[col].fillna("").str.contains(player, case=False, regex=False)]
    if sel.empty:
        raise api_error(404, "history.player_not_found", "Player not found")
    return sel


@router.get("/nemesis")
def nemesis(player: str | None = Query(None, min_length=2, max_length=60), person_id: int | None = Query(None, ge=1),
            min_games: int = Query(5, ge=1), limit: int = Query(5, ge=1, le=30)):
    """Oyuncunun rakip franchise başına sayı ortalaması, kariyer ortalamasından farkıyla: en kötü (nemesis) ve en iyi (kurban) rakipler.
    Yalnız normal sezon. Birden çok oyuncu eşleşirse en çok maç oynayan seçilir."""
    d = _load("vs_team")
    sel = _find_player(d, player, person_id)
    tot = sel.groupby("PLAYER_ID")["games"].sum().sort_values(ascending=False)
    pid = int(tot.index[0])
    mine = sel[sel["PLAYER_ID"] == pid]
    career = float(mine["pts"].sum() / mine["games"].sum())
    mine = mine[mine["games"] >= min_games].copy()
    mine["avg_pts"] = (mine["pts"] / mine["games"]).round(2)
    mine["diff"] = (mine["avg_pts"] - career).round(2)
    cols = ["OPP_FR", "games", "avg_pts", "diff"]
    rec = lambda f: [{"opponent": r["OPP_FR"], "games": int(r["games"]), "avg_pts": r["avg_pts"], "diff": r["diff"]}  # noqa: E731
                     for r in f[cols].to_dict("records")]
    return {"person_id": pid, "player": str(mine["player"].iloc[0]) if len(mine) else str(sel["player"].iloc[0]),
            "career_avg_pts": round(career, 2), "nemesis": rec(mine.sort_values("diff").head(limit)),
            "favorite_victims": rec(mine.sort_values("diff", ascending=False).head(limit))}


@router.get("/nemesis/team/{team}")
def nemesis_team(team: str = Path(..., max_length=4), min_games: int = Query(5, ge=1), min_career_games: int = Query(300, ge=1),
                 limit: int = Query(10, ge=1, le=50)):
    """Bir franchise'a karşı kariyer ortalamasının en çok üstüne çıkan (en çok yakan) oyuncular."""
    d = _load("vs_team")
    fr = hist.franchise(team.upper())
    career = d.groupby("PLAYER_ID").agg(pts=("pts", "sum"), games=("games", "sum"))
    career["avg"] = career["pts"] / career["games"]
    t = d[(d["OPP_FR"] == fr) & (d["games"] >= min_games)].merge(career[["avg", "games"]], left_on="PLAYER_ID", right_index=True,
                                                                  suffixes=("", "_career"))
    t = t[t["games_career"] >= min_career_games]
    if t.empty:
        raise api_error(404, "history.team_not_found", "Franchise not found")
    t["avg_pts"] = (t["pts"] / t["games"]).round(2)
    t["diff"] = (t["avg_pts"] - t["avg"]).round(2)
    t = t.sort_values("diff", ascending=False).head(limit)
    return {"team": fr, "players": _records(t[["PLAYER_ID", "player", "games", "avg_pts", "diff"]])}


@router.get("/revenge")
def revenge(date: str | None = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$"), season: str | None = Query(None, pattern=r"^\d{4}-\d{2}$"),
            first_only: bool = True, limit: int = Query(30, ge=1, le=200)):
    """Revenge games: oyuncunun ESKİ takımına karşı maçı (first_only: o takıma karşı ilk maç). date= o günün maçları; season= sezonun en iyileri (sayıya göre)."""
    d = _load("revenge")
    if first_only:
        d = d[d["first"]]
    if date:
        d = d[d["GAME_DATE"] == date]
    elif season:
        d = d[d["SEASON"] == season]
    else:
        d = d[d["GAME_DATE"] == d["GAME_DATE"].max()]
    d = d.sort_values("PTS", ascending=False).head(limit)
    return {"date": date, "season": season, "games": _records(d.rename(columns={
        "PLAYER_ID": "person_id", "PLAYER_NAME": "player", "GAME_ID": "game_id", "GAME_DATE": "date", "SEASON": "season",
        "SEASON_TYPE": "season_type", "TEAM_FR": "team", "OPP_FR": "former_team", "PTS": "pts", "REB": "reb", "AST": "ast",
        "MIN": "min"}))}


@router.get("/milestones/watch")
def milestones_watch(stat: str = Query("PTS", pattern="^(PTS|REB|AST|STL|BLK|FG3M|GP)$"), within_games: int = Query(40, ge=1, le=300),
                     limit: int = Query(25, ge=1, le=200)):
    """Aktif oyuncular (en son sezonda oynayan) için bir sonraki kariyer dönüm noktasına (örn. 30.000 sayı) kaç maç kaldı —
    son sezon maç başı ortalamasıyla. Normal sezon toplamları; eski sezonlarda eksik istatistikler 0 sayılır (STL/BLK/3PM 1973-74 öncesi)."""
    c = _load("career")
    key = stat.lower()
    rows = []
    for r in c[c["active"]].itertuples(index=False):
        total = float(getattr(r, key))
        nxt = pl.next_milestone(total, stat)
        per = 1.0 if key == "gp" else getattr(r, f"recent_{key}", None)
        if nxt is None or per is None or pd.isna(per):
            continue
        need = pl.games_needed(nxt - total, per)
        if need is not None and need <= within_games:
            rows.append({"person_id": int(r.PLAYER_ID), "player": r.player, "team": r.team, "total": int(total), "next_milestone": nxt,
                         "remaining": int(nxt - total), "per_game": float(per), "games_needed": need})
    rows.sort(key=lambda x: x["games_needed"])
    return {"stat": stat, "within_games": within_games, "players": rows[:limit], "note": "regular season totals; per_game = latest-season average"}


@router.get("/milestones/alltime")
def milestones_alltime(stat: str = Query("PTS", pattern="^(PTS|REB|AST|STL|BLK|FG3M|GP)$"), limit: int = Query(25, ge=1, le=200)):
    """Kariyer toplamı liderleri (normal sezon) + aktif mi."""
    c = _load("career")
    key = stat.lower()
    t = c.sort_values(key, ascending=False).head(limit)
    return {"stat": stat, "players": [{"rank": i + 1, "person_id": int(r.PLAYER_ID), "player": r.player, "total": int(getattr(r, key)),
                                       "active": bool(r.active), "first_season": r.first_season, "last_season": r.last_season}
                                      for i, r in enumerate(t.itertuples(index=False))]}


# ── Free Throw Lab ───────────────────────────────────────────────────────────

from src.pbp import freethrows as ftl  # noqa: E402


def _ft(season: str | None):
    s = _f4_season(season)
    return s, _season_file(s, "free_throws")


def _ft_line(d: pd.DataFrame) -> dict:
    fta, ftm = int(d["fta"].sum()), int(d["ftm"].sum())
    return {"fta": fta, "ftm": ftm, "ft_pct": None if not fta else round(ftm / fta, 4)}


@router.get("/free-throws")
def free_throws(season: str | None = Query(None), player: str | None = Query(None, min_length=2, max_length=60),
                person_id: int | None = Query(None, ge=1)):
    """Oyuncunun serbest atış kırılımı: genel, atış sırasına göre (1of2, 2of2, 1of1…, technical), clutch ve lig karşılaştırması.
    Clutch = son 5 dk (4. periyot/uzatma) ve fark ≤5."""
    s, d = _ft(season)
    if person_id is None and not player:
        raise api_error(400, "history.player_required", "Provide a player name or person_id")
    sel = d[d["person_id"] == person_id] if person_id else d[d["player"].fillna("").str.contains(player, case=False, regex=False)]
    if sel.empty:
        raise api_error(404, "history.player_not_found", "Player not found")
    pid = int(sel.groupby("person_id")["fta"].sum().sort_values(ascending=False).index[0])
    mine = sel[sel["person_id"] == pid]
    league = d.groupby("trip")[["fta", "ftm"]].sum()
    trips = []
    for trip, g in mine.groupby("trip"):
        row = {"trip": trip, **_ft_line(g)}
        lg = league.loc[trip]
        row["league_ft_pct"] = round(lg["ftm"] / lg["fta"], 4) if lg["fta"] else None
        trips.append(row)
    return {"season": s, "person_id": pid, "player": str(mine["player"].iloc[0]), "overall": _ft_line(mine),
            "clutch": _ft_line(mine[mine["clutch"]]), "non_clutch": _ft_line(mine[~mine["clutch"]]),
            "league_overall": _ft_line(d), "by_trip": sorted(trips, key=lambda r: r["trip"])}


@router.get("/free-throws/league")
def free_throws_league(season: str | None = Query(None)):
    """Lig geneli: atış sırasına göre ve clutch/normal isabet."""
    s, d = _ft(season)
    by = []
    for trip, g in d.groupby("trip"):
        by.append({"trip": trip, **_ft_line(g)})
    return {"season": s, "overall": _ft_line(d), "clutch": _ft_line(d[d["clutch"]]), "non_clutch": _ft_line(d[~d["clutch"]]),
            "by_trip": sorted(by, key=lambda r: r["trip"])}


@router.get("/free-throws/leaders")
def free_throw_leaders(season: str | None = Query(None), min_fta: int = Query(100, ge=1), clutch: bool = False,
                       sort: str = Query("ft_pct", pattern="^(ft_pct|fta)$"), limit: int = Query(15, ge=1, le=100)):
    """İsabet (ya da deneme) liderleri; clutch=true yalnız clutch atışlar (min_fta o alt kümeye uygulanır)."""
    s, d = _ft(season)
    if clutch:
        d = d[d["clutch"]]
    g = d.groupby(["person_id", "player"], as_index=False, dropna=False)[["fta", "ftm"]].sum()
    g = g[g["fta"] >= min_fta].copy()
    g["ft_pct"] = (g["ftm"] / g["fta"]).round(4)
    g = g.sort_values(sort, ascending=False).head(limit)
    return {"season": s, "clutch": clutch, "players": _records(g)}


# ── Holiday games ────────────────────────────────────────────────────────────

_HOLIDAY_RE = "^(" + "|".join(hist.HOLIDAYS) + ")$"


@router.get("/holidays")
def holidays_index():
    """Desteklenen özel günler ve toplam maç sayısı (normal sezon)."""
    g = _load("games")
    return {"holidays": [{"holiday": h, "games": int(len(hist.holiday_games(g, h)))} for h in hist.HOLIDAYS]}


@router.get("/holidays/{holiday}")
def holiday_games(holiday: str = Path(..., pattern=_HOLIDAY_RE), season: str | None = Query(None, pattern=r"^\d{4}-\d{2}$"),
                  limit: int = Query(30, ge=1, le=300)):
    """Özel günde oynanan maçlar (en yeni önce); season= tek sezon. christmas, thanksgiving, mlk, new_year, opening_night."""
    h = hist.holiday_games(_load("games"), holiday)
    if season:
        h = h[h["SEASON"] == season]
    h = h.sort_values(["GAME_DATE", "GAME_ID"], ascending=[False, True]).head(limit)
    return {"holiday": holiday, "season": season, "games": [
        {"game_id": r.GAME_ID, "date": r.GAME_DATE, "season": r.SEASON, "home": r.HF, "away": r.AF, "home_pts": int(r.HOME_PTS),
         "away_pts": int(r.AWAY_PTS), "winner": r.WF} for r in h.itertuples()]}


@router.get("/holidays/{holiday}/records")
def holiday_records(holiday: str = Path(..., pattern=_HOLIDAY_RE), min_games: int = Query(5, ge=1), limit: int = Query(30, ge=1, le=60)):
    """Franchise başına özel gün rekoru (tüm zamanlar), galibiyet oranına göre."""
    return {"holiday": holiday, "records": hist.holiday_records(_load("games"), holiday, min_games)[:limit]}


# ── Time Machine: gerçek kadrolar + dönem-arası Elo karşılaştırması ─────────────

import re as _re  # noqa: E402

_TM_RE = _re.compile(r"^([A-Za-z]{2,4}):(\d{4}-\d{2})$")
TM_NOTE = ("Elo her dönemin KENDİ içinde göreli: dönemler arası karşılaştırma yaklaşıktır (lig kalitesi/tempo/kurallar değişti); "
           "olasılığı eğlence amaçlı bir tahmin olarak oku.")


def _tm_spec(spec: str) -> tuple[str, str]:
    m = _TM_RE.match(spec)
    if not m:
        raise api_error(400, "history.invalid_team_season", "Use FRANCHISE:SEASON, e.g. CHI:1995-96")
    return hist.franchise(m.group(1).upper()), m.group(2)


def _tm_elo(fr: str, season: str) -> pd.Series:
    e = _load("elo_seasons")
    start = int(season[:4])
    row = e[(e["FRANCHISE"] == fr) & (e["SEASON_START"] == start)]
    if row.empty:
        raise api_error(404, "history.team_not_found", "Franchise not found")
    return row.iloc[0]


@router.get("/time-machine/team")
def time_machine_team(spec: str = Query(..., alias="team", description="FRANCHISE:SEASON, e.g. CHI:1995-96"),
                      limit: int = Query(15, ge=1, le=30)):
    """Bir takım-sezonu profili: normal sezon rekoru, sezon sonu/zirve Elo, GERÇEK kadro (dakikaya göre) + arketip rozeti (varsa)."""
    fr, season = _tm_spec(spec)
    elo = _tm_elo(fr, season)
    games = hist._fr_games(_load("games"))
    sg = games[(games["SEASON"] == season) & (games["SEASON_TYPE"] == "Regular Season")]
    w = int((sg["WF"] == fr).sum())
    n = int(((sg["HF"] == fr) | (sg["AF"] == fr)).sum())
    ros = _load("rosters")
    ros = ros[(ros["SEASON"] == season) & (ros["TEAM_FR"] == fr)].sort_values("min", ascending=False).head(limit).copy()
    amap = common.load_archetype_map(season)
    ros["archetype"] = ros["PLAYER_ID"].map(amap)
    ros["mpg"] = (ros["min"] / ros["gp"]).round(1)
    for c in ("pts", "reb", "ast"):
        ros[c + "_pg"] = (ros[c] / ros["gp"]).round(1)
    return {"franchise": fr, "season": season, "record": {"wins": w, "losses": n - w},
            "end_elo": float(elo["END_ELO"]), "peak_elo": float(elo["PEAK_ELO"]), "archetypes_available": bool(amap),
            "roster": _records(ros[["PLAYER_ID", "player", "archetype", "gp", "mpg", "pts_pg", "reb_pg", "ast_pg"]])}


@router.get("/time-machine/matchup")
def time_machine_matchup(a: str = Query(..., description="FRANCHISE:SEASON"), b: str = Query(..., description="FRANCHISE:SEASON"),
                         rating: str = Query("peak", pattern="^(peak|end)$"), best_of: int = Query(7, ge=1, le=7)):
    """İki takım-sezonu arasında tarafsız saha tek maç ve seri kazanma olasılığı (Elo; peak = sezon içi zirve, end = sezon sonu).
    Aynı dönemde anlamlı, dönemler arasında yaklaşık (bkz. note)."""
    fa, sa = _tm_spec(a)
    fb, sb = _tm_spec(b)
    ea, eb = _tm_elo(fa, sa), _tm_elo(fb, sb)
    col = "PEAK_ELO" if rating == "peak" else "END_ELO"
    p = hist.win_prob(float(ea[col]), float(eb[col]))
    return {"a": {"franchise": fa, "season": sa, "elo": float(ea[col])}, "b": {"franchise": fb, "season": sb, "elo": float(eb[col])},
            "rating": rating, "p_a_game": round(p, 4), "p_a_series": round(hist.series_win_prob(p, best_of), 4), "best_of": best_of,
            "cross_era": sa != sb, "note": TM_NOTE}


# ── B3: RAPM ────────────────────────────────────────────────────────────────

def _rapm_meta() -> dict:
    return _json_file("_rapm_meta.json")


def _fit_info(meta: dict, s: str) -> dict | None:
    """Sezonun fit özeti + kapsam: schedule_games (takvim maçı), used_games, used_pct (RAPM'e giren maç %). Frontend 'X / Y maç' notu için."""
    st = (meta.get("stats") or {}).get(s)
    if st is None:
        return None
    out = {k: v for k, v in st.items() if k != "coverage"}
    c = st.get("coverage") if isinstance(st.get("coverage"), dict) else {}
    sched, used, pct = c.get("schedule_games"), c.get("used_games"), c.get("used_pct_of_schedule")
    if sched is None:
        try:                                              # eski fit'lerde coverage yok → sqlite'tan hesaplanan özet (önbellekli)
            from . import pbp_derive
            v = pbp_derive._coverage_cached().get(s) or {}
            sched, used, pct = v.get("schedule"), v.get("used"), v.get("pct")
        except Exception:                                  # noqa: BLE001
            pass
    out["schedule_games"], out["used_games"], out["used_pct"] = sched, used, pct
    out["accepted_by_minutes_rule"] = st.get("accepted_by_minutes_rule")
    return out


@router.get("/rapm")
def rapm(season: str | None = Query(None, pattern=r"^\d{4}-\d{2}$"), player: str | None = Query(None, min_length=2, max_length=60),
         team: str | None = Query(None, max_length=4), archetype: str | None = Query(None, max_length=40),
         min_poss: float = Query(1500, ge=0, description="hücum topu eşiği (≈ yarım sezon rotasyon oyuncusu)"),
         sort: str = Query("rapm", pattern="^(rapm|o|d)$"), limit: int = Query(25, ge=1, le=300)):
    """RAPM (hücum O / savunma D ayrı; birim: 100 top başına lig ortalamasına göre sayı, D pozitif = iyi savunma).
    Liste modu: sezon (varsayılan en yeni) sıralaması. `player=` verilirse o oyuncunun tüm sezonları (season= ile tek sezon).
    Ridge + geçen sezon prior'u; `fit` alanı λ, prior ölçeği ve CV R²'yi verir (düşük R² = gürültülü sezon)."""
    meta = _rapm_meta()
    built = sorted(meta.get("seasons_built") or [])
    if not built:
        raise api_error(503, "history.no_data", "History data is not built yet — try again later")
    d = _load("rapm")
    col = {"rapm": "RAPM", "o": "O", "d": "D"}[sort]
    if player:
        q = player.strip().casefold()
        m = d[d["name"].fillna("").str.casefold().str.contains(q, regex=False)]
        if season:
            m = m[m["season"] == season]
        if m.empty:
            raise api_error(404, "history.player_not_found", "Player not found")
        m = m.sort_values(["person_id", "season"], ascending=[True, False]).head(limit)
        return {"player": player, "rows": _records(m[["season", "person_id", "name", "team", "poss_off", "poss_def", "O", "D", "RAPM", "rank"]]),
                "fit": {s: _fit_info(meta, s) for s in sorted(set(m["season"]))}}
    s = season or built[-1]
    if s not in built:
        raise api_error(404, "history.season_not_found", "No RAPM data for this season")
    d = d[(d["season"] == s) & (d["poss_off"] >= min_poss)].copy()
    d = _team_filter(d, team)
    amap = common.load_archetype_map(s)
    d["archetype"] = d["person_id"].map(amap)
    if archetype:
        d = d[d["archetype"].fillna("").str.casefold() == archetype.casefold()]
    d = d.sort_values(col, ascending=False).head(limit)
    return {"season": s, "fit": _fit_info(meta, s), "players": _records(d[["rank", "person_id", "name", "team", "archetype", "poss_off", "poss_def", "O", "D", "RAPM"]])}


# ── B1: şut kalitesi (xPts / Points over Expectation) ───────────────────────

GROUP_LABELS = {"rim": "Rim finishes", "pullup": "Pull-ups / step-backs / fadeaways", "jump": "Jump shots (incl. catch-and-shoot)",
                "other": "Hooks / floaters / other"}
XPTS_NOTE = ("Expected points come from the season's league table (hex zone × 2/3 × shot type, shrunk to broader zones), "
             "with the player's own shots left out. Only field-goal attempts count (no free throws / and-ones). No defender "
             "distance or shot clock in play-by-play, so 'jump' mixes catch-and-shoot with off-the-dribble jumpers and "
             "'pullup' is a lower bound.")


def _xpts_file(season: str) -> pd.DataFrame:
    return _season_file(season, "shot_xpts")


@router.get("/shot-quality")
def shot_quality(season: str | None = Query(None), player: str | None = Query(None, min_length=2, max_length=60),
                 person_id: int | None = Query(None, ge=1)):
    """Oyuncunun şut kalitesi: beklenen sayı (xPts), PoE/100 atış (+SE), atış zorluğu (lig ortalamasına göre atış başı beklenen
    sayı farkı; negatif = zor atış diyeti) ve atış grubuna (rim/pullup/jump/other) göre kırılım. Oyuncu adı (içerir) ya da person_id."""
    from src.pbp import xpts as xp
    s = _f4_season(season)
    d = _xpts_file(s)
    if person_id is None and not player:
        raise api_error(400, "history.player_required", "Provide a player name or person_id")
    sel = d[d["person_id"] == person_id] if person_id else d[d["player"].fillna("").str.contains(player, case=False, regex=False)]
    if sel.empty:
        raise api_error(404, "history.player_not_found", "Player not found")
    tot = sel.groupby("person_id")["fga"].sum().sort_values(ascending=False)
    pid = int(tot.index[0])
    summ = xp.summarize(d)
    me = summ[summ["person_id"] == pid].iloc[0]
    lg = float(d["xpts"].sum() / d["fga"].sum())
    mine = d[d["person_id"] == pid].sort_values("fga", ascending=False)
    groups = [{"group": r.grp, "label": GROUP_LABELS.get(r.grp, r.grp), "fga": int(r.fga), "pts_per_shot": round(r.pts / r.fga, 3),
               "xpts_per_shot": round(r.xpts / r.fga, 3), "poe_per100": round((r.pts - r.xpts) / r.fga * 100, 2)}
              for r in mine.itertuples(index=False)]
    qual = summ[summ["fga"] >= 200]
    pct = None if qual.empty or me["fga"] < 200 else round(float((qual["poe_per100"] < me["poe_per100"]).mean()), 3)
    return {"season": s, "person_id": pid, "player": str(mine["player"].iloc[0]), "fga": int(me["fga"]), "pts": int(me["pts"]),
            "xpts": round(float(me["xpts"]), 1), "poe": float(me["poe"]), "poe_per100": float(me["poe_per100"]),
            "poe_se_per100": float(me["poe_se_per100"]), "xpts_per_shot": float(me["xpts_per_shot"]),
            "league_xpts_per_shot": round(lg, 4), "shot_quality": float(me["shot_quality"]), "poe_percentile": pct,
            "groups": groups, "matches": [{"person_id": int(i), "fga": int(v)} for i, v in tot.head(5).items()] if len(tot) > 1 else [],
            "note": XPTS_NOTE}


@router.get("/shot-quality/leaders")
def shot_quality_leaders(season: str | None = Query(None), min_fga: int = Query(300, ge=1), limit: int = Query(20, ge=1, le=100),
                         sort: str = Query("poe_per100", pattern="^(poe_per100|poe|xpts_per_shot|hardest)$")):
    """Sezon liderleri: PoE/100 atış, toplam PoE, en kolay atış diyeti (xpts_per_shot) ya da en zor (hardest)."""
    from src.pbp import xpts as xp
    s = _f4_season(season)
    d = _xpts_file(s)
    summ = xp.summarize(d)
    names = d.drop_duplicates("person_id").set_index("person_id")["player"]
    summ["player"] = summ["person_id"].map(names)
    summ = summ[summ["fga"] >= min_fga]
    key, asc = ("xpts_per_shot", True) if sort == "hardest" else (sort, False)
    summ = summ.sort_values(key, ascending=asc).head(limit)
    return {"season": s, "min_fga": min_fga, "sort": sort, "league_xpts_per_shot": round(float(d["xpts"].sum() / d["fga"].sum()), 4),
            "players": _records(summ[["person_id", "player", "fga", "pts", "xpts", "poe", "poe_per100", "poe_se_per100", "xpts_per_shot", "shot_quality"]]),
            "note": XPTS_NOTE}
