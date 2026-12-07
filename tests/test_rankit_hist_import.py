# -*- coding: utf-8 -*-
"""Tarihsel NBA maçlarının toplu aktarımı (api/rankit_hist_import.py)."""
import tempfile
from pathlib import Path

import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import api.db as DB
from api import rankit as RK
from api import rankit_hist_import as HI
from api import rankit_rank
from api.auth import get_optional_user


def games(rows):
    return pd.DataFrame(rows, columns=["GAME_ID", "GAME_DATE", "TEAM_ABBREVIATION", "OPP_ABBREVIATION",
                                       "PTS", "OPP_PTS", "SEASON"]).assign(IS_HOME=True, WL="W")


ROWS = [
    ("0020400273", "2004-12-09", "HOU", "SAS", 81, 80, "2004-05"),      # T-Mac maçı
    ("0020400300", "2004-12-12", "SEA", "HOU", 90, 88, "2004-05"),      # dönemin adı: Seattle
    ("0021000100", "2010-11-20", "CHA", "PHO", 99, 95, "2010-11"),      # Bobcats, PHO=PHX
    ("0021900100", "2019-11-20", "CHA", "OKC", 100, 98, "2019-20"),     # bugünkü Hornets
]
ROSTER = pd.DataFrame([
    ("Tracy McGrady", "HOU", "2004-05", 78.0, 40.8), ("Yao Ming", "HOU", "2004-05", 82.0, 33.0),
    ("Bench Guy", "HOU", "2004-05", 3.0, 2.0),                      # eşik altı
    ("Tim Duncan", "SAS", "2004-05", 66.0, 31.3), ("Two Team", "2TM", "2004-05", 60.0, 20.0),
    ("Ray Allen", "SEA", "2004-05", 78.0, 36.0),
], columns=["PLAYER_NAME", "TEAM_ABBREVIATION", "SEASON", "GP", "MIN"])


@pytest.fixture()
def db(monkeypatch):
    path = Path(tempfile.mkdtemp(prefix="rankit_hist_")) / "t.db"
    monkeypatch.setattr(DB, "DB_PATH", path)
    DB.init_db()
    with DB.get_conn() as c:
        c.execute("INSERT INTO users(id,email,username,hashed_password) VALUES(1,'v@t','viewer','x')")
        # katalog senkronunun zaten yarattığı bugünkü takım
        c.execute("INSERT INTO rankit_teams(id,sport,name,short_name) VALUES(1,'Basketball','Houston Rockets','HOU')")
        rankit_rank.seed_rules(c)
    return path


def _run(rows, roster):
    g = games(rows)
    out = {"matches": 0, "skipped": 0, "roster": 0}
    for season in sorted(g["SEASON"].unique()):
        with DB.get_conn() as c:
            res = HI.import_season(c, season, g[g["SEASON"] == season], roster[roster["SEASON"] == season])
        for k in out:
            out[k] += res[k]
    return out


def client():
    app = FastAPI()
    app.include_router(RK.router)
    app.dependency_overrides[get_optional_user] = lambda: {"sub": "1"}
    return TestClient(app)


def q(sql, *a):
    with DB.get_conn() as c:
        return [dict(r) for r in c.execute(sql, a)]


def test_matches_are_finished_date_only_and_rerun_makes_no_duplicates(db):
    first = _run(ROWS, ROSTER)
    assert first["matches"] == 4
    again = _run(ROWS, ROSTER)
    assert q("SELECT COUNT(*) n FROM rankit_matches")[0]["n"] == 4        # kopya yok
    m = q("SELECT * FROM rankit_matches WHERE provider_match_id='0020400273'")[0]
    assert (m["provider"], m["status"], m["date_only"], m["stage"]) == ("nba_hist", "finished", 1, "Regular Season")
    assert m["starts_at"] == "2004-12-09T12:00:00Z" and (m["home_score"], m["away_score"]) == (81, 80)
    assert again["matches"] == 4                                           # güncelleme, ikinci satır değil


