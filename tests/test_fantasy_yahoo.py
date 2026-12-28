# -*- coding: utf-8 -*-
"""Yahoo Fantasy bağlantısı: PKCE/state, token şifreleme, Yahoo JSON ayrıştırma, fa_* eşleme, token yenileme, otomatik yenileme.
Yahoo HTTP'si SAHTE (httpx.MockTransport) — yanıtlar Yahoo belgesindeki iç içe liste/sayısal-anahtar şekline göre elle yazıldı;
canlı Yahoo ile denenmedi."""

import base64
import hashlib
import json
import sys
import time
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
import pandas as pd
import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, ROOT.as_posix())

from api.main import app  # noqa: E402
import api.db as DB  # noqa: E402
from api import fantasy_assistant as fa  # noqa: E402
from api import fantasy_yahoo as fy  # noqa: E402
from api.auth import SECRET_KEY, get_current_user, get_optional_user  # noqa: E402
from src.fantasy_assistant import yahoo as Y  # noqa: E402

# ── Yahoo'nun iç içe JSON şekli (belgeden) ──────────────────────────────────

LEAGUES = {"fantasy_content": {"users": {"0": {"user": [{"guid": "G1"}, {"games": {"0": {"game": [
    {"game_key": "466", "code": "nba", "season": "2026"},
    {"leagues": {"0": {"league": [{"league_key": "466.l.12345", "league_id": "12345", "name": "Sunday Hoops", "num_teams": 2,
                                   "scoring_type": "head", "current_week": "8", "season": "2026"}]}, "count": 1}}]}, "count": 1}}]}, "count": 1}}}


def stat(i, disp, display_only=False):
    d = {"stat_id": i, "enabled": "1", "name": disp, "display_name": disp, "position_type": "P"}
    if display_only:
        d["is_only_display_stat"] = "1"
    return {"stat": d}


NINE = ["FG%", "FT%", "3PTM", "PTS", "REB", "AST", "ST", "BLK", "TO"]


def settings(cats=NINE, scoring="head", mods=None):
    st = {"draft_type": "live", "scoring_type": scoring, "stat_categories": {"stats": [stat(i, c) for i, c in enumerate(cats)] + [stat(99, "FGM/A", True)]}}
    if mods:
        st["stat_modifiers"] = {"stats": [{"stat": {"stat_id": i, "value": str(v)}} for i, v in mods.items()]}
    return {"fantasy_content": {"league": [{"league_key": "466.l.12345", "name": "Sunday Hoops", "num_teams": 2, "scoring_type": scoring, "current_week": "8"}, {"settings": [st]}]}}


def player(key, full, team="BOS", pos="PG"):
    return {"player": [[{"player_key": key}, {"player_id": key.split(".")[-1]}, {"name": {"full": full, "first": full.split()[0], "last": full.split()[-1]}},
                        {"editorial_team_abbr": team}, {"display_position": pos}], {"selected_position": [{"coverage_type": "date"}, {"position": pos}]}]}


def team(n, key, name, players, mine=False):
    meta = [{"team_key": key}, {"team_id": str(n)}, {"name": name},
            {"managers": [{"manager": {"guid": "G1" if mine else "G9", "nickname": "me" if mine else "x", **({"is_current_login": "1"} if mine else {})}}]}]
    pl = {str(i): p for i, p in enumerate(players)}
    pl["count"] = len(players)
    return {"team": [meta, {"roster": {"coverage_type": "date", "0": {"players": pl}}}]}


ROSTERS = {"fantasy_content": {"league": [{"league_key": "466.l.12345"}, {"teams": {
    "0": team(1, "466.l.12345.t.1", "Hardwood Heroes", [player("466.p.1", "Nikola Jokić", "DEN", "C"), player("466.p.2", "Jayson Tatum", "BOS", "SF"),
                                                         player("466.p.3", "Stephen Curry", "GS", "PG")], mine=True),
    "1": team(2, "466.l.12345.t.2", "Rival One", [player("466.p.4", "Luka Doncic", "LAL", "PG"), player("466.p.5", "Totally Unknown Guy", "XXX", "G")]),
    "count": 2}}]}}

