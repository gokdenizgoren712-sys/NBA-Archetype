# -*- coding: utf-8 -*-
"""2025-26 tahmini Gravity özelliği: kural, gerçek değer önceliği, TÜM tabloda önce/sonra, API alanları."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src import gravity_estimate as ge

ROOT = Path(__file__).resolve().parent.parent
PS = ROOT / "data" / "2025-26__player_scores.parquet"


@pytest.fixture(scope="module")
def table():
    df = pd.read_parquet(PS)
    sc = [c for c in df.columns if c.startswith("score_")]
    df[sc] = df[sc].fillna(0)
    return df


def test_estimates_file_matches_fresh_computation():
    fresh = ge.compute()
    saved = json.loads(ge.FILE.read_text(encoding="utf-8"))
    assert fresh["players"] == saved["players"] and fresh["rule"] == saved["rule"]
    for p in saved["players"]:                                            # kural: P≥0.80 + dakika/GP tabanı; tahmin eşiğin üstünde
        assert p["p_pass"] >= 0.80 and p["mpg"] >= 12 and p["gp"] >= 10 and p["estimate"] >= saved["threshold"]
    assert len(saved["players"]) == 1                                     # onaylı kapsam: tek oyuncu; fazlası çıkarsa dur ve bildir


def test_whole_table_before_after_only_the_selected_gravity_cell_changes(table):
    after = ge.apply(table, "2025-26")
    new_cols = {"gravity_estimated", "estimated_modifiers", "est_score_Gravity"}
    assert set(after.columns) - set(table.columns) == new_cols and set(table.columns) <= set(after.columns)
    common = list(table.columns)
    a, b = table[common].reset_index(drop=True), after[common].reset_index(drop=True)
    diff = {(i, c) for c in common for i in np.where(~((a[c] == b[c]) | (a[c].isna() & b[c].isna())).to_numpy())[0]}
    ids = {int(p["player_id"]) for p in json.loads(ge.FILE.read_text())["players"]}
    expected = {(i, "score_Gravity") for i in np.where(table["PLAYER_ID"].isin(ids).to_numpy())[0]}
    assert diff == expected and len(expected) == 1                        # overall, primary_arch dahil başka HİÇBİR hücre değişmedi
    row = after[after["PLAYER_ID"].isin(ids)].iloc[0]
    assert row["gravity_estimated"] and row["estimated_modifiers"] == ["Gravity"] and row["score_Gravity"] == row["est_score_Gravity"] >= 0.86
    assert after["gravity_estimated"].sum() == 1 and not any(len(x) for x in after.loc[~after["gravity_estimated"], "estimated_modifiers"])


def test_real_nba_value_always_wins_and_other_seasons_untouched(table):
    ids = [int(p["player_id"]) for p in json.loads(ge.FILE.read_text())["players"]]
    t = table.copy()
    t.loc[t["PLAYER_ID"].isin(ids), "score_Gravity"] = 0.9                # NBA'in gerçek değeri (nötr 0.5 değil)
    out = ge.apply(t, "2025-26")
    assert not out["gravity_estimated"].any() and (out["score_Gravity"].to_numpy() == t["score_Gravity"].to_numpy()).all()
    other = ge.apply(table, "2024-25")                                    # başka sezon: kaplama yok, yalnız boş şema
    assert not other["gravity_estimated"].any() and (other["score_Gravity"].to_numpy() == table["score_Gravity"].to_numpy()).all()
    assert ge.estimates("2026-27") == {}                                  # 2026-27 tahmini canlıya bağlı değil


def _client():
    from fastapi.testclient import TestClient
    import api.main as m
    m._load_scores.cache_clear(); m._load_scores_for_season.cache_clear()
    return TestClient(m.app), m


def test_api_fields_filter_and_untouched_rest(monkeypatch):
    c, m = _client()
    cur = m.season_data.current_season()
    r = c.get("/api/historical/2025-26/player/Stephen Curry/scores").json()
    assert "Gravity" in r["active_modifiers"] and r["estimated_modifiers"] == ["Gravity"]
    r2 = c.get("/api/historical/2024-25/player/Stephen Curry/scores").json()
    assert "Gravity" not in r2["active_modifiers"] and r2["estimated_modifiers"] == []
    lst = c.get("/api/historical/2025-26?search=Stephen Curry").json()["players"][0]
    assert lst["estimated_modifiers"] == ["Gravity"] and lst["gravity_estimated"] is True
    if cur == "2025-26":                                                  # yerel/test: güncel sezon 2025-26 ise /players ve /scores da
        s = c.get("/api/players/Stephen Curry/scores").json()
        assert "Gravity" in s["active_modifiers"] and s["estimated_modifiers"] == ["Gravity"]
        names = {p["PLAYER_NAME"] for p in c.get("/api/players?modifier=Gravity&limit=500").json()["players"]}
        assert "Stephen Curry" in names
    # tablonun TAMAMI: tahmin dosyası olmadan ve olmadan karşılaştır — yalnız Curry'nin score_Gravity'si ve yeni alanlar farklı
    full_after = m._load_scores_for_season("2025-26").copy()
    import gravity_estimate as ge2                                        # API'nin içe aldığı ad (src/ yol üzerinde); aynı dosya, ayrı modül nesnesi
    monkeypatch.setattr(ge, "FILE", ROOT / "data" / "yok.json")
    monkeypatch.setattr(ge2, "FILE", ROOT / "data" / "yok.json")
    m._load_scores.cache_clear(); m._load_scores_for_season.cache_clear()
    full_before = m._load_scores_for_season("2025-26").copy()
    assert len(full_before) == len(full_after) and (full_before["PLAYER_ID"].to_numpy() == full_after["PLAYER_ID"].to_numpy()).all()
    changed = []
    for col in full_before.columns:
        if col in ("gravity_estimated", "est_score_Gravity", "estimated_modifiers"):      # yeni şema alanları (işaretler)
            continue
        x, y = full_before[col].reset_index(drop=True), full_after[col].reset_index(drop=True)
        same = ((x == y) | (x.isna() & y.isna())).to_numpy() if col != "estimated_modifiers" else np.array([True] * len(x))
        changed += [(col, i) for i in np.where(~same)[0]]
    assert len(changed) == 1 and changed[0][0] == "score_Gravity"
    for col in ("overall_score", "overall_pct", "overall_tier", "primary_arch"):
        assert (full_before[col].fillna(-1).astype(str).to_numpy() == full_after[col].fillna(-1).astype(str).to_numpy()).all()
    m._load_scores.cache_clear(); m._load_scores_for_season.cache_clear()
