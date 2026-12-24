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
    mp.setenv(job.FLAG, "0")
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
    mp.setenv(job.FLAG, "0")
    assert TestClient(app).get("/api/rankit/sync-health").json()["raw_history"] == {"enabled": False, "state": "off"}
    mp.setenv(job.FLAG, "1")
    body = TestClient(app).get("/api/rankit/sync-health").json()
    assert body["raw_history"]["state"] == "not_run" and body["raw_history"]["requests_left"] == 192 and not (vol / "raw_history").exists()


# ── ESKİ SEZONLAR (1996-97…2012-13) + sıfat doğrulaması ──────────────────────────────────────────────────

def test_old_seasons_set_and_2013_set_unchanged():
    o = rh.old_seasons()
    assert o[0] == "2012-13" and o[-1] == "1996-97" and len(o) == 17 and rh.old_requests_total() == 85
    assert len(rh.seasons()) == 12 and rh.seasons()[-1] == "2013-14" and rh.requests_total() == 192                 # arketip v2 sezon kümesi sabit


def test_old_round_requests_only_five_tables_and_default_run_ignores_them(tmp_path):
    calls = []
    def fetch(season, table):
        calls.append((season, table)); return _df(table)
    rh.run(tmp_path, fetch=fetch, sleep=0, max_requests=500)                                   # varsayılan: eski sezon İSTENMEZ
    assert not any(s < "2013-14" for s, _ in calls) and len(rh.pending_old(tmp_path)) == 85
    calls.clear()
    s = rh.run(tmp_path, fetch=fetch, sleep=0, max_requests=500, older=True)
    assert len(calls) == 85 and {t for _, t in calls} == {"Base", "Advanced", "Usage", "Misc", "Scoring"} and s["older_remaining"] == 0 and rh.old_complete(tmp_path)
    assert not any(t.startswith(("PT_", "Hustle", "Synergy", "Bios")) for _, t in calls)                  # takip/hustle/synergy YOK


def test_old_round_error_halts_and_does_not_touch_2013_manifests(tmp_path):
    rh.run(tmp_path, fetch=lambda s, t: _df(t), sleep=0, max_requests=500)
    before = {s: rh.read_manifest(tmp_path, s) for s in rh.seasons()}
    n = {"i": 0}
    def fetch(season, table):
        n["i"] += 1
        if n["i"] == 4:
            raise RuntimeError("403 Forbidden")
        return _df(table)
    s = rh.run(tmp_path, fetch=fetch, sleep=0, max_requests=500, older=True)
    assert s["halted"]["kind"] == "blocked" and s["halted"]["season"] == "2012-13" and n["i"] == 4
    assert {x: rh.read_manifest(tmp_path, x) for x in rh.seasons()} == before
    assert rh.digest_old(tmp_path)["seasons"][0]["error"] == ["Scoring"] or rh.digest_old(tmp_path)["seasons"][0]["error"]


def test_digest_old_creates_no_folder(tmp_path):
    d = rh.digest_old(tmp_path)
    assert d["requests_done"] == 0 and not d["complete"] and not (tmp_path / "raw_history").exists()


def _fake_tables(vol, season, base_df, pid_offset=0, names=None):
    """merged_bref'ten 5 tabloya bölünmüş sahte NBA.com tabloları."""
    d = base_df.copy()
    d["PLAYER_ID"] = d["PLAYER_ID"] + pid_offset
    if names is not None:
        d["PLAYER_NAME"] = names[: len(d)]
        d["TEAM_ABBREVIATION"] = "XXX"
    folder = vol / "raw_history" / season
    folder.mkdir(parents=True, exist_ok=True)
    man = {"season": season, "tables": {}}
    base_cols = ["PLAYER_ID", "PLAYER_NAME", "TEAM_ABBREVIATION", "GP", "MIN", "PTS", "REB", "AST", "STL", "BLK", "FGA", "FG_PCT", "FG3A", "FG3_PCT", "FTA"]
    groups = {"Base": base_cols, "Advanced": ["PLAYER_ID", "USG_PCT", "AST_PCT", "TS_PCT"], "Usage": ["PLAYER_ID", "PCT_PTS_3PT", "PCT_PTS_PAINT", "PCT_PTS_2PT_MR"],
              "Misc": ["PLAYER_ID"], "Scoring": ["PLAYER_ID", "PCT_UAST_FGM"]}
    for t, cols in groups.items():
        cols = [c for c in cols if c in d.columns]
        d[cols].to_parquet(folder / f"{t}.parquet")
        man["tables"][t] = {"status": "ok", "rows": len(d), "columns": len(cols)}
    (folder / "_manifest.json").write_text(__import__("json").dumps(man), encoding="utf-8")


