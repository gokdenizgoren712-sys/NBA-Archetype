# -*- coding: utf-8 -*-
"""Games API'si — /api/arcade/*  (mantık: src/arcade/, şema: arcade_runs in api/db.py).

Kurallar (dispatcher brief'i):
- Günlük bulmaca sunucuda `hash(oyun + gün)` ile üretilir (gün = Europe/Istanbul tarihi); herkes aynı bulmacayı görür.
- Cevaplar ve değerler sunucuda kalır: istemci hamle yollar, geri bildirim alır. Değerler yalnızca cevaplanan turdan
  sonra açılır. Skor istemciden GELMEZ: `/runs` seçim listesini alır ve skoru sunucuda yeniden hesaplar.
- Girişli kullanıcıda günlük koşu tek kayıt (aynı gün + oyun + mod). Girişsizde istemci localStorage tutar.
- Bilinen boşluk: durumsuz zincir olduğu için `/hl/answer` aynı tur için iki kez çağrılıp iki seçenek denenebilir;
  skor yine de gönderilen seçimlerden hesaplanır, ama elle "bakıp" seçim yapılabilir. Liderlik tablosu eğlence
  amaçlıdır (para / ödül yok).
"""

from __future__ import annotations

import json
import sys
from functools import lru_cache
from pathlib import Path
from typing import Optional

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.arcade import higher_lower as hl  # noqa: E402
from src.arcade.common import day_key, valid_seed  # noqa: E402

from . import season_data  # noqa: E402
from .auth import get_optional_user  # noqa: E402
from .db import get_conn  # noqa: E402

router = APIRouter(prefix="/api/arcade", tags=["Games"])

GAMES = ("higher-lower",)
MODES = ("daily", "endless")
MAX_PICKS = 400


# ── Veri ────────────────────────────────────────────────────────────────────

def _mtime(p: Path) -> float:
    return p.stat().st_mtime if p.exists() else 0.0


def _signature() -> tuple:
    hist = ROOT / "data" / "historical__labeled.parquet"
    seasons = tuple(s for s in season_data.scored_seasons())
    return (_mtime(hist), seasons, tuple(_mtime(season_data.season_file(s, "player_scores")) for s in seasons))


@lru_cache(maxsize=2)
def _pool_for(sig: tuple) -> hl.Pool:
    """Tarihsel (1983-84 → 2024-25) + tarihsel dosyada olmayan skorlu sezonlar (güncel sezon dahil)."""
    hist_p = ROOT / "data" / "historical__labeled.parquet"
    if not hist_p.exists():
        raise HTTPException(503, "Player data is not available right now.")
    hist = pd.read_parquet(hist_p)
    frames = [hist]
    have = set(hist["SEASON"].unique())
    for s in season_data.scored_seasons():
        if s in have:
            continue
        p = season_data.season_file(s, "player_scores")
        if p.exists():
            f = pd.read_parquet(p)
            f["SEASON"] = s
            frames.append(f)
    return hl.build_pool(frames)


def pool() -> hl.Pool:
    return _pool_for(_signature())


# ── Higher / Lower ──────────────────────────────────────────────────────────

def _hl_key(mode: str, day: Optional[str], seed: Optional[str]) -> tuple[str, str]:
    """(anahtar, gün). daily: bugünün İstanbul tarihi (istemcinin yolladığı gün farklıysa 409 — yeni gün başladı).
    endless: istemcinin ürettiği tohum."""
    if mode not in MODES:
        raise HTTPException(422, f"mode must be one of {', '.join(MODES)}")
    today = day_key()
    if mode == "daily":
        if day and day != today:
            raise HTTPException(409, "A new daily puzzle is available. Reload to play it.")
        return today, today
    if not valid_seed(seed):
        raise HTTPException(422, "endless mode needs a seed (6-24 lowercase letters or digits)")
    return f"endless-{seed}", today


@router.get("/hl/round")
def hl_round(mode: str = Query("daily"), seed: Optional[str] = Query(None), day: Optional[str] = Query(None),
             i: int = Query(0, ge=0, le=hl.DAILY_ROUNDS * 40)):
    key, today = _hl_key(mode, day, seed)
    if mode == "daily" and i >= hl.DAILY_ROUNDS:
        raise HTTPException(422, f"The daily puzzle has {hl.DAILY_ROUNDS} rounds")
    return {"game": hl.GAME, "mode": mode, "day": today, "total": hl.DAILY_ROUNDS if mode == "daily" else None,
            **hl.public_round(pool(), mode, key, i)}


class HlAnswer(BaseModel):
    mode: str = "daily"
    seed: Optional[str] = None
    day: Optional[str] = None
    i: int = Field(..., ge=0, le=hl.DAILY_ROUNDS * 40)
    pick: str = Field(..., pattern="^(left|right)$")


@router.post("/hl/answer")
def hl_answer(body: HlAnswer):
    key, _ = _hl_key(body.mode, body.day, body.seed)
    if body.mode == "daily" and body.i >= hl.DAILY_ROUNDS:
        raise HTTPException(422, f"The daily puzzle has {hl.DAILY_ROUNDS} rounds")
    return hl.check_answer(pool(), body.mode, key, body.i, body.pick)


# ── Koşular, durum, liderlik tablosu ────────────────────────────────────────

class RunBody(BaseModel):
    game: str
    mode: str = "daily"
    seed: Optional[str] = None
    day: Optional[str] = None
    picks: list[str] = Field(default_factory=list, max_length=MAX_PICKS)