def test_current_teams_reuse_existing_rows_and_era_names_link_to_franchise(db):
    _run(ROWS, ROSTER)
    assert q("SELECT COUNT(*) n FROM rankit_teams WHERE name='Houston Rockets'")[0]["n"] == 1
    m = q("SELECT home_team_id FROM rankit_matches WHERE provider_match_id='0020400273'")[0]
    assert m["home_team_id"] == 1                                          # mevcut Rockets satırı
    sea = q("SELECT * FROM rankit_teams WHERE name='Seattle SuperSonics'")[0]
    okc = q("SELECT * FROM rankit_teams WHERE name='Oklahoma City Thunder'")[0]
    assert sea["franchise_id"] == okc["id"] and okc["franchise_id"] is None
    names = {r["name"] for r in q("SELECT name FROM rankit_teams")}
    assert "Charlotte Bobcats" in names and "Phoenix Suns" in names       # 2010 CHA, PHO -> PHX
    bobcats = q("SELECT home_team_id h FROM rankit_matches WHERE provider_match_id='0021000100'")[0]["h"]
    hornets = q("SELECT home_team_id h FROM rankit_matches WHERE provider_match_id='0021900100'")[0]["h"]
    assert bobcats != hornets                                              # 2010 Bobcats, 2019 Hornets


def test_matches_the_catalog_already_wrote_are_skipped(db):
    with DB.get_conn() as c:
        c.execute("INSERT INTO rankit_competitions(id,sport,name,season) VALUES(9,'Basketball','NBA','2004-05')")
        c.execute("INSERT INTO rankit_teams(id,sport,name,short_name) VALUES(2,'Basketball','San Antonio Spurs','SAS')")
        # katalog aynı GAME_ID'yi 'nba' olarak yazmış
        c.execute("""INSERT INTO rankit_matches(sport,competition_id,season,starts_at,status,home_team_id,away_team_id,
                     provider,provider_match_id) VALUES('Basketball',9,'2004-05','2004-12-09T00:00:00Z','finished',1,2,'nba','0020400273')""")
        # ve başka bir maçı farklı kimlikle ama aynı takımlar + gün
        c.execute("""INSERT INTO rankit_matches(sport,competition_id,season,starts_at,status,home_team_id,away_team_id,
                     provider,provider_match_id) VALUES('Basketball',9,'2004-05','2004-12-10T01:00:00Z','finished',2,1,'nba','x')""")
    res = _run([ROWS[0], ("0020400999", "2004-12-09", "SAS", "HOU", 90, 80, "2004-05")], ROSTER)
    assert res["matches"] == 0 and res["skipped"] == 2
    assert q("SELECT COUNT(*) n FROM rankit_matches WHERE provider='nba_hist'")[0]["n"] == 0


def test_season_roster_has_thresholds_and_players_are_teamless(db):
    _run(ROWS, ROSTER)
    names = {r["name"] for r in q("""SELECT p.name FROM rankit_season_rosters r JOIN rankit_players p ON p.id=r.player_id""")}
    assert names == {"Tracy McGrady", "Yao Ming", "Tim Duncan", "Ray Allen"}   # eşik altı ve 2TM yok
    assert all(r["team_id"] is None for r in q("SELECT team_id FROM rankit_players"))
    assert _run(ROWS, ROSTER)["roster"] == 4                                  # tekrar: kopya satır yok
    assert q("SELECT COUNT(*) n FROM rankit_season_rosters")[0]["n"] == 4


def test_match_page_offers_the_season_roster_and_potm_works(db):
    _run(ROWS, ROSTER)
    c = client()
    mid = q("SELECT id FROM rankit_matches WHERE provider_match_id='0020400273'")[0]["id"]
    page = c.get(f"/api/rankit/matches/{mid}").json()
    assert page["players_state"] == "roster" and page["date_only"] is True
    assert {p["name"] for p in page["players"]} == {"Tracy McGrady", "Yao Ming", "Tim Duncan"}
    tmac = next(p["id"] for p in page["players"] if p["name"] == "Tracy McGrady")
    assert c.post(f"/api/rankit/matches/{mid}/potm", json={"player_id": tmac}).status_code == 403  # önce puan
    with DB.get_conn() as cx:
        cx.execute("INSERT INTO rankit_diary_entries(user_id,match_id,watched_date,rating) VALUES(1,?,'2026-12-10',4.5)", (mid,))
    assert c.post(f"/api/rankit/matches/{mid}/potm", json={"player_id": tmac}).status_code == 200
    ray = q("SELECT id FROM rankit_players WHERE name='Ray Allen'")[0]["id"]   # Seattle'dan: bu maçta yok
    assert c.post(f"/api/rankit/matches/{mid}/potm", json={"player_id": ray}).status_code == 422


def test_search_finds_the_game_with_team_names_and_a_year(db):
    _run(ROWS, ROSTER)
    c = client()
    found = c.get("/api/rankit/search", params={"q": "Rockets Spurs 2004", "kind": "Matches"}).json()["matches"]
    assert [m["home"]["name"] if "home" in m else m.get("home_name") for m in found] == ["Houston Rockets"]
    assert c.get("/api/rankit/search", params={"q": "Rockets Spurs 1999", "kind": "Matches"}).json()["matches"] == []
    one = c.get("/api/rankit/search", params={"q": "Rockets", "kind": "Matches"}).json()["matches"]
    assert len(one) == 2                                                       # tek sözcük eskisi gibi


