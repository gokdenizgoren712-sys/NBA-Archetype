# -*- coding: utf-8 -*-
"""B3: RAPM — gözlem çiftleme, simülasyonla geri kazanım, prior, işaret sözleşmesi, türetme + API."""
import numpy as np
import pandas as pd
import pytest

from src.pbp import derived, rapm


def sim_obs(T=8, per=10, games=900, segs=30, seed=1, noise=1.1):
    rng = np.random.default_rng(seed)
    pl = [t * 100 + i for t in range(T) for i in range(per)]
    O = {p: rng.normal(0, 1.5) for p in pl}
    D = {p: rng.normal(0, 1.5) for p in pl}                     # D: ÖNLEDİĞİ sayı (pozitif iyi)
    team_pl = {t: [p for p in pl if p // 100 == t] for t in range(T)}
    rows = []
    for g in range(games):
        a, b = rng.choice(T, 2, replace=False)
        for _ in range(segs):
            la = tuple(sorted(rng.choice(team_pl[a], 5, replace=False).tolist()))
            lb = tuple(sorted(rng.choice(team_pl[b], 5, replace=False).tolist()))
            poss = float(rng.integers(3, 14))
            for off, dfn, ot, dt in ((la, lb, a, b), (lb, la, b, a)):
                mu = 112 + sum(O[p] for p in off) - sum(D[p] for p in dfn)
                rows.append((f"{g:010d}", int(ot), int(dt), off, dfn, poss, max(0.0, rng.normal(mu * poss / 100, np.sqrt(poss) * noise)), poss * 20))
    return pd.DataFrame(rows, columns=rapm.OBS_COLS), O, D


@pytest.fixture(scope="module")
def sim():
    obs, O, D = sim_obs()
    return obs, O, D, rapm.fit(obs)


def test_geri_kazanim_ve_isaret(sim):
    obs, O, D, r = sim
    pid = r["players"]
    assert np.corrcoef([O[p] for p in pid], r["O"])[0, 1] > 0.7
    assert np.corrcoef([D[p] for p in pid], r["D"])[0, 1] > 0.7          # D pozitif = iyi savunma (işaret sözleşmesi)
    assert np.allclose(r["rapm"], r["O"] + r["D"])
    assert abs(r["intercept"] - 112) < 1.5


def test_cv_alanlari(sim):
    r = sim[3]
    assert r["lam"] in rapm.LAMBDAS and r["prior_scale"] == 0.0         # prior verilmedi
    assert r["r2"] > 0 and r["cv_mse"] < r["null_mse"]


def test_prior_az_veride_yardim_eder():
    obs, O, D = sim_obs(games=40, seed=5)                               # az veri → prior değerli
    pid = sorted({p for t in obs["off_players"] for p in t})
    base = rapm.fit(obs)
    prior_O = {p: O[p] * 0.9 for p in pid}
    prior_D = {p: D[p] * 0.9 for p in pid}
    withp = rapm.fit(obs, prior_O, prior_D)
    truth = np.array([O[p] + D[p] for p in withp["players"]])
    assert withp["prior_scale"] > 0
    assert np.corrcoef(truth, withp["rapm"])[0, 1] > np.corrcoef(truth, base["rapm"])[0, 1]


def test_observations_ciftleme():
    seg = pd.DataFrame([
        dict(game_id="g1", team_id=1, players=(1, 2, 3, 4, 5), secs=60.0, pts_for=4.0, pts_against=2.0, poss_for=2.0, poss_against=1.0),
        dict(game_id="g1", team_id=2, players=(6, 7, 8, 9, 10), secs=60.0, pts_for=2.0, pts_against=4.0, poss_for=1.0, poss_against=2.0),
        dict(game_id="g2", team_id=1, players=(1, 2, 3, 4, 5), secs=60.0, pts_for=0.0, pts_against=0.0, poss_for=1.0, poss_against=1.0),   # tek satır → atılır
    ])
    o = rapm.observations(seg)
    assert len(o) == 2 and set(o["game_id"]) == {"g1"}
    a = o[o["off_team"] == 1].iloc[0]
    assert tuple(a["def_players"]) == (6, 7, 8, 9, 10) and a["pts"] == 4.0 and a["poss"] == 2.0
    # farklı süre → çift doğrulanamaz → maç atılır
    bad = seg.iloc[:2].copy()
    bad.loc[1, "secs"] = 30.0
    assert rapm.observations(bad).empty
    assert rapm.observations(pd.DataFrame()).empty


def test_fit_bos():
    assert rapm.fit(pd.DataFrame(columns=rapm.OBS_COLS))["ok"] is False
    assert rapm.to_frame({"ok": False}, pd.DataFrame(columns=rapm.OBS_COLS), "2024-25").empty


def test_onceki_sezon_etiketi():
    assert derived._prev_season("2024-25") == "2023-24"
    assert derived._prev_season("2000-01") == "1999-00"
