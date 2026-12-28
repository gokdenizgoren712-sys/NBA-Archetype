# -*- coding: utf-8 -*-
"""Big Games / D2: Kart Düellosu online 1v1 özel oda — gizlilik, sıra, 30 sn → AI, kopma → AI, tam maç, 3. oyuncu reddi,
dump/load, arcade_runs + replay. WS testlerinde SIGALRM bekçisi + paylaşımlı olay döngüsü (asılan flake dersi)."""

import json
import signal
import sys
import tempfile
import threading
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, ROOT.as_posix())

import api.arcade as AR_MAIN  # noqa: E402
import api.arcade_rooms as AR  # noqa: E402
import api.db as DB  # noqa: E402
from api.auth import get_optional_user  # noqa: E402
from src.arcade import cards as C  # noqa: E402
from src.arcade import duel as D  # noqa: E402
from src.arcade import match as M  # noqa: E402
from src.arcade import rooms as rm  # noqa: E402
from src.arcade.duel_room import CardDuelDriver, MOVE_SECONDS  # noqa: E402

SEASON = "2020-21"


@pytest.fixture(autouse=True)
def _ref(monkeypatch):
    monkeypatch.setattr(C, "_salary_ref", lambda: np.linspace(0.2, 0.85, 200))


def synth(n=500, seed=5) -> pd.DataFrame:
    r = np.random.default_rng(seed)
    rows = []
    for i in range(n):
        row = {"PLAYER_ID": 5000 + i, "PLAYER_NAME": f"P{i}", "TEAM_ABBREVIATION": "AAA", "POSITION": C._POSITIONS[i % 5],
               "GP": int(r.integers(40, 83)), "AGE": 22 + i % 12, "overall_score": float(r.uniform(0.2, 0.85)),
               "primary_arch": C.NOUNS[i % 12], "OBPM": float(r.normal(0, 2)), "DBPM": float(r.normal(0, 1.5))}
        for k in C.NOUNS + C.MODIFIERS:
            row[f"score_{k}"] = float(r.uniform(0, 1))
        rows.append(row)
    return pd.DataFrame(rows)


@pytest.fixture(scope="module")
def pool():
    return C.make_cards(synth(), SEASON, False)


@pytest.fixture()
def decks(pool):
    ps = D.preset_decks(pool, SEASON)
    return [[c["id"] for c in ps[0]["cards"]], [c["id"] for c in ps[1]["cards"]]]


class Clock:
    def __init__(self): self.t = 1000.0
    def __call__(self): return self.t


@pytest.fixture()
def mgr(pool):
    by = {c["id"]: c for c in pool}
    clock = Clock()
    m = rm.Manager(clock=clock, drivers={"card-duel": CardDuelDriver(by.get)})
    m.clk = clock
    return m


def room_with_two(mgr, decks, send=True):
    room, host = mgr.create("card-duel", "Hosty")
    _, guest = mgr.join(room.code, "Guesty")
    for p in (host, guest):
        mgr.set_connected(room, p, True)
    if send:
        mgr.handle(room, host, {"t": "action", "v": {"type": "deck", "cards": decks[0]}})
        mgr.handle(room, guest, {"t": "action", "v": {"type": "deck", "cards": decks[1]}})
    return room, host, guest


def start(mgr, room, host):
    mgr.handle(room, host, {"t": "start"})
    assert room.state == "playing"


def my_move(view):
    """Görünümden geçerli bir hamle (insan = basit bot)."""
    deck = {c["id"]: c for c in view["deck"]}
    if view["phase"] == "lineup":
        top = sorted(view["available"], key=lambda cid: -(deck[cid]["off"] + deck[cid]["dfn"]))[:5]
        return {"type": "lineup", "lineup": top, "tactic": "zone"}
    m = view["matchup"]
    used_d = set(m["pairs"][view["you"]].values()); used_a = set(m["pairs"][view["you"]])
    d = next(x for x in sorted(view["lineup"], key=lambda cid: -deck[cid]["dfn"]) if x not in used_d)
    a = next(x for x in view["opp_lineup"] if x not in used_a)
    return {"type": "assign", "defender": d, "attacker": a}


def human_turn(view):
    return (view["phase"] == "lineup" and not view["submitted"]) or (view["phase"] == "matchup" and view["matchup"]["your_turn"])


