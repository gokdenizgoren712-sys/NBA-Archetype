# -*- coding: utf-8 -*-
"""Games / Higher-Lower: saf mantık (tohum, eşitlik, zorluk) + API (cevap sızıntısı, sunucuda skor, günlük tek kayıt)."""

import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, ROOT.as_posix())

import api.db as DB  # noqa: E402
from api import arcade as AR  # noqa: E402
from api.auth import get_optional_user  # noqa: E402
from src.arcade import common  # noqa: E402
from src.arcade import higher_lower as hl  # noqa: E402


def synthetic(n=600, seed=1) -> pd.DataFrame:
    r = np.random.default_rng(seed)
    rows = []
    for i in range(n):
        arch = hl.CORE_ARCHETYPES[i % 12]
        rows.append({"PLAYER_NAME": f"Player {i}", "SEASON": f"{1984 + i % 40}-{(85 + i % 40) % 100:02d}",
                     "TEAM_ABBREVIATION": "LAL" if i % 50 else "2TM", "GP": 30 + (i % 50), "MIN": 15 + (i % 20),
                     "PTS": float(r.uniform(3, 32)), "BPM": float(r.uniform(-6, 12)) if i % 9 else np.nan,
                     "overall_score": float(r.uniform(0.15, 0.9)), "primary_arch": arch,
                     **{f"score_{a}": float(r.uniform(0.05, 1.0)) for a in hl.CORE_ARCHETYPES}})
    return pd.DataFrame(rows)


@pytest.fixture(scope="module")
def pool():
    return hl.build_pool([synthetic()])


def test_pool_filters_gp_minutes_and_multi_team(pool):
    d = pool.df
    assert (d["GP"] >= 40).all() and (d["MIN"] >= 20).all() and not d["TEAM_ABBREVIATION"].isin(hl.MULTI_TEAM).any()
    assert not d.duplicated(["PLAYER_NAME", "SEASON"]).any()


def test_day_key_is_istanbul_not_utc():
    # 22:30 UTC = ertesi gün 01:30 İstanbul
    assert common.day_key(datetime(2026, 12, 6, 22, 30, tzinfo=timezone.utc)) == "2026-12-07"
    assert common.day_key(datetime(2026, 12, 6, 20, 30, tzinfo=timezone.utc)) == "2026-12-06"


def test_seed_is_deterministic_and_day_dependent(pool):
    a = [hl.public_round(pool, "daily", "2026-12-07", i) for i in range(10)]
    b = [hl.public_round(pool, "daily", "2026-12-07", i) for i in range(10)]
    c = [hl.public_round(pool, "daily", "2026-12-08", i) for i in range(10)]
    assert a == b and a != c


def test_chain_slides_right_card_to_left_and_never_repeats_a_player(pool):
    rounds = [hl.public_round(pool, "endless", "abcdef12", i) for i in range(25)]
    for prev, nxt in zip(rounds, rounds[1:]):
        assert nxt["left"]["name"] == prev["right"]["name"] and nxt["left"]["season"] == prev["right"]["season"]
    names = [rounds[0]["left"]["name"]] + [r["right"]["name"] for r in rounds]
    assert len(set(names)) == len(names)


@pytest.mark.parametrize("mode,key,n", [("daily", "2026-12-07", 10), ("endless", "zzzz9999", 40)])
def test_no_ties_and_displayed_values_differ(pool, mode, key, n):
    for i in range(n):
        a = hl.check_answer(pool, mode, key, i, "left")
        assert a["left_value"] != a["right_value"], (i, a)
        assert a["answer"] in ("left", "right")


def test_question_types_rotate_evenly(pool):
    qs = hl.question_order("2026-12-07", 12)
    assert all(qs[i:i + 4].count(t) == 1 for i in range(0, 12, 4) for t in hl.QTYPES)


def test_difficulty_window_narrows_with_streak():
    his = [hl.window("endless", r)[1] for r in (0, 5, 15, 30, 60)]
    assert his == sorted(his, reverse=True) and his[-1] < his[0] / 5
    assert hl.window("daily", 9)[1] < hl.window("daily", 0)[1]


def test_public_round_has_no_values(pool):
    r = hl.public_round(pool, "daily", "2026-12-07", 3)
    flat = repr(r)
    assert set(r["left"]) == {"name", "season", "team", "arch", "card"}
    a = hl.check_answer(pool, "daily", "2026-12-07", 3, "left")
    assert a["left_value"] not in ("", None) and a["left_value"] not in flat.replace(r["left"]["season"], "")


def test_score_run_daily_and_endless(pool):
    key = "2026-12-07"
    truth = [hl.check_answer(pool, "daily", key, i, "left")["answer"] for i in range(10)]
    perfect = hl.score_run(pool, "daily", key, truth)
    assert perfect["score"] == 10 and perfect["complete"]
    wrong = ["left" if t == "right" else "right" for t in truth]
    assert hl.score_run(pool, "daily", key, wrong)["score"] == 0
    ek = "endless-seed1234"
    et = [hl.check_answer(pool, "endless", ek, i, "left")["answer"] for i in range(6)]
    res = hl.score_run(pool, "endless", ek, et[:3] + ["left" if et[3] == "right" else "right"] + et[4:])
    assert res["score"] == 3 and res["complete"] and len(res["results"]) == 4        # ilk hatada biter


# ── API ─────────────────────────────────────────────────────────────────────

