# -*- coding: utf-8 -*-
"""Admin Content Studio: tablo hesapları (saf), günlük maç kaydı işi (sahte istemci), admin uçları. Ağ yok."""
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import content_fakes as F  # noqa: E402
from src.content import tables as T  # noqa: E402

SUNDAY_NOON = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)      # ET Pazar 07:00


@pytest.fixture(scope="module")
def prepared():
    p, t = F.season()
    return T.prepare(p, t)


def table(res, key):
    return next(x for x in res["tables"] if x["key"] == key)


# ── Zaman ────────────────────────────────────────────────────────────────────

def test_et_handles_daylight_saving():
    assert T.et_now(datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)).hour == 7        # EST (UTC-5)
    assert T.et_now(datetime(2026, 7, 1, 3, 0, tzinfo=timezone.utc)).strftime("%m-%d %H") == "06-30 23"   # EDT (UTC-4)
    # geçiş günleri: 2026-03-08 07:00 UTC'de başlar, 2026-11-01 06:00 UTC'de biter
    assert T.et_now(datetime(2026, 3, 8, 6, 59, tzinfo=timezone.utc)).hour == 1
    assert T.et_now(datetime(2026, 3, 8, 7, 0, tzinfo=timezone.utc)).hour == 3
    assert T.et_now(datetime(2026, 11, 1, 5, 59, tzinfo=timezone.utc)).hour == 1
    assert T.et_now(datetime(2026, 11, 1, 6, 0, tzinfo=timezone.utc)).hour == 1


def test_last_completed_week_is_sunday_to_saturday():
    assert T.last_completed_week(date(2026, 12, 13)) == ("2026-12-06", "2026-12-12")      # Pazar → biten hafta
    assert T.last_completed_week(date(2026, 12, 12)) == ("2026-11-29", "2026-12-05")      # Cumartesi: hafta henüz bitmedi
    assert T.last_completed_week(date(2026, 12, 16)) == ("2026-12-06", "2026-12-12")
    assert T.week_of("2026-12-09") == ("2026-12-06", "2026-12-12")
    assert T.week_of("2026-12-06") == ("2026-12-06", "2026-12-12")
    assert T.week_of("2026-12-12") == ("2026-12-06", "2026-12-12")


# ── Dün gece ─────────────────────────────────────────────────────────────────

def test_last_night_defaults_to_latest_game_day_and_lists_scores(prepared):
    p, t = prepared
    res = T.last_night(p, t, {1: "Engine"})
    assert res["date"] == "2026-12-16" and res["dates"][0] == "2026-12-16" and res["summary"]["games"] == 2
    scores = table(res, "scores")["rows"]
    assert {(r["away"], r["home"]) for r in scores} == {("LAL", "BOS"), ("DEN", "GSW")}
    assert all("winner" in r and "margin" in r for r in scores)


def test_last_night_picks_chosen_day_with_flags_and_archetype(prepared):
    p, t = prepared
    res = T.last_night(p, t, {1: "Engine"}, day="2026-12-12")
    top = table(res, "top")["rows"]
    star = top[0]
    assert star["player"] == "Star One" and star["arch"] == "Engine" and star["pts"] == 44
    assert star["opp"] == "vs LAL" and "TD" in star["tags"] and "SH: PTS" in star["tags"]
    assert star["gmsc"] > top[1]["gmsc"]
    assert any(r["player"] == "Star One" for r in table(res, "milestones")["rows"])
    assert res["summary"]["triple_doubles"] == 1


def test_unknown_day_falls_back_to_latest_and_empty_data_is_safe(prepared):
    p, t = prepared
    assert T.last_night(p, t, day="1999-01-01")["date"] == "2026-12-16"
    empty = T.last_night(p.iloc[0:0], t.iloc[0:0])
    assert empty["date"] is None and empty["tables"] == []


