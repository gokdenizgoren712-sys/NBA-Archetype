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

import base64
import os
import hashlib
import hmac
import json
import secrets
import sys
import threading
import time
from functools import lru_cache
from pathlib import Path
from typing import Optional

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from .errors import api_error
from .arcade_errors import duel_http, fr_http
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.arcade import cards as bg_cards  # noqa: E402
from src.arcade import capspace as cs  # noqa: E402
from src.arcade import chemistry as ch  # noqa: E402
from src.arcade import duel as dq  # noqa: E402
from src.arcade import franchise as fr  # noqa: E402
from src.arcade import match as bg_match  # noqa: E402
from src.arcade import deal as dl  # noqa: E402
from src.arcade import daily_player as dpl  # noqa: E402
from src.arcade import higher_lower as hl  # noqa: E402
from src.arcade.common import SITE, day_key, share_url, valid_seed  # noqa: E402

from . import season_data  # noqa: E402
from .auth import SECRET_KEY, get_current_user, get_optional_user  # noqa: E402
from .db import get_conn  # noqa: E402

router = APIRouter(prefix="/api/arcade", tags=["Games"])

GAMES = ("higher-lower", "chemistry", "daily-player", "deal", "deal-lineup", "cap-space")
RUN_GAMES = ("higher-lower",)      # /runs: seçim listesi (left/right) ile skorlanan oyunlar
MODES = ("daily", "endless")
GAME_MODES = {"higher-lower": MODES, "chemistry": ch.MODES, "daily-player": dpl.MODES, "deal": dl.MODES, "deal-lineup": dl.MODES, "cap-space": ("daily",)}
BOARD_DEFAULT_MODE = {"higher-lower": "endless", "chemistry": "practice", "daily-player": "practice", "deal": "practice", "deal-lineup": "practice", "cap-space": "daily"}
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
        raise api_error(503, "arcade.player_data_unavailable", "Player data is not available right now.")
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
        raise api_error(422, "arcade.invalid_mode", f"mode must be one of {', '.join(MODES)}", options=', '.join(MODES))
    today = day_key()
    if mode == "daily":
        if day and day != today:
            raise api_error(409, "arcade.new_daily_puzzle", "A new daily puzzle is available. Reload to play it.")
        return today, today
    if not valid_seed(seed):
        raise api_error(422, "arcade.endless_needs_seed", "endless mode needs a seed (6-24 lowercase letters or digits)")
    return f"endless-{seed}", today


@router.get("/hl/round")
def hl_round(mode: str = Query("daily"), seed: Optional[str] = Query(None), day: Optional[str] = Query(None),
             i: int = Query(0, ge=0, le=hl.DAILY_ROUNDS * 40)):
    key, today = _hl_key(mode, day, seed)
    if mode == "daily" and i >= hl.DAILY_ROUNDS:
        raise api_error(422, "arcade.daily_round_count", f"The daily puzzle has {hl.DAILY_ROUNDS} rounds", daily_rounds=hl.DAILY_ROUNDS)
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
        raise api_error(422, "arcade.daily_round_count", f"The daily puzzle has {hl.DAILY_ROUNDS} rounds", daily_rounds=hl.DAILY_ROUNDS)
    return hl.check_answer(pool(), body.mode, key, body.i, body.pick)


# ── Koşular, durum, liderlik tablosu ────────────────────────────────────────

class RunBody(BaseModel):
    game: str
    mode: str = "daily"
    seed: Optional[str] = None
    day: Optional[str] = None
    picks: list[str] = Field(default_factory=list, max_length=MAX_PICKS)


def _score_picks(body: RunBody) -> tuple[dict, str, str]:
    if body.game not in RUN_GAMES:
        raise api_error(422, "arcade.unknown_game", f"Unknown game '{body.game}'", game=body.game)
    if any(p not in ("left", "right") for p in body.picks):
        raise api_error(422, "arcade.invalid_pick", "picks must be 'left' or 'right'")
    key, today = _hl_key(body.mode, body.day, body.seed)
    return hl.score_run(pool(), body.mode, key, body.picks), key, today


@router.post("/runs")
def post_run(body: RunBody, user=Depends(get_optional_user)):
    """Seçimlerden skoru sunucuda hesaplar; girişliyse kaydeder (günlük: aynı gün + oyun için tek kayıt)."""
    res, key, today = _score_picks(body)
    if body.mode == "daily" and not res["complete"]:
        raise api_error(422, "arcade.daily_run_incomplete", "A daily run needs all rounds answered")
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


# ── Big Games kartları (G0a) ───────────────────────────────────────────────────

@router.get("/cards")
def cards_list(season: Optional[str] = Query(None, pattern=r"^\d{4}-\d{2}$"),
               rarity: Optional[str] = Query(None), class_group: Optional[str] = Query(None),
               limit: int = Query(100, ge=1, le=500)):
    """Sezonun oyuncu kartları (overall persantiline göre azalan). Sezon verilmezse güncel NBA sezonu."""
    season = season or season_data.current_season()
    if rarity is not None and rarity not in bg_cards.RARITY_NAMES:
        raise api_error(422, "arcade.unknown_rarity", f"Unknown rarity '{rarity}'", rarity=rarity)
    if class_group is not None and class_group not in bg_cards.CLASS_GROUPS:
        raise api_error(422, "arcade.unknown_class_group", f"Unknown class_group '{class_group}'", class_group=class_group)
    allc = bg_cards.build_cards(season)
    if not allc:
        raise api_error(404, "arcade.no_cards_for_season", f"No cards for season '{season}'", season=season)
    rows = [c for c in allc if (rarity is None or c["rarity"] == rarity) and (class_group is None or c["class_group"] == class_group)]
    return {"season": season, "total": len(rows), "cards": rows[:limit]}


@router.get("/cards/{card_id}")
def card_get(card_id: str):
    c = bg_cards.card_by_id(card_id)
    if c is None:
        raise api_error(404, "arcade.card_not_found", "Card not found")
    return c


# ── Big Games / Kart Düellosu — tek oyunculu (D1a) ───────────────────────────────

_DUELS = dq.Store()


def _duel_err(e: "dq.DuelError"):
    return duel_http(e)


def _duel_key(request: Request, user) -> str:
    return f"u{user['sub']}" if user else f"ip{request.client.host if request.client else '?'}"


def _duel_pool(season: Optional[str]):
    season = season or season_data.current_season()
    pool = bg_cards.build_cards(season)
    if not pool:
        raise api_error(404, "arcade.no_cards_for_season", f"No cards for season '{season}'", season=season)
    return season, pool


class DuelSingleBody(BaseModel):
    deck: list[str] = Field(min_length=bg_match.DECK_SIZE, max_length=bg_match.DECK_SIZE)
    level: str = "medium"
    season: Optional[str] = Field(None, pattern=r"^\d{4}-\d{2}$")


class DuelMoveBody(BaseModel):
    move: dict


