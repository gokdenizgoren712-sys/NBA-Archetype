# -*- coding: utf-8 -*-
"""Sunucuda günlük G-League sezon işi (api/gleague_season_sync.py + src/build_gleague.py)
ve okuma yolunun volume önceliği. stats.nba.com'a gidilmez."""
import json
import os
import sys
import types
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


def _runner(summary, code=0, check=None):
    def run(cmd, **kw):
        assert cmd[1].endswith("build_gleague.py") and "--season" in cmd and "--out" in cmd
        if check:
            check()
        return types.SimpleNamespace(returncode=code, stdout="log\n" + json.dumps(summary) + "\n", stderr="")
    return run


# ── Sunucu işi ──────────────────────────────────────────────────────────────

def test_follows_the_nba_calendar_and_skips_off_season(fresh_db):
    from api import gleague_season_sync as job
    assert job.season_for(datetime(2026, 12, 12)) == "2026-27"
    assert job.refresh(now=datetime(2026, 8, 1), runner=_runner({"ok": True})) is None


def test_successful_build_is_recorded_and_visible_in_health(fresh_db):
    from api import gleague_season_sync as job
    from api.db import get_conn
    out = job.refresh(now=datetime(2026, 12, 12), runner=_runner({"ok": True, "players": 311}))
    assert out["ok"] is True
    with get_conn() as conn:
        run = conn.execute("SELECT provider,season,ok,players,error FROM rankit_sync_runs").fetchone()
        state = conn.execute("SELECT last_success FROM rankit_sync_state WHERE job_name=?", (job.JOB_NAME,)).fetchone()
    assert tuple(run) == ("gleague_season", "2026-27", 1, 311, "")
    assert state["last_success"]

    from api import rankit
    app = FastAPI()
    app.include_router(rankit.router)
    body = TestClient(app).get("/api/rankit/sync-health").json()
    g = body["providers"]["gleague_season"]
    assert g["never_run"] is False and g["last_run"]["players"] == 311 and g["last_run"]["error"] == ""


def test_season_not_started_is_ok_but_noted(fresh_db):
    """Normal sezon geç başlar: Base boş → hata değil, 0 oyuncu + not."""
    from api import gleague_season_sync as job
    from api.db import get_conn
    job.refresh(now=datetime(2026, 11, 1), runner=_runner({"ok": True, "players": 0, "skipped": "no games yet"}))
    with get_conn() as conn:
        run = conn.execute("SELECT ok,players,error FROM rankit_sync_runs").fetchone()
        state = conn.execute("SELECT last_success,last_error FROM rankit_sync_state WHERE job_name=?", (job.JOB_NAME,)).fetchone()
    assert tuple(run) == (1, 0, "no games yet")
    assert state["last_success"] and state["last_error"] == ""


def test_failed_build_keeps_the_error_and_retries_later(fresh_db):
    from api import gleague_season_sync as job
    from api.db import get_conn
    out = job.refresh(now=datetime(2026, 12, 12), runner=_runner(
        {"ok": False, "error": "RuntimeError: stats.nba.com returned no Base table"}, 1))
    assert out["ok"] is False
    with get_conn() as conn:
        run = conn.execute("SELECT ok,error FROM rankit_sync_runs").fetchone()
        state = conn.execute("SELECT last_success,last_error FROM rankit_sync_state WHERE job_name=?", (job.JOB_NAME,)).fetchone()
    assert run["ok"] == 0 and "no Base table" in run["error"]
    assert state["last_success"] is None and "no Base table" in state["last_error"]
    assert job.claim() is False                       # hata tekrarı 6 saat sonra


def test_shares_the_lock_with_the_nba_season_job(fresh_db):
    from api import gleague_season_sync as job, nba_season_sync as nba
    seen = {}
    job.refresh(now=datetime(2026, 12, 12),
                runner=_runner({"ok": True, "players": 1}, check=lambda: seen.update(nba_sees_running=nba.is_running())))
    assert seen["nba_sees_running"] is True           # G-League turu NBA'in is_running()'inde (PBP işçisi buna bakar)
    assert nba.is_running() is False

    assert nba._lock.acquire(blocking=False)          # NBA turu sürüyorken G-League başlamaz
    try:
        called = []
        assert job.refresh(force=True, now=datetime(2026, 12, 12),
                           runner=lambda *a, **k: called.append(1)) is None
        assert called == [] and job.start_now() is False
    finally:
        nba._lock.release()


