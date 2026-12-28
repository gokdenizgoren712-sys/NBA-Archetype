# -*- coding: utf-8 -*-
"""Big Games / D3b: günlük meydan okuma (deterministik havuz/rakip/tohum, tek deneme, replay doğrulaması, tohum gizliliği) + Tarih modu
(şampiyon türetme, ad biçimi, merdiven sırası/kilit/ilerleme)."""

import json
import sys
import tempfile
from pathlib import Path

import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, ROOT.as_posix())
sys.path.insert(0, (ROOT / "tests").as_posix())

import api.arcade as A  # noqa: E402
import api.arcade_duel_modes as AM  # noqa: E402
import api.db as DB  # noqa: E402
from api.auth import get_optional_user  # noqa: E402
from src.arcade import duel as dq  # noqa: E402
from src.arcade import duel_modes as dm  # noqa: E402
from src.arcade import match as M  # noqa: E402
import test_bigg_duel_room as TR  # noqa: E402

SEASON, SECRET = TR.SEASON, "test-secret"
_ref = TR._ref
ABBRS = ["CHI", "LAL", "BOS", "SAS", "DET", "MIA", "GSW", "HOU", "DAL", "MIL"]


@pytest.fixture(scope="module")
def pool():
    cards = TR.C.make_cards(TR.synth(n=520), SEASON, False)
    for i, c in enumerate(cards):
        c["team"] = ABBRS[i % len(ABBRS)]
    return cards


# ── günlük: saf mantık ────────────────────────────────────────────────────────────
def test_gunluk_havuz_deterministik_ve_kosullari_saglar(pool):
    a = dm.daily_pool(pool, "2026-12-19", SEASON)
    b = dm.daily_pool(list(reversed(pool)), "2026-12-19", SEASON)
    assert [c["id"] for c in a] == [c["id"] for c in b] and len(a) == 40 and len({c["player_id"] for c in a}) == 40
    for g in dq.GROUPS:
        assert sum(c["class_group"] == g for c in a) >= 4
    assert [c["id"] for c in dm.daily_pool(pool, "2026-12-20", SEASON)] != [c["id"] for c in a]       # günden güne değişir
    dq.ai_deck(a, "x", "medium")                                                                       # tavan altında anlamlı 12'li kurulabilir
    # nadirlik dağılımı genel paya yakın (±3 kart)
    tg = dm._rarity_targets(pool, 40)
    for r, want in tg.items():
        assert abs(sum(c["rarity"] == r for c in a) - want) <= 3


def test_gunluk_rakip_havuz_disindan_ve_tohum_gizli_anahtardan(pool):
    s1 = dm.daily_spec(pool, "2026-12-19", SEASON, SECRET)
    s2 = dm.daily_spec(pool, "2026-12-19", SEASON, SECRET)
    assert s1["seed"] == s2["seed"] and [c["id"] for c in s1["opp_deck"]] == [c["id"] for c in s2["opp_deck"]] and s1["opponent"] == s2["opponent"]
    assert not ({c["player_id"] for c in s1["opp_deck"]} & {c["player_id"] for c in s1["pool"]})
    M.validate_deck(s1["opp_deck"])
    assert dm.daily_seed("2026-12-19", "other") != s1["seed"] and dm.daily_seed("2026-12-20", SECRET) != s1["seed"]
    assert len(s1["seed"]) == 16


# ── günlük: API ────────────────────────────────────────────────────────────────────
@pytest.fixture()
def env(monkeypatch, pool):
    path = Path(tempfile.mkdtemp(prefix="bigg_modes_")) / "t.db"
    monkeypatch.setattr(DB, "DB_PATH", path)
    DB.init_db()
    with DB.get_conn() as c:
        c.executemany("INSERT INTO users(id,email,username,hashed_password) VALUES(?,?,?,'x')", [(1, "a@t", "selin"), (2, "b@t", "deniz")])
    by = {c["id"]: c for c in pool}
    monkeypatch.setattr(AM.bg_cards, "build_cards", lambda season: pool)
    monkeypatch.setattr(AM.bg_cards, "card_by_id", lambda cid: by.get(cid))
    monkeypatch.setattr(A.bg_cards, "card_by_id", lambda cid: by.get(cid))
    monkeypatch.setattr(AM.season_data, "current_season", lambda: SEASON)
    monkeypatch.setattr(AM, "SECRET_KEY", SECRET)
    monkeypatch.setattr(A, "_DUELS", dq.Store())
    AM._spec.cache_clear(); AM._ladder.cache_clear()
    monkeypatch.setattr(AM, "_champions", lambda: tuple((f"{1990 + i}-{str(91 + i)[-2:]}", ABBRS[i]) for i in range(10)))
    app = FastAPI(); app.include_router(AM.router)
    st = {"uid": None}
    app.dependency_overrides[get_optional_user] = lambda: {"sub": str(st["uid"])} if st["uid"] else None
    c = TestClient(app)
    yield c, st
    AM._spec.cache_clear(); AM._ladder.cache_clear()


