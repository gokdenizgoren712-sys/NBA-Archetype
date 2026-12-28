# -*- coding: utf-8 -*-
"""F4 maç kaydı keşifleri: Rivalries, Nemesis, Revenge, Milestone Watch — sahte veri."""
import pandas as pd
import pytest

from src.pbp import derived, history, players as pl


def team_log(rows):
    """rows: (gid, date, season, type, home, away, hp, ap)"""
    out = []
    for gid, date, season, typ, h, a, hp, ap in rows:
        base = dict(GAME_ID=gid, GAME_DATE=date, SEASON=season, SEASON_TYPE=typ, MIN=240)
        out.append({**base, "TEAM_ID": 1, "TEAM_ABBREVIATION": h, "TEAM_NAME": h, "MATCHUP": f"{h} vs. {a}", "PTS": hp})
        out.append({**base, "TEAM_ID": 2, "TEAM_ABBREVIATION": a, "TEAM_NAME": a, "MATCHUP": f"{a} @ {h}", "PTS": ap})
    return pd.DataFrame(out)


S1, S2 = "2020-21", "2021-22"
TEAM_GAMES = [("0022000001", "2020-11-01", S1, "Regular Season", "BOS", "NYK", 100, 90),   # BOS
              ("0022000002", "2020-11-05", S1, "Regular Season", "NYK", "BOS", 100, 90),   # NYK
              ("0022000003", "2020-12-01", S1, "Regular Season", "BOS", "NYK", 110, 100),  # BOS
              ("0022000004", "2021-01-01", S1, "Regular Season", "NYK", "BOS", 90, 95),    # BOS (seri 2)
              ("0042000001", "2021-05-01", S1, "Playoffs", "BOS", "NYK", 100, 99),         # BOS
              ("0042000002", "2021-05-04", S1, "Playoffs", "NYK", "BOS", 101, 100),        # NYK
              ("0022100001", "2021-11-01", S2, "Regular Season", "BOS", "NYK", 100, 99)]   # BOS


def plog(rows):
    """rows: (pid, name, team, gid, date, season, type, matchup, pts, reb, ast)"""
    return pd.DataFrame([dict(PLAYER_ID=p, PLAYER_NAME=n, TEAM_ABBREVIATION=t, GAME_ID=g, GAME_DATE=d, SEASON=s, SEASON_TYPE=ty,
                              MATCHUP=m, PTS=pts, REB=r, AST=a, MIN=30, STL=1, BLK=0, FG3M=2)
                         for p, n, t, g, d, s, ty, m, pts, r, a in rows])


PLAYER_GAMES = [
    (1, "Alex Roamer", "BOS", "0022000001", "2020-11-01", S1, "Regular Season", "BOS vs. NYK", 30, 5, 5),
    (1, "Alex Roamer", "BOS", "0022000002", "2020-11-05", S1, "Regular Season", "BOS @ NYK", 10, 5, 5),
    (1, "Alex Roamer", "BOS", "0022000003", "2020-12-01", S1, "Regular Season", "BOS vs. NYK", 20, 5, 5),
    (1, "Alex Roamer", "LAL", "0022100005", "2021-11-10", S2, "Regular Season", "LAL @ BOS", 40, 8, 6),      # revenge (ilk)
    (1, "Alex Roamer", "LAL", "0022100009", "2022-02-10", S2, "Regular Season", "LAL vs. BOS", 25, 4, 4),    # revenge değil first=False
    (1, "Alex Roamer", "LAL", "0022100010", "2022-02-20", S2, "Regular Season", "LAL vs. NYK", 15, 4, 4),    # NYK'de oynadı mı: evet(NYK maçı yok)
    (2, "Nyk Guy", "NYK", "0022000001", "2020-11-01", S1, "Regular Season", "NYK @ BOS", 12, 3, 3),
    (2, "Nyk Guy", "NYK", "0022100001", "2021-11-01", S2, "Regular Season", "NYK @ BOS", 18, 3, 3)]


def test_head_to_head_ve_seri():
    g = history.games_from_team_log(team_log(TEAM_GAMES))
    r = history.head_to_head(g, "BOS", "NYK")
    assert r["games"] == 7 and r["wins"] == {"BOS": 5, "NYK": 2}
    assert r["longest_streak"]["BOS"] == 3 and r["playoff_games"] == 2 and r["playoff_series"][0]["winner"] is None
    assert r["recent"][-1]["game_id"] == "0022100001" and history.head_to_head(g, "BOS", "ZZZ")["games"] == 0
    tr = history.top_rivalries(g, min_games=5)
    assert tr[0]["a"] == "BOS" and tr[0]["games"] == 7 and history.top_rivalries(g, min_games=50) == []