def test_leaders_skip_zero_values_and_season_highs_need_history(prepared):
    p, t = prepared
    res = T.last_night(p, t, day="2026-12-16")
    blk = [r for r in table(res, "leaders")["rows"] if r["category"] == "BLK"]
    assert all(r["value"] > 0 for r in blk)
    first = T.last_night(p, t, day="2026-11-29")
    assert all("SH:" not in r["tags"] for r in table(first, "top")["rows"])     # ilk maçlarda sezon-yüksek yok


def test_game_score_is_hollinger():
    p, t = F.build([("2026-12-01", [("g1", "LAL", "BOS", 90, 100, [(1, 30, 10, 5, 2, 1, 3)])])])
    P, _ = T.prepare(p, t)
    r = P.iloc[0]
    expect = 30 + 0.4 * 10 - 0.7 * 15 - 0.4 * (6 - 5) + 0.7 * 1 + 0.3 * 9 + 2 + 0.7 * 5 + 0.7 * 1 - 0.4 * 2 - 2
    assert abs(r["GMSC"] - round(expect, 1)) < 0.11


# ── Geçen hafta ──────────────────────────────────────────────────────────────

def test_last_week_default_window_and_sections(prepared):
    p, t = prepared
    res = T.last_week(p, t, {1: "Engine"}, today_et=date(2026, 12, 13))
    assert (res["start"], res["end"]) == ("2026-12-06", "2026-12-12")
    assert {x["key"] for x in res["tables"]} == {"top", "leaders", "teams", "surprises"}
    top = table(res, "top")["rows"]
    assert top[0]["player"] == "Star One" and top[0]["date"] == "2026-12-12"
    assert all("2026-12-06" <= r["date"] <= "2026-12-12" for r in top)


def test_weekly_leaders_use_a_season_relative_minimum(prepared):
    p, t = prepared
    res = T.last_week(p, t, {}, start="2026-12-06")
    note = table(res, "leaders")["note"]
    assert "Minimum 3 games" in note and "4 games" in note          # haftada en çok maç: 4 → %60 = 3
    pts = [r for r in table(res, "leaders")["rows"] if r["category"] == "PTS"]
    assert all(r["gp"] >= 3 for r in pts) and pts[0]["player"] == "Star One"
    # kısa hafta: eşik de küçülür (sabit bir sayı değil)
    short = T.last_week(p, t, {}, start="2026-12-13")               # 14 ve 16 Aralık: en çok 2 maç
    assert "Minimum 2 games" in table(short, "leaders")["note"]
    assert T.last_week(p, t, {}, start="2026-12-20")["tables"] == []   # maçsız hafta: boş, hata yok


def test_team_records_and_surprises(prepared):
    p, t = prepared
    res = T.last_week(p, t, {}, start="2026-12-06")
    teams = {r["team"]: r for r in table(res, "teams")["rows"]}
    assert teams["BOS"]["record"] == "4-0" and teams["BOS"]["net"] == 5.0
    sur = table(res, "surprises")["rows"]
    assert sur[0]["player"] == "Star One" and sur[0]["delta"] > 0
    deltas = [r["delta"] for r in sur]
    assert deltas == sorted(deltas, reverse=True)


def test_surprises_ignore_players_without_enough_earlier_games(prepared):
    p, t = prepared
    res = T.last_week(p, t, {}, start="2026-11-29")                 # hafta öncesi maç yok
    assert table(res, "surprises")["rows"] == []


# ── Günlük maç kaydı işi (sahte istemci) ─────────────────────────────────────

class FakeNba:
    def __init__(self, drop=None, empty=False):
        self.p, self.t = F.season()
        self.drop, self.empty, self.calls = drop, empty, []

    def gamelog(self, season, season_type, kind):
        self.calls.append((season, season_type, kind))
        df = self.p if kind == "player" else self.t
        if self.empty or season_type == "Playoffs":
            return pd.DataFrame(columns=df.columns)
        return df.drop(columns=[self.drop]) if self.drop and self.drop in df.columns else df.copy()