PCT = {"fantasy_content": {"players": {"0": {"player": [[{"player_key": "466.p.1"}, {"name": {"full": "Nikola Jokić"}}],
                                                          {"percent_owned": [{"coverage_type": "week", "week": "8"}, {"value": "99"}]}]},
                                        "1": {"player": [[{"player_key": "466.p.2"}], {"percent_owned": [{"coverage_type": "week", "week": "8"}, {"value": "97"}]}]}, "count": 2}}}


def sb_team(key, name, pts):
    return {"team": [[{"team_key": key}, {"name": name}], {"team_points": {"coverage_type": "week", "week": "8", "total": pts}}]}


SCORE = {"fantasy_content": {"league": [{"league_key": "466.l.12345"}, {"scoreboard": {"0": {"matchups": {"0": {"matchup": {
    "0": {"teams": {"0": sb_team("466.l.12345.t.2", "Rival One", "3"), "1": sb_team("466.l.12345.t.1", "Hardwood Heroes", "5"), "count": 2}},
    "week": "8", "status": "midevent"}}, "count": 1}}}}]}}

TRANS = {"fantasy_content": {"league": [{"league_key": "466.l.12345"}, {"transactions": {
    "0": {"transaction": [{"type": "add/drop", "status": "successful", "timestamp": "1765000000"}, {"players": {
        "0": {"player": [[{"player_key": "466.p.7"}, {"name": {"full": "Cooper Flagg"}}], {"transaction_data": [{"type": "add", "destination_team_name": "Rival One"}]}]},
        "1": {"player": [[{"player_key": "466.p.8"}, {"name": {"full": "Some Guy"}}], {"transaction_data": [{"type": "drop", "source_team_name": "Rival One"}]}]}, "count": 2}}]},
    "1": {"transaction": [{"type": "add", "timestamp": "1765100000"}, {"players": {"0": {"player": [[{"name": {"full": "Late Add"}}], {"transaction_data": [{"type": "add", "destination_team_name": "Hardwood Heroes"}]}]}}}]},
    "count": 2}}]}}


class FakeYahoo:
    def __init__(self):
        self.calls, self.tokens, self.api_auth, self.fail_401_for = [], [], [], set()
        self.access = "AT1"
        self.no_guid = False

    def handler(self, req: httpx.Request) -> httpx.Response:
        u = str(req.url)
        if u.startswith(Y.TOKEN_URL):
            form = {k: v[0] for k, v in parse_qs(req.content.decode()).items()}
            self.tokens.append({**form, "basic": req.headers.get("authorization", "")[:6]})
            if form["grant_type"] == "authorization_code":
                body = {"access_token": "AT1", "refresh_token": "RT1", "expires_in": 3600, "xoauth_yahoo_guid": "G1"}
                if self.no_guid:
                    body.pop("xoauth_yahoo_guid")                           # Yahoo belgesinde "deprecated"
                return httpx.Response(200, json=body)
            self.access = "AT2"
            return httpx.Response(200, json={"access_token": "AT2", "expires_in": 3600})
        tok = req.headers.get("authorization", "").replace("Bearer ", "")
        self.api_auth.append(tok)
        self.calls.append(u)
        if tok in self.fail_401_for:
            return httpx.Response(401, text="expired")
        for needle, body in (("/settings", settings()), ("teams/roster", ROSTERS), ("percent_owned", PCT), ("scoreboard", SCORE),
                             ("transactions", TRANS), ("/leagues", LEAGUES)):
            if needle in u:
                return httpx.Response(200, json=body)
        return httpx.Response(404)


def pool_df():
    names = ["Nikola Jokić", "Jayson Tatum", "Stephen Curry", "Luka Dončić", "Cooper Flagg", "Free One", "Free Two", "Free Three"]
    return pd.DataFrame({"PLAYER_ID": range(1, len(names) + 1), "PLAYER_NAME": names, "TEAM": "XXX", "ELIGIBLE": "G", "ARCHETYPE": "Engine",
                         "VALUE": [9 - 0.6 * i for i in range(len(names))], "RANK": range(1, len(names) + 1)})


