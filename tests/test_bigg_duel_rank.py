# -*- coding: utf-8 -*-
"""Big Games / D3a dereceli: Elo + K, mevsim anahtarı, kuyruk pencereleri (saat enjekte), eşleşmeden oda, tek seferlik Elo güncellemesi, API."""

import json
import sys
import tempfile
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, ROOT.as_posix())
sys.path.insert(0, (ROOT / "tests").as_posix())

import api.arcade_rooms as AR  # noqa: E402
import api.db as DB  # noqa: E402
from api.auth import get_current_user, get_optional_user  # noqa: E402
from src.arcade import duel_rank as R  # noqa: E402
from src.arcade import rooms as rm  # noqa: E402
from src.arcade.duel_room import CardDuelDriver  # noqa: E402
import test_bigg_duel_room as TR  # noqa: E402

pool, decks, _ref = TR.pool, TR.decks, TR._ref          # fixture'lar (autouse salary ref dahil)


# ── Elo ───────────────────────────────────────────────────────────────────────
def test_elo_esit_rating_ve_k():
    assert R.elo_update(1000, 1000, True, 0, 0) == (1024, 976)            # ilk 10 maç: K=48
    assert R.elo_update(1000, 1000, True, 10, 10) == (1016, 984)          # sonra K=32
    assert R.elo_update(1000, 1000, False, 10, 10) == (984, 1016)
    a, b = R.elo_update(1000, 1000, True, 3, 40)                           # her oyuncunun K'si kendi maç sayısına göre
    assert (a, b) == (1024, 984)
    for ra, rb in ((1200, 1000), (900, 1300), (1000, 1000)):
        for won in (True, False):
            na, nb = R.elo_update(ra, rb, won, 20, 20)
            assert abs((na - ra) + (nb - rb)) <= 1                        # sıfır toplamlı (yuvarlama payı)
            assert (na > ra) == won and (nb > rb) == (not won)             # beraberlik yok: kazanan artar, kaybeden azalır
    fav, dog = R.elo_update(1400, 1000, True, 20, 20)
    assert fav - 1400 < 6 < dog - 1000 + 100 and fav - 1400 < 16          # favori küçük kazanır
    up_fav, up_dog = R.elo_update(1000, 1400, True, 20, 20)
    assert up_fav - 1000 > 25                                              # sürpriz büyük kazanç
    assert R.k_for(9) == 48 and R.k_for(10) == 32 and abs(R.expected(1000, 1000) - 0.5) < 1e-9 and R.expected(1400, 1000) > 0.9


def test_mevsim_anahtari_takvim_ceyregi():
    assert [R.season_key(d) for d in ("2026-01-01", "2026-03-31", "2026-04-01", "2026-06-30", "2026-07-01", "2026-09-30", "2026-10-01", "2026-12-31")] == \
        ["2026Q1", "2026Q1", "2026Q2", "2026Q2", "2026Q3", "2026Q3", "2026Q4", "2026Q4"]
    assert R.season_key("2027-01-01") == "2027Q1" and len(R.season_key()) == 6


# ── kuyruk ────────────────────────────────────────────────────────────────────
def mm():
    c = TR.Clock()
    return R.Matchmaker(c), c


def test_kuyruk_pencereleri():
    q, c = mm()
    q.enqueue(1, 1000, "a", []); q.enqueue(2, 1080, "b", [])
    assert q.find_pairs() == [(1, 2)]                                     # ±100 içinde hemen
    q, c = mm()
    q.enqueue(1, 1000, "a", []); q.enqueue(2, 1200, "b", [])
    assert q.find_pairs() == []                                            # 200 fark > ±100
    c.t += 31
    assert q.find_pairs() == [(1, 2)]                                      # 30 sn sonra ±250
    q, c = mm()
    q.enqueue(1, 1000, "a", []); q.enqueue(2, 1400, "b", [])
    c.t += 31
    assert q.find_pairs() == []                                            # 400 > 250
    c.t += 30
    assert q.find_pairs() == [(1, 2)]                                      # 60 sn sonra herkes
    assert R.window(0) == 100 and R.window(29.9) == 100 and R.window(30) == 250 and R.window(59.9) == 250 and R.window(60) == float("inf")


def test_kuyruk_en_yakin_ve_en_uzun_bekleyen_once():
    q, c = mm()
    q.enqueue(1, 1000, "a", []); c.t += 5
    q.enqueue(2, 1090, "b", []); q.enqueue(3, 1010, "c", [])
    assert q.find_pairs() == [(1, 3)]                                      # 1 en uzun bekleyen: en yakın rakip 3 (fark 10), 2 açıkta
    q.set_match(1, {"code": "X"}); q.set_match(3, {"code": "X"})
    assert q.find_pairs() == []                                            # eşleşenler tekrar eşleşmez; tek kalan 2


