# -*- coding: utf-8 -*-
"""Mismatch teşhis/onarım araçları (2026-12-12): ayrıntı kaydı, yeniden doğrulama, maç bazlı yüzde,
yeniden kuyruğa alma, disk sıkıştırma. Ağ yok, sahte istemci."""
import json
import sys
import time
from pathlib import Path

import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pbp_fakes as F  # noqa: E402
from src.pbp import backfill as bf, revalidate as rv, store as st, validate as va  # noqa: E402

NEWEST = "1997-98"


def cfg(**kw):
    base = dict(frm=NEWEST, to="1996-97", min_delay=0, jitter=0, chunk_games=2)
    base.update(kw)
    return bf.Config(**base)


def go(tmp_path, client, **kw):
    store = st.Store(tmp_path / "pbp")
    out = bf.run(store, client, cfg(**kw), sleep=lambda s: None, log=lambda *_: None)
    return store, out


def all_ids():
    c = F.FakeClient()
    return [g for s in ("1997-98", "1996-97") for t in ("Regular Season", "Playoffs") for g in c.ids(s, t)]


# ── Teşhis ayrıntısı ────────────────────────────────────────────────────────

def test_mismatch_stores_rule_player_values_and_raw_schema(tmp_path):
    bad = F.FakeClient().ids(NEWEST, "Regular Season")[1]
    store, _ = go(tmp_path, F.FakeClient(bad_pbp={bad}))
    s = store.mismatch_samples(limit=5, tbl="pbp")
    assert len(s) == 1 and s[0]["game_id"] == bad
    d = s[0]["detail"]
    reb = d["rules"]["REB"]
    assert reb["bad"] == 1 and reb["checked"] == 10
    ex = reb["examples"][0]
    assert ex["player_id"] == F.HOME_PLAYERS[0] and ex["box"] == 4 and ex["events"] == 0
    assert d["rules"]["PTS"]["bad"] == 0                                  # diğer kurallar temiz görünür
    summ = d["event_summary"]
    assert "pointsTotal" in summ["columns"] and summ["actionType"]["Rebound"] > 0
    assert summ["raw_columns"]                                            # endpoint'in döndürdüğü ham sütunlar
    assert d["head"][0]["actionType"] and "personId" in d["head"][0]
    assert "Rebound" in d["sample_rows"]


def test_detail_is_budgeted_and_always_valid_json(tmp_path, monkeypatch):
    monkeypatch.setattr(st, "MAX_DETAILS", 2)
    store, _ = go(tmp_path, F.FakeClient(bad_pbp=set(all_ids())))
    assert store.verification_counts()["pbp"]["mismatch"] == 8
    assert store.detail_count() == 2                                      # 8 mismatch ama yalnız 2 ayrıntı
    for s in store.mismatch_samples(limit=10):
        assert "rules" in s["detail"]


def test_oversized_detail_is_trimmed_not_cut_mid_json():
    c = va.Check(ok=False, checked=True, problems=["PTS:1"],
                 detail={"rules": {"PTS": {"bad": 1}}, "event_summary": {"x": "a" * 9000},
                         "head": [{"d": "b" * 9000}], "sample_rows": {"Rebound": {"d": "c" * 9000}}})
    s = c.detail_json()
    assert len(s) <= va.DETAIL_MAX_CHARS
    assert json.loads(s)["rules"]["PTS"]["bad"] == 1                      # en değerli parça (kural) kalır
    assert va.Check().detail_json() == ""                                 # temiz maçta ayrıntı yok


def test_rotation_mismatch_detail(tmp_path):
    bad = F.FakeClient().ids(NEWEST, "Regular Season")[0]
    store, _ = go(tmp_path, F.FakeClient(bad_rotation={bad}))
    d = store.mismatch_samples(tbl="rotation")[0]["detail"]
    assert d["table"] == "rotation" and d["min_examples"][0]["box"] == 48.0


# ── Yüzde: maç bazlı ───────────────────────────────────────────────────────

def test_mismatch_pct_is_per_game_and_excludes_empty_and_unverified(tmp_path, monkeypatch):
    from api import pbp_sync as job
    monkeypatch.setenv("PBP_BACKFILL", "1")
    import api.db as db
    from api import season_data as sd
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    db.init_db()
    monkeypatch.setattr(sd, "SEASON_DIR", tmp_path / "vol")
    ids = all_ids()
    job.run_once(client=F.FakeClient(bad_pbp=set(ids), empty_pbp={ids[0]}),
                 cfg=cfg())
    h = job.health()
    # 8 maç: 1 pbp boş (doğrulanmadı), 7 pbp mismatch; rotation 8/8 tutuyor
    assert h["verification"]["pbp"]["mismatch"] == 7 and h["verification"]["pbp"]["empty"] == 1
    assert h["mismatch_pct_by_table"] == {"pbp": 100.0, "rotation": 0.0}
    assert h["mismatch_games"] == 7 and h["verified_games"] == 8          # rotation ilk maçı doğruladı
    assert h["mismatch_pct"] == round(100 * 7 / 8, 2)
    assert h["mismatch"] == 7                                             # birim sayısı (geri uyumluluk)
    assert 2 <= len(h["mismatch_samples"]) <= 6                                # sync-health'te örnekler
    assert h["mismatch_rules"] == {"pbp": {"REB": 7}}                     # hangi kural, kaç maçta


