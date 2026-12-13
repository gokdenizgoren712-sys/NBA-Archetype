# -*- coding: utf-8 -*-
"""Games / Deal or Dunk (classic): deterministik kutular, banker teklifi EV aralığında, kapalı değerler sızmaz, sunucu oturumu."""

import json
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, ROOT.as_posix())
sys.path.insert(0, (ROOT / "src").as_posix())

import api.db as DB  # noqa: E402
from api import arcade as AR  # noqa: E402
from api.auth import get_optional_user  # noqa: E402
from src.arcade import common  # noqa: E402
from src.arcade import deal as dl  # noqa: E402

ARCHS = ["Engine", "Ecosystem", "Hub", "Connector", "Creator", "Anchor", "Spacer", "Finisher", "Force", "Initiator", "Stopper", "Rim Runner"]


def frame(n=900, seed=2) -> pd.DataFrame:
    r = np.random.default_rng(seed)
    rows = [{"PLAYER_NAME": f"Player {i}", "SEASON": f"{1984 + i % 40}-{(85 + i % 40) % 100:02d}", "TEAM_ABBREVIATION": "BOS",
             "POSITION": ["PG", "SG", "SF", "PF", "C"][i % 5], "GP": 60, "MIN": 25, "AST": 4.0, "REB": 5.0,
             "overall_score": float(r.uniform(0.2, 0.95)), "primary_arch": ARCHS[i % 12],
             **{f"score_{a}": float(r.uniform(0, 1)) for a in ARCHS}} for i in range(n)]
    return pd.DataFrame(rows)


@pytest.fixture(scope="module")
def pool():
    return dl.build_pool([frame()])


def play(pool, key, opens=None, decide="dunk", final="keep", mine=0):
    """Basit oynatıcı: kutuları sırayla açar, her teklifte `decide`, sonda `final`."""
    st = dl.act(pool, dl.new_state("classic", key), "pick", mine)
    while not dl.is_done(st):
        if st["phase"] == "open":
            nxt = next(b for b in range(26) if b != st["mine"] and b not in st["opened"])
            st = dl.act(pool, st, "open", nxt)
        elif st["phase"] == "offer":
            st = dl.act(pool, st, decide)
        else:
            st = dl.act(pool, st, final)
    return st


def test_value_curve_is_skewed_and_bounded(pool):
    v = pool["value"]
    assert v.min() >= 1 and v.max() <= 1000 and v.median() < 120 and (v > 600).mean() < 0.15


