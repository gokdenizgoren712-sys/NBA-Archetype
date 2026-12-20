# -*- coding: utf-8 -*-
"""Franchise R3 uçları: meta ağaç "Front Office" (girişli, koşular arası kalıcı), günlük koşu (herkese aynı tohum, günde TEK deneme, replay doğrulaması),
koşu bitiş kancası. Mantık src/arcade/franchise_meta.py + franchise.py. Franchise canlıda kapalı: tüm uçlar `_require_franchise` ile 404."""

from __future__ import annotations

import json
import secrets

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, Field

from src.arcade import franchise as fr
from src.arcade import franchise_meta as FM
from src.arcade.common import day_key

from . import arcade as A
from .errors import api_error
from .auth import SECRET_KEY, get_current_user, get_optional_user
from .db import get_conn

router = APIRouter(prefix="/api/arcade", tags=["arcade-franchise-meta"], dependencies=[Depends(A._require_franchise)])


def _meta(conn, uid: int) -> dict:
    row = conn.execute("SELECT points, unlocks_json FROM franchise_meta WHERE user_id=?", (uid,)).fetchone()
    return {"points": row["points"], "unlocks": json.loads(row["unlocks_json"])} if row else {"points": 0, "unlocks": []}


def _save_meta(conn, uid: int, points: int, unlocks: list) -> None:
    conn.execute("INSERT INTO franchise_meta(user_id,points,unlocks_json) VALUES(?,?,?) ON CONFLICT(user_id) DO UPDATE SET points=excluded.points, "
                 "unlocks_json=excluded.unlocks_json, updated=datetime('now')", (uid, points, json.dumps(sorted(set(unlocks)))))


_VALUE_CODES = {"Unknown mode": "franchise.unknown_mode", "Unknown coach": "franchise.unknown_coach", "This mode cannot be raced": "franchise.mode_not_raceable"}


def check_new(body, user) -> tuple:
    """Yeni koşu modu/seçenekleri + meta kilit doğrulaması. Misafir yalnız varsayılan kampanya; günlük mod /franchise/daily/start'tan."""
    mode = body.mode if body else "campaign"
    if mode == "daily":
        raise api_error(400, "franchise.use_daily_endpoint", "Use the daily challenge endpoint")
    try:
        opts = FM.normalize_opts(mode, {"coach": body.coach, "scout4": body.scout4} if body else None)
    except ValueError as e:
        code = _VALUE_CODES.get(str(e), "arcade.invalid_request")
        raise api_error(422, code, str(e))
    need = FM.required_unlocks(mode, opts)
    if need:
        if user is None:
            raise api_error(403, "franchise.sign_in_for_unlocks", "Sign in to use Front Office unlocks")
        with get_conn() as conn:
            have = set(_meta(conn, int(user["sub"]))["unlocks"])
        miss = [k for k in need if k not in have]
        if miss:
            raise api_error(403, "franchise.locked", f"Locked: {', '.join(miss)}", missing=", ".join(miss))
    return mode, opts


def finish_hook(conn, row, st: dict, U) -> None:
    """Koşu bitti. Günlük: skor hamle kaydından yeniden hesaplanır; eşleşmezse 409 (kayıt yazılmaz). Diğerleri: girişliye meta puan."""
    if st.get("mode") == "daily":
        rp = fr.replay(U, st["seed"], st["moves"], "daily")
        if rp["score"] != st["score"] or rp["phase"] != "finished":
            raise api_error(409, "duel.result_unverified", "Result could not be verified")
        d = conn.execute("SELECT id, finished FROM franchise_daily WHERE run_id=?", (row["id"],)).fetchone()
        if d and not d["finished"]:
            detail = {"history": st["history"], "moves": st["moves"]}            # tohum yazılmaz (türetilebilir; gün sonuna dek gizli)
            conn.execute("UPDATE franchise_daily SET finished=1, score=?, detail_json=? WHERE id=?", (st["score"], json.dumps(detail), d["id"]))
        return
    if st.get("race"):                                    # yarış koşusu: replay doğrula + katılımcı kaydı; meta puan yok (eşit koşul)
        _race_record(conn, row, st, U)
        return
    if row["user_id"] is not None:
        m = _meta(conn, row["user_id"])
        _save_meta(conn, row["user_id"], m["points"] + FM.meta_points(st["score"]), m["unlocks"])