def test_team_page_covers_the_whole_franchise_and_filters_by_season(db):
    _run(ROWS, ROSTER)
    c = client()
    sea = q("SELECT id FROM rankit_teams WHERE name='Seattle SuperSonics'")[0]["id"]
    okc = q("SELECT id FROM rankit_teams WHERE name='Oklahoma City Thunder'")[0]["id"]
    for tid in (sea, okc):
        page = c.get(f"/api/rankit/teams/{tid}").json()
        # SEA maçı + 2019 OKC deplasmanı: iki satır da iki sayfada
        assert {m["id"] for m in page["matches"]} == {r["id"] for r in q(
            "SELECT id FROM rankit_matches WHERE provider_match_id IN ('0020400300','0021900100')")}
        assert page["seasons"] == ["2019-20", "2004-05"]
    one = c.get(f"/api/rankit/teams/{okc}", params={"season": "2004-05"}).json()
    assert [m["season"] for m in one["matches"]] == ["2004-05"] and one["selected_season"] == "2004-05"


def test_parquet_files_in_the_repo_import_cleanly_on_a_small_slice(db):
    if not HI.GAMES_FILE.exists():
        pytest.skip("data file not present")
    res = HI.run_import(seasons=["2004-05"])
    assert res["matches"] > 1000 and res["roster"] > 200
    assert q("SELECT COUNT(*) n FROM rankit_matches WHERE provider_match_id='0020400273'")[0]["n"] == 1
    assert HI.run_import(seasons=["2004-05"])["matches"] == res["matches"]
    assert q("SELECT COUNT(*) n FROM rankit_matches")[0]["n"] == res["matches"]


def test_playoff_file_is_optional_and_imports_with_stage(db, tmp_path):
    regular, po = tmp_path / "reg.parquet", tmp_path / "po.parquet"
    games(ROWS).drop(columns=[]).to_parquet(regular)
    games([("0040400101", "2005-04-23", "HOU", "DAL", 101, 99, "2004-05")]).to_parquet(po)
    none = tmp_path / "missing.parquet"
    assert HI.run_import(regular, none, playoffs_file=none)["matches"] == 4          # dosya yok: sessizce atlanır
    assert q("SELECT COUNT(*) n FROM rankit_matches WHERE stage='Playoffs'")[0]["n"] == 0
    res = HI.run_import(regular, none, playoffs_file=po)
    assert q("SELECT COUNT(*) n FROM rankit_matches")[0]["n"] == 5
    m = q("SELECT stage,date_only,provider FROM rankit_matches WHERE provider_match_id='0040400101'")[0]
    assert (m["stage"], m["date_only"], m["provider"]) == ("Playoffs", 1, "nba_hist")
    assert res["seasons"] == 3                                                         # playoff geçişi sezon saymaz
    HI.run_import(regular, none, playoffs_file=po)
    assert q("SELECT COUNT(*) n FROM rankit_matches")[0]["n"] == 5                     # idempotent


def test_search_year_matches_the_play_year_and_the_season_spelling(db):
    # 2004-05 sezonunun nisan 2005'te oynanan maçı: insanlar maçın yılını yazar
    rows = ROWS + [("0020400900", "2005-04-10", "SAS", "SEA", 95, 90, "2004-05")]
    _run(rows, ROSTER)
    c = client()

    def ids(q_):
        found = c.get("/api/rankit/search", params={"q": q_, "kind": "Matches"}).json()["matches"]
        return {m["id"] for m in found}
    apr = q("SELECT id FROM rankit_matches WHERE provider_match_id='0020400900'")[0]["id"]
    dec = q("SELECT id FROM rankit_matches WHERE provider_match_id='0020400300'")[0]["id"]
    assert apr in ids("Spurs Seattle 2005")                 # oynandığı yıl
    assert apr in ids("Spurs Seattle 2004")                 # sezonun başladığı yıl
    assert apr in ids("Spurs Seattle 2004-05")              # sezon yazımı
    assert dec not in ids("Seattle Rockets 2005")           # aralık 2004 maçı 2005'e uymaz...
    assert dec in ids("Seattle Rockets 2004")               # ...2004'e uyar
    assert ids("Spurs Seattle 1999") == set()
