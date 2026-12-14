# -*- coding: utf-8 -*-
"""Games çok oyunculu odalar — REST (oluştur/katıl/özet) + WebSocket (/api/arcade/ws/{code}).

Mantık src/arcade/rooms.py'de (saf, test edilebilir); burası yalnızca ağ katmanı: kimlik (token), yayın, süre döngüsü, kalıcı özet.
Sunucu-otoriter: istemci niyet yollar, her oyuncuya KENDİNE ÖZEL görünüm döner (gizli veri erken sızmaz).
/api HTTP hız sınırı yalnız http middleware'idir — WebSocket kapsamına girmez; oda başına mesaj sınırı rooms.py'de.
"""

from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.arcade import rooms as rm  # noqa: E402
from src.arcade.draft import ChemistryDraft  # noqa: E402
from src.arcade.deal_showdown import DealShowdown  # noqa: E402
from src.arcade.dp_duel import DPDuel  # noqa: E402
from src.arcade.duel_room import CardDuelDriver  # noqa: E402
from src.arcade.hl_race import HLRace  # noqa: E402

from .auth import get_optional_user  # noqa: E402
from .db import get_conn  # noqa: E402

router = APIRouter(prefix="/api/arcade", tags=["Games rooms"])

def _draft_source(seed: str):
    """Chemistry Draft havuzu: tohumdan seçilen tarihsel sezon (varsayılan öncül). Testlerde monkeypatch edilir."""
    from . import arcade as _arcade
    return _arcade.chem_source("practice", f"draft-{seed}")


def _hl_source():
    """Higher/Lower Race havuzu: günlük oyunla aynı oyuncu-sezon havuzu. Testlerde monkeypatch edilir."""
    from . import arcade as _arcade
    return _arcade.pool()


rm.DRIVERS["chemistry-draft"] = ChemistryDraft(_draft_source)
def _dp_source():
    """Daily Player Duel kayıtları: günlük Daily Player ile aynı peak-sezon kayıtları. Testlerde monkeypatch edilir."""
    from . import arcade as _arcade
    return _arcade.records()


rm.DRIVERS["hl-race"] = HLRace(_hl_source)
def _deal_source():
    """Deal or Dunk Showdown havuzu: günlük Deal ile aynı havuz. Testlerde monkeypatch edilir."""
    from . import arcade as _arcade
    return _arcade.deal_pool()


rm.DRIVERS["daily-duel"] = DPDuel(_dp_source)
rm.DRIVERS["deal-showdown"] = DealShowdown(_deal_source)


def _card_lookup(card_id: str):
    """Kart Düellosu odası: deste kart id'leri sunucuda çözülür (serbest havuz). Testlerde monkeypatch edilir."""
    from src.arcade import cards as _cards
    return _cards.card_by_id(card_id)


rm.DRIVERS["card-duel"] = CardDuelDriver(_card_lookup)
MANAGER = rm.Manager()
CONNS: dict[str, dict[str, WebSocket]] = {}          # oda kodu -> {token: ws}
MAX_FRAME = 4000
CREATE_LIMIT, CREATE_WINDOW = 12, 600.0              # IP başına 10 dk'da en çok 12 oda/katılım denemesi
_CREATE_HITS: dict[str, list] = {}
_ticker: Optional[asyncio.Task] = None


def _ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    return (fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "?")) or "?"


def _limit_create(request: Request) -> None:
    now = time.monotonic()
    key = _ip(request)
    hits = [t for t in _CREATE_HITS.get(key, []) if now - t < CREATE_WINDOW]
    if len(hits) >= CREATE_LIMIT:
        raise HTTPException(429, "Too many rooms created — wait a few minutes")
    hits.append(now)
    _CREATE_HITS[key] = hits
    if len(_CREATE_HITS) > 2000:
        for k in [k for k, v in _CREATE_HITS.items() if not v or now - v[-1] >= CREATE_WINDOW]:
            _CREATE_HITS.pop(k, None)


def _persist(room: rm.Room) -> None:
    snap = MANAGER.snapshot(room)
    try:
        with get_conn() as c:
            c.execute(
                "INSERT INTO arcade_rooms(code, game, state, players, round, data_json) VALUES (?,?,?,?,?,?) "
                "ON CONFLICT(code) DO UPDATE SET state=excluded.state, players=excluded.players, round=excluded.round, "
                "data_json=excluded.data_json, updated_at=datetime('now')",
                (snap["code"], snap["game"], snap["state"], snap["players"], snap["round"], snap["data"]))
    except Exception:
        pass       # özet yazılamasa da oyun sürer
    _save_state(room)
    if room.game == "card-duel" and room.state == "finished":
        _record_duel(room)


