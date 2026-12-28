# -*- coding: utf-8 -*-
"""Geri doldurma yöneticisi (src/pbp/backfill.py) — sahte istemci, sahte uyku, ağ yok."""
import os
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pbp_fakes as F  # noqa: E402
from src.pbp import backfill as bf, store as st  # noqa: E402

NEWEST = "1997-98"


def cfg(**kw):
    base = dict(frm=NEWEST, to="1996-97", min_delay=0, jitter=0, chunk_games=2)
    base.update(kw)
    return bf.Config(**base)


def go(tmp_path, client, **kw):
    sleeps = kw.pop("sleeps", [])
    config = kw.pop("config", None) or cfg(**kw.pop("cfg", {}))
    store = st.Store(tmp_path / "pbp")
    out = bf.run(store, client, config, sleep=sleeps.append, log=lambda *_: None, **kw)
    return store, out


def test_full_run_writes_all_tables_newest_first(tmp_path):
    client = F.FakeClient(regular_games=3, playoff_games=1)
    store, out = go(tmp_path, client)
    assert out["state"] == "complete"
    # Tablo A+B: 2 sezon × 2 tür × 2 tür-tablo = 8 istek; olaylar: 2 sezon × 4 maç × 2 tablo
    assert client.count("gamelog") == 8
    assert client.count("pbp") == 8 and client.count("rotation") == 8
    # güncel sezondan geriye: ilk olay isteği 1997-98'in maçı
    first_pbp = next(c for c in client.calls if c[0] == "pbp")[1]
    assert first_pbp == client.ids("1997-98", "Regular Season")[0]
    for season in ("1997-98", "1996-97"):
        for tbl in ("gamelog_player", "gamelog_team", "pbp", "rotation"):
            assert store.final_path(season, tbl).exists(), (season, tbl)
        assert not store.has_parts(season, "pbp")                       # birleşti
        assert store.read_table(season, "pbp")["gameId"].nunique() == 4
    assert store.season_games() == {"1997-98": 4, "1996-97": 4}
    assert out["mismatch"] == 0 and out["known_progress_pct"] == 100.0


def test_resume_does_not_refetch(tmp_path):
    first = F.FakeClient()
    go(tmp_path, first, cfg=dict(limit=3))                              # 3 maçta durur
    store = st.Store(tmp_path / "pbp")
    assert store.fetched_games() == 3
    second = F.FakeClient()
    out = bf.run(store, second, cfg(), sleep=lambda s: None, log=lambda *_: None)
    assert out["state"] == "complete"
    # ilk koşuda çekilen 3 maç ikinci koşuda ve gamelog'lar tekrar çekilmez (güncel sezon tazeyse)
    assert second.count("pbp") == 8 - 3
    assert second.count("gamelog") == 0
    assert store.read_table("1997-98", "pbp")["gameId"].nunique() == 4


def test_limit_counts_games_and_state(tmp_path):
    client = F.FakeClient()
    _, out = go(tmp_path, client, cfg=dict(limit=2))
    assert out["state"] == "limit_reached" and out["run_games"] == 2
    assert client.count("pbp") == 2 and client.count("rotation") == 2


def test_backoff_then_success(tmp_path):
    gid = F.FakeClient().ids("1997-98", "Regular Season")[0]
    client = F.FakeClient(fail={("pbp", gid): 2})
    sleeps = []
    store, out = go(tmp_path, client, sleeps=sleeps)
    assert out["state"] == "complete" and out["errors_this_run"] == 0
    assert sum(s for s in sleeps if s >= 5) == 15                        # 5 + 10 sn geri çekilme (5 sn dilimlerle), sonra başarı


def test_failed_game_is_retried_next_run_then_gives_up(tmp_path):
    gid = F.FakeClient().ids("1997-98", "Regular Season")[0]
    store = st.Store(tmp_path / "pbp")
    for n in range(1, 6):
        client = F.FakeClient(fail={("pbp", gid): 99})
        out = bf.run(store, client, cfg(), sleep=lambda s: None, log=lambda *_: None)
        row = store.status_map("1997-98", "pbp")[gid]
        assert row["attempts"] == n
        assert row["status"] == ("failed" if n == 5 else "error")
    # 5 denemeden sonra atlanır
    client = F.FakeClient(fail={("pbp", gid): 99})
    bf.run(store, client, cfg(), sleep=lambda s: None, log=lambda *_: None)
    assert ("pbp", gid) not in client.calls
    assert out["failed"] == 1 and out["last_error"]["game_id"] == gid


def test_cooldown_after_five_games_in_a_row(tmp_path):
    client = F.FakeClient(regular_games=7, playoff_games=0, fail={("pbp", g): 99 for g in F.FakeClient(regular_games=7).ids("1997-98", "Regular Season")[:5]})
    sleeps = []
    config = cfg(tables=("gamelog", "pbp"), frm="1997-98", to="1997-98", cooldown_seconds=900)
    store, out = go(tmp_path, client, sleeps=sleeps, config=config)
    backoff_total = 5 * (5 + 10 + 20 + 60)                                # 5 maç × tam geri çekilme
    assert sum(sleeps) >= backoff_total + 900                             # + 15 dk soğuma
    assert out["errors_this_run"] == 5 and out["state"] == "complete"
    assert store.read_table("1997-98", "pbp")["gameId"].nunique() == 2   # kalan 2 maç soğumadan sonra çekildi


