# -*- coding: utf-8 -*-
"""Big Games Kart Düellosu — günlük meydan okuma + Tarih modu uçları (D3b). Mantık src/arcade/duel_modes.py; maç deposu api/arcade.py'deki _DUELS.

Günlük: günde TEK kayıtlı deneme (girişli: user_id; misafir: imzalı çerez kimliği + ağ başına tavan). Sonuç maç bitince hamle kaydından `match.replay` ile
YENİDEN HESAPLANIR; sunucu durumuyla eşleşmezse reddedilir. Tohum gün bitene dek hiçbir yanıtta yok (maç sonu görünümünde de gizlenir).
Tarih: şampiyon merdiveni; ilerleme yalnız girişlide kalıcı (duel_ladder), misafirde oturum içi (istemci).
"""

from __future__ import annotations

import json
import secrets
from functools import lru_cache
from pathlib import Path
from typing import Optional

import pandas as pd
from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, Field

from src.arcade import cards as bg_cards
from src.arcade import duel as dq
from src.arcade import duel_modes as dm
from src.arcade import match as bg_match
from src.arcade.common import day_key

from . import arcade as A
from . import season_data
from .errors import api_error
from .auth import SECRET_KEY, get_optional_user
from .db import get_conn

router = APIRouter(prefix="/api/arcade", tags=["arcade-duel-modes"])
ROOT = Path(__file__).resolve().parents[1]
GUEST_DAILY_IP_CAP = 3


# ── ortak ────────────────────────────────────────────────────────────────────────

def _identity(request: Request, response: Response, user):
    uid = int(user["sub"]) if user else None
    return uid, (None if uid is not None else A._guest_id(request, response))


def _out(mid: str, rec: dict, new_log=None, extra: Optional[dict] = None) -> dict:
    """Maç görünümü; günlük modda TOHUM asla çıkmaz (maç sonu dahil)."""
    out = A._duel_out(mid, rec, new_log)
    out["view"].pop("seed", None)
    return {**out, **(extra or {})}


def _owned(rec: dict, uid, guest) -> None:
    if rec.get("mode") not in ("daily", "history"):
        raise api_error(404, "duel.match_not_found", "Match not found")
    if (rec.get("owner_uid") is not None and rec["owner_uid"] != uid) or (rec.get("owner_guest") is not None and rec["owner_guest"] != guest):
        raise api_error(404, "duel.match_not_found", "Match not found")


def _pool_deck(ids: list, cards_by_id: dict) -> list:
    deck = []
    for cid in ids:
        c = cards_by_id.get(cid)
        if c is None:
            raise api_error(404, "cards.unknown_card", f"Unknown card '{cid}'", card_id=cid)
        deck.append(c)
    try:
        bg_match.validate_deck(deck)
    except bg_match.MatchError as e:
        raise A.duel_http(e, 400)
    return deck


class DeckBody(BaseModel):
    deck: list[str] = Field(min_length=bg_match.DECK_SIZE, max_length=bg_match.DECK_SIZE)


class MoveBody(BaseModel):
    move: dict


# ── Günlük ───────────────────────────────────────────────────────────────────────

@lru_cache(maxsize=4)
def _spec(day: str, season: str) -> dict:
    return dm.daily_spec(bg_cards.build_cards(season), day, season, SECRET_KEY)


def _pub_card(c: dict) -> dict:
    return {k: c[k] for k in dq.SNAPSHOT_FIELDS if k in c}


def _daily_row(conn, day, uid, guest):
    if uid is not None:
        return conn.execute("SELECT * FROM duel_daily WHERE user_id=? AND day=?", (uid, day)).fetchone()
    return conn.execute("SELECT * FROM duel_daily WHERE guest_id=? AND day=?", (guest, day)).fetchone()


def _daily_rank(conn, day, score) -> dict:
    better = conn.execute("SELECT COUNT(*) FROM duel_daily WHERE day=? AND finished=1 AND score>?", (day, score)).fetchone()[0]
    total = conn.execute("SELECT COUNT(*) FROM duel_daily WHERE day=? AND finished=1", (day,)).fetchone()[0]
    return {"rank": better + 1, "total": total}