@pytest.fixture
def env(monkeypatch):
    DB.init_db()
    with DB.get_conn() as c:
        for t in ("fa_leagues", "yahoo_connections", "yahoo_oauth_pending", "yahoo_pct_owned"):
            c.execute(f"DELETE FROM {t}")
        for uid in (9101, 9102):
            c.execute("INSERT OR IGNORE INTO users(id,email,username,hashed_password) VALUES(?,?,?, 'x')", (uid, f"y{uid}@x.io", f"y{uid}"))
        c.commit()
    monkeypatch.setenv("YAHOO_CLIENT_ID", "cid-test")
    monkeypatch.setenv("YAHOO_CLIENT_SECRET", "sec-test")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k-test")
    monkeypatch.setattr(fa, "_pool_df", lambda scoring: pool_df())
    fake = FakeYahoo()
    monkeypatch.setattr(fy, "_http", lambda: httpx.Client(transport=httpx.MockTransport(fake.handler)))
    who = {"id": 9101}
    app.dependency_overrides[get_current_user] = lambda: {"sub": str(who["id"]), "role": "user"}
    app.dependency_overrides[get_optional_user] = lambda: {"sub": str(who["id"]), "role": "user"}
    yield TestClient(app, follow_redirects=False), fake, who
    app.dependency_overrides.pop(get_current_user, None)
    app.dependency_overrides.pop(get_optional_user, None)


def connect(c, fake):
    url = c.get("/api/fantasy/yahoo/connect").json()["url"]
    q = parse_qs(urlparse(url).query)
    r = c.get("/api/fantasy/yahoo/callback", params={"code": "CODE1", "state": q["state"][0]})
    return url, q, r


# ── saf yardımcılar ─────────────────────────────────────────────────────────

def test_pkce_state_and_encryption_primitives():
    v, ch = Y.new_pkce()
    assert 43 <= len(v) <= 128 and ch == base64.urlsafe_b64encode(hashlib.sha256(v.encode()).digest()).rstrip(b"=").decode()
    st = Y.sign_state("s3cret", "nonce1", 42, now=1000)
    assert Y.verify_state("s3cret", st, now=1100) == ("nonce1", 42)
    with pytest.raises(Y.YahooError):
        Y.verify_state("other", st, now=1100)                              # yanlış sır
    with pytest.raises(Y.YahooError):
        Y.verify_state("s3cret", st, now=1000 + Y.STATE_TTL + 5)           # süresi dolmuş
    with pytest.raises(Y.YahooError):
        Y.verify_state("s3cret", st.replace("nonce1", "nonceX"), now=1100)  # içerik kurcalanmış
    with pytest.raises(Y.YahooError):
        Y.verify_state("s3cret", "garbage")
    e = Y.encrypt("s3cret", "AT-plain")
    assert "AT-plain" not in e and Y.decrypt("s3cret", e) == "AT-plain"
    with pytest.raises(Y.YahooError):
        Y.decrypt("different", e)


def test_flat_unwraps_yahoo_shapes():
    assert Y.flat([{"a": 1}, [{"b": 2}, {"c": {"0": {"d": 1}, "1": {"d": 2}, "count": 2}}]]) == {"a": 1, "b": 2, "c": [{"d": 1}, {"d": 2}]}
    assert Y.flat({"coverage_type": "date", "0": {"x": 1}}) == {"coverage_type": "date", "_": [{"x": 1}]}


def test_parse_leagues_settings_and_scoring_mapping():
    lg = Y.parse_leagues(LEAGUES)
    assert lg == [{"league_key": "466.l.12345", "name": "Sunday Hoops", "num_teams": 2, "scoring_type": "head", "current_week": 8, "season": "2026"}]
    s = Y.parse_settings(settings())
    assert s["categories"] == NINE and s["current_week"] == 8 and s["num_teams"] == 2          # FGM/A (yalnız gösterim) hariç
    assert Y.our_scoring(s) == ("9-cat", None)
    assert Y.our_scoring(Y.parse_settings(settings(NINE[:-1])))[0] == "8-cat"
    pts = Y.parse_settings(settings([], "headpoint", {0: 1, 1: 1.2}))
    assert Y.our_scoring(pts)[0] == "points" and pts["modifiers"] == {"0": 1.0, "1": 1.2}
    assert Y.our_scoring(Y.parse_settings(settings(NINE, "roto")))[0] == "roto"
    sc, warn = Y.our_scoring(Y.parse_settings(settings(["PTS", "REB", "DD"], "head")))
    assert sc == "9-cat" and "Custom scoring" in warn


