# -*- coding: utf-8 -*-
"""Games / M0 oda altyapısı: durum makinesi (sahte saatle), kapasite, hazır/başlat kuralları, yeniden bağlanma, host devri,
hız sınırı, boşta temizlik; WebSocket üzerinden gizli bilginin erken sızmaması."""

import signal
import sys
import threading
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

import api.arcade_rooms as AR  # noqa: E402
from src.arcade import rooms as rm  # noqa: E402

SECRET = "TOPSECRET-ANSWER-42"


class PickDriver(rm.Driver):
    """Test sürücüsü: herkes bir seçim yollar (gizli), hepsi gelince/süre dolunca açılır; 2 tur sonra biter."""

    def start(self, room, now):
        room.data = {"secret": SECRET, "picks": {}, "log": []}
        room.deadline = now + 10

    def action(self, room, player, msg, now):
        if room.state != "playing":
            raise rm.RoomError("Not accepting picks", "not_playing")
        if player.pid in room.data["picks"]:
            raise rm.RoomError("Already picked", "already_picked")
        room.data["picks"][player.pid] = str(msg.get("v"))
        if len(room.data["picks"]) == len(room.players):
            self._reveal(room, now)

    def _reveal(self, room, now):
        room.state = "round_reveal"
        room.data["log"].append(dict(room.data["picks"]))
        room.deadline = now + 3

    def tick(self, room, now):
        if room.deadline is None or now < room.deadline:
            return False
        if room.state == "playing":
            self._reveal(room, now)
        elif room.round_no >= 2:
            room.state, room.deadline = "finished", None
        else:
            room.round_no += 1
            room.state, room.deadline = "playing", now + 10
            room.data["picks"] = {}
        return True

    def view(self, room, player):
        mine = room.data["picks"].get(player.pid)
        out = {"picked": sorted(room.data["picks"]), "mine": mine}
        if room.state in ("round_reveal", "finished"):
            out["reveal"] = room.data["log"][-1]
            out["secret"] = room.data["secret"]
        return out


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


@pytest.fixture()
def env(monkeypatch):
    clock = Clock()
    mgr = rm.Manager(clock=clock, drivers={"chemistry-draft": PickDriver()})
    monkeypatch.setattr(AR, "MANAGER", mgr)
    AR.CONNS.clear()
    AR._CREATE_HITS.clear()
    return mgr, clock


def lobby(mgr, n=2, game="chemistry-draft"):
    room, host = mgr.create(game, "Host")
    ps = [host]
    for i in range(n - 1):
        _, p = mgr.join(room.code, f"Guest{i}")
        ps.append(p)
    for p in ps:
        mgr.set_connected(room, p, True)
    return room, ps


def test_create_join_caps_and_nicknames(env):
    mgr, _ = env
    room, host = mgr.create("chemistry-draft", "  Ali<script>  ")
    assert host.name == "Aliscript" and len(room.code) == rm.CODE_LEN
    _, p2 = mgr.join(room.code.lower(), "Aliscript")
    assert p2.name != host.name and p2.name.startswith("Aliscript")
    mgr.join(room.code, "")
    mgr.join(room.code, "x")
    with pytest.raises(rm.RoomError) as e:
        mgr.join(room.code, "Late")
    assert e.value.code == "room_full"
    with pytest.raises(rm.RoomError) as e:
        mgr.create("nope", "A")
    assert e.value.code == "unknown_game"
    with pytest.raises(rm.RoomError):
        mgr.join("ZZZZZ", "A")


def test_start_rules(env):
    mgr, _ = env
    room, (host, guest) = lobby(mgr, 2)
    with pytest.raises(rm.RoomError) as e:
        mgr.handle(room, guest, {"t": "start"})
    assert e.value.code == "not_host"
    with pytest.raises(rm.RoomError) as e:
        mgr.handle(room, host, {"t": "start"})
    assert e.value.code == "not_ready"
    mgr.handle(room, guest, {"t": "ready", "v": True})
    mgr.handle(room, host, {"t": "start"})
    assert room.state == "playing" and room.round_no == 1
    with pytest.raises(rm.RoomError) as e:
        mgr.join(room.code, "Late")
    assert e.value.code == "already_started"
    solo, (h,) = lobby(mgr, 1)
    with pytest.raises(rm.RoomError) as e:
        mgr.handle(solo, h, {"t": "start"})
    assert e.value.code == "not_enough_players"
    other, (oh, og) = lobby(mgr, 2, game="hl-race")      # sürücüsü henüz yok
    mgr.handle(other, og, {"t": "ready"})
    with pytest.raises(rm.RoomError) as e:
        mgr.handle(other, oh, {"t": "start"})
    assert e.value.code == "not_available"


