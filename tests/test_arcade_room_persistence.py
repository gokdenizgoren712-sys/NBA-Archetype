# -*- coding: utf-8 -*-
"""Oda kalıcılığı: sunucu yeniden başlayınca (Railway deploy) Race/Duel/Showdown/Draft odaları geri gelir. Durum, token'lar ve
gizli alan kuralı korunur; süreler yeni saate göre kurulur; bozuk/eski kayıt güvenle atlanır; WS ile uçtan uca."""

import json
import sys
import tempfile
import time
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

import api.arcade_rooms as AR  # noqa: E402
import api.db as DB  # noqa: E402
from src.arcade import daily_player as dp  # noqa: E402
from src.arcade import deal as dl  # noqa: E402
from src.arcade import deal_showdown as ds  # noqa: E402
from src.arcade import dp_duel as dd  # noqa: E402
from src.arcade import draft as dr  # noqa: E402
from src.arcade import higher_lower as hl  # noqa: E402
from src.arcade import hl_race as hr  # noqa: E402
from src.arcade import rooms as rm  # noqa: E402
from tests.test_arcade_chemistry import table  # noqa: E402
from tests.test_arcade_daily_player import frame as dp_frame  # noqa: E402
from tests.test_arcade_deal import frame as deal_frame  # noqa: E402
from tests.test_arcade_higher_lower import synthetic  # noqa: E402

HL_POOL = hl.build_pool([synthetic(600)])
DP_RECS = dp.build_records([dp_frame(60)])
DEAL_POOL = dl.build_pool([deal_frame()])


@pytest.fixture(autouse=True)
def _watchdog():
    import signal
    import threading
    if not hasattr(signal, "SIGALRM") or threading.current_thread() is not threading.main_thread():
        yield
        return

    def boom(signum, frame):
        raise TimeoutError("test 30 sn içinde bitmedi (takıldı)")

    old = signal.signal(signal.SIGALRM, boom)
    signal.setitimer(signal.ITIMER_REAL, 30, 5)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old)


class Clock:
    def __init__(self, t):
        self.t = t

    def __call__(self):
        return self.t


def drivers():
    return {"hl-race": hr.HLRace(lambda: HL_POOL), "daily-duel": dd.DPDuel(lambda: DP_RECS),
            "deal-showdown": ds.DealShowdown(lambda: DEAL_POOL),
            "chemistry-draft": dr.ChemistryDraft(lambda seed: (table(80), None, "2010-11"))}


def manager(t):
    clock = Clock(t)
    return rm.Manager(clock=clock, drivers=drivers()), clock


def started(mgr, game, n=2):
    room, host = mgr.create(game, "Host")
    ps = [host] + [mgr.join(room.code, f"G{i}")[1] for i in range(n - 1)]
    for p in ps:
        mgr.set_connected(room, p, True)
        if p is not host:
            mgr.handle(room, p, {"t": "ready"})
    mgr.handle(room, host, {"t": "start"})
    return room, ps


def first_action(mgr, room, ps, game):
    p = ps[0]
    if game == "hl-race":
        mgr.handle(room, p, {"t": "action", "a": "answer", "side": "left"})
    elif game == "daily-duel":
        name = [n for n in DP_RECS if n != room.data["answer"]][0]
        mgr.handle(room, p, {"t": "action", "a": "guess", "name": name})
    elif game == "deal-showdown":
        mgr.handle(room, p, {"t": "action", "a": "pick", "box": 0})
    else:
        drv = mgr.drivers["chemistry-draft"]
        turn = next(q for q in room.players if q.pid == drv._turn_pid(room))
        name = room.data["rows"][drv._best_available(room)]["PLAYER_NAME"]
        mgr.handle(room, turn, {"t": "action", "a": "pick", "name": name})


def stable(view):
    """Yeniden bağlanma/süre dışında kalan her şey aynı olmalı."""
    v = json.loads(json.dumps(view))
    v.pop("ms_left", None)
    v.pop("rev", None)
    for p in v["players"]:
        p.pop("connected", None)
    return v


def test_codec_roundtrips_tuples_sets_int_keys_and_numpy():
    np = pytest.importorskip("numpy")
    obj = {"a": (1, "x"), "owner": {3: "p1", 7: "p2"}, "s": {2, 1}, "n": np.int64(5), "f": np.float64(1.5), "l": [(1, 2)],
           "nested": {"k": {(1, 2): "v"}}, "dollar": {"$": "d"}}
    back = rm.dec(json.loads(json.dumps(rm.enc(obj))))
    assert back["a"] == (1, "x") and back["owner"] == {3: "p1", 7: "p2"} and back["s"] == {1, 2}
    assert back["n"] == 5 and isinstance(back["n"], int) and back["f"] == 1.5 and back["l"] == [(1, 2)]
    assert back["nested"] == {"k": {(1, 2): "v"}} and back["dollar"] == {"$": "d"}
    with pytest.raises(TypeError):
        rm.enc({"x": object()})