# ── Yeniden doğrulama (ağ yok) ──────────────────────────────────────────────

def _fix_box_reb(store, game_ids):
    box = store.read_table(NEWEST, "gamelog_player")
    m = box["GAME_ID"].isin(game_ids) & (box["PLAYER_ID"] == F.HOME_PLAYERS[0])
    box.loc[m, "REB"] = 0
    store.write_table(NEWEST, "gamelog_player", box)


def test_revalidate_flips_mismatch_to_done_without_refetching(tmp_path):
    bads = set(F.FakeClient().ids(NEWEST, "Regular Season")[:2])
    client = F.FakeClient(bad_pbp=bads)
    store, _ = go(tmp_path, client)
    assert store.verification_counts()["pbp"]["mismatch"] == 2
    calls_before = len(client.calls)

    out = rv.revalidate(store, log=lambda *_: None)                       # kural/kutu hâlâ uyumsuz
    assert out["checked"] == 2 and out["to_done"] == 0 and out["unchanged"] == 2

    _fix_box_reb(store, bads)                                             # "kural düzeldi" benzetimi
    out = rv.revalidate(store, log=lambda *_: None)
    assert out["to_done"] == 2 and out["by_table"]["pbp"]["to_done"] == 2
    assert store.verification_counts()["pbp"]["mismatch"] == 0
    assert store.detail_count() == 0                                      # artık mismatch değil → ayrıntı silinir
    assert len(client.calls) == calls_before                              # tek bir ağ isteği yok


def test_revalidate_all_catches_done_games_that_now_fail_and_limit_works(tmp_path):
    store, _ = go(tmp_path, F.FakeClient())
    assert store.verification_counts()["pbp"]["mismatch"] == 0
    assert rv.revalidate(store, include_done=True, log=lambda *_: None)["to_mismatch"] == 0
    box = store.read_table(NEWEST, "gamelog_player")
    box.loc[box["PLAYER_ID"] == F.AWAY_PLAYERS[0], "PTS"] += 1            # kutu skoru değişti
    store.write_table(NEWEST, "gamelog_player", box)
    out = rv.revalidate(store, season=NEWEST, tables=("pbp",), include_done=True, limit=2, log=lambda *_: None)
    assert out["checked"] == 2 and out["to_mismatch"] == 2
    assert store.verification_counts()["pbp"]["mismatch"] == 2


def test_revalidate_reads_the_compacted_parquet_like_a_fresh_fetch(tmp_path):
    """Diske kısaltılmış tiplerle yazılan veri, taze çekimle AYNI sonucu vermeli."""
    store, _ = go(tmp_path, F.FakeClient())
    out = rv.revalidate(store, include_done=True, log=lambda *_: None)
    assert out["checked"] == 16 and out["to_mismatch"] == 0 and out["missing_data"] == 0


def test_revalidate_counts_missing_data(tmp_path):
    store, _ = go(tmp_path, F.FakeClient(bad_pbp=set(all_ids())))
    store.final_path(NEWEST, "pbp").unlink()
    out = rv.revalidate(store, season=NEWEST, tables=("pbp",), log=lambda *_: None)
    assert out["missing_data"] == 4 and out["checked"] == 0


# ── Yeniden kuyruğa alma ────────────────────────────────────────────────────

def test_requeue_refetches_only_those_games(tmp_path):
    bad = F.FakeClient().ids(NEWEST, "Regular Season")[1]
    store, _ = go(tmp_path, F.FakeClient(bad_pbp={bad}))
    fetched = store.fetched_games()
    assert store.requeue("pbp", "mismatch") == 1
    assert store.status_map(NEWEST, "pbp")[bad]["status"] == "error"
    client2 = F.FakeClient()                                              # artık hatasız veri
    store, out = go(tmp_path, client2)
    assert client2.count("pbp") == 1 and client2.count("rotation") == 0
    assert store.status_map(NEWEST, "pbp")[bad]["status"] == "done"
    assert store.fetched_games() == fetched


def test_requeue_jumps_the_queue_and_does_not_count_against_the_limit(tmp_path, monkeypatch):
    """İlk denemede olduğu gibi limit dolu (50/50) iken requeue edilen maç yine de çekilebilmeli."""
    from api import pbp_sync as job
    import api.db as db
    from api import season_data as sd
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    db.init_db()
    monkeypatch.setattr(sd, "SEASON_DIR", tmp_path / "vol")
    monkeypatch.setenv("PBP_BACKFILL", "1")
    monkeypatch.setenv("PBP_BACKFILL_LIMIT", "3")
    ids = F.FakeClient().ids(NEWEST, "Regular Season")
    job.run_once(client=F.FakeClient(bad_pbp={ids[0]}), cfg=cfg())
    assert job.health()["state"] == "limit_reached" and job.health()["fetched_games"] == 3
    assert job.run_once(client=F.FakeClient(), cfg=cfg())["state"] == "limit_reached"   # dolu: hiçbir şey çekmez
    store = job._store()
    assert store.requeue("pbp", "mismatch") == 1
    assert job.health()["fetched_games"] == 2                               # requeue edilen sayılmaz
    c = F.FakeClient()
    job.run_once(client=c, cfg=cfg())
    assert c.count("pbp") == 1 and c.calls[-1] == ("pbp", ids[0])           # YENİ maç değil, requeue edilen çekildi
    assert c.count("rotation") == 0                                         # rotasyonu zaten tamam
    assert store.status_map(NEWEST, "pbp")[ids[0]]["status"] == "done"
    assert job.health()["fetched_games"] == 3                               # limit korunur