def test_state_machine_with_server_timer(env):
    mgr, clock = env
    room, (a, b) = lobby(mgr, 2)
    mgr.handle(room, b, {"t": "ready"})
    mgr.handle(room, a, {"t": "start"})
    assert mgr.view(room, a)["ms_left"] == 10000
    mgr.handle(room, a, {"t": "action", "v": "x"})
    with pytest.raises(rm.RoomError) as e:
        mgr.handle(room, a, {"t": "action", "v": "y"})
    assert e.value.code == "already_picked"
    clock.t += 10.5                       # b hiç seçmedi: süre dolunca sunucu açar
    assert room.code in mgr.tick() and room.state == "round_reveal"
    clock.t += 3.1
    mgr.tick()
    assert room.state == "playing" and room.round_no == 2
    mgr.handle(room, a, {"t": "action", "v": "1"})
    mgr.handle(room, b, {"t": "action", "v": "2"})     # herkes seçti: süre beklemeden açılır
    assert room.state == "round_reveal"
    clock.t += 3.1
    mgr.tick()
    assert room.state == "finished" and room.finished_at is not None
    with pytest.raises(rm.RoomError):
        mgr.handle(room, a, {"t": "action", "v": "late"})
    clock.t += rm.FINISHED_KEEP_SECONDS + 1
    mgr.tick()
    assert room.code not in mgr.rooms


def test_views_do_not_leak_secrets_or_tokens(env):
    mgr, _ = env
    room, (a, b) = lobby(mgr, 2)
    mgr.handle(room, b, {"t": "ready"})
    mgr.handle(room, a, {"t": "start"})
    mgr.handle(room, a, {"t": "action", "v": "A-PICK"})
    vb = repr(mgr.view(room, b))
    assert "A-PICK" not in vb and SECRET not in vb                      # rakibin seçimi ve cevap yok
    assert a.token not in vb and b.token not in vb and a.token not in repr(mgr.view(room, a))
    mgr.handle(room, b, {"t": "action", "v": "B-PICK"})
    assert "A-PICK" in repr(mgr.view(room, b)) and SECRET in repr(mgr.view(room, b))   # açılınca herkese


def test_reconnect_keeps_seat_lobby_drop_and_host_handoff(env):
    mgr, clock = env
    room, (a, b, c) = lobby(mgr, 3)
    mgr.set_connected(room, a, False)                  # host düştü
    clock.t += 4
    mgr.tick()
    assert room.host_token == b.token                 # sıradaki bağlı oyuncuya devir
    clock.t += 30
    mgr.set_connected(room, a, True)                  # 60 sn içinde aynı token ile dönüş: koltuk duruyor
    assert room.by_token(a.token) is a and a.connected and room.host_token == b.token
    mgr.set_connected(room, c, False)
    clock.t += rm.RECONNECT_SECONDS + 1
    assert room.code in mgr.tick()
    assert room.by_token(c.token) is None             # süre doldu: lobiden düştü
    mgr.leave(room, a)
    assert [p.pid for p in room.players] == [b.pid]


def test_message_rate_limit_and_bad_messages(env):
    mgr, _ = env
    room, (a, b) = lobby(mgr, 2)
    with pytest.raises(rm.RoomError) as e:
        mgr.handle(room, a, {"x": 1})
    assert e.value.code == "bad_message"
    with pytest.raises(rm.RoomError) as e:
        mgr.handle(room, a, {"t": "nope"})
    assert e.value.code == "bad_message"
    for _ in range(rm.MSG_BURST):
        try:
            mgr.handle(room, a, {"t": "ping"})
        except rm.RoomError:
            break
    with pytest.raises(rm.RoomError) as e:
        mgr.handle(room, a, {"t": "ping"})
    assert e.value.code == "rate_limited"
    mgr.handle(room, b, {"t": "ping"})                # başka oyuncu etkilenmez


