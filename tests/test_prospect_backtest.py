# -*- coding: utf-8 -*-
"""A2b: prospect backtest harness'i — sentetik veriyle (ağ yok, Torvik yok)."""
import numpy as np
import pandas as pd
import pytest

from src import prospect_backtest as pb


def test_norm_name():
    assert pb.norm_name("Luka Dončić") == "luka doncic"
    assert pb.norm_name("Gary Payton II") == "gary payton"
    assert pb.norm_name("D'Angelo Russell") == pb.norm_name("DAngelo Russell")
    assert pb.norm_name("Karl-Anthony Towns") == "karl anthony towns"


def test_nba_outcome_mp_agirlikli_ve_oynamayan():
    d = pd.DataFrame({"DRAFT_YEAR": 2015, "PICK": [1, 2, 3], "PLAYER_NAME": ["A B", "C D", "E F"], "COLLEGE": "X"})
    b = {"2015-16": pd.DataFrame({"PLAYER_NAME": ["A B", "C D"], "MP": [1000.0, 100.0], "BPM": [2.0, 5.0]}),
         "2016-17": pd.DataFrame({"PLAYER_NAME": ["A B"], "MP": [3000.0], "BPM": [6.0]})}
    o = pb.nba_outcome(d, b)
    assert abs(o.loc[0, "nba_bpm3"] - (2 * 1000 + 6 * 3000) / 4000) < 1e-9          # dakika-ağırlıklı
    assert o.loc[1, "y_all"] == pb.REPLACEMENT_BPM and np.isnan(o.loc[1, "y_played"])  # <MIN_MP → replacement
    assert o.loc[2, "y_all"] == pb.REPLACEMENT_BPM                                     # hiç oynamadı


def test_match_ayni_adda_kolej_ve_yok():
    d = pd.DataFrame({"DRAFT_YEAR": 2015, "PICK": [1, 2], "PLAYER_NAME": ["Chris Smith", "Yok Kişi"], "COLLEGE": ["Duke", "Z"],
                      "y_all": [1.0, 2.0], "y_played": [1.0, 2.0], "nba_mp3": [900.0, 900.0], "nba_bpm3": [1.0, 2.0]})
    p = pd.DataFrame({"PLAYER_NAME": ["Chris Smith", "Chris Smith"], "TEAM_ABBREVIATION": ["Louisville", "Duke"], "GP": [30, 30]})
    m = pb.match_prospects(d, p)
    assert len(m) == 1 and m.iloc[0]["TEAM_ABBREVIATION"] == "Duke"


def _sim(n=600, seed=0):
    rng = np.random.default_rng(seed)
    pool = pd.DataFrame({"OBPM": rng.normal(size=n), "PTS": rng.normal(size=n), "CONF_ADJEM": rng.normal(size=n),
                         "DRAFT_YEAR": rng.integers(2010, 2022, n), "PICK": rng.integers(1, 61, n)})
    f = pb.pct_features(pool)
    # gerçek sinyal: SOS'a ağırlık veriyor (mevcut w_sos=0.4'ten fazla) + gürültü
    f["y_all"] = 4 * (0.3 * f["p_obpm"] + 0.2 * f["p_pts"] + 0.5 * f["p_sos"]) + rng.normal(0, 0.5, n)
    f["prospect_floor"] = pb.floor_from(f)
    f["prospect_grade"] = f["prospect_floor"]
    return f


def test_weight_search_planli_etkiyi_bulur_ve_holdout_raporlar():
    f = _sim()
    tr, te = f[f["DRAFT_YEAR"] <= 2016], f[f["DRAFT_YEAR"] > 2016]
    r = pb.weight_search(tr, te)
    assert r["best_train"]["train"] >= r["current"]["train"]            # arama mevcut ağırlığı geçer/eşitler
    assert r["best_train"]["w_prod"] <= 0.6                              # SOS'a daha çok pay yönü
    assert r["holdout_gain"] > -0.05                                      # holdout'ta belirgin kötüleşme yok
    assert r["test_n"] == len(te) and r["train_n"] == len(tr)


def test_evaluate_ve_partial():
    f = _sim()
    e = pb.evaluate(f)
    assert e["prospect_floor"] > 0.5 and e["n"] == len(f)
    # x ve y yalnız ortak ctrl'den besleniyorsa: ham korelasyon yüksek, ctrl çıkarılınca ~0
    rng = np.random.default_rng(1)
    c = rng.normal(size=500)
    x, y = c + rng.normal(0, 0.3, 500), c + rng.normal(0, 0.3, 500)
    assert pb.spearman(x, y) > 0.8 and abs(pb.partial_spearman(x, y, c)) < 0.15


def test_run_ham_veri_yoksa_blocked(tmp_path, monkeypatch):
    monkeypatch.setattr(pb, "DATA", tmp_path)
    pd.DataFrame({"DRAFT_YEAR": [2015], "PICK": [1], "PLAYER_NAME": ["A B"], "COLLEGE": ["X"]}).to_parquet(tmp_path / "draft__2015.parquet")
    r = pb.run(2015, 2015, 2015)
    assert r["status"] == "blocked" and r["missing_years"] == [2015]