def test_revenge_ilk_mac():
    d = pl.prepare(plog(PLAYER_GAMES))
    r = pl.revenge_games(d)
    # eski takım BOS: LAL'dayken BOS'a karşı iki maç → ilki first
    assert list(r["GAME_ID"]) == ["0022100005", "0022100009"] and list(r["first"]) == [True, False]
    assert (r["OPP_FR"] == "BOS").all() and "Nyk Guy" not in set(r["PLAYER_NAME"])


def test_vs_team_ve_kariyer():
    d = pl.prepare(plog(PLAYER_GAMES))
    v = pl.vs_team(d).set_index(["PLAYER_ID", "OPP_FR"])
    assert v.loc[(1, "NYK"), "games"] == 4 and v.loc[(1, "NYK"), "pts"]
    c = pl.career_totals(d).set_index("PLAYER_ID")
    assert c.loc[1, "pts"] == 140 and c.loc[1, "gp"] == 6 and bool(c.loc[1, "active"])
    assert c.loc[2, "recent_pts"] == 18.0 and c.loc[1, "last_season"] == S2
    assert pl.next_milestone(9990, "PTS") == 10000 and pl.next_milestone(99999, "PTS") is None
    assert pl.games_needed(25, 10) == 3 and pl.games_needed(5, 0) is None


@pytest.fixture
def client(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from api import main, pbp_derive, pbp_history
    raw = tmp_path / "pbp"
    raw.mkdir()
    team_log(TEAM_GAMES[:4] + TEAM_GAMES[4:6]).to_parquet(raw / f"{S1}__gamelog_team.parquet", index=False)
    team_log(TEAM_GAMES[6:]).to_parquet(raw / f"{S2}__gamelog_team.parquet", index=False)
    pg = plog(PLAYER_GAMES)
    pg[pg["SEASON"] == S1].to_parquet(raw / f"{S1}__gamelog_player.parquet", index=False)
    pg[pg["SEASON"] == S2].to_parquet(raw / f"{S2}__gamelog_player.parquet", index=False)
    monkeypatch.setattr(pbp_derive, "pbp_dir", lambda: raw)
    derived.build_f1(raw)
    pbp_history.invalidate()
    return TestClient(main.app)


def test_api_rivalries_nemesis_revenge(client):
    c = client
    top = c.get("/api/history/rivalries?min_games=5").json()["rivalries"]
    assert top[0]["games"] == 7
    assert c.get("/api/history/rivalries/lal/bos").json()["code"] == "history.team_not_found"      # hiç karşılaşmadılar
    assert c.get("/api/history/rivalries/BOS/NYK").json()["wins"]["BOS"] == 5
    assert c.get("/api/history/rivalries/BOS/ZZZ").json()["code"] == "history.team_not_found"
    n = c.get("/api/history/nemesis?player=roamer&min_games=1").json()
    assert n["person_id"] == 1 and n["nemesis"][0]["diff"] <= n["favorite_victims"][0]["diff"]
    assert c.get("/api/history/nemesis").json()["code"] == "history.player_required"
    assert c.get("/api/history/nemesis?player=nobody").json()["code"] == "history.player_not_found"
    t = c.get("/api/history/nemesis/team/NYK?min_games=1&min_career_games=1").json()
    assert t["team"] == "NYK" and t["players"]
    rv = c.get("/api/history/revenge?season=2021-22").json()["games"]
    assert [g["game_id"] for g in rv] == ["0022100005"] and rv[0]["former_team"] == "BOS" and rv[0]["pts"] == 40
    assert len(c.get("/api/history/revenge?season=2021-22&first_only=false").json()["games"]) == 2
    assert c.get("/api/history/revenge?date=2021-11-10").json()["games"][0]["player"] == "Alex Roamer"


def test_api_milestones(client, monkeypatch):
    monkeypatch.setitem(pl.MILESTONES, "PTS", [150, 200])
    r = client.get("/api/history/milestones/watch?stat=PTS&within_games=40").json()
    ids = {p["person_id"]: p for p in r["players"]}
    assert ids[1]["next_milestone"] == 150 and ids[1]["remaining"] == 10 and ids[1]["games_needed"] == 1       # son sezon ort 26.67... ≥ 10
    assert 2 in ids and ids[2]["next_milestone"] == 150
    far = client.get("/api/history/milestones/watch?stat=PTS&within_games=1").json()["players"]
    assert all(p["games_needed"] <= 1 for p in far)
    a = client.get("/api/history/milestones/alltime?stat=PTS&limit=5").json()["players"]
    assert a[0]["player"] == "Alex Roamer" and a[0]["rank"] == 1 and a[0]["active"] is True
    assert client.get("/api/history/milestones/watch?stat=XYZ").status_code == 422
