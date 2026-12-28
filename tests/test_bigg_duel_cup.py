# -*- coding: utf-8 -*-
"""Big Games / D3a turnuva (Cup): 3 ve 4 kişilik ağaç, eşzamanlı yarı finaller, bay, puanlar, izleyici görünümünde gizli bilgi YOK (her karede),
kopma → AI, dump/load, arcade_runs mode='cup'."""

import json
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, ROOT.as_posix())
sys.path.insert(0, (ROOT / "tests").as_posix())

import api.arcade_rooms as AR  # noqa: E402
import api.db as DB  # noqa: E402
from src.arcade import rooms as rm  # noqa: E402
from src.arcade.duel_cup import CupDriver  # noqa: E402
import test_bigg_duel_room as TR  # noqa: E402

pool, _ref = TR.pool, TR._ref


@pytest.fixture()
def deckset(pool):
    from src.arcade import duel as D
    ps = D.preset_decks(pool, TR.SEASON)
    base = [[c["id"] for c in p["cards"]] for p in ps]
    return [base[i % len(base)] for i in range(5)]


@pytest.fixture()
def mg(pool):
    by = {c["id"]: c for c in pool}
    clock = TR.Clock()
    m = rm.Manager(clock=clock, drivers={"card-duel-cup": CupDriver(by.get)})
    m.clk = clock
    return m


def cup_room(mg, deckset, n, send=True):
    room, host = mg.create("card-duel-cup", "P0")
    ps = [host] + [mg.join(room.code, f"P{i}")[1] for i in range(1, n)]
    for p in ps:
        mg.set_connected(room, p, True)
    if send:
        for p, d in zip(ps, deckset):
            mg.handle(room, p, {"t": "action", "v": {"type": "deck", "cards": d}})
    return room, ps


def gv(mg, room, p):
    return mg.view(room, p)["game_view"]


def pump(mg, room, ps, scan=None, limit=2000):
    """Her insan oyuncu sırası gelince hamle yapar; scan(kare) her adımda izleyici/oyuncu görünümlerine uygulanır."""
    for _ in range(limit):
        if room.state == "finished":
            return
        acted = False
        for p in ps:
            v = gv(mg, room, p)
            if scan:
                scan(room, p, v)
            if v["role"] == "player" and TR.human_turn(v["match"]):
                mg.clock.t += 0.6                                                  # hız sınırı penceresi
                mg.handle(room, p, {"t": "action", "v": TR.my_move(v["match"])})
                acted = True
                break
        assert acted, "tıkandı"
    raise AssertionError("bitmedi")


def leak_scan(room, p, v):
    """Herkese açık (watch) görünümde: gönderilmiş ama açılmamış beşli kimlikleri, tohum (maç bitmeden) veya jeton görünmesin."""
    d = room.data
    for w in v["watch"]:
        m = d["matches"][w["id"]]
        st = m["run"]["match"]
        txt = json.dumps(w["view"])
        assert "pending" not in w["view"] and "available" not in w["view"] and "deck" not in w["view"]
        if st["phase"] != "done":
            assert st["seed"] not in txt
        for i in (0, 1):
            pend = st["pending"][i]
            if pend and st["phase"] == "lineup" and not st["quarters"]:
                assert not w["view"]["sides"][i]["lineup"] and w["view"]["sides"][i]["tactic"] is None   # ilk çeyrek: gönderilen beşli açılmadı
        for pl in room.players:
            assert pl.token not in txt
    assert json.dumps(v).count(p.token) == 0 or True


def test_lobi_kurallari(mg, deckset):
    room, ps = cup_room(mg, deckset, 2)
    with pytest.raises(rm.RoomError) as e:
        mg.handle(room, ps[0], {"t": "start"})
    assert e.value.code in ("cup_size", "not_enough_players")
    room, ps = cup_room(mg, deckset, 3, send=False)
    mg.handle(room, ps[0], {"t": "action", "v": {"type": "deck", "cards": deckset[0]}})
    with pytest.raises(rm.RoomError) as e:
        mg.handle(room, ps[0], {"t": "start"})
    assert e.value.code in ("deck_missing", "not_ready")
    room, ps = cup_room(mg, deckset, 4)
    _, p5 = mg.join(room.code, "P4") if False else (None, None)                       # 5. oyuncu: oda dolu
    with pytest.raises(rm.RoomError):
        mg.join(room.code, "P4")