# ── Meta ağaç ─────────────────────────────────────────────────────────────────────
def meta_payload(uid: int) -> dict:
    """GET /franchise/meta gövdesi (rota api/arcade.py'de: `/franchise/{run_id}` ile çakışmasın)."""
    with get_conn() as conn:
        m = _meta(conn, uid)
    return {**m, "catalog": FM.UNLOCKS, "coaches": list(FM.COACH_BY_ID.values()), "eras": list(FM.ERAS), "modes": list(FM.MODES), "coach_shift": FM.COACH_SHIFT}


class UnlockBody(BaseModel):
    key: str


@router.post("/franchise/meta/unlock")
def meta_unlock(body: UnlockBody, user=Depends(get_current_user)):
    if body.key not in FM.UNLOCKS:
        raise api_error(422, "franchise.unknown_unlock", "Unknown unlock")
    uid = int(user["sub"])
    with get_conn() as conn:
        m = _meta(conn, uid)
        if body.key in m["unlocks"]:
            raise api_error(409, "franchise.already_unlocked", "Already unlocked")
        cost = FM.UNLOCKS[body.key]
        if m["points"] < cost:
            raise api_error(402, "franchise.unlock_need_points", f"Not enough Front Office points ({m['points']} / {cost})", points=m["points"], cost=cost)
        _save_meta(conn, uid, m["points"] - cost, m["unlocks"] + [body.key])
        m = _meta(conn, uid)
    return m


# ── Günlük koşu ───────────────────────────────────────────────────────────────────
def _identity(request: Request, response: Response, user):
    uid = int(user["sub"]) if user else None
    return uid, (None if uid is not None else A._guest_id(request, response))


def _drow(conn, day, uid, guest):
    if uid is not None:
        return conn.execute("SELECT * FROM franchise_daily WHERE user_id=? AND day=?", (uid, day)).fetchone()
    return conn.execute("SELECT * FROM franchise_daily WHERE guest_id=? AND day=?", (guest, day)).fetchone()


def _rank(conn, day, score) -> dict:
    better = conn.execute("SELECT COUNT(*) FROM franchise_daily WHERE day=? AND finished=1 AND score>?", (day, score)).fetchone()[0]
    total = conn.execute("SELECT COUNT(*) FROM franchise_daily WHERE day=? AND finished=1", (day,)).fetchone()[0]
    return {"rank": better + 1, "total": total}


@router.get("/franchise/daily/today")
def daily_today(request: Request, response: Response, user=Depends(get_optional_user)):
    uid, guest = _identity(request, response, user)
    day = day_key()
    with get_conn() as conn:
        row = _drow(conn, day, uid, guest)
        played = {"score": row["score"], **_rank(conn, day, row["score"])} if row and row["finished"] else None
    return {"day": day, "seasons": fr.DAILY_SEASONS, "played": played, "started": bool(row and not row["finished"])}


@router.post("/franchise/daily/start")
def daily_start(request: Request, response: Response, user=Depends(get_optional_user)):
    uid, guest = _identity(request, response, user)
    if A._fr_limited(A._duel_key(request, user)):
        raise api_error(429, "franchise.too_many_runs", "Too many new runs — slow down")
    day = day_key()
    U = fr._universe()
    iph = A._ip_hash(request) if guest else None
    token = secrets.token_urlsafe(18)
    with get_conn() as conn:
        row = _drow(conn, day, uid, guest)
        if row and row["finished"]:
            raise api_error(409, "franchise.daily_already_played", "You already played today's run")
        if row:                                           # yarım kalan günlük koşu: aynı koşu, yeni token (kimlik çerez/hesaptan doğrulandı)
            conn.execute("UPDATE franchise_runs SET token_hash=? WHERE id=?", (A._fr_hash(token), row["run_id"]))
            st = json.loads(conn.execute("SELECT state_json FROM franchise_runs WHERE id=?", (row["run_id"],)).fetchone()["state_json"])
            return {"run_id": row["run_id"], "token": token, "view": fr.view(U, st)}
        if guest:
            n = conn.execute("SELECT COUNT(*) FROM franchise_daily WHERE ip_hash=? AND day=? AND guest_id IS NOT NULL", (iph, day)).fetchone()[0]
            if n >= A.GUEST_DAILY_IP_CAP:
                raise api_error(429, "capspace.guest_rate_limited", "Too many guest games were played from this network today. Sign in to play your own.")
        seed = FM.daily_seed(day, SECRET_KEY)
        st = fr.new_run(U, seed, "daily")
        run_id = secrets.token_urlsafe(9)
        conn.execute("INSERT INTO franchise_runs(id,user_id,token_hash,seed,state_json) VALUES(?,?,?,?,?)", (run_id, uid, A._fr_hash(token), seed, json.dumps(st)))
        conn.execute("INSERT INTO franchise_daily(day,user_id,guest_id,ip_hash,run_id) VALUES(?,?,?,?,?)", (day, uid, guest, iph, run_id))
    return {"run_id": run_id, "token": token, "view": fr.view(U, st)}


