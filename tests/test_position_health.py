# -*- coding: utf-8 -*-
"""B-Ref düşünce görünürlük (Aşama 1): sağlık alanları, ham tablonun volume'a yazılması, ham tablo seçimi, yedek pozisyon 'ya olsaydı' raporu."""
import json
import os
import sys
import types
from datetime import datetime
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
SRC = ROOT / "data" / "2025-26__merged_bref.parquet"
needs_data = pytest.mark.skipif(not SRC.exists(), reason="2025-26 merged_bref yok")


@pytest.fixture()
def fresh_db(tmp_path, monkeypatch):
    import api.db as db
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    db.init_db()
    return tmp_path


def test_masking_and_stage_detection():
    import build_season as bs
    msg = bs.mask_text("cannot open /data/season_data/secret/x.parquet token=" + "K" * 40)
    assert "/data/season_data" not in msg and "K" * 40 not in msg and "<yol>" in msg and "<gizli>" in msg

    class Resp:
        status_code = 429

    class HTTPErr(Exception):
        response = Resp()

    def fetch_bref_advanced():
        raise HTTPErr("too many requests")

    def merge_bref_positions():
        fetch_bref_advanced()

    try:
        merge_bref_positions()
    except Exception as exc:                                 # noqa: BLE001
        assert bs.bref_stage_of(exc) == "advanced" and bs.mask_error(exc).startswith("[HTTP 429] HTTPErr")
    try:
        raise ValueError("x")
    except ValueError as exc:
        assert bs.bref_stage_of(exc) == "merge"


@needs_data
def test_build_with_bref_down_reports_everything_and_writes_raw_table(tmp_path, monkeypatch):
    monkeypatch.setenv("POSITION_FALLBACK_ENABLED", "0")                      # yedek kural kapalıyken ham durum
    import build_season
    import fetch_data, score_compat
    import fetch_bref_positions as fbp
    from nba_api.stats.endpoints import leaguestandingsv3
    work, out = tmp_path / "work", tmp_path / "vol"

    def fake_fetch(s, save=True):
        df = pd.read_parquet(SRC).drop(columns=["bref_pos", "bref_pos_raw"], errors="ignore")
        df.to_parquet(work / f"{s}__merged.parquet")
        return df

    class Resp:
        status_code = 403

    class Blocked(Exception):
        response = Resp()

    def fetch_bref_positions(*a, **k):                       # ad önemli: aşama traceback'teki işlev adından bulunur
        raise Blocked("blocked at /app/src/x.py")

    def merge_bref_positions(s):
        return fetch_bref_positions()

    class NoStandings:
        def __init__(self, **kw):
            raise RuntimeError("offline")

    monkeypatch.setattr(leaguestandingsv3, "LeagueStandingsV3", NoStandings)
    monkeypatch.setattr(fetch_data, "fetch_full_season", fake_fetch)
    monkeypatch.setattr(fbp, "merge_bref_positions", merge_bref_positions)
    monkeypatch.setattr(score_compat, "SEASON_INPUT_DIR", work)
    s = build_season.build("2026-27", work, out)
    assert s["bref_error"].startswith("[HTTP 403]") and "/app/src" not in s["bref_error"] and s["bref_stage"] == "positions" and s["bref_http_status"] == 403
    assert s["bref_matched"] is None and s["position_source"]["label"] == "nba_api" and s["position_source"]["bref"] == 0
    assert s["merged_written"] and (out / "2026-27__merged.parquet").exists() and not (out / "2026-27__merged_bref.parquet").exists()
    assert s["standings_error"] and "RuntimeError" in s["standings_error"] and sum(s["position_counts"].values()) == s["players"]
    rep = s["position_fallback_report"]
    assert rep["with_history"] > 400 and rep["position_changed"] > 0 and rep["history_seasons"] == ["2025-26"]      # repo data/ 2025-26 B-Ref geçmişi
    full = json.loads((out / "position_fallback" / "2026-27.json").read_text())
    assert len(full["top"]) == 40 and set(full["position_dist"]) == {"live", "fallback"}
    live = pd.read_parquet(out / "2026-27__player_scores.parquet")            # puan tablosu rapor adımından etkilenmedi: gerçek nba_api pozisyonu
    assert live["POSITION"].value_counts().to_dict() == full["position_dist"]["live"] | {k: v for k, v in live["POSITION"].value_counts().to_dict().items() if k not in full["position_dist"]["live"]}


