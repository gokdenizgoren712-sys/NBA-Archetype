# -*- coding: utf-8 -*-
"""Tek maç simülatörü (src/fantasy/matchup.py): sentetik reyting + kadro; ağ ve gerçek veri gerekmez (backtest hariç, yerel parquet)."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, Path(__file__).resolve().parents[1].as_posix())

from src.fantasy import matchup as mu  # noqa: E402

PAR = {"n0": 5, "hfa": 2.2, "sigma_margin": 13.0, "sigma_total": 18.5, "rho": 0.0}


def ratings(strong="AAA", weak="BBB", games=24):
    teams = {a: {"games": games, "ortg": 115.0, "drtg": 115.0, "pace": 98.0, "mov": 0.0, "w": 12, "l": 12, "conf": None} for a in mu.TEAMS}
    teams["BOS"].update(ortg=119.0, drtg=110.0)
    teams["SAS"].update(ortg=115.0, drtg=115.0)
    return {"teams": teams, "league": {"ortg": 115.0, "drtg": 115.0, "pace": 98.0}, "as_of": "2026-12-08", "source": "test"}


def proj():
    rows = []
    for team in ("BOS", "SAS"):
        for i in range(12):
            mpg = 36 - 2.2 * i
            rows.append({"TEAM": team, "PLAYER_NAME": f"{team} Player{i}", "PROJ_MPG": mpg, "PTS": 0.55 * mpg, "REB": 0.17 * mpg,
                         "AST": 0.11 * mpg, "STL": 0.03 * mpg, "BLK": 0.02 * mpg, "FG3M": 0.06 * mpg})
    return pd.DataFrame(rows)


def rosters(out_h=(), q_h=None):
    p = proj()
    return mu.build_roster(p, "BOS", list(out_h), q_h or {}), mu.build_roster(p, "SAS", [], {})


def test_resolve_team_variants_and_errors():
    assert mu.resolve_team("bos") == "BOS" and mu.resolve_team("Boston Celtics") == "BOS" and mu.resolve_team("spurs") == "SAS"
    with pytest.raises(ValueError):
        mu.resolve_team("Nowhere")


def test_expected_points_neutral_symmetry_hfa_and_shrink():
    r = ratings()
    n = mu.expected_points(r, "SAS", "ATL", True, 5, 2.2)
    assert n["E_home"] == pytest.approx(n["E_away"])                       # eşit reytingler + nötr saha
    h = mu.expected_points(r, "SAS", "ATL", False, 5, 2.2)
    assert h["E_home"] - h["E_away"] == pytest.approx(2.2)
    strong = mu.expected_points(r, "BOS", "SAS", True, 5, 2.2)
    assert strong["E_home"] > strong["E_away"] + 3
    early = ratings(games=3)                                               # az oyun → lige doğru çok küçülür
    e = mu.expected_points(early, "BOS", "SAS", True, 20, 2.2)
    assert 0 < e["E_home"] - e["E_away"] < strong["E_home"] - strong["E_away"]


def test_parse_bref_ratings_synthetic_table():
    rows = [{"Rk": i, "Team": name + ("*" if i % 2 else ""), "W": 12.0, "L": 12.0, "MOV": 0.0, "ORtg": 115.0 + i / 10, "DRtg": 115.0, "Pace": 98.0}
            for i, name in enumerate(mu.TEAMS.values())]
    html = pd.DataFrame(rows).to_html(index=False)
    out = mu.parse_bref_ratings(html)
    assert len(out["teams"]) == 30 and out["teams"]["BOS"]["games"] == 24 and out["league"]["pace"] == pytest.approx(98.0)
    with pytest.raises(ValueError):
        mu.parse_bref_ratings("<table><tr><th>a</th></tr><tr><td>1</td></tr></table>")


def test_simulation_is_seeded_and_calibrated():
    h, a = rosters()
    s1 = mu.simulate(ratings(), h, a, 40000, True, seed=3, par=PAR)
    s2 = mu.simulate(ratings(), h, a, 40000, True, seed=3, par=PAR)
    assert (s1["home_pts"] == s2["home_pts"]).all()
    margin = s1["home_pts"] - s1["away_pts"]
    assert (margin != 0).all()                                             # beraberlik yok
    assert abs(margin.std() - 13.0) < 1.0
    assert 0.045 < s1["ot"].mean() < 0.075                                 # uzatma ≈ %6
    ex = s1["expected"]
    assert 0 < (s1["home_pts"] + s1["away_pts"]).mean() - (ex["E_home"] + ex["E_away"]) < 2.5      # fark = uzatma puanları (~+1.4)
    assert s1["home_win"].mean() > 0.6                                     # BOS güçlü


def test_injuries_questionable_and_home_court_move_win_prob():
    r = ratings()
    base = mu.simulate(r, *rosters(), 30000, True, 1, PAR)["home_win"].mean()
    out = mu.simulate(r, *rosters(out_h=["BOS Player0"]), 30000, True, 1, PAR)["home_win"].mean()
    q = mu.simulate(r, *rosters(q_h={"BOS Player0": 0.5}), 30000, True, 1, PAR)["home_win"].mean()
    assert out < q < base
    h = mu.simulate(r, *rosters(), 30000, False, 1, PAR)["home_win"].mean()
    assert h > base
    with pytest.raises(ValueError):
        mu.build_roster(proj(), "BOS", ["Nobody Here"], {})
    # başka takımın aynı soyadlı oyuncusu karışmaz: "SAS Player1" BOS kadrosunda bulunmamalı
    with pytest.raises(ValueError):
        mu.build_roster(proj(), "BOS", ["SAS Player1"], {})


def test_player_stats_are_coherent():
    r = ratings()
    hr, ar = rosters(out_h=["BOS Player1"])
    s = mu.simulate(r, hr, ar, 20000, True, 2, PAR)
    R, st = s["players"]["BOS"]
    i_out = R.names.index("BOS Player1")
    assert st["PTS"][:, i_out].sum() == 0 and st["MIN"][:, i_out].sum() == 0
    assert 0.9 < (st["PTS"].sum(1) / s["home_pts"]).mean() < 1.03          # oyuncu puanları takım toplamıyla tutarlı
    assert np.allclose(st["MIN"].sum(1)[~s["ot"]], 240.0, atol=1.0)
    assert (st["PRA"] == st["PTS"] + st["REB"] + st["AST"]).all()
    assert (st["PTS"] >= 3 * st["FG3M"]).all()
    ex = s["players"]["BOS"][1]["PTS"][:, 0].mean()
    assert 10 < ex < 40


def test_summary_monotonic_thresholds_and_watchlist():
    s = mu.simulate(ratings(), *rosters(), 30000, True, 5, PAR)
    res = mu.summarize(s, "BOS", "SAS", True)
    over = list(res["total_over"].values())
    assert over == sorted(over, reverse=True)
    assert abs(sum(res["win_prob"].values()) - 1.0) < 1e-6
    assert res["cover_prob"]["BOS -2.5"] >= res["cover_prob"]["BOS -9.5"]
    p = res["players"]["BOS Player0"]
    for stat in ("PTS", "REB", "AST", "FG3M", "PRA"):
        o = list(p[stat]["over"].values())
        assert o == sorted(o, reverse=True) and p[stat]["p10"] <= p[stat]["median"] <= p[stat]["p90"]
    assert res["watch"] and {"player", "team", "why", "corr_win"} <= res["watch"][0].keys()
    txt = mu.turkish_summary(res)
    assert "Kazanma ihtimali" in txt and "Uzatma" in txt


def test_run_writes_report_json_summary_and_charts(tmp_path):
    pytest.importorskip("matplotlib")
    res = mu.run("BOS", "SAS", 5000, True, "2026-12-08", out="BOS Player0", questionable="SAS Player1:0.5", seed=0,
                 outdir=tmp_path, ratings=ratings(), proj=proj())
    assert (tmp_path / "result.json").exists() and (tmp_path / "report.md").exists() and (tmp_path / "ozet_tr.txt").exists()
    assert len(res["charts"]) == 4 and all((tmp_path / c).exists() for c in res["charts"])
    assert res["players"]["BOS Player0"]["out"] and res["players"]["SAS Player1"]["p_play"] == 0.5
    with pytest.raises(ValueError):
        mu.run("BOS", "BOS", 100, True, outdir=None, ratings=ratings(), proj=proj())
    with pytest.raises(ValueError):
        mu.run("BOS", "SAS", 100, True, out="Zzz Qqq", outdir=None, ratings=ratings(), proj=proj())


def test_50k_sims_fast():
    import time
    t = time.time()
    mu.simulate(ratings(), *rosters(), 50000, True, 0, PAR)
    assert time.time() - t < 30


def test_backtest_team_layer_beats_coin_flip():
    if not (mu.DATA / "nba_hist_games.parquet").exists():
        pytest.skip("hist games missing")
    b = mu.backtest(seasons=("2023-24", "2024-25"), write=False)
    assert b["games"] > 1500 and b["win_prob"]["brier"] < 0.25 and b["total"]["mae"] < b["total"]["mae_league_avg_baseline"]