@pytest.fixture()
def env(tmp_path, monkeypatch):
    import api.db as db
    from api import content_studio as cs, season_data as sd
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    db.init_db()
    monkeypatch.setattr(sd, "SEASON_DIR", tmp_path / "vol")
    sd.invalidate()
    cs.invalidate()
    yield tmp_path
    cs.invalidate()
    sd.invalidate()


def test_fetch_and_store_writes_volume_files_and_validates(env):
    from api import content_sync as cx, content_studio as cs
    c = FakeNba()
    out = cx.fetch_and_store("2026-27", client=c, sleep=lambda s: None)
    assert out["players"] == 60 and out["last_date"] == "2026-12-16"
    assert len(c.calls) == 4                                          # oyuncu/takım × normal sezon/playoff
    pp, tp = cs._paths("2026-27")
    assert pp.exists() and tp.exists() and str(pp).startswith(str(env / "vol" / "content"))
    assert cs.latest_season() == "2026-27"


def test_schema_drift_or_no_games_never_writes_files(env):
    from api import content_sync as cx, content_studio as cs
    from src.pbp.fetch import SchemaError
    with pytest.raises(SchemaError):
        cx.fetch_and_store("2026-27", client=FakeNba(drop="MATCHUP"), sleep=lambda s: None)
    assert cx.fetch_and_store("2026-27", client=FakeNba(empty=True), sleep=lambda s: None)["skipped"] == "no games yet"
    assert cs.latest_season() is None
    # takımda REQUIRED_TEAM'de olup gamelog doğrulamasında olmayan sütun da kontrol edilir
    with pytest.raises(SchemaError):
        cx.fetch_and_store("2026-27", client=FakeNba(drop="WL"), sleep=lambda s: None)
    assert cs.latest_season() is None


def test_refresh_claims_daily_and_makes_the_sunday_snapshot_once(env):
    from api import content_sync as cx, content_studio as cs
    c = FakeNba()
    out = cx.refresh(client=c, now=SUNDAY_NOON, sleep=lambda s: None)
    assert out["ok"] and out["snapshot"] == "2026-12-06"                     # Pazar: biten haftanın anlık görüntüsü
    assert cs.list_snapshots() == ["2026-12-06"]
    n = len(c.calls)
    assert cx.refresh(client=c, now=SUNDAY_NOON, sleep=lambda s: None) is None   # aynı gün tekrar çekmez
    assert len(c.calls) == n
    forced = cx.refresh(force=True, client=c, now=SUNDAY_NOON, sleep=lambda s: None)
    assert cx.refresh(force=True, client=c, now=SUNDAY_NOON, sleep=lambda s: None) is None   # 10 dk çift-tetik koruması
    assert "snapshot" not in (forced or {})                                  # zaten vardı: üstüne yazmaz


def test_daily_threshold_waits_until_after_09_utc():
    from api import content_sync as cx
    assert cx._threshold(datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)) == "2026-12-13 09:00:00"
    assert cx._threshold(datetime(2026, 12, 13, 8, 0, tzinfo=timezone.utc)) == "2026-12-12 09:00:00"


def test_refresh_is_off_in_the_offseason_and_shares_the_nba_lock(env):
    from api import content_sync as cx, nba_season_sync
    assert cx.refresh(client=FakeNba(), now=datetime(2026, 8, 1, tzinfo=timezone.utc)) is None
    assert cx._lock is nba_season_sync._lock
    assert nba_season_sync._lock.acquire(blocking=False)
    try:
        assert cx.refresh(client=FakeNba(), now=SUNDAY_NOON) is None         # NBA turu sürerken beklemez, geçer
    finally:
        nba_season_sync._lock.release()


def test_failed_round_is_recorded_and_retried_after_an_hour(env):
    from api import content_sync as cx
    out = cx.refresh(client=FakeNba(drop="MATCHUP"), now=SUNDAY_NOON, sleep=lambda s: None)
    assert out["ok"] is False and "dropped columns" in out["error"]
    assert cx.job_state()["last_error"]
    assert cx.refresh(client=FakeNba(), now=SUNDAY_NOON, sleep=lambda s: None) is None    # 1 saat dolmadı


