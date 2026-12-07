# -*- coding: utf-8 -*-
"""Tek maç import (admin): katalog kapsamı dışı eski maçlar için kalıcı yol.

Gerçek senaryo: 9 Aralık 2004 Rockets 81-80 Spurs (Throwback Thursday #01).
Kritik kural: provider NULL kalan maç, senkronlu katalog varken /search'te
görünmez. Ağ yok; Sofascore sahte bir `get` fonksiyonu.
"""
import tempfile
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import api.db as DB
from api import rankit as RK
from api import rankit_import as RI
from api import rankit_rank
from api.auth import get_optional_user, require_admin

TMAC = {
    "sport": "Basketball", "competition": "NBA",
    "home_team": "Houston Rockets", "away_team": "San Antonio Spurs",
    "home_score": 81, "away_score": 80, "local_date": "2004-12-09",
    "venue": "Toyota Center, Houston",
    "lineup": {"home": [{"name": "Tracy McGrady", "shirt_no": 1}, "Yao Ming"],
               "away": [{"name": "Tim Duncan", "shirt_no": 21}, "Manu Ginobili"]},
}


@pytest.fixture()
def db(monkeypatch):
    path = Path(tempfile.mkdtemp(prefix="rankit_import_")) / "t.db"
    monkeypatch.setattr(DB, "DB_PATH", path)
    DB.init_db()
    with DB.get_conn() as c:
        c.execute("INSERT INTO users(id,email,username,hashed_password) VALUES(1,'v@t','viewer','x')")
        # Senkronlu katalog VAR (NBA 2025-26): provider IS NOT NULL süzgeci devrede.
        c.execute("INSERT INTO rankit_competitions(id,sport,name,season) VALUES(1,'Basketball','NBA','2025-26')")
        c.execute("""INSERT INTO rankit_teams(id,sport,name,short_name) VALUES
            (1,'Basketball','Houston Rockets','HOU'),(2,'Basketball','San Antonio Spurs','SAS'),
            (3,'Basketball','Boston Celtics','BOS')""")
        c.execute("""INSERT INTO rankit_matches(id,sport,competition_id,season,starts_at,status,
                     home_team_id,away_team_id,home_score,away_score,provider,provider_match_id)
                     VALUES(1,'Basketball',1,'2025-26','2025-12-01T01:00:00Z','finished',1,3,100,90,'nba','0022500001')""")
        rankit_rank.seed_rules(c)
    return path


def client(admin=True):
    app = FastAPI()
    app.include_router(RK.router)
    app.dependency_overrides[get_optional_user] = lambda: {"sub": "1"}
    if admin:
        app.dependency_overrides[require_admin] = lambda: {"sub": "1", "role": "admin"}
    return TestClient(app)


def post(body, api=None, **extra):
    return (api or client()).post("/api/rankit/admin/import-match", json={**body, **extra})


# ── Yetki ────────────────────────────────────────────────────────────────────

def test_import_requires_admin(db):
    # require_admin gerçek haliyle: get_current_user oturum ister.
    response = client(admin=False).post("/api/rankit/admin/import-match", json=TMAC)
    assert response.status_code in (401, 403)
    with DB.get_conn() as c:
        assert c.execute("SELECT COUNT(*) FROM rankit_matches").fetchone()[0] == 1


# ── T-Mac maçı: her yüzeyde görünür ──────────────────────────────────────────

def test_old_match_is_searchable_with_a_synced_catalog(db):
    result = post(TMAC)
    assert result.status_code == 200, result.text
    body = result.json()
    assert body["provider"] == "manual" and body["season"] == "2004-05"
    assert body["new_teams"] == []                       # var olan satırlara eşlendi
    api = client()
    for term in ("Rockets", "Spurs", "Houston", "NBA"):
        found = api.get("/api/rankit/search", params={"q": term, "kind": "Matches"}).json()["matches"]
        assert body["match_id"] in [m["id"] for m in found], term
    rank_a_match = api.get("/api/rankit/search", params={"q": "Spurs", "kind": "Matches", "status": "finished"}).json()
    assert body["match_id"] in [m["id"] for m in rank_a_match["matches"]]


def test_match_page_carries_score_venue_and_date_only(db):
    match_id = post(TMAC).json()["match_id"]
    page = client().get(f"/api/rankit/matches/{match_id}").json()
    assert page["status"] == "finished" and page["home_score"] == 81 and page["away_score"] == 80
    assert page["home"]["name"] == "Houston Rockets" and page["away"]["name"] == "San Antonio Spurs"
    assert page["summary"] == "Toyota Center, Houston"
    assert page["date_only"] is True
    assert page["starts_at"] == "2004-12-09T12:00:00Z"


def test_rating_then_potm_opens_for_listed_players(db):
    match_id = post(TMAC).json()["match_id"]
    api = client()
    page = api.get(f"/api/rankit/matches/{match_id}").json()
    lineups = {l["side"]: l for l in page["lineups"]}
    mcgrady = next(p for p in lineups["home"]["starters"] if p["name"] == "Tracy McGrady")
    assert mcgrady["played"] is True and mcgrady["player_id"]
    # Puansız POTM kapalı (tasarım gereği), puandan sonra açılır.
    assert api.post(f"/api/rankit/matches/{match_id}/potm", json={"player_id": mcgrady["player_id"]}).status_code == 403
    assert api.post("/api/rankit/diary", json={"match_id": match_id, "rating": 5}).status_code == 200
    assert api.post(f"/api/rankit/matches/{match_id}/potm", json={"player_id": mcgrady["player_id"]}).status_code == 200
    stranger = api.post(f"/api/rankit/matches/{match_id}/potm", json={"player_id": 99999})
    assert stranger.status_code == 422