def play(c, url_move, first, who_cards):
    """İnsan hamlelerini oyna; her yanıtı (gizlilik taraması için) döndür."""
    out = [first]
    cur = first
    for _ in range(200):
        v = cur["view"]
        if v["phase"] == "done":
            return out
        r = c.post(url_move(cur["match_id"]), json={"move": TR.my_move(v)})
        assert r.status_code == 200, r.text
        cur = r.json(); out.append(cur)
    raise AssertionError("bitmedi")


def day_deck(c):
    t = c.get("/api/arcade/duel/daily/today").json()
    return t, dq.ai_deck([x for x in AM._spec(t["day"], t["season"])["pool"]], "mine", "medium")


def test_gunluk_bugun_herkese_ayni_ve_tohum_yok(env):
    c, st = env
    a = c.get("/api/arcade/duel/daily/today").json()
    c2 = TestClient(c.app)
    b = c2.get("/api/arcade/duel/daily/today").json()
    assert a["pool"] == b["pool"] and a["opponent"] == b["opponent"] and len(a["pool"]) == 40 and a["played"] is None
    seed = AM._spec(a["day"], a["season"])["seed"]
    assert seed not in json.dumps(a) and "seed" not in json.dumps(a)


def test_gunluk_tek_deneme_misafir_ve_girisli_replay_ve_seed_gizli(env):
    c, st = env
    t, deck = day_deck(c)
    ids = [x["id"] for x in deck]
    seed = AM._spec(t["day"], t["season"])["seed"]
    # havuz dışı kart reddi
    out_pool = next(x for x in TR.C.make_cards(TR.synth(n=520), SEASON, False) if x["id"] not in {p["id"] for p in t["pool"]})
    bad = c.post("/api/arcade/duel/daily/start", json={"deck": ids[:-1] + [out_pool["id"]]})
    assert bad.status_code == 404 or bad.status_code == 400
    for who, uid in (("guest", None), ("user", 1)):
        st["uid"] = uid
        cl = c if uid else TestClient(c.app)
        r = cl.post("/api/arcade/duel/daily/start", json={"deck": ids})
        assert r.status_code == 200, r.text
        frames = play(cl, lambda mid: f"/api/arcade/duel/daily/{mid}/move", r.json(), None)
        last = frames[-1]
        assert last["view"]["phase"] == "done" and last["result"]["score"] == last["view"]["score"][0] - last["view"]["score"][1]
        assert all(seed not in json.dumps(f) for f in frames) and all("seed" not in f["view"] for f in frames)         # her yanıtta tohum yok
        again = cl.post("/api/arcade/duel/daily/start", json={"deck": ids})
        assert again.status_code == 409                                                                                  # günde tek deneme
        today = cl.get("/api/arcade/duel/daily/today").json()
        assert today["played"]["score"] == last["result"]["score"] and today["played"]["rank"] >= 1 and seed not in json.dumps(today)
    board = c.get("/api/arcade/duel/daily/board").json()
    assert len(board["entries"]) == 2 and {e["name"] for e in board["entries"]} == {"Guest", "selin"} and seed not in json.dumps(board)
    assert board["entries"][0]["score"] >= board["entries"][1]["score"]
    with DB.get_conn() as conn:
        runs = conn.execute("SELECT detail_json, mode FROM arcade_runs WHERE game='duel' AND mode='daily'").fetchall()
    assert len(runs) == 1 and seed not in runs[0]["detail_json"]                                                           # yalnız girişli, tohumsuz


def test_gunluk_sahte_skor_reddedilir(env):
    c, st = env
    t, deck = day_deck(c)
    r = c.post("/api/arcade/duel/daily/start", json={"deck": [x["id"] for x in deck]}).json()
    mid = r["match_id"]
    cur = r
    for _ in range(200):
        v = cur["view"]
        if v["quarter"] == 4 and v["phase"] in ("matchup",):
            A._DUELS.m[mid]["state"]["score"][0] += 9                            # sunucu durumu sahtelendi
        resp = c.post(f"/api/arcade/duel/daily/{mid}/move", json={"move": TR.my_move(v)})
        if resp.status_code != 200:
            assert resp.status_code == 409
            break
        cur = resp.json()
        assert cur["view"]["phase"] != "done"
    else:
        raise AssertionError("sahte skor kabul edildi")
    with DB.get_conn() as conn:
        assert conn.execute("SELECT COUNT(*) FROM duel_daily WHERE finished=1").fetchone()[0] == 0
    assert dm.result_matches(A._DUELS.m[mid]["state"], *A._DUELS.m[mid]["decks"]) is False