def test_boxes_deterministic_stratified_unique(pool):
    a, b = dl.stage_boxes(pool, "2026-12-07"), dl.stage_boxes(pool, "2026-12-07")
    assert a == b and a != dl.stage_boxes(pool, "2026-12-08")
    assert len(a) == 26 and len({pool.at[i, "PLAYER_NAME"] for i in a}) == 26
    vals = sorted(pool.at[i, "value"] for i in a)
    assert vals[-1] > 700 and vals[len(vals) // 2] < 200          # birkaç yıldız, çoğu düşük


def test_round_plan_covers_all_but_last_two():
    assert sum(dl.CLASSIC["plan"]) == dl.CLASSIC["boxes"] - 2


def test_coefficient_rises_035_to_095():
    cs = [dl.coef(r, 9) for r in range(9)]
    assert cs[0] == pytest.approx(0.35) and cs[-1] == pytest.approx(0.95) and cs == sorted(cs)


def test_banker_offer_is_near_ev_times_coefficient_and_not_in_boxes(pool):
    boxes = dl.stage_boxes(pool, "k1")
    names_in = {pool.at[i, "PLAYER_NAME"] for i in boxes}
    remaining = [int(pool.at[i, "value"]) for i in boxes]
    for r in range(9):
        o = dl.banker_offer(pool, "k1", 0, boxes, remaining, r, 9, set())
        target = np.mean(remaining) * dl.coef(r, 9)
        assert abs(o["value"] - target) <= max(0.1 * target, 6)
        assert pool.at[o["idx"], "PLAYER_NAME"] not in names_in


def test_state_machine_happy_paths(pool):
    deal = play(pool, "p1", decide="deal")
    assert deal["results"][0]["route"] == "deal" and deal["results"][0]["round"] == 1
    swap = play(pool, "p1", decide="dunk", final="swap")
    keep = play(pool, "p1", decide="dunk", final="keep")
    assert swap["results"][0]["round"] == keep["results"][0]["round"] == 9
    boxes = dl.stage_boxes(pool, "p1")
    assert keep["results"][0]["idx"] == boxes[0] and swap["results"][0]["idx"] == boxes[25]       # mine=0, son kalan kutu 25
    assert dl.score(pool, keep) == pool.at[boxes[0], "value"]


def test_deal_never_offered_twice_and_invalid_moves_rejected(pool):
    st = dl.act(pool, dl.new_state("classic", "p2"), "pick", 5)
    with pytest.raises(ValueError):
        dl.act(pool, st, "open", 5)                       # kendi kutu
    with pytest.raises(ValueError):
        dl.act(pool, st, "deal")                          # teklif yokken
    with pytest.raises(ValueError):
        dl.act(pool, dl.new_state("classic", "p2"), "open", 1)   # önce kutu seçilmeli
    done = play(pool, "p2")
    assert len(set(done["offered"])) == len(done["offered"]) == 9
    with pytest.raises(ValueError):
        dl.act(pool, done, "dunk")


def test_view_hides_closed_values_until_done(pool):
    st = dl.act(pool, dl.new_state("classic", "p3"), "pick", 2)
    st = dl.act(pool, st, "open", 0)
    v = dl.view(pool, st)
    assert "value" in v["boxes"][0] and all("value" not in b for b in v["boxes"][1:])
    assert v["offer"] is None and v["result"] is None
    # Kart da sızdırmaz: kapalı/kendi kutunun rating'i (overall_score) yok, açılan kutuda gerçek rating var.
    assert "overall_score" in v["boxes"][0]["card"] and all("overall_score" not in b["card"] for b in v["boxes"][1:])
    final = dl.view(pool, play(pool, "p3"))
    assert all("value" in b for b in final["boxes"]) and final["result"]["score"] == final["result"]["value"]
    assert final["result"]["best_box"] == max(b["value"] for b in final["boxes"])


def test_share_text():
    st = {"v": "classic", "results": [{"route": "deal", "round": 5}]}
    assert dl.share_text(st, 742, "primaryarch.net/basketball/game/deal") == "Deal or Dunk · took the deal in round 5 · 742 pts\nprimaryarch.net/basketball/game/deal"


# ── Lineup modu ─────────────────────────────────────────────────────────────

def play_lineup(pool, key, decide="dunk", final="keep"):
    st = dl.new_state("lineup", key)
    while not dl.is_done(st):
        if st["phase"] == "pick":
            st = dl.act(pool, st, "pick", 0)
        elif st["phase"] == "open":
            nxt = next(b for b in range(10) if b != st["mine"] and b not in st["opened"])
            st = dl.act(pool, st, "open", nxt)
        elif st["phase"] == "offer":
            st = dl.act(pool, st, decide)
        elif st["phase"] == "stage_done":
            st = dl.act(pool, st, "next")
        else:
            st = dl.act(pool, st, final)
    return st


def test_lineup_boxes_are_ten_per_position_and_stratified(pool):
    for stage, pos in enumerate(dl.LINEUP_POS):
        boxes = dl.stage_boxes(pool, "L1", stage, "lineup")
        assert len(boxes) == 10 and len({pool.at[i, "PLAYER_NAME"] for i in boxes}) == 10
        assert {pool.at[i, "POS5"] for i in boxes} == {pos}
        assert boxes == dl.stage_boxes(pool, "L1", stage, "lineup")
    assert sum(dl.LINEUP["plan"]) == dl.LINEUP["boxes"] - 2


def test_lineup_offers_stay_in_position_and_ends_with_five_players(pool):
    st = dl.new_state("lineup", "L2")
    seen = []
    while not dl.is_done(st):
        if st["phase"] == "pick":
            st = dl.act(pool, st, "pick", 1)
        elif st["phase"] == "open":
            st = dl.act(pool, st, "open", next(b for b in range(10) if b != st["mine"] and b not in st["opened"]))
        elif st["phase"] == "offer":
            assert pool.at[st["offer"]["idx"], "POS5"] == dl.LINEUP_POS[st["stage"]]
            seen.append(st["offer"]["idx"])
            st = dl.act(pool, st, "dunk")
        elif st["phase"] == "stage_done":
            st = dl.act(pool, st, "next")
        else:
            st = dl.act(pool, st, "keep")
    assert [pool.at[r["idx"], "POS5"] for r in st["results"]] == dl.LINEUP_POS
    assert len(set(seen)) == len(seen)


def test_lineup_score_is_lineup_compat_not_total_value(pool):
    from score_compat import _lineup_role_score
    st = play_lineup(pool, "L3")
    expect = round(100 * float(_lineup_role_score([pool.iloc[r["idx"]].to_dict() for r in st["results"]])["lineup_score"]), 1)
    assert dl.score(pool, st) == expect and 50 < expect < 100
    v = dl.view(pool, st)["result"]
    assert v["total_value"] == sum(r["value"] for r in st["results"]) and v["score"] == expect
    assert dl.lineup_par(pool, st) == dl.lineup_par(pool, st) and 50 < v["par"] < 100


def test_lineup_stage_done_reveals_stage_board_only(pool):
    st = dl.new_state("lineup", "L4")
    st = dl.act(pool, st, "pick", 0)
    while st["phase"] == "open":
        st = dl.act(pool, st, "open", next(b for b in range(10) if b != st["mine"] and b not in st["opened"]))
    assert all("value" not in b for b in dl.view(pool, st)["boxes"] if b["state"] != "opened")
    st = dl.act(pool, st, "deal")
    v = dl.view(pool, st)
    assert st["phase"] == "stage_done" and all("value" in b for b in v["boxes"]) and v["stage"] == 1 and v["result"] is None
    with pytest.raises(ValueError):
        dl.act(pool, st, "open", 1)
    nxt = dl.view(pool, dl.act(pool, st, "next"))
    assert nxt["stage"] == 2 and nxt["position"] == "SG" and all("value" not in b for b in nxt["boxes"]) and len(nxt["so_far"]) == 1


def test_lineup_share_text():
    st = {"v": "lineup", "results": []}
    assert dl.share_text(st, 87.4, "primaryarch.net/basketball/game/deal", 79.1) == "Deal or Dunk Lineup · 87.4 lineup score · par 79.1\nprimaryarch.net/basketball/game/deal"


# ── API ─────────────────────────────────────────────────────────────────────

@pytest.fixture()
def api(monkeypatch):
    path = Path(tempfile.mkdtemp(prefix="deal_")) / "t.db"
    monkeypatch.setattr(DB, "DB_PATH", path)
    DB.init_db()
    with DB.get_conn() as c:
        c.executemany("INSERT INTO users(id,email,username,hashed_password) VALUES(?,?,?,'x')", [(1, "a@t", "selin"), (2, "b@t", "deniz")])
    p = dl.build_pool([frame()])
    monkeypatch.setattr(AR, "deal_pool", lambda: p)
    app = FastAPI()
    app.include_router(AR.router)
    st = {"uid": None}
    app.dependency_overrides[get_optional_user] = lambda: ({"sub": str(st["uid"])} if st["uid"] else None)
    return TestClient(app), st, p


def start(c, **b):
    return c.post("/api/arcade/deal/start", json={"mode": "daily", **b}).json()


def act(c, sid, action, box=None):
    return c.post("/api/arcade/deal/act", json={"session": sid, "action": action, "box": box})


def run_to_offer(c, sid, mine=0):
    v = act(c, sid, "pick", mine).json()
    while v["phase"] == "open":
        nxt = next(b["i"] for b in v["boxes"] if b["state"] == "closed")
        v = act(c, sid, "open", nxt).json()
    return v


def test_api_start_view_has_no_values(api):
    c, _, _ = api
    s = start(c)
    assert s["phase"] == "pick" and len(s["boxes"]) == 26 and s["session"]
    assert all("value" not in b for b in s["boxes"]) and "value" not in repr(s["boxes"])
    assert c.post("/api/arcade/deal/start", json={"mode": "practice"}).status_code == 422
    assert c.post("/api/arcade/deal/start", json={"mode": "daily", "day": "2020-01-01"}).status_code == 409


def test_api_flow_offer_then_deal_reveals_board_once(api):
    c, _, _ = api
    s = start(c)
    sid = s["session"]
    v = run_to_offer(c, sid)
    assert v["phase"] == "offer" and v["offer"]["name"] and v["round"] == 1
    assert sum("value" in b for b in v["boxes"]) == 6 and all("value" not in b for b in v["boxes"] if b["state"] != "opened")
    done = act(c, sid, "deal").json()
    assert done["phase"] == "done" and done["result"]["route"] == "deal" and done["result"]["score"] == done["result"]["value"]
    assert all("value" in b for b in done["boxes"]) and done["share"].startswith("Deal or Dunk · took the deal in round 1")
    assert act(c, sid, "dunk").status_code == 409                       # bitmiş oyun
    assert c.get("/api/arcade/deal/state", params={"session": sid}).json()["phase"] == "done"


def test_api_rejects_illegal_moves_and_unknown_sessions(api):
    c, _, _ = api
    sid = start(c)["session"]
    assert act(c, sid, "open", 3).status_code == 422                    # önce kutu seç
    assert act(c, sid, "deal").status_code == 422
    assert act(c, "nope", "pick", 1).status_code == 404
    act(c, sid, "pick", 1)
    assert act(c, sid, "open", 1).status_code == 422                    # kendi kutu
    assert act(c, sid, "open", 99).status_code == 422
    assert c.post("/api/arcade/deal/act", json={"session": sid, "action": "hack"}).status_code == 422


def test_api_guest_resume_and_session_isolation(api):
    c, st, _ = api
    sid = start(c)["session"]
    act(c, sid, "pick", 4)
    r = start(c, session=sid)
    assert r["session"] == sid and r["resumed"] and r["boxes"][4]["state"] == "mine"
    st["uid"] = 1                                                       # girişli kullanıcı misafir oturumuna erişebilir (sır), ama başkasının oturumuna değil
    mine = start(c)["session"]
    st["uid"] = 2
    assert act(c, mine, "pick", 0).status_code == 404


def test_api_logged_in_daily_single_session_and_record(api):
    c, st, p = api
    st["uid"] = 1
    a = start(c)
    b = start(c)
    assert a["session"] == b["session"]                                 # günlük: tek oturum, yeniden başlatma yok
    v = run_to_offer(c, a["session"])
    done = act(c, a["session"], "deal").json()
    assert done["saved"] and done["rank_board"] == {"place": 1, "of": 1}
    again = start(c)
    assert again["played"] and again["phase"] == "done"
    s = c.get("/api/arcade/status", params={"game": "deal"}).json()
    assert s["played"] and s["score"] == done["result"]["score"]
    with DB.get_conn() as conn:
        assert conn.execute("SELECT COUNT(*) FROM arcade_runs WHERE game='deal'").fetchone()[0] == 1


def test_api_practice_leaderboard(api):
    c, st, _ = api
    st["uid"] = 2
    sid = start(c, mode="practice", seed="abcdef12")["session"]
    run_to_offer(c, sid)
    done = act(c, sid, "deal").json()
    lb = c.get("/api/arcade/leaderboard", params={"game": "deal"}).json()
    assert lb["mode"] == "practice" and lb["entries"] == [{"rank": 1, "username": "deniz", "score": done["result"]["score"]}]


def lstart(c, **b):
    return c.post("/api/arcade/deal/start", json={"variant": "lineup", "mode": "practice", "seed": "abcdef12", **b}).json()


def test_api_lineup_full_flow_and_score(api):
    c, st, p = api
    st["uid"] = 2
    v = lstart(c)
    sid = v["session"]
    assert v["variant"] == "lineup" and v["stages"] == 5 and v["position"] == "PG" and len(v["boxes"]) == 10 and v["game"] == "deal-lineup"
    steps = 0
    while v["phase"] != "done" and steps < 200:
        steps += 1
        if v["phase"] == "pick":
            v = act(c, sid, "pick", 0).json()
        elif v["phase"] == "open":
            v = act(c, sid, "open", next(b["i"] for b in v["boxes"] if b["state"] == "closed")).json()
        elif v["phase"] == "offer":
            v = act(c, sid, "dunk").json()
        elif v["phase"] == "stage_done":
            assert all("value" in b for b in v["boxes"])
            v = act(c, sid, "next").json()
        else:
            v = act(c, sid, "keep").json()
    assert v["phase"] == "done" and len(v["result"]["players"]) == 5 and v["saved"]
    assert v["share"].startswith("Deal or Dunk Lineup · ") and "par" in v["share"]
    lb = c.get("/api/arcade/leaderboard", params={"game": "deal-lineup"}).json()
    assert lb["entries"][0]["username"] == "deniz" and lb["entries"][0]["score"] == v["result"]["score"]
    assert act(c, sid, "next").status_code == 409


def test_api_lineup_daily_is_locked_until_classic_is_finished_for_logged_in(api):
    c, st, p = api
    st["uid"] = 1
    r = c.post("/api/arcade/deal/start", json={"variant": "lineup", "mode": "daily"})
    assert r.status_code == 409 and "Classic" in r.json()["detail"]
    sid = start(c)["session"]
    run_to_offer(c, sid)
    act(c, sid, "deal")
    ok = c.post("/api/arcade/deal/start", json={"variant": "lineup", "mode": "daily"})
    assert ok.status_code == 200 and ok.json()["variant"] == "lineup"
    assert c.post("/api/arcade/deal/start", json={"variant": "lineup", "mode": "daily"}).json()["session"] == ok.json()["session"]


# ── Misafir günlük tek oturum (localStorage silinse de) ─────────────────────

def _fresh_client(api):
    """Aynı uygulama, çerezsiz yeni tarayıcı."""
    c, st, _ = api
    return TestClient(c.app)


def test_guest_daily_clearing_local_storage_resumes_same_session(api):
    c, _, _ = api
    s1 = start(c)
    sid = s1["session"]
    assert "pa_gid" in c.cookies
    r = _fresh_client(api).post("/api/arcade/deal/start", json={"mode": "daily"})
    sc = r.headers["set-cookie"].lower()
    assert "pa_gid=" in sc and "httponly" in sc and "samesite=lax" in sc    # imzalı, JS'ten okunamaz
    s2 = start(c)                                                       # session göndermiyor = localStorage temizlendi
    assert s2["session"] == sid and s2["phase"] == "pick"
    v = act(c, sid, "pick", 3).json()
    s3 = start(c)
    assert s3["session"] == sid and s3["resumed"] is True               # ilerleme korunur


def test_guest_daily_cannot_replay_a_finished_game_after_clearing_storage(api):
    c, _, _ = api
    sid = start(c)["session"]
    run_to_offer(c, sid)
    done = act(c, sid, "deal").json()
    again = start(c)                                                    # localStorage yok, çerez var
    assert again["session"] == sid and again["phase"] == "done" and again["played"] is True
    assert again["result"]["score"] == done["result"]["score"]          # tekrar oynanmaz, aynı sonuç
    with DB.get_conn() as conn:
        assert conn.execute("SELECT COUNT(*) FROM deal_sessions WHERE mode='daily'").fetchone()[0] == 1


def test_guest_cookie_is_signed_and_tampering_gets_a_new_identity(api):
    c, _, _ = api
    sid = start(c)["session"]
    c2 = _fresh_client(api)
    r = c2.post("/api/arcade/deal/start", json={"mode": "daily"}, headers={"cookie": "pa_gid=forged.deadbeef"})
    assert r.json()["session"] != sid
    assert "pa_gid=" in r.headers["set-cookie"] and "forged" not in r.headers["set-cookie"]   # sahte çerez yenisiyle değişti
    again = c2.post("/api/arcade/deal/start", json={"mode": "daily"}, headers={"cookie": "pa_gid=forged.deadbeef"})
    assert again.json()["session"] != r.json()["session"]                       # sahte çerez her seferinde yeni kimlik; kimlik kazandırmaz


def test_guest_daily_ip_cap_stops_cookie_clearing_replays(api):
    sids = set()
    for _ in range(AR.GUEST_DAILY_IP_CAP):
        sids.add(start(_fresh_client(api))["session"])                  # her seferinde çerezsiz = "tarayıcı verisi silindi"
    assert len(sids) == AR.GUEST_DAILY_IP_CAP
    r = _fresh_client(api).post("/api/arcade/deal/start", json={"mode": "daily"})
    assert r.status_code == 429
    c = _fresh_client(api)
    assert c.post("/api/arcade/deal/start", json={"mode": "practice", "seed": "abcdef12"}).status_code == 200   # pratik etkilenmez


def test_logged_in_daily_flow_is_unchanged_by_guest_rules(api):
    c, st, _ = api
    st["uid"] = 1
    s1 = start(c)
    s2 = start(c)
    assert s1["session"] == s2["session"]
    assert "pa_gid" not in c.cookies                                    # girişliye misafir çerezi verilmez
