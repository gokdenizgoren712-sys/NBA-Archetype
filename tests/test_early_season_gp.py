"""Sezon başı: sabit maç eşiği havuzu boşaltmamalı (2026-12-23: en çok oynayan 31 maçtaydı, /api/role-stats 500 veriyordu)."""
import sys
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT / "config"))
from score_compat import scaled_min_gp  # noqa: E402

SC = ROOT / "data" / "2025-26__player_scores.parquet"


def test_scaled_min_gp():
    f = lambda top: pd.DataFrame({"GP": [1, top]})
    assert scaled_min_gp(f(82), 35) == 35 and scaled_min_gp(f(78), 35) == 35
    assert scaled_min_gp(f(31), 35) == 14 and scaled_min_gp(f(31), 20) == 8
    assert scaled_min_gp(f(2), 35) == 6 and scaled_min_gp(pd.DataFrame({"X": [1]}), 35) == 35


@pytest.mark.skipif(not SC.exists(), reason="skor tablosu yok")
def test_role_stats_and_lineups_work_when_nobody_has_35_games(monkeypatch):
    from api import main as m
    early = m._load_scores_for_season("2025-26").copy()          # API'nin hazırladığı tablo (POS5 dahil)
    early["GP"] = (early["GP"] * 31 / early["GP"].max()).round()
    assert not (early["GP"] >= 35).any()
    monkeypatch.setattr(m, "_load_scores", lambda: early.copy())
    fns = (m._load_role_stats_for, m._load_lineup_compat_for, m._load_lineup_compat_positional_for)
    try:
        for fn in fns:
            fn.cache_clear()
        r = TestClient(m.app).get("/api/role-stats")
        assert r.status_code == 200 and r.json()["n_qualified"] > 200 and len(r.json()["roles"]) >= 10
        assert len(m._load_lineup_compat_for(("early", 0))) > 0
        assert len(m._load_lineup_compat_positional_for(("early", 0))) > 0
    finally:
        for fn in fns:
            fn.cache_clear()
