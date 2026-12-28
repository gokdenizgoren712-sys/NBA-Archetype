# -*- coding: utf-8 -*-
"""POTM görünmüyordu: arayüz yalnız FotMob kadrosundan (lineups) oyuncu seçiyor,
basketbol/içe aktarılan maçlarda kadro olmadığı için seçici hiç açılmıyor ve
sebep söylenmiyordu. API artık `players_state` ile durumu açıkça bildirir:
  lineup  -> doğrulanmış kadro (oynayanlar oy verilebilir)
  roster  -> kadro yok ama sezon kadrosu var (oy verilebilir, "players" listesi)
  none    -> hiç oyuncu yok (arayüz sebebi açıklar)
"""
import tempfile
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import api.db as DB
from api import rankit as RK
from api.auth import get_optional_user


@pytest.fixture()
def db(monkeypatch):
    path = Path(tempfile.mkdtemp(prefix="rankit_potm_")) / "t.db"
    monkeypatch.setattr(DB, "DB_PATH", path)
    DB.init_db()
    with DB.get_conn() as c:
        c.execute("INSERT INTO users(id,email,username,hashed_password) VALUES(1,'v@t','viewer','x')")
        c.execute("INSERT INTO rankit_competitions(id,sport,name,season) VALUES(1,'Basketball','NBA','2026-27')")
        c.execute("""INSERT INTO rankit_teams(id,sport,name,short_name) VALUES
            (1,'Basketball','Houston Rockets','HOU'),(2,'Basketball','San Antonio Spurs','SAS')""")
        c.execute("INSERT INTO rankit_players(id,sport,team_id,name) VALUES(1,'Basketball',1,'Tracy McGrady')")
        for mid in (1, 2, 3):
            c.execute("""INSERT INTO rankit_matches(id,sport,competition_id,season,starts_at,status,
                home_team_id,away_team_id,home_score,away_score,provider,provider_match_id)
                VALUES(?,'Basketball',1,'2026-27','2026-01-0'||?||'T12:00:00Z','finished',1,2,81,80,'manual',?)""",
                      (mid, mid, f"m{mid}"))
        c.execute("INSERT INTO rankit_match_players(match_id,player_id,team_id) VALUES(2,1,1)")
        c.execute("""INSERT INTO rankit_match_lineups(match_id,team_id,side) VALUES(3,1,'home')""")
        c.execute("""INSERT INTO rankit_match_lineup_players(match_id,team_id,name,role,ord,player_id)
                     VALUES(3,1,'Tracy McGrady','start',0,1)""")
    return path


def get(mid):
    app = FastAPI()
    app.include_router(RK.router)
    app.dependency_overrides[get_optional_user] = lambda: {"sub": "1"}
    return TestClient(app).get(f"/api/rankit/matches/{mid}").json()


def test_no_players_at_all_is_reported_as_none(db):
    assert get(1)["players_state"] == "none"


def test_season_roster_only_is_reported_as_roster(db):
    m = get(2)
    assert m["players_state"] == "roster" and [p["id"] for p in m["players"]] == [1]


def test_confirmed_lineup_is_reported_as_lineup(db):
    assert get(3)["players_state"] == "lineup"
