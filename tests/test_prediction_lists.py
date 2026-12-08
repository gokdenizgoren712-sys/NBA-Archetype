# -*- coding: utf-8 -*-
"""Predictions B+C: kullanıcı listeleri — auth, doğrulama (aynı oyuncu iki slotta olamaz, sayı sınırı, konferans), örtüşme, konsensüs."""

import sys
import tempfile
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

import api.db as DB  # noqa: E402
import api.prediction_lists as PL  # noqa: E402
import api.predictions as AP  # noqa: E402
from api.auth import get_current_user  # noqa: E402
from tests.test_predictions import standings, table  # noqa: E402

CUR = {"id": 1}


@pytest.fixture()
def env(monkeypatch):
    path = Path(tempfile.mkdtemp(prefix="predl_")) / "t.db"
    monkeypatch.setattr(DB, "DB_PATH", path)
    DB.init_db()
    with DB.get_conn() as c:
        for i, n in ((1, "ann"), (2, "bob")):
            c.execute("INSERT INTO users(id,email,username,hashed_password) VALUES (?,?,?,'x')", (i, f"{n}@x.io", n))
    AP._compute.cache_clear()
    tbl, st = table(30), standings(30)
    monkeypatch.setattr(AP, "_frame", lambda season, name: {"player_scores": tbl, "team_standings": st}.get(name))
    monkeypatch.setattr(AP.season_data, "current_season", lambda: "2026-27")
    monkeypatch.setattr(AP.season_data, "scored_seasons", lambda: ["2025-26", "2026-27"])
    monkeypatch.setattr(PL.season_data, "current_season", lambda: "2026-27")
    app = FastAPI()
    app.include_router(AP.router)
    app.include_router(PL.router)
    app.dependency_overrides[get_current_user] = lambda: {"sub": CUR["id"], "role": "user"}
    CUR["id"] = 1
    return TestClient(app), app


def names(client, conf=None, n=30):
    pool = client.get("/api/prediction-lists/pool").json()["players"]
    return [p["name"] for p in pool if conf is None or p["conf"] == conf][:n], pool


def mvp_payload(ns):
    return {"payload": {"top": (ns + [None] * 10)[:10]}}


def test_pool_and_empty_state(env):
    c, _ = env
    r = c.get("/api/prediction-lists/pool").json()
    assert r["players"] and r["groups"]["all-star"] == {"East": 12, "West": 12}
    assert r["players"][0]["card"]["PLAYER_NAME"] == r["players"][0]["name"]


def test_requires_auth_and_roundtrip(env):
    c, app = env
    ns, _ = names(c, n=10)
    app.dependency_overrides.pop(get_current_user)
    assert c.get("/api/prediction-lists/mine/mvp").status_code == 401
    assert c.put("/api/prediction-lists/mine/mvp", json=mvp_payload(ns)).status_code == 401
    app.dependency_overrides[get_current_user] = lambda: {"sub": 1, "role": "user"}
    assert c.get("/api/prediction-lists/mine/mvp").json()["payload"] is None
    r = c.put("/api/prediction-lists/mine/mvp", json=mvp_payload(ns))
    assert r.status_code == 200 and r.json()["overlap"]["total"] == 10
    got = c.get("/api/prediction-lists/mine/mvp").json()
    assert got["payload"]["top"] == ns
    assert c.delete("/api/prediction-lists/mine/mvp").json()["ok"]
    assert c.get("/api/prediction-lists/mine/mvp").json()["payload"] is None


