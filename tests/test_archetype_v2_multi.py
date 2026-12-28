from pathlib import Path

import pandas as pd
import pytest

from src import archetype_v2_multi as m

SRC = Path(__file__).resolve().parent.parent / "data" / "2025-26__merged_bref.parquet"
pytestmark = pytest.mark.skipif(not SRC.exists(), reason="2025-26 ham tablo yok")


def test_season_list():
    assert m.season_list("2013-14:2015-16") == ["2013-14", "2014-15", "2015-16"] and m.season_list("a,b") == ["a", "b"]


def test_availability_and_run_multi(tmp_path):
    d = pd.read_parquet(SRC)
    d.to_parquet(tmp_path / "2025-26__merged_bref.parquet")
    d.sample(frac=0.95, random_state=1).to_parquet(tmp_path / "2024-25__merged_bref.parquet")
    av = m.availability(["2023-24", "2024-25", "2025-26"], [tmp_path])
    assert av["2023-24"] == {"raw": False} and av["2025-26"]["all_ok"] and av["2025-26"]["features_ok"] == 42
    r = m.run_multi(["2023-24", "2024-25", "2025-26"], [tmp_path], ks=(4, 5), n_boot=2, reps=1)
    assert r["seasons_complete"] == ["2024-25", "2025-26"] and len(r["consecutive_stability"]) == 1
    assert 0 <= r["consecutive_stability"][0]["same_dominant"] <= 1 and len(r["profile_match_to_pooled"]) == 2
    assert "2025-26" in r["rapm_descriptive"] and "O" in r["rapm_descriptive"]["2025-26"]
    none = m.run_multi(["2001-02"], [tmp_path])
    assert none["seasons_complete"] == [] and "note" in none