# ── Disk: kısaltılmış tipler, bilgi kaybı yok ──────────────────────────────

def test_compact_drops_only_derivable_columns_and_keeps_totals():
    raw = F.make_pbp(F.game_id(1))
    raw["teamTricode"] = "GSW"
    raw["playerNameI"] = "S. Curry"
    out = st._compact(raw, "pbp")
    assert not set(st.PBP_DERIVED_COLUMNS) & set(out.columns)
    assert {"description", "actionType", "personId", "pointsTotal", "isFieldGoal"} <= set(out.columns)
    assert str(out["period"].dtype) == "int8" and str(out["personId"].dtype) == "int32"
    assert str(out["actionType"].dtype) == "category" and str(out["pointsTotal"].dtype) == "Int16"
    pd.testing.assert_frame_equal(va.event_totals(out), va.event_totals(raw),      # PTS/FGA/REB birebir aynı
                                  check_index_type=False, check_dtype=False)
    assert va.reconcile_pbp(out, F.make_gamelog("1997-98", "Regular Season", "player", [F.game_id(1)])).ok


def test_compact_never_truncates_fractions_or_overflow_and_is_idempotent():
    raw = F.make_pbp(F.game_id(1))
    raw["pointsTotal"] = raw["pointsTotal"] + 0.5                          # kesirli → dokunma
    raw["actionNumber"] = raw["actionNumber"] + 100_000                    # int16'ya sığmaz → dokunma
    out = st._compact(raw, "pbp")
    assert out["pointsTotal"].iloc[0] == raw["pointsTotal"].iloc[0]
    assert out["actionNumber"].iloc[0] == raw["actionNumber"].iloc[0]
    once = st._compact(F.make_pbp(F.game_id(1)), "pbp")
    pd.testing.assert_frame_equal(st._compact(once, "pbp"), once)


def test_old_format_part_merges_with_new_one(tmp_path):
    """Volume'da önceden yazılmış (adlı, float) parça + yeni kısaltılmış parça tek dosyada birleşir."""
    store = st.Store(tmp_path / "pbp")
    old = F.make_pbp(F.game_id(1))                                         # playerName içerir
    new = F.make_pbp(F.game_id(2))
    p = store.root / "_parts" / "1997-98__pbp__1.parquet"
    p.parent.mkdir(parents=True)
    old.to_parquet(p, index=False)
    store.write_part("1997-98", "pbp", new)
    assert store.consolidate("1997-98", "pbp")
    df = store.read_table("1997-98", "pbp")
    assert set(df["gameId"].astype(str)) == {F.game_id(1), F.game_id(2)}
    assert "playerName" not in df.columns


def test_size_report_and_projection(tmp_path, monkeypatch):
    store, _ = go(tmp_path, F.FakeClient())
    r = store.size_report()
    assert r["games_by_table"] == {"pbp": 8, "rotation": 8}
    assert r["bytes_by_table"]["pbp"] > 0 and r["bytes_per_game_total"] > 0
    from api import pbp_sync as job
    disk = {"bytes_per_game_total": 10_000, "bytes_by_table": {"gamelog_player": 1000, "gamelog_team": 500},
            "pbp_bytes": 200_000, "season_data_bytes": 1_000_000, "volume_free_bytes": 5_000_000}
    prog = {"seasons": {"2025-26": {"games": 1000}, "2024-25": {"games": 1000}}}
    p = job._projection(disk, prog)
    assert p["projected_games_bytes"] == 20_000_000 and p["additional_bytes_needed"] > 5_000_000
    assert p["fits_in_free_space"] is False and p["suggested_volume_bytes"] > p["projected_pbp_dir_bytes"]
    assert job._projection({}, {})["estimate"] is None


def test_schema_migration_adds_detail_column_to_an_old_database(tmp_path):
    import sqlite3
    root = tmp_path / "pbp"
    root.mkdir()
    conn = sqlite3.connect(root / "_backfill.sqlite")
    conn.executescript("""CREATE TABLE pbp_backfill (game_id TEXT NOT NULL, tbl TEXT NOT NULL, season TEXT NOT NULL,
        status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, error TEXT NOT NULL DEFAULT '',
        note TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL, PRIMARY KEY (game_id, tbl));
        INSERT INTO pbp_backfill VALUES('0021','pbp','2026-27','mismatch',0,'','PTS:3','2026-12-12T20:40:00Z');""")
    conn.commit()
    conn.close()
    store = st.Store(root)                                                 # eski dosyayı açar, sütunu ekler
    assert store.status_map("2026-27", "pbp")["0021"]["status"] == "mismatch"
    store.mark_many("2026-27", "pbp", [{"game_id": "0021", "status": "mismatch", "detail": '{"a": 1}'}])
    assert store.mismatch_samples()[0]["detail"] == {"a": 1}


# ── API uçları ──────────────────────────────────────────────────────────────

