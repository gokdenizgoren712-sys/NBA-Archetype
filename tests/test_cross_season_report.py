# -*- coding: utf-8 -*-
import numpy as np
import pandas as pd

from src import cross_season_report as cs


def _tab(x, n, age, ids):
    return pd.DataFrame({"PLAYER_ID": ids, "score_Engine": np.clip(x, 0, 1), "GP": 50.0, "MIN": n / 50.0, "AGE": age})


def test_harman_gurultulu_olcumde_kazanir_trend_duz_veride_zarar():
    rng = np.random.default_rng(0)
    n = 400
    ids = np.arange(n)
    true = rng.uniform(0.2, 0.8, n)
    age = rng.uniform(20, 32, n)
    obs = lambda: true + rng.normal(0, 0.12, n)          # her sezon bağımsız ölçüm gürültüsü, gerçek düzey sabit
    p, c = _tab(obs(), 2000.0, age, ids), _tab(obs(), 2000.0, age, ids)
    nx = _tab(true + rng.normal(0, 0.02, n), 2000.0, age, ids)
    rows = pd.DataFrame(cs.triple_stats(p, c, nx, nouns=["Engine"]))
    a = rows[rows["group"] == "all"].set_index("pred")
    assert a.loc["blend_1.0", "d_mse"] < 0 and a.loc["blend_1.0", "d_rho"] > 0      # gürültü ortalaması
    assert a.loc["trend_0.5", "d_mse"] > 0                                           # sabit düzeyde trend ekstrapolasyonu zarar


def test_onceki_sezon_yoksa_raw():
    rng = np.random.default_rng(1)
    n = 200
    ids = np.arange(n)
    x = rng.uniform(size=n)
    c = _tab(x, 2000.0, 22.0, ids)
    p = _tab(x, 2000.0, 22.0, ids + 10_000)            # kimse eşleşmez
    nx = _tab(x, 2000.0, 22.0, ids)
    r = pd.DataFrame(cs.triple_stats(p, c, nx, nouns=["Engine"]))
    a = r[(r["group"] == "all")]
    assert (a["d_rho"].abs() < 1e-9).all() and (a["d_mse"].abs() < 1e-12).all()
