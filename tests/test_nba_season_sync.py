# -*- coding: utf-8 -*-
"""Sunucuda güncel NBA sezonunu üreten iş (api/nba_season_sync.py +
src/build_season.py).

stats.nba.com testte çağrılmaz: çekme adımları 2025-26'nın gerçek dosyalarıyla
taklit edilir; skorlama, versatility ve volume'a yazma gerçek kodla koşar.
"""
import json
import shutil
import sys
import types
from datetime import datetime
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))


@pytest.fixture()
def fresh_db(tmp_path, monkeypatch):
    import api.db as db
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    db.init_db()
    return tmp_path


def test_season_follows_the_nba_calendar():
    from api.nba_season_sync import season_for
    assert season_for(datetime(2026, 10, 20)) == "2026-27"
    assert season_for(datetime(2027, 3, 1)) == "2026-27"
    assert season_for(datetime(2027, 6, 15)) == "2026-27"     # finaller
    assert season_for(datetime(2027, 8, 1)) is None           # sezon dışı: koşmaz


def test_claim_spacing_and_manual_trigger(fresh_db):
    from api import nba_season_sync as job
    assert job.claim() is True
    assert job.claim() is False                  # ikinci process / tekrar
    assert job.claim(force=True) is False        # çift tıklama koruması (10 dk)
    from api.db import get_conn
    with get_conn() as conn:
        conn.execute("UPDATE rankit_sync_state SET last_attempt=datetime('now','-11 minutes') WHERE job_name=?",
                     (job.JOB_NAME,))
    assert job.claim() is False                  # normal kural: hata tekrarı 6 saat
    assert job.claim(force=True) is True         # yönetici: hemen


def _fake_runner(summary, code=0):
    def run(cmd, **kw):
        assert cmd[1].endswith("build_season.py") and "--season" in cmd
        return types.SimpleNamespace(returncode=code, stdout="log satiri\n" + json.dumps(summary) + "\n", stderr="")
    return run


def test_successful_build_is_recorded_and_visible_in_health(fresh_db, monkeypatch):
    from api import nba_season_sync as job, season_data as sd
    monkeypatch.setattr(sd, "SEASON_DIR", fresh_db / "vol")
    out = job.refresh(now=datetime(2026, 12, 2), runner=_fake_runner({"ok": True, "players": 512}))
    assert out["ok"] is True
    from api.db import get_conn
    with get_conn() as conn:
        run = conn.execute("SELECT provider, season, ok, players, error FROM rankit_sync_runs").fetchone()
        state = conn.execute("SELECT last_success FROM rankit_sync_state WHERE job_name=?", (job.JOB_NAME,)).fetchone()
    assert tuple(run) == ("nba_season", "2026-27", 1, 512, "")
    assert state["last_success"]


def test_failed_build_keeps_the_error_and_does_not_mark_success(fresh_db, monkeypatch):
    from api import nba_season_sync as job, season_data as sd
    monkeypatch.setattr(sd, "SEASON_DIR", fresh_db / "vol")
    out = job.refresh(now=datetime(2026, 12, 2),
                      runner=_fake_runner({"ok": False, "error": "RuntimeError: stats.nba.com returned only 0 players"}, 1))
    assert out["ok"] is False
    from api.db import get_conn
    with get_conn() as conn:
        run = conn.execute("SELECT ok, error FROM rankit_sync_runs").fetchone()
        state = conn.execute("SELECT last_success, last_error FROM rankit_sync_state WHERE job_name=?", (job.JOB_NAME,)).fetchone()
    assert run["ok"] == 0 and "0 players" in run["error"]
    assert state["last_success"] is None and "0 players" in state["last_error"]


def test_off_season_does_nothing(fresh_db):
    from api import nba_season_sync as job
    assert job.refresh(now=datetime(2026, 8, 1), runner=_fake_runner({"ok": True})) is None


