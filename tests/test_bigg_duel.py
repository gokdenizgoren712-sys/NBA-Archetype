# -*- coding: utf-8 -*-
"""Big Games / Düello single backend: takım kimliği, AI destesi, hazır desteler, tam maç API, gizlilik, kayıt + replay."""

import json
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

import api.db as DB  # noqa: E402
from api import arcade as AR  # noqa: E402
from api.auth import get_optional_user  # noqa: E402
from src.arcade import cards as C  # noqa: E402
from src.arcade import duel as D  # noqa: E402
from src.arcade import match as M  # noqa: E402
from src.arcade import match_ai as AI  # noqa: E402
from src.arcade import teams as T  # noqa: E402

SEASON = "2020-21"
REAL_NBA_NICK = {"hawks", "celtics", "nets", "hornets", "bulls", "cavaliers", "cavs", "mavericks", "mavs", "nuggets",
                 "pistons", "warriors", "rockets", "pacers", "clippers", "lakers", "grizzlies", "heat", "bucks",
                 "timberwolves", "wolves", "pelicans", "knicks", "thunder", "magic", "76ers", "sixers", "suns",
                 "trail blazers", "blazers", "kings", "spurs", "raptors", "jazz", "wizards", "supersonics", "sonics",
                 "bullets", "bobcats"}
REAL_NBA_CITY = {"atlanta", "boston", "brooklyn", "charlotte", "chicago", "cleveland", "dallas", "denver", "detroit",
                 "golden state", "houston", "indiana", "indianapolis", "los angeles", "memphis", "miami", "milwaukee",
                 "minnesota", "new orleans", "new york", "oklahoma city", "orlando", "philadelphia", "phoenix",
                 "portland", "sacramento", "san antonio", "toronto", "utah", "washington", "seattle", "new jersey"}
REAL_NBA_ABBR = {"ATL", "BOS", "BKN", "CHA", "CHI", "CLE", "DAL", "DEN", "DET", "GSW", "HOU", "IND", "LAC", "LAL", "MEM",
                 "MIA", "MIL", "MIN", "NOP", "NYK", "OKC", "ORL", "PHI", "PHX", "POR", "SAC", "SAS", "TOR", "UTA", "WAS"}


@pytest.fixture(autouse=True)
def _ref(monkeypatch):
    monkeypatch.setattr(C, "_salary_ref", lambda: np.linspace(0.2, 0.85, 200))


def synth(n=500, seed=5) -> pd.DataFrame:
    r = np.random.default_rng(seed)
    rows = []
    for i in range(n):
        row = {"PLAYER_ID": 5000 + i, "PLAYER_NAME": f"P{i}", "TEAM_ABBREVIATION": "AAA", "POSITION": C._POSITIONS[i % 5],
               "GP": int(r.integers(40, 83)), "AGE": 22 + i % 12, "overall_score": float(r.uniform(0.2, 0.85)),
               "primary_arch": C.NOUNS[i % 12], "OBPM": float(r.normal(0, 2)), "DBPM": float(r.normal(0, 1.5))}
        for k in C.NOUNS + C.MODIFIERS:
            row[f"score_{k}"] = float(r.uniform(0, 1))
        rows.append(row)
    return pd.DataFrame(rows)


@pytest.fixture(scope="module")
def pool():
    return C.make_cards(synth(), SEASON, False)


# ── takım kimliği ───────────────────────────────────────────────────────────────
def test_takim_kara_liste_ve_determinizm():
    assert len(T.CITIES) >= 40 and len(T.MASCOTS) >= 40
    assert not {m.lower() for m in T.MASCOTS} & REAL_NBA_NICK
    assert not {c.lower() for c in T.CITIES} & REAL_NBA_CITY
    for c in T.CITIES:
        assert "".join(ch for ch in c if ch.isalpha())[:3].upper() not in REAL_NBA_ABBR, c
    for i in range(200):
        t = T.team_identity(f"s{i}")
        assert t == T.team_identity(f"s{i}")
        city, _, mascot = t["name"].rpartition(" ")
        assert city.lower() not in REAL_NBA_CITY and mascot.lower() not in REAL_NBA_NICK
        assert len(t["short"]) == 3 and len(t["colors"]) == 2 and all(c.startswith("#") and len(c) == 7 for c in t["colors"])
        assert t["badge"]["shape"] in T.SHAPES and t["badge"]["stripe"] in T.STRIPES and len(t["badge"]["monogram"]) == 2
    assert len({T.team_identity(f"s{i}")["name"] for i in range(200)}) > 100