def _record_duel(room: rm.Room) -> None:
    """Biten Kart Düellosu odası: girişli oyuncular için arcade_runs (game='duel', mode='room'), tek seferlik.
    detail_json replay ile doğrulanabilir: tohum + hamle kaydı + iki destenin KART ANLIK GÖRÜNTÜSÜ + kazanan."""
    d = room.data
    if not d or d.get("saved") or "match" not in d:
        return
    st = d["match"]
    d["saved"] = True            # önce işaretle: yazma başarısız olsa bile tekrar tekrar denenmez
    try:
        from src.arcade.common import day_key
        decks = [list(st["sides"][i]["deck"].values()) for i in (0, 1)]
        with get_conn() as c:
            for i, p in enumerate(room.players):
                if p.user_id is None:
                    continue
                detail = {"seed": st["seed"], "moves": st["moves"], "deck_cards": decks[i], "opp_deck_cards": decks[1 - i],
                          "deck": [x["id"] for x in decks[i]], "opp_deck": [x["id"] for x in decks[1 - i]], "side": i,
                          "winner": st["winner"], "room": room.code, "ai_controlled": d["ai"][i]}
                c.execute("INSERT INTO arcade_runs(user_id,game,day,mode,score,detail_json) VALUES(?,?,?,?,?,?)",
                          (p.user_id, "duel", day_key(), "room", st["score"][i] - st["score"][1 - i], json.dumps(detail)))
    except Exception:
        pass


def _save_state(room: rm.Room) -> None:
    """Odanın tam kurtarma kaydı (token + gizli veri; yalnız sunucu içi). Yazılamazsa oyun sürer."""
    try:
        blob = json.dumps(MANAGER.dump_room(room), separators=(",", ":"))
        with get_conn() as c:
            c.execute("INSERT INTO arcade_room_state(code, state_json, saved_at) VALUES (?,?,?) "
                      "ON CONFLICT(code) DO UPDATE SET state_json=excluded.state_json, saved_at=excluded.saved_at, "
                      "updated_at=datetime('now')", (room.code, blob, time.time()))
    except Exception:
        pass


def _forget_removed() -> None:
    """Silinen (boşalan/bitmiş/süresi dolan) odaların kurtarma kaydını da sil."""
    codes, MANAGER.removed = MANAGER.removed, set()
    if not codes:
        return
    try:
        with get_conn() as c:
            c.executemany("DELETE FROM arcade_room_state WHERE code = ?", [(k,) for k in codes])
    except Exception:
        MANAGER.removed |= codes


_restored = False


def restore_rooms() -> int:
    """Süreç başına BİR kez: kayıtlı odaları geri yükle (oyuncular bağlantısız başlar, aynı token ile dönünce tahta gelir).
    Çok-instance hedef değil: tek süreç varsayımı. Eski/bozuk kayıtlar silinir."""
    global _restored
    if _restored:
        return 0
    _restored = True
    n = 0
    try:
        with get_conn() as c:
            rows = c.execute("SELECT code, state_json, saved_at FROM arcade_room_state").fetchall()
        drop = []
        for r in rows:
            room = None
            try:
                room = MANAGER.restore_room(json.loads(r["state_json"]), max(0.0, time.time() - float(r["saved_at"])))
            except Exception:
                room = None
            if room is None:
                drop.append(r["code"])
            else:
                n += 1
                _persist(room)
        if drop:
            with get_conn() as c:
                c.executemany("DELETE FROM arcade_room_state WHERE code = ?", [(k,) for k in drop])
    except Exception:
        pass
    return n


def _err(e: rm.RoomError) -> HTTPException:
    status = {"not_found": 404, "bad_token": 403, "room_full": 409, "already_started": 409, "server_full": 503}.get(e.code, 422)
    return HTTPException(status, {"code": e.code, "message": str(e)})


async def broadcast(code: str) -> None:
    room = MANAGER.rooms.get(code)
    conns = CONNS.get(code)
    if not room or not conns:
        return
    for token, ws in list(conns.items()):
        p = room.by_token(token)
        if not p:
            continue
        try:
            await ws.send_json({"t": "state", "room": MANAGER.view(room, p)})
        except Exception:
            conns.pop(token, None)


async def _tick_loop() -> None:
    while True:
        await asyncio.sleep(0.5)
        try:
            for code in MANAGER.tick():
                room = MANAGER.rooms.get(code)
                if room:
                    _persist(room)
                await broadcast(code)
            for code in [c for c in CONNS if c not in MANAGER.rooms]:
                for ws in list(CONNS.pop(code, {}).values()):
                    try:
                        await ws.close(code=4404)
                    except Exception:
                        pass
        except Exception:
            pass
        _forget_removed()


