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
