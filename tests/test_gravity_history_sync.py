# -*- coding: utf-8 -*-
"""Geçmiş Gravity çekimi (api/gravity_history_sync.py + src/gravity_history.py): stats.nba.com'a gidilmez."""
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "config"))


@pytest.fixture()
def fresh_db(tmp_path, monkeypatch):
    import api.db as db
    from api import season_data as sd
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    db.init_db()
    monkeypatch.setattr(sd, "SEASON_DIR", tmp_path / "vol")
    return tmp_path


def _fetcher(calls, empty=("2014-15",), fail=("2015-16",)):
    def f(season):
        calls.append(season)
        if season in fail:
            raise TimeoutError("stats.nba.com timeout")
        if season in empty:
            return pd.DataFrame(columns=["PLAYER_ID", "GP", "AVGGRAVITYSCORE"])
        return pd.DataFrame({"PLAYER_ID": [1, 2], "GP": [60, 71], "AVGGRAVITYSCORE": [1.0, 2.0]})
    return f


def test_seasons_before_excludes_current():
    from src import gravity_history as gh
    s = gh.seasons_before("2026-27")
    assert s[0] == "2013-14" and s[-1] == "2025-26" and "2026-27" not in s


def test_empty_and_error_are_separate_and_only_errors_retry(fresh_db):
    from api import gravity_history_sync as job
    calls = []
    res = job.refresh(now=datetime(2015, 11, 1), fetch=_fetcher(calls), sleep=0)     # 2015-16: geçmiş = 2013-14, 2014-15
    assert res["ok"] and [r["status"] for r in res["seasons"]] == ["ok", "empty"]
    calls.clear()
    from api.db import get_conn
    with get_conn() as c:
        c.execute("UPDATE rankit_sync_state SET last_attempt=datetime('now','-1 day')")      # çift-tetik koruması geçsin
    res = job.refresh(now=datetime(2016, 11, 1), fetch=_fetcher(calls), force=True, sleep=0)   # geçmiş + 2015-16 (hata)
    assert calls == ["2015-16"] and not res["ok"]                                    # yalnız yeni/başarısız sezon çekildi
    st = {r["season"]: r for r in res["seasons"]}
    assert st["2014-15"]["status"] == "empty" and st["2014-15"]["rows"] == 0
    assert st["2015-16"]["status"] == "error" and "timeout" in st["2015-16"]["error"]
    assert st["2013-14"]["min_gp"] == 60


def test_scores_untouched_and_health_exposed(fresh_db):
    from api import gravity_history_sync as job
    from api import rankit
    job.refresh(now=datetime(2015, 11, 1), fetch=_fetcher([]), sleep=0)
    assert (fresh_db / "vol" / "gravity_history" / "2013-14__gravity.parquet").exists()
    assert not list((fresh_db / "vol").glob("*player_scores*"))                      # puan dosyalarına dokunmaz
    app = FastAPI(); app.include_router(rankit.router)
    body = TestClient(app).get("/api/rankit/sync-health").json()
    gh = body["gravity_history"]
    assert [r["status"] for r in gh["seasons"]] == ["ok", "empty"]
    assert body["providers"]["gravity_history"]["last_run"]["ok"] == 1


def test_off_season_does_nothing(fresh_db):
    from api import gravity_history_sync as job
    assert job.refresh(now=datetime(2026, 8, 1), fetch=_fetcher([]), sleep=0) is None


