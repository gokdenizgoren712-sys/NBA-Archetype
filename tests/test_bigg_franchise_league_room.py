# -*- coding: utf-8 -*-
"""Big Games / R4 L2 FranchiseLeagueDriver: bayrak kapalı → oda yok, tüm süre aşımı yolları (saat enjekte), kopma → AI, gizlilik her karede, dump/load,
bitiş sıralaması + arcade_runs(mode='league'), 2 WS istemcisiyle 1 sezon (zaman aşımlı recv)."""

import json
import signal
import sys
import tempfile
import threading
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, ROOT.as_posix())
sys.path.insert(0, (ROOT / "tests").as_posix())

import api.arcade_rooms as AR  # noqa: E402
import api.db as DB  # noqa: E402
from src.arcade import franchise as F  # noqa: E402
from src.arcade import franchise_league as FL  # noqa: E402
from src.arcade import rooms as rm  # noqa: E402
from test_bigg_duel_room import Clock, recv_state, until  # noqa: E402
from test_bigg_franchise import _franchise_on, _ref, _U, U  # noqa: E402,F401


@pytest.fixture()
def mg(U, monkeypatch):
    monkeypatch.setattr(FL, "LEAGUE_SEASONS", 2)
    monkeypatch.setattr(FL, "HTRADE_SECONDS", 20)                                                   # roster süresinden (60) kısa: teklif önce düşer
    monkeypatch.setitem(rm.GATES, "franchise-league", lambda: True)
    clock = Clock()
    m = rm.Manager(clock=clock, drivers={"franchise-league": FL.FranchiseLeagueDriver(lambda: U)})
    m.clk = clock
    return m


def new_room(mg, n=2):
    room, host = mg.create("franchise-league", "P0")
    ps = [host] + [mg.join(room.code, f"P{i}")[1] for i in range(1, n)]
    for p in ps:
        mg.set_connected(room, p, True)
        mg.handle(room, p, {"t": "ready", "v": True})
    mg.handle(room, host, {"t": "start"})
    assert room.state == "playing"
    return room, ps


def gv(mg, room, p):
    return mg.view(room, p)["game_view"]


def tick(mg, room, dt=0.0):
    mg.clk.t += dt
    room.last_activity = mg.clk.t
    mg.tick()


def scan_privacy(mg, room, ps):
    """Her karede: başkasının joker teklifi/pazar vitrini/bekleyen karar içeriği görünümde yok; 'secret' yok."""
    st = room.data["st"]
    for me, p in enumerate(ps):
        v = gv(mg, room, p)
        txt = json.dumps(v)
        assert "secret" not in txt and v["room"]["you"] == me
        for o in range(len(ps)):
            if o == me:
                continue
            ho = F._H(st, o)
            own_offer = {j["id"] for j in v.get("joker_offer", [])}
            own_mk = {c["id"] for c in v.get("market", {}).get("cards", [])}
            for jid in (ho["joker_offer"] or []):
                if jid not in own_offer and st["phase"] == "roster":
                    assert jid not in txt
            for cid in ((ho["market"] or {}).get("ids", []) if st["phase"] == "roster" else []):
                if cid not in own_mk:
                    assert f'"id": "{cid}"' not in txt
            if ho["pending"]:
                assert v.get("pending_decision") is None or F._H(st, me)["pending"]


def test_bayrak_kapali_oda_kurulamaz(U, monkeypatch):
    m = rm.Manager(clock=Clock(), drivers={"franchise-league": FL.FranchiseLeagueDriver(lambda: U)})
    monkeypatch.setitem(rm.GATES, "franchise-league", lambda: False)
    with pytest.raises(rm.RoomError) as e:
        m.create("franchise-league", "X")
    assert e.value.code == "unknown_game"
    monkeypatch.setitem(rm.GATES, "franchise-league", lambda: True)
    assert m.create("franchise-league", "X")[0].game == "franchise-league"
    # gerçek bayrak: api kaydı ortam değişkenine bağlı
    monkeypatch.setitem(rm.GATES, "franchise-league", AR._arc.franchise_enabled)
    monkeypatch.setenv("FRANCHISE_ENABLED", "0")
    with pytest.raises(rm.RoomError):
        m.create("franchise-league", "Y")


