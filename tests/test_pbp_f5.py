# -*- coding: utf-8 -*-
"""F5: Free Throw Lab, Holiday games, Time Machine — sahte veri."""
import pandas as pd
import pytest

from src.pbp import derived, freethrows as ftl

GID = "0022400001"


def ft_pbp():
    rows, n = [], 0

    def add(pid, action, desc, per, clock, hs=None, as_=None, sub=""):
        nonlocal n
        n += 1
        rows.append(dict(gameId=GID, actionNumber=n, clock=clock, period=per, teamId=1, personId=pid, actionType=action,
                         subType=sub, isFieldGoal=int(action == "Made Shot"), shotValue=0, shotResult="", scoreHome=hs,
                         scoreAway=as_, description=desc, xLegacy=None, yLegacy=None))
    add(11, "Free Throw", "Free Throw 1 of 2 (1 PTS)", 1, "PT10M00.00S", 1, 0)            # normal
    add(11, "Free Throw", "MISS Free Throw 2 of 2", 1, "PT10M00.00S")                      # kaçan
    add(12, "Made Shot", "Layup (3 PTS)", 4, "PT05M30.00S", 3, 0)                          # fark 3
    add(11, "Free Throw", "Free Throw 1 of 2 (4 PTS)", 4, "PT04M00.00S", 4, 0)             # clutch (fark 3, son 5 dk)
    add(11, "Free Throw", "Free Throw 2 of 2 (5 PTS)", 4, "PT04M00.00S", 5, 0)             # clutch
    add(11, "Free Throw", "Free Throw Technical (6 PTS)", 4, "PT03M00.00S", 6, 0, sub="Technical")
    add(12, "Free Throw", "MISS Free Throw 1 of 1", 4, "PT00M30.00S")                      # clutch (fark 6 > 5 → değil)
    return pd.DataFrame(rows)


def test_trip_of():
    assert ftl.trip_of("Free Throw 2 of 3 (4 PTS)") == "2of3"
    assert ftl.trip_of("MISS Free Throw Flagrant 1 of 2") == "1of2"
    assert ftl.trip_of("Free Throw Technical (1 PTS)") == "technical"
    assert ftl.trip_of("", "Technical") == "technical" and ftl.trip_of("Free Throw") == "other"


def test_satirlar_ve_clutch():
    r = ftl.free_throw_rows(ft_pbp())
    assert len(r) == 6
    p11 = r[r["person_id"] == 11]
    assert list(p11["made"]) == [1, 0, 1, 1, 1] and list(p11["clutch"]) == [False, False, True, True, True]
    assert bool(r[r["person_id"] == 12]["clutch"].iloc[0]) is False                       # fark 6
    s = ftl.summarize(r).set_index(["person_id", "trip", "clutch"])
    assert s.loc[(11, "1of2", False), "fta"] == 1 and s.loc[(11, "1of2", True), "ftm"] == 1
    assert ftl.free_throw_rows(pd.DataFrame()).empty and ftl.summarize(ftl.free_throw_rows(pd.DataFrame())).empty