@pytest.fixture()
def api(tmp_path, monkeypatch):
    import api.db as db
    from api import pbp_sync as job, season_data as sd
    from api.auth import require_admin
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    db.init_db()
    monkeypatch.setattr(sd, "SEASON_DIR", tmp_path / "vol")
    monkeypatch.setenv("PBP_BACKFILL", "1")
    monkeypatch.delenv("PBP_BACKFILL_LIMIT", raising=False)
    bad = F.FakeClient().ids(NEWEST, "Regular Season")[1]
    job.run_once(client=F.FakeClient(bad_pbp={bad}), cfg=cfg())
    app = FastAPI()
    app.include_router(job.router)
    app.dependency_overrides[require_admin] = lambda: {"sub": "1"}
    return TestClient(app), job, bad


def test_admin_mismatches_and_game_endpoints(api):
    c, job, bad = api
    r = c.get("/api/admin/pbp/mismatches?limit=3&table=pbp").json()
    assert r["game"]["mismatch_games"] == 1 and r["samples"][0]["game_id"] == bad
    g = c.get(f"/api/admin/pbp/game/{bad}?table=pbp&limit=5").json()
    assert g["ok"] and g["rows_total"] > 5 and len(g["rows"]) == 5 and "pointsTotal" in g["columns"]
    assert len(g["box"]) == 10 and "REB" in g["box"][0]
    assert c.get("/api/admin/pbp/game/nope").json()["ok"] is False
    assert c.get("/api/admin/pbp/mismatches?table=bad").status_code == 422


def test_admin_revalidate_and_requeue(api):
    c, job, bad = api
    store = job._store()
    _fix_box_reb(store, {bad})
    assert c.post("/api/admin/pbp/revalidate").json()["started"] is True
    for _ in range(100):
        last = job.health()["revalidate"]
        if last and last["state"] in ("done", "error"):
            break
        time.sleep(0.05)
    assert last["state"] == "done" and last["to_done"] == 1, last
    assert job.health()["mismatch_pct"] == 0.0
    assert c.post("/api/admin/pbp/revalidate?tables=hustle").json()["ok"] is False
    # yeniden kuyruk: mismatch yok → 0
    assert c.post("/api/admin/pbp/requeue-mismatch").json()["requeued"] == 0


def test_revalidate_is_refused_while_a_round_is_running(api):
    c, job, _ = api
    assert job._lock.acquire(blocking=False)
    try:
        r = c.post("/api/admin/pbp/revalidate").json()
        assert r["ok"] is False and "running" in r["reason"]
    finally:
        job._lock.release()


def test_new_admin_endpoints_need_admin(tmp_path, monkeypatch):
    from api import pbp_sync as job
    app = FastAPI()
    app.include_router(job.router)
    c = TestClient(app)
    for method, path in (("get", "/api/admin/pbp/mismatches"), ("get", "/api/admin/pbp/game/1"),
                         ("post", "/api/admin/pbp/revalidate"), ("post", "/api/admin/pbp/requeue-mismatch")):
        assert getattr(c, method)(path).status_code in (401, 403), path


# ── Açılış görevleri (admin oturumu gerektirmez) ─────────────────────────────

@pytest.fixture()
def boot(tmp_path, monkeypatch):
    import api.db as db
    from api import season_data as sd
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    db.init_db()
    monkeypatch.setattr(sd, "SEASON_DIR", tmp_path / "vol")
    monkeypatch.setenv("PBP_BACKFILL", "1")
    monkeypatch.delenv("PBP_BACKFILL_LIMIT", raising=False)
    monkeypatch.delenv("PBP_REQUEUE_MISMATCH", raising=False)
    from api import pbp_sync as job
    return job


def _wipe_details(store):
    with store._conn() as c:
        c.execute("UPDATE pbp_backfill SET detail=''")
    store.auto_path.unlink(missing_ok=True)


def test_auto_revalidate_fills_missing_details_once(boot, monkeypatch):
    job = boot
    ids = F.FakeClient().ids(NEWEST, "Regular Season")
    job.run_once(client=F.FakeClient(bad_pbp={ids[0]}), cfg=cfg(limit=3))
    store = job._store()
    _wipe_details(store)                                    # eski sürümle çekilmiş (ayrıntısız) mismatch benzetimi
    assert store.mismatches_without_detail() == 1
    calls = []
    real = rv.revalidate
    monkeypatch.setattr(rv, "revalidate", lambda *a, **k: calls.append(1) or real(*a, **k))
    job.run_once(client=F.FakeClient(), cfg=cfg(limit=3))
    assert len(calls) == 1 and store.mismatches_without_detail() == 0
    h = job.health()
    assert h["auto_revalidate"]["checked"] == 1 and h["auto_revalidate"]["rules_version"] == va.RULES_VERSION
    assert h["mismatch_samples"][0]["game_id"] == ids[0]
    _wipe_details(store)
    store.write_auto({"auto_revalidate": {"rules_version": va.RULES_VERSION}})    # işaret var → tekrar etmez
    job.run_once(client=F.FakeClient(), cfg=cfg(limit=3))
    assert len(calls) == 1
    store.write_auto({"auto_revalidate": {"rules_version": "old"}})               # kural sürümü değişti → tekrar
    job.run_once(client=F.FakeClient(), cfg=cfg(limit=3))
    assert len(calls) == 2