# ── AI destesi + hazır desteler ─────────────────────────────────────────────────
@pytest.mark.parametrize("level", D.LEVELS)
def test_ai_deck_tavan_benzersiz(pool, level):
    for seed in ("a", "b", "c"):
        d = D.ai_deck(pool, seed, level)
        assert len(d) == M.DECK_SIZE and sum(c["salary"] for c in d) <= M.SALARY_CAP
        assert len({c["player_id"] for c in d}) == M.DECK_SIZE
        assert D.ai_deck(pool, seed, level) == d          # deterministik
        if level != "easy":
            assert {"carrier", "finisher", "defense"} <= {c["class_group"] for c in d}


def test_ai_deck_zor_orta_kolaydan_guclu(pool):
    p = {lv: np.mean([D.best_five_power(D.ai_deck(pool, f"x{i}", lv)) for i in range(6)]) for lv in D.LEVELS}
    assert p["hard"] >= p["medium"] * 0.98 and p["medium"] > p["easy"]


def test_hazir_desteler_gecerli(pool):
    ps = D.preset_decks(pool, SEASON)
    assert [p["name"] for p in ps] == ["Pace & Space", "Defense First", "Star Power", "Chemistry", "Balanced"]
    for p in ps:
        M.validate_deck(p["cards"])
        assert p["salary"] <= M.SALARY_CAP and p["card_ids"] == [c["id"] for c in p["cards"]]
        assert p["team"]["name"] and p == D.preset_decks(pool, SEASON)[ps.index(p)]


# ── API ───────────────────────────────────────────────────────────────────────
@pytest.fixture()
def api(monkeypatch, pool):
    path = Path(tempfile.mkdtemp(prefix="bigg_")) / "t.db"
    monkeypatch.setattr(DB, "DB_PATH", path)
    DB.init_db()
    with DB.get_conn() as c:
        c.executemany("INSERT INTO users(id,email,username,hashed_password) VALUES(?,?,?,'x')", [(1, "a@t", "selin"), (2, "b@t", "deniz")])
    byid = {c["id"]: c for c in pool}
    monkeypatch.setattr(C, "build_cards", lambda s: pool if s == SEASON else [])
    monkeypatch.setattr(C, "card_by_id", lambda i: byid.get(i))
    monkeypatch.setattr(AR.season_data, "current_season", lambda: SEASON)
    monkeypatch.setattr(AR, "_DUELS", D.Store())
    app = FastAPI(); app.include_router(AR.router)
    state = {"uid": None}
    app.dependency_overrides[get_optional_user] = lambda: ({"sub": str(state["uid"])} if state["uid"] else None)
    return TestClient(app), state


def _human_deck(pool):
    return [c["id"] for c in D.preset_decks(pool, SEASON)[2]["cards"]]


def play_out(c, mid, view, side=0):
    """İnsan = orta bot; hamleleri HTTP'den gönderir. Son yanıtı döner."""
    last, guard = None, 0
    st_view = view
    while st_view["phase"] != "done" and guard < 200:
        # bot_move durum ister: görünümden asgari durum kur
        mv = _move_from_view(st_view)
        r = c.post(f"/api/arcade/duel/single/{mid}/move", json={"move": mv})
        assert r.status_code == 200, r.text
        last = r.json(); st_view = last["view"]; guard += 1
    return last


def _move_from_view(v):
    deck = {c["id"]: c for c in v["deck"]}
    if v["phase"] == "lineup":
        top = sorted(v["available"], key=lambda cid: -(deck[cid]["off"] + deck[cid]["dfn"]))[:5]
        return {"type": "lineup", "lineup": top, "tactic": "pace_space"}
    m = v["matchup"]
    assert m["your_turn"]
    # savunmacı: sırada olmayan en iyi SAV; hücumcu: rakip beşlide atanmamış ilk
    used_d = set(m["pairs"][0].values()); used_a = set(m["pairs"][0].keys())
    d = next(cid for cid in sorted(v["lineup"], key=lambda cid: -deck[cid]["dfn"]) if cid not in used_d)
    a = next(cid for cid in v["opp_lineup"] if cid not in used_a)
    return {"type": "assign", "defender": d, "attacker": a}