def _ensure_ticker() -> None:
    global _ticker
    restore_rooms()
    if _ticker is None or _ticker.done():
        _ticker = asyncio.get_running_loop().create_task(_tick_loop())


class CreateBody(BaseModel):
    game: str
    nickname: str = Field("", max_length=40)


class JoinBody(BaseModel):
    nickname: str = Field("", max_length=40)


def _uid(user) -> Optional[int]:
    try:
        return int(user["sub"]) if user else None
    except Exception:
        return None


def _nick(body_nick: str, user) -> str:
    """Takma ad verilmediyse girişli kullanıcının kullanıcı adı, yoksa Guest."""
    if body_nick.strip():
        return body_nick
    uid = _uid(user)
    if uid is not None:
        try:
            with get_conn() as c:
                row = c.execute("SELECT username FROM users WHERE id = ?", (uid,)).fetchone()
            if row and row["username"]:
                return row["username"]
        except Exception:
            pass
    return "Guest"


@router.post("/rooms")
async def create_room(body: CreateBody, request: Request, user=Depends(get_optional_user)):
    _limit_create(request)
    _ensure_ticker()
    try:
        room, me = MANAGER.create(body.game, _nick(body.nickname, user), _uid(user))
    except rm.RoomError as e:
        raise _err(e)
    _persist(room)
    return {"code": room.code, "token": me.token, "you": me.pid, "room": MANAGER.view(room, me)}


@router.post("/rooms/{code}/join")
async def join_room(code: str, body: JoinBody, request: Request, user=Depends(get_optional_user)):
    _limit_create(request)
    _ensure_ticker()
    try:
        room, me = MANAGER.join(code, _nick(body.nickname, user), _uid(user))
    except rm.RoomError as e:
        raise _err(e)
    _persist(room)
    await broadcast(room.code)
    return {"code": room.code, "token": me.token, "you": me.pid, "room": MANAGER.view(room, me)}


@router.get("/rooms/{code}")
async def room_info(code: str):
    """Davet bağlantısı önizlemesi: kimlik/token YOK."""
    _ensure_ticker()
    try:
        room = MANAGER.get(code)
    except rm.RoomError as e:
        raise _err(e)
    drv = MANAGER.drivers.get(room.game)
    return {"code": room.code, "game": room.game, "state": room.state, "players": len(room.players),
            "max_players": min(rm.MAX_PLAYERS, drv.max_players if drv else rm.MAX_PLAYERS),
            "joinable": room.state == "lobby" and len(room.players) < rm.MAX_PLAYERS, "available": drv is not None}


@router.websocket("/ws/{code}")
async def room_ws(ws: WebSocket, code: str, token: str = ""):
    await ws.accept()
    _ensure_ticker()
    try:
        room, me = MANAGER.authenticate(code, token)
    except rm.RoomError as e:
        await ws.send_json({"t": "error", "code": e.code, "message": str(e)})
        await ws.close(code=4401)
        return
    code = room.code
    conns = CONNS.setdefault(code, {})
    old = conns.get(me.token)
    conns[me.token] = ws
    if old is not None:                                   # aynı oyuncu başka sekmede açtıysa eskisi kapanır
        try:
            await old.close(code=4409)
        except Exception:
            pass
    MANAGER.set_connected(room, me, True)
    await broadcast(code)
    try:
        while True:
            raw = await ws.receive_text()
            if len(raw) > MAX_FRAME:
                await ws.send_json({"t": "error", "code": "too_big", "message": "Message too large"})
                continue
            try:
                msg = json.loads(raw)
            except ValueError:
                await ws.send_json({"t": "error", "code": "bad_message", "message": "Malformed message"})
                continue
            if not me.connected and code in MANAGER.rooms:        # bayat işaretlenmişti ama geri döndü
                MANAGER.set_connected(room, me, True)
                await broadcast(code)
            try:
                MANAGER.handle(room, me, msg)
            except rm.RoomError as e:
                await ws.send_json({"t": "error", "code": e.code, "message": str(e)})
                continue
            if code in MANAGER.rooms:
                _persist(room)
            _forget_removed()
            if isinstance(msg, dict) and msg.get("t") == "leave":
                await broadcast(code)
                await ws.close(code=1000)
                return
            await broadcast(code)
    except WebSocketDisconnect:
        pass
    finally:
        if CONNS.get(code, {}).get(me.token) is ws:
            CONNS[code].pop(me.token, None)
            if code in MANAGER.rooms and room.by_token(me.token):
                MANAGER.set_connected(room, me, False)
                await broadcast(code)