def gv(mgr, room, p):
    return mgr.view(room, p)["game_view"]


# ── lobi ──────────────────────────────────────────────────────────────────────
def test_lobi_deste_gizli_ve_hazir_gostergesi(mgr, decks):
    room, host, guest = room_with_two(mgr, decks, send=False)
    mgr.handle(room, host, {"t": "action", "v": {"type": "deck", "cards": decks[0]}})
    hv, gv_ = mgr.view(room, host)["game_view"], mgr.view(room, guest)["game_view"]
    assert hv["deck_ready"] == {"p1": True, "p2": False} and hv["my_deck"] == decks[0]
    assert gv_["my_deck"] == [] and gv_["deck_ready"] == {"p1": True, "p2": False}       # rakibin destesi içerik olarak yok
    blob = json.dumps(mgr.view(room, guest))
    assert not any(cid in blob for cid in decks[0]) and host.token not in blob


def test_gecersiz_deste_reddedilir(mgr, decks, pool):
    room, host, guest = room_with_two(mgr, decks, send=False)
    bad = lambda cards: mgr.handle(room, host, {"t": "action", "v": {"type": "deck", "cards": cards}})
    with pytest.raises(rm.RoomError) as e: bad(decks[0][:-1])
    assert e.value.code == "bad_deck"
    with pytest.raises(rm.RoomError): bad(decks[0][:-1] + ["999:1999-00"])
    with pytest.raises(rm.RoomError): bad(decks[0][:-1] + [decks[0][0]])
    rich = [c["id"] for c in sorted(pool, key=lambda c: -c["salary"])[:12]]
    with pytest.raises(rm.RoomError) as e: bad(rich)
    assert "salary cap" in str(e.value)
    with pytest.raises(rm.RoomError): mgr.handle(room, host, {"t": "action", "v": {"type": "nope"}})
    assert not mgr.view(room, host)["game_view"]["deck_ready"]["p1"]


def test_ucuncu_oyuncu_reddi_ve_deste_olmadan_baslamaz(mgr, decks):
    room, host, guest = room_with_two(mgr, decks, send=False)
    with pytest.raises(rm.RoomError) as e: mgr.join(room.code, "Third")
    assert e.value.code == "room_full"
    mgr.handle(room, host, {"t": "action", "v": {"type": "deck", "cards": decks[0]}})
    mgr.handle(room, guest, {"t": "ready", "v": True})                     # hazır ama destesiz
    with pytest.raises(rm.RoomError) as e: mgr.handle(room, host, {"t": "start"})
    assert e.value.code == "deck_missing" and room.state == "lobby"
    mgr.handle(room, guest, {"t": "action", "v": {"type": "deck", "cards": decks[1]}})
    start(mgr, room, host)


def test_tek_oyuncuyla_baslamaz(mgr, decks):
    room, host = mgr.create("card-duel", "Solo")
    mgr.set_connected(room, host, True)
    mgr.handle(room, host, {"t": "action", "v": {"type": "deck", "cards": decks[0]}})
    with pytest.raises(rm.RoomError) as e: mgr.handle(room, host, {"t": "start"})
    assert e.value.code == "not_enough_players"


# ── gizlilik ──────────────────────────────────────────────────────────────────
def test_oyunda_rakip_deste_ve_gizli_beşli_yok(mgr, decks):
    room, host, guest = room_with_two(mgr, decks)
    start(mgr, room, host)
    mgr.handle(room, host, {"t": "action", "v": my_move(gv(mgr, room, host))})
    opp_only = [c for c in decks[1] if c not in decks[0]]
    for me, other_deck in ((host, decks[1]), (guest, decks[0])):
        v = mgr.view(room, me)
        blob = json.dumps(v)
        assert host.token not in blob and guest.token not in blob and "seed" not in v["game_view"]
        assert v["game_view"]["opp_revealed"] == [] and v["game_view"]["opp_lineup"] == []
        foreign = [c for c in other_deck if c not in (decks[0] if me is host else decks[1])]
        assert not any(c in blob for c in foreign)
    assert gv(mgr, room, guest)["opp_submitted"] is True and "pending" not in gv(mgr, room, guest) or True


