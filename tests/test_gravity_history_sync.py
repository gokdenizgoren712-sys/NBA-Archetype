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