def test_requeue_env_runs_once_per_value_and_ignores_the_limit(boot, monkeypatch):
    job = boot
    monkeypatch.setenv("PBP_BACKFILL_LIMIT", "3")
    ids = F.FakeClient().ids(NEWEST, "Regular Season")
    job.run_once(client=F.FakeClient(bad_pbp={ids[0], ids[1]}), cfg=cfg())
    store = job._store()
    assert job.health()["state"] == "limit_reached" and job.health()["requeue"]["n"] == 0
    monkeypatch.setenv("PBP_REQUEUE_MISMATCH", "1")
    c = F.FakeClient()
    job.run_once(client=c, cfg=cfg())
    assert c.count("pbp") == 1 and c.count("rotation") == 0                 # yalnız 1 maç yeniden çekildi
    r = job.health()["requeue"]
    assert r["n"] == 1 and r["env_n"] == 1 and r["done_at"]
    assert store.verification_counts()["pbp"]["mismatch"] == 1              # diğer mismatch'e dokunulmadı
    c2 = F.FakeClient()
    job.run_once(client=c2, cfg=cfg())                                      # restart benzetimi: tekrar etmez
    assert c2.calls == []
    monkeypatch.setenv("PBP_REQUEUE_MISMATCH", "2")                         # değer değişti → yeniden
    c3 = F.FakeClient()
    job.run_once(client=c3, cfg=cfg())
    assert c3.count("pbp") == 1                                             # kalan 1 mismatch
    assert job.health()["requeue"]["env_n"] == 2


def test_requeue_env_default_is_off_and_garbage_is_ignored(boot, monkeypatch):
    job = boot
    assert job.requeue_n() == 0
    monkeypatch.setenv("PBP_REQUEUE_MISMATCH", "abc")
    assert job.requeue_n() == 0
    monkeypatch.setenv("PBP_REQUEUE_MISMATCH", "-4")
    assert job.requeue_n() == 0


def test_startup_task_failure_never_blocks_the_round(boot, monkeypatch):
    job = boot
    monkeypatch.setattr(job, "startup_tasks", lambda s: (_ for _ in ()).throw(RuntimeError("boom")))
    c = F.FakeClient()
    out = job.run_once(client=c, cfg=cfg())
    assert out["state"] == "complete" and c.count("pbp") == 8


# ── PTS kuralı: pointsTotal maç skorudur, oyuncu puanı değil (2026-12-13 canlı bulgu) ──────────────
def _pts_expected():
    from tests.pbp_fakes import LINE
    return {p: 2 * (fgm - tpm) + 3 * tpm + ftm for p, (fga, fgm, tpm, ftm, reb) in LINE.items()}


def test_event_points_shotvalue_ve_kacan_serbest_atis():
    from src.pbp.validate import event_totals
    from tests.pbp_fakes import game_id, make_pbp
    tot = event_totals(make_pbp(game_id(1)))
    for p, pts in _pts_expected().items():
        assert tot.loc[p, "PTS"] == pts


def test_event_points_shotvalue_yoksa_skor_farki_yedegi():
    from src.pbp.validate import event_totals
    from tests.pbp_fakes import game_id, make_pbp
    a = event_totals(make_pbp(game_id(1), with_shot_value=True))
    b = event_totals(make_pbp(game_id(1), with_shot_value=False))
    assert (a["PTS"] == b["PTS"]).all()


def test_event_points_pointstotal_yanlis_olsa_da_etkilemez():
    from src.pbp.validate import event_totals
    from tests.pbp_fakes import game_id, make_pbp
    df = make_pbp(game_id(1))
    df["pointsTotal"] = 999
    assert (event_totals(df)["PTS"] == event_totals(make_pbp(game_id(1)))["PTS"]).all()


def test_event_points_skor_sutunlari_string_ve_bosken_de_calisir():
    from src.pbp.validate import event_totals
    from tests.pbp_fakes import game_id, make_pbp
    df = make_pbp(game_id(1), with_shot_value=False)
    df["scoreHome"] = df["scoreHome"].map(lambda v: None if pd.isna(v) else str(int(v)))
    df["scoreAway"] = df["scoreAway"].map(lambda v: None if pd.isna(v) else str(int(v)))
    assert (event_totals(df)["PTS"] == event_totals(make_pbp(game_id(1)))["PTS"]).all()


