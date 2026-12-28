# -*- coding: utf-8 -*-
"""Fantasy Assistant — /api/fantasy-assistant/*  (mantık: src/fantasy_assistant/).

Akış: lig oluştur → takım ekran görüntüsü yükle (POST /screenshot, TASLAK döner) → kullanıcı onaylar/düzeltir
(PUT /leagues/{id}/team) → sohbet (POST /chat). Hesap deterministik (waiver sıralaması, trade adayları); model yalnız
seçer ve gerekçe yazar. Maliyet: src/fantasy_assistant/budget.py (aylık bütçe %95'te durur, günlük = bütçe/15,
kişi başı kota). Görseller SAKLANMAZ. ANTHROPIC_API_KEY yoksa /status dışındakiler 503 döner; site etkilenmez.
"""

from __future__ import annotations

import logging
import secrets
import sys
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from .errors import api_error
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.fantasy_formats import get_format  # noqa: E402
from src.fantasy_assistant import budget, candidates, llm, trades  # noqa: E402
from src.fantasy_assistant.matching import NameIndex, match_rate  # noqa: E402
from src.fantasy_assistant.pricing import HAIKU, SONNET, usage_tokens, usd_cost  # noqa: E402

from .auth import get_current_user, get_optional_user  # noqa: E402
from .db import get_conn  # noqa: E402

log = logging.getLogger("fantasy_assistant")
router = APIRouter(prefix="/api/fantasy-assistant", tags=["Fantasy Assistant"])

RETRY_BELOW = 0.70        # Haiku eşleşme oranı bunun altındaysa aynı görsel bir kez Sonnet'le denenir
MAX_TEAMS_PER_LEAGUE = 20
MAX_PLAYERS_PER_TEAM = 30
MAX_MEMBERS_PER_LEAGUE = 20
MAX_OWNED_LEAGUES = 10
OTHER_TEAM_TOP = 8        # modele giden her rakipten en iyi N oyuncu
UNREADABLE_MSG = "Couldn't read this screenshot — try a sharper, full-screen capture of the roster page."
PLATFORMS = ("espn", "yahoo", "sleeper", "other")


def _require_configured() -> None:
    if not llm.configured():
        raise api_error(503, "assistant.not_configured", "assistant not configured")


def _uid(user: dict) -> int:
    return int(user["sub"] if "sub" in user else user["user_id"])


# ── Havuz / yardımcılar ─────────────────────────────────────────────────────

def _pool_df(scoring: str):
    from . import fantasy
    return fantasy._valued(get_format(candidates.format_key(scoring)), (), "total")


def _index(df) -> NameIndex:
    return NameIndex(zip(df["PLAYER_ID"], df["PLAYER_NAME"]))


def _league(conn, league_id: int, user) -> dict:
    """Üyelik zorunlu: üye olmayan (ya da olmayan lig) → 404, varlık sızdırılmaz. Dönen dict: lig + role + my_team_id."""
    row = conn.execute(
        "SELECT l.*, m.role AS role, m.my_team_id AS my_team_id FROM fa_leagues l "
        "JOIN fa_league_members m ON m.league_id = l.id AND m.user_id = ? WHERE l.id = ?",
        (_uid(user), league_id)).fetchone()
    if not row:
        raise api_error(404, "assistant.league_not_found", "League not found")
    return dict(row)


def _owner_league(conn, league_id: int, user) -> dict:
    lg = _league(conn, league_id, user)
    if lg["role"] != "owner":
        raise api_error(403, "assistant.owner_only", "Only the league owner can do this")
    return lg


def _iso(ts):
    """SQLite 'YYYY-MM-DD HH:MM:SS' (UTC) → ISO-8601 Z (istemci 'x days ago' hesaplar)."""
    return ts.replace(" ", "T") + "Z" if ts else None


def _new_code() -> str:
    return secrets.token_urlsafe(9)          # 12 karakter, ~72 bit