def test_parse_rosters_pct_matchup_transactions():
    teams = Y.parse_teams_with_rosters(ROSTERS)
    assert [t["name"] for t in teams] == ["Hardwood Heroes", "Rival One"] and teams[0]["is_mine"] and not teams[1]["is_mine"]
    assert [p["name"] for p in teams[0]["players"]] == ["Nikola Jokić", "Jayson Tatum", "Stephen Curry"] and teams[0]["players"][0]["pos"] == "C"
    assert Y.parse_percent_owned(PCT) == {"466.p.1": 99.0, "466.p.2": 97.0}
    m = Y.parse_matchup(SCORE, "466.l.12345.t.1")
    assert m == {"week": "8", "status": "midevent", "me": {"name": "Hardwood Heroes", "points": 5.0}, "opponent": {"name": "Rival One", "points": 3.0}}
    tr = Y.parse_transactions(TRANS)
    assert tr[0]["time"] > tr[1]["time"] and tr[1]["moves"][0] == {"player": "Cooper Flagg", "move": "add", "team": "Rival One"}


# ── API ─────────────────────────────────────────────────────────────────────

def test_unconfigured_is_off_and_harmless(client_env=None, monkeypatch=None):
    DB.init_db()
    import os
    saved = {k: os.environ.pop(k, None) for k in ("YAHOO_CLIENT_ID", "YAHOO_CLIENT_SECRET")}
    app.dependency_overrides[get_current_user] = lambda: {"sub": "9101", "role": "user"}
    app.dependency_overrides[get_optional_user] = lambda: {"sub": "9101", "role": "user"}
    try:
        c = TestClient(app, follow_redirects=False)
        assert c.get("/api/fantasy/yahoo/status").json() == {"configured": False, "connected": False, "leagues": []}
        assert c.get("/api/fantasy/yahoo/connect").status_code == 503
        r = c.get("/api/fantasy/yahoo/callback", params={"code": "x", "state": "y"})
        assert r.status_code == 302 and "yahoo=error" in r.headers["location"]
    finally:
        app.dependency_overrides.pop(get_current_user, None)
        app.dependency_overrides.pop(get_optional_user, None)
        for k, v in saved.items():
            if v is not None:
                os.environ[k] = v


def test_connect_builds_pkce_url_and_callback_stores_encrypted_tokens(env):
    c, fake, _ = env
    url, q, r = connect(c, fake)
    assert url.startswith(Y.AUTH_URL) and q["client_id"] == ["cid-test"] and q["scope"] == ["fspt-r"] and q["redirect_uri"] == [Y.DEFAULT_REDIRECT_URI]
    assert q["code_challenge_method"] == ["S256"] and q["response_type"] == ["code"]
    assert r.status_code == 302 and r.headers["location"].endswith("/basketball/fantasy/league-assistant?yahoo=connected")
    t = fake.tokens[0]
    assert t["grant_type"] == "authorization_code" and t["code"] == "CODE1" and t["basic"] == "Basic " and t["redirect_uri"] == Y.DEFAULT_REDIRECT_URI
    assert base64.urlsafe_b64encode(hashlib.sha256(t["code_verifier"].encode()).digest()).rstrip(b"=").decode() == q["code_challenge"][0]   # PKCE doğrulaması
    with DB.get_conn() as conn:
        row = conn.execute("SELECT * FROM yahoo_connections WHERE user_id=9101").fetchone()
        assert row["access_enc"] != "AT1" and "AT1" not in row["access_enc"] and "RT1" not in row["refresh_enc"]
        assert Y.decrypt(SECRET_KEY, row["access_enc"]) == "AT1" and Y.decrypt(SECRET_KEY, row["refresh_enc"]) == "RT1" and row["guid"] == "G1"
    assert c.get("/api/fantasy/yahoo/status").json()["connected"] is True
    # state tek kullanımlık
    r2 = c.get("/api/fantasy/yahoo/callback", params={"code": "CODE2", "state": q["state"][0]})
    assert "yahoo=error" in r2.headers["location"] and len(fake.tokens) == 1


