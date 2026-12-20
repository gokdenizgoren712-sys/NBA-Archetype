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

from fastapi import APIRouter, Depends, Request, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.arcade import rooms as rm  # noqa: E402
from src.arcade.draft import ChemistryDraft  # noqa: E402
from src.arcade.deal_showdown import DealShowdown  # noqa: E402
from src.arcade.dp_duel import DPDuel  # noqa: E402
from src.arcade import duel as _dq  # noqa: E402
from src.arcade import duel_rank as rank  # noqa: E402
from src.arcade.duel_cup import CupDriver  # noqa: E402
from src.arcade.duel_room import CardDuelDriver  # noqa: E402
from src.arcade.hl_race import HLRace  # noqa: E402

from .auth import get_current_user, get_optional_user  # noqa: E402
from .db import get_conn  # noqa: E402
from .errors import api_error  # noqa: E402
from .arcade_errors import duel_http, fr_http  # noqa: E402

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
rm.DRIVERS["card-duel-cup"] = CupDriver(_card_lookup)
from . import arcade as _arc  # noqa: E402
from src.arcade.franchise_league import FranchiseLeagueDriver  # noqa: E402
rm.DRIVERS["franchise-league"] = FranchiseLeagueDriver()
rm.GATES["franchise-league"] = _arc.franchise_enabled          # Franchise bayrağı kapalıyken lig odası kurulamaz/geri yüklenmez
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
        raise api_error(429, "room.too_many_rooms", "Too many rooms created — wait a few minutes")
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
        _rate_ranked(room)                       # önce Elo (görünüme delta yazılır), sonra arcade_runs
        _record_duel(room)
    elif room.game == "card-duel-cup" and room.state == "finished":
        _record_cup(room)
    elif room.game == "franchise-league" and room.state == "finished":
        _record_league(room)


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


def _record_cup(room: rm.Room) -> None:
    """Biten turnuva: girişli oyuncular için arcade_runs (game='duel', mode='cup', score=puan). detail: sıralama + kendi maçlarının replay kaydı."""
    d = room.data
    if not d or d.get("saved") or "matches" not in d:
        return
    d["saved"] = True
    try:
        from src.arcade.common import day_key
        with get_conn() as c:
            for p in room.players:
                if p.user_id is None:
                    continue
                mine = []
                for mid in d["order"]:
                    m = d["matches"][mid]
                    if m["run"] and p.token in (m["a"], m["b"]):
                        st, side = m["run"]["match"], 0 if m["a"] == p.token else 1
                        mine.append({"id": mid, "side": side, "score": st["score"], "winner": st["winner"], "seed": st["seed"], "moves": st["moves"],
                                     "deck_cards": list(st["sides"][side]["deck"].values()), "opp_deck_cards": list(st["sides"][1 - side]["deck"].values())})
                detail = {"room": room.code, "players": len(room.players), "placement_points": p.score, "champion": d.get("champion") == p.token, "matches": mine}
                c.execute("INSERT INTO arcade_runs(user_id,game,day,mode,score,detail_json) VALUES(?,?,?,?,?,?)",
                          (p.user_id, "duel", day_key(), "cup", p.score, json.dumps(detail)))
    except Exception:
        pass


def _record_league(room: rm.Room) -> None:
    """Biten Franchise ligi: girişli oyuncular için arcade_runs (game='franchise', mode='league', score = o insanın skoru). detail: tohum + TÜM hamle kaydı +
    sıralama; replay doğrulaması ağır olduğu için arka plan iş parçacığında yapılır ve satırın `verified` alanı güncellenir."""
    d = room.data
    if not d or d.get("saved") or "st" not in d:
        return
    d["saved"] = True
    st = d["st"]
    from src.arcade import franchise as FR
    ranking = sorted(({"team": i, "score": FR._H(st, i)["score"]} for i in FR._humans(st)), key=lambda x: -x["score"])
    rows = []
    try:
        from src.arcade.common import day_key
        with get_conn() as c:
            for p in room.players:
                if p.user_id is None:
                    continue
                me = d["me"][p.token]
                detail = {"room": room.code, "humans": len(room.players), "me": me, "seed": st["seed"], "moves": st["moves"], "ranking": ranking, "total": st["total"],
                          "placement": 1 + [r["team"] for r in ranking].index(me), "verified": None}
                cur = c.execute("INSERT INTO arcade_runs(user_id,game,day,mode,score,detail_json) VALUES(?,?,?,?,?,?)",
                                (p.user_id, "franchise", day_key(), "league", FR._H(st, me)["score"], json.dumps(detail)))
                rows.append(cur.lastrowid)
    except Exception:
        return
    if rows:
        import threading
        threading.Thread(target=verify_league_runs, args=(rows,), daemon=True, name="league-verify").start()


