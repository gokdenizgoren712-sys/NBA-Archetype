# -*- coding: utf-8 -*-
"""A3: evidence_report — etiket sınırları, büzme cebiri, sentetik sezon çiftinde ölçüm."""
import numpy as np
import pandas as pd

from src import evidence_report as er


def test_evidence_label_sinirlari():
    assert er.evidence_label(0) == "low" and er.evidence_label(699.9) == "low"
    assert er.evidence_label(700) == "med" and er.evidence_label(1399) == "med"
    assert er.evidence_label(1400) == "high" and er.evidence_label(float("nan")) == "low"


def test_shrink_cebiri():
    x, n = pd.Series([1.0, 0.0]), pd.Series([1000.0, 0.0])
    s = er.shrink(x, n, 1000.0, 0.5)
    assert abs(s.iloc[0] - 0.75) < 1e-12 and abs(s.iloc[1] - 0.5) < 1e-12     # N=k → yarı yol; N=0 → tamamen merkez


def _pair(noise, seed=0, n=400):
    rng = np.random.default_rng(seed)
    true = rng.normal(0, 1, n)
    mins = rng.choice([200.0, 600.0, 2000.0], n)
    gp = 50.0
    a = pd.DataFrame({"PLAYER_ID": np.arange(n), "GP": gp, "MIN": mins / gp})
    b = pd.DataFrame({"PLAYER_ID": np.arange(n), "GP": gp, "MIN": 2000.0 / gp})
    # az dakikalıda gözlem gürültüsü büyük (dakika ters orantılı)
    a["score_Engine"] = true + rng.normal(0, 1, n) * noise * np.sqrt(2000.0 / mins)
    b["score_Engine"] = true + rng.normal(0, 0.1, n)
    return a, b


def test_gurultulu_dusuk_dakikada_buzme_yordamayi_iyilestirir():
    """Gürültü dakikayla ters orantılıyken büzme az-kanıt grubunda r'yi artırmalı (yöntemin gerçekten ölçtüğünü doğrular)."""
    a, b = _pair(noise=1.5)
    rows = er.pair_stats(a, b, nouns=["Engine"], ks=(500.0,))
    assert rows and rows[0]["n_low"] > 15
    assert rows[0]["shr_low"] > rows[0]["raw_low"]


def test_gurultusuz_veride_buzme_yalniz_zarar_verir():
    """Gözlem gürültüsü yokken dakikaya bağlı büzme sıralamayı bozar → r düşer (büzme her zaman bedava değildir)."""
    a, b = _pair(noise=0.0)
    r = er.pair_stats(a, b, nouns=["Engine"], ks=(500.0,))[0]
    assert r["shr_all"] < r["raw_all"]