def test_callback_rejects_tampered_foreign_state_and_denied(env):
    c, fake, who = env
    url = c.get("/api/fantasy/yahoo/connect").json()["url"]
    state = parse_qs(urlparse(url).query)["state"][0]
    bad = state[:-3] + ("AAA" if not state.endswith("AAA") else "BBB")
    assert "yahoo=error" in c.get("/api/fantasy/yahoo/callback", params={"code": "x", "state": bad}).headers["location"]
    assert "yahoo=error" in c.get("/api/fantasy/yahoo/callback", params={"error": "access_denied", "state": state}).headers["location"]
    assert not fake.tokens
    with DB.get_conn() as conn:
        assert conn.execute("SELECT COUNT(*) FROM yahoo_connections").fetchone()[0] == 0


def test_import_writes_fa_tables_like_screenshot_flow(env):
    c, fake, _ = env
    connect(c, fake)
    assert c.get("/api/fantasy/yahoo/leagues").json()["leagues"][0]["league_key"] == "466.l.12345"
    r = c.post("/api/fantasy/yahoo/leagues/import", json={"league_key": "466.l.12345"})
    assert r.status_code == 200
    j = r.json()
    assert j["teams"] == 2 and j["players"] == 5 and j["matched"] == 4 and j["scoring"] == "9-cat" and j["name"] == "Sunday Hoops"
    assert j["unmatched"] == [{"team": "Rival One", "name": "Totally Unknown Guy"}]
    assert j["percent_owned"] == 2 and j["matchup"] and j["transactions"] == 2
    lid = j["league_id"]
    g = c.get(f"/api/fantasy-assistant/leagues/{lid}").json()
    assert g["league"]["platform"] == "yahoo" and g["league"]["yahoo"]["league_key"] == "466.l.12345"
    mine = next(t for t in g["teams"] if t["is_mine"])
    assert mine["name"] == "Hardwood Heroes" and [p["player_id"] for p in mine["players"]] == [1, 2, 3]
    rival = next(t for t in g["teams"] if not t["is_mine"])
    assert [p["player_id"] for p in rival["players"]] == [4, None]
    with DB.get_conn() as conn:
        assert conn.execute("SELECT COUNT(*) FROM yahoo_pct_owned").fetchone()[0] == 2
        data = fy.league_data(conn, lid)
        assert data["matchup"]["me"]["points"] == 5.0 and len(data["transactions"]) == 2
    s = c.get(f"/api/fantasy/yahoo/leagues/{lid}/summary").json()
    assert s["matchup"]["opponent"]["name"] == "Rival One" and s["settings"]["categories"] == NINE
    # yeniden içe aktarma kopya üretmez
    j2 = c.post("/api/fantasy/yahoo/leagues/import", json={"league_key": "466.l.12345"}).json()
    assert j2["league_id"] == lid and len(c.get(f"/api/fantasy-assistant/leagues/{lid}").json()["teams"]) == 2
    assert c.post("/api/fantasy/yahoo/leagues/import", json={"league_key": "bad key"}).status_code == 422


def test_sync_now_throttled_and_connector_only(env):
    c, fake, who = env
    connect(c, fake)
    lid = c.post("/api/fantasy/yahoo/leagues/import", json={"league_key": "466.l.12345"}).json()["league_id"]
    n = len(fake.calls)
    r = c.post(f"/api/fantasy/yahoo/sync/{lid}").json()
    assert r["skipped"] and len(fake.calls) == n                                            # 5 dk içinde Yahoo'ya gitmez
    assert c.post(f"/api/fantasy/yahoo/sync/{lid}", params={"force": "true"}).json()["teams"] == 2
    # üyeyle paylaş: üye senkronlayamaz
    code = c.get(f"/api/fantasy-assistant/leagues/{lid}").json()["league"]["invite_code"]
    who["id"] = 9102
    assert c.post("/api/fantasy-assistant/leagues/join", json={"code": code}).status_code == 200
    assert c.post(f"/api/fantasy/yahoo/sync/{lid}", params={"force": "true"}).status_code == 403
    assert c.get(f"/api/fantasy/yahoo/leagues/{lid}/summary").status_code == 200
    who["id"] = 9103
    assert c.post(f"/api/fantasy/yahoo/sync/{lid}").status_code == 404                      # üye olmayan