# ── Admin uçları ────────────────────────────────────────────────────────────

@pytest.fixture()
def api(env, monkeypatch):
    from api import content_studio as cs, content_sync as cx, season_data as sd
    from api.auth import require_admin
    scores = env / "vol"
    scores.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({"PLAYER_ID": [1, 2], "primary_arch": ["Engine", "Anchor"]}).to_parquet(scores / "2026-27__player_scores.parquet")
    sd.invalidate()
    app = FastAPI()
    app.include_router(cs.router)
    app.dependency_overrides[require_admin] = lambda: {"sub": "1"}
    cx.refresh(client=FakeNba(), now=SUNDAY_NOON, sleep=lambda s: None)
    monkeypatch.setattr(T, "et_now", lambda now_utc=None: datetime(2026, 12, 13, 7, 0))      # "bugün" = ET Pazar sabahı
    return TestClient(app), cs


def test_endpoints_need_admin(env):
    from api import content_studio as cs
    c = TestClient(_app_no_auth(cs))
    for method, path in (("get", "/api/admin/content/status"), ("get", "/api/admin/content/last-night"),
                         ("get", "/api/admin/content/last-week"), ("post", "/api/admin/content/refresh")):
        assert getattr(c, method)(path).status_code in (401, 403), path


def _app_no_auth(cs):
    app = FastAPI()
    app.include_router(cs.router)
    return app


def test_no_data_yet_is_a_clear_503_not_a_crash(env):
    from api import content_studio as cs
    from api.auth import require_admin
    app = _app_no_auth(cs)
    app.dependency_overrides[require_admin] = lambda: {"sub": "1"}
    c = TestClient(app)
    assert c.get("/api/admin/content/last-night").status_code == 503
    assert c.get("/api/admin/content/last-week").status_code == 503
    s = c.get("/api/admin/content/status").json()
    assert s["season"] is None and s["latest_date"] is None


def test_last_night_endpoint_has_tables_and_archetype_badge(api):
    c, _ = api
    r = c.get("/api/admin/content/last-night?date=2026-12-12").json()
    assert r["date"] == "2026-12-12" and r["season"] == "2026-27"
    top = next(t for t in r["tables"] if t["key"] == "top")
    assert top["rows"][0]["arch"] == "Engine" and top["columns"][0] == {"key": "player", "label": "Player"}
    assert c.get("/api/admin/content/last-night?date=bad").status_code == 422


def test_last_week_endpoint_serves_the_frozen_snapshot_and_lists_weeks(api):
    c, cs = api
    r = c.get("/api/admin/content/last-week").json()
    assert (r["start"], r["end"]) == ("2026-12-06", "2026-12-12")
    assert r["snapshot"]["frozen"] is True and "2026-12-06" in r["weeks"]
    # Donmuş: veri değişse de anlık görüntü aynı kalır; ?live=true canlı hesaplar
    snap = cs._snap_path("2026-12-06")
    assert snap.exists()
    live = c.get("/api/admin/content/last-week?start=2026-12-09&live=true").json()
    assert live["snapshot"] is None and live["start"] == "2026-12-06"
    assert c.get("/api/admin/content/last-week?start=nope").status_code == 422
    status = c.get("/api/admin/content/status").json()
    assert status["latest_date"] == "2026-12-16" and status["snapshots"] == ["2026-12-06"] and status["arch_players"] == 2


def test_refresh_endpoint_starts_a_job_or_says_why_not(api, monkeypatch):
    c, _ = api
    from api import content_sync as cx
    started = []
    monkeypatch.setattr(cx, "start_now", lambda: started.append(1) or True)
    assert c.post("/api/admin/content/refresh").json() == {"ok": True, "started": True}
    monkeypatch.setattr(cx, "start_now", lambda: False)
    assert c.post("/api/admin/content/refresh").json()["ok"] is False
