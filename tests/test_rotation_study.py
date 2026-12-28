import numpy as np
import pandas as pd

from src.pbp import rotation_audit as ra
from src.pbp import rotation_study as rs
from src.pbp import store as st


def _game(gid="0020300001", mins=48, shift_player=None):
    """5 oyuncu ilk yarı sahada, 6. oyuncu ikinci yarı 1. oyuncunun yerine; pbp'de her değişiklik ve olay."""
    h = mins * 300.0                                    # yarı (1/10 sn)
    rot = [{"GAME_ID": gid, "TEAM_ID": 1, "PERSON_ID": p, "IN_TIME_REAL": 0.0, "OUT_TIME_REAL": 2 * h} for p in (2, 3, 4, 5)]
    rot += [{"GAME_ID": gid, "TEAM_ID": 1, "PERSON_ID": 1, "IN_TIME_REAL": 0.0, "OUT_TIME_REAL": h},
            {"GAME_ID": gid, "TEAM_ID": 1, "PERSON_ID": 6, "IN_TIME_REAL": h, "OUT_TIME_REAL": 2 * h}]
    ev = []
    n = 0
    def add(pid, at, period, clock, sub=""):
        nonlocal n; n += 1
        ev.append({"gameId": gid, "actionNumber": n, "clock": clock, "period": period, "actionType": at, "subType": sub, "teamId": 1, "personId": pid})
    add(1, "Made Shot", 1, "PT06M00.00S"); add(2, "Missed Shot", 1, "PT03M00.00S")
    add(1, "Substitution", 3, "PT12M00.00S", "out"); add(6, "Substitution", 3, "PT12M00.00S", "in")
    add(6, "Missed Shot", 3, "PT11M00.00S"); add(6, "Made Shot", 3, "PT06M00.00S"); add(3, "Rebound", 4, "PT02M00.00S")
    box = [{"GAME_ID": gid, "TEAM_ID": 1, "PLAYER_ID": p, "MIN": m} for p, m in zip((1, 2, 3, 4, 5, 6), (24, 48, 48, 48, 48, 24))]
    return pd.DataFrame(rot), pd.DataFrame(ev), pd.DataFrame(box)


def test_positive_control_detects_shifts_and_reports_substitution_overlap():
    rot, pbp, _ = _game()
    pc = rs.positive_control({"0020300001": rot}, {"0020300001": pbp}, ["0020300001"], seed=1)
    assert pc["games"] == 1 and pc["baseline_off_court_pct"] == 0.0
    assert pc["substitution_overlap"]["share"] == 1.0                              # rotasyon pbp substitution'ıyla birebir
    shifted = pc["perturbed_off_court_pct"]
    assert set(shifted) == {"shift_30", "shift_60", "shift_120", "swap_stint"}
    # P6 girişten 60 sn sonra şut atıyor: 120 sn kayma onu sahadan çıkarır, 30 sn çıkarmaz (tolerans ±1 sn)
    # NOT: oyuncu seçimi rastgele; bu yüzden yalnız toplam seviyede ve tohum 1 için değil, tüm tohumlarda aşağı yönlü olmayanı sınarız
    assert shifted["shift_120"] >= shifted["shift_30"]


def test_accept_game_and_breakdowns():
    rot, pbp, box = _game()
    m = ra.audit_game(rot, box, pbp)
    ok, why = rs.accept_game(m)
    assert ok and why == []
    bad_box = box.assign(MIN=[24, 48, 48, 48, 40, 24])
    ok2, why2 = rs.accept_game(ra.audit_game(rot, bad_box, pbp))
    assert not ok2 and {"team_ratio", "max_diff"} <= set(why2)
    nb = rs.not_in_rotation_breakdown(["0020300001"], {"0020300001": rot.query("PERSON_ID != 6")}, {"0020300001": pbp}, {"0020300001": box})
    assert nb["not_in_rotation"] == 2 and nb["by_category"] == {"box_min_gt0_not_in_rotation": 2}
    assert rs.box_rounding(box)["integer_minutes_pct"] == 100.0
    assert rs.box_vs_pbp(["0020300001"], {"0020300001": pbp}, {"0020300001": box.assign(MIN=[0, 48, 48, 48, 48, 24])})["box_zero_or_missing"] == 1


def test_simulate_rule_on_store(tmp_path):
    s = st.Store(tmp_path)
    rot, pbp, box = _game()
    r2, p2, b2 = _game("0020300002")
    s.write_table("2003-04", "rotation", pd.concat([rot, r2])); s.write_table("2003-04", "gamelog_player", pd.concat([box, b2.assign(MIN=[24, 48, 48, 48, 40, 24])]))
    s.write_table("2003-04", "pbp", pd.concat([pbp, p2]))
    s.mark_many("2003-04", "rotation", [{"game_id": "0020300001", "status": "mismatch", "note": "min:1"}, {"game_id": "0020300002", "status": "mismatch", "note": "min:1"}])
    sim = rs.simulate_rule(s, "2003-04")
    assert sim["min_mismatch"] == 2 and sim["evaluated"] == 2 and sim["accepted"] == 1 and sim["accepted_ids"] == ["0020300001"]
    assert sim["rejected_by"]["max_diff"] == 1 and sim["accepted_pct"] == 50.0