# ── Gerçek ham sütunlarla (shotValue YOK, skorlar float) PTS türetme — dağıtıcı bildirimi 2026-12-13 ───
def _real_cols_frame():
    """Canlı depolanmış 29 maçın sütun listesi: shotValue yok, scoreHome/Away float, FT'de shotResult boş."""
    nan = float("nan")
    rows = [
        # (actionType, personId, teamId, isFG, shotResult, description)
        ("Made Shot", 1, 10, 1, "Made", "A 26' 3PT Jump Shot (3 PTS)"),          # 3
        ("Made Shot", 1, 10, 1, "Made", "A Driving Layup (5 PTS)"),               # 2
        ("Missed Shot", 1, 10, 1, "Missed", "MISS A 3PT Jump Shot"),              # 0
        ("Free Throw", 1, 10, 0, "", "A Free Throw 1 of 2 (6 PTS)"),               # 1 (and-one / normal)
        ("Free Throw", 1, 10, 0, "", "MISS A Free Throw 2 of 2"),                  # 0
        ("Free Throw", 2, 20, 0, "", "B Technical Free Throw (1 PTS)"),            # 1 (teknik)
        ("Heave", 2, 20, 1, "Made", "B 60' Heave (3 PTS)"),                        # 3 (Heave)
        ("Heave", 2, 20, 1, "Missed", "MISS B 60' Heave"),                         # 0
        ("Made Shot", 2, 20, 1, "Made", "B Putback Dunk (7 PTS)"),                 # 2 (goaltending sonrası da Made Shot)
        ("Rebound", 2, 20, 0, "", "B REBOUND (Off:0 Def:1)"),
        ("Turnover", 1, 10, 0, "", "A Bad Pass Turnover"),
    ]
    df = pd.DataFrame([dict(gameId="0022600001", actionNumber=i + 1, personId=p, teamId=t, actionType=a, isFieldGoal=fg,
                            shotResult=sr, description=d, subType="", scoreHome=nan, scoreAway=nan, pointsTotal=nan)
                       for i, (a, p, t, fg, sr, d) in enumerate(rows)])
    df["scoreHome"] = [3.0, 5.0, nan, 6.0, nan, nan, 9.0, nan, 11.0, nan, nan]       # float, yalnız skor satırlarında dolu
    df["scoreAway"] = [0.0, 0.0, nan, 0.0, nan, 1.0, 0.0, nan, 0.0, nan, nan]        # (bilerek tutarsız: skor farkına güvenilmez)
    df["pointsTotal"] = [3.0, 5.0, nan, 6.0, nan, 7.0, 9.0, nan, 11.0, nan, nan]     # maç skoru, oyuncu puanı değil
    assert "shotValue" not in df.columns
    return df


def test_event_points_gercek_sutunlarla_shotvalue_olmadan():
    df = _real_cols_frame()
    pts = va.event_points(df)
    assert list(pts) == [3, 2, 0, 1, 0, 1, 3, 0, 2, 0, 0]
    tot = va.event_totals(df)
    assert tot.loc[1, "PTS"] == 6 and tot.loc[2, "PTS"] == 6


def test_revalidate_unchanged_mismatch_detayini_yeni_kuralla_yeniler(tmp_path):
    bads = set(F.FakeClient().ids(NEWEST, "Regular Season")[:2])
    store, _ = go(tmp_path, F.FakeClient(bad_pbp=bads))
    assert store.detail_count() > 0
    store.mark_many(NEWEST, "pbp", [{"game_id": g, "status": "mismatch", "note": "eski", "detail": '{"old": true}'} for g in bads])
    out = rv.revalidate(store, log=lambda *_: None)
    assert out["unchanged"] == 2 and out["to_done"] == 0
    with store._conn() as c:
        rows = c.execute("SELECT note, detail FROM pbp_backfill WHERE tbl='pbp' AND status='mismatch'").fetchall()
    assert rows and all(r["note"] != "eski" and "old" not in r["detail"] for r in rows)


def test_revalidate_detay_butcesi_dolu_olsa_da_mevcut_ayrintilar_yenilenir(tmp_path, monkeypatch):
    bads = set(F.FakeClient().ids(NEWEST, "Regular Season")[:3])
    store, _ = go(tmp_path, F.FakeClient(bad_pbp=bads))
    monkeypatch.setattr(st, "MAX_DETAILS", store.detail_count())          # bütçe tam dolu
    store.mark_many(NEWEST, "pbp", [{"game_id": g, "status": "mismatch", "note": "eski", "detail": '{"old": 1}'} for g in bads])
    rv.revalidate(store, log=lambda *_: None)
    with store._conn() as c:
        rows = c.execute("SELECT detail FROM pbp_backfill WHERE tbl='pbp' AND status='mismatch'").fetchall()
    assert all(r["detail"] and "old" not in r["detail"] for r in rows)


def test_event_points_soyadi_miss_ile_baslayan_oyuncu_puan_alir():
    """Yves Missi: 'Missi 5' Layup' açıklaması 'MISS' ile başlar ama kaçan atış değildir (canlı mismatch kök nedeni)."""
    nan = float("nan")
    rows = [("Made Shot", 7, 10, 1, "Made", "Missi 5' Driving Layup (2 PTS)", 2),
            ("Free Throw", 7, 10, 0, "", "Missi Free Throw 1 of 2 (3 PTS)", 0),
            ("Free Throw", 7, 10, 0, "", "MISS Missi Free Throw 2 of 2", 0),
            ("Missed Shot", 7, 10, 1, "Missed", "MISS Missi 3PT Jump Shot", 3)]
    df = pd.DataFrame([dict(gameId="g", actionNumber=i, personId=p, teamId=t, actionType=a, isFieldGoal=fg, shotResult=sr,
                            description=d, shotValue=sv, scoreHome=nan, scoreAway=nan, pointsTotal=nan)
                       for i, (a, p, t, fg, sr, d, sv) in enumerate(rows)])
    assert list(va.event_points(df)) == [2, 1, 0, 0]


def test_mismatch_samples_her_kuraldan_ornek_koyar(tmp_path):
    store = st.Store(str(tmp_path))
    items = [{"game_id": f"00{i}", "status": "mismatch", "note": "PTS: x", "detail": '{"a":1}'} for i in range(5)]
    items.append({"game_id": "009", "status": "mismatch", "note": "not5: y", "detail": '{"a":2}'})
    store.mark_many(NEWEST, "pbp", items[:5])
    store.mark_many(NEWEST, "rotation", items[5:])
    got = store.mismatch_samples(limit=2)
    assert {g["table"] for g in got} == {"pbp", "rotation"}