def test_nba_season_health_roundtrip_masked(fresh_db, monkeypatch):
    from api import nba_season_sync as job, season_data as sd
    monkeypatch.setattr(sd, "SEASON_DIR", fresh_db / "vol")
    summary = {"ok": True, "players": 500, "bref_error": "[HTTP 403] X: /app/data/a/b.parquet " + "T" * 40, "bref_stage": "positions", "bref_matched": None,
               "standings_error": None, "position_source": {"bref": 0, "nba_api": 500, "label": "nba_api"}, "secret_path": "/vol/x/y"}
    def runner(cmd, **kw):
        return types.SimpleNamespace(returncode=0, stdout=json.dumps(summary) + "\n", stderr="")
    job.refresh(now=datetime(2026, 12, 2), runner=runner)
    h = job.health()
    assert h["ok"] is True and h["bref_stage"] == "positions" and h["position_source"]["label"] == "nba_api" and h["finished_at"]
    assert "/app/data" not in h["bref_error"] and "T" * 40 not in h["bref_error"] and "secret_path" not in h
    from fastapi.testclient import TestClient
    import api.main as m
    r = TestClient(m.app).get("/api/rankit/sync-health").json()
    assert r["providers"]["nba_season"]["build"]["bref_error"] == h["bref_error"]
    summary2 = {"ok": False, "error": "RuntimeError: x /app/y/z.py"}
    job.run_build("2026-27", runner=lambda cmd, **kw: types.SimpleNamespace(returncode=1, stdout=json.dumps(summary2) + "\n", stderr=""))
    assert job.health()["ok"] is False and "/app/y" not in job.health()["error"]


def test_raw_table_choice_prefers_fresher_and_reports_file(tmp_path):
    from src import archetype_v2_multi as e1m
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir(); b.mkdir()
    pd.DataFrame({"x": [1]}).to_parquet(a / "2026-27__merged_bref.parquet")
    os.utime(a / "2026-27__merged_bref.parquet", (1_000_000, 1_000_000))                # bayat merged_bref
    pd.DataFrame({"x": [1]}).to_parquet(a / "2026-27__merged.parquet")
    q, info = e1m.pick_raw("2026-27", [a, b])
    assert q.name == "2026-27__merged.parquet" and info["raw_kind"] == "merged" and "bayat" in info["note"]
    os.utime(a / "2026-27__merged_bref.parquet", None)
    q, info = e1m.pick_raw("2026-27", [a, b])
    assert q.name == "2026-27__merged_bref.parquet" and "note" not in info
    assert e1m.pick_raw("2020-21", [a, b]) == (None, {"raw_file": None})
    assert e1m.find_raw("2026-27", [a]).name == "2026-27__merged_bref.parquet"


@needs_data
def test_predict_current_uses_merged_when_bref_missing_and_says_so(fresh_db, monkeypatch):
    from api import gravity_history_sync as job, season_data as sd
    vol = fresh_db / "vol"
    vol.mkdir()
    monkeypatch.setattr(sd, "SEASON_DIR", vol)
    raw = pd.read_parquet(SRC).drop(columns=["bref_pos", "bref_pos_raw"], errors="ignore")
    raw.to_parquet(vol / "2026-27__merged.parquet")
    def fetcher(season, *a, **k):
        return pd.DataFrame()
    job.refresh(now=datetime(2026, 12, 2), fetch=lambda *a, **k: pd.DataFrame(), sleep=0)
    st = job.health()["steps"]["predict_current"]
    assert st["ok"] is True and st["raw_file"] == "2026-27__merged.parquet" and st["raw_kind"] == "merged"
    assert (vol / "gravity_history" / "_predict_current.json").exists()
    assert job.health()["steps"]["e1_multi"]["raw_files"].get("2026-27") == "2026-27__merged.parquet"