def _score_picks(body: RunBody) -> tuple[dict, str, str]:
    if body.game not in GAMES:
        raise HTTPException(422, f"Unknown game '{body.game}'")
    if any(p not in ("left", "right") for p in body.picks):
        raise HTTPException(422, "picks must be 'left' or 'right'")
    key, today = _hl_key(body.mode, body.day, body.seed)
    return hl.score_run(pool(), body.mode, key, body.picks), key, today


@router.post("/runs")
def post_run(body: RunBody, user=Depends(get_optional_user)):
    """Seçimlerden skoru sunucuda hesaplar; girişliyse kaydeder (günlük: aynı gün + oyun için tek kayıt)."""
    res, key, today = _score_picks(body)
    if body.mode == "daily" and not res["complete"]:
        raise HTTPException(422, "A daily run needs all rounds answered")
    out = {"game": body.game, "mode": body.mode, "day": today, **res, "saved": False, "rank": None}
    if user is None or (body.mode == "endless" and res["score"] == 0 and not body.picks):
        return out
    uid = int(user["sub"])
    detail = json.dumps({"results": res["results"], "total": res["total"]})
    with get_conn() as conn:
        if body.mode == "daily":
            cur = conn.execute("INSERT OR IGNORE INTO arcade_runs(user_id,game,day,mode,score,detail_json) VALUES(?,?,?,?,?,?)",
                               (uid, body.game, today, "daily", res["score"], detail))
            out["saved"] = cur.rowcount > 0
            if not out["saved"]:                        # zaten oynamış: kayıtlı sonucu döndür
                row = conn.execute("SELECT score, detail_json FROM arcade_runs WHERE user_id=? AND game=? AND day=? AND mode='daily'",
                                   (uid, body.game, today)).fetchone()
                prev = json.loads(row["detail_json"] or "{}")
                out.update({"score": row["score"], "results": prev.get("results", []), "already_played": True})
            out["rank"] = _rank(conn, body.game, "daily", today, out["score"])
        else:
            conn.execute("INSERT INTO arcade_runs(user_id,game,day,mode,score,detail_json) VALUES(?,?,?,?,?,?)",
                         (uid, body.game, today, "endless", res["score"], detail))
            out["saved"] = True
            out["rank"] = _rank(conn, body.game, "endless", None, out["score"])
    return out


def _rank(conn, game: str, mode: str, day: Optional[str], score: float) -> dict:
    """Kullanıcının puanının sırası: kendi puanından DAHA yüksek en iyi-skorlu kullanıcı sayısı + 1."""
    where, args = ("game=? AND mode=? AND day=?", (game, mode, day)) if day else ("game=? AND mode=?", (game, mode))
    better = conn.execute(f"SELECT COUNT(*) FROM (SELECT user_id, MAX(score) s FROM arcade_runs WHERE {where} GROUP BY user_id) WHERE s > ?",
                          (*args, score)).fetchone()[0]
    total = conn.execute(f"SELECT COUNT(DISTINCT user_id) FROM arcade_runs WHERE {where}", args).fetchone()[0]
    return {"place": int(better) + 1, "of": int(total)}


@router.get("/status")
def status(game: str = Query(...), user=Depends(get_optional_user)):
    """Girişli kullanıcı için bugünün durumu (başka cihazda oynadıysa da görünür). Girişsiz: played=false."""
    if game not in GAMES:
        raise HTTPException(422, f"Unknown game '{game}'")
    today = day_key()
    out = {"game": game, "day": today, "played": False, "score": None, "results": None}
    if user is None:
        return out
    with get_conn() as conn:
        row = conn.execute("SELECT score, detail_json FROM arcade_runs WHERE user_id=? AND game=? AND day=? AND mode='daily'",
                           (int(user["sub"]), game, today)).fetchone()
    if row:
        out.update({"played": True, "score": row["score"], "results": json.loads(row["detail_json"] or "{}").get("results")})
    return out


@router.get("/leaderboard")
def leaderboard(game: str = Query(...), day: Optional[str] = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
                mode: Optional[str] = Query(None), limit: int = Query(25, ge=1, le=100)):
    """day verilirse o günün günlük tablosu; verilmezse tüm zamanlar (varsayılan mod: endless — en iyi seri)."""
    if game not in GAMES:
        raise HTTPException(422, f"Unknown game '{game}'")
    mode = mode or ("daily" if day else "endless")
    if mode not in MODES:
        raise HTTPException(422, f"mode must be one of {', '.join(MODES)}")
    where, args = ["a.game=?", "a.mode=?"], [game, mode]
    if day:
        where.append("a.day=?")
        args.append(day)
    with get_conn() as conn:
        rows = conn.execute(f"""
            SELECT u.username, MAX(a.score) AS score, MIN(a.created_at) AS first_at
            FROM arcade_runs a JOIN users u ON u.id = a.user_id
            WHERE {' AND '.join(where)} GROUP BY a.user_id ORDER BY score DESC, first_at ASC LIMIT ?""", (*args, limit)).fetchall()
        total = conn.execute(f"SELECT COUNT(DISTINCT a.user_id) FROM arcade_runs a WHERE {' AND '.join(where)}", args).fetchone()[0]
    return {"game": game, "mode": mode, "day": day, "total": int(total),
            "entries": [{"rank": i + 1, "username": r["username"], "score": r["score"]} for i, r in enumerate(rows)]}