def test_validation_rules(env):
    c, _ = env
    ns, _ = names(c, n=12)
    put = lambda kind, pl: c.put(f"/api/prediction-lists/mine/{kind}", json={"payload": pl})  # noqa: E731
    assert put("mvp", {"top": [ns[0], ns[0]] + [None] * 8}).status_code == 422                 # aynı oyuncu iki slotta
    assert put("mvp", {"top": ns[:11]}).status_code == 422                                      # çok slot
    assert put("mvp", {"top": ns[:5]}).status_code == 422                                       # yanlış uzunluk
    assert put("mvp", {"top": [None] * 10}).status_code == 422                                  # boş liste
    assert put("mvp", {"top": ["Nobody Real"] + [None] * 9}).status_code == 422                 # havuzda olmayan
    assert put("mvp", {"other": [None] * 10}).status_code == 422                                # yanlış grup
    assert put("nope", {"top": ns[:10]}).status_code == 404
    assert put("mvp", {"top": [ns[0].lower()] + [None] * 9}).status_code == 200                 # büyük/küçük harf
    # All-NBA: üç takım arası da tekrar yok, boyut 5
    assert put("all-nba", {"first": ns[:5], "second": ns[4:9], "third": ns[9:12] + [None] * 2}).status_code == 422
    assert put("all-nba", {"first": ns[:5], "second": ns[5:10], "third": ns[10:12] + [None] * 3}).status_code == 200


def test_all_star_conference_enforced(env):
    c, _ = env
    east, _ = names(c, "East", 12)
    west, _ = names(c, "West", 12)
    ok = {"East": east, "West": west}
    assert c.put("/api/prediction-lists/mine/all-star", json={"payload": ok}).status_code == 200
    bad = {"East": [west[0]] + east[1:12], "West": west}
    r = c.put("/api/prediction-lists/mine/all-star", json={"payload": bad})
    assert r.status_code == 422 and "Conference" in r.json()["detail"]
    assert c.put("/api/prediction-lists/mine/all-star", json={"payload": {"East": east[:11], "West": west}}).status_code == 422


def test_overlap_with_model_and_share_link(env):
    c, _ = env
    model = c.get("/api/predictions/mvp").json()["items"]
    mine = [i["name"] for i in model]
    r = c.put("/api/prediction-lists/mine/mvp", json=mvp_payload(mine)).json()
    assert r["overlap"] == {"common": 10, "total": 10, "exact": 10, "pct": 100}
    rev = c.put("/api/prediction-lists/mine/mvp", json=mvp_payload(mine[::-1])).json()
    assert rev["overlap"]["pct"] == 100 and rev["overlap"]["exact"] == 0
    sh = c.get("/api/prediction-lists/shared/1/mvp").json()
    assert sh["nick"] == "ann" and sh["groups"]["top"][0]["card"]["PLAYER_NAME"] == mine[-1]
    assert c.get("/api/prediction-lists/shared/2/mvp").status_code == 404
    assert c.get("/api/prediction-lists/shared/1/all-nba").status_code == 404


def test_consensus_counts_votes_across_lists(env):
    c, _ = env
    ns, _ = names(c, n=10)
    c.put("/api/prediction-lists/mine/mvp", json=mvp_payload(ns))
    CUR["id"] = 2
    c.put("/api/prediction-lists/mine/mvp", json=mvp_payload(ns[1:3] + [ns[0]]))
    cons = c.get("/api/prediction-lists/consensus/mvp").json()
    assert cons["lists"] == 2
    top = {i["name"]: i for i in cons["items"]}
    assert top[ns[0]]["votes"] == 2 and top[ns[0]]["firsts"] == 1 and top[ns[0]]["avg_slot"] == 2.0
    assert top[ns[5]]["votes"] == 1
    assert [i["votes"] for i in cons["items"]] == sorted((i["votes"] for i in cons["items"]), reverse=True)
    assert c.get("/api/prediction-lists/consensus/zzz").status_code == 404
    assert c.get("/api/prediction-lists/consensus/all-nba").json()["lists"] == 0


def test_account_delete_cascades(env):
    c, _ = env
    ns, _ = names(c, n=10)
    c.put("/api/prediction-lists/mine/mvp", json=mvp_payload(ns))
    with DB.get_conn() as conn:
        conn.execute("DELETE FROM users WHERE id=1")
        assert conn.execute("SELECT COUNT(*) FROM user_predictions").fetchone()[0] == 0
