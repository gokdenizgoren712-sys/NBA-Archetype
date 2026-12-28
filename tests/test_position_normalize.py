"""POSITION kısa koda çevrilmeden skorlanırsa 7 maskeli arketip boşalır (2026-12 olayı).

Sunucuda B-Ref çekimi düşünce POSITION nba_api uzun formunda ("Guard", "Center")
kaldı; NOUN_POSITION_MASK kimseyi tanımadı, Engine/Hub/Anchor/Spacer/Finisher/
Force/Rim Runner herkeste 0.3x cezalandı ve güncel sezonda sadece 5 arketip kaldı.
"""
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "config")]

import score_compat  # noqa: E402
from score_compat import assign_pos5  # noqa: E402

MERGED_BREF = ROOT / "data" / "2025-26__merged_bref.parquet"


def test_assign_pos5_maps_long_and_bref_forms():
    df = pd.DataFrame({
        "POSITION": ["Center", "Center-Forward", "Forward-Center", "Forward", "Forward",
                     "Guard", "Guard", "Guard-Forward", "PG", "PF-C", "", None],
        "AST": [2, 2, 2, 2, 2, 8, 3, 2, 7, 2, 0, 0],
        "REB": [10, 9, 7, 8, 4, 3, 3, 6, 4, 9, 0, 0],
    })
    assert list(assign_pos5(df)) == ["C", "C", "PF", "PF", "SF", "PG", "SG", "SF", "PG", "C", "SF", "SF"]


@pytest.mark.skipif(not MERGED_BREF.exists(), reason="2025-26 merged_bref yok")
def test_score_table_without_bref_keeps_all_archetypes(tmp_path, monkeypatch):
    m = pd.read_parquet(MERGED_BREF).drop(columns=["bref_pos", "bref_pos_raw"], errors="ignore")
    assert not m["POSITION"].isin(["PG", "SG", "SF", "PF", "C"]).any()   # gerçekten uzun form
    m.to_parquet(tmp_path / "2025-26__merged.parquet")
    m.to_parquet(tmp_path / "2025-26__merged_bref.parquet")
    monkeypatch.setattr(score_compat, "SEASON_INPUT_DIR", tmp_path)

    s = score_compat.build_score_table("2025-26")
    assert set(s["POSITION"]) <= {"PG", "SG", "SF", "PF", "C"}
    counts = s["primary_arch"].value_counts()
    for noun in ("Engine", "Anchor", "Spacer", "Finisher", "Force", "Rim Runner"):
        assert counts.get(noun, 0) > 0, f"{noun} boş kaldı: {counts.to_dict()}"


@pytest.mark.skipif(not MERGED_BREF.exists(), reason="2025-26 merged_bref yok")
def test_early_season_still_ranks_most_players(tmp_path, monkeypatch):
    """Sezonun 24. maçında 700 dk sabit eşiği 582 oyuncudan ~25'ini sıralıyordu."""
    m = pd.read_parquet(MERGED_BREF)
    m["GP"] = (m["GP"] * 24 / 82).round().clip(lower=1)
    m.to_parquet(tmp_path / "2025-26__merged.parquet")
    m.to_parquet(tmp_path / "2025-26__merged_bref.parquet")
    monkeypatch.setattr(score_compat, "SEASON_INPUT_DIR", tmp_path)

    s = score_compat.build_score_table("2025-26")
    assert s["overall_score"].notna().sum() > 250