@router.get("/duel/daily/today")
def daily_today(request: Request, response: Response, user=Depends(get_optional_user)):
    uid, guest = _identity(request, response, user)
    day, season = day_key(), season_data.current_season()
    try:
        sp = _spec(day, season)
    except dq.DuelError as e:
        raise A._duel_err(e)
    played = None
    with get_conn() as conn:
        row = _daily_row(conn, day, uid, guest)
        if row and row["finished"]:
            d = json.loads(row["detail_json"] or "{}")
            played = {"score": row["score"], "won": d.get("winner") == 0, "final": d.get("final"), **_daily_rank(conn, day, row["score"])}
    return {"day": day, "season": season, "salary_cap": bg_match.SALARY_CAP, "deck_size": bg_match.DECK_SIZE,
            "pool": [_pub_card(c) for c in sp["pool"]], "opponent": sp["opponent"], "played": played,
            "started": bool(played is None and row is not None)}


@router.post("/duel/daily/start")
def daily_start(body: DeckBody, request: Request, response: Response, user=Depends(get_optional_user)):
    uid, guest = _identity(request, response, user)
    if A._DUELS.limited(A._duel_key(request, user), "create"):
        raise api_error(429, "duel.too_many_matches", "Too many matches, slow down")
    day, season = day_key(), season_data.current_season()
    try:
        sp = _spec(day, season)
    except dq.DuelError as e:
        raise A._duel_err(e)
    by_id = {c["id"]: c for c in sp["pool"]}
    iph = A._ip_hash(request) if guest else None
    with get_conn() as conn:
        row = _daily_row(conn, day, uid, guest)
        if row and row["finished"]:
            raise api_error(409, "duel.daily_already_played", "You already played today's challenge")
        if row and row["match_id"] in A._DUELS.m:       # yarım kalan deneme: kaldığı yerden
            rec = A._DUELS.get(row["match_id"], uid)
            return _out(row["match_id"], rec, extra={"day": day})
        deck = _pool_deck(body.deck, by_id)
        if row is None and guest:
            n = conn.execute("SELECT COUNT(*) FROM duel_daily WHERE ip_hash=? AND day=? AND guest_id IS NOT NULL", (iph, day)).fetchone()[0]
            if n >= GUEST_DAILY_IP_CAP:
                raise api_error(429, "capspace.guest_rate_limited", "Too many guest games were played from this network today. Sign in to play your own.")
        try:
            mid, rec = A._DUELS.create(deck, sp["opp_deck"], "hard", uid, season, seed=sp["seed"], opponent=sp["opponent"],
                                       extra={"mode": "daily", "day": day, "owner_uid": uid, "owner_guest": guest})
        except dq.DuelError as e:
            raise A._duel_err(e)
        if row is None:
            conn.execute("INSERT INTO duel_daily(day,user_id,guest_id,ip_hash,match_id) VALUES(?,?,?,?,?)", (day, uid, guest, iph, mid))
        else:
            conn.execute("UPDATE duel_daily SET match_id=? WHERE id=?", (mid, row["id"]))
    return _out(mid, rec, extra={"day": day})


def _finish_daily(rec: dict, mid: str, uid, guest) -> dict:
    """Maç bitti: replay ile yeniden hesapla, eşleşirse kaydet (tek sefer). Dönen: {"final": {...}}."""
    st = rec["state"]
    deck, ai = rec["decks"]
    if not dm.result_matches(st, deck, ai):
        raise api_error(409, "duel.result_unverified", "Result could not be verified")
    diff = st["score"][0] - st["score"][1]
    detail = {"winner": st["winner"], "final": list(st["score"]), "moves": st["moves"], "deck": [c["id"] for c in deck], "ai_deck": [c["id"] for c in ai],
              "season": rec["season"], "deck_sha": dq.deck_sha(deck, ai)}          # tohum (st['seed']) kasıtlı olarak yazılmaz: türetilebilir, gün sonuna dek gizli
    with get_conn() as conn:
        row = _daily_row(conn, rec["day"], uid, guest)
        if row is None or row["finished"]:
            raise api_error(409, "duel.already_recorded", "Already recorded")
        conn.execute("UPDATE duel_daily SET finished=1, score=?, detail_json=? WHERE id=?", (diff, json.dumps(detail), row["id"]))
        if uid is not None:
            conn.execute("INSERT INTO arcade_runs(user_id,game,day,mode,score,detail_json) VALUES(?,?,?,?,?,?)",
                         (uid, "duel", rec["day"], "daily", diff, json.dumps(detail)))
        rk = _daily_rank(conn, rec["day"], diff)
    rec["saved"] = True
    return {"score": diff, "won": st["winner"] == 0, "final": list(st["score"]), **rk}


