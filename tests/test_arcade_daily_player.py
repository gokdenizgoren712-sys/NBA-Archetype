# -*- coding: utf-8 -*-
"""Games / Daily Player: kayıt kurma, tanınırlık, geri bildirim sütunları, arama, imzalı token ve cevap sızıntısı."""

import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, ROOT.as_posix())
sys.path.insert(0, (ROOT / "src").as_posix())

import api.db as DB  # noqa: E402
from api import arcade as AR  # noqa: E402
from api.auth import get_optional_user  # noqa: E402
from src.arcade import common  # noqa: E402
from src.arcade import daily_player as dp  # noqa: E402


def frame(n_players=40, seed=5) -> pd.DataFrame:
    r = np.random.default_rng(seed)
    rows = []
    for i in range(n_players):
        for k in range(1, 6):                                           # 5 sezon
            yr = 1990 + (i % 3) * 10 + k
            rows.append({"PLAYER_NAME": f"Test Player {i}" if i != 7 else "José Álvarez", "SEASON": f"{yr}-{(yr + 1) % 100:02d}",
                         "TEAM_ABBREVIATION": ["LAL", "BOS", "CHI", "NYK"][(i + k) % 4], "POSITION": ["PG", "SG", "SF", "PF", "C"][i % 5],
                         "GP": 60, "MIN": 28, "AST": 4.0, "REB": 5.0, "overall_score": float(r.uniform(0.3, 0.95)),
                         "primary_arch": dp.CORE[i % 12], "PLAYER_HEIGHT_INCHES": 72.0 + (i % 12) if i % 2 else np.nan,
                         **{f"score_{a}": float(r.uniform(0, 1)) for a in dp.CORE},
                         **({f"score_{m}": float(r.uniform(0, 1)) for m in dp.MODIFIERS} if i % 3 else {})})
    return pd.DataFrame(rows)


@pytest.fixture(scope="module")
def recs():
    return dp.build_records([frame()])


def test_record_uses_peak_season_and_career_teams(recs):
    f = frame()
    g = f[f.PLAYER_NAME == "Test Player 3"].sort_values("overall_score", ascending=False)
    r = recs["Test Player 3"]
    assert r["season"] == g.iloc[0]["SEASON"] and r["team"] == g.iloc[0]["TEAM_ABBREVIATION"]
    assert set(r["teams"]) == set(g["TEAM_ABBREVIATION"]) and r["peak"] == int(round(g.iloc[0]["overall_score"] * 100))
    assert r["pos"] in dp.POS_ORDER and len(r["arch_top3"]) == 3


def test_filters_multi_team_and_low_minutes():
    f = frame(3)
    f.loc[f.index[:5], "TEAM_ABBREVIATION"] = "2TM"
    f.loc[f.index[5:10], "MIN"] = 10
    r = dp.build_records([f])
    assert "Test Player 0" not in r and "Test Player 1" not in r          # 2TM / düşük dakika: hiç uygun sezon yok
    assert r["Test Player 2"]["seasons"] == 5


def test_recognizable_needs_three_seasons_and_a_strong_top_season():
    f = frame(2)
    f.loc[f.PLAYER_NAME == "Test Player 0", "overall_score"] = 0.40          # asla güçlü sezon yok
    f.loc[f.PLAYER_NAME == "Test Player 1", "overall_score"] = 0.99
    short = f[f.PLAYER_NAME == "Test Player 1"].head(2).assign(PLAYER_NAME="Short Career")
    r = dp.build_records([pd.concat([f, short])])
    assert not r["Test Player 0"]["recognizable"] and r["Test Player 1"]["recognizable"] and not r["Short Career"]["recognizable"]


def test_enriched_frame_wins_for_same_player_season():
    rich = frame(2).assign(overall_score=0.9)
    base = frame(2).assign(overall_score=0.1)
    r = dp.build_records([rich, base])
    assert r["Test Player 1"]["peak"] == 90


def test_pick_answer_deterministic_and_in_pool(recs):
    a = dp.pick_answer(recs, "2026-12-07")
    assert a == dp.pick_answer(recs, "2026-12-07") and a in dp.answer_pool(recs)
    assert len({dp.pick_answer(recs, f"2026-12-{d:02d}") for d in range(1, 29)}) > 5


def test_search_is_accent_insensitive_and_ranks_prefix_first(recs):
    assert dp.search(recs, "jose alv")[0]["name"] == "José Álvarez"
    assert dp.search(recs, "ALVAREZ")[0]["name"] == "José Álvarez"
    assert dp.search(recs, "") == []
    one = dp.search(recs, "j")
    assert one and len(one) <= 8
    assert all(any(w.startswith("j") for w in dp.fold(r["name"]).split()) for r in one)
    assert dp.resolve_name(recs, "jose alvarez") == "José Álvarez" and dp.resolve_name(recs, "nobody") is None


