# -*- coding: utf-8 -*-
"""B2: çift sayım raporu — sentetik: ikiz metrik, baskın metrik, ters yönlü çift."""
import numpy as np
import pandas as pd

from src import collinearity_report as cr


def test_ikiz_metrik_ve_pay_ve_ters_yon():
    rng = np.random.default_rng(0)
    n = 500
    a = rng.normal(size=n)
    df = pd.DataFrame({"A": a, "A_TWIN": a + rng.normal(0, 0.05, n), "B": rng.normal(size=n), "C": a + rng.normal(0, 0.1, n)})
    sig = {"N": {"metrics": {"A": {"w": 0.3, "higher": True}, "A_TWIN": {"w": 0.3, "higher": True},
                             "B": {"w": 0.4, "higher": True}}},
           "OPP": {"metrics": {"A": {"w": 0.5, "higher": True}, "C": {"w": 0.5, "higher": False}}}}
    rep = cr.analyze(df, sig, 0.8, 0.5)
    assert any({p["a"], p["b"]} == {"A", "A_TWIN"} and p["r"] > 0.95 for p in rep["N"]["pairs"])
    assert abs(sum(rep["N"]["shares"].values()) - 1.0) < 5e-3                 # paylar toplamı 1
    assert rep["N"]["shares"]["B"] < 0.4 < rep["N"]["shares"]["A"] + rep["N"]["shares"]["A_TWIN"]   # ikiz çift ağırlığı şişirir
    assert rep["OPP"]["opposing"] and rep["OPP"]["opposing"][0]["r"] < -0.8
    md = cr.to_markdown(rep, "test", 0.8, 0.5)
    assert "OPP" in md and "Ters yönlü" in md


def test_baskin_metrik_bayragi():
    rng = np.random.default_rng(1)
    df = pd.DataFrame({"X": rng.normal(size=300), "Y": rng.normal(size=300)})
    rep = cr.analyze(df, {"D": {"metrics": {"X": {"w": 0.9, "higher": True}, "Y": {"w": 0.1, "higher": True}}}}, 0.8, 0.5)
    assert rep["D"]["flag_dominant"] and rep["D"]["top_metric"] == "X"