@router.get("/duel/presets")
def duel_presets(season: Optional[str] = Query(None, pattern=r"^\d{4}-\d{2}$")):
    """Stil başına havuzdan üretilmiş hazır desteler (maaş tavanı altında, uydurma takım kimliğiyle)."""
    season, pool = _duel_pool(season)
    return {"season": season, "salary_cap": bg_match.SALARY_CAP, "deck_size": bg_match.DECK_SIZE,
            "presets": dq.preset_decks(pool, season)}


def _duel_out(mid: str, rec: dict, new_log=None, saved=None) -> dict:
    out = {"match_id": mid, "view": bg_match.view(rec["state"], 0), "opponent": rec["opponent"], "level": rec["level"],
           "salary_cap": bg_match.SALARY_CAP}
    if new_log is not None:
        out["new_log"] = new_log
    if saved is not None:
        out["saved"] = saved
    return out


def _duel_save(rec: dict, user) -> bool:
    """Maç bitince girişli kullanıcı için tek kayıt (arcade_runs, replay ile doğrulanabilir). Girişsiz: kaydedilmez."""
    if user is None or rec["saved"] or rec["state"]["phase"] != "done":
        return False
    fr = dq.final_record(rec)
    with get_conn() as conn:
        conn.execute("INSERT INTO arcade_runs(user_id,game,day,mode,score,detail_json) VALUES(?,?,?,?,?,?)",
                     (int(user["sub"]), "duel", day_key(), f"single-{rec['level']}", fr["score"], json.dumps(fr["detail"])))
    rec["saved"] = True
    return True


@router.get("/duel/seasons")
def duel_seasons():
    """Deste kurucu sezon seçici: kart üretilebilen sezonlar (yeniden eskiye) + güncel sezon."""
    return {"seasons": bg_cards.seasons_available(), "current": season_data.current_season(), "salary_cap": bg_match.SALARY_CAP}


class DuelStrengthBody(BaseModel):
    card_ids: list[str] = Field(min_length=1, max_length=bg_match.DECK_SIZE)


@router.post("/duel/strength")
def duel_strength(body: DuelStrengthBody):
    """Deste kurucu / saha önizlemesi: 5 kart → o beşlinin gücü; 6–12 kart → en iyi beşli + gücü (sunucu hesaplar)."""
    cs = []
    for cid in body.card_ids:
        c = bg_cards.card_by_id(cid)
        if c is None:
            raise api_error(404, "cards.unknown_card", f"Unknown card '{cid}'", card_id=cid)
        cs.append(c)
    if len({c["player_id"] for c in cs}) != len(cs):
        raise api_error(400, "duel.duplicate_player", "Same player twice")
    five = cs if len(cs) == bg_match.LINEUP_SIZE else (dq.best_five(cs) if len(cs) > bg_match.LINEUP_SIZE else None)
    if five is None:
        return {"lineup": [], "strength": None, "salary_cap": bg_match.SALARY_CAP}
    st = bg_match.lineup_strength(five)
    return {"lineup": [c["id"] for c in five], "strength": {k: st[k] for k in ("power", "affinity", "chem", "mult", "pillars")},
            "pair_fit": bg_match.pair_fit(five), "salary_cap": bg_match.SALARY_CAP}


@router.post("/duel/single")
def duel_single(body: DuelSingleBody, request: Request, user=Depends(get_optional_user)):
    if body.level not in dq.LEVELS:
        raise api_error(422, "duel.unknown_level", f"Unknown level '{body.level}'", level=body.level)
    if _DUELS.limited(_duel_key(request, user), "create"):
        raise api_error(429, "duel.too_many_matches", "Too many matches, slow down")
    season, pool = _duel_pool(body.season)
    deck = []
    for cid in body.deck:   # serbest havuz: farklı sezonlar karışabilir
        c = bg_cards.card_by_id(cid)
        if c is None:
            raise api_error(404, "cards.unknown_card", f"Unknown card '{cid}'", card_id=cid)
        deck.append(c)
    try:
        bg_match.validate_deck(deck)
        mine = {c["player_id"] for c in deck}      # AI insanın oyuncularını seçmez (aynı oyuncu iki yanda olmaz)
        ai = dq.ai_deck([c for c in pool if c["player_id"] not in mine], secrets.token_hex(6), body.level)
        mid, rec = _DUELS.create(deck, ai, body.level, int(user["sub"]) if user else None, season)
    except bg_match.MatchError as e:
        raise duel_http(e, 400)
    except dq.DuelError as e:
        raise _duel_err(e)
    return _duel_out(mid, rec)


@router.get("/duel/single/{match_id}")
def duel_single_get(match_id: str, user=Depends(get_optional_user)):
    try:
        rec = _DUELS.get(match_id, int(user["sub"]) if user else None)
    except dq.DuelError as e:
        raise _duel_err(e)
    return _duel_out(match_id, rec)


@router.post("/duel/single/{match_id}/move")
def duel_single_move(match_id: str, body: DuelMoveBody, request: Request, user=Depends(get_optional_user)):
    if _DUELS.limited(_duel_key(request, user), "move"):
        raise api_error(429, "duel.too_many_moves", "Too many moves, slow down")
    try:
        rec, new_log = _DUELS.move(match_id, int(user["sub"]) if user else None, body.move)
    except dq.DuelError as e:
        raise _duel_err(e)
    return _duel_out(match_id, rec, new_log, _duel_save(rec, user))


# ── Franchise Roguelike (R1 backend) ────────────────────────────────────────────────

_FR_LOCKS: dict = {}
_FR_LOCKS_GUARD = threading.Lock()
_FR_HITS: dict = {}
FR_NEW_BURST, FR_NEW_WINDOW = 10, 600.0          # anahtar başına 10 dk'da en çok 10 yeni koşu


def _fr_lock(run_id: str) -> threading.Lock:
    with _FR_LOCKS_GUARD:
        return _FR_LOCKS.setdefault(run_id, threading.Lock())


def _fr_limited(key: str) -> bool:
    now = time.monotonic()
    q = [t for t in _FR_HITS.get(key, []) if now - t < FR_NEW_WINDOW]
    if len(q) >= FR_NEW_BURST:
        _FR_HITS[key] = q
        return True
    q.append(now)
    _FR_HITS[key] = q
    return False


def _fr_hash(token: str) -> str:
    return hashlib.sha256((token or "").encode()).hexdigest()


def _fr_load(conn, run_id: str, token: Optional[str], user):
    """Koşuyu yükle ve sahipliği doğrula: token özeti eşleşir ya da girişli kullanıcı sahibidir. Yoksa/yetkisizse 404 (varlık sızdırmaz)."""
    row = conn.execute("SELECT * FROM franchise_runs WHERE id=?", (run_id,)).fetchone()
    owner_ok = bool(row) and user is not None and row["user_id"] is not None and int(user["sub"]) == row["user_id"]
    if not row or not (owner_ok or (token and hmac.compare_digest(_fr_hash(token), row["token_hash"]))):
        raise api_error(404, "arcade.run_not_found", "Run not found")
    return row


class FranchiseActBody(BaseModel):
    action: dict
    token: Optional[str] = None