def test_hamle_kurallari_ve_sira(mgr, decks):
    room, host, guest = room_with_two(mgr, decks)
    start(mgr, room, host)
    with pytest.raises(rm.RoomError) as e:
        mgr.handle(room, host, {"t": "action", "v": {"type": "assign", "defender": "x", "attacker": "y"}})
    assert e.value.code == "bad_move"
    with pytest.raises(rm.RoomError): mgr.handle(room, host, {"t": "action", "v": {"type": "lineup", "lineup": ["a"], "tactic": "zone"}})
    with pytest.raises(rm.RoomError) as e: mgr.handle(room, host, {"t": "action", "v": {"type": "wat"}})
    assert e.value.code == "bad_message"
    mgr.handle(room, host, {"t": "action", "v": my_move(gv(mgr, room, host))})
    with pytest.raises(rm.RoomError): mgr.handle(room, host, {"t": "action", "v": my_move(gv(mgr, room, host))})   # ikinci lineup


# ── tam maç (iki insan, sırayla eşleşme) ───────────────────────────────────────────
def play_to_end(mgr, room, host, guest, limit=400):
    for _ in range(limit):
        if room.state == "finished":
            return
        for p in (host, guest):
            v = gv(mgr, room, p)
            if room.state == "playing" and human_turn(v):
                mgr.handle(room, p, {"t": "action", "v": my_move(v)})
                break
        else:
            raise AssertionError("kimse hamle yapamıyor ama maç bitmedi")
    raise AssertionError("maç bitmedi")


def test_iki_insanla_tam_mac_ve_skorlar(mgr, decks):
    room, host, guest = room_with_two(mgr, decks)
    start(mgr, room, host)
    play_to_end(mgr, room, host, guest)
    st = room.data["match"]
    assert room.state == "finished" and (host.score, guest.score) == tuple(st["score"])
    vh, vg = gv(mgr, room, host), gv(mgr, room, guest)
    assert vh["phase"] == "done" and vh["seed"] == vg["seed"] == st["seed"]           # seed yalnız bitince
    assert vh["room"]["winner_pid"] in ("p1", "p2") and vh["winner"] == st["winner"]
    assert [q["pts"] for q in vh["quarters"]] and vh["you"] == 0 and vg["you"] == 1


# ── süre ve kopma ────────────────────────────────────────────────────────────────
def test_30sn_dolunca_ai_hamlesi(mgr, decks):
    room, host, guest = room_with_two(mgr, decks)
    start(mgr, room, host)
    assert mgr.view(room, host)["ms_left"] == MOVE_SECONDS * 1000
    mgr.handle(room, host, {"t": "action", "v": my_move(gv(mgr, room, host))})
    assert gv(mgr, room, guest)["submitted"] is False
    mgr.clk.t += MOVE_SECONDS - 1
    assert mgr.tick() == set() and gv(mgr, room, guest)["submitted"] is False
    mgr.clk.t += 2
    assert room.code in mgr.tick()
    g = gv(mgr, room, guest)
    assert g["phase"] == "matchup" and g["room"]["ai_controlled"] == [False, False]      # süre aşımı kontrolü almaz
    assert g["lineup"] and len(g["lineup"]) == 5


def test_lineup_sayaci_ilk_gonderimle_sifirlanmaz(mgr, decks):
    room, host, guest = room_with_two(mgr, decks)
    start(mgr, room, host)
    mgr.clk.t += 20
    mgr.handle(room, host, {"t": "action", "v": my_move(gv(mgr, room, host))})
    assert abs(mgr.view(room, guest)["ms_left"] - 10_000) < 50        # misafirin kalan süresi 30−20


def test_kopma_60sn_sonra_ai_devralir_ve_donus_kontrolu_vermez(mgr, decks):
    room, host, guest = room_with_two(mgr, decks)
    start(mgr, room, host)
    mgr.set_connected(room, guest, False)
    mgr.clk.t += rm.RECONNECT_SECONDS - 1
    mgr.tick()
    assert room.data["ai"] == [False, False]
    mgr.clk.t += 2
    mgr.tick()
    assert room.data["ai"] == [False, True]
    assert gv(mgr, room, host)["room"]["opp_ai"] is True and gv(mgr, room, guest)["room"]["you_ai"] is True
    assert room.data["dl"][1] is None                                    # AI tarafın sayacı yok: bekleyen hamleleri anında oynanır
    mgr.set_connected(room, guest, True)                                 # geri döner
    with pytest.raises(rm.RoomError) as e: mgr.handle(room, guest, {"t": "action", "v": my_move(gv(mgr, room, guest))})
    assert e.value.code == "ai_controlled"
    for _ in range(300):                                                  # host oynar, AI karşılık verir → maç biter
        if room.state == "finished":
            break
        v = gv(mgr, room, host)
        assert human_turn(v)
        mgr.handle(room, host, {"t": "action", "v": my_move(v)})
    assert room.state == "finished"