def rec(**kw):
    base = {"name": "A", "season": "2000-01", "team": "LAL", "teams": ["LAL", "BOS"], "pos": "SF", "arch": "Engine",
            "arch_top3": ["Engine", "Hub", "Force"], "mod": "Scoring", "mod_top3": ["Scoring", "Speed", "Gravity"],
            "decade": 2000, "peak": 80, "height": 78.0, "seasons": 8, "recognizable": True}
    return {**base, **kw}


def test_feedback_columns():
    a = rec()
    same = dp.feedback(rec(name="B"), a)
    assert all(same[c]["state"] == "green" for c in dp.COLUMNS)
    g = rec(arch="Hub", mod="Speed", decade=1980, team="BOS", pos="PG", height=75.0, peak=70)
    c = dp.feedback(g, a)
    assert c["arch"]["state"] == "yellow" and c["mod"]["state"] == "yellow" and c["team"]["state"] == "yellow"
    assert c["era"]["state"] == "gray" and c["era"]["dir"] == "up"
    assert c["pos"]["state"] == "gray"                                      # PG-SF komşu değil
    assert c["height"]["dir"] == "up" and c["height"]["state"] == "gray" and c["height"]["value"] == "6'3\""
    assert c["peak"]["dir"] == "up" and c["peak"]["state"] == "gray"
    assert dp.feedback(rec(pos="SG"), a)["pos"]["state"] == "yellow"        # SG-SF komşu
    assert dp.feedback(rec(pos="C"), a)["pos"]["state"] == "gray"
    assert dp.feedback(rec(pos="PF"), a)["pos"]["state"] == "yellow"        # SF-PF komşu
    assert dp.feedback(rec(decade=2010), a)["era"] == {"value": "2010s", "state": "yellow", "dir": "down"}
    assert dp.feedback(rec(height=77.0), a)["height"]["state"] == "yellow"
    assert dp.feedback(rec(peak=83), a)["peak"] == {"value": 83, "state": "yellow", "dir": "down"}


def test_feedback_marks_missing_data_as_na():
    c = dp.feedback(rec(mod=None, mod_top3=None, height=None), rec())
    assert c["mod"]["state"] == "na" and c["height"]["state"] == "na" and c["height"]["value"] == "—"
    c2 = dp.feedback(rec(), rec(height=None, mod=None, mod_top3=None))
    assert c2["height"]["state"] == "na" and c2["mod"]["state"] == "na"


def test_share_text_has_no_names():
    rows = [dp.feedback(rec(arch="Hub"), rec()), dp.feedback(rec(), rec())]
    t = dp.share_text(rows, True, "primaryarch.net/basketball/game/daily-player")
    assert t.splitlines()[0] == "Daily Player 2/8" and len(t.splitlines()[1]) == 7 and t.splitlines()[2] == "🟩" * 7
    assert dp.share_text(rows[:1], False, "x").startswith("Daily Player X/8")


# ── API ─────────────────────────────────────────────────────────────────────

@pytest.fixture()
def api(monkeypatch):
    path = Path(tempfile.mkdtemp(prefix="dp_")) / "t.db"
    monkeypatch.setattr(DB, "DB_PATH", path)
    DB.init_db()
    with DB.get_conn() as c:
        c.executemany("INSERT INTO users(id,email,username,hashed_password) VALUES(?,?,?,'x')", [(1, "a@t", "selin"), (2, "b@t", "deniz")])
    rs = dp.build_records([frame()])
    monkeypatch.setattr(AR, "records", lambda: rs)
    app = FastAPI()
    app.include_router(AR.router)
    st = {"uid": None}
    app.dependency_overrides[get_optional_user] = lambda: ({"sub": str(st["uid"])} if st["uid"] else None)
    return TestClient(app), st, rs


def start(c, **p):
    return c.get("/api/arcade/daily/start", params={"mode": "daily", **p}).json()


def guess(c, tok, name, **p):
    return c.post("/api/arcade/daily/guess", json={"mode": "daily", "name": name, "token": tok, **p})


def wrong_names(rs, answer):
    return [n for n in sorted(rs) if n != answer]


def test_api_start_and_autocomplete(api):
    c, _, rs = api
    s = start(c)
    assert s["max"] == 8 and s["day"] == common.day_key() and "." in s["token"]
    assert c.get("/api/arcade/daily/start", params={"mode": "daily", "day": "2020-01-01"}).status_code == 409
    assert c.get("/api/arcade/daily/start", params={"mode": "practice"}).status_code == 422
    assert [p["name"] for p in c.get("/api/arcade/daily/players", params={"q": "jose al"}).json()["players"]] == ["José Álvarez"]