def test_last_seen_accumulates_and_keeps_dropped_players(tmp_path):
    from datetime import date
    from src import gravity_last_seen as gl
    day1 = pd.DataFrame({"PLAYER_ID": [1, 2, 3], "PLAYER_NAME": list("abc"), "GP": [40, 50, 60],
                         "AVGGRAVITYSCORE": [3.0, 2.0, None], "AVGOFFBALLPERIMETERGRAVITYSCORE": [1.0, 2.0, None]})
    r1 = gl.accumulate(day1, "2026-27", tmp_path, today=date(2026, 12, 1))
    assert r1["listed"] == 2 and r1["stored"] == 2
    day2 = pd.DataFrame({"PLAYER_ID": [2, 3], "PLAYER_NAME": list("bc"), "GP": [55, 61],
                         "AVGGRAVITYSCORE": [2.5, 1.0], "AVGOFFBALLPERIMETERGRAVITYSCORE": [2.0, 1.0]})     # oyuncu 1 listeden düştü
    r2 = gl.accumulate(day2, "2026-27", tmp_path, today=date(2026, 12, 2))
    out = pd.read_parquet(tmp_path / gl.FILE).set_index("PLAYER_ID")
    assert r2["stored"] == 3 and r2["dropped_but_kept"] == 1
    assert out.loc[1, "AVGGRAVITYSCORE"] == 3.0 and out.loc[1, "SEEN_ON"] == "2026-12-01" and out.loc[1, "GP"] == 40   # kaybolmadı
    assert out.loc[2, "AVGGRAVITYSCORE"] == 2.5 and out.loc[2, "SEEN_ON"] == "2026-12-02"
    old = pd.DataFrame({"PLAYER_ID": [1], "PLAYER_NAME": ["a"], "GP": [70], "AVGGRAVITYSCORE": [9.0], "AVGOFFBALLPERIMETERGRAVITYSCORE": [9.0]})
    gl.accumulate(old, "2025-26", tmp_path, today=date(2026, 12, 3))                       # eski sezon yeniyi ezmez
    assert pd.read_parquet(tmp_path / gl.FILE).set_index("PLAYER_ID").loc[1, "AVGGRAVITYSCORE"] == 3.0


def test_measure_pairs_and_no_data(tmp_path):
    import numpy as np
    from src import gravity_history as gh
    rng = np.random.default_rng(0)
    ids = np.arange(100)
    def fetch(season):
        base = rng.normal(size=100)
        if season == "2014-15":
            return pd.DataFrame(columns=["PLAYER_ID", "AVGGRAVITYSCORE"])
        return pd.DataFrame({"PLAYER_ID": ids, "AVGGRAVITYSCORE": base + (0 if season == "2013-14" else np.arange(100) * 0),
                             "AVGOFFBALLPERIMETERGRAVITYSCORE": base})
    gh.run(["2013-14", "2014-15"], tmp_path, fetch=fetch, sleep=0)
    r = gh.measure(tmp_path)
    assert r["state"] == "ok" and r["seasons_with_data"] == ["2013-14"] and r["pairs"] == []        # tek sezon: çift yok
    gh.run(["2015-16"], tmp_path, fetch=lambda s: pd.DataFrame({"PLAYER_ID": ids, "AVGGRAVITYSCORE": np.arange(100), "AVGOFFBALLPERIMETERGRAVITYSCORE": np.arange(100)}), sleep=0)
    r = gh.measure(tmp_path)
    p = [x for x in r["pairs"] if x["gap"] == 2 and x["column"] == "AVGGRAVITYSCORE"][0]
    assert p["n"] == 100 and -1 <= p["corr"] <= 1 and 0 <= p["median_abs_diff"] <= 1
    empty = tmp_path / "e"
    gh.run(["2014-15"], empty, fetch=lambda s: pd.DataFrame(columns=["PLAYER_ID"]), sleep=0)
    r = gh.measure(empty)
    assert r["state"] == "no_data" and "ölçülecek" in r["message"] and r["empty_seasons"] == ["2014-15"]


def test_error_attempts_capped_and_current_pair(tmp_path):
    import numpy as np
    from src import gravity_history as gh
    calls = []
    def bad(season):
        calls.append(season)
        raise ValueError("JSONDecodeError: not json")
    for _ in range(5):
        gh.run(["2013-14"], tmp_path, fetch=bad, sleep=0)
    assert len(calls) == gh.MAX_ATTEMPTS                                   # deneme sınırı: sonsuz yeniden deneme yok
    assert gh.digest(gh._load_summary(tmp_path / "gravity_history"))[0]["status"] == "error_final"
    rng = np.random.default_rng(1); ids = np.arange(200)
    gh.run(["2025-26"], tmp_path, sleep=0, fetch=lambda s: pd.DataFrame({"PLAYER_ID": ids[:150], "AVGGRAVITYSCORE": rng.normal(size=150),
                                                                         "AVGOFFBALLPERIMETERGRAVITYSCORE": rng.normal(size=150), "GP": rng.integers(58, 82, 150)}))
    pd.DataFrame({"PLAYER_ID": ids, "GP": rng.integers(10, 30, 200), "AVGGRAVITYSCORE": np.where(ids < 100, rng.normal(size=200), np.nan),
                  "AVGOFFBALLPERIMETERGRAVITYSCORE": rng.normal(size=200)}).to_parquet(tmp_path / "2026-27__merged_bref.parquet")
    r = gh.measure(tmp_path, current="2026-27")
    assert r["current"]["listed"] == 100 and r["current"]["listed_prev_not_now"] == 50
    assert any(p["from"] == "2025-26" and p["to"] == "2026-27" and p["n"] == 100 for p in r["pairs"])


