# -*- coding: utf-8 -*-
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from src import gravity_predict as gp   # noqa: E402


def test_pct_and_oof_recovers_a_linear_signal():
    rng = np.random.default_rng(0)
    X = rng.random((200, 5))
    y = 0.7 * X[:, 0] + 0.3 * X[:, 1] + rng.normal(0, 0.02, 200)
    o = gp.oof_predict(X, y, seeds=(0,))
    assert np.corrcoef(o, y)[0, 1] > 0.95
    p = gp._pct(pd.Series([1.0, 2, 3, 4]), pd.Series([1.0, 2, 3, 4]))
    assert list(np.round(p, 3)) == [0.125, 0.375, 0.625, 0.875]


def test_features_variants_nested_and_no_gravity_leak():
    d = pd.DataFrame({c: [1.0, 2.0, 3.0] for c in ["MIN", "FGA", "FG3A", "USG_PCT", "FG3_PCT", "CATCH_SHOOT_FG3_PCT", "TS_PCT", "EFG_PCT", "PTS",
                                                  "AVGGRAVITYSCORE", "AVGOFFBALLPERIMETERGRAVITYSCORE"]})
    f = gp.features(d)
    assert set(f["A"].columns) < set(f["B"].columns) < set(f["C"].columns)
    assert not any("grav" in c for F in f.values() for c in F.columns)                  # hedef sütunlar özellik değil
    assert not any(c in f["A"].columns for c in ("ts_pct", "efg_pct", "pts_pm", "fg3_pct"))   # A: isabet/sonuç yok
