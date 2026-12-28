# -*- coding: utf-8 -*-
"""Games / M1 Chemistry Draft: yılan sırası, sıra/uygunluk kuralları, otomatik seçim (süre + bağlantısız), skor sızıntısı yok,
normalize sonuç yalnız draft bitince, WebSocket üzerinden uçtan uca."""

import sys
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

import api.arcade_rooms as AR  # noqa: E402
from src.arcade import draft as dr  # noqa: E402
from src.arcade import rooms as rm  # noqa: E402
from tests.test_arcade_chemistry import table  # noqa: E402


class Clock:
    t = 5000.0

    def __call__(self):
        return self.t


def source(seed):
    return table(80), None, "2010-11"


@pytest.fixture()
def env(monkeypatch):
    clock = Clock()
    clock.t = 5000.0
    drv = dr.ChemistryDraft(source)
    mgr = rm.Manager(clock=clock, drivers={"chemistry-draft": drv})
    monkeypatch.setattr(AR, "MANAGER", mgr)
    AR.CONNS.clear()
    AR._CREATE_HITS.clear()
    return mgr, clock


def started(mgr, n):
    room, host = mgr.create("chemistry-draft", "Host")
    ps = [host] + [mgr.join(room.code, f"G{i}")[1] for i in range(n - 1)]
    for p in ps:
        mgr.set_connected(room, p, True)
        if p is not host:
            mgr.handle(room, p, {"t": "ready"})
    mgr.handle(room, host, {"t": "start"})
    return room, ps


def pick(mgr, room, player, name=None):
    name = name or room.data["rows"][mgr.drivers["chemistry-draft"]._best_available(room)]["PLAYER_NAME"]
    mgr.handle(room, player, {"t": "action", "a": "pick", "name": name})


def test_snake_order():
    assert dr.snake_order(3, 3) == [0, 1, 2, 2, 1, 0, 0, 1, 2]
    assert dr.snake_order(2) == [0, 1, 1, 0, 0, 1, 1, 0, 0, 1]


def test_pool_size_turns_and_rules(env):
    mgr, _ = env
    room, ps = started(mgr, 3)
    v = mgr.view(room, ps[0])["game_view"]
    assert len(v["pool"]) == 3 * 5 + 4 and v["turn"] == ps[0].pid and v["total_picks"] == 15
    with pytest.raises(rm.RoomError) as e:
        pick(mgr, room, ps[1])
    assert e.value.code == "not_your_turn"
    with pytest.raises(rm.RoomError) as e:
        mgr.handle(room, ps[0], {"t": "action", "a": "pick", "name": "Nobody"})
    assert e.value.code == "unavailable"
    name = v["pool"][0]["name"]
    pick(mgr, room, ps[0], name)
    with pytest.raises(rm.RoomError) as e:                      # alınan oyuncu havuzdan çıktı
        pick(mgr, room, ps[1], name)
    assert e.value.code == "unavailable"
    assert name not in [p["name"] for p in mgr.view(room, ps[1])["game_view"]["pool"]]
    assert mgr.view(room, ps[2])["game_view"]["turn"] == ps[1].pid


def test_pool_view_has_no_scores_or_results_before_the_end(env):
    mgr, _ = env
    room, ps = started(mgr, 2)
    blob = repr(mgr.view(room, ps[1])["game_view"]).lower()
    assert "score" not in blob and "results" not in blob and ps[0].token not in repr(mgr.view(room, ps[1]))
    assert all(p["score"] == 0 for p in mgr.view(room, ps[1])["players"])


def test_timeout_and_disconnect_autopick_best_available(env):
    mgr, clock = env
    room, ps = started(mgr, 2)
    best = room.data["rows"][mgr.drivers["chemistry-draft"]._best_available(room)]["PLAYER_NAME"]
    clock.t += dr.TURN_SECONDS + 0.1
    assert room.code in mgr.tick()
    assert [p["name"] for p in mgr.view(room, ps[0])["game_view"]["teams"][ps[0].pid]] == [best]
    assert mgr.view(room, ps[0])["game_view"]["turn"] == ps[1].pid
    mgr.set_connected(room, ps[1], False)
    clock.t += 3.1
    mgr.tick()                                                   # sıradaki 3 sn'dir yok → otomatik
    assert len(mgr.view(room, ps[0])["game_view"]["teams"][ps[1].pid]) >= 1


@pytest.mark.parametrize("n", [2, 3, 4])
def test_full_draft_results_normalized_and_winner(env, n):
    mgr, clock = env
    room, ps = started(mgr, n)
    for _ in range(n * 5):
        turn = mgr.view(room, ps[0])["game_view"]["turn"]
        pick(mgr, room, next(p for p in ps if p.pid == turn))
    assert room.state == "round_reveal"
    for p in ps:
        res = mgr.view(room, p)["game_view"]["results"]
        assert set(res) == {q.pid for q in ps} and any(r["winner"] for r in res.values())
        assert all(0 <= r["pct"] <= 100 for r in res.values())
        assert all(len(t) == 5 for t in mgr.view(room, p)["game_view"]["teams"].values())
    raws = {pid: r["raw"] for pid, r in mgr.view(room, ps[0])["game_view"]["results"].items()}
    winners = {pid for pid, r in mgr.view(room, ps[0])["game_view"]["results"].items() if r["winner"]}
    assert winners == {pid for pid, v in raws.items() if v >= max(raws.values()) - 1e-9}
    assert max(p.score for p in room.players) == max(r["pct"] for r in mgr.view(room, ps[0])["game_view"]["results"].values())
    clock.t += dr.REVEAL_SECONDS + 1
    mgr.tick()
    assert room.state == "finished" and "results" in mgr.view(room, ps[0])["game_view"]


def test_ws_draft_end_to_end_no_early_results(env, request):
    mgr, clock = env
    app = FastAPI()
    app.include_router(AR.router)
    c = TestClient(app)
    c.__enter__()                                   # tek paylaşımlı olay döngüsü (bağlamsızda WS'ler ayrı döngüde, yayın takılabilir)
    request.addfinalizer(lambda: c.__exit__(None, None, None))
    r = c.post("/api/arcade/rooms", json={"game": "chemistry-draft", "nickname": "Host"}).json()
    g = c.post(f"/api/arcade/rooms/{r['code']}/join", json={"nickname": "Guest"}).json()

    def state(ws):
        while True:
            m = ws.receive_json()
            if m["t"] == "state":
                return m["room"]
            if m["t"] == "error":
                return m

    with c.websocket_connect(f"/api/arcade/ws/{r['code']}?token={r['token']}") as wh, \
            c.websocket_connect(f"/api/arcade/ws/{g['code']}?token={g['token']}") as wg:
        state(wh)
        wg.send_json({"t": "ready"})
        s = state(wh)
        while not (s["players"][1]["ready"] and s["players"][1]["connected"]):    # misafirin hazır olduğu görülmeden başlatma
            s = state(wh)
        wh.send_json({"t": "start"})
        socks = {"p1": wh, "p2": wg}
        s = state(wh)
        while s["state"] != "playing":
            s = state(wh)
        for k in range(10):
            gv = s["game_view"]
            assert gv["pick_no"] == k and "results" not in gv
            socks[gv["turn"]].send_json({"t": "action", "a": "pick", "name": gv["pool"][0]["name"]})
            s = state(wh)
            while s["state"] == "playing" and s["game_view"]["pick_no"] != k + 1:
                s = state(wh)
        assert s["state"] == "round_reveal" and set(s["game_view"]["results"]) == {"p1", "p2"}