def test_idle_cleanup_and_room_cap(env, monkeypatch):
    mgr, clock = env
    room, _ = lobby(mgr, 2)
    clock.t += rm.IDLE_SECONDS + 1
    mgr.tick()
    assert room.code not in mgr.rooms
    monkeypatch.setattr(rm, "MAX_ROOMS", 3)
    for _ in range(3):
        mgr.create("chemistry-draft", "A")
    with pytest.raises(rm.RoomError) as e:
        mgr.create("chemistry-draft", "A")
    assert e.value.code == "server_full"


# ── WebSocket (TestClient) ──────────────────────────────────────────────────

WS_TEST_TIMEOUT = 30    # sn — takılan bir WS testi asılı kalmasın, düşsün (pytest-timeout bağımlılığı yok)


@pytest.fixture(autouse=True)
def _ws_watchdog():
    """Starlette TestClient WS receive() zaman aşımsız bloklar; SIGALRM ana iş parçacığındaki
    bloklayan bekleyişi keser. Tekrarlayan zamanlayıcı, `with` çıkışında da takılırsa tekrar vurur."""
    if not hasattr(signal, "SIGALRM") or threading.current_thread() is not threading.main_thread():
        yield
        return

    def boom(signum, frame):
        raise TimeoutError(f"WS testi {WS_TEST_TIMEOUT} sn içinde bitmedi (takıldı)")

    old = signal.signal(signal.SIGALRM, boom)
    signal.setitimer(signal.ITIMER_REAL, WS_TEST_TIMEOUT, 5)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old)

def _shared_client(app, request):
    """Testin süresince tek olay döngüsü (bkz. client fixture notu)."""
    c = TestClient(app)
    c.__enter__()
    request.addfinalizer(lambda: c.__exit__(None, None, None))
    return c


@pytest.fixture()
def client(env):
    app = FastAPI()
    app.include_router(AR.router)
    # `with` ŞART: bağlamsız TestClient her WS/istek için ayrı olay döngüsü açar; iki WS arasındaki yayın döngüler-arası kalır
    # ve alıcı uyanmayabilir (tam suitte aralıklı takılma buydu). Tek paylaşımlı döngü = üretimdeki gibi.
    with TestClient(app) as c:
        yield c


def recv_state(ws):
    while True:
        m = ws.receive_json()
        if m["t"] == "state":
            return m["room"]
        if m["t"] == "error":
            return m


def test_ws_lobby_to_reveal_without_early_leak(client):
    r = client.post("/api/arcade/rooms", json={"game": "chemistry-draft", "nickname": "Host"}).json()
    code, ht = r["code"], r["token"]
    j = client.post(f"/api/arcade/rooms/{code}/join", json={"nickname": "Guest"}).json()
    gt = j["token"]
    assert client.get(f"/api/arcade/rooms/{code}").json()["players"] == 2
    assert "token" not in client.get(f"/api/arcade/rooms/{code}").text
    with client.websocket_connect(f"/api/arcade/ws/{code}?token={ht}") as wh, \
            client.websocket_connect(f"/api/arcade/ws/{code}?token={gt}") as wg:
        s = recv_state(wh)
        assert s["is_host"] and s["state"] == "lobby"
        wg.send_json({"t": "ready", "v": True})
        while not (s["players"][1]["ready"] and s["players"][1]["connected"]):    # yarış olmasın: hazır görülünce başlat
            s = recv_state(wh)
        wh.send_json({"t": "start"})
        frames_g = []
        wh.send_json({"t": "action", "v": "HOST-PICK"})
        for _ in range(6):
            st = recv_state(wg)
            frames_g.append(repr(st))
            if st["state"] == "playing" and st["game_view"].get("picked") == ["p1"]:
                break
        joined = " ".join(frames_g)
        assert "HOST-PICK" not in joined and SECRET not in joined and ht not in joined
        wg.send_json({"t": "action", "v": "GUEST-PICK"})
        while True:
            st = recv_state(wh)
            if st["state"] == "round_reveal":
                break
        assert st["game_view"]["reveal"] == {"p1": "HOST-PICK", "p2": "GUEST-PICK"} and st["game_view"]["secret"] == SECRET