def test_reimport_updates_instead_of_duplicating(db):
    first = post(TMAC).json()
    second = post({**TMAC, "home_score": 82, "venue": "Toyota Center"}).json()
    assert first["match_id"] == second["match_id"]
    with DB.get_conn() as c:
        assert c.execute("SELECT COUNT(*) FROM rankit_matches WHERE provider='manual'").fetchone()[0] == 1
        row = c.execute("SELECT home_score,summary FROM rankit_matches WHERE id=?", (first["match_id"],)).fetchone()
        assert (row["home_score"], row["summary"]) == (82, "Toyota Center")
        assert c.execute("SELECT COUNT(*) FROM rankit_match_lineup_players WHERE match_id=?",
                         (first["match_id"],)).fetchone()[0] == 4          # kadro kopyalanmadı


def test_unknown_team_creates_a_row_and_roster_is_optional(db):
    result = post({**TMAC, "home_team": "Seattle SuperSonics", "lineup": None}).json()
    assert result["new_teams"] == ["Seattle SuperSonics"]
    assert result["potm_opens"] is False
    assert client().get(f"/api/rankit/matches/{result['match_id']}").json().get("lineups") in (None, [])


# ── Tarih: saat dilimi kayması ───────────────────────────────────────────────

def test_date_only_shows_the_arena_day_in_every_timezone(db):
    result = post(TMAC).json()
    assert set(result["displays_as"].values()) == {"9 Dec 2004"}      # Houston, New York, İstanbul


def test_local_time_is_converted_with_its_timezone(db):
    # 19:30 CST (UTC-6) = ertesi gün 01:30 UTC
    result = post({**TMAC, "local_time": "19:30", "timezone": "America/Chicago"}).json()
    assert result["starts_at"] == "2004-12-10T01:30:00Z" and result["date_only"] is False
    assert result["season"] == "2004-05"
    assert result["displays_as"]["Houston"].startswith("9 Dec 2004")
    assert result["displays_as"]["Istanbul"].startswith("10 Dec 2004")   # gerçek saat: İstanbul'da ertesi gün


def test_local_time_without_timezone_is_rejected(db):
    response = post({**TMAC, "local_time": "19:30"})
    assert response.status_code == 422 and "timezone" in response.json()["detail"]


def test_season_boundary_follows_the_catalog_window():
    assert RI.season_for("Basketball", "2004-12-09T12:00:00Z") == "2004-05"
    assert RI.season_for("Basketball", "2005-06-30T12:00:00Z") == "2004-05"
    assert RI.season_for("Basketball", "2005-07-01T12:00:00Z") == "2005-06"


# ── Doğrulama ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("patch,needle", [
    ({"home_score": None}, "score"),
    ({"competition": ""}, "competition"),
    ({"away_team": ""}, "team"),
    ({"local_date": "09/12/2004"}, "YYYY-MM-DD"),
])
def test_bad_input_is_rejected_without_writing(db, patch, needle):
    response = post({**TMAC, **patch})
    assert response.status_code == 422 and needle.lower() in response.json()["detail"].lower()
    with DB.get_conn() as c:
        assert c.execute("SELECT COUNT(*) FROM rankit_matches").fetchone()[0] == 1


def test_dry_run_writes_nothing_and_previews(db):
    result = post(TMAC, dry_run=True).json()
    assert result["dry_run"] is True and result["potm_opens"] is True
    assert result["displays_as"]["Istanbul"] == "9 Dec 2004"
    with DB.get_conn() as c:
        assert c.execute("SELECT COUNT(*) FROM rankit_matches").fetchone()[0] == 1
        assert c.execute("SELECT COUNT(*) FROM rankit_competitions WHERE season='2004-05'").fetchone()[0] == 0


# ── Sofascore ────────────────────────────────────────────────────────────────

EVENT = {"event": {
    "id": 777, "startTimestamp": 1102642200,       # 2004-12-10T01:30:00Z
    "status": {"type": "finished"},
    "tournament": {"category": {"name": "USA", "sport": {"slug": "basketball"}},
                   "uniqueTournament": {"name": "NBA"}},
    "homeTeam": {"name": "Houston Rockets", "shortName": "Rockets"},
    "awayTeam": {"name": "San Antonio Spurs", "shortName": "Spurs"},
    "homeScore": {"current": 81}, "awayScore": {"current": 80},
    "venue": {"stadium": {"name": "Toyota Center"}},
}}
LINEUPS = {"home": {"players": [
    {"player": {"name": "Tracy McGrady", "shirtNumber": 1}, "substitute": False},
    {"player": {"name": "DNP Guy"}, "substitute": True, "statistics": {}}]},
    "away": {"players": [{"player": {"name": "Tim Duncan"}, "substitute": False}]}}


def fake_get(path):
    return {"/event/777": EVENT, "/event/777/lineups": LINEUPS}.get(path)


def test_sofascore_event_fills_everything_and_manual_fields_win(db):
    with DB.get_conn() as c:
        result = RI.import_match(c, {"sofascore_event_id": 777, "home_score": 82}, get=fake_get)
    assert result["provider"] == "sofascore" and result["provider_match_id"] == "777"
    assert result["home_score"] == 82 and result["away_score"] == 80      # elle alan üstte
    assert result["starts_at"] == "2004-12-10T01:30:00Z" and result["date_only"] is False
    assert result["lineup_players"] == {"home": 1, "away": 1}             # oynamayan yedek yok
    assert result["season"] == "2004-05"


def test_missing_sofascore_event_asks_for_manual_entry(db):
    with DB.get_conn() as c:
        with pytest.raises(RI.ImportRejected) as err:
            RI.import_match(c, {"sofascore_event_id": 1}, get=lambda path: None)
    assert "manually" in str(err.value)