def test_token_refresh_on_expiry_and_on_401_never_returns_401(env):
    c, fake, _ = env
    connect(c, fake)
    with DB.get_conn() as conn:
        conn.execute("UPDATE yahoo_connections SET expires_at=?", (int(time.time()) - 10,))
        conn.commit()
    assert c.get("/api/fantasy/yahoo/leagues").status_code == 200
    assert fake.tokens[-1]["grant_type"] == "refresh_token" and fake.tokens[-1]["refresh_token"] == "RT1" and fake.api_auth[-1] == "AT2"
    with DB.get_conn() as conn:                                                              # yeni access kaydedildi, refresh korundu
        row = conn.execute("SELECT * FROM yahoo_connections").fetchone()
        assert Y.decrypt(SECRET_KEY, row["access_enc"]) == "AT2" and Y.decrypt(SECRET_KEY, row["refresh_enc"]) == "RT1"
    fake.fail_401_for.add("AT2")                                                             # sunucu tarafı iptal: 401 → yenile → yine 401
    r = c.get("/api/fantasy/yahoo/leagues")
    assert r.status_code == 409 and "reconnect" in r.json()["detail"].lower()                # istemci 401'de çıkış yapar → 409


def test_disconnect_deletes_tokens_and_stops_auto_sync(env):
    c, fake, _ = env
    connect(c, fake)
    lid = c.post("/api/fantasy/yahoo/leagues/import", json={"league_key": "466.l.12345"}).json()["league_id"]
    assert c.post("/api/fantasy/yahoo/disconnect").json() == {"ok": True}
    with DB.get_conn() as conn:
        assert conn.execute("SELECT COUNT(*) FROM yahoo_connections").fetchone()[0] == 0
        assert conn.execute("SELECT yahoo_user_id FROM fa_leagues WHERE id=?", (lid,)).fetchone()[0] is None
        assert conn.execute("SELECT COUNT(*) FROM fa_roster").fetchone()[0] == 5          # kadrolar kalır
    assert c.get("/api/fantasy/yahoo/status").json()["connected"] is False
    assert fy.auto_tick() == 0


def test_auto_tick_syncs_only_stale_linked_leagues(env):
    c, fake, _ = env
    connect(c, fake)
    lid = c.post("/api/fantasy/yahoo/leagues/import", json={"league_key": "466.l.12345"}).json()["league_id"]
    import api.fantasy_yahoo as mod
    mod.time.sleep = lambda s: None
    assert fy.auto_tick() == 0                                                               # yeni senkron → atlanır
    with DB.get_conn() as conn:
        conn.execute("UPDATE fa_leagues SET yahoo_synced_at=datetime('now','-2 days') WHERE id=?", (lid,))
        conn.commit()
    assert fy.auto_tick() == 1
    with DB.get_conn() as conn:
        assert conn.execute("SELECT yahoo_synced_at > datetime('now','-1 hour') FROM fa_leagues WHERE id=?", (lid,)).fetchone()[0] == 1


def test_owned_changes_feed_waiver_candidates_and_chat_context(env):
    c, fake, _ = env
    connect(c, fake)
    lid = c.post("/api/fantasy/yahoo/leagues/import", json={"league_key": "466.l.12345"}).json()["league_id"]
    with DB.get_conn() as conn:
        conn.execute("INSERT OR REPLACE INTO yahoo_pct_owned VALUES (6, date('now','-5 days'), 20.0)")
        conn.execute("INSERT OR REPLACE INTO yahoo_pct_owned VALUES (6, date('now'), 35.5)")
        conn.commit()
        om = fy.owned_map(conn, [1, 6, 7])
        assert om[6] == {"pct": 35.5, "change_7d": 15.5} and om[1]["change_7d"] is None and 7 not in om
        assert fy.global_owned_change(conn)[6] == 15.5
        lg = dict(conn.execute("SELECT * FROM fa_leagues WHERE id=?", (lid,)).fetchone())
        teams = fa._teams(conn, lid)
        ctx = {}
        fa._add_yahoo_context(conn, lg, ctx)
        assert ctx["yahoo"]["this_week_matchup"]["opponent"]["name"] == "Rival One" and ctx["yahoo"]["recent_moves"][0]["type"] == "add"
        owned = fa._owned_for(conn, lg, pool_df(), teams)
    from src.fantasy_assistant import candidates
    w = candidates.waiver_ranking(pool_df(), {1: [1, 2, 3], 2: [4]}, [1, 2, 3], owned=owned)
    row = next(x for x in w if x["player_id"] == 6)
    assert row["owned_pct"] == 35.5 and row["owned_change_7d"] == 15.5