@pytest.mark.parametrize("game", ["hl-race", "daily-duel", "deal-showdown", "chemistry-draft"])
def test_room_survives_restart_with_same_views_and_tokens(game):
    mgr, clock = manager(9000.0)
    room, ps = started(mgr, game)
    first_action(mgr, room, ps, game)
    clock.t += 3
    before = {p.pid: stable(mgr.view(room, p)) for p in ps}
    blob = json.loads(json.dumps(mgr.dump_room(room)))                    # diske yazılıp okunmuş gibi

    mgr2, clock2 = manager(55.0)                                          # yeni süreç: farklı monotonic taban
    new = mgr2.restore_room(blob, elapsed=4.0)
    assert new is not None and new.code == room.code and new.state == room.state
    assert [p.token for p in new.players] == [p.token for p in ps]       # aynı token'larla yeniden bağlanılır
    assert all(not p.connected for p in new.players)
    for p in ps:
        mgr2.set_connected(new, new.by_token(p.token), True)
    after = {p.pid: stable(mgr2.view(new, new.by_token(p.token))) for p in ps}
    assert after == before                                                # tahta geri geldi, görünüm aynı (gizli veri dahil aynı)
    host2 = new.host()
    assert host2 is not None and host2.token == ps[0].token
    if new.deadline is not None:
        assert new.deadline >= clock2.t + rm.RESTORE_MIN_LEFT - 1e-6


def test_restored_game_keeps_playing_and_hidden_rules_hold():
    mgr, _ = manager(100.0)
    room, ps = started(mgr, "daily-duel")
    name = [n for n in DP_RECS if n != room.data["answer"]][0]
    mgr.handle(room, ps[0], {"t": "action", "a": "guess", "name": name})
    blob = json.loads(json.dumps(mgr.dump_room(room)))
    mgr2, clock2 = manager(9e6)
    new = mgr2.restore_room(blob, elapsed=2.0)
    for p in ps:
        mgr2.set_connected(new, new.by_token(p.token), True)
    rival_view = json.dumps(mgr2.view(new, new.by_token(ps[1].token)))
    assert name not in rival_view and new.data["answer"] not in rival_view     # rakip adı/cevabı görmez
    clock2.t += 1
    mgr2.handle(new, new.by_token(ps[1].token), {"t": "action", "a": "guess", "name": new.data["answer"]})
    assert new.data["solved_at"] and new.data["guesses"][ps[1].pid]               # oyun kaldığı yerden sürüyor


def test_solved_at_is_rebased_not_mixed_with_the_old_clock():
    mgr, clock = manager(1000.0)
    room, ps = started(mgr, "daily-duel")
    mgr.handle(room, ps[0], {"t": "action", "a": "guess", "name": room.data["answer"]})
    clock.t += 6
    blob = json.loads(json.dumps(mgr.dump_room(room)))
    mgr2, clock2 = manager(7.0)
    new = mgr2.restore_room(blob, elapsed=0.0)
    t = new.data["solved_at"][ps[0].pid]
    assert abs((clock2.t - t) - 6) < 1e-6                                   # 6 sn önce çözülmüştü → hâlâ 6 sn önce


def test_stale_corrupt_or_unknown_records_are_skipped():
    mgr, _ = manager(10.0)
    room, ps = started(mgr, "hl-race")
    blob = json.loads(json.dumps(mgr.dump_room(room)))
    m2, _ = manager(1.0)
    assert m2.restore_room(blob, elapsed=rm.RESTORE_MAX_AGE + 1) is None      # çok eski
    assert m2.restore_room({**blob, "v": 99}, elapsed=1) is None
    assert m2.restore_room({**blob, "game": "nope"}, elapsed=1) is None
    assert m2.restore_room({"junk": 1}, elapsed=1) is None
    assert m2.restore_room(blob, elapsed=1) is not None
    assert m2.restore_room(blob, elapsed=1) is None                           # aynı kod ikinci kez yüklenmez


def test_removed_rooms_are_reported_for_cleanup():
    mgr, clock = manager(10.0)
    room, ps = started(mgr, "hl-race")
    clock.t += rm.IDLE_SECONDS + 5
    mgr.sweep()
    assert room.code in mgr.removed


# ── API: gerçek WebSocket ile yeniden başlatma simülasyonu ────────────────────