def test_build_scores_a_season_into_the_output_dir(tmp_path, monkeypatch):
    """Gerçek build_score_table + versatility, sahte çekme. Çıktı yalnızca her
    adım bitince ve atomik yazılır; sezon adı dosyalara doğru geçer."""
    src_bref = ROOT / "data" / "2025-26__merged_bref.parquet"
    if not src_bref.exists():
        pytest.skip("2025-26 merged_bref yok")
    import build_season
    import fetch_data, fetch_bref_positions, score_compat
    season, work, out = "2026-27", tmp_path / "work", tmp_path / "vol"

    def fake_fetch(s, save=True):
        df = pd.read_parquet(src_bref)
        df.to_parquet(work / f"{s}__merged.parquet")
        return df

    def fake_bref(s):
        df = pd.read_parquet(src_bref)
        df.to_parquet(work / f"{s}__merged_bref.parquet")
        return df

    from nba_api.stats.endpoints import leaguestandingsv3

    class FakeStandings:                                   # ağ yok: 30 takımlık sahte puan durumu
        def __init__(self, **kw):
            assert kw["season"] == season

        def get_data_frames(self):
            return [pd.DataFrame({"TeamSlug": [f"t{i}" for i in range(30)], "WINS": 10, "LOSSES": 5,
                                  "Conference": ["East", "West"] * 15})]

    monkeypatch.setattr(leaguestandingsv3, "LeagueStandingsV3", FakeStandings)
    monkeypatch.setattr(fetch_data, "fetch_full_season", fake_fetch)
    monkeypatch.setattr(fetch_bref_positions, "merge_bref_positions", fake_bref)
    monkeypatch.setattr(score_compat, "SEASON_INPUT_DIR", work)   # alt süreçte NBA_DATA_DIR'den gelir
    monkeypatch.setenv("NBA_DATA_DIR", str(work))
    summary = build_season.build(season, work, out)
    assert summary["season"] == season and summary["players"] >= build_season.MIN_PLAYERS
    assert summary["standings_error"] is None
    for kind in build_season.OUTPUT_KINDS:
        assert (out / f"{season}__{kind}.parquet").exists()
    assert not list(out.glob(".*.tmp"))
    scores = pd.read_parquet(out / f"{season}__player_scores.parquet")
    assert {"PLAYER_NAME", "primary_arch", "overall_score"} <= set(scores.columns)


def test_too_few_players_never_reaches_the_output_dir(tmp_path, monkeypatch):
    import build_season
    import fetch_data
    monkeypatch.setattr(fetch_data, "fetch_full_season", lambda s, save=True: pd.DataFrame({"PLAYER_ID": [1, 2]}))
    with pytest.raises(RuntimeError, match="only 2 players"):
        build_season.build("2026-27", tmp_path / "work", tmp_path / "vol")
    assert not (tmp_path / "vol").exists()


def test_bref_failure_still_builds_the_season(tmp_path, monkeypatch):
    """B-Ref düşerse sezon yine üretilir (nba_api pozisyonu + proxy BPM)."""
    src_bref = ROOT / "data" / "2025-26__merged_bref.parquet"
    if not src_bref.exists():
        pytest.skip("2025-26 merged_bref yok")
    import build_season
    import fetch_data, fetch_bref_positions, score_compat
    work, out = tmp_path / "work", tmp_path / "vol"

    def fake_fetch(s, save=True):
        df = pd.read_parquet(src_bref).drop(columns=["bref_pos", "bref_pos_raw"], errors="ignore")
        df.to_parquet(work / f"{s}__merged.parquet")
        return df

    def broken_bref(s):
        raise RuntimeError("429 Too Many Requests")

    monkeypatch.setattr(fetch_data, "fetch_full_season", fake_fetch)
    monkeypatch.setattr(fetch_bref_positions, "merge_bref_positions", broken_bref)
    monkeypatch.setattr(score_compat, "SEASON_INPUT_DIR", work)
    summary = build_season.build("2026-27", work, out)
    assert "429" in summary["bref_error"]
    assert (out / "2026-27__player_scores.parquet").exists()
    assert (out / "2026-27__versatility.parquet").exists()
    # yedek pozisyon kuralı açık: dosya yazılır ama pozisyonların hepsi "geçen sezondan" işaretli (bu sezonun gerçek B-Ref'i gibi görünmez)
    mb = pd.read_parquet(out / "2026-27__merged_bref.parquet")
    assert set(mb["bref_pos_source"].dropna()) == {"previous_bref"} and summary["position_source"]["bref"] == 0
