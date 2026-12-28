# -*- coding: utf-8 -*-
"""Games / Chemistry Puzzle: deterministik puzzle, 252 kombinasyonun en iyisi, skor sızıntısı yok, günlük tek deneme."""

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
from src.arcade import chemistry as ch  # noqa: E402
from src.arcade import common  # noqa: E402
from src.arcade.higher_lower import CORE_ARCHETYPES  # noqa: E402


def table(n=80, seed=3) -> pd.DataFrame:
    r = np.random.default_rng(seed)
    rows = []
    for i in range(n):
        rows.append({"PLAYER_NAME": f"Player {i}", "TEAM_ABBREVIATION": "BOS", "POSITION": ["PG", "SG", "SF", "PF", "C"][i % 5],
                     "GP": 40 + i % 30, "MIN": 22 + i % 10, "overall_score": float(r.uniform(0.3, 0.95)),
                     "primary_arch": CORE_ARCHETYPES[i % 12], **{f"score_{a}": float(r.uniform(0.05, 1.0)) for a in CORE_ARCHETYPES}})
    return pd.DataFrame(rows)


@pytest.fixture(scope="module")
def puzzle():
    return ch.build_puzzle(table(), "2026-12-07")


def test_puzzle_is_deterministic_and_day_dependent():
    t = table()
    a, b = ch.build_puzzle(t, "2026-12-07"), ch.build_puzzle(t, "2026-12-07")
    c = ch.build_puzzle(t, "2026-12-08")
    names = lambda p: [x["PLAYER_NAME"] for x in p["players"]]
    assert names(a) == names(b) and a["core"] == b["core"] and names(a) != names(c)


def test_puzzle_has_ten_distinct_players_and_a_good_five_inside(puzzle):
    names = [p["PLAYER_NAME"] for p in puzzle["players"]]
    assert len(names) == len(set(names)) == 10
    combos = ch.all_combos(puzzle)
    assert len(combos) == 252
    core = tuple(puzzle["core"])
    cs = next(s for s, c in combos if c == core)
    ranks = sorted(s for s, _ in combos)
    assert cs >= ranks[int(len(ranks) * 0.5)]                  # çekirdek beşli üst yarıda (tohumlu üst dilimden)


def test_best_is_really_the_max_over_all_252(puzzle):
    combos = ch.all_combos(puzzle)
    best_s, best_c = combos[0]
    brute = max(ch.combo_score(puzzle["players"], c) for c in __import__("itertools").combinations(range(10), 5))
    assert best_s == pytest.approx(brute)
    names = [puzzle["players"][i]["PLAYER_NAME"] for i in best_c]
    j = ch.judge(puzzle, names, combos=combos)
    assert j["pct"] == 100.0 and j["is_best"] and j["rank"] == 1


def test_judge_percentages_and_validation(puzzle):
    names = [p["PLAYER_NAME"] for p in puzzle["players"]]
    worst = ch.all_combos(puzzle)[-1][1]
    j = ch.judge(puzzle, [names[i] for i in worst])
    assert j["pct"] == 0.0 and j["rank"] == 252 and j["raw_pct"] > 50          # min-max: en kötü beşli 0, ham yüzde yüksek kalır
    assert j["mine"]["notes"]["clashes"] and j["best"]["notes"]["fits"]
    for bad in (names[:4], names[:4] + [names[0]], names[:4] + ["Nobody"]):
        with pytest.raises(ValueError):
            ch.judge(puzzle, bad)