def _teams(conn, league_id: int, my_team_id: Optional[int] = None) -> list[dict]:
    claims = {}
    for r in conn.execute("SELECT m.my_team_id AS tid, u.username AS username FROM fa_league_members m "
                          "JOIN users u ON u.id = m.user_id WHERE m.league_id=? AND m.my_team_id IS NOT NULL", (league_id,)):
        claims[r["tid"]] = r["username"]
    teams = []
    for t in conn.execute("SELECT t.*, u.username AS updater FROM fa_teams t LEFT JOIN users u ON u.id = t.updated_by "
                          "WHERE t.league_id=? ORDER BY t.id", (league_id,)).fetchall():
        pl = conn.execute("SELECT raw_name, player_id FROM fa_roster WHERE team_id=? ORDER BY id", (t["id"],)).fetchall()
        teams.append({"id": t["id"], "name": t["name"], "is_mine": t["id"] == my_team_id,
                      "claimed_by": claims.get(t["id"]), "updated_by": t["updater"], "updated_at": _iso(t["updated_at"]),
                      "players": [{"raw_name": r["raw_name"], "player_id": r["player_id"]} for r in pl]})
    return teams


def _members(conn, league_id: int) -> list[dict]:
    rows = conn.execute("SELECT m.user_id, m.role, m.my_team_id, m.joined_at, u.username FROM fa_league_members m "
                        "JOIN users u ON u.id = m.user_id WHERE m.league_id=? ORDER BY m.role='owner' DESC, m.joined_at", (league_id,)).fetchall()
    return [{"username": r["username"], "role": r["role"], "my_team_id": r["my_team_id"], "joined_at": _iso(r["joined_at"])} for r in rows]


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
        raise api_error(503, "assistant.not_configured", "assistant not configured")
    except HTTPException:                       # bütçe kapısı vb. kendi durum koduyla geçsin
        raise
    except Exception as e:                      # noqa: BLE001 — SDK/ağ hatası; anahtar/ayrıntı sızdırma
        log.warning("llm call failed: %s", llm.describe_error(e))
        raise api_error(424, "assistant.unavailable", "The assistant is temporarily unavailable. Please try again shortly.")  # 502 DEĞİL: ağ geçidi 502 gövdesini değiştirir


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


def _yahoo_out(lg: dict) -> dict | None:
    if not lg.get("yahoo_league_key"):
        return None
    return {"league_key": lg["yahoo_league_key"], "synced_at": lg.get("yahoo_synced_at"), "connected": lg.get("yahoo_user_id") is not None}


def _league_out(lg: dict) -> dict:
    return {"id": lg["id"], "name": lg["name"], "platform": lg["platform"], "scoring": lg["scoring"],
            "role": lg["role"], "my_team_id": lg["my_team_id"], "yahoo": _yahoo_out(lg)}


@router.post("/leagues")
def create_league(body: LeagueBody, user=Depends(get_current_user)):
    _require_configured()
    plat = body.platform.lower() if body.platform.lower() in PLATFORMS else "other"
    with get_conn() as conn:
        n = conn.execute("SELECT COUNT(*) FROM fa_league_members WHERE user_id=? AND role='owner'", (_uid(user),)).fetchone()[0]
        if n >= MAX_OWNED_LEAGUES:
            raise api_error(409, "assistant.league_limit", f"You can own up to {MAX_OWNED_LEAGUES} leagues", max_owned_leagues=MAX_OWNED_LEAGUES)
        cur = conn.execute("INSERT INTO fa_leagues (user_id,name,platform,scoring,invite_code) VALUES (?,?,?,?,?)",
                           (_uid(user), body.name.strip(), plat, body.scoring.strip(), _new_code()))
        conn.execute("INSERT INTO fa_league_members (league_id,user_id,role) VALUES (?,?,'owner')", (cur.lastrowid, _uid(user)))
        conn.commit()
        return _league_out(_league(conn, cur.lastrowid, user))


@router.get("/leagues")
def list_leagues(user=Depends(get_current_user)):
    _require_configured()
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT l.id,l.name,l.platform,l.scoring,m.role,m.my_team_id,l.yahoo_league_key,l.yahoo_synced_at,l.yahoo_user_id FROM fa_leagues l "
            "JOIN fa_league_members m ON m.league_id=l.id WHERE m.user_id=? ORDER BY l.id DESC", (_uid(user),)).fetchall()
        return {"leagues": [_league_out(dict(r)) for r in rows]}


class JoinBody(BaseModel):
    code: str = Field(..., min_length=1, max_length=64)