def test_pbp_mismatch_detayi_tekrar_ve_en_kotu_oyuncunun_puan_satirlarini_icerir():
    from tests.pbp_fakes import game_id, make_pbp, LINE
    pbp = make_pbp(game_id(1))
    pbp = pd.concat([pbp, pbp.iloc[[0]]], ignore_index=True)               # tekrar eden satır
    box = pd.DataFrame({"PLAYER_ID": list(LINE), "PTS": [v + 2 for v in va.event_totals(pbp)["PTS"].reindex(list(LINE)).fillna(0)],
                        "FGA": va.event_totals(pbp)["FGA"].reindex(list(LINE)).fillna(0).astype(int),
                        "REB": va.event_totals(pbp)["REB"].reindex(list(LINE)).fillna(0).astype(int)})
    chk = va.reconcile_pbp(pbp, box)
    assert not chk.ok and chk.detail["duplicate_action_numbers"] == 1
    assert chk.detail["worst_player_scoring_rows"] and "desc" in chk.detail["worst_player_scoring_rows"][0]
    json.loads(chk.detail_json())


def test_rotation_mismatch_detayi_tani_alanlari_tasir():
    rot = pd.DataFrame([dict(GAME_ID="g", TEAM_ID=1, PERSON_ID=p, IN_TIME_REAL=0.0, OUT_TIME_REAL=600.0, SIDE="home") for p in range(1, 5)])
    chk = va.check_rotation(rot, None)                                     # 4 oyuncu → not5
    assert not chk.ok
    d = chk.detail
    assert d["rows_by_side"] == {"home": 4} and d["n_on_court_dist"] == {"4": 1} and d["not5_by_team"] == {"1": 1}
    assert d["not5_examples"][0]["players"] == [1, 2, 3, 4]
    json.loads(chk.detail_json())


# ── Rotation: çift satır birleştirme + kaynak verisi eksik sınıfı (2023-24 Kas–Ara) ─────────────────
def _rot(rows):
    return pd.DataFrame([dict(GAME_ID="g", TEAM_ID=t, PERSON_ID=p, IN_TIME_REAL=i, OUT_TIME_REAL=o, SIDE="home") for t, p, i, o in rows])


def _box(rows):
    return pd.DataFrame([dict(PLAYER_ID=p, TEAM_ID=t, MIN=m) for t, p, m in rows])


def test_rotation_cift_ve_ortusen_satirlar_birlestirilir():
    five = [(1, p, 0.0, 600.0) for p in range(1, 6)]
    dup = five + [(1, 1, 0.0, 600.0), (1, 2, 300.0, 600.0)]          # aynı oyuncu için tekrar + örtüşme
    chk = va.check_rotation(_rot(dup), _box([(1, p, 1.0) for p in range(1, 6)]))
    assert chk.ok, chk.problems


def test_rotation_bir_takimin_verisi_yoksa_source_missing_ve_empty_durumu():
    rot = _rot([(1, p, 0.0, 6000.0) for p in range(1, 6)])             # takım 2 hiç yok
    box = _box([(1, p, 10.0) for p in range(1, 6)] + [(2, p, 10.0) for p in range(11, 16)])
    chk = va.check_rotation(rot, box)
    assert chk.source_missing and not chk.ok and chk.problems == ["source_missing:2"]
    assert va.status_of(chk) == "empty"


def test_rotation_eksik_takim_ve_gercek_sorun_birlikte_mismatch_kalir():
    # takım 1: önce 4 sonra 6 kişi (gerçek sorun: n>5 var, dakikalar kutuyla uyumlu); takım 2 yok
    rot = _rot([(1, p, 0.0, 3000.0) for p in range(1, 5)] + [(1, p, 3000.0, 6000.0) for p in range(1, 7)])
    box = _box([(1, p, 10.0) for p in range(1, 5)] + [(1, p, 5.0) for p in range(5, 7)] + [(2, p, 10.0) for p in range(11, 16)])
    chk = va.check_rotation(rot, box)
    assert not chk.ok and not chk.source_missing and va.status_of(chk) == "mismatch"
    assert any(x.startswith("source_missing:2") for x in chk.problems)


def test_source_missing_sayaci_ve_requeue(tmp_path):
    store = st.Store(str(tmp_path))
    store.mark_many(NEWEST, "rotation", [{"game_id": "a", "status": "empty", "note": "source_missing:2"},
                                         {"game_id": "b", "status": "empty", "note": "no rows"}])
    assert store.source_missing_count() == {"rotation": 1}
    assert store.requeue("rotation", "empty", None, None, note_prefix="source_missing") == 1