def verify_league_runs(ids: list) -> None:
    """Lig kayıtlarını replay ile doğrula (hamle kaydından yeniden oyna): her insanın skoru arcade_runs.score ile birebir mi? detail.verified ← True/False."""
    from src.arcade import franchise as FR
    try:
        U = FR._universe()
        with get_conn() as c:
            for rid in ids:
                row = c.execute("SELECT score, detail_json FROM arcade_runs WHERE id=?", (rid,)).fetchone()
                if not row:
                    continue
                det = json.loads(row["detail_json"])
                rp = FR.replay(U, det["seed"], det["moves"], humans=det["humans"], total=det.get("total"))
                det["verified"] = bool(FR._H(rp, det["me"])["score"] == row["score"] and rp["phase"] == "finished")
                c.execute("UPDATE arcade_runs SET detail_json=? WHERE id=?", (json.dumps(det), rid))
    except Exception:
        pass


# ── Dereceli (ranked): kuyruk + Elo ──────────────────────────────────────────────────
MATCHMAKER = rank.Matchmaker(time.monotonic)


def _rating_row(conn, uid: int, sk: str):
    row = conn.execute("SELECT rating, games, wins FROM duel_ratings WHERE user_id=? AND season_key=?", (uid, sk)).fetchone()
    return (row["rating"], row["games"], row["wins"]) if row else (rank.START_RATING, 0, 0)


def _username(conn, uid: int) -> str:
    row = conn.execute("SELECT username FROM users WHERE id=?", (uid,)).fetchone()
    return (row["username"] if row and row["username"] else "Player")


def _make_ranked_room(ua: int, ub: int) -> tuple:
    """İki kuyruk girdisinden oda kur: desteler önceden doğrulanmış → doğrudan yazılır, iki oyuncu hazır. (kod, {uid: (token, pid)})"""
    ea, eb = MATCHMAKER.q[ua], MATCHMAKER.q[ub]
    room, host = MANAGER.create("card-duel", ea["name"], user_id=ua)
    _, guest = MANAGER.join(room.code, eb["name"], user_id=ub)
    drv = MANAGER.drivers["card-duel"]
    for p, e in ((host, ea), (guest, eb)):
        cards = [_card_lookup(cid) for cid in e["deck"]]
        drv._decks(room)[p.token] = _dq.snapshot(cards)
        p.ready = True
    sk = rank.season_key()
    with get_conn() as conn:
        before = {host.pid: _rating_row(conn, ua, sk), guest.pid: _rating_row(conn, ub, sk)}
    room.data["ranked"] = {"season_key": sk, "users": {host.pid: ua, guest.pid: ub}, "before": {k: list(v) for k, v in before.items()}}
    _persist(room)
    return room.code, {ua: (host.token, host.pid), ub: (guest.token, guest.pid)}


def run_matchmaker() -> list:
    """Eşleşebilen çiftler için oda kur ve kuyruk girdilerine eşleşme bilgisini yaz. Kurulan oda kodlarını döner."""
    made = []
    for ua, ub in MATCHMAKER.find_pairs():
        try:
            code, who = _make_ranked_room(ua, ub)
        except Exception:
            continue
        for uid, (tok, pid) in who.items():
            MATCHMAKER.set_match(uid, {"code": code, "token": tok, "you": pid})
        made.append(code)
    return made


def auto_start_ranked() -> list:
    """Dereceli oda: iki oyuncu da bağlanınca maç kendiliğinden başlar (host mesajı beklenmez). Başlayan oda kodlarını döner."""
    started = []
    for code, room in list(MANAGER.rooms.items()):
        if room.game == "card-duel" and room.state == "lobby" and room.data.get("ranked") and len(room.players) == 2 and all(p.connected for p in room.players):
            try:
                MANAGER.handle(room, room.host() or room.players[0], {"t": "start"})
                started.append(code)
            except rm.RoomError:
                pass
    return started


def _rate_ranked(room: rm.Room) -> None:
    """Biten dereceli oda: Elo tek seferlik güncellenir (AI'ya devredilen taraf dahil — sonuç neyse o). Delta oda verisine yazılır (görünümde)."""
    d = room.data
    rk = d.get("ranked") if d else None
    if not rk or d.get("rated") or "match" not in d or d["match"]["phase"] != "done":
        return
    d["rated"] = True
    try:
        st = d["match"]
        ua, ub = rk["users"][room.players[0].pid], rk["users"][room.players[1].pid]
        sk = rk["season_key"]
        with get_conn() as c:
            (ra, ga, wa), (rb, gb, wb) = _rating_row(c, ua, sk), _rating_row(c, ub, sk)
            a_won = st["winner"] == 0
            na, nb = rank.elo_update(ra, rb, a_won, ga, gb)
            for uid, new, g, w, won in ((ua, na, ga, wa, a_won), (ub, nb, gb, wb, not a_won)):
                c.execute("INSERT INTO duel_ratings(user_id,season_key,rating,games,wins) VALUES(?,?,?,?,?) ON CONFLICT(user_id,season_key) DO UPDATE SET "
                          "rating=excluded.rating, games=excluded.games, wins=excluded.wins, updated=datetime('now')", (uid, sk, new, g + 1, w + (1 if won else 0)))
        d["rating"] = {room.players[0].pid: {"before": ra, "after": na, "delta": na - ra}, room.players[1].pid: {"before": rb, "after": nb, "delta": nb - rb}}
    except Exception:
        d["rating"] = None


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