@pytest.fixture()
def api(monkeypatch):
    path = Path(tempfile.mkdtemp(prefix="rp_")) / "t.db"
    monkeypatch.setattr(DB, "DB_PATH", path)
    DB.init_db()
    mgr, clock = manager(500.0)
    monkeypatch.setattr(AR, "MANAGER", mgr)
    monkeypatch.setattr(AR, "_restored", False)
    AR.CONNS.clear()
    AR._CREATE_HITS.clear()
    app = FastAPI()
    app.include_router(AR.router)
    return app


def shared(app, request):
    """Tek olay döngüsü: bağlamsız TestClient'ta her WS ayrı döngüde koşar, iki WS arası yayın takılabilir."""
    c = TestClient(app)
    c.__enter__()
    request.addfinalizer(lambda: c.__exit__(None, None, None))
    return c


def recv_state(ws):
    while True:
        m = ws.receive_json()
        if m["t"] == "state":
            return m["room"]
        assert m["t"] != "error", m                  # hata sessizce yutulup test asılı kalmasın


def test_restart_simulation_over_http_and_websocket(api, monkeypatch, request):
    c = shared(api, request)
    r = c.post("/api/arcade/rooms", json={"game": "hl-race", "nickname": "Host"}).json()
    code, ht = r["code"], r["token"]
    gt = c.post(f"/api/arcade/rooms/{code}/join", json={"nickname": "Guest"}).json()["token"]
    with c.websocket_connect(f"/api/arcade/ws/{code}?token={ht}") as wh, c.websocket_connect(f"/api/arcade/ws/{code}?token={gt}") as wg:
        s = recv_state(wh)
        wg.send_json({"t": "ready", "v": True})
        while not (s["players"][1]["ready"] and s["players"][1]["connected"]):
            s = recv_state(wh)
        wh.send_json({"t": "start"})
        wh.send_json({"t": "action", "a": "answer", "side": "left"})
        while True:
            s = recv_state(wg)
            if s["state"] == "playing" and s["game_view"].get("answered") == ["p1"]:
                break
    # ── süreç ölür: bellekteki her şey gider, yalnız DB kalır ──
    with DB.get_conn() as conn:
        assert conn.execute("SELECT COUNT(*) FROM arcade_room_state WHERE code=?", (code,)).fetchone()[0] == 1
    mgr2, _ = manager(9e5)
    monkeypatch.setattr(AR, "MANAGER", mgr2)
    monkeypatch.setattr(AR, "_restored", False)
    AR.CONNS.clear()
    c2 = shared(api, request)
    info = c2.get(f"/api/arcade/rooms/{code}")                               # davet bağlantısı bile ilk istekte geri yükler
    assert info.status_code == 200 and info.json()["state"] == "playing"
    assert "token" not in info.text
    with c2.websocket_connect(f"/api/arcade/ws/{code}?token={gt}") as wg2:    # eski token hâlâ geçerli
        s = recv_state(wg2)
        assert s["state"] == "playing" and s["you"] == "p2" and s["game_view"]["answered"] == ["p1"]
        assert s["game_view"]["my_side"] is None                              # Guest henüz cevap vermedi, Host'unkini görmez
        wg2.send_json({"t": "action", "a": "answer", "side": "right"})
        while True:
            s = recv_state(wg2)
            if sorted(s["game_view"].get("answered", [])) == ["p1", "p2"] or s["state"] == "round_reveal":
                break
    assert any(p["pid"] == "p1" for p in s["players"])


def test_unrestorable_state_rows_are_dropped(api, monkeypatch):
    with DB.get_conn() as conn:
        conn.execute("INSERT INTO arcade_room_state(code, state_json, saved_at) VALUES ('BAD11', '{not json', ?)", (time.time(),))
        conn.execute("INSERT INTO arcade_room_state(code, state_json, saved_at) VALUES ('OLD11', ?, ?)",
                     (json.dumps({"v": 1}), time.time() - 99999))
    assert AR.restore_rooms() == 0
    with DB.get_conn() as conn:
        assert conn.execute("SELECT COUNT(*) FROM arcade_room_state").fetchone()[0] == 0


def test_removed_room_state_is_deleted(api, request):
    c = shared(api, request)
    r = c.post("/api/arcade/rooms", json={"game": "hl-race", "nickname": "Host"}).json()
    with DB.get_conn() as conn:
        assert conn.execute("SELECT COUNT(*) FROM arcade_room_state").fetchone()[0] == 1
    room = AR.MANAGER.get(r["code"])
    me = room.by_token(r["token"])
    AR.MANAGER.leave(room, me)                                                # son oyuncu lobiden ayrıldı → oda silinir
    AR._forget_removed()
    with DB.get_conn() as conn:
        assert conn.execute("SELECT COUNT(*) FROM arcade_room_state").fetchone()[0] == 0