@router.get("/franchise/daily/board")
def daily_board(day: str = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$"), limit: int = Query(50, ge=1, le=100)):
    d = min(day or day_key(), day_key())
    with get_conn() as conn:
        rows = conn.execute("SELECT x.score, u.username FROM franchise_daily x LEFT JOIN users u ON u.id=x.user_id WHERE x.day=? AND x.finished=1 "
                            "ORDER BY x.score DESC, x.id ASC LIMIT ?", (d, limit)).fetchall()
    return {"day": d, "entries": [{"rank": i + 1, "name": r["username"] or "Guest", "score": r["score"]} for i, r in enumerate(rows)]}


# ── Aynı Tohum Yarışı ─────────────────────────────────────────────────────────────────
def _race_record(conn, row, st: dict, U) -> None:
    rp = fr.replay(U, st["seed"], st["moves"], st.get("mode", "campaign"))
    if rp["score"] != st["score"] or rp["phase"] != "finished":
        raise api_error(409, "duel.result_unverified", "Result could not be verified")
    conn.execute("INSERT OR IGNORE INTO franchise_races(code,run_id,user_id,score,summary_json) VALUES(?,?,?,?,?)",
                 (st["race"], row["id"], row["user_id"], st["score"], json.dumps(FM.race_summary(st))))


class RaceBody(BaseModel):
    token: str | None = None


@router.post("/franchise/{run_id}/race")
def race_create(run_id: str, body: RaceBody, user=Depends(get_optional_user)):
    """Biten koşudan "Challenge a friend" kodu. Yalnız campaign/era/capped (günlük hariç); kaynak koşu da katılımcı olarak doğrulanıp yazılır."""
    U = fr._universe()
    with get_conn() as conn:
        row = A._fr_load(conn, run_id, body.token, user)
        st = json.loads(row["state_json"])
        if st["phase"] != "finished":
            raise api_error(400, "franchise.finish_run_first", "Finish the run first")
        if st.get("mode", "campaign") not in FM.RACE_MODES:
            raise api_error(400, "franchise.mode_not_raceable", "This mode cannot be raced")
        code = st.get("race") or FM.race_encode(st["seed"], st["mode"], SECRET_KEY)
        if not st.get("race"):
            st["race"] = code
            conn.execute("UPDATE franchise_runs SET state_json=? WHERE id=?", (json.dumps(st), run_id))      # aynı koşu aynı kodu verir
        _race_record(conn, row, st, U)
    return {"code": code}


@router.post("/franchise/race/{code}/start")
def race_start(code: str, request: Request, user=Depends(get_optional_user)):
    """Kodla aynı tohum/modla yeni koşu; meta kilitleri bu koşu için kapalı (seçenek yok)."""
    if A._fr_limited(A._duel_key(request, user)):
        raise api_error(429, "franchise.too_many_runs", "Too many new runs — slow down")
    dec = FM.race_decode(code, SECRET_KEY)
    if not dec:
        raise api_error(404, "franchise.race_not_found", "Race not found")
    seed, mode = dec
    U = fr._universe()
    st = fr.new_run(U, seed, mode, None)
    st["race"] = code
    run_id, token = secrets.token_urlsafe(9), secrets.token_urlsafe(18)
    with get_conn() as conn:
        conn.execute("INSERT INTO franchise_runs(id,user_id,token_hash,seed,state_json) VALUES(?,?,?,?,?)",
                     (run_id, int(user["sub"]) if user else None, A._fr_hash(token), seed, json.dumps(st)))
    return {"run_id": run_id, "token": token, "view": fr.view(U, st)}


@router.get("/franchise/race/{code}")
def race_get(code: str):
    dec = FM.race_decode(code, SECRET_KEY)
    if not dec:
        raise api_error(404, "franchise.race_not_found", "Race not found")
    _, mode = dec
    with get_conn() as conn:
        rows = conn.execute("SELECT r.score, r.summary_json, u.username FROM franchise_races r LEFT JOIN users u ON u.id=r.user_id WHERE r.code=? "
                            "ORDER BY r.score DESC, r.created ASC", (code,)).fetchall()
    out = []
    for i, r in enumerate(rows):
        s = json.loads(r["summary_json"])
        out.append({"rank": i + 1, "name": r["username"] or "Guest", "score": r["score"], "titles": s["titles"], "seasons": s["seasons"]})
    return {"mode": mode, "seasons": fr.SEASONS, "participants": out}