def _err(e: rm.RoomError):
    status = {"not_found": 404, "bad_token": 403, "room_full": 409, "already_started": 409, "server_full": 503}.get(e.code, 422)
    return fr_http(e, status)                              # detail {code,message} aynen; üstüne API hata kodu + params


def _frame(e: rm.RoomError) -> dict:
    """WS hata karesi: `code` (kısa oda kodu, eski) aynen; `ecode`/`params` varsa istemci çevirir."""
    out = {"t": "error", "code": e.code, "message": str(e)}
    if getattr(e, "ec", None):
        out["ecode"] = e.ec
        if e.params:
            out["params"] = e.params
    return out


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
            run_matchmaker()
            for code in auto_start_ranked():
                room = MANAGER.rooms.get(code)
                if room:
                    _persist(room)
                    await broadcast(code)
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
        await ws.send_json(_frame(e))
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
                await ws.send_json({"t": "error", "code": "too_big", "message": "Message too large", "ecode": "room.too_big"})
                continue
            try:
                msg = json.loads(raw)
            except ValueError:
                await ws.send_json({"t": "error", "code": "bad_message", "message": "Malformed message", "ecode": "room.bad_message"})
                continue
            if not me.connected and code in MANAGER.rooms:        # bayat işaretlenmişti ama geri döndü
                MANAGER.set_connected(room, me, True)
                await broadcast(code)
            try:
                MANAGER.handle(room, me, msg)
            except rm.RoomError as e:
                await ws.send_json(_frame(e))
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


# ── Dereceli uçları (giriş zorunlu) ──────────────────────────────────────────────────

class RankedQueueBody(BaseModel):
    deck: list[str] = Field(min_length=12, max_length=12)


@router.post("/duel/ranked/queue")
async def ranked_queue(body: RankedQueueBody, user=Depends(get_current_user)):
    """Dereceli kuyruğa gir (deste doğrulanır). Eşleşince oda otomatik kurulur; `GET .../queue` ile sorgula."""
    from src.arcade import match as _m
    uid = int(user["sub"])
    cards = []
    for cid in body.deck:
        c = _card_lookup(cid)
        if c is None:
            raise api_error(404, "cards.unknown_card", f"Unknown card '{cid}'", card_id=cid)
        cards.append(c)
    try:
        _m.validate_deck(cards)
    except _m.MatchError as e:
        raise duel_http(e, 400)
    with get_conn() as conn:
        r, _, _ = _rating_row(conn, uid, rank.season_key())
        name = _username(conn, uid)
    MATCHMAKER.enqueue(uid, r, name, body.deck)
    run_matchmaker()
    return MATCHMAKER.status(uid)


@router.get("/duel/ranked/queue")
async def ranked_status(user=Depends(get_current_user)):
    run_matchmaker()
    return MATCHMAKER.status(int(user["sub"]))


@router.delete("/duel/ranked/queue")
async def ranked_cancel(user=Depends(get_current_user)):
    return {"cancelled": MATCHMAKER.cancel(int(user["sub"]))}


@router.get("/duel/ranked/me")
async def ranked_me(season_key: Optional[str] = None, user=Depends(get_current_user)):
    sk = season_key or rank.season_key()
    uid = int(user["sub"])
    with get_conn() as conn:
        r, g, w = _rating_row(conn, uid, sk)
        better = conn.execute("SELECT COUNT(*) FROM duel_ratings WHERE season_key=? AND rating>?", (sk, r)).fetchone()[0] if g else None
        total = conn.execute("SELECT COUNT(*) FROM duel_ratings WHERE season_key=?", (sk,)).fetchone()[0]
    return {"season_key": sk, "rating": r, "games": g, "wins": w, "rank": (better + 1) if better is not None else None, "players": total}


@router.get("/duel/ranked/leaderboard")
async def ranked_leaderboard(season_key: Optional[str] = None, limit: int = 50):
    sk = season_key or rank.season_key()
    with get_conn() as conn:
        rows = conn.execute("SELECT u.username, d.rating, d.games, d.wins FROM duel_ratings d JOIN users u ON u.id=d.user_id WHERE d.season_key=? AND d.games>0 "
                            "ORDER BY d.rating DESC, d.games DESC LIMIT ?", (sk, max(1, min(100, limit)))).fetchall()
    return {"season_key": sk, "entries": [{"rank": i + 1, "username": r["username"], "rating": r["rating"], "games": r["games"], "wins": r["wins"]} for i, r in enumerate(rows)]}