@pytest.fixture
def ft_client(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from api import main, pbp_derive, pbp_history
    from src.pbp.store import Store
    raw = tmp_path / "pbp"
    Store(raw).write_table("2024-25", "pbp", ft_pbp())
    pd.DataFrame([dict(GAME_ID=GID, TEAM_ID=1, PLAYER_ID=11, PLAYER_NAME="Ann Shooter"),
                  dict(GAME_ID=GID, TEAM_ID=1, PLAYER_ID=12, PLAYER_NAME="Bob Other")]).to_parquet(
        raw / "2024-25__gamelog_player.parquet", index=False)
    monkeypatch.setattr(pbp_derive, "pbp_dir", lambda: raw)
    derived.build_f4(raw, arch_loader=lambda s: {})
    pbp_history.invalidate()
    return TestClient(main.app)


def test_api_free_throws(ft_client):
    c = ft_client
    r = c.get("/api/history/free-throws?player=shooter").json()
    assert r["player"] == "Ann Shooter" and r["overall"] == {"fta": 5, "ftm": 4, "ft_pct": 0.8}
    assert r["clutch"]["fta"] == 3 and r["clutch"]["ft_pct"] == 1.0 and r["non_clutch"]["ft_pct"] == 0.5
    trips = {t["trip"]: t for t in r["by_trip"]}
    assert trips["1of2"]["fta"] == 2 and trips["technical"]["ftm"] == 1 and trips["2of2"]["league_ft_pct"] == 0.5
    assert c.get("/api/history/free-throws").json()["code"] == "history.player_required"
    assert c.get("/api/history/free-throws?player=zzz").json()["code"] == "history.player_not_found"
    lg = c.get("/api/history/free-throws/league").json()
    assert lg["overall"]["fta"] == 6 and lg["clutch"]["fta"] == 3
    ld = c.get("/api/history/free-throws/leaders?min_fta=1").json()["players"]
    assert ld[0]["player"] == "Ann Shooter" and ld[0]["ft_pct"] == 0.8
    assert c.get("/api/history/free-throws/leaders?min_fta=4&clutch=true").json()["players"] == []


# ── Holiday games ────────────────────────────────────────────────────────────

from src.pbp import history  # noqa: E402


def test_bayram_tarihleri():
    d = history.holiday_dates(2024)
    assert d["christmas"] == "2024-12-25" and d["thanksgiving"] == "2024-11-28" and d["mlk"] == "2024-01-15"
    assert history.holiday_dates(2026)["thanksgiving"] == "2026-11-26" and history.holiday_dates(2026)["mlk"] == "2026-01-19"


def holiday_team_log():
    rows = [("1", "2024-10-22", "2024-25", "Regular Season", "BOS", "NYK", 100, 90),       # opening night
            ("2", "2024-10-23", "2024-25", "Regular Season", "LAL", "BOS", 100, 90),
            ("3", "2024-11-28", "2024-25", "Regular Season", "BOS", "LAL", 100, 99),      # thanksgiving
            ("4", "2024-12-25", "2024-25", "Regular Season", "NYK", "BOS", 90, 100),      # christmas
            ("5", "2025-12-25", "2025-26", "Regular Season", "LAL", "NYK", 110, 100),     # christmas
            ("6", "2025-12-25", "2025-26", "Playoffs", "LAL", "NYK", 99, 100)]            # playoff sayılmaz
    out = []
    for gid, date, season, typ, h, a, hp, ap in rows:
        base = dict(GAME_ID=gid, GAME_DATE=date, SEASON=season, SEASON_TYPE=typ, MIN=240)
        out.append({**base, "TEAM_ID": 1, "TEAM_ABBREVIATION": h, "TEAM_NAME": h, "MATCHUP": f"{h} vs. {a}", "PTS": hp})
        out.append({**base, "TEAM_ID": 2, "TEAM_ABBREVIATION": a, "TEAM_NAME": a, "MATCHUP": f"{a} @ {h}", "PTS": ap})
    return pd.DataFrame(out)


def test_holiday_games_ve_rekor():
    g = history.games_from_team_log(holiday_team_log())
    xmas = history.holiday_games(g, "christmas")
    assert sorted(xmas["GAME_ID"]) == ["4", "5"]
    assert sorted(history.holiday_games(g, "opening_night")["GAME_ID"]) == ["1", "5"]      # her sezonun ilk günü
    assert list(history.holiday_games(g, "thanksgiving")["GAME_ID"]) == ["3"]
    rec = {r["franchise"]: r for r in history.holiday_records(g, "christmas", min_games=1)}
    assert rec["BOS"]["wins"] == 1 and rec["NYK"]["losses"] == 2 and rec["LAL"]["win_pct"] == 1.0
    assert history.holiday_records(g, "christmas", min_games=5) == []


@pytest.fixture
def hol_client(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from api import main, pbp_derive, pbp_history
    raw = tmp_path / "pbp"
    raw.mkdir()
    holiday_team_log().to_parquet(raw / "2024-25__gamelog_team.parquet", index=False)
    monkeypatch.setattr(pbp_derive, "pbp_dir", lambda: raw)
    derived.build_f1(raw)
    pbp_history.invalidate()
    return TestClient(main.app)


def test_api_holidays(hol_client):
    c = hol_client
    idx = {h["holiday"]: h["games"] for h in c.get("/api/history/holidays").json()["holidays"]}
    assert idx["christmas"] == 2 and idx["opening_night"] == 2
    g = c.get("/api/history/holidays/christmas").json()["games"]
    assert [x["game_id"] for x in g] == ["5", "4"] and g[0]["winner"] == "LAL"
    assert len(c.get("/api/history/holidays/christmas?season=2024-25").json()["games"]) == 1
    assert c.get("/api/history/holidays/christmas/records?min_games=1").json()["records"][0]["win_pct"] == 1.0
    assert c.get("/api/history/holidays/halloween").status_code == 422


# ── Time Machine ─────────────────────────────────────────────────────────────

def test_win_prob_ve_seri():
    assert history.win_prob(1500, 1500) == 0.5
    p = history.win_prob(1700, 1500)
    assert 0.75 < p < 0.80 and history.win_prob(1500, 1700) == pytest.approx(1 - p)
    assert history.series_win_prob(0.5, 7) == pytest.approx(0.5) and history.series_win_prob(0.5, 1) == 0.5
    assert history.series_win_prob(0.7, 7) > 0.7 > history.series_win_prob(0.7, 1) - 0.01
    assert history.series_win_prob(1.0, 7) == 1.0 and history.series_win_prob(0.0, 7) == 0.0


@pytest.fixture
def tm_client(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from api import main, pbp_derive, pbp_history
    from src.pbp import common
    raw = tmp_path / "pbp"
    raw.mkdir()
    holiday_team_log().to_parquet(raw / "2024-25__gamelog_team.parquet", index=False)
    pl = []
    for gid in ("1", "3", "4"):
        for pid, name, team, mn in ((7, "Big Star", "BOS", 36), (8, "Bench Guy", "BOS", 12), (9, "Knick One", "NYK", 30)):
            pl.append(dict(PLAYER_ID=pid, PLAYER_NAME=name, TEAM_ABBREVIATION=team, GAME_ID=gid, GAME_DATE="2024-11-28",
                           MATCHUP=f"{team} vs. X", PTS=20, REB=5, AST=4, MIN=mn, SEASON="2024-25", SEASON_TYPE="Regular Season"))
    pd.DataFrame(pl).to_parquet(raw / "2024-25__gamelog_player.parquet", index=False)
    monkeypatch.setattr(pbp_derive, "pbp_dir", lambda: raw)
    monkeypatch.setattr(common, "load_archetype_map", lambda season, read=None: {7: "Engine"})
    derived.build_f1(raw)
    pbp_history.invalidate()
    return TestClient(main.app)


def test_api_time_machine(tm_client):
    c = tm_client
    t = c.get("/api/history/time-machine/team?team=bos:2024-25").json()
    assert t["franchise"] == "BOS" and t["record"] == {"wins": 3, "losses": 1}      # 1,3,4 BOS kazandı; 2'de kaybetti
    assert t["roster"][0]["player"] == "Big Star" and t["roster"][0]["mpg"] == 36.0 and t["roster"][0]["archetype"] == "Engine"
    assert t["roster"][1]["player"] == "Bench Guy" and t["roster"][1]["archetype"] is None
    m = c.get("/api/history/time-machine/matchup?a=BOS:2024-25&b=NYK:2024-25").json()
    assert m["p_a_game"] > 0.5 and m["p_a_series"] > m["p_a_game"] and m["cross_era"] is False and m["note"]
    same = c.get("/api/history/time-machine/matchup?a=BOS:2024-25&b=BOS:2024-25&best_of=1").json()
    assert same["p_a_game"] == 0.5 and same["p_a_series"] == 0.5
    assert c.get("/api/history/time-machine/team?team=bad").json()["code"] == "history.invalid_team_season"
    assert c.get("/api/history/time-machine/team?team=ZZZ:2024-25").json()["code"] == "history.team_not_found"


def test_api_seasons(hol_client):
    c = hol_client
    r = c.get("/api/history/seasons").json()
    assert r["f1"] == ["2024-25", "2025-26"] and r["first"] == "2024-25" and r["latest"] == "2025-26"
    assert r["f2"] == [] and r["f3"] == [] and r["f4"] == [] and r["f3_archetypes"] == []


def test_rosters_eksikse_yeniden_turet_ve_yeni_surec_bekletmez(tmp_path, monkeypatch):
    from api import pbp_derive
    from api.db import get_conn
    raw = tmp_path / "pbp"
    raw.mkdir()
    holiday_team_log().to_parquet(raw / "2024-25__gamelog_team.parquet", index=False)
    derived.build_f1(raw)
    (derived.derived_dir(raw) / "_all__rosters.parquet").unlink(missing_ok=True)
    assert derived.needs_rebuild(raw) == "rosters missing"
    # önceki deploy'un denemesi (1 saatten yeni ama süreç başlamadan ÖNCE) yeni süreci bekletmemeli
    with get_conn() as conn:
        proc = conn.execute("SELECT datetime('now','-1 minutes')").fetchone()[0]          # süreç 1 dk önce başladı
    monkeypatch.setattr(pbp_derive, "_PROC_START", proc)
    with get_conn() as conn:
        conn.execute("INSERT OR REPLACE INTO rankit_sync_state(job_name,last_attempt,last_error) VALUES(?,datetime('now','-10 minutes'),'')",
                     (pbp_derive.JOB_NAME,))
    assert pbp_derive.claim(missing=True) is True
    assert pbp_derive.claim(missing=True) is False                 # sonra 1 saat kuralı
    monkeypatch.setattr(pbp_derive, "_PROC_START", "2000-01-01 00:00:00")
    with get_conn() as conn:
        conn.execute("UPDATE rankit_sync_state SET last_attempt=datetime('now','-10 minutes') WHERE job_name=?", (pbp_derive.JOB_NAME,))
    assert pbp_derive.claim(missing=True) is False                 # aynı süreçte hata döngüsü korunur