def franchise_enabled() -> bool:
    """Franchise Roguelike canlıda KAPALI (sürüm kesimi 2026-12-19); FRANCHISE_ENABLED=1 ile açılır (ön yüz bayrağı:
    frontend/src/constants/features.js). Her istekte okunur → testler ortam değişkeniyle açar."""
    return os.environ.get("FRANCHISE_ENABLED", "0") == "1"


def _require_franchise():
    if not franchise_enabled():
        raise api_error(404, "arcade.not_found", "Not found")


class FranchiseNewBody(BaseModel):
    mode: str = "campaign"
    coach: Optional[str] = None
    scout4: bool = False


@router.post("/franchise/new", dependencies=[Depends(_require_franchise)])
def franchise_new(request: Request, body: Optional[FranchiseNewBody] = None, user=Depends(get_optional_user)):
    if _fr_limited(_duel_key(request, user)):
        raise api_error(429, "franchise.too_many_runs", "Too many new runs — slow down")
    U = fr._universe()
    seed = secrets.token_hex(8)
    from . import arcade_franchise_meta as fm
    mode, opts = fm.check_new(body, user)                  # meta kilitleri (girişli) doğrulanır; günlük mod ayrı uçtan
    st = fr.new_run(U, seed, mode, opts)
    run_id, token = secrets.token_urlsafe(9), secrets.token_urlsafe(18)
    with get_conn() as conn:
        conn.execute("INSERT INTO franchise_runs(id,user_id,token_hash,seed,state_json) VALUES(?,?,?,?,?)",
                     (run_id, int(user["sub"]) if user else None, _fr_hash(token), seed, json.dumps(st)))
    return {"run_id": run_id, "token": token, "view": fr.view(U, st)}


@router.get("/franchise/mine", dependencies=[Depends(_require_franchise)])
def franchise_mine(user=Depends(get_optional_user)):
    """Girişli kullanıcının en son güncellenen BİTMEMİŞ koşusu (token'sız devam için); yoksa run=null."""
    if user is None:
        return {"run": None}
    with get_conn() as conn:
        row = conn.execute("SELECT id, state_json FROM franchise_runs WHERE user_id=? AND finished=0 ORDER BY updated DESC, rowid DESC LIMIT 1",
                           (int(user["sub"]),)).fetchone()
    if not row:
        return {"run": None}
    st = json.loads(row["state_json"])
    return {"run": {"run_id": row["id"], "season": st["season"], "phase": st["phase"], "score": st["score"]}}


@router.get("/franchise/meta", dependencies=[Depends(_require_franchise)])
def franchise_meta(user=Depends(get_current_user)):
    """Front Office meta ağacı (girişli). `/franchise/{run_id}`'den ÖNCE tanımlı olmalı (yoksa "meta" run_id sanılır)."""
    from . import arcade_franchise_meta as fm
    return fm.meta_payload(int(user["sub"]))


class FranchiseStrengthBody(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=12)
    token: Optional[str] = None


@router.post("/franchise/{run_id}/strength", dependencies=[Depends(_require_franchise)])
def franchise_strength(run_id: str, body: FranchiseStrengthBody, user=Depends(get_optional_user)):
    """Kadro tahtası önizlemesi (beşli gücü + pair_fit); kartlar koşunun kendi kartlarından çözülür."""
    with get_conn() as conn:
        row = _fr_load(conn, run_id, body.token, user)
    try:
        return fr.strength_of(fr._universe(), json.loads(row["state_json"]), body.ids)
    except fr.FranchiseError as e:
        raise fr_http(e)


@router.get("/franchise/{run_id}", dependencies=[Depends(_require_franchise)])
def franchise_get(run_id: str, token: Optional[str] = Query(None), user=Depends(get_optional_user)):
    with get_conn() as conn:
        row = _fr_load(conn, run_id, token, user)
    return {"run_id": run_id, "view": fr.view(fr._universe(), json.loads(row["state_json"]))}


@router.post("/franchise/{run_id}/act", dependencies=[Depends(_require_franchise)])
def franchise_act(run_id: str, body: FranchiseActBody, user=Depends(get_optional_user)):
    U = fr._universe()
    with _fr_lock(run_id):
        with get_conn() as conn:
            row = _fr_load(conn, run_id, body.token, user)
            st = json.loads(row["state_json"])
            try:
                fr.act(U, st, body.action)
            except fr.FranchiseError as e:
                raise fr_http(e)
            done = st["phase"] == "finished"
            if done and not row["finished"]:
                from . import arcade_franchise_meta as fm
                fm.finish_hook(conn, row, st, U)               # günlük: replay doğrulaması + kayıt (uyuşmazsa 409); diğerleri: meta puan
            conn.execute("UPDATE franchise_runs SET state_json=?, updated=datetime('now'), finished=?, score=? WHERE id=?",
                         (json.dumps(st), int(done), st["score"], run_id))
            if done and not row["finished"] and row["user_id"] is not None:
                conn.execute("INSERT INTO arcade_runs(user_id,game,day,mode,score,detail_json) VALUES(?,?,?,?,?,?)",
                             (row["user_id"], "franchise", day_key(), "daily" if st.get("mode") == "daily" else "run", st["score"],
                              json.dumps({"seed": st["seed"], "moves": st["moves"], "history": st["history"], "mode": st.get("mode", "campaign")})))
    return {"run_id": run_id, "view": fr.view(U, st)}


@router.get("/status")
def status(game: str = Query(...), user=Depends(get_optional_user)):
    """Girişli kullanıcı için bugünün durumu (başka cihazda oynadıysa da görünür). Girişsiz: played=false."""
    if game not in GAMES:
        raise api_error(422, "arcade.unknown_game", f"Unknown game '{game}'", game=game)
    today = day_key()
    out = {"game": game, "day": today, "played": False, "score": None, "results": None, "detail": None}
    if user is None:
        return out
    with get_conn() as conn:
        row = conn.execute("SELECT score, detail_json FROM arcade_runs WHERE user_id=? AND game=? AND day=? AND mode='daily'",
                           (int(user["sub"]), game, today)).fetchone()
    if row:
        det = json.loads(row["detail_json"] or "{}")
        out.update({"played": True, "score": row["score"], "results": det.get("results"), "detail": det if game != "higher-lower" else None})
    return out


@router.get("/leaderboard")
def leaderboard(game: str = Query(...), day: Optional[str] = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
                mode: Optional[str] = Query(None), limit: int = Query(25, ge=1, le=100)):
    """day verilirse o günün günlük tablosu; verilmezse tüm zamanlar (varsayılan mod: endless — en iyi seri)."""
    if game not in GAMES:
        raise api_error(422, "arcade.unknown_game", f"Unknown game '{game}'", game=game)
    mode = mode or ("daily" if day else BOARD_DEFAULT_MODE[game])
    if mode not in GAME_MODES[game]:
        raise api_error(422, "arcade.invalid_mode", f"mode must be one of {', '.join(GAME_MODES[game])}", options=', '.join(GAME_MODES[game]))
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


# ── Chemistry Puzzle ────────────────────────────────────────────────────────