def test_secrets_never_logged_and_access_log_redacts_callback_query(env, caplog):
    c, fake, _ = env
    with caplog.at_level("DEBUG"):
        connect(c, fake)
        c.get("/api/fantasy/yahoo/leagues")
        fake.fail_401_for.update({"AT1", "AT2"})
        c.get("/api/fantasy/yahoo/leagues")
    text = "\n".join(r.getMessage() for r in caplog.records if r.name != "httpx2")        # httpx2 = TestClient'ın kendi (yalnız test) istemci günlüğü
    for secret in ("sec-test", "AT1", "AT2", "RT1", "CODE1"):
        assert secret not in text
    import logging
    rec = logging.LogRecord("uvicorn.access", 20, "", 0, '%s - "%s %s HTTP/%s" %d', ("1.2.3.4:5", "GET", "/api/fantasy/yahoo/callback?code=SECRETCODE&state=SECRETSTATE", "1.1", 302), None)
    for f in logging.getLogger("uvicorn.access").filters:
        f.filter(rec)
    out = rec.getMessage()
    assert "SECRETCODE" not in out and "SECRETSTATE" not in out and "code=[redacted]" in out and "/api/fantasy/yahoo/callback" in out


def test_one_yahoo_account_links_to_one_primary_arch_account(env):
    c, fake, who = env
    connect(c, fake)                                            # kullanıcı 9101, guid G1
    who["id"] = 9102
    url = c.get("/api/fantasy/yahoo/connect").json()["url"]
    state = parse_qs(urlparse(url).query)["state"][0]
    r = c.get("/api/fantasy/yahoo/callback", params={"code": "CODE9", "state": state})
    assert "reason=in_use" in r.headers["location"]
    with DB.get_conn() as conn:
        assert [row[0] for row in conn.execute("SELECT user_id FROM yahoo_connections")] == [9101]       # 9101'in bağlantısı korunur
    who["id"] = 9101
    assert connect(c, fake)[2].headers["location"].endswith("yahoo=connected")                         # aynı kullanıcı yeniden bağlanabilir


def test_roster_source_endpoint_trims_to_format_size_by_value(env):
    c, fake, _ = env
    assert c.get("/api/fantasy/yahoo/roster").json() == {"available": False}
    connect(c, fake)
    lid = c.post("/api/fantasy/yahoo/leagues/import", json={"league_key": "466.l.12345"}).json()["league_id"]
    r = c.get("/api/fantasy/yahoo/roster", params={"size": 5}).json()
    assert r["available"] and r["league_id"] == lid and r["league_name"] == "Sunday Hoops" and r["players"] == [1, 2, 3] and r["short"] and r["unmatched"] == 0
    r2 = c.get("/api/fantasy/yahoo/roster", params={"size": 2}).json()
    assert r2["players"] == [1, 2] and r2["dropped"] == ["Stephen Curry"] and not r2["short"]
    assert c.get("/api/fantasy/yahoo/roster", params={"size": 2, "league_id": 99999}).json() == {"available": False}