def test_last_known_takes_latest_season_by_player_id_only(tmp_path):
    from src import position_fallback as pf
    pd.DataFrame({"PLAYER_ID": [1, 2, 3], "bref_pos": ["PG", "C", None]}).to_parquet(tmp_path / "2024-25__merged_bref.parquet")
    pd.DataFrame({"PLAYER_ID": [1, 4], "bref_pos": ["SG", "PF"]}).to_parquet(tmp_path / "2025-26__merged_bref.parquet")
    pd.DataFrame({"PLAYER_ID": [9], "bref_pos": ["C"]}).to_parquet(tmp_path / "2026-27__merged_bref.parquet")            # hedef sezonun kendisi/sonrası dışarıda
    lk = pf.last_known([tmp_path], "2026-27").set_index("PLAYER_ID")
    assert lk.loc[1, "bref_pos"] == "SG" and lk.loc[1, "from_season"] == "2025-26" and lk.loc[2, "from_season"] == "2024-25"
    assert 3 not in lk.index and 9 not in lk.index and lk.loc[4, "bref_pos"] == "PF"


@needs_data
def test_whatif_measures_against_real_bref_and_leaves_live_untouched(tmp_path):
    import score_compat as sc
    from src import position_fallback as pf
    raw = pd.read_parquet(SRC)
    nb = raw.drop(columns=["bref_pos", "bref_pos_raw"])
    work = tmp_path / "w"; work.mkdir()
    nb.to_parquet(work / "2025-26__merged.parquet")
    old = sc.SEASON_INPUT_DIR
    sc.SEASON_INPUT_DIR = work
    try:
        live = sc.build_score_table("2025-26")
    finally:
        sc.SEASON_INPUT_DIR = old
    hist = tmp_path / "h"; hist.mkdir()
    keep = raw.iloc[:500]                                                      # 82 oyuncu 'geçmişsiz' (yeni)
    keep.to_parquet(hist / "2024-25__merged_bref.parquet")
    snap = live.copy()
    real = raw.dropna(subset=["bref_pos"]).set_index("PLAYER_ID")["bref_pos"]
    rep = pf.whatif("2025-26", work, live, nb, [hist], real_bref=real)
    pd.testing.assert_frame_equal(live, snap)                                  # canlı tablo değişmedi
    a = rep["accuracy_vs_real_bref"]
    assert rep["without_history"] > 50 and rep["with_history"] > 400
    assert a["fallback_equals_real_among_with_history"] == a["with_history_compared"] and a["fallback_equals_real"] > a["live_equals_real"]
    assert rep["position_changed"] > 0 and rep["position_dist"]["fallback"]["PG"] > rep["position_dist"]["live"]["PG"]
    assert not (work / "_posfb").exists()


# ── Yedek pozisyon bağlantısı (bayrak) + 403 sonrası 7 gün bekleme ─────────────────────────────

def _build_env(tmp_path, monkeypatch, calls, drop_history=False):
    import build_season
    import fetch_data, score_compat
    import fetch_bref_positions as fbp
    from nba_api.stats.endpoints import leaguestandingsv3
    work, out = tmp_path / "work", tmp_path / "vol"

    def fake_fetch(s, save=True):
        df = pd.read_parquet(SRC).drop(columns=["bref_pos", "bref_pos_raw"], errors="ignore")
        df.to_parquet(work / f"{s}__merged.parquet")
        return df

    class Resp:
        status_code = 403

    class Blocked(Exception):
        response = Resp()

    def fetch_bref_positions(*a, **k):
        calls.append(1)
        raise Blocked("blocked")

    class NoStandings:
        def __init__(self, **kw):
            raise RuntimeError("offline")

    monkeypatch.setattr(leaguestandingsv3, "LeagueStandingsV3", NoStandings)
    monkeypatch.setattr(fetch_data, "fetch_full_season", fake_fetch)
    monkeypatch.setattr(fbp, "merge_bref_positions", lambda s: fetch_bref_positions())
    monkeypatch.setattr(score_compat, "SEASON_INPUT_DIR", work)
    return build_season, work, out


