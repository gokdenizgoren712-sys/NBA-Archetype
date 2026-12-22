# -*- coding: utf-8 -*-
"""Geçmiş sezon ham tablo toplama işi (src/raw_history.py + api/raw_history_sync.py): kaldığı yerden devam, hata durdurur ve bekletir,
boş yanıt kaydedilir, bayrak kapalıyken hiçbir şey olmaz, canlı sezon yükleyicileri bu dosyalardan ETKİLENMEZ."""
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "config")]
from src import raw_history as rh                              # noqa: E402


def _df(table, rows=3):
    key = "PERSON_ID" if table == "PlayerIndex" else "PLAYER_ID"
    cols = {key: list(range(rows)), "MIN": [20.0] * rows, "GP": [50] * rows, "USG_PCT": [0.2] * rows}
    return pd.DataFrame(cols)


def test_seasons_and_request_count():
    s = rh.seasons()
    assert s[0] == "2024-25" and s[-1] == "2013-14" and len(s) == 12 and len(rh.TABLES) == 16 and rh.requests_total() == 192


def test_budget_resume_and_nothing_refetched(tmp_path):
    calls = []
    def fetch(season, table):
        calls.append((season, table)); return _df(table)
    s1 = rh.run(tmp_path, fetch=fetch, sleep=0, max_requests=20)
    assert s1["requests"] == 20 and s1["stopped_by_budget"] and s1["remaining"] == 192 - 20 and not s1["halted"]
    assert (tmp_path / "raw_history" / "2024-25" / "Base.parquet").exists()
    s2 = rh.run(tmp_path, fetch=fetch, sleep=0, max_requests=500)
    assert s2["remaining"] == 0 and len(calls) == 192 and len(set(calls)) == 192                 # ilk 20 tekrar istenmedi
    assert rh.digest(tmp_path)["requests_done"] == 192 and all(r["complete"] for r in rh.digest(tmp_path)["seasons"])


def test_empty_and_missing_columns_are_recorded_not_errors(tmp_path):
    def fetch(season, table):
        if table == "Hustle" and season == "2013-14":
            return pd.DataFrame(columns=["PLAYER_ID", "CONTESTED_SHOTS"])               # boş ama kolonlar var
        if table == "PT_Drives" and season == "2013-14":
            return pd.DataFrame({"X": [1, 2]})                                          # anahtar kolon yok
        return _df(table)
    rh.run(tmp_path, fetch=fetch, sleep=0, max_requests=500)
    man = rh.read_manifest(tmp_path, "2013-14")["tables"]
    assert man["Hustle"]["status"] == "empty" and man["Hustle"]["columns_seen"] == ["PLAYER_ID", "CONTESTED_SHOTS"]
    assert man["PT_Drives"]["status"] == "ok" and man["PT_Drives"]["missing_columns"] == ["PLAYER_ID"] and man["PT_Drives"]["columns_seen"] == ["X"]
    d = {r["season"]: r for r in rh.digest(tmp_path)["seasons"]}["2013-14"]
    assert d["empty_tables"] == ["Hustle"] and d["missing_columns"] == {"PT_Drives": ["PLAYER_ID"]} and d["complete"]


@pytest.mark.parametrize("msg,kind,hours", [("HTTP 429 Too Many Requests", "rate_limited", 24), ("403 Forbidden", "blocked", 48), ("Read timed out", "timeout", 6),
                                            ("Expecting value: line 1 column 1", "bad_response", 12), ("boom", "other", 12)])
def test_error_halts_the_round_records_it_and_waits(tmp_path, msg, kind, hours):
    calls = []
    def fetch(season, table):
        calls.append(table)
        if len(calls) == 3:
            raise RuntimeError(msg)
        return _df(table)
    s = rh.run(tmp_path, fetch=fetch, sleep=0)
    assert len(calls) == 3 and s["halted"]["kind"] == kind and s["halted"]["wait_hours"] == hours and s["halted"]["table"] == rh.TABLE_NAMES[2]
    e = rh.read_manifest(tmp_path, "2024-25")["tables"][rh.TABLE_NAMES[2]]
    assert e["status"] == "error" and e["kind"] == kind and msg[:8] in e["error"]
    assert rh.waiting_until(tmp_path) is not None                                       # uzun bekleme
    assert not rh.table_done(tmp_path, "2024-25", rh.TABLE_NAMES[2])                    # hata tablosu kaldığı yerden yeniden istenecek
    assert rh.table_done(tmp_path, "2024-25", rh.TABLE_NAMES[1])