def test_api_guess_returns_feedback_only_until_game_ends(api):
    c, _, rs = api
    answer = dp.pick_answer(rs, common.day_key())
    s = start(c)
    r = guess(c, s["token"], wrong_names(rs, answer)[0]).json()
    assert r["done"] is False and r["correct"] is False and r["n"] == 1
    blob = repr(r)
    assert "answer" not in r and answer not in blob
    assert set(r["cells"]) == set(dp.COLUMNS)


def test_api_win_reveals_answer_and_share_without_name(api):
    c, st, rs = api
    answer = dp.pick_answer(rs, common.day_key())
    s = start(c)
    tok = s["token"]
    for n in wrong_names(rs, answer)[:2]:
        tok = guess(c, tok, n).json()["token"]
    r = guess(c, tok, answer).json()
    assert r["done"] and r["solved"] and r["n"] == 3 and r["points"] == 6 and r["answer"]["name"] == answer
    assert r["share"].startswith("Daily Player 3/8") and answer not in r["share"]
    assert len(r["rows"]) == 3


def test_api_eight_misses_end_the_game_and_reveal(api):
    c, _, rs = api
    answer = dp.pick_answer(rs, common.day_key())
    tok = start(c)["token"]
    last = None
    for n in wrong_names(rs, answer)[:8]:
        last = guess(c, tok, n).json()
        tok = last["token"]
    assert last["done"] and last["solved"] is False and last["points"] == 0 and last["answer"]["name"] == answer
    assert last["share"].startswith("Daily Player X/8")
    assert guess(c, tok, answer).status_code == 409                       # oyun bitti


def test_api_token_integrity_and_validation(api):
    c, _, rs = api
    answer = dp.pick_answer(rs, common.day_key())
    tok = start(c)["token"]
    body, sig = tok.rsplit(".", 1)
    assert guess(c, body + ".0" * 3, "José Álvarez").status_code == 422     # imza bozuk
    assert guess(c, "garbage", "José Álvarez").status_code == 422
    assert guess(c, tok, "Nobody At All").status_code == 422
    t1 = guess(c, tok, wrong_names(rs, answer)[0]).json()["token"]
    assert guess(c, t1, wrong_names(rs, answer)[0]).status_code == 422     # aynı oyuncu iki kez
    p = start(c, mode="practice", seed="abcdef12")
    assert guess(c, p["token"], "José Álvarez").status_code == 409         # farklı oyun anahtarı (daily mode, practice token)
    assert guess(c, start(c)["token"], "jose alvarez").status_code == 200  # aksansız eşleşme (yeni token; eskisi yanmış olurdu)


def test_api_daily_saves_once_and_status_replays(api):
    c, st, rs = api
    answer = dp.pick_answer(rs, common.day_key())
    st["uid"] = 1
    tok = start(c)["token"]
    r = guess(c, tok, answer).json()
    assert r["saved"] and r["points"] == 8 and r["rank_board"] == {"place": 1, "of": 1}
    again = guess(c, start(c)["token"], wrong_names(rs, answer)[0]).json()
    assert again["done"] is False                                         # yeni oyun başlatılabilir ama kayıt değişmez
    t = start(c)["token"]
    for n in wrong_names(rs, answer)[:8]:
        out = guess(c, t, n).json()
        t = out["token"]
    assert out["done"] and not out["saved"] and out.get("already_played")
    s = c.get("/api/arcade/status", params={"game": "daily-player"}).json()
    assert s["played"] and s["score"] == 8 and s["detail"]["answer"]["name"] == answer and s["detail"]["solved"]
    with DB.get_conn() as conn:
        assert conn.execute("SELECT COUNT(*) FROM arcade_runs WHERE game='daily-player'").fetchone()[0] == 1


def test_api_practice_and_leaderboard(api):
    c, st, rs = api
    st["uid"] = 2
    key = "practice-abcdef12"
    answer = dp.pick_answer(rs, key)
    p = start(c, mode="practice", seed="abcdef12")
    r = guess(c, p["token"], answer, mode="practice", seed="abcdef12").json()
    assert r["solved"] and r["saved"]
    lb = c.get("/api/arcade/leaderboard", params={"game": "daily-player"}).json()
    assert lb["mode"] == "practice" and lb["entries"] == [{"rank": 1, "username": "deniz", "score": 8}]
    assert c.get("/api/arcade/leaderboard", params={"game": "daily-player", "mode": "endless"}).status_code == 422