def chem_source(mode: str, key: str):
    """(skor tablosu, affinity_matrix | None, sezon). Günlük = güncel NBA sezonu (+ ampirik affinity, api/main.py
    ile aynı çağrı); alıştırma = tohumdan seçilen tarihsel sezon (varsayılan öncül). Testlerde monkeypatch edilir."""
    from src.arcade.common import rng
    if mode == "daily":
        try:
            from . import main as m
            table = m._load_scores()
            if len(ch.eligible(table)) >= ch.POOL_SIZE:   # yetersiz havuzda 500 yerine tarihsel yedek
                return table, m._affinity_or_none(), season_data.current_season()
        except Exception:
            pass                                # güncel sezon dosyası yoksa tarihsel yedeğe düş
    hist_p = ROOT / "data" / "historical__labeled.parquet"
    if not hist_p.exists():
        raise api_error(503, "arcade.player_data_unavailable", "Player data is not available right now.")
    hist = _hist_frame(_mtime(hist_p))
    seasons = sorted(hist["SEASON"].unique())
    season = rng(ch.GAME, "season", key).choice(seasons)
    return hist[hist["SEASON"] == season], None, season


@lru_cache(maxsize=1)
def _hist_frame(_sig: float) -> pd.DataFrame:
    return pd.read_parquet(ROOT / "data" / "historical__labeled.parquet")


def _chem_key(mode: str, day: Optional[str], seed: Optional[str]) -> tuple[str, str]:
    if mode not in ch.MODES:
        raise api_error(422, "arcade.invalid_mode", f"mode must be one of {', '.join(ch.MODES)}", options=', '.join(ch.MODES))
    today = day_key()
    if mode == "daily":
        if day and day != today:
            raise api_error(409, "arcade.new_daily_puzzle", "A new daily puzzle is available. Reload to play it.")
        return today, today
    if not seed or not valid_seed(seed):
        raise api_error(422, "arcade.practice_needs_seed", "practice mode needs a seed (6-24 lowercase letters or digits)")
    return f"practice-{seed}", today


@lru_cache(maxsize=64)
def _chem_state(mode: str, key: str):
    table, aff, season = chem_source(mode, key)
    puzzle = ch.build_puzzle(table, key, aff)
    return puzzle, ch.all_combos(puzzle, aff), aff, season


@router.get("/chem/puzzle")
def chem_puzzle(mode: str = Query("daily"), seed: Optional[str] = Query(None), day: Optional[str] = Query(None)):
    key, today = _chem_key(mode, day, seed)
    puzzle, _, _, season = _chem_state(mode, key)
    return {"game": ch.GAME, "mode": mode, "day": today, "season": season, "size": ch.TEAM, "players": ch.public_puzzle(puzzle, season)}


class ChemSubmit(BaseModel):
    mode: str = "daily"
    seed: Optional[str] = None
    day: Optional[str] = None
    names: list[str] = Field(..., min_length=ch.TEAM, max_length=ch.TEAM)


@router.post("/chem/submit")
def chem_submit(body: ChemSubmit, user=Depends(get_optional_user)):
    """Beşliyi sunucuda puanlar; en iyi beşli ve açıklama ancak burada döner. Girişli + günlük: tek deneme."""
    key, today = _chem_key(body.mode, body.day, body.seed)
    puzzle, combos, aff, season = _chem_state(body.mode, key)
    try:
        res = ch.judge(puzzle, body.names, aff, combos, season)
    except ValueError as e:
        raise api_error(422, "arcade.invalid_request", str(e))
    out = {"game": ch.GAME, "mode": body.mode, "day": today, "season": season, **res, "saved": False, "rank_board": None,
           "share": ch.share_text(res["pct"], res["archetypes"], f"{SITE}/basketball/game/chemistry")}
    if user is None:
        return out
    uid = int(user["sub"])
    detail = json.dumps(res)
    with get_conn() as conn:
        if body.mode == "daily":
            cur = conn.execute("INSERT OR IGNORE INTO arcade_runs(user_id,game,day,mode,score,detail_json) VALUES(?,?,?,?,?,?)",
                               (uid, ch.GAME, today, "daily", res["pct"], detail))
            out["saved"] = cur.rowcount > 0
            if not out["saved"]:
                row = conn.execute("SELECT score, detail_json FROM arcade_runs WHERE user_id=? AND game=? AND day=? AND mode='daily'",
                                   (uid, ch.GAME, today)).fetchone()
                out.update({**json.loads(row["detail_json"] or "{}"), "already_played": True})
            out["rank_board"] = _rank(conn, ch.GAME, "daily", today, out["pct"])
        else:
            conn.execute("INSERT INTO arcade_runs(user_id,game,day,mode,score,detail_json) VALUES(?,?,?,?,?,?)",
                         (uid, ch.GAME, today, "practice", res["pct"], detail))
            out["saved"] = True
            out["rank_board"] = _rank(conn, ch.GAME, "practice", None, res["pct"])
    return out


# ── Daily Player ────────────────────────────────────────────────────────────

@lru_cache(maxsize=2)
def _records_for(sig: tuple) -> dict:
    """Peak-sezon kayıtları: zengin sezon dosyaları (modifier + boy, 2013+) önce, tarihsel parquet sonra."""
    frames = []
    for s in sorted(season_data.scored_seasons(), reverse=True):
        p = season_data.season_file(s, "player_scores")
        if p.exists():
            f = pd.read_parquet(p)
            f["SEASON"] = s
            frames.append(f)
    hist_p = ROOT / "data" / "historical__labeled.parquet"
    if hist_p.exists():
        frames.append(pd.read_parquet(hist_p))
    if not frames:
        raise api_error(503, "arcade.player_data_unavailable", "Player data is not available right now.")
    hp = ROOT / "data" / "bref_player_heights.parquet"          # tarihsel boylar (src/fetch_bref_heights.py); yoksa eski davranış
    return dpl.build_records(frames, pd.read_parquet(hp) if hp.exists() else None)


def records() -> dict:
    return _records_for(_signature())


def _dp_key(mode: str, day: Optional[str], seed: Optional[str]) -> tuple[str, str]:
    if mode not in dpl.MODES:
        raise api_error(422, "arcade.invalid_mode", f"mode must be one of {', '.join(dpl.MODES)}", options=', '.join(dpl.MODES))
    today = day_key()
    if mode == "daily":
        if day and day != today:
            raise api_error(409, "arcade.new_daily_player", "A new daily player is available. Reload to play it.")
        return today, today
    if not seed or not valid_seed(seed):
        raise api_error(422, "arcade.practice_needs_seed", "practice mode needs a seed (6-24 lowercase letters or digits)")
    return f"practice-{seed}", today


def _sign(payload: dict) -> str:
    raw = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode()).decode().rstrip("=")
    return f"{raw}.{hmac.new(SECRET_KEY.encode(), raw.encode(), hashlib.sha256).hexdigest()}"


def _unsign(token: str) -> dict:
    try:
        raw, sig = token.rsplit(".", 1)
        good = hmac.new(SECRET_KEY.encode(), raw.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, good):
            raise ValueError
        return json.loads(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)))
    except Exception:
        raise api_error(422, "arcade.invalid_game_token", "Invalid game token. Start a new game.")


