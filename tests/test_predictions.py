# -*- coding: utf-8 -*-
"""Predictions A: motor (pozisyon kuralları, konferans, 65 maç = ulaşılabilirlik, sezon başı ~20 maç), API (önbellek/mesaj/hareket)."""

import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

import api.db as DB  # noqa: E402
import api.predictions as AP  # noqa: E402
from config import predictions as cfg  # noqa: E402
from src import predictions as pr  # noqa: E402

ARCHS = ["Engine", "Hub", "Anchor", "Stopper", "Spacer", "Finisher"]


def table(team_games=82, per_team=9, seed=1) -> pd.DataFrame:
    r = np.random.default_rng(seed)
    rows, k = [], 0
    for t in cfg.TEAMS:
        for j in range(per_team):
            gp = int(team_games * r.uniform(0.55, 1.0)) if j else team_games      # her takımda tam katılımlı biri
            rows.append({"PLAYER_ID": k, "PLAYER_NAME": f"P{k:03d}", "TEAM_ABBREVIATION": t, "POSITION": ["PG", "SG", "SF", "PF", "C"][k % 5],
                         "GP": gp, "MIN": float(36 - j * 3), "PTS": 25 - j * 2.0, "REB": 5.0, "AST": 4.0, "STL": 1.0, "BLK": 0.8,
                         "BPM": float(r.normal(1, 3)), "DBPM": float(r.normal(0, 1.5)), "overall_score": float(r.uniform(0.2, 0.95)),
                         "primary_arch": ARCHS[k % 6], "score_Anchor": float(r.uniform()), "score_Stopper": float(r.uniform())})
            k += 1
    return pd.DataFrame(rows)


def standings(games=82) -> pd.DataFrame:
    rows = []
    for i, (abbr, (conf, slug)) in enumerate(cfg.TEAMS.items()):
        w = int(games * (0.3 + 0.4 * (i / 29)))
        rows.append({"TeamSlug": slug, "WINS": w, "LOSSES": games - w, "Conference": conf})
    return pd.DataFrame(rows)


@pytest.mark.parametrize("games", [82, 20])
def test_all_star_positions_and_conferences(games):
    d = pr.prepare(table(games), standings(games))
    a = pr.all_star(d)
    for conf, side in a.items():
        st = side["starters"]
        assert all(i["conf"] == conf for i in st + side["reserves"])
        assert sum(i["pos"] in cfg.GUARD_POS for i in st) == 2 and sum(i["pos"] in cfg.FRONT_POS for i in st) == 3
        assert len(side["reserves"]) == 7
        names = [i["name"] for i in st + side["reserves"]]
        assert len(set(names)) == 12


def test_65_game_rule_is_reachability_not_a_fixed_count():
    s = table(20)
    s.loc[0, ["TEAM_ABBREVIATION", "GP"]] = ["BOS", 20]
    s.loc[1, ["TEAM_ABBREVIATION", "GP"]] = ["BOS", 5]            # 20 maç oynandı, 5'e çıkmış: kalan 62 ile 67'ye ulaşabilir
    d = pr.prepare(s, standings(20))
    assert d.loc[1, "can_reach"]                                    # sezon başında 5 maç oynayan hâlâ uygun olabilir
    late = table(82)
    late.loc[1, ["TEAM_ABBREVIATION", "GP"]] = ["BOS", 64]
    dl = pr.prepare(late, standings(82))
    assert not dl.loc[1, "can_reach"] and not dl.loc[1, "on_pace"]  # sezon sonu: 64 → asla 65 olamaz
    late.loc[2, ["TEAM_ABBREVIATION", "GP"]] = ["BOS", 70]
    assert pr.prepare(late, standings(82)).loc[2, "on_pace"]


def test_pool_threshold_scales_with_team_games():
    early = pr.prepare(table(20), standings(20))
    late = pr.prepare(table(82), standings(82))
    assert early["in_pool"].sum() > 150 and late["in_pool"].sum() > 150      # sezon başı havuz boşalmaz
    assert (early.loc[early["in_pool"], "GP"] >= cfg.POOL_GP_SHARE * early.loc[early["in_pool"], "team_gp"]).all()