def test_lock_owner_and_gravity_yields_to_pending_pbp_derive(fresh_db, monkeypatch):
    from api import gravity_history_sync as job
    from api import nba_season_sync as ns
    from api import pbp_derive
    assert ns.lock_owner() is None and ns.take("nba_season") and ns.lock_owner() == "nba_season"
    assert not ns.take("pbp_derive") and ns.lock_owner() == "nba_season"                # ikinci alan sahibi değiştiremez
    ns.drop()
    assert ns.lock_owner() is None
    monkeypatch.setattr(pbp_derive, "pending", lambda: True)
    assert job.refresh(now=datetime(2015, 11, 1), fetch=_fetcher([]), sleep=0) is None  # bekleyen türetme varken öne geçmez
    monkeypatch.setattr(pbp_derive, "pending", lambda: False)
    assert job.refresh(now=datetime(2015, 11, 1), fetch=_fetcher([]), sleep=0) is not None
    assert job.STARTUP_DELAY_SECONDS > pbp_derive.STARTUP_DELAY_SECONDS


def test_pbp_derive_health_reports_who_holds_the_lock(fresh_db):
    from api import nba_season_sync as ns
    from api import pbp_derive
    assert ns.take("gleague_season")
    try:
        h = pbp_derive.health()
        assert h["running"] is False and h["lock_owner"] == "gleague_season"          # başkası tutarken "running" yanıltmaz
    finally:
        ns.drop()


def test_health_reads_e1_multi_and_refresh_writes_it(fresh_db, monkeypatch, tmp_path):
    import json
    from api import gravity_history_sync as job
    from api import season_data
    monkeypatch.setattr(season_data, "SEASON_DIR", tmp_path)
    (tmp_path / "archetype_v2").mkdir()
    (tmp_path / "archetype_v2" / "_multi.json").write_text(json.dumps({
        "seasons_complete": ["2025-26"], "per_season_K": {"2025-26": 5}, "K_equals_5_share": 1.0,
        "availability": {"2025-26": {"raw": True, "features_ok": 42, "missing": {}}, "2024-25": {"raw": False}}}), encoding="utf-8")
    h = job.health()
    assert h["e1_multi"]["seasons_complete"] == ["2025-26"] and h["e1_multi"]["availability"]["2024-25"] == {"raw": False}
    assert h["e1_multi"]["availability"]["2025-26"]["features_ok"] == 42


def test_failed_steps_reach_health_with_short_error_and_no_paths(fresh_db, monkeypatch, tmp_path):
    from api import gravity_history_sync as job
    from api import season_data
    from src import archetype_v2_multi as e1m
    monkeypatch.setattr(season_data, "SEASON_DIR", tmp_path)
    secret = "A" * 40

    def boom(*a, **k):
        raise RuntimeError(f"cannot read /data/season_data/secret/dir/file.parquet token={secret}")
    monkeypatch.setattr(e1m, "run_multi", boom)
    assert job.refresh(now=datetime(2015, 11, 1), fetch=_fetcher([]), sleep=0) is not None
    st = job.health()["steps"]
    assert st["e1_multi"]["ok"] is False and st["e1_multi"]["at"]
    err = st["e1_multi"]["error"]
    assert "RuntimeError" in err and "/data/season_data" not in err and secret not in err and len(err) <= 160
    assert st["predict_current"]["ok"] is True and st["predict_current"]["skipped"]          # ham tablo yok → atlandı (hata değil)
    assert job.health()["e1_multi"] is None                                                   # başarısız: eski/boş sonuç uydurulmaz
    monkeypatch.setattr(e1m, "run_multi", lambda *a, **k: {"seasons_complete": [], "availability": {}})
    from api.db import get_conn
    with get_conn() as c:
        c.execute("UPDATE rankit_sync_state SET last_attempt=datetime('now','-1 day')")      # çift-tetik koruması geçsin
    job.refresh(now=datetime(2016, 11, 1), fetch=_fetcher([]), force=True, sleep=0)
    assert job.health()["steps"]["e1_multi"]["ok"] is True and job.health()["steps"]["e1_multi"]["error"] is None