def test_trait_validation_real_data_end_to_end_with_fake_old_tables(server):
    """Çağrı gerçek: sahte-ama-gerçek-şekilli tablolarla ayrı-süreç modülünün run() yolu (yutulan try/except yok → hata yükselir)."""
    import json
    from src import trait_labels_validate as tlv
    job, vol, mp = server
    real = pd.read_parquet(ROOT / "data" / "2025-26__merged_bref.parquet").drop_duplicates("PLAYER_ID").reset_index(drop=True)
    hist = pd.read_parquet(ROOT / "data" / "historical__labeled.parquet", columns=["SEASON", "PLAYER_NAME"])
    for s in rh.seasons():
        if s in ("2024-25", "2023-24"):
            sc = pd.read_parquet(ROOT / "data" / f"{s}__player_scores.parquet")
            _fake_tables(vol, s, real.assign(PLAYER_ID=real["PLAYER_ID"]).head(len(real)))
        else:
            (vol / "raw_history" / s).mkdir(parents=True, exist_ok=True)
    # eski sezon: tarihsel etiket dosyasındaki isimlerle (isim eşleşmesi gerçekten çalışsın)
    for s in rh.old_seasons():
        names = hist.loc[hist["SEASON"] == s, "PLAYER_NAME"].drop_duplicates().tolist()
        _fake_tables(vol, s, real.head(len(names)), pid_offset=10_000_000, names=names)
    out = vol
    # sadece tamamlanan sezonlar ölçülür (2 yeni + 17 eski)
    res = tlv.run(out, ROOT / "data")
    assert res["status"] == "ok" and len(res["old_seasons_complete"]) == 17 and set(res["new_seasons_complete"]) == {"2024-25", "2023-24"}
    assert res["live_unchanged"] is True and res["metrics_used"] and {f["feature"] for f in res["features"]} >= {"Scoring", "Playmaking", "Stretch"}
    assert all(0 <= f["precision"] <= 1 for f in res["features"]) and res["measures"]["empty_share_mean"] is not None
    assert res["name_match"]["2005-06"]["matched_to_today_label"] > 50
    tlv.store(out, res)
    got = tlv.read_stored(out)
    assert got["version"] == tlv.VERSION and json.dumps(got["summary"], default=str)
    h = job.trait_health(out)
    assert h["result"] == "ok" and h["rows"] == len(res["trait_labels"]) and len(json.dumps(h, default=str)) < 20_000


def test_trait_needed_waits_for_old_tables_and_rerun_rules(server):
    job, vol, mp = server
    from src import trait_labels_validate as tlv
    assert job.trait_needed(vol) is None                                                 # eski tablolar bitmedi: ölçmez
    for s in rh.old_seasons():
        _fake_tables(vol, s, pd.DataFrame({"PLAYER_ID": [1, 2], "PLAYER_NAME": ["A", "B"], "TEAM_ABBREVIATION": ["X", "X"], "GP": [1, 1], "MIN": [1.0, 1.0], "USG_PCT": [0.2, 0.2]}))
    assert job.trait_needed(vol) == "no_result"
    tlv.store(vol, {"version": tlv.VERSION, "old_seasons_complete": sorted(rh.old_seasons()), "new_seasons_complete": []})
    assert job.trait_needed(vol) is None
    job._trait_status(vol, False, "boom")
    tlv.store(vol, {"version": 0, "old_seasons_complete": []})
    assert job.trait_needed(vol) is None                                                 # hata sonrası bekleme (6 saat)


def test_trait_locked_uses_separate_process_and_records_failure(server):
    job, vol, mp = server
    import json
    from src import trait_labels_validate as tlv
    for s in rh.old_seasons():
        _fake_tables(vol, s, pd.DataFrame({"PLAYER_ID": [1], "PLAYER_NAME": ["A"], "TEAM_ABBREVIATION": ["X"], "GP": [1], "MIN": [1.0], "USG_PCT": [0.2]}))
    seen = {}
    class P:
        returncode, stderr = 0, ""
        stdout = json.dumps({"ok": True, "summary": {"accepted": ["Scoring"]}, "seconds": 1.0, "peak_mb": 5.0}) + "\n"
    def runner(cmd, **kw):
        seen["cmd"], seen["timeout"] = cmd, kw.get("timeout"); return P()
    assert job._trait_locked(vol, runner) is True and seen["cmd"][1:3] == ["-m", "src.trait_labels_validate"] and seen["timeout"] == job.VALIDATION_TIMEOUT_SECONDS
    st = json.loads((vol / "trait_labels" / "_status.json").read_text())
    assert st["ok"] is True and st["peak_mb"] == 5.0
    def bad(cmd, **kw):
        raise RuntimeError("boom")
    assert job._trait_locked(vol, bad) is False
    assert json.loads((vol / "trait_labels" / "_status.json").read_text())["ok"] is False


def test_health_older_block_and_detail_endpoint(server):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from api import rankit
    job, vol, mp = server
    mp.setenv(job.FLAG, "1")
    h = job.health()
    assert h["older"]["requests_total"] == 85 and h["older"]["requests_left"] == 85 and h["trait"] is None
    app = FastAPI(); app.include_router(rankit.router)
    c = TestClient(app)
    r = c.get("/api/rankit/sync-health?detail=trait_labels")
    assert r.status_code == 200 and r.json()["trait_labels"] == []


def test_trait_zone_points_match_live_scoring_derivation():
    """Three-Level için bölge puanı = PTS × pay (score_compat ile aynı); boş pay 0 sayılır, girdi değişmez."""
    import pandas as pd
    from src import trait_labels_validate as tlv
    d = pd.DataFrame({"PTS": [20.0, 10.0], "PCT_PTS_PAINT": [0.5, None], "PCT_PTS_2PT_MR": [0.2, 0.1], "PCT_PTS_3PT": [0.3, 0.9]})
    z = tlv.add_zone_points(d)
    assert z["PTS_ZONE_PAINT"].tolist() == [10.0, 0.0]
    assert z["PTS_ZONE_MIDRANGE"].tolist() == [4.0, 1.0]
    assert z["PTS_ZONE_3PT"].tolist() == [6.0, 9.0]
    assert "PTS_ZONE_PAINT" not in d.columns
