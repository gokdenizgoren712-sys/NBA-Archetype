# -*- coding: utf-8 -*-
"""Mutabakat + beşli dönemleri (src/pbp/validate.py, derive.py). Ağ yok."""
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pbp_fakes as F  # noqa: E402
from src.pbp import derive, fetch, validate  # noqa: E402

GID = F.game_id(1)


def _box():
    return F.make_gamelog("1996-97", "Regular Season", "player", [GID])


def _pbp():
    return fetch.fetch_pbp(F.FakeClient(), GID)


def test_events_reconcile_with_box_score():
    chk = validate.reconcile_pbp(_pbp(), _box())
    assert chk.checked and chk.ok, chk.problems
    tot = validate.event_totals(_pbp())
    p = F.HOME_PLAYERS[0]
    assert tot.loc[p, "PTS"] == F.pts(p) and tot.loc[p, "FGA"] == 6 and tot.loc[p, "REB"] == 4   # takım ribaundu sayılmaz


def test_tampered_events_are_a_mismatch():
    pbp = _pbp()
    pbp = pbp[~((pbp["personId"] == F.HOME_PLAYERS[0]) & (pbp["actionType"] == "Rebound"))]       # bir oyuncunun ribaundları yok
    chk = validate.reconcile_pbp(pbp, _box())
    assert chk.checked and not chk.ok and "REB" in chk.note()


def test_no_box_score_means_unverified_not_failed():
    chk = validate.reconcile_pbp(_pbp(), None)
    assert not chk.checked and chk.ok and chk.note() == "unverified"


def test_missing_box_column_skips_that_metric():
    box = _box().drop(columns=["FGA", "REB"])           # eski sezon: sütun yok
    assert validate.reconcile_pbp(_pbp(), box).ok


def _rot(bad=False):
    a, h = F.make_rotation(GID, bad=bad)
    return fetch.fetch_rotation(type("C", (), {"rotation": lambda self, g: (a, h)})(), GID)


def test_rotation_five_on_court_and_minutes():
    chk = validate.check_rotation(_rot(), _box())
    assert chk.checked and chk.ok, chk.problems


def test_rotation_gap_is_flagged():
    chk = validate.check_rotation(_rot(bad=True), _box())
    assert not chk.ok and "not5" in chk.note()          # bir oyuncu çıktı, yerine kimse girmedi → 4 oyuncu
    assert "min" in chk.note()                          # ve 3 dk fark kutu dakikasından büyük


def test_lineup_stints_follow_substitutions():
    rot = pd.DataFrame([
        dict(GAME_ID=GID, TEAM_ID=1, PERSON_ID=p, IN_TIME_REAL=0.0, OUT_TIME_REAL=6000.0) for p in (1, 2, 3, 4, 5)
    ] + [
        dict(GAME_ID=GID, TEAM_ID=1, PERSON_ID=p, IN_TIME_REAL=6000.0, OUT_TIME_REAL=12000.0) for p in (1, 2, 3, 4, 6)
    ] + [
        dict(GAME_ID=GID, TEAM_ID=1, PERSON_ID=5, IN_TIME_REAL=12000.0, OUT_TIME_REAL=15000.0),
    ])
    # 5, 6'nın yerine ilk 5 dk dışında tekrar girer; 4 oyuncu eksik dönem de yakalanır
    stints = derive.lineup_stints(rot)
    assert list(stints["START"]) == [0.0, 6000.0, 12000.0]
    assert list(stints["N_ON_COURT"]) == [5, 5, 1]
    assert stints.iloc[1]["PLAYERS"] == (1, 2, 3, 4, 6)
    mins = derive.player_minutes(rot).set_index("PERSON_ID")["MIN"]
    assert mins[5] == 10 + 5 and mins[6] == 10


def test_schema_drift_is_an_error_not_an_empty_file():
    client = F.FakeClient(schema_drop="actionType")
    try:
        fetch.fetch_pbp(client, GID)
        assert False, "expected SchemaError"
    except fetch.SchemaError as exc:
        assert "actionType" in str(exc)