def test_pct_is_min_max_normalised_over_all_252(puzzle):
    combos = ch.all_combos(puzzle)
    best, worst = combos[0][0], combos[-1][0]
    mid_s, mid_c = combos[len(combos) // 2]
    j = ch.judge(puzzle, [puzzle["players"][i]["PLAYER_NAME"] for i in mid_c], combos=combos)
    assert j["pct"] == pytest.approx(100 * (mid_s - worst) / (best - worst), abs=0.06)
    assert 0 < j["pct"] < 100 and j["raw_pct"] > j["pct"]


def test_pct_is_100_when_all_combos_tie(puzzle):
    flat = [(0.8, c) for _, c in ch.all_combos(puzzle)]
    names = [puzzle["players"][i]["PLAYER_NAME"] for i in flat[0][1]]
    assert ch.judge(puzzle, names, combos=flat)["pct"] == 100.0


def test_public_puzzle_has_no_scores(puzzle):
    pub = ch.public_puzzle(puzzle)
    assert all(set(p) == {"name", "team", "pos", "arch", "card"} for p in pub)
    assert all("score" not in repr(p).lower() for p in pub)


def test_share_text_has_no_names():
    t = ch.share_text(94.2, 5, "primaryarch.net/basketball/game/chemistry")
    assert t == "Chemistry 94% 🧪 · 5/5 archetypes\nprimaryarch.net/basketball/game/chemistry"


# ── API ─────────────────────────────────────────────────────────────────────

@pytest.fixture()
def api(monkeypatch):
    path = Path(tempfile.mkdtemp(prefix="chem_")) / "t.db"
    monkeypatch.setattr(DB, "DB_PATH", path)
    DB.init_db()
    with DB.get_conn() as c:
        c.executemany("INSERT INTO users(id,email,username,hashed_password) VALUES(?,?,?,'x')", [(1, "a@t", "selin"), (2, "b@t", "deniz")])
    monkeypatch.setattr(AR, "chem_source", lambda mode, key: (table(), None, "2025-26"))
    AR._chem_state.cache_clear()
    app = FastAPI()
    app.include_router(AR.router)
    st = {"uid": None}
    app.dependency_overrides[get_optional_user] = lambda: ({"sub": str(st["uid"])} if st["uid"] else None)
    yield TestClient(app), st
    AR._chem_state.cache_clear()


def names_of(c, **params):
    return [p["name"] for p in c.get("/api/arcade/chem/puzzle", params=params).json()["players"]]


def test_api_puzzle_does_not_leak(api):
    c, _ = api
    r = c.get("/api/arcade/chem/puzzle", params={"mode": "daily"}).json()
    assert r["size"] == 5 and len(r["players"]) == 10 and r["season"] == "2025-26"
    blob = repr(r).lower()
    assert "score" not in blob and "core" not in blob and "best" not in blob
    assert c.get("/api/arcade/chem/puzzle", params={"mode": "practice"}).status_code == 422
    assert c.get("/api/arcade/chem/puzzle", params={"mode": "daily", "day": "2020-01-01"}).status_code == 409


def test_api_submit_reveals_best_five_and_validates(api):
    c, _ = api
    names = names_of(c)
    r = c.post("/api/arcade/chem/submit", json={"mode": "daily", "names": names[:5]}).json()
    assert 0 <= r["pct"] <= 100 and len(r["best"]["players"]) == 5 and r["saved"] is False
    assert r["share"].startswith("Chemistry ") and names[0] not in r["share"]
    assert c.post("/api/arcade/chem/submit", json={"mode": "daily", "names": names[:4] + ["x"]}).status_code == 422
    assert c.post("/api/arcade/chem/submit", json={"mode": "daily", "names": names[:4]}).status_code == 422


def test_api_daily_single_try_and_status_replay(api):
    c, st = api
    names = names_of(c)
    st["uid"] = 1
    first = c.post("/api/arcade/chem/submit", json={"mode": "daily", "names": names[:5]}).json()
    assert first["saved"] and first["rank_board"] == {"place": 1, "of": 1}
    again = c.post("/api/arcade/chem/submit", json={"mode": "daily", "names": names[5:]}).json()
    assert again["already_played"] and not again["saved"] and again["pct"] == first["pct"]
    s = c.get("/api/arcade/status", params={"game": "chemistry"}).json()
    assert s["played"] and s["score"] == first["pct"] and s["detail"]["best"]["players"]
    with DB.get_conn() as conn:
        assert conn.execute("SELECT COUNT(*) FROM arcade_runs WHERE game='chemistry'").fetchone()[0] == 1


def test_api_practice_unlimited_and_leaderboards(api):
    c, st = api
    st["uid"] = 2
    pn = names_of(c, mode="practice", seed="abcdef12")
    assert pn == names_of(c, mode="practice", seed="abcdef12")
    assert pn != names_of(c, mode="practice", seed="zzzzzz99")
    for _ in range(2):
        r = c.post("/api/arcade/chem/submit", json={"mode": "practice", "seed": "abcdef12", "names": pn[:5]}).json()
        assert r["saved"]
    daily = c.post("/api/arcade/chem/submit", json={"mode": "daily", "names": names_of(c)[:5]}).json()
    day = common.day_key()
    lb = c.get("/api/arcade/leaderboard", params={"game": "chemistry", "day": day}).json()
    assert lb["entries"] == [{"rank": 1, "username": "deniz", "score": daily["pct"]}]
    allt = c.get("/api/arcade/leaderboard", params={"game": "chemistry"}).json()
    assert allt["mode"] == "practice" and allt["entries"][0]["username"] == "deniz"
    assert c.get("/api/arcade/leaderboard", params={"game": "chemistry", "mode": "endless"}).status_code == 422
    assert c.post("/api/arcade/runs", json={"game": "chemistry", "mode": "daily", "picks": []}).status_code == 422


def test_min_gp_scales_early_season():
    # Aralık: takımlar ~22 maç oynamışken 35 maç şartı havuzu boşaltıyordu (canlı 500, 2026-12-08)
    assert ch.min_gp(pd.Series([22, 10, 5])) == 9
    assert ch.min_gp(pd.Series([82, 40])) == ch.MIN_GP
    assert ch.min_gp(pd.Series([3])) == 1


def test_early_season_table_builds_puzzle():
    rs = np.random.default_rng(0)
    archs = ["Engine", "Spacer", "Anchor", "Finisher", "Hub", "Stopper", "Force", "Creator"]
    rows = [{"PLAYER_NAME": f"P{i}", "TEAM_ABBREVIATION": "AAA", "GP": int(rs.integers(12, 23)), "MIN": 28.0,
             "primary_arch": archs[i % len(archs)], "overall_score": float(rs.random())} for i in range(40)]
    assert len(ch.eligible(pd.DataFrame(rows))) >= ch.POOL_SIZE


def test_affinity_or_none_no_recursion():
    """Regresyon: real_lineups -> _affinity_or_none -> blended -> lineups_with_archs -> real_lineups döngüsü soğuk isteği
    dakikalarca kilitliyordu (Chemistry 524). Çift dakikaları artık fit'siz ayrı önbellekte; soğuk çağrı saniyeler."""
    import time
    import api.main as m
    for f in (m._lineup_pair_minutes, m._load_real_lineups, m._load_lineups_with_archs):
        f.cache_clear()
    t = time.time()
    m._affinity_or_none()
    assert time.time() - t < 15
    t = time.time()
    m._affinity_or_none()
    assert time.time() - t < 1


def lopsided(n=80) -> pd.DataFrame:
    """Canlı 2026-27'deki gibi: aday havuzunun çoğu Engine/SG."""
    t = table(n)
    t.loc[t.index % 3 != 0, "primary_arch"] = "Engine"
    t.loc[t.index % 3 != 0, "POSITION"] = "SG"
    return t


@pytest.mark.parametrize("day", [f"2026-12-{d:02d}" for d in range(1, 15)])
def test_puzzle_is_diverse_even_when_pool_is_lopsided(day):
    pz = ch.build_puzzle(lopsided(), day)
    assert len(pz["players"]) == ch.POOL_SIZE and len(pz["core"]) == ch.TEAM
    assert len({p["primary_arch"] for p in pz["players"]}) >= ch.MIN_ARCHS
    assert len({p["POSITION"] for p in pz["players"]}) >= ch.MIN_POS


def test_public_cards_carry_season_when_given():
    pz = ch.build_puzzle(table(), "2026-12-07")
    assert all(c["card"]["SEASON"] == "1997-98" for c in ch.public_puzzle(pz, "1997-98"))
    assert all("SEASON" not in c["card"] for c in ch.public_puzzle(pz))
