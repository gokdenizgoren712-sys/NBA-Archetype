# -*- coding: utf-8 -*-
"""Cap Space API: tahta hesabı bloklamaz (ready:false), gizli değer sızmaz, günde tek gönderim (girişli + misafir çerezi),
bütçe/kart doğrulaması, liderlik, DB'ye kalıcılık. Maç motoru burada SAHTE (28 motor testi tests/test_bigg_capspace.py'de)."""

import sys
import tempfile
import threading
import time
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, ROOT.as_posix())
sys.path.insert(0, (ROOT / "src").as_posix())

import api.db as DB  # noqa: E402
from api import arcade as AR  # noqa: E402
from api.auth import get_optional_user  # noqa: E402
from src.arcade import capspace as cs  # noqa: E402
from src.arcade import common  # noqa: E402

SAL = {"bench": 5, "rotation": 8, "starter": 12, "star": 18, "superstar": 25}


def _card(i, band, k):
    return {"id": f"{band}{k}:2025-26", "player_id": i, "scores": {}, "name": f"{band} {k}", "season": "2025-26", "age": 25,
            "position": ["PG", "SF", "C", "SG", "PF"][k], "team": "BOS", "primary_arch": "Engine", "class_group": "x", "image": "engine",
            "off": 50 + k, "dfn": 40 + k, "chem": 30 + k, "rarity": "common", "overall_pct": 0.5, "badges": [], "salary": SAL[band] + k % 2,
            "estimated": False}


def fake_day(day):
    board = [_card(i * 10 + k, b, k) for i, b in enumerate(SAL) for k in range(5)]
    house = [_card(900 + k, "starter", k) for k in range(5)]
    return {"day": day, "attempt": 0, "budget": 60, "board": board, "house": house, "strategies": {"stars": 30.0, "balanced": 12.0}}


@pytest.fixture()
def api(monkeypatch):
    path = Path(tempfile.mkdtemp(prefix="cs_")) / "t.db"
    monkeypatch.setattr(DB, "DB_PATH", path)
    DB.init_db()
    with DB.get_conn() as c:
        c.executemany("INSERT INTO users(id,email,username,hashed_password) VALUES(?,?,?,'x')", [(1, "a@t", "selin"), (2, "b@t", "deniz")])
    AR._CS_READY.clear(); AR._CS_FAILED.clear(); AR._CS_BUILDING.clear()
    calls = []

    def compute(season, day):
        calls.append(day)
        return fake_day(day), (-10.0, 30.0)
    monkeypatch.setattr(AR, "_cs_compute", compute)
    monkeypatch.setattr(cs, "score_pick", lambda board, ids, rng=None: {
        "score": 70, "margin": 5.5, "spent": sum(c["salary"] for c in board["board"] if c["id"] in ids), "budget": board["budget"],
        "strength": {"mult": 1.0}})
    app = FastAPI()
    app.include_router(AR.router)
    st = {"uid": None}
    app.dependency_overrides[get_optional_user] = lambda: ({"sub": str(st["uid"])} if st["uid"] else None)
    c = TestClient(app)
    c.calls = calls
    return c, st


def wait_ready(c, tries=60):
    for _ in range(tries):
        j = c.get("/api/arcade/capspace/today").json()
        if j.get("ready"):
            return j
        time.sleep(0.05)
    raise AssertionError("board never became ready")


def cheap_ids(j, n=5):
    cards = sorted((x for b in j["bands"] for x in b["cards"]), key=lambda x: x["salary"])
    return [x["id"] for x in cards[:n]]


def test_today_does_not_block_and_hides_secrets(api, monkeypatch):
    c, _ = api
    gate = threading.Event()
    orig = AR._cs_compute
    monkeypatch.setattr(AR, "_cs_compute", lambda s, d: (gate.wait(5), orig(s, d))[1])
    t0 = time.perf_counter()
    j = c.get("/api/arcade/capspace/today").json()
    assert j["ready"] is False and time.perf_counter() - t0 < 1.0     # hesap sürerken bloklamaz
    gate.set()
    j = wait_ready(c)
    assert j["budget"] == 60 and j["picks"] == 5 and [b["key"] for b in j["bands"]] == list(SAL)
    assert all(len(b["cards"]) == 5 for b in j["bands"])
    txt = str(j)
    assert "house" not in txt and "strategies" not in txt and "margin" not in txt     # ev sahibi / puan aralığı / strateji yok
    assert j["played"] is False and j["result"] is None