@router.post("/duel/daily/{match_id}/move")
def daily_move(match_id: str, body: MoveBody, request: Request, response: Response, user=Depends(get_optional_user)):
    uid, guest = _identity(request, response, user)
    if A._DUELS.limited(A._duel_key(request, user), "move"):
        raise api_error(429, "duel.too_many_moves", "Too many moves, slow down")
    try:
        rec = A._DUELS.get(match_id, uid)
    except dq.DuelError as e:
        raise A._duel_err(e)
    if rec.get("mode") != "daily":
        raise api_error(404, "duel.match_not_found", "Match not found")
    _owned(rec, uid, guest)
    try:
        rec, new_log = A._DUELS.move(match_id, uid, body.move)
    except dq.DuelError as e:
        raise A._duel_err(e)
    extra = {}
    if rec["state"]["phase"] == "done" and not rec["saved"]:
        extra["result"] = _finish_daily(rec, match_id, uid, guest)
    return _out(match_id, rec, new_log, extra)


@router.get("/duel/daily/board")
def daily_board(day: Optional[str] = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$"), limit: int = Query(50, ge=1, le=100)):
    d = min(day or day_key(), day_key())
    with get_conn() as conn:
        rows = conn.execute("SELECT x.score, x.guest_id, u.username FROM duel_daily x LEFT JOIN users u ON u.id=x.user_id "
                            "WHERE x.day=? AND x.finished=1 ORDER BY x.score DESC, x.id ASC LIMIT ?", (d, limit)).fetchall()
    return {"day": d, "entries": [{"rank": i + 1, "name": r["username"] or "Guest", "score": r["score"]} for i, r in enumerate(rows)]}


# ── Tarih modu ───────────────────────────────────────────────────────────────────

@lru_cache(maxsize=1)
def _champions() -> tuple:
    f = ROOT / "data" / "nba_hist_playoffs.parquet"
    if not f.exists():
        return ()
    return tuple((c["season"], c["abbr"]) for c in dm.derive_champions(pd.read_parquet(f)))


@lru_cache(maxsize=64)
def _ladder(seed: str) -> tuple:
    champs = [{"season": s, "abbr": a} for s, a in _champions()]
    return tuple(dm.build_ladder(champs, seed, bg_cards.build_cards))


def _rung_pub(r: dict, unlocked: int) -> dict:
    five = dq.best_five(r["deck"])
    return {"rung": r["rung"], "label": r["label"], "season": r["season"], "monogram": r["label"][:1], "power": r["power"],
            "locked": r["rung"] > unlocked, "five": [_pub_card(c) for c in five], "filled": len(r["filled"])}


def _progress(conn, uid) -> tuple:
    row = conn.execute("SELECT rung, ladder_seed FROM duel_ladder WHERE user_id=?", (uid,)).fetchone()
    if row is None:
        seed = secrets.token_hex(6)
        conn.execute("INSERT INTO duel_ladder(user_id,rung,ladder_seed) VALUES(?,?,?)", (uid, 0, seed))
        return 0, seed
    return row["rung"], row["ladder_seed"]


@router.get("/duel/history/ladder")
def history_ladder(request: Request, seed: Optional[str] = Query(None, pattern=r"^[a-z0-9]{6,24}$"), user=Depends(get_optional_user)):
    """Girişli: kalıcı tohum + ilerleme. Misafir: ?seed= (istemci üretir, ilerleme istemcide)."""
    if not _champions():
        raise api_error(404, "duel.no_champion_data", "No champion data yet")
    if user:
        with get_conn() as conn:
            rung, seed = _progress(conn, int(user["sub"]))
        persisted = True
    else:
        seed, rung, persisted = seed or secrets.token_hex(6), 0, False
    lad = _ladder(seed)
    return {"seed": seed, "persisted": persisted, "unlocked": min(rung, len(lad) - 1), "completed": rung >= len(lad), "salary_cap": bg_match.SALARY_CAP,
            "rungs": [_rung_pub(r, rung) for r in lad]}


class HistStart(BaseModel):
    rung: int = Field(ge=0, le=9)
    deck: list[str] = Field(min_length=bg_match.DECK_SIZE, max_length=bg_match.DECK_SIZE)
    seed: Optional[str] = Field(None, pattern=r"^[a-z0-9]{6,24}$")
    unlocked: int = Field(0, ge=0, le=10)           # yalnız misafir: istemcinin ilerlemesi (sunucu doğrulamaz)


@router.post("/duel/history/start")
def history_start(body: HistStart, request: Request, response: Response, user=Depends(get_optional_user)):
    uid, guest = _identity(request, response, user)
    if A._DUELS.limited(A._duel_key(request, user), "create"):
        raise api_error(429, "duel.too_many_matches", "Too many matches, slow down")
    if uid is not None:
        with get_conn() as conn:
            prog, seed = _progress(conn, uid)
    else:
        prog, seed = body.unlocked, body.seed
        if not seed:
            raise api_error(422, "duel.seed_required", "seed is required")
    lad = _ladder(seed)
    if body.rung >= len(lad):
        raise api_error(404, "duel.no_such_rung", "No such rung")
    if body.rung > prog:
        raise api_error(403, "duel.rung_locked", "This rung is locked")
    r = lad[body.rung]
    pool = {c["id"]: c for c in bg_cards.build_cards(season_data.current_season())}
    deck = []
    for cid in body.deck:                                  # serbest havuz: herhangi bir sezon kartı (tavan altında)
        c = pool.get(cid) or bg_cards.card_by_id(cid)
        if c is None:
            raise api_error(404, "cards.unknown_card", f"Unknown card '{cid}'", card_id=cid)
        deck.append(c)
    try:
        bg_match.validate_deck(deck)
        mid, rec = A._DUELS.create(deck, r["deck"], "hard", uid, r["season"], opponent=dm_team(r), ai_cap=None,
                                   extra={"mode": "history", "rung": body.rung, "ladder_seed": seed, "owner_uid": uid, "owner_guest": guest})
    except bg_match.MatchError as e:
        raise A.duel_http(e, 400)
    except dq.DuelError as e:
        raise A._duel_err(e)
    return _out(mid, rec, extra={"rung": body.rung, "label": r["label"]})


def dm_team(r: dict) -> dict:
    """Rakip kimliği: yalnız ad (şehir + sezon) + düz monogram rengi; logo/maskot YOK."""
    return {"name": r["label"], "short": r["label"][:3].upper(), "colors": ["#3b3b3b", "#d9d9d9"], "badge": {"shape": "shield", "monogram": r["label"][0], "stripe": "band"}}


@router.post("/duel/history/{match_id}/move")
def history_move(match_id: str, body: MoveBody, request: Request, response: Response, user=Depends(get_optional_user)):
    uid, guest = _identity(request, response, user)
    if A._DUELS.limited(A._duel_key(request, user), "move"):
        raise api_error(429, "duel.too_many_moves", "Too many moves, slow down")
    try:
        rec = A._DUELS.get(match_id, uid)
    except dq.DuelError as e:
        raise A._duel_err(e)
    if rec.get("mode") != "history":
        raise api_error(404, "duel.match_not_found", "Match not found")
    _owned(rec, uid, guest)
    try:
        rec, new_log = A._DUELS.move(match_id, uid, body.move)
    except dq.DuelError as e:
        raise A._duel_err(e)
    extra = {}
    st = rec["state"]
    if st["phase"] == "done" and not rec["saved"]:
        deck, ai = rec["decks"]
        if not dm.result_matches(st, deck, ai, ai_cap=None):
            raise api_error(409, "duel.result_unverified", "Result could not be verified")
        won = st["winner"] == 0
        rec["saved"] = True
        unlocked = rec["rung"] + 1 if won else rec["rung"]
        if uid is not None:
            with get_conn() as conn:
                cur, _ = _progress(conn, uid)
                unlocked = max(cur, unlocked) if won else cur
                conn.execute("UPDATE duel_ladder SET rung=?, updated=datetime('now') WHERE user_id=?", (unlocked, uid))
                conn.execute("INSERT INTO arcade_runs(user_id,game,day,mode,score,detail_json) VALUES(?,?,?,?,?,?)",
                             (uid, "duel", day_key(), "history", st["score"][0] - st["score"][1],
                              json.dumps({"rung": rec["rung"], "won": won, "seed": st["seed"], "moves": st["moves"], "deck": [c["id"] for c in deck],
                                          "ai_deck": [c["id"] for c in ai], "season": rec["season"]})))
        extra["result"] = {"won": won, "rung": rec["rung"], "unlocked": unlocked, "completed": unlocked >= 10, "final": list(st["score"])}
    out = A._duel_out(match_id, rec, new_log)
    return {**out, **extra}