@pytest.mark.parametrize("games", [82, 20])
def test_mvp_ladder_all_nba_awards_shapes(games):
    d = pr.prepare(table(games), standings(games))
    lad = pr.mvp_ladder(d)
    assert [i["rank"] for i in lad] == list(range(1, 11))
    assert [i["score"] for i in lad] == sorted((i["score"] for i in lad), reverse=True)
    assert all(i["can_reach"] and i["why"].startswith(i["arch"]) and "card" in i for i in lad)
    n = pr.all_nba(d)
    flat = n["first"] + n["second"] + n["third"]
    assert [len(n[k]) for k in ("first", "second", "third")] == [5, 5, 5] and len({i["name"] for i in flat}) == 15
    aw = pr.awards(d, table(82, seed=9), {f"P{k:03d}" for k in range(0, 200)})
    assert set(aw) == {"dpoy", "sixth", "mip", "roy"}
    assert all(len(v["items"]) <= 5 for v in aw.values()) and aw["dpoy"]["items"]
    roy = aw["roy"]["items"]
    assert all(int(i["name"][1:]) >= 200 for i in roy)


def test_missing_standings_is_neutral_and_awards_report_missing_data():
    d = pr.prepare(table(30), None)
    assert d["team_win"].isna().all()
    assert len(pr.mvp_ladder(d)) == 10
    aw = pr.awards(d, None, None)
    assert aw["mip"]["items"] == [] and aw["mip"]["note"] and aw["roy"]["note"]


@pytest.fixture()
def api(monkeypatch):
    path = Path(tempfile.mkdtemp(prefix="pred_")) / "t.db"
    monkeypatch.setattr(DB, "DB_PATH", path)
    DB.init_db()
    AP._compute.cache_clear()
    tbl, st = table(30), standings(30)
    monkeypatch.setattr(AP, "_frame", lambda season, name: {"player_scores": tbl, "team_standings": st}.get(name))
    monkeypatch.setattr(AP.season_data, "current_season", lambda: "2026-27")
    monkeypatch.setattr(AP.season_data, "scored_seasons", lambda: ["2025-26", "2026-27"])
    app = FastAPI()
    app.include_router(AP.router)
    return TestClient(app), tbl


def test_api_kinds_and_unknown(api):
    c, _ = api
    assert c.get("/api/predictions/nope").status_code == 404
    mvp = c.get("/api/predictions/mvp").json()
    assert mvp["season"] == "2026-27" and len(mvp["items"]) == 10 and mvp["team_record"] is True
    assert c.get("/api/predictions/all-star").json()["East"]["starters"]
    assert len(c.get("/api/predictions/all-nba").json()["first"]) == 5
    assert "dpoy" in c.get("/api/predictions/awards").json()["awards"]


def test_api_mvp_movement_from_previous_snapshot(api, monkeypatch):
    c, _ = api
    first = c.get("/api/predictions/mvp").json()
    assert all(i["move"] is None for i in first["items"])
    # dünün görüntüsü: ilk iki sıra yer değiştirmiş + ilk sıradaki yoktu
    import json
    a, b = first["items"][0]["name"], first["items"][1]["name"]
    with DB.get_conn() as conn:
        conn.execute("DELETE FROM prediction_snapshots")
        conn.execute("INSERT INTO prediction_snapshots VALUES ('mvp','2026-27','2000-01-01',?,datetime('now'))",
                     (json.dumps({a: 2, b: 1}),))
    AP._compute.cache_clear()
    again = c.get("/api/predictions/mvp").json()["items"]
    by = {i["name"]: i for i in again}
    assert by[a]["move"] == 1 and by[b]["move"] == -1
    assert any(i["is_new"] for i in again[2:])


def test_api_no_data_returns_message(monkeypatch):
    AP._compute.cache_clear()
    monkeypatch.setattr(AP, "_frame", lambda season, name: None)
    monkeypatch.setattr(AP.season_data, "current_season", lambda: "2031-32")
    app = FastAPI()
    app.include_router(AP.router)
    out = TestClient(app).get("/api/predictions/mvp").json()
    assert out["items"] == [] and "isn't available" in out["message"]