def test_pbp_worker_yields_to_the_gleague_build_too(fresh_db):
    from api import pbp_sync
    from api.db import get_conn
    assert pbp_sync.nba_season_busy() is False
    with get_conn() as conn:
        conn.execute("INSERT INTO rankit_sync_state(job_name,last_attempt) VALUES('gleague_season_build',datetime('now'))")
    assert pbp_sync.nba_season_busy() is True


def test_job_is_not_started_when_background_jobs_are_off(fresh_db, monkeypatch):
    import threading
    from api import gleague_season_sync as job
    monkeypatch.setenv("RANKIT_BACKGROUND_JOBS", "0")
    before = {t.name for t in threading.enumerate()}
    job.start_gleague_season_sync()
    assert "gleague-season-sync" not in {t.name for t in threading.enumerate()} - before


# ── src/build_gleague.py (sahte tablolar, gerçek orkestrasyon) ───────────────

def _tables(n=4, advanced=True, usage=True, bio=False):
    base = pd.DataFrame({"PLAYER_ID": range(1, n + 1), "PLAYER_NAME": [f"P{i}" for i in range(1, n + 1)],
                         "GP": 10, "MIN": 20.0, "AST": 2.0, "REB": 4.0, "BLK": 0.5, "PTS": 9.0})
    out = {"Base": base}
    if advanced:
        out["Advanced"] = base[["PLAYER_ID", "PLAYER_NAME"]].assign(TS_PCT=0.55)
    if usage:
        out["Usage"] = base[["PLAYER_ID", "PLAYER_NAME"]].assign(USG_PCT=0.2)
    if bio:
        out["Bio"] = base[["PLAYER_ID", "PLAYER_NAME"]].assign(AGE=22.0)
    return out


@pytest.fixture()
def build(tmp_path, monkeypatch):
    import fetch_gleague, score_compat, build_gleague
    state = {"tables": _tables(), "scored": 4}
    monkeypatch.setattr(fetch_gleague, "fetch_gleague_stats", lambda season: state["tables"])
    monkeypatch.setattr(score_compat, "build_score_table",
                        lambda season, league="nba": pd.DataFrame({
                            "PLAYER_ID": range(state["scored"]), "overall_score": [0.5] * state["scored"]}))
    monkeypatch.setenv("NBA_DATA_DIR", str(tmp_path))      # build() bunu kendisi atar; teardown'da eski haline döner
    return build_gleague, state, tmp_path / "work", tmp_path / "vol"


def test_build_writes_the_scores_file_atomically(build):
    mod, state, work, out = build
    res = mod.build("2026-27", work, out)
    assert res["players"] == 4 and res["ranked"] == 4 and res["bio"] is False
    assert (out / "gleague__2026-27__player_scores.parquet").exists()
    assert not list(out.glob(".*.tmp"))
    assert len(pd.read_parquet(out / "gleague__2026-27__player_scores.parquet")) == 4


def test_build_before_the_season_starts_is_a_skip_not_an_error(build):
    mod, state, work, out = build
    state["tables"] = {"Base": _tables()["Base"].iloc[0:0], "Advanced": _tables()["Advanced"], "Usage": _tables()["Usage"]}
    res = mod.build("2026-27", work, out)
    assert res["skipped"] == "no games yet" and res["players"] == 0
    assert not out.exists() or not list(out.glob("gleague__*"))


def test_build_fails_when_a_table_never_arrived(build):
    mod, state, work, out = build
    state["tables"] = _tables(advanced=False)
    with pytest.raises(RuntimeError, match="Advanced"):
        mod.build("2026-27", work, out)
    assert not out.exists() or not list(out.glob("gleague__*"))     # yarım tablo yayınlanmaz