def test_kuyruk_iptal_durum_ve_yeniden_giris():
    q, c = mm()
    q.enqueue(1, 1000, "a", ["d1"]); c.t += 20
    q.enqueue(1, 1005, "a", ["d2"])                                        # yeniden giriş: bekleme sıfırlanmaz, deste güncellenir
    assert q.status(1)["waited"] == 20 and q.q[1]["deck"] == ["d2"] and q.status(1)["window"] == 100
    c.t += 15
    assert q.status(1)["window"] == 250 and q.status(1)["status"] == "queued"
    assert q.cancel(1) is True and q.status(1) == {"status": "idle"} and q.cancel(1) is False
    q.enqueue(2, 1000, "b", []); q.set_match(2, {"code": "ZZ"})
    assert q.status(2) == {"status": "matched", "match": {"code": "ZZ"}} and q.cancel(2) is False
    c.t += R.MATCH_KEEP_SECONDS + 1
    assert q.status(2) == {"status": "idle"}                               # eşleşme bilgisi süre sonunda temizlenir


# ── API + oda + Elo ───────────────────────────────────────────────────────────
@pytest.fixture()
def env(monkeypatch, pool):
    path = Path(tempfile.mkdtemp(prefix="bigg_rank_")) / "t.db"
    monkeypatch.setattr(DB, "DB_PATH", path)
    DB.init_db()
    with DB.get_conn() as c:
        c.executemany("INSERT INTO users(id,email,username,hashed_password) VALUES(?,?,?,'x')", [(1, "a@t", "selin"), (2, "b@t", "deniz"), (3, "c@t", "ece")])
    by = {c["id"]: c for c in pool}
    monkeypatch.setattr(AR, "_card_lookup", lambda cid: by.get(cid))
    monkeypatch.setitem(rm.DRIVERS, "card-duel", CardDuelDriver(by.get))
    clock = TR.Clock()
    mg = rm.Manager(clock=clock)
    monkeypatch.setattr(AR, "MANAGER", mg)
    monkeypatch.setattr(AR, "MATCHMAKER", R.Matchmaker(clock))
    monkeypatch.setattr(AR, "CONNS", {}); monkeypatch.setattr(AR, "_ticker", None); monkeypatch.setattr(AR, "_restored", True)
    app = FastAPI(); app.include_router(AR.router)
    st = {"uid": 1}
    app.dependency_overrides[get_current_user] = lambda: {"sub": str(st["uid"])}
    app.dependency_overrides[get_optional_user] = lambda: {"sub": str(st["uid"])} if st["uid"] else None
    return TestClient(app), st, mg, clock


def test_api_giris_zorunlu_ve_deste_dogrulama(env, decks, monkeypatch):
    c, st, mg, clock = env
    app = FastAPI(); app.include_router(AR.router)                        # override'sız uygulama: giriş yok
    anon = TestClient(app)
    assert anon.post("/api/arcade/duel/ranked/queue", json={"deck": decks[0]}).status_code == 401
    assert anon.get("/api/arcade/duel/ranked/me").status_code == 401
    assert c.post("/api/arcade/duel/ranked/queue", json={"deck": decks[0][:-1]}).status_code == 422
    assert c.post("/api/arcade/duel/ranked/queue", json={"deck": decks[0][:-1] + ["9:1999-00"]}).status_code == 404
    assert c.post("/api/arcade/duel/ranked/queue", json={"deck": decks[0][:-1] + [decks[0][0]]}).status_code == 400
    assert c.get("/api/arcade/duel/ranked/leaderboard").json()["entries"] == []                      # herkese açık


def play_room(mg, room, steps=400):
    for _ in range(steps):
        if room.state == "finished":
            return
        for p in room.players:
            v = mg.view(room, p)["game_view"]
            if room.state == "playing" and TR.human_turn(v):
                mg.handle(room, p, {"t": "action", "v": TR.my_move(v)})
                break
        else:
            raise AssertionError("tıkandı")
    raise AssertionError("bitmedi")