def test_schema_drift_aborts_the_run_and_is_visible(tmp_path):
    client = F.FakeClient(schema_drop="actionType")
    store, out = go(tmp_path, client)
    assert out["state"] == "schema_error"
    assert client.count("pbp") == 1                                       # ilk maçta durdu, boş dosya yazmadı
    assert not store.final_path("1997-98", "pbp").exists()
    assert out["last_error"]["status"] == "schema_error" and "actionType" in out["last_error"]["error"]


def test_mismatch_is_saved_and_counted(tmp_path):
    bad = F.FakeClient().ids("1997-98", "Regular Season")[1]
    client = F.FakeClient(bad_pbp={bad}, bad_rotation={bad})
    store, out = go(tmp_path, client)
    assert out["mismatch"] == 2                                           # pbp + rotation
    row = store.status_map("1997-98", "pbp")[bad]
    assert row["status"] == "mismatch"
    assert bad in set(store.read_table("1997-98", "pbp")["gameId"])       # veri yine kaydedildi


def test_empty_game_is_terminal(tmp_path):
    gid = F.FakeClient().ids("1996-97", "Regular Season")[0]
    client = F.FakeClient(empty_pbp={gid})
    store, out = go(tmp_path, client)
    assert store.status_map("1996-97", "pbp")[gid]["status"] == "empty"
    client2 = F.FakeClient(empty_pbp={gid})
    bf.run(store, client2, cfg(), sleep=lambda s: None, log=lambda *_: None)
    assert ("pbp", gid) not in client2.calls


def test_dry_run_sends_nothing(tmp_path):
    client = F.FakeClient()
    store = st.Store(tmp_path / "pbp")
    out = bf.run(store, None, cfg(dry_run=True), sleep=lambda s: None, log=lambda *_: None)
    assert out["state"] == "dry_run" and out["gamelog_requests"] == 8
    assert out["seasons_without_game_list"] == ["1997-98", "1996-97"]     # oyun listesi yok → önce gamelog
    assert client.calls == []


def test_stop_and_pause_flags(tmp_path):
    client = F.FakeClient()
    stop_after = {"n": 0}

    def should_stop():
        stop_after["n"] += 1
        return stop_after["n"] > 6
    store, out = go(tmp_path, client, should_stop=should_stop)
    assert out["state"] == "stopped"
    assert store.fetched_games() < 8                                      # yarım kaldı ama kaydedildi

    paused = {"v": True}

    def should_pause():
        if paused["v"]:
            paused["v"] = False                                           # bir kez bekle, sonra devam
            return True
        return False
    out = bf.run(store, F.FakeClient(), cfg(), should_pause=should_pause, sleep=lambda s: None, log=lambda *_: None)
    assert out["state"] == "complete"


def test_current_season_gamelog_refreshes_when_stale(tmp_path):
    client = F.FakeClient()
    store, _ = go(tmp_path, client, cfg=dict(tables=("gamelog",)))
    assert client.count("gamelog") == 8
    again = F.FakeClient()
    bf.run(store, again, cfg(tables=("gamelog",)), sleep=lambda s: None, log=lambda *_: None)
    assert again.count("gamelog") == 0                                     # taze → çekmez
    old = time.time() - 13 * 3600
    for kind in ("gamelog_player", "gamelog_team"):
        os.utime(store.final_path(NEWEST, kind), (old, old))
    stale = F.FakeClient()
    bf.run(store, stale, cfg(tables=("gamelog",)), sleep=lambda s: None, log=lambda *_: None)
    assert stale.count("gamelog") == 4                                     # yalnız güncel sezon (2 tür × 2 tablo)


def test_unknown_table_and_hustle_are_rejected():
    with pytest.raises(ValueError, match="hustle"):
        bf.parse_tables("gamelog,hustle")
    assert bf.parse_tables("pbp, rotation") == ("pbp", "rotation")


def test_crash_between_part_and_mark_does_not_duplicate_rows(tmp_path):
    """Parça yazıldı ama ilerleme işlenmedi (çökme): maç yeniden çekilir, birleştirmede tek kalır."""
    client = F.FakeClient()
    store, _ = go(tmp_path, client, cfg=dict(tables=("gamelog", "pbp"), limit=1, chunk_games=10))
    gid = next(c for c in client.calls if c[0] == "pbp")[1]
    store.mark_many("1997-98", "pbp", [{"game_id": gid, "status": "error"}])   # ilerleme kaybı gibi
    bf.run(store, F.FakeClient(), cfg(tables=("pbp",), chunk_games=10), sleep=lambda s: None, log=lambda *_: None)
    df = store.read_table("1997-98", "pbp")
    assert df.groupby("gameId").size().max() == len(F.make_pbp(gid))         # satırlar yinelenmedi