@pytest.fixture()
def api(monkeypatch):
    path = Path(tempfile.mkdtemp(prefix="arcade_")) / "t.db"
    monkeypatch.setattr(DB, "DB_PATH", path)
    DB.init_db()
    with DB.get_conn() as c:
        c.executemany("INSERT INTO users(id,email,username,hashed_password) VALUES(?,?,?,'x')",
                      [(1, "a@t", "selin"), (2, "b@t", "deniz")])
    p = hl.build_pool([synthetic()])
    monkeypatch.setattr(AR, "pool", lambda: p)
    app = FastAPI()
    app.include_router(AR.router)
    state = {"uid": None}
    app.dependency_overrides[get_optional_user] = lambda: ({"sub": str(state["uid"])} if state["uid"] else None)
    return TestClient(app), state, p


def truth(p, mode, key, n):
    return [hl.check_answer(p, mode, key, i, "left")["answer"] for i in range(n)]


def test_api_round_does_not_leak_values_or_answer(api):
    c, _, _ = api
    r = c.get("/api/arcade/hl/round", params={"mode": "daily", "i": 0}).json()
    assert r["day"] == common.day_key() and r["total"] == 10
    blob = repr(r).lower()
    assert "value" not in blob and "answer" not in blob
    # Sorulan metrik karta konmaz: overall sorusunda overall_score, pts sorusunda PTS yok.
    q = r["question"]["type"]
    for side in ("left", "right"):
        cd = r[side]["card"]
        if q == "overall":
            assert "overall_score" not in cd
        if q == "pts":
            assert "PTS" not in cd
    assert c.get("/api/arcade/hl/round", params={"mode": "daily", "i": 10}).status_code == 422
    assert c.get("/api/arcade/hl/round", params={"mode": "endless"}).status_code == 422             # tohum şart
    assert c.get("/api/arcade/hl/round", params={"mode": "daily", "day": "2020-01-01"}).status_code == 409


def test_api_answer_reveals_values_only_after_pick(api):
    c, _, p = api
    key = common.day_key()
    t = truth(p, "daily", key, 1)[0]
    ok = c.post("/api/arcade/hl/answer", json={"mode": "daily", "i": 0, "pick": t}).json()
    bad = c.post("/api/arcade/hl/answer", json={"mode": "daily", "i": 0, "pick": "left" if t == "right" else "right"}).json()
    assert ok["correct"] and not bad["correct"] and ok["left_value"] != ok["right_value"]


def test_api_score_is_computed_on_the_server_and_daily_is_single(api):
    c, st, p = api
    key = common.day_key()
    perfect = truth(p, "daily", key, 10)
    # girişsiz: sonuç döner ama kaydedilmez
    r = c.post("/api/arcade/runs", json={"game": "higher-lower", "mode": "daily", "picks": perfect}).json()
    assert r["score"] == 10 and r["saved"] is False
    st["uid"] = 1
    first = c.post("/api/arcade/runs", json={"game": "higher-lower", "mode": "daily", "picks": perfect}).json()
    assert first["saved"] and first["score"] == 10 and first["rank"] == {"place": 1, "of": 1}
    worse = ["left" if t == "right" else "right" for t in perfect]
    again = c.post("/api/arcade/runs", json={"game": "higher-lower", "mode": "daily", "picks": worse}).json()
    assert again["already_played"] and again["score"] == 10 and not again["saved"]               # ikinci deneme kaydı değiştirmez
    s = c.get("/api/arcade/status", params={"game": "higher-lower"}).json()
    assert s["played"] and s["score"] == 10
    with DB.get_conn() as conn:
        assert conn.execute("SELECT COUNT(*) FROM arcade_runs WHERE mode='daily'").fetchone()[0] == 1
    assert c.post("/api/arcade/runs", json={"game": "higher-lower", "mode": "daily", "picks": perfect[:4]}).status_code == 422


def test_api_leaderboard_daily_and_all_time(api):
    c, st, p = api
    key = common.day_key()
    perfect = truth(p, "daily", key, 10)
    for uid, picks in ((1, perfect), (2, perfect[:5] + ["left" if t == "right" else "right" for t in perfect[5:]])):
        st["uid"] = uid
        c.post("/api/arcade/runs", json={"game": "higher-lower", "mode": "daily", "picks": picks})
    st["uid"] = 2
    et = truth(p, "endless", "endless-seedabcd", 8)
    c.post("/api/arcade/runs", json={"game": "higher-lower", "mode": "endless", "seed": "seedabcd", "picks": et[:5] + ["left" if et[5] == "right" else "right"]})
    daily = c.get("/api/arcade/leaderboard", params={"game": "higher-lower", "day": key}).json()
    assert [e["username"] for e in daily["entries"]] == ["selin", "deniz"] and daily["entries"][0]["score"] == 10
    allt = c.get("/api/arcade/leaderboard", params={"game": "higher-lower"}).json()
    assert allt["mode"] == "endless" and allt["entries"][0] == {"rank": 1, "username": "deniz", "score": 5}
    assert c.get("/api/arcade/leaderboard", params={"game": "nope"}).status_code == 422


def test_hidden_metric_never_in_card_for_any_round(pool):
    for i in range(30):
        r = hl.public_round(pool, "endless", "abcdef12", i)
        q = r["question"]["type"]
        for side in ("left", "right"):
            c = r[side]["card"]
            assert "overall_score" not in c if q == "overall" else True
            assert "PTS" not in c if q == "pts" else True