@router.post("/leagues/join")
def join_league(body: JoinBody, user=Depends(get_current_user)):
    """Davet koduyla katıl. Kod geçersiz/iptal → 404. Zaten üyeyse idempotent (aynı lig döner)."""
    _require_configured()
    code = body.code.strip()
    with get_conn() as conn:
        row = conn.execute("SELECT id FROM fa_leagues WHERE invite_code=?", (code,)).fetchone() if code else None
        if not row:
            raise api_error(404, "assistant.invite_invalid", "This invite link isn't valid anymore. Ask the league owner for a new one.")
        lid = row["id"]
        if not conn.execute("SELECT 1 FROM fa_league_members WHERE league_id=? AND user_id=?", (lid, _uid(user))).fetchone():
            if conn.execute("SELECT COUNT(*) FROM fa_league_members WHERE league_id=?", (lid,)).fetchone()[0] >= MAX_MEMBERS_PER_LEAGUE:
                raise api_error(409, "assistant.league_full", f"This league is full ({MAX_MEMBERS_PER_LEAGUE} members)", max_members_per_league=MAX_MEMBERS_PER_LEAGUE)
            conn.execute("INSERT INTO fa_league_members (league_id,user_id,role) VALUES (?,?,'member')", (lid, _uid(user)))
            conn.commit()
        return _league_out(_league(conn, lid, user))


@router.get("/leagues/{league_id}")
def get_league(league_id: int, user=Depends(get_current_user)):
    _require_configured()
    with get_conn() as conn:
        lg = _league(conn, league_id, user)
        out = {"league": _league_out(lg), "teams": _teams(conn, league_id, lg["my_team_id"]), "members": _members(conn, league_id)}
        if lg["role"] == "owner":
            out["league"]["invite_code"] = lg["invite_code"]            # yalnız sahip görür
        return out


@router.post("/leagues/{league_id}/invite")
def rotate_invite(league_id: int, user=Depends(get_current_user)):
    """Sahip: yeni davet kodu üretir (eskisi anında geçersiz)."""
    _require_configured()
    with get_conn() as conn:
        _owner_league(conn, league_id, user)
        code = _new_code()
        conn.execute("UPDATE fa_leagues SET invite_code=? WHERE id=?", (code, league_id))
        conn.commit()
        return {"invite_code": code}


@router.delete("/leagues/{league_id}/invite")
def revoke_invite(league_id: int, user=Depends(get_current_user)):
    _require_configured()
    with get_conn() as conn:
        _owner_league(conn, league_id, user)
        conn.execute("UPDATE fa_leagues SET invite_code=NULL WHERE id=?", (league_id,))
        conn.commit()
        return {"invite_code": None}


class MyTeamBody(BaseModel):
    team_id: Optional[int] = None


def _claim(conn, league_id: int, uid: int, team_id: Optional[int]) -> None:
    """Üyenin takımını ayarla (None = bırak). Takım başka üyedeyse 409; bu lige ait olmalı."""
    if team_id is not None:
        if not conn.execute("SELECT 1 FROM fa_teams WHERE id=? AND league_id=?", (team_id, league_id)).fetchone():
            raise api_error(404, "assistant.team_not_found", "Team not found")
        other = conn.execute("SELECT u.username FROM fa_league_members m JOIN users u ON u.id=m.user_id "
                             "WHERE m.league_id=? AND m.my_team_id=? AND m.user_id<>?", (league_id, team_id, uid)).fetchone()
        if other:
            raise api_error(409, "assistant.team_taken", f"This team already belongs to {other['username']}", username=other['username'])
    conn.execute("UPDATE fa_league_members SET my_team_id=? WHERE league_id=? AND user_id=?", (team_id, league_id, uid))


@router.put("/leagues/{league_id}/my-team")
def set_my_team(league_id: int, body: MyTeamBody, user=Depends(get_current_user)):
    _require_configured()
    with get_conn() as conn:
        _league(conn, league_id, user)
        _claim(conn, league_id, _uid(user), body.team_id)
        conn.commit()
        return {"my_team_id": body.team_id, "teams": _teams(conn, league_id, body.team_id)}