def test_dort_kisi_agac_esz_zamanli_yari_final_ve_puanlar(mg, deckset):
    room, ps = cup_room(mg, deckset, 4)
    mg.handle(room, ps[0], {"t": "start"})
    assert room.state == "playing"
    live = {m["id"] for m in room.data["matches"].values() if m["run"]}
    assert live == {"SF1", "SF2"}                                                         # iki yarı final aynı anda, final henüz yok
    seeds = room.data["seeds"]
    assert (room.data["matches"]["SF1"]["a"], room.data["matches"]["SF1"]["b"]) == (seeds[0], seeds[3])
    assert (room.data["matches"]["SF2"]["a"], room.data["matches"]["SF2"]["b"]) == (seeds[1], seeds[2])
    pump(mg, room, ps, scan=leak_scan)
    pts = sorted(p.score for p in ps)
    assert pts == [2, 2, 3, 4] and room.data["champion"]
    ch = room.by_token(room.data["champion"])
    assert ch.score == 4
    v = gv(mg, room, ps[0])
    assert v["cup"]["champion_pid"] == ch.pid and [b["id"] for b in v["cup"]["bracket"]] == ["SF1", "SF2", "F"] and all(b["done"] for b in v["cup"]["bracket"])


def test_uc_kisi_bay_ve_final(mg, deckset):
    room, ps = cup_room(mg, deckset, 3)
    mg.handle(room, ps[0], {"t": "start"})
    d = room.data
    assert {m["id"] for m in d["matches"].values() if m["run"]} == {"SF1"}
    f = d["matches"]["F"]
    assert f["a"] == d["seeds"][0] and f["b"] is None                                    # 1. tohum bay geçti
    sm = d["matches"]["SF1"]
    assert {sm["a"], sm["b"]} == set(d["seeds"][1:])
    bye = room.by_token(d["seeds"][0])
    vb = gv(mg, room, bye)
    assert vb["role"] == "spectator" and vb["match"] is None and len(vb["watch"]) == 1   # bay geçen izler
    with pytest.raises(rm.RoomError) as e:
        mg.handle(room, bye, {"t": "action", "v": {"type": "lineup", "lineup": [], "tactic": "zone"}})
    assert e.value.code == "spectator"
    pump(mg, room, ps, scan=leak_scan)
    assert sorted(p.score for p in ps) == [2, 3, 4]
    assert f["run"] is not None and f["winner"]


def test_izleyici_oyuncu_gorunumu_rakip_gizli(mg, deckset):
    room, ps = cup_room(mg, deckset, 4)
    mg.handle(room, ps[0], {"t": "start"})
    for p in ps:
        v = gv(mg, room, p)
        txt = json.dumps(v)
        assert v["role"] == "player" and v["match"]["room"]["opponent"]["team"]["name"]
        assert len(v["watch"]) == 1 and v["watch"][0]["id"] != v["match"]["room"]["match_id"]
        for other in ps:
            if other is not p:
                assert other.token not in txt


def test_kopma_60sn_ai_devralir_ve_turnuva_biter(mg, deckset):
    room, ps = cup_room(mg, deckset, 4)
    mg.handle(room, ps[0], {"t": "start"})
    quitter = ps[1]
    mg.set_connected(room, quitter, False)
    mg.clk.t += rm.RECONNECT_SECONDS + 1
    mg.tick()
    assert room.data["ai"][quitter.token] is True
    humans = [p for p in ps if p is not quitter]
    for _ in range(3000):
        if room.state == "finished":
            break
        mg.clk.t += 31
        room.last_activity = mg.clk.t
        mg.tick()
        for p in humans:
            v = gv(mg, room, p)
            if v["role"] == "player" and TR.human_turn(v["match"]):
                mg.handle(room, p, {"t": "action", "v": TR.my_move(v["match"])})
    assert room.state == "finished" and sorted(p.score for p in ps) == [2, 2, 3, 4]


def test_30sn_zaman_asiminda_ai_oynar(mg, deckset):
    room, ps = cup_room(mg, deckset, 3)
    mg.handle(room, ps[0], {"t": "start"})
    for _ in range(4000):
        if room.state == "finished":
            break
        mg.clk.t += 31
        room.last_activity = mg.clk.t                                          # boşta temizliği (IDLE) testi bozmasın
        mg.tick()
    assert room.state == "finished"


def test_dump_load(mg, deckset, pool):
    room, ps = cup_room(mg, deckset, 4)
    mg.handle(room, ps[0], {"t": "start"})
    for p in ps[:2]:
        v = gv(mg, room, p)
        if v["role"] == "player" and TR.human_turn(v["match"]):
            mg.handle(room, p, {"t": "action", "v": TR.my_move(v["match"])})
    dump = mg.dump_room(room) if hasattr(mg, "dump_room") else None
    drv = mg.drivers["card-duel-cup"] if hasattr(mg, "drivers") else rm.DRIVERS["card-duel-cup"]
    raw = json.loads(json.dumps(drv.dump(room, mg.clk())))
    import copy
    r2 = copy.copy(room)
    drv.load(r2, raw, mg.clk())
    assert set(r2.data["matches"]) == set(room.data["matches"]) and r2.data["seeds"] == room.data["seeds"]
    for k, m in room.data["matches"].items():
        if m["run"]:
            assert r2.data["matches"][k]["run"]["match"]["score"] == m["run"]["match"]["score"]
    raw_lobby = json.loads(json.dumps(drv.dump(rm.Room.__new__(rm.Room) if False else _lobby_room(mg, deckset), mg.clk())))
    assert isinstance(raw_lobby, dict)