def _dp_token(key: str, guesses: list[str]) -> str:
    """İmzalı tahmin token'ı + tek kullanımlık nonce (sunucuda saklı); tüketilen/eskiyen token geçersizdir."""
    nonce = secrets.token_urlsafe(12)
    with get_conn() as conn:
        conn.execute("DELETE FROM dp_nonces WHERE created_at < datetime('now','-2 days')")
        conn.execute("INSERT INTO dp_nonces(nonce) VALUES(?)", (nonce,))
    return _sign({"k": key, "g": guesses, "n": nonce})


def _dp_consume(tok: dict) -> None:
    """Token'ın nonce'unu atomik olarak tüket; ikinci kullanım 409. Nonce'suz (deploy öncesi) token bir kez geçer,
    karşılığında nonce'lu token alır (devam eden oyunlar bozulmasın)."""
    nonce = tok.get("n")
    if nonce is None:
        return
    with get_conn() as conn:
        used = conn.execute("DELETE FROM dp_nonces WHERE nonce=?", (str(nonce),)).rowcount
    if used != 1:
        raise api_error(409, "arcade.game_state_stale", "That game state is out of date (a guess was already submitted). Reload to start a fresh game.")


@router.get("/daily/players")
def dp_players(q: str = Query("", max_length=60)):
    """Ad otomatik tamamlama: TÜM oyuncular (sadece cevap havuzu değil), aksansız."""
    return {"players": dpl.search(records(), q)}


@router.get("/daily/start")
def dp_start(mode: str = Query("daily"), seed: Optional[str] = Query(None), day: Optional[str] = Query(None)):
    key, today = _dp_key(mode, day, seed)
    return {"game": dpl.GAME, "mode": mode, "day": today, "max": dpl.MAX_GUESSES, "token": _dp_token(key, [])}


class DpGuess(BaseModel):
    mode: str = "daily"
    seed: Optional[str] = None
    day: Optional[str] = None
    name: str = Field(..., min_length=1, max_length=80)
    token: str = Field(..., max_length=4000)


@router.post("/daily/guess")
def dp_guess(body: DpGuess, user=Depends(get_optional_user)):
    """Tek tahmin: yalnızca geri bildirim döner. Cevap, doğru bilince ya da 8. yanlışta açılır. Tahmin geçmişi
    imzalı token'da taşınır (sunucu durum tutmaz); istemci geçmişi uyduramaz."""
    key, today = _dp_key(body.mode, body.day, body.seed)
    tok = _unsign(body.token)
    if tok.get("k") != key:
        raise api_error(409, "arcade.game_from_other_day", "This game is from a different day. Reload to start a new one.")
    prior: list[str] = tok.get("g", [])
    if len(prior) >= dpl.MAX_GUESSES:
        raise api_error(409, "arcade.game_over", "This game is over.")
    recs = records()
    name = dpl.resolve_name(recs, body.name)
    if name is None:
        raise api_error(422, "arcade.unknown_player", "Unknown player. Pick a name from the suggestions.")
    if name in prior:
        raise api_error(422, "arcade.already_guessed", "You already guessed that player.")
    _dp_consume(tok)                       # doğrulama geçti → token artık yanmış (tekrar gönderilemez)
    answer = dpl.pick_answer(recs, key)
    ev = dpl.evaluate(recs, answer, name)
    guesses = prior + [name]
    done = ev["correct"] or len(guesses) >= dpl.MAX_GUESSES
    out = {"game": dpl.GAME, "mode": body.mode, "day": today, "n": len(guesses), "max": dpl.MAX_GUESSES, **ev,
           "done": done, "token": _dp_token(key, guesses), "saved": False}
    if not done:
        return out
    # Biten oyunun tüm satırlarını (paylaşım + kayıt) yeniden hesapla: yalnızca sunucunun bildiği geçmişten.
    rows = [dpl.feedback(recs[g], recs[answer]) for g in guesses]
    solved = ev["correct"]
    pts = (dpl.MAX_GUESSES + 1 - len(guesses)) if solved else 0
    out.update({"solved": solved, "points": pts, "answer": dpl.reveal(recs[answer]), "rows": rows,
                "share": dpl.share_text(rows, solved, share_url("daily-player"))})
    if user is None:
        return out
    uid = int(user["sub"])
    detail = json.dumps({"solved": solved, "n": len(guesses), "points": pts, "answer": out["answer"], "rows": rows,
                         "guesses": [recs[g]["name"] for g in guesses], "share": out["share"]})
    with get_conn() as conn:
        if body.mode == "daily":
            cur = conn.execute("INSERT OR IGNORE INTO arcade_runs(user_id,game,day,mode,score,detail_json) VALUES(?,?,?,?,?,?)",
                               (uid, dpl.GAME, today, "daily", pts, detail))
            out["saved"] = cur.rowcount > 0
            if not out["saved"]:
                out["already_played"] = True
            out["rank_board"] = _rank(conn, dpl.GAME, "daily", today, pts)
        else:
            conn.execute("INSERT INTO arcade_runs(user_id,game,day,mode,score,detail_json) VALUES(?,?,?,?,?,?)",
                         (uid, dpl.GAME, today, "practice", pts, detail))
            out["saved"] = True
            out["rank_board"] = _rank(conn, dpl.GAME, "practice", None, pts)
    return out


# ── Deal or Dunk ────────────────────────────────────────────────────────────

@lru_cache(maxsize=2)
def _deal_pool_for(sig: tuple) -> pd.DataFrame:
    """Tarihsel + tarihsel dosyada olmayan skorlu sezonlar (HL ile aynı kaynak), değer eğrisiyle."""
    hist_p = ROOT / "data" / "historical__labeled.parquet"
    if not hist_p.exists():
        raise api_error(503, "arcade.player_data_unavailable", "Player data is not available right now.")
    hist = pd.read_parquet(hist_p)
    frames, have = [hist], set(hist["SEASON"].unique())
    for s in season_data.scored_seasons():
        if s in have:
            continue
        p = season_data.season_file(s, "player_scores")
        if p.exists():
            f = pd.read_parquet(p)
            f["SEASON"] = s
            frames.append(f)
    return dl.build_pool(frames)


def deal_pool() -> pd.DataFrame:
    return _deal_pool_for(_signature())


class DealStart(BaseModel):
    variant: str = Field("classic", pattern="^(classic|lineup)$")
    mode: str = "daily"
    seed: Optional[str] = None
    day: Optional[str] = None
    session: Optional[str] = None          # misafir devam: istemcinin sakladığı oturum kimliği


def _deal_key(mode: str, day: Optional[str], seed: Optional[str]) -> tuple[str, str]:
    if mode not in dl.MODES:
        raise api_error(422, "arcade.invalid_mode", f"mode must be one of {', '.join(dl.MODES)}", options=', '.join(dl.MODES))
    today = day_key()
    if mode == "daily":
        if day and day != today:
            raise api_error(409, "arcade.new_daily_game", "A new daily game is available. Reload to play it.")
        return today, today
    if not seed or not valid_seed(seed):
        raise api_error(422, "arcade.practice_needs_seed", "practice mode needs a seed (6-24 lowercase letters or digits)")
    return f"practice-{seed}", today