@router.delete("/leagues/{league_id}")
def delete_league(league_id: int, user=Depends(get_current_user)):
    _require_configured()
    with get_conn() as conn:
        _owner_league(conn, league_id, user)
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
        raise api_error(413, "assistant.image_too_large", "Image is too large (max 5 MB)")
    media = _sniff(data)
    if not media:
        raise api_error(422, "assistant.unsupported_image", "Upload a PNG, JPEG, WebP or GIF screenshot")
    return _screenshot_sync(league_id, data, media, user)


def _screenshot_sync(league_id: int, data: bytes, media: str, user) -> dict:
    uid = _uid(user)
    with get_conn() as conn:
        lg = _league(conn, league_id, user)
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
    uid = _uid(user)
    with get_conn() as conn:
        lg = _league(conn, league_id, user)
        df = _pool_df(lg["scoring"])
        valid, index = set(int(i) for i in df["PLAYER_ID"]), _index(df)
        rows, seen = [], set()
        for p in body.players:
            pid = p.player_id
            if pid is not None and pid not in valid:
                raise api_error(422, "assistant.unknown_player", f"Unknown player_id {pid}", pid=pid)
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
                raise api_error(404, "assistant.team_not_found", "Team not found")
        else:
            team = conn.execute("SELECT id FROM fa_teams WHERE league_id=? AND lower(name)=lower(?)", (league_id, body.name.strip())).fetchone()
        if team is None:
            n = conn.execute("SELECT COUNT(*) FROM fa_teams WHERE league_id=?", (league_id,)).fetchone()[0]
            if n >= MAX_TEAMS_PER_LEAGUE:
                raise api_error(409, "assistant.team_limit", f"A league can have up to {MAX_TEAMS_PER_LEAGUE} teams", max_teams_per_league=MAX_TEAMS_PER_LEAGUE)
            tid = conn.execute("INSERT INTO fa_teams (league_id,name,updated_by,updated_at) VALUES (?,?,?,datetime('now'))",
                               (league_id, body.name.strip(), uid)).lastrowid
        else:
            tid = team["id"]
            conn.execute("UPDATE fa_teams SET name=?, updated_by=?, updated_at=datetime('now') WHERE id=?", (body.name.strip(), uid, tid))
            conn.execute("DELETE FROM fa_roster WHERE team_id=?", (tid,))
        mine = lg["my_team_id"]
        if body.is_mine:
            _claim(conn, league_id, uid, tid)                  # başkasına aitse 409 (hiçbir şey kaydedilmez)
            mine = tid
        elif mine == tid:
            _claim(conn, league_id, uid, None)
            mine = None
        conn.executemany("INSERT INTO fa_roster (team_id,raw_name,player_id) VALUES (?,?,?)", [(tid, r, p) for r, p in rows])
        conn.commit()
        return {"team_id": tid, "my_team_id": mine, "teams": _teams(conn, league_id, mine)}


@router.delete("/leagues/{league_id}/teams/{team_id}")
def delete_team(league_id: int, team_id: int, user=Depends(get_current_user)):
    _require_configured()
    with get_conn() as conn:
        lg = _owner_league(conn, league_id, user)
        conn.execute("UPDATE fa_league_members SET my_team_id=NULL WHERE league_id=? AND my_team_id=?", (league_id, team_id))
        conn.execute("DELETE FROM fa_teams WHERE id=? AND league_id=?", (team_id, league_id))
        conn.commit()
        mine = conn.execute("SELECT my_team_id FROM fa_league_members WHERE league_id=? AND user_id=?", (league_id, _uid(user))).fetchone()[0]
        return {"teams": _teams(conn, league_id, mine)}


# ── Sohbet ──────────────────────────────────────────────────────────────────

class ChatMsg(BaseModel):
    role: str = Field(..., pattern="^(user|assistant)$")
    content: str = Field(..., max_length=4000)


class ChatBody(BaseModel):
    league_id: int
    message: str = Field(..., min_length=1, max_length=1000)
    history: list[ChatMsg] = Field(default_factory=list, max_length=20)
    lang: str = Field("en", max_length=8)             # "en" | "tr"; bilinmeyen → en


def _cats(scoring: str):
    """Kategori formatında kategori listesi (ihtiyaç ayarı için); puan formatında None."""
    fmt = get_format(candidates.format_key(scoring))
    return list(fmt["categories"]) if fmt.get("kind") == "categories" else None


