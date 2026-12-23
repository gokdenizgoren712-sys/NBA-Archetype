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
    assert c["version"] == "2" and c["signal"] == "A" and c["signal_weights"] == {"A": 1.0} and c["league"] == "NBA" and c["command"] == "python -m src.defense_score --train"
    v1 = json.loads(ds.COEF_FILE_V1.read_text(encoding="utf-8"))                       # A katsayıları v1 ile birebir (yalnız tanım sadeleşti)
    assert v1["version"] == "1" and np.allclose([v1["coef"][f] for f in c["features"]], [c["coef"][f] for f in c["features"]])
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
    assert (d.loc[d["defense_score"].isna(), "defense_note"] == "low_minutes").all() and d.loc[sc.index, "defense_note"].isna().all()   # gerçek DBPM: early_season YOK
    assert d["defense_score_pos"].isna().all() and (d.loc[sc.index, "defense_pos_note"] == "position_not_bref").all()                    # pos_bref verilmezse bilinmiyor → pozisyon puanı yok
    dp = ds.compute(df, pos_bref=True)
    assert dp["defense_score_pos"].notna().sum() > 300 and set(dp["defense_pos_note"].dropna()) <= {"pos_group_small", "unknown_position"}
    names = df["PLAYER_NAME"]
    assert d.loc[names == "Victor Wembanyama", "defense_score"].iloc[0] >= 98
    assert set(d.loc[sc.index, "defense_confidence"]) <= {"high", "med"}
    ev = df["evidence"] if "evidence" in df.columns else None
    if ev is not None:
        assert (d.loc[ev == "low", "defense_score"].isna()).all() and (d.loc[ev == "med", "defense_confidence"].dropna() == "med").all()


@needs
def test_signal_is_only_A_and_dbpm_does_not_matter():
    df = pd.read_parquet(SC)
    base = ds.compute(df)
    changed = df.copy(); changed["DBPM"] = 0.0; changed["OBPM"] = 0.0                      # DBPM'i sil: A'nın girdisi skor sütunları, değişmemeli
    pd.testing.assert_series_equal(base["defense_score"], ds.compute(changed)["defense_score"].rename("defense_score"), check_dtype=False)
    ab = ds.compute(df, signal="AB", pos_bref=True)                                        # AB yalnız rapor karşılaştırması: farklı sıralama
    assert not np.allclose(base["defense_score"].fillna(-1), ab["defense_score"].fillna(-1))
    j = df["PLAYER_NAME"].tolist()
    assert base["defense_score"].iloc[j.index("Rudy Gobert")] >= 98 and ab["defense_score"].iloc[j.index("Rudy Gobert")] < 98              # raporun AB/A farkı (Gobert 5. vs 23.)


@needs
def test_proxy_dbpm_season_still_scores_with_early_season_note_and_med_confidence():
    df = pd.read_parquet(SC)
    real = ds.compute(df)
    df["DBPM"] = (df["DBPM"] + 0.013 * (np.arange(len(df)) % 7 + 1)).round(2)             # iki ondalık = proxy görünümü
    assert not ds.dbpm_is_real(df)
    d = ds.compute(df, pos_bref=False)
    sc = d["defense_score"].dropna()
    assert len(sc) == real["defense_score"].notna().sum() and (d.loc[sc.index, "defense_note"] == "early_season").all()
    assert set(d.loc[sc.index, "defense_confidence"]) == {"med"}                           # B-Ref'siz sezonda güven en çok med
    assert (d.loc[d["defense_score"].isna(), "defense_note"] == "low_minutes").all()
    assert d["defense_score_pos"].isna().all() and (d.loc[sc.index, "defense_pos_note"] == "position_not_bref").all()   # pozisyon B-Ref değil → pozisyon puanı yok
    pd.testing.assert_series_equal(real["defense_score"], d["defense_score"], check_dtype=False)                        # A aynı: puan proxy'den etkilenmedi