def _deal_load(conn, sid: str, uid: Optional[int]):
    row = conn.execute("SELECT * FROM deal_sessions WHERE id=?", (sid,)).fetchone()
    if row is None or (row["user_id"] is not None and row["user_id"] != uid):
        raise api_error(404, "arcade.game_not_found", "Game not found. Start a new one.")
    return row


def _deal_share(pool, state) -> str:
    par = dl.lineup_par(pool, state) if state["v"] == "lineup" else None
    return dl.share_text(state, dl.score(pool, state), share_url("deal"), par)


def _deal_out(pool, row, state, extra=None) -> dict:
    out = {"session": row["id"], "game": row["game"], "mode": row["mode"], "day": row["day"], **dl.view(pool, state)}
    if dl.is_done(state):
        out["share"] = _deal_share(pool, state)
    return {**out, **(extra or {})}


GUEST_COOKIE = "pa_gid"
GUEST_DAILY_IP_CAP = 3          # aynı ağdan (NAT/aile) günde en çok bu kadar FARKLI misafir günlük oturumu


def _guest_id(request: Request, response: Response) -> str:
    """Misafir cihaz kimliği: imzalı, httpOnly çerez. localStorage silinse de aynı cihaz günlük oyunu yeniden oynayamasın.
    Geçersiz/eksik çerezde yenisi verilir (çerezi de silen, aşağıdaki IP tavanına takılır)."""
    raw = request.cookies.get(GUEST_COOKIE, "")
    try:
        gid, sig = raw.rsplit(".", 1)
        if gid and hmac.compare_digest(sig, hmac.new(SECRET_KEY.encode(), f"gid:{gid}".encode(), hashlib.sha256).hexdigest()):
            return gid
    except Exception:
        pass
    gid = secrets.token_urlsafe(12)
    sig = hmac.new(SECRET_KEY.encode(), f"gid:{gid}".encode(), hashlib.sha256).hexdigest()
    response.set_cookie(GUEST_COOKIE, f"{gid}.{sig}", max_age=400 * 86400, httponly=True, samesite="lax",
                        secure=request.url.scheme == "https", path="/")
    return gid


def _ip_hash(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    ip = (fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "")) or "?"
    return hashlib.sha256(f"{SECRET_KEY}|ip|{ip}".encode()).hexdigest()[:16]


@router.post("/deal/start")
def deal_start(body: DealStart, request: Request, response: Response, user=Depends(get_optional_user)):
    """Yeni oyun ya da devam: günlük oyun tek oturum — girişlide kullanıcı+gün, misafirde cihaz çerezi+gün (+ IP tavanı);
    bitmişse sonucu döner (tekrar oynanmaz)."""
    key, today = _deal_key(body.mode, body.day, body.seed)
    pool = deal_pool()
    uid = int(user["sub"]) if user else None
    game = dl.game_name(body.variant)
    guest = _guest_id(request, response) if (uid is None and body.mode == "daily") else None
    iph = _ip_hash(request) if guest else None
    with get_conn() as conn:
        conn.execute("DELETE FROM deal_sessions WHERE updated_at < datetime('now','-3 days')")
        row = None
        if body.session:
            try:
                row = _deal_load(conn, body.session, uid)
                if row["key"] != key or row["game"] != game:
                    row = None
            except HTTPException:
                row = None
        if row is None and uid is not None and body.mode == "daily":
            row = conn.execute("SELECT * FROM deal_sessions WHERE user_id=? AND game=? AND key=?", (uid, game, key)).fetchone()
        if row is None and guest:        # localStorage silinmiş misafir: aynı cihaz çerezi aynı günün oturumuna döner
            row = conn.execute("SELECT * FROM deal_sessions WHERE guest_id=? AND game=? AND key=? AND mode='daily'", (guest, game, key)).fetchone()
        if row is None and body.variant == "lineup" and body.mode == "daily" and uid is not None:
            # Lineup, günün Classic oyunu bittikten sonra açılır (girişlide sunucu zorlar; misafirde yalnız arayüz).
            classic = conn.execute("SELECT done FROM deal_sessions WHERE user_id=? AND game=? AND key=?", (uid, dl.GAME, key)).fetchone()
            if not classic or not classic["done"]:
                raise api_error(409, "arcade.finish_classic_first", "Finish today's Classic game first to unlock Lineup mode.")
        if row is None:
            if guest:
                n = conn.execute("SELECT COUNT(*) FROM deal_sessions WHERE ip_hash=? AND game=? AND key=? AND mode='daily' AND guest_id IS NOT NULL",
                                 (iph, game, key)).fetchone()[0]
                if n >= GUEST_DAILY_IP_CAP:
                    raise api_error(429, "arcade.guest_rate_limited", "Too many daily games were started from this network today. Sign in to play your own.")
            sid = secrets.token_urlsafe(18)
            state = dl.new_state(body.variant, key)
            conn.execute("INSERT INTO deal_sessions(id,user_id,game,mode,day,key,state_json,guest_id,ip_hash) VALUES(?,?,?,?,?,?,?,?,?)",
                         (sid, uid, game, body.mode, today, key, json.dumps(state), guest, iph))
            row = conn.execute("SELECT * FROM deal_sessions WHERE id=?", (sid,)).fetchone()
        state = json.loads(row["state_json"])
    return _deal_out(pool, row, state, {"resumed": bool(state["phase"] != "pick"), "played": bool(row["done"]) and body.mode == "daily"})


class DealAct(BaseModel):
    session: str = Field(..., max_length=64)
    action: str = Field(..., pattern="^(pick|open|deal|dunk|swap|keep|next)$")
    box: Optional[int] = Field(None, ge=0, le=60)


@router.post("/deal/act")
def deal_act(body: DealAct, user=Depends(get_optional_user)):
    pool = deal_pool()
    uid = int(user["sub"]) if user else None
    with get_conn() as conn:
        row = _deal_load(conn, body.session, uid)
        state = json.loads(row["state_json"])
        if dl.is_done(state):
            raise api_error(409, "arcade.game_over", "This game is over.")
        try:
            state = dl.act(pool, state, body.action, body.box)
        except ValueError as e:
            raise api_error(422, "arcade.invalid_request", str(e))
        done = dl.is_done(state)
        conn.execute("UPDATE deal_sessions SET state_json=?, done=?, updated_at=datetime('now') WHERE id=?",
                     (json.dumps(state), int(done), row["id"]))
        extra: dict = {"saved": False}
        if done and uid is not None:
            pts = dl.score(pool, state)
            detail = json.dumps({"result": dl.view(pool, state)["result"], "share": _deal_share(pool, state)})
            g = row["game"]
            if row["mode"] == "daily":
                cur = conn.execute("INSERT OR IGNORE INTO arcade_runs(user_id,game,day,mode,score,detail_json) VALUES(?,?,?,?,?,?)",
                                   (uid, g, row["day"], "daily", pts, detail))
                extra["saved"] = cur.rowcount > 0
                extra["rank_board"] = _rank(conn, g, "daily", row["day"], pts)
            else:
                conn.execute("INSERT INTO arcade_runs(user_id,game,day,mode,score,detail_json) VALUES(?,?,?,?,?,?)",
                             (uid, g, row["day"], "practice", pts, detail))
                extra["saved"] = True
                extra["rank_board"] = _rank(conn, g, "practice", None, pts)
    return _deal_out(pool, row, state, extra)


