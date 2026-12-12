# -*- coding: utf-8 -*-
"""Railway işçisi api/pbp_sync.py: bayrak, limit, kira, nba_season'a yol verme, sağlık, yönetici uçları.
stats.nba.com'a gidilmez (sahte istemci)."""
import sys
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pbp_fakes as F  # noqa: E402
from src.pbp import backfill as bf  # noqa: E402


@pytest.fixture()
def env(tmp_path, monkeypatch):
    import api.db as db
    from api import season_data as sd
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    db.init_db()
    monkeypatch.setattr(sd, "SEASON_DIR", tmp_path / "vol")
    monkeypatch.delenv("PBP_BACKFILL", raising=False)
    monkeypatch.delenv("PBP_BACKFILL_LIMIT", raising=False)
    return tmp_path


def cfg(**kw):
    base = dict(frm="1997-98", to="1996-97", min_delay=0, jitter=0, chunk_games=2)
    base.update(kw)
    return bf.Config(**base)


def test_disabled_by_default_does_nothing_but_reports_disk(env):
    from api import pbp_sync as job
    client = F.FakeClient()
    assert job.run_once(client=client, cfg=cfg()) is None
    assert client.calls == []
    h = job.health()
    assert h["enabled"] is False and h["state"] == "disabled"
    assert h["disk"]["volume_free_bytes"] is not None        # plan §3: boyutu önce ölçeriz
    assert not (env / "vol" / "pbp").exists()                # kapalıyken diske dokunmaz


def test_start_pbp_sync_spawns_no_thread_unless_flagged(env, monkeypatch):
    import threading
    from api import pbp_sync as job
    monkeypatch.setenv("RANKIT_BACKGROUND_JOBS", "1")
    before = {t.name for t in threading.enumerate()}
    job.start_pbp_sync()
    assert "pbp-sync" not in {t.name for t in threading.enumerate()} - before


def test_limit_stops_then_resumes_when_removed(env, monkeypatch):
    from api import pbp_sync as job
    monkeypatch.setenv("PBP_BACKFILL", "1")
    monkeypatch.setenv("PBP_BACKFILL_LIMIT", "3")
    c1 = F.FakeClient()
    out = job.run_once(client=c1, cfg=cfg())
    assert out["state"] == "limit_reached" and c1.count("pbp") == 3
    h = job.health()
    assert h["state"] == "limit_reached" and h["limit"] == 3 and h["fetched_games"] == 3

    c2 = F.FakeClient()                                       # yeniden başlatma limiti sıfırlamaz
    assert job.run_once(client=c2, cfg=cfg())["state"] == "limit_reached"
    assert c2.count("pbp") == 0

    monkeypatch.delenv("PBP_BACKFILL_LIMIT")                  # kullanıcı limiti siler → kaldığı yerden devam
    c3 = F.FakeClient()
    out = job.run_once(client=c3, cfg=cfg())
    assert out["state"] == "complete" and c3.count("pbp") == 8 - 3
    h = job.health()
    assert h["state"] == "idle" or h["state"] == "complete"
    assert h["known_progress_pct"] == 100.0 and h["mismatch"] == 0 and h["failed"] == 0
    assert h["disk"]["pbp_bytes"] > 0


def test_lease_blocks_a_second_process_until_released_or_stale(env):
    from api import pbp_sync as job
    from api.db import get_conn
    assert job.claim_lease() is True
    assert job.claim_lease() is False
    job.release_lease()
    assert job.claim_lease() is True
    with get_conn() as conn:
        conn.execute("UPDATE rankit_sync_state SET last_attempt=datetime('now','-11 minutes') WHERE job_name=?",
                     (job.JOB_NAME,))
    assert job.claim_lease() is True                          # kira yenilenmemiş → devralınır


def test_yields_to_the_daily_season_build(env):
    from api import pbp_sync as job
    from api.db import get_conn
    assert job.nba_season_busy() is False
    with get_conn() as conn:
        conn.execute("INSERT INTO rankit_sync_state(job_name,last_attempt) VALUES('nba_season_build',datetime('now'))")
    assert job.nba_season_busy() is True                       # tur başladı, bitmedi
    with get_conn() as conn:
        conn.execute("UPDATE rankit_sync_state SET last_success=datetime('now','+1 second') WHERE job_name='nba_season_build'")
    assert job.nba_season_busy() is False                      # bitti
    with get_conn() as conn:
        conn.execute("UPDATE rankit_sync_state SET last_success=NULL, last_attempt=datetime('now','-50 minutes') "
                     "WHERE job_name='nba_season_build'")
    assert job.nba_season_busy() is False                      # 45 dk zaman aşımı geçti → takılı sayılmaz


def test_paused_flag_stops_a_new_round(env, monkeypatch):
    from api import pbp_sync as job
    monkeypatch.setenv("PBP_BACKFILL", "1")
    job._store().set_paused(True)
    client = F.FakeClient()
    assert job.run_once(client=client, cfg=cfg()) is None
    assert client.calls == [] and job.health()["state"] == "paused"


def test_schema_error_is_red_in_health(env, monkeypatch):
    from api import pbp_sync as job
    monkeypatch.setenv("PBP_BACKFILL", "1")
    out = job.run_once(client=F.FakeClient(schema_drop="actionType"), cfg=cfg())
    assert out["state"] == "schema_error"
    h = job.health()
    assert h["state"] == "schema_error" and "actionType" in h["last_error"]["error"]


def _client(monkeypatch, admin=True):
    from api import pbp_sync as job
    from api.auth import require_admin
    app = FastAPI()
    app.include_router(job.router)
    if admin:
        app.dependency_overrides[require_admin] = lambda: {"sub": "1"}
    return TestClient(app), job


def test_admin_endpoints_need_admin(env, monkeypatch):
    c, _ = _client(monkeypatch, admin=False)
    assert c.post("/api/admin/pbp/start").status_code in (401, 403)
    assert c.post("/api/admin/pbp/pause").status_code in (401, 403)


def test_admin_start_requires_the_flag_and_pause_sticks(env, monkeypatch):
    c, job = _client(monkeypatch)
    r = c.post("/api/admin/pbp/start").json()
    assert r["ok"] is False and "PBP_BACKFILL" in r["reason"]
    monkeypatch.setenv("PBP_BACKFILL", "1")
    assert c.post("/api/admin/pbp/pause").json() == {"ok": True, "paused": True}
    assert job._store().is_paused() is True
    started = {}
    monkeypatch.setattr(job.threading, "Thread", lambda target, name, daemon: type(
        "T", (), {"start": lambda self: started.update(name=name)})())
    r = c.post("/api/admin/pbp/start").json()
    assert r == {"ok": True, "started": True, "limit": None}
    assert started["name"] == "pbp-manual" and job._store().is_paused() is False


def test_sync_health_exposes_the_pbp_section(env, monkeypatch):
    from api import rankit
    from api.db import get_conn
    app = FastAPI()
    app.include_router(rankit.router)
    r = TestClient(app).get("/api/rankit/sync-health")
    assert r.status_code == 200
    body = r.json()
    assert body["pbp"]["state"] == "disabled" and "disk" in body["pbp"]
    assert "nba_season" in body["providers"]