@needs_data
def test_403_blocks_further_bref_requests_for_7_days_and_shows_in_summary(tmp_path, monkeypatch):
    monkeypatch.setenv("POSITION_FALLBACK_ENABLED", "0")
    calls = []
    bs, work, out = _build_env(tmp_path, monkeypatch, calls)
    s1 = bs.build("2026-27", work, out)
    assert calls == [1] and s1["bref_http_status"] == 403 and s1["bref_block"]["status"] == 403 and s1["bref_block"]["days"] == 7
    assert (out / "bref_block.json").exists() and s1["position_source"]["label"] == "nba_api" and "previous_bref" not in s1["position_source"]   # bayrak kapalı: eski davranış
    s2 = bs.build("2026-27", work, out)                                          # bekleme sürüyor: B-Ref'e İSTEK YOK
    assert calls == [1] and s2["bref_stage"] == "blocked_wait" and s2["bref_block"]["until"] == s1["bref_block"]["until"] and "not before" in s2["bref_error"]
    rec = json.loads((out / "bref_block.json").read_text())
    rec["until_ts"] = 1.0; (out / "bref_block.json").write_text(json.dumps(rec))     # süre doldu
    s3 = bs.build("2026-27", work, out)
    assert calls == [1, 1] and s3["bref_stage"] == "positions" and s3["bref_block"]["status"] == 403


def test_bref_block_helpers(tmp_path):
    import build_season as bs
    assert bs.bref_block_read(tmp_path) is None
    r = bs.bref_block_write(tmp_path, 403, now=1000.0)
    assert bs.bref_block_read(tmp_path, now=1000.0 + 6.9 * 86400)["status"] == 403 and bs.bref_block_read(tmp_path, now=1000.0 + 7.01 * 86400) is None
    assert set(bs.bref_block_public(r)) == {"status", "at", "until", "days"} and bs.bref_block_public(None) is None
    bs.bref_block_clear(tmp_path); assert bs.bref_block_read(tmp_path, now=1001.0) is None


@needs_data
def test_flag_on_uses_previous_bref_marks_players_and_keeps_new_ones_null(tmp_path, monkeypatch):
    monkeypatch.setenv("POSITION_FALLBACK_ENABLED", "1")
    hist = tmp_path / "vol"; hist.mkdir()
    raw = pd.read_parquet(SRC)
    raw.iloc[:500].to_parquet(hist / "2025-26__merged_bref.parquet")                 # geçmişte 500 oyuncu var, kalanı yeni
    calls = []
    bs, work, out = _build_env(tmp_path, monkeypatch, calls)
    s = bs.build("2026-27", work, out)
    ps = s["position_source"]
    assert "error" not in (s["position_fallback_report"] or {}) and ps["fallback_enabled"] and ps["previous_bref"] > 400 and ps["bref"] == 0 and ps["label"] == "mixed" and ps["previous_bref_from"] == ["2025-26"]
    assert ps["previous_bref"] + ps["nba_api"] == s["players"]                           # yeni gelenler nba_api çıkarımında kalır
    rep = s["position_fallback_report"]
    assert rep["applied"] is True and len(rep["top_changed"]) <= 40 and all(r["pos"][0] != r["pos"][1] or r["arch"][0] != r["arch"][1] for r in rep["top_changed"])
    mb = pd.read_parquet(out / "2026-27__merged_bref.parquet")
    assert set(mb["bref_pos_source"].dropna()) == {"previous_bref"} and (mb["bref_pos_source"] == "previous_bref").sum() == ps["previous_bref"]
    assert (mb.loc[mb["bref_pos_source"] == "previous_bref", "bref_pos_from"] == "2025-26").all() and mb.loc[mb["bref_pos_source"].isna(), "bref_pos"].isna().all()
    live = pd.read_parquet(out / "2026-27__player_scores.parquet")
    assert live["POSITION"].value_counts().get("PG", 0) > 40                              # nba_api'de PG ~11 idi: geçen sezonun B-Ref pozisyonu uygulandı
    # savunma puanı: previous_bref pozisyonu B-Ref sayılır, yeni gelen null kalır
    import defense_score as ds
    pb = ds.position_is_bref(live, "2026-27", [out])
    assert int(pb.sum()) == ps["previous_bref"]