def test_presets_endpoint(api):
    c, _ = api
    r = c.get("/api/arcade/duel/presets", params={"season": SEASON}).json()
    assert len(r["presets"]) == 5 and r["salary_cap"] == M.SALARY_CAP
    assert c.get("/api/arcade/duel/presets", params={"season": "1900-01"}).status_code == 404


def test_tam_single_mac_ve_kayit_replay(api, pool):
    c, state = api
    state["uid"] = 1
    deck_ids = _human_deck(pool)
    r = c.post("/api/arcade/duel/single", json={"deck": deck_ids, "level": "hard"})
    assert r.status_code == 200, r.text
    j = r.json(); mid = j["match_id"]
    assert j["opponent"]["name"] and j["view"]["phase"] in ("lineup", "matchup") and "seed" not in j["view"]
    assert j["view"]["opp_submitted"] is True          # AI gizli beşlisini hemen verdi ama içeriği görünmez
    assert j["view"]["opp_revealed"] == [] and j["view"]["opp_lineup"] == []
    last = play_out(c, mid, j["view"])
    v = last["view"]
    assert v["phase"] == "done" and v["winner"] in (0, 1) and "seed" in v and last["saved"] is True
    assert last["new_log"] is not None
    # arcade_runs kaydı + replay aynı skor
    with DB.get_conn() as conn:
        row = conn.execute("SELECT * FROM arcade_runs WHERE game='duel'").fetchone()
    assert row["user_id"] == 1 and row["mode"] == "single-hard" and row["score"] == v["score"][0] - v["score"][1]
    det = json.loads(row["detail_json"])
    assert [c["id"] for c in det["deck_cards"]] == det["deck"] and [c["id"] for c in det["ai_deck_cards"]] == det["ai_deck"]
    # replay kart ANLIK GÖRÜNTÜSÜNDEN (card_by_id değil): havuz değişse de aynı sonuç
    st = M.replay(det["deck_cards"], det["ai_deck_cards"], det["seed"], det["moves"])
    assert st["score"] == v["score"] and st["winner"] == det["winner"]
    # ikinci kayıt yok
    assert c.get(f"/api/arcade/duel/single/{mid}").json()["view"]["phase"] == "done"
    with DB.get_conn() as conn:
        assert conn.execute("SELECT COUNT(*) FROM arcade_runs WHERE game='duel'").fetchone()[0] == 1


def test_girissiz_kaydedilmez(api, pool):
    c, _ = api
    j = c.post("/api/arcade/duel/single", json={"deck": _human_deck(pool), "level": "easy"}).json()
    last = play_out(c, j["match_id"], j["view"])
    assert last["view"]["phase"] == "done" and last["saved"] is False
    with DB.get_conn() as conn:
        assert conn.execute("SELECT COUNT(*) FROM arcade_runs").fetchone()[0] == 0


def test_rakip_kartlari_oynanmadan_gorunmez(api, pool):
    c, _ = api
    j = c.post("/api/arcade/duel/single", json={"deck": _human_deck(pool), "level": "medium"}).json()
    ai_ids = None
    mv = _move_from_view(j["view"])
    v = c.post(f"/api/arcade/duel/single/{j['match_id']}/move", json={"move": mv}).json()["view"]
    shown = {x["id"] for x in v["opp_revealed"]}
    assert len(shown) == 5 and v["opp_deck_size"] == 12
    assert "deck" not in str(v.get("opp_lineup", "")) and set(v["opp_lineup"]) == shown
    rec = AR._DUELS.m[j["match_id"]]
    ai_ids = {x["id"] for x in rec["decks"][1]}
    assert shown < ai_ids and len(ai_ids - shown) == 7
    mine = {x["id"] for x in v["deck"]}      # AI aynı kartı da seçmiş olabilir (serbest havuz) → yalnız kendi destemde geçenler hariç
    blob = json.dumps({k: x for k, x in v.items() if k != "deck"})
    assert all(i not in blob for i in ai_ids - shown - mine)