def test_api_token_is_single_use_replay_is_rejected(api):
    """N1: eski token tekrar gönderilip fazladan tahmin alınamaz; başarısız (geçersiz) tahmin token'ı yakmaz."""
    c, _, rs = api
    answer = dp.pick_answer(rs, common.day_key())
    wrong = wrong_names(rs, answer)
    t0 = start(c)["token"]
    assert guess(c, t0, "Nobody Here").status_code == 422                 # bilinmeyen oyuncu: token yanmaz
    r1 = guess(c, t0, wrong[0])
    assert r1.status_code == 200
    assert guess(c, t0, wrong[1]).status_code == 409                      # aynı token ikinci kez → 4xx
    assert guess(c, t0, wrong[0]).status_code in (409, 422)
    t1 = r1.json()["token"]
    assert t1 != t0 and guess(c, t1, wrong[1]).status_code == 200         # yeni token çalışır
    assert guess(c, t1, wrong[2]).status_code == 409


def test_api_legacy_token_without_nonce_is_accepted_once_then_upgraded(api):
    c, _, rs = api
    answer = dp.pick_answer(rs, common.day_key())
    legacy = AR._sign({"k": common.day_key(), "g": []})
    r = guess(c, legacy, wrong_names(rs, answer)[0])
    assert r.status_code == 200
    nxt = r.json()["token"]
    assert guess(c, nxt, wrong_names(rs, answer)[1]).status_code == 200
    assert guess(c, nxt, wrong_names(rs, answer)[2]).status_code == 409


def test_api_expired_nonces_are_cleaned_up(api):
    c, _, rs = api
    with DB.get_conn() as conn:
        conn.execute("INSERT INTO dp_nonces(nonce, created_at) VALUES('old', datetime('now','-3 days'))")
    start(c)
    with DB.get_conn() as conn:
        assert conn.execute("SELECT COUNT(*) FROM dp_nonces WHERE nonce='old'").fetchone()[0] == 0


# ── Tarihsel boy (B-Ref oyuncu dizini) ──────────────────────────────────────

def _heights(rows):
    return pd.DataFrame([{"name": n, "fold": dp.fold(n), "from_year": a, "to_year": b, "height_in": h} for n, a, b, h in rows])


def test_height_filled_from_bref_index_by_career_years_and_never_overrides_sezon_dosyasi():
    f = frame(3).drop(columns=["PLAYER_HEIGHT_INCHES"], errors="ignore")
    peak = {n: g.sort_values("overall_score", ascending=False).iloc[0]["SEASON"] for n, g in f.groupby("PLAYER_NAME")}
    y = {n: int(s[:4]) + 1 for n, s in peak.items()}
    idx = _heights([("Test Player 0", y["Test Player 0"] - 3, y["Test Player 0"] + 3, 79.0),
                    ("Test Player 1", 1950, 1960, 70.0)])                               # kariyer aralığı dışında → bağlanmaz
    r = dp.build_records([f], idx)
    assert r["Test Player 0"]["height"] == 79.0 and r["Test Player 1"]["height"] is None and r["Test Player 2"]["height"] is None
    rich = f.assign(PLAYER_HEIGHT_INCHES=[70.0] * len(f))
    assert dp.build_records([rich], idx)["Test Player 0"]["height"] == 70.0              # sezon dosyasındaki boy öncelikli


def test_height_ambiguous_same_name_is_left_empty():
    f = frame(2)
    f = f.drop(columns=["PLAYER_HEIGHT_INCHES"], errors="ignore")
    idx = _heights([("Test Player 0", 1980, 2030, 75.0), ("Test Player 0", 1980, 2030, 80.0)])   # aynı ad, iki farklı boy, ikisi de uyuyor
    assert dp.build_records([f], idx)["Test Player 0"]["height"] is None


def test_height_lookup_is_accent_insensitive():
    f = frame(2).drop(columns=["PLAYER_HEIGHT_INCHES"], errors="ignore")
    f["PLAYER_NAME"] = f["PLAYER_NAME"].replace({"Test Player 0": "Nikola Jokić"})
    idx = _heights([("Nikola Jokic", 1980, 2030, 83.0)])
    assert dp.build_records([f], idx)["Nikola Jokić"]["height"] == 83.0


def test_parse_bref_index_rows():
    from src import fetch_bref_heights as fb
    html = """<table id="players"><tbody>
      <tr><th>Kareem Abdul-Jabbar*</th><td>1970</td><td>1989</td><td>C</td><td>7-2</td><td>225</td><td>April 16, 1947</td><td>UCLA</td></tr>
      <tr><th>No Height</th><td>1990</td><td>1991</td><td>G</td><td></td><td></td><td></td><td></td></tr></tbody></table>"""
    rows = fb.parse_index(html)
    assert rows[0]["name"] == "Kareem Abdul-Jabbar" and rows[0]["height_in"] == 86.0 and rows[0]["to_year"] == 1989
    assert rows[1]["height_in"] is None
    assert fb.parse_height("6-10") == 82.0 and fb.parse_height("x") is None
