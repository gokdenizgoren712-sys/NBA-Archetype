# -*- coding: utf-8 -*-
"""Arketip v2 dönem raporu (src/archetype_v2_era.py): özellik kümeleri, yerleştirme metrikleri, pbp özellikleri (sahte veri), sunucu adımı (depo yoksa atlar)."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "config")]
from src import archetype_v2_era as era                       # noqa: E402

RAW = ROOT / "data" / "2025-26__merged_bref.parquet"
needs = pytest.mark.skipif(not RAW.exists(), reason="2025-26 ham tablo yok")


def test_era_sets_are_nested_and_cover_the_42_features():
    from src import archetype_v2 as av
    assert len(era.ERAS["1983+"]) == 12 and len(era.ERAS["1996+"]) == 17 and len(era.ERAS["2013+"]) == 35 and len(era.ERAS["2015+"]) == 42
    for a, b in zip(era.ORDER, era.ORDER[1:]):
        assert set(era.ERAS[a]) < set(era.ERAS[b])
    assert set(era.ERAS["2015+"]) == set(av.feature_names("full")) and not set(era.HUSTLE) & set(era.TRACKING)


def test_metrics_perfect_and_confusion():
    W = np.array([[.7, .2, .1, 0, 0], [0, .1, .6, .3, 0], [0, 0, .1, .1, .8]])
    m = era.metrics(W, W)
    assert m["same_dominant"] == 1 and m["pred_dominant_in_true_top2"] == 1 and m["mean_cosine"] > 0.999 and m["top2_same_set"] == 1
    Wp = W[[1, 1, 2]]                                              # ilk oyuncu yanlış, ikinci-üçüncü doğru
    m2 = era.metrics(W, Wp)
    assert abs(m2["same_dominant"] - 2 / 3) < 1e-3 and sum(map(sum, m2["confusion"])) == 3


def test_modifier_availability_is_monotone_and_gravity_flagged():
    a = {x["modifier"]: x for x in era.modifier_availability()}
    assert len(a) == 13 and a["Gravity"]["gravity_only"] and a["Speed"]["1996+"] == 0 and a["Speed"]["2013+"] == 1.0
    assert a["Slashing"]["2013+"] == 0 and a["Slashing"]["2015+"] == 1.0 and a["Scoring"]["1996+"] == 1.0
    for x in a.values():
        assert x["1983+"] <= x["1996+"] + 1e-9 <= x["2013+"] + 1e-9 or x["gravity_only"] or x["1983+"] <= x["2015+"]


def _shots(n_per=80):
    rng = np.random.default_rng(1)
    rows = []
    for pid, kind in ((1, "rim"), (2, "three"), (3, "mid")):
        for i in range(n_per):
            if kind == "rim":
                x, y, v3, st = rng.integers(-20, 20), rng.integers(0, 25), False, "Driving Layup" if i % 2 else "Dunk"
            elif kind == "three":
                x, y, v3, st = rng.choice([-235, 235]), rng.integers(0, 60), True, "Jump Shot"
            else:
                x, y, v3, st = rng.integers(-120, 120), rng.integers(80, 150), False, "Pullup Jump Shot"
            rows.append({"person_id": pid, "subtype": st, "made": i % 2, "pts": 2, "value3": v3, "x": x, "y": y})
    rows.append({"person_id": 9, "subtype": "", "made": 0, "pts": 0, "value3": False, "x": 0, "y": 10})            # eşik altı oyuncu elenir
    return pd.DataFrame(rows)


def test_pbp_style_features_from_fake_shots():
    f = era.pbp_style_features(_shots())
    assert set(f.index) == {1, 2, 3}
    assert f.loc[1, "pbp_rim_share"] > 0.99 and f.loc[2, "pbp_three_share"] > 0.99 and f.loc[2, "pbp_corner3_share"] > 0.99
    assert f.loc[3, "pbp_pullup_share"] > 0.99 and f.loc[1, "pbp_driving_share"] > 0.4 and f.loc[1, "pbp_dunk_share"] > 0.4
    assert f.loc[2, "pbp_dist_ft"] > f.loc[1, "pbp_dist_ft"]


def test_server_step_skips_without_a_store_and_creates_no_folder(tmp_path):
    root = tmp_path / "pbp_yok"
    out = tmp_path / "vol"
    r = era.server_pbp_report(out, pbp_root=root)
    assert r == {"skipped": "pbp deposu yok ya da atış yok"} and not root.exists() and not (out / "archetype_v2").exists()


@needs
def test_run_on_real_table_reproduces_dispatcher_numbers_and_controls():
    d, live = era.load_inputs()
    r = era.run(d, live)
    pl = r["placement"]
    assert r["n_pool_700"] == 343 and pl["2015+"]["masked"]["same_dominant"] == 1.0
    assert 0.80 <= pl["1996+"]["ridge"]["same_dominant"] <= 0.90 and pl["1996+"]["from_scratch"]["same_dominant"] < 0.65       # dispatcher: %84 ve %55
    assert pl["1983+"]["ridge"]["same_dominant"] < pl["2013+"]["ridge"]["same_dominant"]
    assert set(r["adjectives"]) >= {"Speed", "Scoring"} and r["adjectives"]["Speed"]["1996+"]["r"] < r["adjectives"]["Speed"]["2013+"]["r"]
    assert r["shift_controls"]["K1_test_n"] > 20 and "note" in r["pbp"]
    md = era.to_markdown(r)
    assert "Dönem kayması" in md and "166 istek" in md


def _fake_player_shots(ids, n=90, seed=3):
    rng = np.random.default_rng(seed)
    rows = []
    for pid in ids:
        p3 = rng.uniform(0.05, 0.6)
        for _ in range(n):
            three = rng.random() < p3
            x, y = (rng.choice([-235, 235, -150, 150]), rng.integers(0, 200)) if three else (rng.integers(-120, 120), rng.integers(0, 150))
            rows.append({"person_id": int(pid), "subtype": rng.choice(["Jump Shot", "Driving Layup", "Pullup Jump Shot", "Dunk", ""]), "made": 0, "pts": 0,
                         "value3": bool(three), "x": x, "y": y})
    return pd.DataFrame(rows)


@needs
def test_server_step_runs_with_fake_store_and_writes_report(tmp_path, monkeypatch):
    d, _ = era.load_inputs()
    ids = d["PLAYER_ID"].astype(int).to_numpy()[:260]
    monkeypatch.setattr(era, "load_pbp_shots", lambda season, root=None: _fake_player_shots(ids))
    out = tmp_path / "vol"
    r = era.server_pbp_report(out)
    assert r["n"] >= 80 and set(r["pbp_features"]) and r["coverage"]["xy_filled_share"] == 1.0
    assert set(("1996+", "2013+")) <= set(r) and all("gain_same_dominant" in r[e] for e in ("1996+", "2013+"))
    assert (out / "archetype_v2" / "_era_pbp.json").exists()


@needs
def test_refresh_records_the_era_pbp_step(tmp_path, monkeypatch):
    import api.db as db
    from datetime import datetime
    from api import gravity_history_sync as job, season_data as sd
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db"); db.init_db()
    vol = tmp_path / "vol"; vol.mkdir()
    monkeypatch.setattr(sd, "SEASON_DIR", vol)
    job.refresh(now=datetime(2026, 12, 2), fetch=lambda *a, **k: pd.DataFrame(), sleep=0)
    st = job.health()["steps"]["era_pbp"]
    assert st["ok"] is True and st["skipped"] == "pbp deposu yok ya da atış yok"            # depo yok: atlanır, klasör oluşmaz
    d, _ = era.load_inputs()
    ids = d["PLAYER_ID"].astype(int).to_numpy()[:260]
    monkeypatch.setattr(era, "load_pbp_shots", lambda season, root=None: _fake_player_shots(ids))
    import importlib
    from src import archetype_v2_era as era2
    monkeypatch.setattr(era2, "load_pbp_shots", lambda season, root=None: _fake_player_shots(ids))
    with db.get_conn() as conn:
        conn.execute("UPDATE rankit_sync_state SET last_attempt=datetime('now','-11 minutes') WHERE job_name=?", (job.JOB_NAME,))
    job.refresh(now=datetime(2026, 12, 2), fetch=lambda *a, **k: pd.DataFrame(), sleep=0, force=True)
    st = job.health()["steps"]["era_pbp"]
    assert st["ok"] is True and st["n"] >= 80 and set(st["gains"]) == {"1996+", "2013+"} and st["coverage"]["players_with_features"] >= 80