def test_position_is_bref_follows_the_source(tmp_path):
    df = pd.DataFrame({"PLAYER_ID": [1, 2, 3], "POSITION": ["C", "SG", "PF"]})
    assert not ds.position_is_bref(df, "2099-00", [tmp_path]).any()                          # kanıt yok → False
    pd.DataFrame({"PLAYER_ID": [1, 2], "bref_pos": ["C", None]}).to_parquet(tmp_path / "2099-00__merged_bref.parquet")
    assert ds.position_is_bref(df, "2099-00", [tmp_path]).tolist() == [True, False, False]
    import os, time
    time.sleep(0.02)
    pd.DataFrame({"PLAYER_ID": [1, 2, 3]}).to_parquet(tmp_path / "2099-00__merged.parquet")  # daha yeni plain merged: B-Ref düşmüş
    assert not ds.position_is_bref(df, "2099-00", [tmp_path]).any()
    (tmp_path / "2088-89__bref_advanced.parquet").write_bytes(b"x")                          # ham tablo yok ama eski sezon B-Ref ile kuruldu
    assert ds.position_is_bref(df, "2088-89", [tmp_path]).all()
    assert ds.position_is_bref(df.assign(bref_pos=["C", None, "PF"]), None).tolist() == [True, False, True]


@needs
def test_flag_off_changes_nothing_and_on_never_touches_overall(monkeypatch):
    monkeypatch.setenv("DEFENSE_SCORE_ENABLED", "0")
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
    assert pon["defense_score_pos"] is not None and pon["defense_pos_note"] is None          # 2025-26: B-Ref pozisyonu (merged_bref) → pozisyon puanı var
    assert {k: v for k, v in pon.items() if not k.startswith("defense_")} == {k: v for k, v in poff.items() if not k.startswith("defense_")}
    low = on[on["defense_note"] == "low_minutes"]["PLAYER_NAME"].iloc[0]
    pl = c.get(f"/api/historical/2025-26/player/{low}/scores").json()
    assert pl["defense_score"] is None and pl["defense_note"] == "low_minutes" and pl["defense_score_pos"] is None
    if m.season_data.current_season() == "2025-26":                          # yerel/test: güncel sezon = 2025-26 → /players ve liste de alan taşır
        lst = c.get("/api/players?search=Wembanyama").json()["players"][0]
        assert lst["defense_score"] >= 98
        monkeypatch.setenv("DEFENSE_SCORE_ENABLED", "0")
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


@needs
def test_api_on_a_bref_less_proxy_season_gives_early_season_scores_without_position_score(tmp_path, monkeypatch):
    """2026-27'nin şu anki hali: player_scores var, ham tablo B-Ref'siz (plain merged), DBPM proxy. Puan VAR (early_season, med), pozisyon puanı YOK; overall değişmez."""
    import shutil
    from api import season_data as sd
    vol = tmp_path / "vol"; vol.mkdir()
    df = pd.read_parquet(SC)
    df["DBPM"] = (df["DBPM"] + 0.013 * (np.arange(len(df)) % 7 + 1)).round(2)
    df.to_parquet(vol / "2099-00__player_scores.parquet")
    pd.DataFrame({"PLAYER_ID": df["PLAYER_ID"]}).to_parquet(vol / "2099-00__merged.parquet")            # B-Ref sütunları yok
    monkeypatch.setattr(sd, "SEASON_DIR", vol); sd.invalidate()
    monkeypatch.setenv("DEFENSE_SCORE_ENABLED", "0")
    c, m = _client()
    off = c.get("/api/historical/2099-00/player/Victor Wembanyama/scores").json()
    assert not [k for k in off if k.startswith("defense_")]
    monkeypatch.setenv("DEFENSE_SCORE_ENABLED", "1")
    m._load_scores.cache_clear(); m._load_scores_for_season.cache_clear()
    on = c.get("/api/historical/2099-00/player/Victor Wembanyama/scores").json()
    assert on["defense_score"] >= 98 and on["defense_confidence"] == "med" and on["defense_note"] == "early_season"
    assert on["defense_score_pos"] is None and on["defense_pos_note"] == "position_not_bref"
    assert {k: v for k, v in on.items() if not k.startswith("defense_")} == {k: v for k, v in off.items() if not k.startswith("defense_")}   # overall/arketip/skorlar aynı
    m._load_scores.cache_clear(); m._load_scores_for_season.cache_clear(); sd.invalidate()


def test_defense_score_is_on_by_default(monkeypatch):
    monkeypatch.delenv("DEFENSE_SCORE_ENABLED", raising=False)
    assert ds.enabled()