def test_digest_and_health_do_not_create_folders(tmp_path):
    d = rh.digest(tmp_path)
    assert d["requests_done"] == 0 and not (tmp_path / "raw_history").exists()
    assert rh.waiting_until(tmp_path) is None and len(rh.pending(tmp_path)) == 192


@pytest.fixture()
def server(tmp_path, monkeypatch):
    import api.db as db
    from api import raw_history_sync as job, season_data as sd
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db"); db.init_db()
    vol = tmp_path / "vol"; vol.mkdir()
    monkeypatch.setattr(sd, "SEASON_DIR", vol)
    return job, vol, monkeypatch


def test_flag_off_does_nothing_and_creates_no_folder(server):
    job, vol, mp = server
    mp.delenv(job.FLAG, raising=False)
    assert job.refresh(fetch=lambda s, t: (_ for _ in ()).throw(AssertionError("istek atılmamalı"))) is None
    assert job.health() == {"enabled": False, "state": "off"} and not (vol / "raw_history").exists() and job.start_now() is False
    job.start_raw_history_sync()                                                        # bayrak kapalı: işçi başlamaz (hata da vermez)


def test_flag_on_round_and_health_and_wait_after_error(server):
    job, vol, mp = server
    mp.setenv(job.FLAG, "1")
    assert job.health()["state"] == "not_run"
    n = {"i": 0}
    def fetch(season, table):
        n["i"] += 1
        if n["i"] == 6:
            raise RuntimeError("429 Too Many Requests")
        return _df(table)
    s = job.refresh(fetch=fetch, sleep=0, max_requests=40)
    assert s["requests"] == 6 and s["halted"]["kind"] == "rate_limited"
    h = job.health()
    assert h["enabled"] and h["state"] == "waiting" and h["waiting_until"] and h["requests_left"] == 192 - 5 and h["seasons"][0]["tables_error"] == 1
    assert job.refresh(force=True, fetch=lambda s_, t: _df(t), sleep=0) is None         # force bile beklemeyi atlamaz
    assert n["i"] == 6


def test_flag_on_completes_and_stops_asking(server):
    job, vol, mp = server
    mp.setenv(job.FLAG, "1")
    s = job.refresh(fetch=lambda s_, t: _df(t), sleep=0, max_requests=500)
    assert s["remaining"] == 0 and job.health()["state"] == "done"
    assert job.refresh(force=True, fetch=lambda s_, t: (_ for _ in ()).throw(AssertionError), sleep=0) is None


def test_live_season_loaders_ignore_raw_history_files(server):
    """Ham tablolar alt klasörde: sezon bulucu, current_season ve player_scores yolu DEĞİŞMEZ."""
    job, vol, mp = server
    from api import season_data as sd
    mp.setenv(job.FLAG, "1")
    before = (sd.scored_seasons(), sd.season_file("2023-24", "player_scores"), sd.season_file("2024-25", "merged"))
    sd.invalidate(); cur0 = sd.current_season()
    job.refresh(fetch=lambda s_, t: _df(t), sleep=0, max_requests=500)
    assert (vol / "raw_history" / "2023-24" / "Base.parquet").exists()
    (vol / "raw_history" / "2023-24" / "2023-24__player_scores.parquet").write_bytes(b"x")          # kötü niyetli isim bile alt klasörde görünmemeli
    sd.invalidate()
    after = (sd.scored_seasons(), sd.season_file("2023-24", "player_scores"), sd.season_file("2024-25", "merged"))
    assert after == before and sd.current_season() == cur0 and "raw_history" not in str(after[1])


def test_sync_health_endpoint_exposes_raw_history(server):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from api import rankit
    job, vol, mp = server
    app = FastAPI(); app.include_router(rankit.router)
    mp.delenv(job.FLAG, raising=False)
    assert TestClient(app).get("/api/rankit/sync-health").json()["raw_history"] == {"enabled": False, "state": "off"}
    mp.setenv(job.FLAG, "1")
    body = TestClient(app).get("/api/rankit/sync-health").json()
    assert body["raw_history"]["state"] == "not_run" and body["raw_history"]["requests_left"] == 192 and not (vol / "raw_history").exists()