def test_gecersiz_hamle_ve_deste(api, pool):
    c, _ = api
    j = c.post("/api/arcade/duel/single", json={"deck": _human_deck(pool), "level": "easy"}).json()
    mid = j["match_id"]
    assert c.post(f"/api/arcade/duel/single/{mid}/move", json={"move": {"type": "lineup", "lineup": ["x"], "tactic": "zone"}}).status_code == 400
    assert c.post(f"/api/arcade/duel/single/{mid}/move", json={"move": {"type": "zzz"}}).status_code == 400
    assert c.get("/api/arcade/duel/single/nope").status_code == 404
    ids = _human_deck(pool)
    assert c.post("/api/arcade/duel/single", json={"deck": ids[:-1] + [ids[0]], "level": "easy"}).status_code == 400
    assert c.post("/api/arcade/duel/single", json={"deck": ids[:-1] + ["1:2020-21"], "level": "easy"}).status_code == 404
    assert c.post("/api/arcade/duel/single", json={"deck": ids, "level": "nightmare"}).status_code == 422
    rich = sorted(pool, key=lambda x: -x["salary"])[:12]
    assert c.post("/api/arcade/duel/single", json={"deck": [x["id"] for x in rich], "level": "easy"}).status_code == 400


def test_maci_baskasi_goremez(api, pool):
    c, state = api
    state["uid"] = 1
    mid = c.post("/api/arcade/duel/single", json={"deck": _human_deck(pool), "level": "easy"}).json()["match_id"]
    state["uid"] = 2
    assert c.get(f"/api/arcade/duel/single/{mid}").status_code == 404
    assert c.post(f"/api/arcade/duel/single/{mid}/move", json={"move": {"type": "zzz"}}).status_code == 404


def test_depo_temizlik_tavan_ve_hiz_siniri(pool):
    t = [0.0]
    s = D.Store(clock=lambda: t[0], max_matches=2)
    deck = D.preset_decks(pool, SEASON)[0]["cards"]
    ai = D.ai_deck(pool, "z", "easy")
    a, _ = s.create(deck, ai, "easy", None, SEASON)
    s.create(deck, ai, "easy", None, SEASON)
    with pytest.raises(D.DuelError) as e:
        s.create(deck, ai, "easy", None, SEASON)
    assert e.value.status == 503
    t[0] += D.IDLE_SECONDS + 1
    s.create(deck, ai, "easy", None, SEASON)       # boştakiler temizlendi
    assert a not in s.m
    assert [s.limited("k", "create") for _ in range(D.CREATE_BURST + 1)][-1] is True


def test_strength_endpoint_ve_salary_cap(api, pool):
    c, _ = api
    ids = _human_deck(pool)
    r = c.post("/api/arcade/duel/strength", json={"card_ids": ids}).json()
    assert len(r["lineup"]) == 5 and set(r["lineup"]) <= set(ids) and r["salary_cap"] == M.SALARY_CAP
    assert {"power", "affinity", "chem", "mult", "pillars"} <= set(r["strength"])
    five = c.post("/api/arcade/duel/strength", json={"card_ids": r["lineup"]}).json()
    assert five["strength"]["mult"] == r["strength"]["mult"]
    assert c.post("/api/arcade/duel/strength", json={"card_ids": ids[:3]}).json()["strength"] is None
    assert c.post("/api/arcade/duel/strength", json={"card_ids": ["1:2020-21"] * 5}).status_code == 404
    assert c.post("/api/arcade/duel/single", json={"deck": ids, "level": "easy"}).json()["salary_cap"] == M.SALARY_CAP


def test_seasons_endpoint(api, monkeypatch):
    c, _ = api
    monkeypatch.setattr(C, "seasons_available", lambda: ["2020-21", "2019-20"])
    r = c.get("/api/arcade/duel/seasons").json()
    assert r["seasons"] == ["2020-21", "2019-20"] and r["current"] == SEASON and r["salary_cap"] == M.SALARY_CAP


def test_ai_destesi_insan_oyuncularini_secmez(api, pool):
    c, _ = api
    ids = _human_deck(pool)
    mine = {int(i.split(":")[0]) for i in ids}
    for _ in range(6):
        j = c.post("/api/arcade/duel/single", json={"deck": ids, "level": "hard"}).json()
        rec = AR._DUELS.m[j["match_id"]]
        assert not mine & {x["player_id"] for x in rec["decks"][1]}


def test_strength_pair_fit(api, pool):
    c, _ = api
    r = c.post("/api/arcade/duel/strength", json={"card_ids": _human_deck(pool)}).json()
    assert 1 <= len(r["pair_fit"]) <= 3 and all({"a", "b", "affinity"} <= set(p) and p["a"] in r["lineup"] for p in r["pair_fit"])