def test_apply_previous_never_overwrites_real_bref(tmp_path):
    from src import position_fallback as pf
    pd.DataFrame({"PLAYER_ID": [1, 2, 3], "bref_pos": ["PG", "C", "SF"]}).to_parquet(tmp_path / "2025-26__merged_bref.parquet")
    df = pd.DataFrame({"PLAYER_ID": [1, 2, 4], "bref_pos": ["SG", None, None], "POSITION": ["G", "F", "C"]})
    d, info = pf.apply_previous(df, "2026-27", [tmp_path])
    assert d["bref_pos"].fillna("-").tolist() == ["SG", "C", "-"] and d["bref_pos_source"].fillna("-").tolist() == ["bref", "previous_bref", "-"]
    assert info == {"bref": 1, "previous_bref": 1, "no_position": 1, "from_seasons": ["2025-26"]}


def test_health_exposes_bref_block_and_top_changed(fresh_db, monkeypatch):
    from api import nba_season_sync as job, season_data as sd
    monkeypatch.setattr(sd, "SEASON_DIR", fresh_db / "vol")
    summary = {"ok": True, "players": 500, "bref_block": {"status": 403, "at": "2026-12-23T00:00:00Z", "until": "2026-12-30T00:00:00Z", "days": 7},
               "position_source": {"bref": 0, "previous_bref": 400, "nba_api": 100, "label": "mixed"},
               "position_fallback_report": {"top_changed": [{"name": "X", "pos": ["SF", "PG"], "arch": ["A", "B"], "overall": [1.0, 2.0]}]}}
    job.refresh(now=datetime(2026, 12, 2), runner=lambda cmd, **kw: types.SimpleNamespace(returncode=0, stdout=json.dumps(summary) + "\n", stderr=""))
    h = job.health()
    assert h["bref_block"]["until"] == "2026-12-30T00:00:00Z" and h["position_source"]["previous_bref"] == 400 and h["position_fallback_report"]["top_changed"][0]["name"] == "X"


def test_fallback_is_on_by_default_and_forces_one_rebuild_after_release(fresh_db, monkeypatch):
    from api import nba_season_sync as job, season_data as sd
    from src import position_fallback as pf
    monkeypatch.delenv("POSITION_FALLBACK_ENABLED", raising=False)
    assert pf.enabled()
    monkeypatch.setattr(sd, "SEASON_DIR", fresh_db / "vol")
    assert not job.fallback_not_applied()                                  # hiç tur yok: normal akış
    job._save_last("2026-27", True, {"position_source": {"nba_api": 501}})
    assert job.fallback_not_applied()
    monkeypatch.setenv("POSITION_FALLBACK_ENABLED", "0")
    assert not pf.enabled() and not job.fallback_not_applied()
    monkeypatch.delenv("POSITION_FALLBACK_ENABLED")
    job._save_last("2026-27", True, {"position_source": {"nba_api": 73, "previous_bref": 428, "fallback_enabled": True}})
    assert not job.fallback_not_applied()
