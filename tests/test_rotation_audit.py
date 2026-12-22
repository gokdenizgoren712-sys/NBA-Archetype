import numpy as np
import pandas as pd

from src.pbp import rotation_audit as ra
from src.pbp import store as st


def _rot(gid, team, players, minutes_each):
    rows = []
    for p in players:
        rows.append({"GAME_ID": gid, "TEAM_ID": team, "PERSON_ID": p, "IN_TIME_REAL": 0.0, "OUT_TIME_REAL": minutes_each * 600.0})
    return rows


def _box(gid, team, players, minutes):
    return [{"GAME_ID": gid, "TEAM_ID": team, "PLAYER_ID": p, "MIN": m} for p, m in zip(players, minutes)]


def test_audit_game_flags_deviation_and_off_court_events():
    rot = pd.DataFrame(_rot("0020300001", 1, [1, 2, 3, 4, 5], 48))
    ok_box = pd.DataFrame(_box("0020300001", 1, [1, 2, 3, 4, 5], [48] * 5))
    bad_box = pd.DataFrame(_box("0020300001", 1, [1, 2, 3, 4, 5], [48, 48, 48, 48, 40]))
    pbp = pd.DataFrame({"actionNumber": [1, 2], "clock": ["PT10M00.00S", "PT10M00.00S"], "period": [1, 1],
                        "actionType": ["Made Shot", "Made Shot"], "personId": [1, 99]})
    a = ra.audit_game(rot, ok_box, pbp)
    assert a["devs"] == [] and a["events"] == 2 and a["not_in_rot"] == 1 and a["off_court"] == 0 and a["not5_share"] == 0.0
    b = ra.audit_game(rot, bad_box, None)
    assert b["devs"] == [8.0] and b["teams_dev"] == [1] and b["examples"][0]["box"] == 40.0


def test_audit_season_and_summary(tmp_path):
    s = st.Store(tmp_path)
    gids = [f"00203{i:05d}" for i in range(6)]
    rot, box = [], []
    for i, g in enumerate(gids):
        rot += _rot(g, 1, [1, 2, 3, 4, 5], 48)
        box += _box(g, 1, [1, 2, 3, 4, 5], [48, 48, 48, 48, 40 if i < 3 else 48])
    s.write_table("2003-04", "rotation", pd.DataFrame(rot))
    s.write_table("2003-04", "gamelog_player", pd.DataFrame(box))
    s.mark_many("2003-04", "rotation", [{"game_id": g, "status": "mismatch", "note": "min:1"} for g in gids[:3]] + [{"game_id": g, "status": "done"} for g in gids[3:]])
    r = ra.audit_season(s, "2003-04", None, cap=10)
    assert r["state"] == "ok" and r["min_mismatch"]["games"] == 3 and r["ok"]["games"] == 3
    assert r["min_mismatch"]["games_with_dev"] == 3 and r["ok"]["games_with_dev"] == 0
    assert r["min_mismatch"]["abs_diff_min"]["max"] == 8.0 and r["min_mismatch"]["rotation_longer_than_box_share"] == 1.0
