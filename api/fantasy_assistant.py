# -*- coding: utf-8 -*-
"""Fantasy Assistant — /api/fantasy-assistant/*  (mantık: src/fantasy_assistant/).

Akış: lig oluştur → takım ekran görüntüsü yükle (POST /screenshot, TASLAK döner) → kullanıcı onaylar/düzeltir
(PUT /leagues/{id}/team) → sohbet (POST /chat). Hesap deterministik (waiver sıralaması, trade adayları); model yalnız
seçer ve gerekçe yazar. Maliyet: src/fantasy_assistant/budget.py (aylık bütçe %95'te durur, günlük = bütçe/15,
kişi başı kota). Görseller SAKLANMAZ. ANTHROPIC_API_KEY yoksa /status dışındakiler 503 döner; site etkilenmez.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.fantasy_formats import get_format  # noqa: E402
from src.fantasy_assistant import budget, candidates, llm  # noqa: E402
from src.fantasy_assistant.matching import NameIndex, match_rate  # noqa: E402
from src.fantasy_assistant.pricing import HAIKU, SONNET, usage_tokens, usd_cost  # noqa: E402

from .auth import get_current_user, get_optional_user  # noqa: E402
from .db import get_conn  # noqa: E402

log = logging.getLogger("fantasy_assistant")
router = APIRouter(prefix="/api/fantasy-assistant", tags=["Fantasy Assistant"])

RETRY_BELOW = 0.70        # Haiku eşleşme oranı bunun altındaysa aynı görsel bir kez Sonnet'le denenir
MAX_TEAMS_PER_LEAGUE = 20
MAX_PLAYERS_PER_TEAM = 30
OTHER_TEAM_TOP = 8        # modele giden her rakipten en iyi N oyuncu
UNREADABLE_MSG = "Couldn't read this screenshot — try a sharper, full-screen capture of the roster page."
PLATFORMS = ("espn", "yahoo", "sleeper", "other")


def _require_configured() -> None:
    if not llm.configured():
        raise HTTPException(503, "assistant not configured")


def _uid(user: dict) -> int:
    return int(user["sub"] if "sub" in user else user["user_id"])


# ── Havuz / yardımcılar ─────────────────────────────────────────────────────

def _pool_df(scoring: str):
    from . import fantasy
    return fantasy._valued(get_format(candidates.format_key(scoring)), (), "total")


def _index(df) -> NameIndex:
    return NameIndex(zip(df["PLAYER_ID"], df["PLAYER_NAME"]))


def _own_league(conn, league_id: int, user) -> dict:
    row = conn.execute("SELECT * FROM fa_leagues WHERE id=? AND user_id=?", (league_id, _uid(user))).fetchone()
    if not row:
        raise HTTPException(404, "League not found")
    return dict(row)


def _teams(conn, league_id: int) -> list[dict]:
    teams = []
    for t in conn.execute("SELECT * FROM fa_teams WHERE league_id=? ORDER BY id", (league_id,)).fetchall():
        pl = conn.execute("SELECT raw_name, player_id FROM fa_roster WHERE team_id=? ORDER BY id", (t["id"],)).fetchall()
        teams.append({"id": t["id"], "name": t["name"], "is_mine": bool(t["is_mine"]),
                      "players": [{"raw_name": r["raw_name"], "player_id": r["player_id"]} for r in pl]})
    return teams


def _sniff(data: bytes) -> Optional[str]:
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    return None


def _gate(conn, uid: int, kind: str, quota: bool = True) -> None:
    d = budget.check(conn, uid, kind, quota=quota)
    if not d.ok:
        raise HTTPException(429, {"code": d.code, "message": d.message})


def _call_llm(fn, *a):
    try:
        return fn(*a)
    except llm.NotConfigured:
        raise HTTPException(503, "assistant not configured")
    except Exception as e:                      # noqa: BLE001 — SDK/ağ hatası; anahtar/ayrıntı sızdırma
        log.warning("llm call failed: %s", llm.describe_error(e))
        raise HTTPException(502, "The assistant is temporarily unavailable. Please try again shortly.")


def _bill(conn, uid: int, kind: str, model: str, resp, counts: bool = True) -> float:
    tok = usage_tokens(resp.usage)
    usd = usd_cost(model, tok)
    budget.record(conn, uid, kind, model, tok, usd, counts=counts)
    return usd


# ── Durum ───────────────────────────────────────────────────────────────────

@router.get("/status")
def status(user=Depends(get_optional_user)):
    with get_conn() as conn:
        out = {"configured": llm.configured(), "month_spend_pct": budget.month_spend_pct(conn), "user_quota_left": None,
               "models": {"screenshot": HAIKU, "chat": SONNET}}       # yalnız model id'leri; anahtar ASLA
        if user:
            out["user_quota_left"] = budget.user_quota_left(conn, _uid(user))
    return out


# ── Lig CRUD ────────────────────────────────────────────────────────────────

class LeagueBody(BaseModel):
    name: str = Field(..., min_length=1, max_length=60)
    platform: str = Field("other")
    scoring: str = Field("9-cat", max_length=30)


@router.post("/leagues")
def create_league(body: LeagueBody, user=Depends(get_current_user)):
    _require_configured()
    plat = body.platform.lower() if body.platform.lower() in PLATFORMS else "other"
    with get_conn() as conn:
        n = conn.execute("SELECT COUNT(*) FROM fa_leagues WHERE user_id=?", (_uid(user),)).fetchone()[0]
        if n >= 10:
            raise HTTPException(409, "You can keep up to 10 leagues")
        cur = conn.execute("INSERT INTO fa_leagues (user_id,name,platform,scoring) VALUES (?,?,?,?)",
                           (_uid(user), body.name.strip(), plat, body.scoring.strip()))
        conn.commit()
        return {"id": cur.lastrowid, "name": body.name.strip(), "platform": plat, "scoring": body.scoring.strip()}


@router.get("/leagues")
def list_leagues(user=Depends(get_current_user)):
    _require_configured()
    with get_conn() as conn:
        rows = conn.execute("SELECT id,name,platform,scoring FROM fa_leagues WHERE user_id=? ORDER BY id DESC", (_uid(user),)).fetchall()
        return {"leagues": [dict(r) for r in rows]}


@router.get("/leagues/{league_id}")
def get_league(league_id: int, user=Depends(get_current_user)):
    _require_configured()
    with get_conn() as conn:
        lg = _own_league(conn, league_id, user)
        return {"league": {k: lg[k] for k in ("id", "name", "platform", "scoring")}, "teams": _teams(conn, league_id)}


@router.delete("/leagues/{league_id}")
def delete_league(league_id: int, user=Depends(get_current_user)):
    _require_configured()
    with get_conn() as conn:
        _own_league(conn, league_id, user)
        conn.execute("DELETE FROM fa_leagues WHERE id=?", (league_id,))
        conn.commit()
    return {"ok": True}


# ── Ekran görüntüsü → TASLAK ────────────────────────────────────────────────

def _draft(index: NameIndex, extracted: dict) -> dict:
    players = []
    for raw in extracted["players"][:MAX_PLAYERS_PER_TEAM]:
        pid, nm, conf = index.match(raw)
        players.append({"raw_name": raw, "player_id": pid, "matched_name": nm, "confidence": conf})
    return {"team_name": extracted["team_name"], "players": players, "match_rate": round(match_rate(p["player_id"] for p in players), 3)}


@router.post("/screenshot")
def screenshot(league_id: int = Form(...), file: UploadFile = File(...), user=Depends(get_current_user)):
    _require_configured()
    data = file.file.read(llm.MAX_IMAGE_BYTES + 1)
    if len(data) > llm.MAX_IMAGE_BYTES:
        raise HTTPException(413, "Image is too large (max 5 MB)")
    media = _sniff(data)
    if not media:
        raise HTTPException(422, "Upload a PNG, JPEG, WebP or GIF screenshot")
    return _screenshot_sync(league_id, data, media, user)


def _screenshot_sync(league_id: int, data: bytes, media: str, user) -> dict:
    uid = _uid(user)
    with get_conn() as conn:
        lg = _own_league(conn, league_id, user)
        _gate(conn, uid, "screenshot")
        index = _index(_pool_df(lg["scoring"]))
        client = _call_llm(llm.get_client)
        extracted, resp = _call_llm(llm.extract_screenshot, client, HAIKU, data, media)
        _bill(conn, uid, "screenshot", HAIKU, resp)
        draft, model = _draft(index, extracted), HAIKU
        retried = False
        if not draft["players"] or draft["match_rate"] < RETRY_BELOW:
            _gate(conn, uid, "screenshot", quota=False)          # tekrar deneme de bütçeye tabi
            extracted2, resp2 = _call_llm(llm.extract_screenshot, client, SONNET, data, media)
            _bill(conn, uid, "screenshot", SONNET, resp2, counts=False)
            d2 = _draft(index, extracted2)
            retried = True
            if (d2["match_rate"], len(d2["players"])) >= (draft["match_rate"], len(draft["players"])):
                draft, model = d2, SONNET
        del data                                              # görsel saklanmaz
        if not draft["players"]:                              # iki model de okuyamadı → boş taslak yerine net hata, kota yanmaz
            budget.uncount_last(conn, uid, "screenshot")
            raise HTTPException(422, {"code": "unreadable", "message": UNREADABLE_MSG})
        return {**draft, "model": model, "retried": retried, "is_draft": True,
                "user_quota_left": budget.user_quota_left(conn, uid)}


# ── Onaylı kadro (PUT) ──────────────────────────────────────────────────────

class PlayerIn(BaseModel):
    raw_name: str = Field(..., min_length=1, max_length=80)
    player_id: Optional[int] = None


class TeamBody(BaseModel):
    team_id: Optional[int] = None
    name: str = Field(..., min_length=1, max_length=60)
    is_mine: bool = False
    players: list[PlayerIn] = Field(..., max_length=MAX_PLAYERS_PER_TEAM)


@router.put("/leagues/{league_id}/team")
def save_team(league_id: int, body: TeamBody, user=Depends(get_current_user)):
    """Onaylanmış/düzeltilmiş kadro. team_id (ya da aynı adlı takım) varsa kadrosu değiştirilir, yoksa eklenir.
    player_id verilmemişse sunucu isimden yeniden eşler; havuzda olmayan id reddedilir."""
    _require_configured()
    with get_conn() as conn:
        lg = _own_league(conn, league_id, user)
        df = _pool_df(lg["scoring"])
        valid, index = set(int(i) for i in df["PLAYER_ID"]), _index(df)
        rows, seen = [], set()
        for p in body.players:
            pid = p.player_id
            if pid is not None and pid not in valid:
                raise HTTPException(422, f"Unknown player_id {pid}")
            if pid is None:
                pid = index.match(p.raw_name)[0]
            if pid is not None and pid in seen:
                continue
            if pid is not None:
                seen.add(pid)
            rows.append((p.raw_name.strip(), pid))
        team = None
        if body.team_id is not None:
            team = conn.execute("SELECT id FROM fa_teams WHERE id=? AND league_id=?", (body.team_id, league_id)).fetchone()
            if not team:
                raise HTTPException(404, "Team not found")
        else:
            team = conn.execute("SELECT id FROM fa_teams WHERE league_id=? AND lower(name)=lower(?)", (league_id, body.name.strip())).fetchone()
        if team is None:
            n = conn.execute("SELECT COUNT(*) FROM fa_teams WHERE league_id=?", (league_id,)).fetchone()[0]
            if n >= MAX_TEAMS_PER_LEAGUE:
                raise HTTPException(409, f"A league can have up to {MAX_TEAMS_PER_LEAGUE} teams")
            tid = conn.execute("INSERT INTO fa_teams (league_id,name,is_mine) VALUES (?,?,0)", (league_id, body.name.strip())).lastrowid
        else:
            tid = team["id"]
            conn.execute("UPDATE fa_teams SET name=? WHERE id=?", (body.name.strip(), tid))
            conn.execute("DELETE FROM fa_roster WHERE team_id=?", (tid,))
        if body.is_mine:
            conn.execute("UPDATE fa_teams SET is_mine=0 WHERE league_id=?", (league_id,))
        conn.execute("UPDATE fa_teams SET is_mine=? WHERE id=?", (1 if body.is_mine else 0, tid))
        conn.executemany("INSERT INTO fa_roster (team_id,raw_name,player_id) VALUES (?,?,?)", [(tid, r, p) for r, p in rows])
        conn.commit()
        return {"team_id": tid, "teams": _teams(conn, league_id)}


@router.delete("/leagues/{league_id}/teams/{team_id}")
def delete_team(league_id: int, team_id: int, user=Depends(get_current_user)):
    _require_configured()
    with get_conn() as conn:
        _own_league(conn, league_id, user)
        conn.execute("DELETE FROM fa_teams WHERE id=? AND league_id=?", (team_id, league_id))
        conn.commit()
        return {"teams": _teams(conn, league_id)}


# ── Sohbet ──────────────────────────────────────────────────────────────────

class ChatMsg(BaseModel):
    role: str = Field(..., pattern="^(user|assistant)$")
    content: str = Field(..., max_length=4000)


class ChatBody(BaseModel):
    league_id: int
    message: str = Field(..., min_length=1, max_length=1000)
    history: list[ChatMsg] = Field(default_factory=list, max_length=20)


def build_context(df, lg: dict, teams: list[dict], ideas_fn=None) -> dict:
    """Deterministik bağlam: kadrolar + hazır trade/waiver adayları. Modele giden TEK veri bu."""
    import pandas as pd  # noqa: F401
    d = candidates._index(df)
    rosters = {t["id"]: [p["player_id"] for p in t["players"] if p["player_id"] in d.index] for t in teams}
    names = {t["id"]: t["name"] for t in teams}
    mine = next((t for t in teams if t["is_mine"]), None)
    if mine is None:
        raise HTTPException(409, "Mark one of your teams as yours first")
    ideas = None
    if ideas_fn and len(teams) >= 2:
        try:
            ideas = ideas_fn(rosters, mine["id"])
        except Exception as e:                  # noqa: BLE001 — sezon içi veri yok → VALUE yedeği
            log.info("trade_ideas unavailable: %s", type(e).__name__)

    def brief(pid):
        return candidates._brief(d.loc[pid])

    others = [{"team": t["name"], "players": [brief(p) for p in sorted(rosters[t["id"]], key=lambda p: -float(d.at[p, "VALUE"]))[:OTHER_TEAM_TOP]]}
              for t in teams if not t["is_mine"]]
    return {
        "league": {"name": lg["name"], "scoring": lg["scoring"], "platform": lg["platform"], "teams": len(teams)},
        "my_team": {"name": mine["name"], "players": [brief(p) for p in sorted(rosters[mine["id"]], key=lambda p: -float(d.at[p, "VALUE"]))],
                    "unmatched": [p["raw_name"] for p in mine["players"] if p["player_id"] not in d.index]},
        "other_teams": others,
        "trade_candidates": candidates.trade_candidates(df, rosters, mine["id"], names, ideas),
        "waiver_candidates": candidates.waiver_ranking(df, rosters, rosters[mine["id"]]),
    }


def _ideas_fn(df, scoring: str):
    def run(rosters: dict, mine_id):
        from . import fantasy_adp
        from src.fantasy.trade_ideas import trade_ideas
        fmt = get_format(candidates.format_key(scoring))
        rows = fantasy_adp._computed(fmt, "total", None)["rows"]
        keys = list(rosters)
        slots = {i + 1: rosters[k] for i, k in enumerate(keys)}
        out = trade_ideas(rows, slots, keys.index(mine_id) + 1, n_pool=sum(len(r) for r in rosters.values()), teams=len(keys))
        for i in out["ideas"]:
            i["partner"] = keys[i["partner"] - 1]
        return out
    return run


@router.post("/chat")
def chat(body: ChatBody, user=Depends(get_current_user)):
    _require_configured()
    uid = _uid(user)
    with get_conn() as conn:
        lg = _own_league(conn, body.league_id, user)
        _gate(conn, uid, "chat")
        df = _pool_df(lg["scoring"])
        ctx = build_context(df, lg, _teams(conn, body.league_id), _ideas_fn(df, lg["scoring"]))
        client = _call_llm(llm.get_client)
        answer, resp = _call_llm(llm.chat_answer, client, ctx, body.message.strip(), [m.model_dump() for m in body.history])
        _bill(conn, uid, "chat", SONNET, resp)
        return {"answer": answer or "I couldn't put together an answer — please try rephrasing.",
                "user_quota_left": budget.user_quota_left(conn, uid), "month_spend_pct": budget.month_spend_pct(conn)}