@router.get("/deal/state")
def deal_state(session: str = Query(..., max_length=64), user=Depends(get_optional_user)):
    uid = int(user["sub"]) if user else None
    with get_conn() as conn:
        row = _deal_load(conn, session, uid)
    return _deal_out(deal_pool(), row, json.loads(row["state_json"]))


# ── Cap Space (günlük bütçe-beşli) ──────────────────────────────────────────
# Tahta + puan aralığı gün başına bir kez, AYRI SÜREÇTE hesaplanır (3–40 sn, GIL tutar), DB'ye yazılır. Hesap bitene kadar
# /capspace/today {ready:false} döner (istek bloklanmaz). Ev sahibi beşlisi, aralık ve stratejiler gönderimden ÖNCE sızmaz.
CS_BAND_EMOJI = {"bench": "⬜", "rotation": "🟩", "starter": "🟦", "star": "🟪", "superstar": "🟨"}
CS_STRATEGY_LABEL = {"stars": "Stack the stars", "one-star": "One star + depth", "balanced": "Balanced"}
CS_RETRY_AFTER = 90.0            # başarısız hesap bu kadar sn sonra yeniden denenir
_CS_LOCK = threading.Lock()
_CS_READY: dict = {}             # day -> (board, (lo, hi))
_CS_BUILDING: set = set()
_CS_FAILED: dict = {}            # day -> (zaman, mesaj)


def _cs_compute(season: str, day: str) -> tuple:
    """Ayrı süreçte hesapla (testler bunu sahteyle değiştirir). Süreç biter bitmez bellek serbest kalır."""
    import concurrent.futures as cf
    import multiprocessing as mp
    from src.arcade import capspace_job
    with cf.ProcessPoolExecutor(max_workers=1, mp_context=mp.get_context("spawn")) as ex:
        return ex.submit(capspace_job.compute, season, day).result()


def _cs_json(o):
    if hasattr(o, "item"):
        return o.item()
    raise TypeError(type(o).__name__)


def _cs_load(day: str):
    with get_conn() as conn:
        row = conn.execute("SELECT board_json, lo, hi FROM capspace_days WHERE day=?", (day,)).fetchone()
    return (json.loads(row["board_json"]), (float(row["lo"]), float(row["hi"]))) if row else None


def _cs_build(day: str) -> None:
    """Günün tahtasını hesapla + kaydet (tek-uçuş: aynı gün aynı anda tek hesap)."""
    with _CS_LOCK:
        if day in _CS_READY or day in _CS_BUILDING:
            return
        _CS_BUILDING.add(day)
    try:
        got = _cs_load(day)
        if got is None:
            season = season_data.current_season()
            board, (lo, hi) = _cs_compute(season, day)
            with get_conn() as conn:
                conn.execute("INSERT OR REPLACE INTO capspace_days(day,season,board_json,lo,hi) VALUES(?,?,?,?,?)",
                             (day, season, json.dumps(board, default=_cs_json), float(lo), float(hi)))
                conn.execute("DELETE FROM capspace_days WHERE day < date(?, '-30 days')", (day,))
            got = (json.loads(json.dumps(board, default=_cs_json)), (float(lo), float(hi)))
        with _CS_LOCK:
            _CS_READY[day] = got
            for d in sorted(_CS_READY)[:-3]:
                _CS_READY.pop(d, None)
            _CS_FAILED.pop(day, None)
    except Exception as e:                      # veri yok / tahta kurulamadı: bir süre sonra yeniden denenir
        with _CS_LOCK:
            _CS_FAILED[day] = (time.monotonic(), f"{type(e).__name__}: {e}")
    finally:
        with _CS_LOCK:
            _CS_BUILDING.discard(day)


def _cs_get(day: str, start: bool = True):
    """Hazırsa (tahta, aralık); değilse None ve (start ise) arka planda hesabı başlatır. Asla bloklamaz."""
    with _CS_LOCK:
        if day in _CS_READY:
            return _CS_READY[day]
        failed = _CS_FAILED.get(day)
        busy = day in _CS_BUILDING
    got = _cs_load(day)
    if got:
        with _CS_LOCK:
            _CS_READY[day] = got
        return got
    if start and not busy and not (failed and time.monotonic() - failed[0] < CS_RETRY_AFTER):
        threading.Thread(target=_cs_build, args=(day,), daemon=True, name=f"capspace-{day}").start()
    return None


def _cs_card(c: dict) -> dict:
    """Kart → istemci: PlayerCard şekli + oyun alanları (fiyat/bant/HÜC/SAV/CHEM). Takım gösterilmez (cards.py kuralı)."""
    return {"id": c["id"], "name": c["name"], "salary": int(c["salary"]), "band": cs.band_of(c), "pos": c["position"],
            "arch": c["primary_arch"], "off": c["off"], "dfn": c["dfn"], "chem": c["chem"], "rarity": c["rarity"],
            "card": {"PLAYER_NAME": c["name"], "POSITION": c["position"], "primary_arch": c["primary_arch"],
                     "SEASON": c["season"], "overall_pct": c["overall_pct"], "overall_score": c["overall_pct"]}}


def _cs_scale(m: float, rng: tuple) -> int:
    lo, hi = rng
    return int(round(max(0.0, min(100.0, 100.0 * (m - lo) / (hi - lo))))) if hi > lo else 50


def _cs_share(day: str, res: dict, bands: list) -> str:
    grid = "".join(CS_BAND_EMOJI.get(b, "⬜") for b in bands)
    return f"Cap Space · {res['score']}/100 · spent ${res['spent']} of ${res['budget']}\n{grid}\n{share_url('cap-space')}"


def _cs_result(board: dict, rng: tuple, ids: list, scored: dict) -> dict:
    by_id = {c["id"]: c for c in board["board"]}
    bands = [cs.band_of(by_id[i]) for i in ids]
    strat = sorted(({"key": k, "label": CS_STRATEGY_LABEL.get(k, k), "score": _cs_scale(v, rng)} for k, v in board["strategies"].items()),
                   key=lambda x: -x["score"])
    res = {"ids": ids, "score": scored["score"], "margin": scored["margin"], "spent": scored["spent"], "budget": scored["budget"],
           "strength": scored["strength"], "house": [_cs_card(c) for c in board["house"]], "strategies": strat,
           "picks": [_cs_card(by_id[i]) for i in ids]}
    res["share"] = _cs_share(board["day"], res, bands)
    return res


class CsSubmit(BaseModel):
    ids: list[str] = Field(..., min_length=1, max_length=8)