def test_partial_fetch_does_not_replace_a_bigger_published_file(build):
    """Havuz koruması SEZON-GÖRELİ: sabit eşik yok, yalnız 'yayındakinin yarısının altı' reddedilir."""
    mod, state, work, out = build
    state["scored"] = 10
    mod.build("2026-27", work, out)
    state["scored"] = 4                                              # 10'un yarısı (5) altında
    with pytest.raises(RuntimeError, match="partial fetch"):
        mod.build("2026-27", work, out)
    assert len(pd.read_parquet(out / "gleague__2026-27__player_scores.parquet")) == 10
    state["scored"] = 6                                              # yarının üstü → yayınlanır
    assert mod.build("2026-27", work, out)["players"] == 6


def test_early_season_small_pool_is_fine(build):
    """İlk günlerde az oyuncu normal: yayında dosya yokken 1 oyuncu bile yazılır."""
    mod, state, work, out = build
    state["tables"], state["scored"] = _tables(n=1), 1
    assert mod.build("2026-27", work, out)["players"] == 1


# ── Okuma yolu: önce volume, sonra repo data/'sı ─────────────────────────────

@pytest.fixture()
def dirs(tmp_path, monkeypatch):
    from api import season_data as sd
    repo, vol = tmp_path / "repo", tmp_path / "vol"
    repo.mkdir(); vol.mkdir()
    monkeypatch.setattr(sd, "DATA", repo)
    monkeypatch.setattr(sd, "SEASON_DIR", vol)
    return repo, vol


def _gl(n):
    src = ROOT / "data" / "gleague__2025-26__player_scores.parquet"
    if not src.exists():
        pytest.skip("gleague 2025-26 skor dosyası yok")
    return pd.read_parquet(src).head(n)


def test_read_path_prefers_the_volume_then_falls_back_to_repo(dirs):
    import api.main as m
    repo, vol = dirs
    name = "gleague__2025-26__player_scores.parquet"
    _gl(30).to_parquet(repo / name)
    assert len(m._load_gleague_scores("2025-26")) == 30            # yalnız repo
    _gl(12).to_parquet(vol / name)
    assert len(m._load_gleague_scores("2025-26")) == 12            # volume kazanır
    (vol / name).unlink()
    assert len(m._load_gleague_scores("2025-26")) == 30            # volume'dan düşerse repo


def test_new_volume_file_is_picked_up_without_clearing_the_cache(dirs):
    import api.main as m
    repo, vol = dirs
    name = "gleague__2026-27__player_scores.parquet"
    _gl(10).to_parquet(vol / name)
    assert len(m._load_gleague_scores("2026-27")) == 10
    _gl(25).to_parquet(vol / name)                                  # günlük iş dosyayı yeniledi
    os.utime(vol / name, (1e9, 2e9))                                # mtime farkı (aynı saniye riskine karşı)
    assert len(m._load_gleague_scores("2026-27")) == 25


def test_seasons_list_is_the_union_of_volume_and_repo(dirs):
    import api.main as m
    repo, vol = dirs
    _gl(5).to_parquet(repo / "gleague__2025-26__player_scores.parquet")
    _gl(5).to_parquet(vol / "gleague__2026-27__player_scores.parquet")
    _gl(5).to_parquet(vol / "gleague__2025-26__player_scores.parquet")      # iki yerde → bir kez
    assert m._league_seasons("gleague") == ["2026-27", "2025-26"]
    assert m._league_seasons("ncaa") == []


def test_missing_season_still_raises_file_not_found(dirs):
    import api.main as m
    with pytest.raises(FileNotFoundError):
        m._load_gleague_scores("2030-31")


def test_clear_cache_alias_still_works(dirs):
    import api.main as m
    m._load_gleague_scores.cache_clear()                            # /api/admin/clear-cache bunu çağırır


def test_startup_no_longer_expects_a_gleague_file_the_repo_never_has():
    import api.main as m
    assert "gleague__2026-27__player_scores.parquet" not in m._CRITICAL_DATA_FILES
    assert "gleague__2025-26__player_scores.parquet" in m._CRITICAL_DATA_FILES