def test_ws_bad_token_and_errors_keep_socket_open(client):
    r = client.post("/api/arcade/rooms", json={"game": "chemistry-draft", "nickname": "Host"}).json()
    with client.websocket_connect(f"/api/arcade/ws/{r['code']}?token=nope") as ws:
        assert ws.receive_json()["code"] == "bad_token"
    with client.websocket_connect(f"/api/arcade/ws/{r['code']}?token={r['token']}") as ws:
        recv_state(ws)
        ws.send_json({"t": "start"})
        assert recv_state(ws)["code"] == "not_enough_players"
        ws.send_text("not json")
        assert recv_state(ws)["code"] == "bad_message"
        ws.send_json({"t": "ping"})                      # hâlâ canlı
        assert recv_state(ws)["state"] == "lobby"


def test_rest_errors_and_create_limit(client):
    assert client.post("/api/arcade/rooms", json={"game": "bogus"}).status_code == 422
    assert client.get("/api/arcade/rooms/NOPE1").status_code == 404
    assert client.post("/api/arcade/rooms/NOPE1/join", json={}).status_code == 404
    AR._CREATE_HITS.clear()
    codes = [client.post("/api/arcade/rooms", json={"game": "chemistry-draft"}).status_code for _ in range(AR.CREATE_LIMIT + 1)]
    assert codes[:AR.CREATE_LIMIT] == [200] * AR.CREATE_LIMIT and codes[-1] == 429


def test_ws_unaffected_by_http_rate_limit(env, monkeypatch, request):
    """/api HTTP hız sınırı (api.main middleware'i) WebSocket'e uygulanmaz."""
    import api.main as main
    mgr, _ = env
    room, host = mgr.create("chemistry-draft", "Host")
    c = _shared_client(main.app, request)
    for _ in range(main.RL_LIMIT + 5):
        c.get("/api/health")
    assert c.get("/api/health").status_code == 429
    with c.websocket_connect(f"/api/arcade/ws/{room.code}?token={host.token}") as ws:
        assert recv_state(ws)["state"] == "lobby"


@pytest.mark.skipif(not hasattr(signal, "SIGALRM"), reason="SIGALRM yok")
def test_ws_watchdog_breaks_a_stuck_receive(client):
    """Mesaj gelmeyecek bir receive() sonsuza dek beklemez: zamanlayıcı TimeoutError ile düşürür."""
    r = client.post("/api/arcade/rooms", json={"game": "chemistry-draft", "nickname": "Host"}).json()
    with pytest.raises(TimeoutError):
        with client.websocket_connect(f"/api/arcade/ws/{r['code']}?token={r['token']}") as ws:
            recv_state(ws)                              # lobi durumu
            signal.setitimer(signal.ITIMER_REAL, 1, 5)  # test için kısa süre
            ws.receive_json()                           # artık mesaj yok → bloklar → zamanlayıcı keser


def test_silent_heartbeat_client_is_marked_offline_without_waiting_for_tcp(env):
    """Kısa kopmada rozet için: kalp atışı (ping) atan ama susan oyuncu STALE_SECONDS sonra bağlantısız görünür; ping atmayanlar etkilenmez."""
    mgr, clock = env
    room, (host, guest) = lobby(mgr, 2)
    mgr.handle(room, host, {"t": "ping"})
    mgr.handle(room, guest, {"t": "ping"})
    clock.t += rm.STALE_SECONDS - 1
    mgr.handle(room, host, {"t": "ping"})                    # host canlı, guest sustu
    clock.t += 2
    assert room.code in mgr.tick() and host.connected and not guest.connected
    assert mgr.view(room, host)["players"][1]["connected"] is False
    mgr.set_connected(room, guest, True)                     # geri döndü (api: ilk mesajda)
    assert guest.connected
    plain_room, (a, b) = lobby(mgr, 2)                       # hiç ping atmayan istemci bayatlamaz (eski istemci/test)
    clock.t += rm.STALE_SECONDS * 3
    mgr.tick()
    assert a.connected and b.connected