def test_eslesme_oda_otomatik_baslangic_elo_tek_seferlik(env, decks):
    c, st, mg, clock = env
    st["uid"] = 1
    r1 = c.post("/api/arcade/duel/ranked/queue", json={"deck": decks[0]}).json()
    assert r1["status"] == "queued" and r1["rating"] == 1000 and r1["window"] == 100
    st["uid"] = 2
    c.post("/api/arcade/duel/ranked/queue", json={"deck": decks[1]})
    st["uid"] = 1
    s1 = c.get("/api/arcade/duel/ranked/queue").json()
    st["uid"] = 2
    s2 = c.get("/api/arcade/duel/ranked/queue").json()
    assert s1["status"] == s2["status"] == "matched" and s1["match"]["code"] == s2["match"]["code"]
    code = s1["match"]["code"]
    room = mg.get(code)
    assert room.state == "lobby" and len(room.players) == 2 and {p.user_id for p in room.players} == {1, 2} and all(p.ready for p in room.players)
    assert room.data["ranked"]["season_key"] == R.season_key()
    assert AR.auto_start_ranked() == []                                    # bağlı değil: başlamaz
    p1, p2 = room.players
    assert p1.token == s1["match"]["token"] and p1.pid == s1["match"]["you"]
    for p in room.players:
        mg.set_connected(room, p, True)
    assert AR.auto_start_ranked() == [code] and room.state == "playing"      # iki oyuncu bağlanınca kendiliğinden
    v1 = mg.view(room, p1)["game_view"]
    assert v1["room"]["ranked"] is True and v1["room"]["opponent"]["team"]["name"] and v1["room"]["rating"] is None
    play_room(mg, room)
    AR._persist(room)
    AR._persist(room)                                                       # ikinci çağrı tekrar güncellemez
    st["uid"] = 1
    me1 = c.get("/api/arcade/duel/ranked/me").json()
    st["uid"] = 2
    me2 = c.get("/api/arcade/duel/ranked/me").json()
    won0 = room.data["match"]["winner"] == 0
    assert (me1["rating"], me2["rating"]) == ((1024, 976) if won0 else (976, 1024)) and me1["games"] == me2["games"] == 1
    assert me1["wins"] + me2["wins"] == 1 and (me1["rank"], me2["rank"]) == ((1, 2) if won0 else (2, 1))
    d = mg.view(room, p1)["game_view"]["room"]["rating"]
    assert d == {"before": 1000, "after": me1["rating"], "delta": me1["rating"] - 1000}
    lb = c.get("/api/arcade/duel/ranked/leaderboard").json()
    assert [e["username"] for e in lb["entries"]] == (["selin", "deniz"] if won0 else ["deniz", "selin"])
    assert c.get("/api/arcade/duel/ranked/leaderboard", params={"season_key": "2000Q1"}).json()["entries"] == []   # mevsimlik: eski mevsim boş
    with DB.get_conn() as conn:
        assert conn.execute("SELECT COUNT(*) FROM duel_ratings").fetchone()[0] == 2
        runs = conn.execute("SELECT * FROM arcade_runs WHERE game='duel' AND mode='room'").fetchall()
    assert len(runs) == 2 and "token" not in runs[0]["detail_json"]
    assert c.get("/api/arcade/duel/ranked/queue").json()["status"] in ("matched", "idle")


def test_ai_devralinan_taraf_da_elo_sayilir(env, decks):
    c, st, mg, clock = env
    st["uid"] = 1; c.post("/api/arcade/duel/ranked/queue", json={"deck": decks[0]})
    st["uid"] = 2; c.post("/api/arcade/duel/ranked/queue", json={"deck": decks[1]})
    code = c.get("/api/arcade/duel/ranked/queue").json()["match"]["code"]
    room = mg.get(code)
    for p in room.players:
        mg.set_connected(room, p, True)
    AR.auto_start_ranked()
    mg.handle(room, room.players[1], {"t": "leave"})                       # misafir ayrılır → kalıcı AI; sonuç neyse o
    play_room_host_only(mg, room)
    AR._persist(room)
    with DB.get_conn() as conn:
        rows = {r["user_id"]: r["rating"] for r in conn.execute("SELECT * FROM duel_ratings").fetchall()}
    assert set(rows) == {1, 2} and rows[1] + rows[2] == 2000 and rows[1] != 1000


def play_room_host_only(mg, room, steps=400):
    host = room.players[0]
    for _ in range(steps):
        if room.state == "finished":
            return
        v = mg.view(room, host)["game_view"]
        assert TR.human_turn(v)
        mg.handle(room, host, {"t": "action", "v": TR.my_move(v)})
    raise AssertionError("bitmedi")


def test_kuyruk_iptal_ve_pencere_api(env, decks):
    c, st, mg, clock = env
    st["uid"] = 1; c.post("/api/arcade/duel/ranked/queue", json={"deck": decks[0]})
    clock.t += 31
    assert c.get("/api/arcade/duel/ranked/queue").json()["window"] == 250
    assert c.delete("/api/arcade/duel/ranked/queue").json() == {"cancelled": True}
    assert c.get("/api/arcade/duel/ranked/queue").json() == {"status": "idle"}
    me = c.get("/api/arcade/duel/ranked/me").json()
    assert me["rating"] == 1000 and me["games"] == 0 and me["rank"] is None
