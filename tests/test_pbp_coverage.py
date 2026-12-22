import pandas as pd

from src.pbp import coverage as cov
from src.pbp import store as st


def _mk(tmp_path):
    s = st.Store(tmp_path)
    ids = [f"002030{i:04d}" for i in range(10)]
    s.mark_many("2003-04", "pbp", [{"game_id": g, "status": "done"} for g in ids[:8]] + [
        {"game_id": ids[8], "status": "mismatch", "note": "PTS:3; REB:1"}, {"game_id": ids[9], "status": "empty", "note": "source_missing:1"}])
    s.mark_many("2003-04", "rotation", [{"game_id": g, "status": "done"} for g in ids[:7]] + [
        {"game_id": ids[7], "status": "mismatch", "note": "not5:2"}, {"game_id": ids[8], "status": "done"}, {"game_id": ids[9], "status": "done"}])
    s.set_season_games("2003-04", 12)
    games = pd.DataFrame({"GAME_ID": ids + ["0020300010", "0020300011"], "SEASON": "2003-04", "SEASON_TYPE": "Regular Season",
                          "GAME_DATE": ["2003-11-01"] * 5 + ["2004-01-01"] * 7, "HOME": "AAA", "AWAY": "BBB"})
    return s, games


def test_season_coverage_counts_and_reasons(tmp_path):
    s, games = _mk(tmp_path)
    c = cov.season_coverage(s, "2003-04", games)
    assert c["schedule_games"] == 12 and c["used_games"] == 7 and c["not_tracked"] == 2
    assert c["excluded_by_reason"]["pbp:PTS"] == 1 and c["excluded_by_reason"]["pbp:REB"] == 1
    assert c["excluded_by_reason"]["pbp:source_missing"] == 1 and c["excluded_by_reason"]["rotation:not5"] == 1
    assert c["by_month"]["2003-11"]["games"] == 5 and c["by_month"]["2003-11"]["used_pct"] == 100.0
    assert c["used_pct_of_schedule"] == round(100 * 7 / 12, 1)


def test_all_seasons_and_markdown_without_games(tmp_path):
    s, _ = _mk(tmp_path)
    allc = cov.all_seasons(s)
    assert allc["2003-04"]["schedule_games"] == 12 and "by_month" not in allc["2003-04"]
    assert "2003-04" in cov.to_markdown(allc)


def test_health_coverage_summary_works_on_server_path(tmp_path, monkeypatch):
    """sync-health yolu: özet gerçek depodan gelmeli, {"error": …} değil."""
    from api import pbp_derive as job
    _mk(tmp_path)
    monkeypatch.setattr(job, "pbp_dir", lambda: tmp_path)
    monkeypatch.setitem(job._COV, "v", None)
    out = job._coverage_cached()
    assert out["2003-04"]["schedule"] == 12 and out["2003-04"]["used"] == 7 and out["2003-04"]["pct"] == 58.3


def test_schedule_denominator_counts_games_the_games_frame_dropped(tmp_path):
    """Türetilmiş maç tablosu ev/deplasman eşleşmeyen (ör. iki satırı da ' vs. ') maçı eler → used > schedule olmasın, fark nedeniyle görünsün."""
    s, games = _mk(tmp_path)
    ids = [f"002030{i:04d}" for i in range(10)]
    s.mark_many("2003-04", "pbp", [{"game_id": "0020300050", "status": "done"}, {"game_id": "0040300001", "status": "done"}])
    s.mark_many("2003-04", "rotation", [{"game_id": "0020300050", "status": "done"}, {"game_id": "0040300001", "status": "done"}])
    frame = games[games["GAME_ID"].isin(ids)]                                         # 12 satırın 10'u; iki neutral maç çerçevede yok
    team_ids = ids + ["0020300050", "0040300001"]
    s.write_table("2003-04", "gamelog_team", pd.DataFrame({"GAME_ID": [g for g in team_ids for _ in (0, 1)], "TEAM_ID": [1, 2] * len(team_ids)}))
    c = cov.season_coverage(s, "2003-04", frame)
    assert c["schedule_games"] == 12 and c["used_games"] == 9 and c["used_pct_of_schedule"] == 75.0     # ≤ %100, payda ham takım kaydından
    assert c["schedule_source"] == "team_log" and c["not_in_games_frame_n"] == 2
    assert set(c["not_in_games_frame"]) == {"0020300050", "0040300001"} and c["not_in_games_frame_by_prefix"] == {"002": 1, "004": 1}
    assert "used_not_in_team_log_n" not in c
    # izlenen ama ham kayıtta hiç olmayan maç ayrıca bildirilir
    s.mark_many("2003-04", "pbp", [{"game_id": "0020399999", "status": "done"}]); s.mark_many("2003-04", "rotation", [{"game_id": "0020399999", "status": "done"}])
    c2 = cov.season_coverage(s, "2003-04", frame)
    assert c2["used_not_in_team_log"] == ["0020399999"]
