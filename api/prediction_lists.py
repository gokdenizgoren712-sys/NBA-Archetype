# -*- coding: utf-8 -*-
"""Predictions B+C — kullanıcının kendi listeleri (MVP top 10, All-Star 2×12, All-NBA 3×5).

Girişli kullanıcı kaydeder (user_predictions), paylaşılabilir link (/shared/{user_id}/{kind}), Primary Arch ile örtüşme skoru,
topluluk konsensüsü (tüm listeler üzerinden oy sayısı). Sezon = season_data.current_season(). Oyuncu havuzu = modelin uygun
oyuncuları (maç eşiği sabit değil; src/predictions.eligible).
"""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timezone

from fastapi import APIRouter, Body, Depends, HTTPException

from config import predictions as cfg
from src import predictions as pr

from . import predictions as AP
from . import season_data
from .auth import get_current_user
from .db import get_conn

router = APIRouter(prefix="/api/prediction-lists", tags=["Predictions"])

# Her tür için grup → slot sayısı. All-Star: ilk 5 starter, kalan 7 yedek.
GROUPS = {"mvp": {"top": 10}, "all-star": {"East": 12, "West": 12}, "all-nba": {"first": 5, "second": 5, "third": 5}}
STARTERS = 5
POOL_LIMIT = 300


def _pool(season: str) -> dict:
    """{ad: {"item": ..., "conf": ...}} — modelin uygun oyuncuları, skora göre sıralı."""
    scores = AP._frame(season, "player_scores")
    if scores is None or not len(scores):
        return {}
    d = pr.prepare(scores, AP._frame(season, "team_standings"))
    pool = pr.composite(pr.eligible(d, need_reach=False), cfg.WEIGHTS["all_star"])
    pool = pool.sort_values(["pred_score", "PLAYER_NAME"], ascending=[False, True]).head(POOL_LIMIT)
    return {r["PLAYER_NAME"]: pr._item(r) for _, r in pool.iterrows()}


def _validate(kind: str, payload, pool: dict) -> dict:
    spec = GROUPS.get(kind)
    if spec is None:
        raise HTTPException(404, f"Unknown list '{kind}'")
    if not isinstance(payload, dict) or set(payload) != set(spec):
        raise HTTPException(422, f"Payload must contain exactly these groups: {', '.join(spec)}")
    canon = {n.casefold(): n for n in pool}
    seen, out = set(), {}
    for g, size in spec.items():
        slots = payload[g]
        if not isinstance(slots, list) or len(slots) != size:
            raise HTTPException(422, f"'{g}' must have exactly {size} slots (use null for empty ones)")
        row = []
        for v in slots:
            if v is None:
                row.append(None)
                continue
            if not isinstance(v, str) or v.casefold() not in canon:
                raise HTTPException(422, f"Unknown or ineligible player: {str(v)[:40]}")
            name = canon[v.casefold()]
            if name in seen:
                raise HTTPException(422, f"{name} is in more than one slot")
            if kind == "all-star" and pool[name]["conf"] != g:
                raise HTTPException(422, f"{name} plays in the {pool[name]['conf']}ern Conference, not the {g}")
            seen.add(name)
            row.append(name)
        out[g] = row
    if not seen:
        raise HTTPException(422, "Pick at least one player")
    return out


def _model_groups(kind: str, season: str) -> dict | None:
    """Modelin aynı şekildeki listesi ({grup: [ad,...]}); veri yoksa None."""
    m = AP._compute(kind, season, AP.day_key(), AP._sig(season))
    if kind == "mvp":
        return {"top": [i["name"] for i in m.get("items", [])]} if m.get("items") else None
    if kind == "all-star":
        if "East" not in m:
            return None
        return {c: [i["name"] for i in m[c]["starters"] + m[c]["reserves"]] for c in ("East", "West")}
    if "first" not in m:
        return None
    return {k: [i["name"] for i in m[k]] for k in ("first", "second", "third")}


def overlap(kind: str, payload: dict, model: dict | None) -> dict | None:
    """Üyelik örtüşmesi (kaç oyuncu ortak) + tam isabet (aynı sıra / aynı kademe / aynı takım)."""
    if not model:
        return None
    mine = {n for g in payload.values() for n in g if n}
    ref = {n for g in model.values() for n in g}
    exact = 0
    for g, row in payload.items():
        ref_row = model.get(g, [])
        for i, n in enumerate(row):
            if not n:
                continue
            if kind == "mvp":
                exact += int(i < len(ref_row) and ref_row[i] == n)
            elif kind == "all-star":
                exact += int(n in ref_row and (ref_row.index(n) < STARTERS) == (i < STARTERS))
            else:
                exact += int(n in ref_row)
    common = len(mine & ref)
    return {"common": common, "total": len(ref), "exact": exact, "pct": round(100 * common / len(ref)) if ref else 0}