def test_board_persisted_in_db_and_reloaded(api):
    c, _ = api
    wait_ready(c)
    day = common.day_key()
    with DB.get_conn() as conn:
        assert conn.execute("SELECT COUNT(*) FROM capspace_days WHERE day=?", (day,)).fetchone()[0] == 1
    n = len(c.calls)
    AR._CS_READY.clear()                          # "yeniden başlatma": bellek boş, DB dolu → yeniden hesaplanmaz
    assert c.get("/api/arcade/capspace/today").json()["ready"] is True
    assert len(c.calls) == n


def test_submit_scores_once_per_user_and_leaderboard(api):
    c, st = api
    j = wait_ready(c)
    st["uid"] = 1
    r = c.post("/api/arcade/capspace/submit", json={"ids": cheap_ids(j)})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["score"] == 70 and body["budget"] == 60 and body["already_played"] is False
    assert len(body["house"]) == 5 and body["strategies"][0]["label"] == "Stack the stars" and body["strategies"][0]["score"] == 100
    assert body["share"].startswith("Cap Space · 70/100 · spent $") and "of $60" in body["share"] and "primaryarch.net/basketball/game/cap-space" in body["share"]
    assert body["rank"] == {"place": 1, "of": 1}
    # ikinci gönderim: kayıtlı sonuç, yeniden puanlanmaz
    again = c.post("/api/arcade/capspace/submit", json={"ids": cheap_ids(j)[:5][::-1]}).json()
    assert again["already_played"] is True and again["score"] == 70
    t = c.get("/api/arcade/capspace/today").json()
    assert t["played"] is True and t["result"]["score"] == 70 and t["result"]["house"]
    lb = c.get("/api/arcade/capspace/leaderboard").json()
    assert lb["total"] == 1 and lb["entries"][0]["username"] == "selin" and lb["entries"][0]["score"] == 70
    # genel liderlik/durum uçları da görür
    assert c.get("/api/arcade/leaderboard", params={"game": "cap-space", "day": common.day_key()}).json()["entries"][0]["username"] == "selin"


def test_validation_over_budget_wrong_count_unknown_card(api):
    c, st = api
    j = wait_ready(c)
    st["uid"] = 1
    allc = sorted((x for b in j["bands"] for x in b["cards"]), key=lambda x: -x["salary"])
    assert c.post("/api/arcade/capspace/submit", json={"ids": [x["id"] for x in allc[:5]]}).status_code == 400      # bütçeyi aşar
    assert c.post("/api/arcade/capspace/submit", json={"ids": cheap_ids(j, 4)}).status_code == 400
    ids = cheap_ids(j)
    assert c.post("/api/arcade/capspace/submit", json={"ids": ids[:4] + ["nope:2025-26"]}).status_code == 400
    assert c.post("/api/arcade/capspace/submit", json={"ids": ids[:4] + [ids[0]]}).status_code == 400              # tekrar
    with DB.get_conn() as conn:
        assert conn.execute("SELECT COUNT(*) FROM capspace_entries").fetchone()[0] == 0                          # hatalar kayıt bırakmaz


def test_submit_before_board_ready_is_503(api, monkeypatch):
    c, _ = api
    monkeypatch.setattr(AR, "_cs_compute", lambda s, d: (_ for _ in ()).throw(RuntimeError("no data")))
    r = c.post("/api/arcade/capspace/submit", json={"ids": ["a", "b", "c", "d", "e"]})
    assert r.status_code == 503


def test_guest_one_play_per_cookie_and_ip_cap(api):
    c, _ = api
    j = wait_ready(c)
    ids = cheap_ids(j)
    r = c.post("/api/arcade/capspace/submit", json={"ids": ids})
    assert r.status_code == 200 and r.json()["already_played"] is False
    assert "pa_gid" in r.headers.get("set-cookie", "") or c.cookies.get("pa_gid")
    assert c.post("/api/arcade/capspace/submit", json={"ids": ids}).json()["already_played"] is True    # aynı çerez: tekrar yok
    assert c.get("/api/arcade/capspace/today").json()["played"] is True
    # misafir liderlikte listelenmez ama sayılır
    lb = c.get("/api/arcade/capspace/leaderboard").json()
    assert lb["entries"] == [] and lb["total"] == 1
    # çerezsiz yeni tarayıcılar: IP başına tavan
    codes = [TestClient(c.app).post("/api/arcade/capspace/submit", json={"ids": ids}).status_code for _ in range(4)]
    assert codes.count(200) == AR.GUEST_DAILY_IP_CAP - 1 and codes[-1] == 429


def test_next_day_is_prewarmed(api):
    c, _ = api
    wait_ready(c)
    nxt = AR._next_day(common.day_key())
    for _ in range(60):
        if nxt in AR._CS_READY:
            break
        time.sleep(0.05)
    assert nxt in AR._CS_READY