def test_auto_revalidate_kural_surumu_degisince_detaylar_dolu_olsa_da_kosar(boot, monkeypatch):
    """Regresyon (2026-12-13): koşul 'ayrıntısız mismatch var mı' idi → ayrıntılar dolunca v5/v6 revalidate hiç koşmadı."""
    job = boot
    ids = F.FakeClient().ids(NEWEST, "Regular Season")
    job.run_once(client=F.FakeClient(bad_pbp={ids[0]}), cfg=cfg(limit=3))
    store = job._store()
    assert store.mismatches_without_detail() == 0 and store.mismatch_total() == 1      # ayrıntı dolu
    store.write_auto({"auto_revalidate": {"rules_version": "old"}})
    calls = []
    real = rv.revalidate
    monkeypatch.setattr(rv, "revalidate", lambda *a, **k: calls.append(1) or real(*a, **k))
    job.run_once(client=F.FakeClient(), cfg=cfg(limit=3))
    assert len(calls) == 1
    assert job.health()["auto_revalidate"]["rules_version"] == va.RULES_VERSION
    job.run_once(client=F.FakeClient(), cfg=cfg(limit=3))                               # aynı sürüm → tekrar etmez
    assert len(calls) == 1


def test_startup_gorevi_hata_verirse_sync_healthte_gorunur(boot, monkeypatch):
    job = boot
    monkeypatch.setattr(job, "startup_tasks", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    job.run_once(client=F.FakeClient(), cfg=cfg(limit=1))
    assert "boom" in job.health()["startup_error"]["error"]


def test_rotation_out_zamani_hatali_takim_kaynak_out_sinifi():
    """Canlı 0022300324 deseni: bazı oyuncuların OUT'u maç sonuna (48 dk) uzar → 6-7 kişi + dakika kutudan fazla."""
    ok_team = [(2, p, 0.0, 28800.0) for p in range(11, 16)]                        # takım 2 sağlam (48 dk × 5)
    team1 = [(1, p, 0.0, 14400.0) for p in range(1, 6)] + [(1, p, 14400.0, 28800.0) for p in range(6, 11)]
    team1 = [(t, p, i, 28800.0 if p in (1, 2) else o) for t, p, i, o in team1]      # 1 ve 2 numaralı oyuncuların OUT'u yanlış
    rot = _rot(team1 + ok_team)
    box = _box([(1, p, 24.0) for p in range(1, 11)] + [(2, p, 48.0) for p in range(11, 16)])
    chk = va.check_rotation(rot, box)
    assert chk.source_missing and va.status_of(chk) == "empty" and chk.problems == ["source_missing_out:1"]


def test_rotation_takimin_dakikasi_kutunun_yuzde_60indan_azsa_eksik_iki_takim_da_olabilir():
    rot = _rot([(1, 1, 0.0, 6000.0), (1, 2, 0.0, 3000.0), (2, 11, 0.0, 6000.0)])   # her takımda 1-2 oyuncu
    box = _box([(1, p, 30.0) for p in range(1, 6)] + [(2, p, 30.0) for p in range(11, 16)])
    chk = va.check_rotation(rot, box)
    assert chk.source_missing and chk.problems == ["source_missing:1,2"] and va.status_of(chk) == "empty"


def test_source_missing_kinds_ayri_sayar(tmp_path):
    store = st.Store(str(tmp_path))
    store.mark_many(NEWEST, "rotation", [{"game_id": "a", "status": "empty", "note": "source_missing:2"},
                                         {"game_id": "b", "status": "empty", "note": "source_missing_out:1"},
                                         {"game_id": "c", "status": "empty", "note": "no rows"}])
    assert store.source_missing_kinds() == {"team": 1, "out": 1}


def test_rotation_bir_takim_kaynak_sorunluysa_oteki_takimin_eksik_donemleri_de_kaynak():
    t2 = [(2, p, 0.0, 28800.0) for p in range(11, 15)]                    # takım 2: hep 4 kişi (n<5)
    rot = _rot(t2)                                                        # takım 1 hiç yok → eksik
    box = _box([(1, p, 40.0) for p in range(1, 6)] + [(2, p, 48.0) for p in range(11, 16)])
    chk = va.check_rotation(rot, box)
    assert chk.source_missing and chk.problems == ["source_missing:1,2"]


def test_rotation_tek_basina_n_5ten_azsa_kaynak_sorunu_yoksa_mismatch_kalir():
    rot = _rot([(2, p, 0.0, 28800.0) for p in range(11, 15)] + [(1, p, 0.0, 28800.0) for p in range(1, 6)])
    box = _box([(1, p, 48.0) for p in range(1, 6)] + [(2, p, 48.0) for p in range(11, 16)])
    chk = va.check_rotation(rot, box)
    assert not chk.ok and not chk.source_missing and va.status_of(chk) == "mismatch"


def test_admin_export_parquet_ve_derive(api):
    import io

    import pandas as pd
    c, job, bad = api
    r = c.get(f"/api/admin/pbp/export?season={NEWEST}&table=pbp")
    assert r.status_code == 200 and int(r.headers["x-rows"]) > 10
    df = pd.read_parquet(io.BytesIO(r.content))
    assert "pointsTotal" in df.columns and len(df) == int(r.headers["x-rows"])
    assert c.get(f"/api/admin/pbp/export?season={NEWEST}&table=gamelog_team").status_code == 200
    miss = c.get("/api/admin/pbp/export?season=1990-91&table=pbp")
    assert miss.status_code == 404 and "No data" in miss.json()["detail"]
    assert c.get("/api/admin/pbp/export?season=bad&table=pbp").status_code == 422
    assert c.get("/api/admin/pbp/export?season=2026-27&table=hack").status_code == 422
    assert c.get("/api/admin/pbp/export/derived?name=_all__games").status_code == 404
    assert "derived" in job.health()