def _decorate(payload: dict, pool: dict) -> dict:
    """{grup: [ {name, team, pos, arch, card} | None ]} — istemci kartları doğrudan çizer."""
    return {g: [({k: pool[n][k] for k in ("name", "team", "pos", "arch", "conf", "card")} if n in pool else {"name": n}) if n else None
                for n in row] for g, row in payload.items()}


def _uid(user) -> int:
    return int(user["sub"])


@router.get("/pool")
def player_pool():
    season = season_data.current_season()
    pool = _pool(season)
    msg = None if pool else "Season data isn't available yet."
    return {"season": season, "message": msg, "groups": GROUPS, "players": [
        {k: v[k] for k in ("name", "team", "pos", "arch", "conf", "score", "card")} for v in pool.values()]}


def _row(uid: int, kind: str, season: str):
    with get_conn() as c:
        return c.execute("SELECT payload, updated_at FROM user_predictions WHERE user_id=? AND kind=? AND season=?", (uid, kind, season)).fetchone()


@router.get("/mine/{kind}")
def get_mine(kind: str, user=Depends(get_current_user)):
    if kind not in GROUPS:
        raise HTTPException(404, f"Unknown list '{kind}'")
    season = season_data.current_season()
    row = _row(_uid(user), kind, season)
    if not row:
        return {"season": season, "kind": kind, "payload": None, "user_id": _uid(user)}
    pl = json.loads(row["payload"])
    return {"season": season, "kind": kind, "payload": pl, "updated_at": row["updated_at"], "user_id": _uid(user),
            "overlap": overlap(kind, pl, _model_groups(kind, season))}


@router.put("/mine/{kind}")
def put_mine(kind: str, body: dict = Body(...), user=Depends(get_current_user)):
    season = season_data.current_season()
    pool = _pool(season)
    if not pool:
        raise HTTPException(409, "Season data isn't available yet")
    pl = _validate(kind, body.get("payload"), pool)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with get_conn() as c:
        c.execute("INSERT INTO user_predictions(user_id, kind, season, payload, updated_at) VALUES (?,?,?,?,?) "
                  "ON CONFLICT(user_id, kind, season) DO UPDATE SET payload=excluded.payload, updated_at=excluded.updated_at",
                  (_uid(user), kind, season, json.dumps(pl), now))
    return {"ok": True, "season": season, "kind": kind, "user_id": _uid(user), "overlap": overlap(kind, pl, _model_groups(kind, season))}


@router.delete("/mine/{kind}")
def delete_mine(kind: str, user=Depends(get_current_user)):
    if kind not in GROUPS:
        raise HTTPException(404, f"Unknown list '{kind}'")
    with get_conn() as c:
        c.execute("DELETE FROM user_predictions WHERE user_id=? AND kind=? AND season=?", (_uid(user), kind, season_data.current_season()))
    return {"ok": True}


@router.get("/shared/{user_id}/{kind}")
def shared(user_id: int, kind: str):
    if kind not in GROUPS:
        raise HTTPException(404, f"Unknown list '{kind}'")
    season = season_data.current_season()
    row = _row(user_id, kind, season)
    if not row:
        raise HTTPException(404, "No list shared here")
    with get_conn() as c:
        u = c.execute("SELECT username FROM users WHERE id=?", (user_id,)).fetchone()
    pl = json.loads(row["payload"])
    pool = _pool(season)
    return {"season": season, "kind": kind, "nick": (u["username"] if u else "Fan"), "updated_at": row["updated_at"],
            "groups": _decorate(pl, pool), "overlap": overlap(kind, pl, _model_groups(kind, season))}


@router.get("/consensus/{kind}")
def consensus(kind: str, limit: int = 20):
    if kind not in GROUPS:
        raise HTTPException(404, f"Unknown list '{kind}'")
    season = season_data.current_season()
    with get_conn() as c:
        rows = c.execute("SELECT payload FROM user_predictions WHERE kind=? AND season=?", (kind, season)).fetchall()
    votes: dict = defaultdict(lambda: {"votes": 0, "rank_sum": 0, "firsts": 0, "by_group": defaultdict(int)})
    for r in rows:
        for g, row in json.loads(r["payload"]).items():
            for i, n in enumerate(row):
                if not n:
                    continue
                v = votes[n]
                v["votes"] += 1
                v["rank_sum"] += i + 1
                v["firsts"] += int(i == 0)
                v["by_group"][g] += 1
    pool = _pool(season)
    items = []
    for n, v in votes.items():
        info = pool.get(n)
        items.append({"name": n, "votes": v["votes"], "avg_slot": round(v["rank_sum"] / v["votes"], 1), "firsts": v["firsts"],
                      "by_group": dict(v["by_group"]), "team": info["team"] if info else None, "pos": info["pos"] if info else None,
                      "conf": info["conf"] if info else None, "card": info["card"] if info else None})
    items.sort(key=lambda x: (-x["votes"], x["avg_slot"], x["name"]))
    return {"season": season, "kind": kind, "lists": len(rows), "items": items[: max(1, min(limit, 60))]}