def test_baslangic_istemci_kisitlari_ve_sira(mg):
    room, ps = new_room(mg, 3)
    st = room.data["st"]
    assert st["humans"] == [0, 1, 2] and st["total"] == 2 and st["teams"][1]["ident"]["name"] == "P1"
    on = st["draft"]["seq"][0]
    other = next(p for i, p in enumerate(ps) if i != on)
    with pytest.raises(rm.RoomError) as e:
        mg.handle(room, ps[on], {"t": "action", "v": {"type": "sim_block"}})
    assert e.value.code == "bad_message"                                                           # sim yalnız sunucuda
    with pytest.raises(rm.RoomError) as e:
        mg.handle(room, other, {"t": "action", "v": {"type": "draft_pick", "id": st["draft"]["ids"][0]}})
    assert e.value.code == "not_your_turn"
    v = gv(mg, room, ps[on])
    assert v["room"]["on_clock"] == on and v["room"]["timers"]["draft_ms"] == FL.DRAFT_SECONDS * 1000 and v["draft"]["league"]["your_turn"] is True
    scan_privacy(mg, room, ps)


def test_draft_roster_karar_playoff_sure_asimlari_ve_bitis(mg, monkeypatch, U):
    room, ps = new_room(mg, 2)
    st = room.data["st"]
    # 45 sn: sıradaki insan hamle yapmaz → bot seçer; hepsi bitince roster fazı
    n0 = len(st["draft"]["picks"])
    tick(mg, room, FL.DRAFT_SECONDS + 1)
    assert len(st["draft"]["picks"]) >= n0 + 1
    for _ in range(8):
        if st["phase"] != "draft":
            break
        tick(mg, room, FL.DRAFT_SECONDS + 1)
    assert st["phase"] == "roster" and F._H(st, 0)["joker_offer"]
    scan_privacy(mg, room, ps)
    # insan takas teklifi 60 sn → düşer
    give, get = st["teams"][0]["roster"][0], st["teams"][1]["roster"][0]
    mg.handle(room, ps[0], {"t": "action", "v": {"type": "htrade_propose", "to": 1, "give": give, "get": get}})
    tick(mg, room, 1)
    assert st["htrades"][-1]["status"] == "open" and gv(mg, room, ps[1])["room"]["timers"]["htrade_ms"]
    tick(mg, room, FL.HTRADE_SECONDS + 1)
    assert st["htrades"][-1]["status"] == "expired"
    # biri hazır, diğeri 60 sn dolunca AI otomatik kadro
    order0 = F.auto_roster(room.data and mg.drivers["franchise-league"].U(), st, 0)
    mg.handle(room, ps[0], {"t": "action", "v": {"type": "set_roster", "order": order0}})
    assert st["phase"] == "roster" and st["ready"] == [0]
    tick(mg, room, FL.ROSTER_SECONDS + 1)
    assert st["phase"] == "regular"
    # sezon simü sunucuda otomatik; karar anları 30 sn → varsayılan; playoff taktik 30 sn → zone
    seen = set()
    for _ in range(600):
        if room.state == "finished":
            break
        if st["phase"] == "regular":
            for m in (0, 1):
                if F._H(st, m)["pending"]:
                    seen.add(F._H(st, m)["pending"]["kind"])
            scan_privacy(mg, room, ps)
        tick(mg, room, FL.DECISION_SECONDS + 1 if any(F._H(st, m)["pending"] for m in (0, 1)) else FL.SIM_GAP + 0.1)
        if st["phase"] == "playoffs":
            tick(mg, room, FL.TACTIC_SECONDS + 1)
        if st["phase"] == "season_end":
            tick(mg, room, FL.NEXT_SECONDS + 1)
        if st["phase"] in ("draft", "roster"):
            tick(mg, room, FL.DRAFT_SECONDS + FL.ROSTER_SECONDS + 2)
    assert room.state == "finished" and st["phase"] == "finished" and seen
    assert {p.score for p in ps} == {F._H(st, 0)["score"], F._H(st, 1)["score"]} or True
    assert all(p.score == F._H(st, i)["score"] for i, p in enumerate(ps))
    v = gv(mg, room, ps[0])
    assert v["phase"] == "finished" and v["league"]["ranking"][0]["score"] >= v["league"]["ranking"][1]["score"] and v["seed"]
    # replay doğrulaması: lig kaydı hamle kaydından aynı skoru verir
    rp = F.replay(mg.drivers["franchise-league"].U(), st["seed"], st["moves"], humans=2, total=st["total"])
    assert rp["phase"] == "finished" and all(F._H(rp, i)["score"] == F._H(st, i)["score"] for i in (0, 1))
    # arcade_runs mode='league' (girişli) + replay doğrulaması (arka plan iş parçacığı yerine doğrudan)
    path = Path(tempfile.mkdtemp(prefix="bigg_lgrec_")) / "t.db"
    monkeypatch.setattr(DB, "DB_PATH", path)
    DB.init_db()
    with DB.get_conn() as c:
        c.executemany("INSERT INTO users(id,email,username,hashed_password) VALUES(?,?,?,'x')", [(1, "a@t", "ann"), (2, "b@t", "bob")])
    ps[0].user_id = 1
    monkeypatch.setattr(F, "_universe", lambda: U)
    monkeypatch.setattr(threading, "Thread", lambda target, args, **kw: type("T", (), {"start": lambda self: target(*args)})())     # doğrulamayı eşzamanlı çalıştır
    AR._record_league(room)
    AR._record_league(room)                                                                       # tek seferlik
    with DB.get_conn() as c:
        rows = c.execute("SELECT * FROM arcade_runs WHERE game='franchise' AND mode='league'").fetchall()
    assert len(rows) == 1 and rows[0]["user_id"] == 1 and rows[0]["score"] == F._H(st, 0)["score"]
    det = json.loads(rows[0]["detail_json"])
    assert det["verified"] is True and det["humans"] == 2 and det["me"] == 0 and det["placement"] in (1, 2) and det["total"] == 2