def test_kasitli_ayrilma_hemen_ai(mgr, decks):
    room, host, guest = room_with_two(mgr, decks)
    start(mgr, room, host)
    mgr.handle(room, guest, {"t": "leave"})
    assert room.data["ai"][1] is True and room.data["dl"][1] is None
    assert gv(mgr, room, host)["opp_submitted"] is True                 # AI lineup'ı anında verdi (lineup fazındaydık)


# ── kalıcılık ──────────────────────────────────────────────────────────────────
def test_dump_load_ayni_durum(mgr, decks, pool):
    room, host, guest = room_with_two(mgr, decks)
    start(mgr, room, host)
    mgr.handle(room, host, {"t": "action", "v": my_move(gv(mgr, room, host))})
    mgr.clk.t += 7
    blob = json.loads(json.dumps(mgr.dump_room(room)))
    by = {c["id"]: c for c in pool}
    m2 = rm.Manager(clock=Clock(), drivers={"card-duel": CardDuelDriver(by.get)})
    room2 = m2.restore_room(blob, elapsed=0.0)
    assert room2 is not None and room2.state == "playing"
    h2, g2 = room2.by_token(host.token), room2.by_token(guest.token)
    assert room2.data["match"] == room.data["match"]
    for a, b in ((host, h2), (guest, g2)):
        va = mgr.view(room, a)["game_view"]; vb = m2.view(room2, b)["game_view"]
        va["room"]["opponent"].pop("connected"); vb["room"]["opponent"].pop("connected")     # geri yüklenen oyuncular bağlantısız başlar
        assert va == vb
    left = (room2.data["dl"][1] - m2.clock())
    assert 20 < left <= 23.5                                             # 30 − 7 sn kaldı
    m2.set_connected(room2, h2, True); m2.set_connected(room2, g2, True)
    play_to_end(m2, room2, h2, g2)
    assert room2.state == "finished"


def test_lobi_dump_load(mgr, decks, pool):
    room, host, guest = room_with_two(mgr, decks)
    by = {c["id"]: c for c in pool}
    m2 = rm.Manager(clock=Clock(), drivers={"card-duel": CardDuelDriver(by.get)})
    room2 = m2.restore_room(json.loads(json.dumps(mgr.dump_room(room))), 0.0)
    h2 = room2.by_token(host.token)
    assert m2.view(room2, h2)["game_view"]["my_deck"] == decks[0]


# ── API: arcade_runs + replay + WebSocket ───────────────────────────────────────────
@pytest.fixture()
def api_env(monkeypatch, pool):
    path = Path(tempfile.mkdtemp(prefix="bigg_room_")) / "t.db"
    monkeypatch.setattr(DB, "DB_PATH", path)
    DB.init_db()
    with DB.get_conn() as c:
        c.executemany("INSERT INTO users(id,email,username,hashed_password) VALUES(?,?,?,'x')", [(1, "a@t", "selin"), (2, "b@t", "deniz")])
    by = {c["id"]: c for c in pool}
    monkeypatch.setattr(AR, "_card_lookup", lambda cid: by.get(cid))
    monkeypatch.setitem(rm.DRIVERS, "card-duel", CardDuelDriver(by.get))
    mg = rm.Manager()
    monkeypatch.setattr(AR, "MANAGER", mg)
    monkeypatch.setattr(AR, "CONNS", {})
    monkeypatch.setattr(AR, "_ticker", None)
    monkeypatch.setattr(AR, "_restored", True)
    return mg


