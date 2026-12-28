# -*- coding: utf-8 -*-
"""Takım / oyuncu sayfası geçmiş maçları göstermeli.

Hata: `ORDER BY m.starts_at DESC LIMIT 30` sezon fikstürü ileriye doğru uzadığı
için ilk 30 satırı OYNANMAMIŞ maçlarla dolduruyordu; oynanmış maçlar listeye hiç
giremiyordu. Doğru: "son oynananlar" (finished, yeniden eskiye) ve "sıradakiler"
(upcoming/live, yakından uzağa) AYRI listeler.
"""
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import api.db as DB
from api import rankit as RK
from api import rankit_rank
from api.auth import get_optional_user

NOW = datetime.now(timezone.utc).replace(microsecond=0, tzinfo=None)


def stamp(days):
    return (NOW + timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


@pytest.fixture()
def db(monkeypatch):
    path = Path(tempfile.mkdtemp(prefix="rankit_history_")) / "t.db"
    monkeypatch.setattr(DB, "DB_PATH", path)
    DB.init_db()
    with DB.get_conn() as c:
        c.execute("INSERT INTO users(id,email,username,hashed_password) VALUES(1,'v@t','viewer','x')")
        c.execute("INSERT INTO rankit_competitions(id,sport,name,season) VALUES(1,'Basketball','NBA','2026-27')")
        c.execute("""INSERT INTO rankit_teams(id,sport,name,short_name) VALUES
            (1,'Basketball','Houston Rockets','HOU'),(2,'Basketball','San Antonio Spurs','SAS')""")
        c.execute("INSERT INTO rankit_players(id,sport,team_id,name) VALUES(1,'Basketball',1,'Alperen Sengun')")
        # 12 oynanmış maç (geçmiş), 60 oynanmamış maç (gelecek): bir NBA sezonu böyle görünür.
        rows = []
        for i in range(12):
            rows.append((stamp(-2 * (i + 1)), "finished", 100 + i, 90))
        for i in range(60):
            rows.append((stamp(2 * (i + 1)), "upcoming", None, None))
        rows.append((stamp(-0.02), "live", 50, 48))
        for n, (starts, status, hs, as_) in enumerate(rows, start=1):
            home, away = (1, 2) if n % 2 else (2, 1)
            c.execute("""INSERT INTO rankit_matches(id,sport,competition_id,season,starts_at,status,
                         home_team_id,away_team_id,home_score,away_score,provider,provider_match_id)
                         VALUES(?,'Basketball',1,'2026-27',?,?,?,?,?,?,'nba',?)""",
                      (n, starts, status, home, away, hs, as_, f"g{n}"))
            c.execute("INSERT INTO rankit_match_players(match_id,player_id,team_id) VALUES(?,?,1)", (n, 1))
        rankit_rank.seed_rules(c)
    return path


def client():
    app = FastAPI()
    app.include_router(RK.router)
    app.dependency_overrides[get_optional_user] = lambda: {"sub": "1"}
    return TestClient(app)


def test_team_page_lists_played_matches_most_recent_first(db):
    page = client().get("/api/rankit/teams/1").json()
    played = page["matches"]
    assert len(played) == 12                                    # hepsi oynanmış, hiçbiri eksik değil
    assert {m["status"] for m in played} == {"finished"}
    stamps = [m["starts_at"] for m in played]
    assert stamps == sorted(stamps, reverse=True)               # en yeni en üstte


def test_team_page_lists_upcoming_separately_nearest_first_live_first(db):
    page = client().get("/api/rankit/teams/1").json()
    upcoming = page["upcoming_matches"]
    assert upcoming[0]["status"] == "live"                      # canlı maç sıranın başında
    assert {m["status"] for m in upcoming[1:]} == {"upcoming"}
    stamps = [m["starts_at"] for m in upcoming]
    assert stamps == sorted(stamps)                             # yakından uzağa
    assert len(upcoming) == 30                                  # sınırlı, tüm sezon değil
    assert page["next"]["id"] == upcoming[0]["id"]              # "next" ile tutarlı


def test_played_matches_are_not_crowded_out_by_the_future(db):
    # Eski davranış: DESC LIMIT 30 -> 30 gelecek maç, 0 oynanmış. Bu durumda tam bu.
    page = client().get("/api/rankit/teams/1").json()
    assert any(m["status"] == "finished" for m in page["matches"])


def test_player_page_has_the_same_split(db):
    page = client().get("/api/rankit/players/1").json()
    assert len(page["matches"]) == 12 and {m["status"] for m in page["matches"]} == {"finished"}
    assert page["upcoming_matches"] and page["upcoming_matches"][0]["status"] == "live"


def test_search_by_team_name_returns_recent_played_matches_too(db):
    found = client().get("/api/rankit/search", params={"q": "Rockets", "kind": "Matches"}).json()["matches"]
    assert any(m["status"] == "finished" for m in found)
    assert any(m["status"] in ("upcoming", "live") for m in found)


def test_search_can_be_limited_to_played_matches(db):
    found = client().get("/api/rankit/search", params={"q": "Rockets", "kind": "Matches", "status": "finished"}).json()
    assert {m["status"] for m in found["matches"]} == {"finished"} and found["matches"]


# Web "All {takım} matches" -> /search?match_sort=hottest. Isı yalnızca 20+ puanlı maçlarda
# dolu, hepsi NULL iken eşitlik `starts_at DESC` ile bozuluyordu: en UZAK gelecek maçlar
# başa geçip LIMIT 21'i dolduruyor, oynanmış maç listeye hiç girmiyordu.
def test_hottest_search_by_team_name_still_shows_played_matches(db):
    found = client().get("/api/rankit/search", params={"q": "Rockets", "kind": "Matches",
                                                         "match_sort": "hottest"}).json()["matches"]
    assert len(found) == 20                                    # bölüm başına 20 (21. satır "truncated" bayrağı için)
    played = [m for m in found if m["status"] == "finished"]
    assert len(played) >= 8                                    # geçmiş maçlar listede
    soonest = min(m["starts_at"] for m in found if m["status"] == "upcoming")
    assert soonest <= stamp(5)                                 # en yakın sıradaki de var, en uzak değil


def test_hottest_still_puts_rated_matches_first(db):
    # 20 farklı kullanıcı puan verince maç "sıcak" olur (esik: MIN_COMMUNITY_RATINGS).
    with DB.get_conn() as c:
        for uid in range(10, 30):
            c.execute("INSERT INTO users(id,email,username,hashed_password) VALUES(?,?,?,'x')",
                      (uid, f"u{uid}@t", f"u{uid}"))
            c.execute("""INSERT INTO rankit_diary_entries(user_id,match_id,watched_date,rating)
                         VALUES(?,?,?,?)""", (uid, 12, "2026-01-01", 5.0))
    found = client().get("/api/rankit/search", params={"q": "Rockets", "kind": "Matches",
                                                         "match_sort": "hottest"}).json()["matches"]
    assert found[0]["id"] == 12