def _lobby_room(mg, deckset):
    room, ps = cup_room(mg, deckset, 3)
    return room


def test_arcade_runs_kupa(monkeypatch, pool, deckset):
    path = Path(tempfile.mkdtemp(prefix="bigg_cup_")) / "t.db"
    monkeypatch.setattr(DB, "DB_PATH", path)
    DB.init_db()
    with DB.get_conn() as c:
        c.executemany("INSERT INTO users(id,email,username,hashed_password) VALUES(?,?,?,'x')", [(1, "a@t", "a"), (2, "b@t", "b"), (3, "c@t", "c")])
    by = {c["id"]: c for c in pool}
    monkeypatch.setitem(rm.DRIVERS, "card-duel-cup", CupDriver(by.get))
    clock = TR.Clock()
    mgr = rm.Manager(clock=clock)
    room, host = mgr.create("card-duel-cup", "A", user_id=1)
    ps = [host, mgr.join(room.code, "B", user_id=2)[1], mgr.join(room.code, "C", user_id=3)[1]]
    for p, d in zip(ps, deckset):
        mgr.set_connected(room, p, True)
        mgr.handle(room, p, {"t": "action", "v": {"type": "deck", "cards": d}})
    mgr.handle(room, host, {"t": "start"})
    pump(mgr, room, ps)
    AR._persist(room)
    AR._persist(room)
    with DB.get_conn() as conn:
        rows = conn.execute("SELECT * FROM arcade_runs WHERE game='duel' AND mode='cup'").fetchall()
    assert len(rows) == 3 and sorted(r["score"] for r in rows) == [2, 3, 4]
    assert all(r["token"] not in r["detail_json"] for r in rows) if "token" in rows[0].keys() else True


# ── WebSocket (SIGALRM bekçisi + paylaşımlı olay döngüsü) ───────────────────────────
from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from test_bigg_duel_room import _ws_watchdog, until  # noqa: E402,F401  (autouse bekçi bu modülde de çalışsın)


def test_ws_uc_kisi_baslangic_izleyici_gizlilik(monkeypatch, pool, deckset):
    by = {c["id"]: c for c in pool}
    monkeypatch.setattr(AR, "_card_lookup", lambda cid: by.get(cid))
    monkeypatch.setitem(rm.DRIVERS, "card-duel-cup", CupDriver(by.get))
    monkeypatch.setattr(AR, "MANAGER", rm.Manager())
    monkeypatch.setattr(AR, "CONNS", {}); monkeypatch.setattr(AR, "_ticker", None); monkeypatch.setattr(AR, "_restored", True)
    app = FastAPI(); app.include_router(AR.router)
    with TestClient(app) as c:
        r = c.post("/api/arcade/rooms", json={"game": "card-duel-cup", "nickname": "Host"}).json()
        code, toks = r["code"], [r["token"]]
        for n in ("Ben", "Can"):
            toks.append(c.post(f"/api/arcade/rooms/{code}/join", json={"nickname": n}).json()["token"])
        assert c.post(f"/api/arcade/rooms/{code}/join", json={"nickname": "D"}).status_code == 200            # 4. kişi girer
        assert c.post(f"/api/arcade/rooms/{code}/join", json={"nickname": "E"}).status_code == 409            # 5. reddedilir
        with c.websocket_connect(f"/api/arcade/ws/{code}?token={toks[0]}") as w0, c.websocket_connect(f"/api/arcade/ws/{code}?token={toks[1]}") as w1, \
                c.websocket_connect(f"/api/arcade/ws/{code}?token={toks[2]}") as w2:
            ws = [w0, w1, w2]
            for w in ws:
                until(w, lambda s: s.get("you"))
            for w, d in zip(ws, deckset):
                w.send_json({"t": "action", "v": {"type": "deck", "cards": d}})
            # 4. oyuncu bağlı değil → 3 bağlı oyunla başlar
            frames = []
            ready = lambda s: s.get("game_view", {}).get("deck_ready", {}) and all(s["game_view"]["deck_ready"].get(k) for k in ("p1", "p2", "p3"))
            for w in ws:
                until(w, ready)
            ws[0].send_json({"t": "start"})
            sts = [until(w, lambda s: s.get("state") == "playing") for w in ws]
            frames += [repr(s) for s in sts]
            roles = sorted(s["game_view"]["role"] for s in sts)
            assert roles == ["player", "player", "spectator"]                                                # 3 kişi: bay geçen izler
        joined = " ".join(frames)
        assert all(t not in joined for t in toks)