def make_desk(df, lg: dict, teams: list[dict]) -> "trades.TradeDesk":
    """Sohbet araçları için iki taraflı takas masası (kullanıcının takımı = üyenin my_team_id'si)."""
    d = candidates._index(df)
    mine = next((t for t in teams if t["is_mine"]), None)
    if mine is None:
        raise api_error(409, "assistant.pick_your_team", "Pick which team is yours first (\"This is my team\")")
    return trades.TradeDesk(df, {t["id"]: [p["player_id"] for p in t["players"] if p["player_id"] in d.index] for t in teams},
                            {t["id"]: t["name"] for t in teams}, mine["id"], _cats(lg["scoring"]))


def _owned_for(conn, lg: dict, df, teams: list[dict]) -> dict | None:
    """Yahoo bağlı ligde waiver adayları için GERÇEK sahiplik (percent_owned + 7 günlük değişim); yoksa None."""
    if not lg.get("yahoo_league_key"):
        return None
    from . import fantasy_yahoo
    taken = {p["player_id"] for t in teams for p in t["players"] if p["player_id"] is not None}
    free = [int(p) for p in df.sort_values("VALUE", ascending=False)["PLAYER_ID"].tolist() if int(p) not in taken][:30]
    return fantasy_yahoo.owned_map(conn, free) or None


def _add_yahoo_context(conn, lg: dict, ctx: dict) -> None:
    if not lg.get("yahoo_league_key"):
        return
    from . import fantasy_yahoo
    d = fantasy_yahoo.league_data(conn, lg["id"])
    y = {}
    if d.get("matchup"):
        y["this_week_matchup"] = d["matchup"]
    if d.get("transactions"):
        y["recent_moves"] = [{"type": t["type"], "moves": t["moves"][:3]} for t in d["transactions"][:8]]
    if y:
        ctx["yahoo"] = y


def build_context(df, lg: dict, teams: list[dict], ideas_fn=None, owned: dict | None = None) -> dict:
    """Deterministik bağlam: kadrolar + hazır trade/waiver adayları. Modele giden TEK veri bu."""
    import pandas as pd  # noqa: F401
    d = candidates._index(df)
    rosters = {t["id"]: [p["player_id"] for p in t["players"] if p["player_id"] in d.index] for t in teams}
    names = {t["id"]: t["name"] for t in teams}
    mine = next((t for t in teams if t["is_mine"]), None)
    if mine is None:
        raise api_error(409, "assistant.pick_your_team", "Pick which team is yours first (\"This is my team\")")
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
        "trade_candidates": candidates.trade_candidates(df, rosters, mine["id"], names, ideas, cats=_cats(lg["scoring"])),
        "waiver_candidates": candidates.waiver_ranking(df, rosters, rosters[mine["id"]], owned=owned),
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
        lg = _league(conn, body.league_id, user)
        _gate(conn, uid, "chat")
        df = _pool_df(lg["scoring"])
        teams = _teams(conn, body.league_id, lg["my_team_id"])
        ctx = build_context(df, lg, teams, _ideas_fn(df, lg["scoring"]), owned=_owned_for(conn, lg, df, teams))
        _add_yahoo_context(conn, lg, ctx)
        desk = make_desk(df, lg, teams)
        client = _call_llm(llm.get_client)
        calls = {"n": 0}

        def bill(resp):                          # her API yanıtı faturalanır; yalnız İLK çağrı kotadan sayılır (araç turları sayılmaz)
            _bill(conn, uid, "chat", SONNET, resp, counts=calls["n"] == 0)
            calls["n"] += 1

        lang = llm.norm_lang((body.lang or "en").strip().lower()[:2])
        answer = _call_llm(lambda: llm.chat_answer(
            client, ctx, body.message.strip(), [m.model_dump() for m in body.history],
            run_tool=lambda n, a: trades.run_tool(desk, n, a), on_response=bill,
            before_call=lambda: _gate(conn, uid, "chat", quota=False), lang=lang))      # araç turları da bütçe/günlük sınıra tabi
        return {"answer": answer or llm.EMPTY_ANSWER[lang],
                "user_quota_left": budget.user_quota_left(conn, uid), "month_spend_pct": budget.month_spend_pct(conn)}