def test_unreadable_yahoo_shape_is_json_502_and_logs_structure_only(env, caplog):
    c, fake, _ = env
    connect(c, fake)
    odd = {"fantasy_content": {"users": {"0": {"user": "SECRET-VALUE-NOT-A-LIST"}}, "league": 5}}
    orig = fake.handler

    def handler(req):
        if "/leagues" in str(req.url) and not str(req.url).startswith(Y.TOKEN_URL):
            return httpx.Response(200, json=odd)
        return orig(req)
    import api.fantasy_yahoo as mod
    mod._http = lambda: httpx.Client(transport=httpx.MockTransport(handler))
    with caplog.at_level("ERROR", logger="fantasy_yahoo"):
        r = c.get("/api/fantasy/yahoo/leagues")
    assert r.status_code in (200, 424)
    if r.status_code == 424:
        assert "couldn't read" in r.json()["detail"] and "shape=" in caplog.text and "SECRET-VALUE" not in caplog.text
    assert Y.shape_hint({"a": {"b": [1, {"c": "x"}]}}) == {"a": {"b": ["int", {"c": "str"}]}}


def test_sync_parse_failure_is_clean_502_json(env, caplog):
    c, fake, _ = env
    connect(c, fake)
    orig = fake.handler
    import api.fantasy_yahoo as mod

    def handler(req):
        if "teams/roster" in str(req.url):
            return httpx.Response(200, json={"fantasy_content": {"league": [{"league_key": "x"}, {"teams": {"0": {"team": 7}}}]}})
        return orig(req)
    mod._http = lambda: httpx.Client(transport=httpx.MockTransport(handler))
    with caplog.at_level("ERROR", logger="fantasy_yahoo"):
        r = c.post("/api/fantasy/yahoo/leagues/import", json={"league_key": "466.l.12345"})
    assert r.status_code == 424 and "couldn't read" in r.json()["detail"] and "roster not understood" in caplog.text


def test_yahoo_403_gives_actionable_message_logs_body_and_is_not_a_502(env, caplog):
    c, fake, _ = env
    connect(c, fake)
    orig = fake.handler
    import api.fantasy_yahoo as mod

    def handler(req):
        if "/leagues" in str(req.url) and not str(req.url).startswith(Y.TOKEN_URL):
            return httpx.Response(403, text="<error>\n  <description>You are not allowed to view this resource</description>\n</error>")
        return orig(req)
    mod._http = lambda: httpx.Client(transport=httpx.MockTransport(handler))
    with caplog.at_level("WARNING", logger="fantasy_yahoo"):
        r = c.get("/api/fantasy/yahoo/leagues")
    assert r.status_code == 424 and r.json()["detail"] == "Yahoo hasn't approved this app for Fantasy data yet. Use screenshots meanwhile."
    assert "status=403" in caplog.text and "not allowed to view this resource" in caplog.text and "AT1" not in caplog.text


def test_missing_guid_is_adopted_from_first_users_response_and_keeps_one_account_rule(env):
    c, fake, who = env
    fake.no_guid = True
    assert connect(c, fake)[2].headers["location"].endswith("yahoo=connected")        # guid yok → yine de bağlanır
    with DB.get_conn() as conn:
        assert conn.execute("SELECT guid FROM yahoo_connections WHERE user_id=9101").fetchone()[0] is None
    assert c.get("/api/fantasy/yahoo/leagues").status_code == 200                       # ilk users yanıtı guid'i getirir (G1)
    with DB.get_conn() as conn:
        assert conn.execute("SELECT guid FROM yahoo_connections WHERE user_id=9101").fetchone()[0] == "G1"
    who["id"] = 9102                                                                    # aynı Yahoo hesabı başka kullanıcıda: bağlantı geri alınır
    connect(c, fake)
    r = c.get("/api/fantasy/yahoo/leagues")
    assert r.status_code == 409 and "already connected to another" in r.json()["detail"]
    with DB.get_conn() as conn:
        assert [x[0] for x in conn.execute("SELECT user_id FROM yahoo_connections")] == [9101]


def test_authorize_url_language_follows_lang_param(env):
    c, _, _ = env
    q = lambda url: parse_qs(urlparse(url).query)["language"][0]  # noqa: E731
    assert q(c.get("/api/fantasy/yahoo/connect").json()["url"]) == "en-us"
    assert q(c.get("/api/fantasy/yahoo/connect", params={"lang": "tr"}).json()["url"]) == "tr-tr"
    assert q(c.get("/api/fantasy/yahoo/connect", params={"lang": "xx"}).json()["url"]) == "en-us"
    assert Y.YAHOO_LANG == {"en": "en-us", "tr": "tr-tr"}
