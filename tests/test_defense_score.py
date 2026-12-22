# -*- coding: utf-8 -*-
"""Savunma puanı (src/defense_score.py): üretim kuralı, bayrakla kapalı API alanları, overall/tier/arketip/sıra DEĞİŞMEZ kilidi, koefisyan dosyası."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "config")]
import defense_score as ds                                   # noqa: E402

SC = ROOT / "data" / "2025-26__player_scores.parquet"
needs = pytest.mark.skipif(not SC.exists(), reason="2025-26 player_scores yok")


def _client():
    from fastapi.testclient import TestClient
    import api.main as m
    m._load_scores.cache_clear(); m._load_scores_for_season.cache_clear()
    return TestClient(m.app), m


def test_coef_file_is_versioned_and_reproducible():
    c = ds.load_coefs()
    assert c["version"] == "1" and c["league"] == "NBA" and c["command"] == "python -m src.defense_score --train"
    assert c["train_target_seasons"][0] == "2014-15" and c["train_target_seasons"][-1] == "2025-26" and len(c["features"]) == len(c["coef"]) == 25
    assert not any("rapm" in f.lower() for f in c["features"])            # RAPM özellik olarak kullanılmaz
    re = ds.train(write=False)                                            # aynı veriyle aynı katsayı
    assert np.allclose([re["coef"][f] for f in c["features"]], [c["coef"][f] for f in c["features"]]) and re["alpha"] == c["alpha"]


@needs
def test_compute_percentiles_notes_and_no_mutation():
    df = pd.read_parquet(SC)
    snap = df.copy()
    d = ds.compute(df)
    pd.testing.assert_frame_equal(df, snap)                                # girdi değişmedi
    assert ds.dbpm_is_real(df)
    sc = d["defense_score"].dropna()
    assert 300 < len(sc) < 400 and sc.min() >= 0 and sc.max() <= 100
    assert (d.loc[d["defense_score"].isna(), "defense_note"] == "low_minutes").all() and d.loc[sc.index, "defense_note"].isna().all()
    names = df["PLAYER_NAME"]
    assert d.loc[names == "Victor Wembanyama", "defense_score"].iloc[0] >= 98
    assert set(d.loc[sc.index, "defense_confidence"]) <= {"high", "med"}
    ev = df["evidence"] if "evidence" in df.columns else None
    if ev is not None:
        assert (d.loc[ev == "low", "defense_score"].isna()).all() and (d.loc[ev == "med", "defense_confidence"].dropna() == "med").all()


@needs
def test_proxy_dbpm_gives_no_score_and_says_why_unless_explicitly_allowed():
    df = pd.read_parquet(SC)
    df["DBPM"] = (df["DBPM"] + 0.013 * (np.arange(len(df)) % 7 + 1)).round(2)     # iki ondalık = proxy görünümü
    assert not ds.dbpm_is_real(df)
    d = ds.compute(df)
    assert d["defense_score"].isna().all() and d["defense_score_pos"].isna().all()
    assert set(d["defense_note"].dropna()) == {"low_minutes", "proxy_dbpm"} and d["defense_confidence"].isna().all()
    d2 = ds.compute(df, proxy_ok=True)                                       # açıkça izin verilirse: puan + 'low' güven + not
    assert d2["defense_score"].notna().sum() > 300 and set(d2["defense_confidence"].dropna()) == {"low"}
    assert (d2.loc[d2["defense_score"].notna(), "defense_note"] == "proxy_dbpm").all()
    miss = pd.read_parquet(SC); miss.loc[miss.index[:5], "DBPM"] = np.nan
    assert "no_dbpm" in set(ds.compute(miss)["defense_note"].dropna())


@needs
def test_flag_off_changes_nothing_and_on_never_touches_overall(monkeypatch):
    monkeypatch.delenv("DEFENSE_SCORE_ENABLED", raising=False)
    c, m = _client()
    off = m._load_scores_for_season("2025-26").copy()
    assert not [x for x in off.columns if x.startswith("defense_")]       # kapalı: yeni sütun yok
    poff = c.get("/api/historical/2025-26/player/Victor Wembanyama/scores").json()
    assert not [k for k in poff if k.startswith("defense_")]
    monkeypatch.setenv("DEFENSE_SCORE_ENABLED", "1")
    m._load_scores.cache_clear(); m._load_scores_for_season.cache_clear()
    on = m._load_scores_for_season("2025-26").copy()
    new = [x for x in on.columns if x.startswith("defense_")]
    assert set(new) == set(ds.API_FIELDS) and set(on.columns) - set(off.columns) == set(new)
    for col in off.columns:                                               # eski sütunların HEPSİ aynı (overall, overall_pct, tier, primary_arch, skorlar…)
        x, y = off[col].reset_index(drop=True), on[col].reset_index(drop=True)
        assert (((x == y) | (x.isna() & y.isna())).all()) or col == "estimated_modifiers", col
    assert off["overall_score"].rank().fillna(-1).to_numpy().tolist() == on["overall_score"].rank().fillna(-1).to_numpy().tolist()
    pon = c.get("/api/historical/2025-26/player/Victor Wembanyama/scores").json()
    assert pon["defense_score"] >= 98 and pon["defense_confidence"] == "high" and pon["defense_note"] is None
    assert {k: v for k, v in pon.items() if not k.startswith("defense_")} == {k: v for k, v in poff.items() if not k.startswith("defense_")}
    low = on[on["defense_note"] == "low_minutes"]["PLAYER_NAME"].iloc[0]
    pl = c.get(f"/api/historical/2025-26/player/{low}/scores").json()
    assert pl["defense_score"] is None and pl["defense_note"] == "low_minutes"
    if m.season_data.current_season() == "2025-26":                          # yerel/test: güncel sezon = 2025-26 → /players ve liste de alan taşır
        lst = c.get("/api/players?search=Wembanyama").json()["players"][0]
        assert lst["defense_score"] >= 98
        monkeypatch.delenv("DEFENSE_SCORE_ENABLED")
        m._load_scores.cache_clear(); m._load_scores_for_season.cache_clear()
        assert "defense_score" not in c.get("/api/players?search=Wembanyama").json()["players"][0]
    m._load_scores.cache_clear(); m._load_scores_for_season.cache_clear()
    m._load_scores.cache_clear(); m._load_scores_for_season.cache_clear()


def test_second_round_pieces_run_on_the_real_2025_26_table():
    """2. tur: seçilen sürüm tabloları ve markdown yazıcısı (gerçek 2025-26 tablosu; yoksa atlanır)."""
    from pathlib import Path as _P
    import pytest
    if not (_P(__file__).resolve().parent.parent / "data" / "2025-26__merged_bref.parquet").exists():
        pytest.skip("2025-26 ham tablo yok")
    from src import defense_score_report as r
    sel = r.selected_tables()
    assert len(sel["top30"]) == 30 and sel["top30"][0]["rank"] == 1 and set(sel["top5_by_pos"]) == {"PG", "SG", "SF", "PF", "C"}
    assert sel["top30"][0]["score"] >= sel["top30"][-1]["score"]
    nb = r.no_bpm_check()
    assert nb["removed_metrics"] > 0 and nb["rank_corr_live_vs_nobpm"] > 0.9 and nb["top30_overlap"] >= 20
    rk = r.ranks_table()
    assert rk["players"]["Rudy Gobert"]["rank_A"] < rk["players"]["Rudy Gobert"]["rank_AB"]
    md = r.to_markdown2({"variants": {"r2": {k: 0.3 for k in ("A", "AB", "A_B2", "B", "A_DEF", "A_DEFsum")}, "gain_ci": {k: {"mean": 0.0, "lo": -0.01, "hi": 0.01} for k in ("AB-A", "A_B2-A", "A-B", "A_DEF-A", "A_DEFsum-A", "DEF-B", "DEFd-B", "Bp-B", "SB-B")}},
                         "no_bref": {"n": 1, "rank_corr_real_vs_noref": 1, "top30_overlap": 1, "top10_overlap": 1, "same_season_D_rapm": {"spearman_real": 1, "spearman_noref": 1}, "positions_changed": 0,
                                     "position_dist": {"real": {}, "noref": {}}, "biggest_moves": []}, "no_bpm": nb, "ranks": rk, "selected": sel})
    assert "2. TUR" in md and "Gobert" in md