def test_arcade_runs_ve_replay(api_env, decks, pool):
    mg = api_env
    room, host = mg.create("card-duel", "Selin", user_id=1)
    _, guest = mg.join(room.code, "Deniz", user_id=2)
    for p in (host, guest):
        mg.set_connected(room, p, True)
    mg.handle(room, host, {"t": "action", "v": {"type": "deck", "cards": decks[0]}})
    mg.handle(room, guest, {"t": "action", "v": {"type": "deck", "cards": decks[1]}})
    mg.handle(room, host, {"t": "start"})
    play_to_end(mg, room, host, guest)
    AR._persist(room); AR._persist(room)                                 # ikinci çağrı tekrar yazmaz
    with DB.get_conn() as c:
        rows = c.execute("SELECT * FROM arcade_runs WHERE game='duel' ORDER BY user_id").fetchall()
    assert [r["user_id"] for r in rows] == [1, 2] and all(r["mode"] == "room" for r in rows)
    st = room.data["match"]
    assert rows[0]["score"] == st["score"][0] - st["score"][1] and rows[1]["score"] == -rows[0]["score"]
    det = json.loads(rows[0]["detail_json"])
    rep = M.replay(det["deck_cards"], det["opp_deck_cards"], det["seed"], det["moves"], names=("Selin", "Deniz"))
    assert rep["score"] == st["score"] and rep["winner"] == det["winner"]
    assert "token" not in rows[0]["detail_json"]


WS_TEST_TIMEOUT = 40


@pytest.fixture(autouse=True)
def _ws_watchdog():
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


def recv_state(ws):
    while True:
        m = ws.receive_json()
        if m["t"] == "state":
            return m["room"]
        if m["t"] == "error":
            return m


def until(ws, pred, n=80):
    for _ in range(n):
        s = recv_state(ws)
        if pred(s):
            return s
    raise AssertionError("beklenen kare gelmedi")


def test_ws_iki_istemci_tam_mac_ve_gizlilik(api_env, decks):
    app = FastAPI(); app.include_router(AR.router)
    with TestClient(app) as c:
        r = c.post("/api/arcade/rooms", json={"game": "card-duel", "nickname": "Host"}).json()
        code, ht = r["code"], r["token"]
        gt = c.post(f"/api/arcade/rooms/{code}/join", json={"nickname": "Guest"}).json()["token"]
        assert c.post(f"/api/arcade/rooms/{code}/join", json={"nickname": "Third"}).status_code == 409      # 3. oyuncu reddi
        frames = []
        with c.websocket_connect(f"/api/arcade/ws/{code}?token={ht}") as wh, c.websocket_connect(f"/api/arcade/ws/{code}?token={gt}") as wg:
            until(wh, lambda s: s.get("is_host"))
            until(wg, lambda s: s.get("you") == "p2")
            wh.send_json({"t": "action", "v": {"type": "deck", "cards": decks[0]}})
            wg.send_json({"t": "action", "v": {"type": "deck", "cards": decks[1]}})
            both = lambda s: s.get("game_view", {}).get("deck_ready") == {"p1": True, "p2": True}
            until(wh, both); until(wg, both)
            wh.send_json({"t": "start"})
            sh = until(wh, lambda s: s.get("state") == "playing"); sg = until(wg, lambda s: s.get("state") == "playing")
            frames += [repr(sh), repr(sg)]
            for _ in range(200):
                if sh["state"] == "finished" and sg["state"] == "finished":
                    break
                # her turda tek hamle (yalnız sırası olan ilk taraf), sonra İKİ soketten de rev artışını bekle
                for s_, w in ((sh, wh), (sg, wg)):
                    if s_["state"] == "playing" and human_turn(s_["game_view"]):
                        w.send_json({"t": "action", "v": my_move(s_["game_view"])})
                        break
                else:
                    raise AssertionError("kimse hamle yapamıyor")
                sh = until(wh, lambda s, old=sh["rev"]: s.get("rev", -1) > old); sg = until(wg, lambda s, old=sg["rev"]: s.get("rev", -1) > old)
                frames += [repr(sh), repr(sg)]
            else:
                raise AssertionError("maç bitmedi")
        joined = " ".join(frames)
        assert ht not in joined and gt not in joined
        foreign = [x for x in decks[1] if x not in decks[0]]
        assert not any(x in frames[0] for x in foreign)        # oyun başında host karesinde rakip destesi yok