def _cs_identity(request: Request, response: Response, user):
    uid = int(user["sub"]) if user else None
    guest = None if uid is not None else _guest_id(request, response)
    return uid, guest


def _cs_existing(conn, day: str, uid, guest):
    if uid is not None:
        return conn.execute("SELECT * FROM capspace_entries WHERE user_id=? AND day=?", (uid, day)).fetchone()
    return conn.execute("SELECT * FROM capspace_entries WHERE guest_id=? AND day=?", (guest, day)).fetchone()


def _cs_rank(conn, day: str, score: int) -> dict:
    better = conn.execute("SELECT COUNT(*) FROM capspace_entries WHERE day=? AND score>?", (day, score)).fetchone()[0]
    total = conn.execute("SELECT COUNT(*) FROM capspace_entries WHERE day=?", (day,)).fetchone()[0]
    return {"place": int(better) + 1, "of": int(total)}


@router.get("/capspace/today")
def capspace_today(request: Request, response: Response, user=Depends(get_optional_user)):
    """Günün 25 kartlık tahtası + bütçe (ev sahibi ve puan aralığı YOK). Hesap sürüyorsa {ready:false}; oynadıysa kayıtlı sonuç."""
    day = day_key()
    got = _cs_get(day)
    if got is None:
        failed = _CS_FAILED.get(day)
        return {"ready": False, "day": day, "retry_after": 4, "error": bool(failed)}
    board, rng = got
    uid, guest = _cs_identity(request, response, user)
    out = {"ready": True, "day": day, "budget": board["budget"], "picks": cs.PICKS,
           "bands": [{"key": b[0], "cards": [_cs_card(c) for c in board["board"] if cs.band_of(c) == b[0]]} for b in cs.BANDS],
           "played": False, "result": None}
    with get_conn() as conn:
        row = _cs_existing(conn, day, uid, guest)
        if row:
            det = json.loads(row["detail_json"] or "{}")
            out.update({"played": True, "result": {**det, "rank": _cs_rank(conn, day, row["score"])}})
    _cs_get(_next_day(day))                                  # yarının tahtasını arka planda önceden ısıt (hata geri çekilmesi _cs_get'te)
    return out


def _next_day(day: str) -> str:
    from datetime import date, timedelta
    return (date.fromisoformat(day) + timedelta(days=1)).isoformat()


@router.post("/capspace/submit")
def capspace_submit(body: CsSubmit, request: Request, response: Response, user=Depends(get_optional_user)):
    """Günde TEK gönderim (girişlide kullanıcı, misafirde imzalı çerez + IP tavanı). Skoru sunucu hesaplar."""
    day = day_key()
    got = _cs_get(day)
    if got is None:
        raise api_error(503, "capspace.board_building", "Today's board is still being built. Try again in a few seconds.")
    board, rng = got
    uid, guest = _cs_identity(request, response, user)
    iph = _ip_hash(request) if guest else None
    with get_conn() as conn:
        row = _cs_existing(conn, day, uid, guest)
        if row:
            det = json.loads(row["detail_json"] or "{}")
            return {**det, "already_played": True, "rank": _cs_rank(conn, day, row["score"])}
        if guest:
            n = conn.execute("SELECT COUNT(*) FROM capspace_entries WHERE ip_hash=? AND day=? AND guest_id IS NOT NULL", (iph, day)).fetchone()[0]
            if n >= GUEST_DAILY_IP_CAP:
                raise api_error(429, "capspace.guest_rate_limited", "Too many guest games were played from this network today. Sign in to play your own.")
    try:
        cs.validate_pick(board, body.ids)
        scored = cs.score_pick(board, body.ids, rng)
    except cs.CapSpaceError as e:
        raise api_error(400, "capspace.invalid_request", str(e))
    res = _cs_result(board, rng, body.ids, scored)
    with get_conn() as conn:
        cur = conn.execute("INSERT OR IGNORE INTO capspace_entries(day,user_id,guest_id,ip_hash,ids_json,score,detail_json) VALUES(?,?,?,?,?,?,?)",
                           (day, uid, guest, iph, json.dumps(body.ids), res["score"], json.dumps(res)))
        if cur.rowcount and uid is not None:
            conn.execute("INSERT OR IGNORE INTO arcade_runs(user_id,game,day,mode,score,detail_json) VALUES(?,?,?,?,?,?)",
                         (uid, "cap-space", day, "daily", res["score"], json.dumps({"spent": res["spent"], "budget": res["budget"], "margin": res["margin"]})))
        if not cur.rowcount:                                   # eşzamanlı ikinci gönderim: kayıtlıyı döndür
            row = _cs_existing(conn, day, uid, guest)
            det = json.loads(row["detail_json"] or "{}")
            return {**det, "already_played": True, "rank": _cs_rank(conn, day, row["score"])}
        res["rank"] = _cs_rank(conn, day, res["score"])
    return {**res, "already_played": False}


@router.get("/capspace/leaderboard")
def capspace_leaderboard(day: Optional[str] = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$"), limit: int = Query(25, ge=1, le=100)):
    """Günün tablosu (girişli oyuncular). Misafir sonuçları sayıma girer ama listelenmez."""
    day = day or day_key()
    with get_conn() as conn:
        rows = conn.execute("""SELECT u.username, e.score, json_extract(e.detail_json,'$.spent') AS spent, json_extract(e.detail_json,'$.budget') AS budget
                               FROM capspace_entries e JOIN users u ON u.id = e.user_id WHERE e.day=?
                               ORDER BY e.score DESC, e.created_at ASC LIMIT ?""", (day, limit)).fetchall()
        total = conn.execute("SELECT COUNT(*) FROM capspace_entries WHERE day=?", (day,)).fetchone()[0]
    return {"day": day, "total": int(total),
            "entries": [{"rank": i + 1, "username": r["username"], "score": r["score"], "spent": r["spent"], "budget": r["budget"]} for i, r in enumerate(rows)]}


def warm() -> dict:
    """Soğuk önbellekte ilk oyuncu isteği ~4 sn sürüyordu: sunucu açılışında arka planda önhesapla (best-effort, sessiz).
    Sezon dosyası değişirse `_signature()` önbelleği zaten yeniler."""
    done: dict = {}
    for name, fn in (("daily-player", records), ("higher-lower", pool), ("deal", deal_pool)):
        try:
            t0 = time.perf_counter()
            fn()
            done[name] = round(time.perf_counter() - t0, 2)
        except Exception as e:                       # veri yoksa (test/yerel) sessizce geç
            done[name] = f"skipped: {type(e).__name__}"
    try:                                       # Cap Space: bugünün tahtası (DB'de yoksa ayrı süreçte hesaplanır; bloklar — bu iş zaten arka plan thread'i)
        t0 = time.perf_counter()
        _cs_build(day_key())
        done["cap-space"] = round(time.perf_counter() - t0, 2) if day_key() in _CS_READY else f"skipped: {_CS_FAILED.get(day_key(), ('', 'not ready'))[1]}"
    except Exception as e:
        done["cap-space"] = f"skipped: {type(e).__name__}"
    return done