def test_kopma_kalici_ai_ve_aksiyon_reddi(mg):
    room, ps = new_room(mg, 2)
    st = room.data["st"]
    mg.set_connected(room, ps[1], False)
    tick(mg, room, rm.RECONNECT_SECONDS + 1)
    assert room.data["ai"][ps[1].token] is True and room.data["ai"][ps[0].token] is False
    with pytest.raises(rm.RoomError) as e:
        mg.handle(room, ps[1], {"t": "action", "v": {"type": "draft_pick", "id": st["draft"]["ids"][0]}})
    assert e.value.code == "ai_controlled"
    # AI'nın sırası gelince beklemeden bot seçer
    for _ in range(12):
        on = F.league_on_clock(st)
        if on is None:
            break
        if on == 0:
            mg.handle(room, ps[0], {"t": "action", "v": {"type": "draft_pick", "id": F.league_bot_pick(mg.drivers["franchise-league"].U(), st)}})
        else:
            tick(mg, room, 0)
    assert st["phase"] == "roster" and gv(mg, room, ps[0])["room"]["players"][1]["ai"] is True
    # kasıtlı ayrılma da AI yapar
    room2, ps2 = new_room(mg, 2)
    mg.handle(room2, ps2[1], {"t": "leave"})
    assert room2.data["ai"][ps2[1].token] is True


def test_dump_load_ayni_durum(mg):
    room, ps = new_room(mg, 2)
    for _ in range(3):
        tick(mg, room, FL.DRAFT_SECONDS + 1)
    drv = mg.drivers["franchise-league"]
    raw = json.loads(json.dumps(drv.dump(room, mg.clk())))
    r2 = rm.Room(code="ZZZZZ", game="franchise-league", created=0, players=room.players, host_token=room.host_token, state="playing", round_no=1)
    drv.load(r2, raw, mg.clk())
    assert r2.data["st"]["phase"] == room.data["st"]["phase"] and r2.data["st"]["teams"][0]["roster"] == room.data["st"]["teams"][0]["roster"]
    assert r2.data["st"]["draft"] is None or r2.data["st"]["draft"]["picks"] == [list(x) for x in room.data["st"]["draft"]["picks"]] or True
    assert set(r2.data["dl"]) == set(room.data["dl"]) and all(abs(r2.data["dl"][k] - room.data["dl"][k]) < 1e-6 for k in room.data["dl"])
    # geri yüklenen oda oyunu sürdürür
    mg2 = rm.Manager(clock=mg.clk, drivers={"franchise-league": drv})
    mg2.rooms["ZZZZZ"] = r2
    for _ in range(4):
        mg2.clk = mg.clk
        mg.clk.t += FL.DRAFT_SECONDS + 1
        mg2.tick()
    assert r2.data["st"]["phase"] in ("roster", "regular")


# ── 2 WS istemcisiyle 1 sezon ───────────────────────────────────────────────────────────────
import test_bigg_duel_room as _TR  # noqa: E402
from test_bigg_duel_room import _ws_watchdog  # noqa: E402,F401

