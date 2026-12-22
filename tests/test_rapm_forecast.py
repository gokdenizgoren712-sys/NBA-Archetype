import numpy as np
import pandas as pd

from src import rapm_forecast as rf


def _synth():
    rng = np.random.default_rng(0)
    rows, sc = [], []
    seasons = ["2013-14", "2014-15", "2015-16", "2016-17", "2017-18", "2018-19", "2019-20", "2020-21"]
    skill = rng.normal(size=80)
    for i, s in enumerate(seasons):
        for pid in range(80):
            f = skill[pid] + rng.normal(0, .3)
            sc.append({"PLAYER_ID": pid, "season": s, "score_A": f + rng.normal(0, .2), "score_B": rng.normal(), "overall_score": f, "BPM": f, "OBPM": f, "DBPM": 0.0, "MIN": 25.0, "GP": 60, "AGE": 26})
            if i > 0:
                rows.append({"season": s, "person_id": pid, "name": f"P{pid}", "team": "AAA", "poss_off": 3000.0, "poss_def": 3000.0,
                             "O": skill[pid], "D": 0.5 * skill[pid], "RAPM": 1.5 * skill[pid] + rng.normal(0, .3), "fit_games": 1300, "fit_r2": 0.01})
    return pd.DataFrame(rows), pd.DataFrame(sc)


def test_pairs_evaluate_and_gain():
    rapm, scores = _synth()
    pairs = rf.build_pairs(rapm, scores)
    assert len(pairs) > 300 and {"last_RAPM", "score_A", "overall_score"} <= set(pairs.columns)
    ev = rf.evaluate(pairs, "RAPM", test_from="2018-19")
    assert ev["models"]["M2_arch+overall+bpm+min+age"]["all"]["pearson"] > 0.7
    assert ev["models"]["B_last_rapm"]["common_subset"]["n"] > 100
    g = rf.paired_gain(pairs, "RAPM", test_from="2018-19", n_boot=50)
    assert g["n"] > 100 and g["r2_diff_M3_minus_last_rapm"]["ci95"][0] <= g["r2_diff_M3_minus_last_rapm"]["est"] <= g["r2_diff_M3_minus_last_rapm"]["ci95"][1]
    a = rf.autocorr_check(rapm, scores.assign(season=scores["season"]))
    assert a["n"] > 100 and a["rapm_autocorr"] > 0.5


def test_prev():
    assert rf._prev("2000-01") == "1999-00" and rf._prev("2025-26") == "2024-25"