def test_gunluk_baska_birinin_maci_ve_misafir_ip_tavani(env):
    c, st = env
    t, deck = day_deck(c)
    ids = [x["id"] for x in deck]
    mid = c.post("/api/arcade/duel/daily/start", json={"deck": ids}).json()["match_id"]
    other = TestClient(c.app)
    assert other.post(f"/api/arcade/duel/daily/{mid}/move", json={"move": {}}).status_code == 404                       # başka misafirin maçı
    n = 1
    for _ in range(5):
        r = TestClient(c.app).post("/api/arcade/duel/daily/start", json={"deck": ids})
        n += r.status_code == 200
    assert n == AM.GUEST_DAILY_IP_CAP                                                                                     # ağ başına 3 farklı misafir


# ── Tarih modu ───────────────────────────────────────────────────────────────────────
def test_sampiyon_turetme_bilinen_sezonlar():
    ch = {x["season"]: x["abbr"] for x in dm.derive_champions(pd.read_parquet(ROOT / "data" / "nba_hist_playoffs.parquet"))}
    assert len(ch) >= 29
    assert ch["1995-96"] == "CHI" and ch["2015-16"] == "CLE" and ch["2003-04"] == "DET" and ch["2019-20"] == "LAL" and ch["2023-24"] == "BOS"


def test_ad_bicimi_ve_gercek_takim_adi_kara_listesi():
    assert dm.champion_label("1995-96", "CHI") == "Chicago '96" and dm.champion_label("1999-00", "LAL") == "Los Angeles '00"
    banned = ["Bulls", "Lakers", "Celtics", "Spurs", "Pistons", "Heat", "Warriors", "Rockets", "Mavericks", "Bucks", "Cavaliers", "Raptors",
              "Nuggets", "Thunder", "SuperSonics", "Knicks", "Sixers", "76ers", "Kings", "Suns", "Hawks", "Nets", "Hornets", "Pacers", "Jazz", "Magic"]
    for abbr in dm.CITY:
        for season in ("1989-90", "2024-25"):
            lab = dm.champion_label(season, abbr)
            assert lab.endswith(f"'{season[-2:]}") and not any(b.lower() in lab.lower() for b in banned)
    t = AM.dm_team({"label": "Chicago '96"})
    assert t["name"] == "Chicago '96" and "Bulls" not in json.dumps(t)


def test_sampiyon_destesi_12_ve_eksik_kadro_tamamlanir(pool):
    full = dm.champion_deck(pool, "CHI")
    assert len(full["deck"]) == 12 and not full["filled"] and all(c["team"] == "CHI" for c in full["deck"])
    small = [c for c in pool if c["team"] != "CHI"] + [c for c in pool if c["team"] == "CHI"][:7]
    d = dm.champion_deck(small, "CHI")
    assert len(d["deck"]) == 12 and len(d["filled"]) == 5 and len({c["player_id"] for c in d["deck"]}) == 12


def test_merdiven_sirasi_deterministik_kilit_ilerleme(env, pool):
    c, st = env
    champs = [{"season": f"{1990 + i}-{str(91 + i)[-2:]}", "abbr": a} for i, a in enumerate(ABBRS)]
    l1 = dm.build_ladder(champs, "abc123", lambda s: pool, n=6)
    l2 = dm.build_ladder(champs, "abc123", lambda s: pool, n=6)
    assert [r["label"] for r in l1] == [r["label"] for r in l2] and [r["power"] for r in l1] == sorted(r["power"] for r in l1)
    assert [r["rung"] for r in l1] == list(range(6))
    # misafir: ?seed=, ilerleme istemcide
    g = c.get("/api/arcade/duel/history/ladder", params={"seed": "abcdef12"}).json()
    assert len(g["rungs"]) == 10 and g["persisted"] is False and g["rungs"][0]["locked"] is False and g["rungs"][1]["locked"] is True
    assert all(len(r["five"]) == 5 for r in g["rungs"]) and "abbr" not in g["rungs"][0]
    _, deck = day_deck(c)
    ids = [x["id"] for x in deck]
    assert c.post("/api/arcade/duel/history/start", json={"rung": 3, "deck": ids, "seed": "abcdef12"}).status_code == 403          # kilitli
    # girişli: kalıcı tohum + basamak kazanınca ilerler
    st["uid"] = 1
    lad = c.get("/api/arcade/duel/history/ladder").json()
    assert lad["persisted"] and lad["unlocked"] == 0 and c.get("/api/arcade/duel/history/ladder").json()["seed"] == lad["seed"]
    assert c.post("/api/arcade/duel/history/start", json={"rung": 1, "deck": ids}).status_code == 403
    r = c.post("/api/arcade/duel/history/start", json={"rung": 0, "deck": ids})
    assert r.status_code == 200 and r.json()["opponent"]["name"] == lad["rungs"][0]["label"]
    frames = play(c, lambda mid: f"/api/arcade/duel/history/{mid}/move", r.json(), None)
    res = frames[-1]["result"]
    after = c.get("/api/arcade/duel/history/ladder").json()
    assert after["unlocked"] == (1 if res["won"] else 0) and res["unlocked"] == after["unlocked"]
    with DB.get_conn() as conn:
        assert conn.execute("SELECT rung FROM duel_ladder WHERE user_id=1").fetchone()[0] == (1 if res["won"] else 0)