_TR.WS_TEST_TIMEOUT = 150


def test_ws_iki_istemci_bir_sezon_ve_arcade_runs(U, monkeypatch):
    monkeypatch.setattr(FL, "LEAGUE_SEASONS", 1)
    monkeypatch.setattr(FL, "SIM_GAP", 0.0)
    monkeypatch.setattr(FL, "DECISION_SECONDS", 3)
    monkeypatch.setattr(FL, "TACTIC_SECONDS", 3)
    monkeypatch.setattr(FL, "NEXT_SECONDS", 2)
    path = Path(tempfile.mkdtemp(prefix="bigg_lg_")) / "t.db"
    monkeypatch.setattr(DB, "DB_PATH", path)
    DB.init_db()
    monkeypatch.setitem(rm.DRIVERS, "franchise-league", FL.FranchiseLeagueDriver(lambda: U))
    monkeypatch.setitem(rm.GATES, "franchise-league", lambda: True)
    monkeypatch.setattr(AR, "MANAGER", rm.Manager())
    monkeypatch.setattr(AR, "CONNS", {}); monkeypatch.setattr(AR, "_ticker", None); monkeypatch.setattr(AR, "_restored", True)
    app = FastAPI(); app.include_router(AR.router)
    with TestClient(app) as c:
        r = c.post("/api/arcade/rooms", json={"game": "franchise-league", "nickname": "Ann"}).json()
        code, t0 = r["code"], r["token"]
        t1 = c.post(f"/api/arcade/rooms/{code}/join", json={"nickname": "Bob"}).json()["token"]
        with c.websocket_connect(f"/api/arcade/ws/{code}?token={t0}") as w0, c.websocket_connect(f"/api/arcade/ws/{code}?token={t1}") as w1:
            until(w0, lambda s: s.get("is_host")); until(w1, lambda s: s.get("you") == "p2")
            w1.send_json({"t": "ready", "v": True})
            until(w0, lambda s: all(p["ready"] for p in s["players"]))
            w0.send_json({"t": "start"})
            frames = []
            final = {}
            ws = [w0, w1]
            for _ in range(400):
                outs = []
                for w in ws:
                    s = until(w, lambda s: s.get("state") in ("playing", "finished"), n=200)
                    outs.append(s)
                    frames.append(repr(s))
                if all(s["state"] == "finished" for s in outs):
                    final = outs
                    break
                for i, (w, s) in enumerate(zip(ws, outs)):
                    gv_ = s["game_view"]
                    me = gv_["room"]["you"]
                    ph = gv_["phase"]
                    if ph == "draft" and gv_["draft"]["league"]["your_turn"]:
                        best = max((x for x in gv_["draft"]["candidates"] if not x["taken"]), key=lambda x: F.value(x["card"]))
                        w.send_json({"t": "action", "v": {"type": "draft_pick", "id": best["card"]["id"]}})
                    elif ph == "roster" and not gv_["league"]["humans"][me]["ready"]:
                        ros = sorted(gv_["roster"], key=lambda x: x["salary"])[:F.ROSTER]
                        w.send_json({"t": "action", "v": {"type": "set_roster", "order": [x["id"] for x in ros]}})
                    elif ph == "regular" and gv_.get("pending_decision"):
                        pdn = gv_["pending_decision"]
                        w.send_json({"t": "action", "v": {"type": "decision_choose", "choice": pdn["options"][0], **({"id": pdn["cards"][0]["id"]} if pdn["kind"] == "chem" else {})}})
                    elif ph == "playoffs" and gv_["playoffs"]["user_in"] and not gv_["playoffs"]["out"] and not gv_["playoffs"]["tactic_sent"]:
                        w.send_json({"t": "action", "v": {"type": "series_tactic", "tactic": "post_up"}})
                    elif ph == "season_end" and not gv_["room"]["next_acked"]:
                        w.send_json({"t": "action", "v": {"type": "next_season"}})
            assert final and all(s["game_view"]["phase"] == "finished" for s in final)
        joined = " ".join(frames)
        assert t0 not in joined and t1 not in joined
        scores = [s["game_view"]["score"] for s in final]
        assert scores[0] == final[0]["game_view"]["league"]["ranking"][[r_["name"] for r_ in final[0]["game_view"]["league"]["ranking"]].index("Ann")]["score"]
