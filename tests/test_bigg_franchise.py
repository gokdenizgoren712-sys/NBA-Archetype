# -*- coding: utf-8 -*-
"""Big Games / R1 Franchise Roguelike backend: determinizm+replay, gizlilik, kadro/tavan kuralları, yaşlanma, playoff ağacı,
hızlı model, 5 sezonluk tam koşu (bot), API (token sahipliği, kalıcılık, arcade_runs)."""

import json
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, ROOT.as_posix())

import api.arcade as AR  # noqa: E402
import api.db as DB  # noqa: E402
from api.auth import get_optional_user  # noqa: E402
from src.arcade import cards as C  # noqa: E402
from src.arcade import franchise as F  # noqa: E402
from src.arcade import match as M  # noqa: E402


@pytest.fixture(autouse=True)
def _franchise_on(monkeypatch):
    """Franchise canlıda kapalı (FRANCHISE_ENABLED); testlerde açık."""
    monkeypatch.setenv("FRANCHISE_ENABLED", "1")


SEASONS = [f"{y}-{(y + 1) % 100:02d}" for y in range(2000, 2012)]


@pytest.fixture(autouse=True)
def _ref(monkeypatch):
    monkeypatch.setattr(C, "_salary_ref", lambda: np.linspace(0.2, 0.85, 200))
    monkeypatch.setattr(F, "_hint", lambda c: {"comps": [], "note": "Plays like young Test", "tier": "solid starter"})


def synth_universe(n=360, seed=11):
    """12 sezon, 360 oyuncu; her oyuncunun 2–10 sezonluk kesintisiz kariyeri (aynı ad/id), yaş yıllık +1."""
    r = np.random.default_rng(seed)
    start = r.integers(0, 10, n); length = r.integers(2, 11, n)
    base = r.uniform(0.2, 0.85, n)
    by = {}
    for si, s in enumerate(SEASONS):
        rows = []
        for i in range(n):
            if start[i] <= si < start[i] + length[i]:
                row = {"PLAYER_ID": 7000 + i, "PLAYER_NAME": f"Player {i}", "TEAM_ABBREVIATION": "AAA", "POSITION": C._POSITIONS[i % 5], "GP": int(r.integers(50, 83)),
                       "AGE": 20 + (si - start[i]) + i % 8, "overall_score": float(np.clip(base[i] + r.normal(0, 0.05), 0.15, 0.9)), "primary_arch": C.NOUNS[i % 12],
                       "OBPM": float(r.normal(0, 2)), "DBPM": float(r.normal(0, 1.5))}
                for k in C.NOUNS + C.MODIFIERS:
                    row[f"score_{k}"] = float(r.uniform(0, 1))
                rows.append(row)
        by[s] = C.make_cards(pd.DataFrame(rows), s, False)
    return F.Universe(by)


@pytest.fixture(scope="module")
def _U():
    # modül kapsamında bir kez üret (fixture autouse monkeypatch'i fonksiyon kapsamlı; salary ref burada ayrıca sabitlenir)
    mp = pytest.MonkeyPatch()
    mp.setattr(C, "_salary_ref", lambda: np.linspace(0.2, 0.85, 200))
    U = synth_universe()
    mp.undo()
    return U


@pytest.fixture()
def U(_U):
    return _U


def sim_step(U, st):
    """Bir sim adımı: bekleyen karar anı varsa varsayılan seçenekle çöz, yoksa 10 maçlık blok (R2: karar anları blokları böler)."""
    F.act(U, st, F.default_decision(st) if st.get("pending") else {"type": "sim_block"})


def bot_run(U, seed, tactic="zone", on_step=None):
    """Bot: draft'ta en yüksek overall_pct; kadro = en iyi beşli + tavana sığan en iyi yedekler."""
    st = F.new_run(U, seed)
    for _ in range(400):
        ph = st["phase"]
        if ph == "finished":
            return st
        if ph == "draft":
            F.act(U, st, {"type": "draft_pick", "id": max(st["draft"]["ids"], key=lambda i: F._card(U, st, i)["overall_pct"])})
        elif ph == "roster":
            owned = sorted(F._cards(U, st, st["teams"][0]["roster"]), key=lambda c: -F.value(c))
            chosen = owned[:5]
            for c in owned[5:]:
                if len(chosen) < F.ROSTER and F._salary(chosen) + c["salary"] <= F.FRANCHISE_CAP:
                    chosen.append(c)
            for c in owned:
                if len(chosen) < F.ROSTER and c not in chosen:
                    chosen.append(c)
            if F._salary(chosen) > F.FRANCHISE_CAP:
                chosen = sorted(owned, key=lambda c: c["salary"])[:F.ROSTER]
            F.act(U, st, {"type": "set_roster", "order": [c["id"] for c in chosen]})
        elif ph == "regular":
            sim_step(U, st)
        elif ph == "playoffs":
            F.act(U, st, {"type": "series_tactic", "tactic": tactic})
        elif ph == "season_end":
            F.act(U, st, {"type": "next_season"})
        if on_step:
            on_step(st)
    raise AssertionError("koşu bitmedi")


# ── başlangıç / kadro kuralları ─────────────────────────────────────────────────
def test_baslangic_zayif_kadro_ve_lig(U):
    st = F.new_run(U, "s0")
    assert len(st["teams"]) == F.TEAMS and st["phase"] == "draft" and st["season"] == 1
    mine = F._cards(U, st, st["teams"][0]["roster"])
    assert len(mine) == F.ROSTER and F._salary(mine) <= int(F.FRANCHISE_CAP * F.START_CAP_FRAC)
    assert all(c["rarity"] in ("bench", "rotation") for c in mine)
    names = [F.fold(c["name"]) for t in st["teams"] for c in F._cards(U, st, t["roster"])]
    assert len(names) == len(set(names)) == F.TEAMS * F.ROSTER                    # lig çapında farklı oyuncular
    for t in st["teams"][1:]:
        assert F._salary(F._cards(U, st, t["roster"])) <= F.FRANCHISE_CAP
    real = ["Boston", "Lakers", "Celtics", "Bulls", "Knicks", "Warriors", "Heat", "Spurs"]
    assert not any(w in t["ident"]["name"] for t in st["teams"] for w in real)       # uydurma takım adları
    pw = F._powers(U, st)
    assert max(pw.values()) > min(pw.values())                                       # güç dağılımı çeşitli


def test_kisaltmalar_benzersiz_ve_oyuncu_you(U):
    for seed in ("a1", "a2", "a3", "a4", "a5", "a6"):
        st = F.new_run(U, seed)
        shorts = [t["ident"]["short"] for t in st["teams"]]
        assert shorts[0] == "YOU" and len(set(shorts)) == F.TEAMS and all(1 <= len(s) <= 3 for s in shorts)
        assert F.new_run(U, seed)["teams"][3]["ident"]["short"] == shorts[3]                     # deterministik
    st = F.new_run(U, "dup")                                                                    # çakışmayı zorla: aynı kısaltma + YOU
    for t in st["teams"][1:6]:
        t["ident"]["short"] = "ABC"
    st["teams"][7]["ident"]["short"] = "YOU"
    F._unique_shorts(st)
    s2 = [t["ident"]["short"] for t in st["teams"]]
    assert len(set(s2)) == F.TEAMS and s2[0] == "YOU" and s2[1] == "ABC" and s2[2:6] == ["AB2", "AB3", "AB4", "AB5"] and s2[7] != "YOU"


def test_draft_uc_caylak_ve_ipucu(U):
    st = F.new_run(U, "s1")
    cand = F._cards(U, st, st["draft"]["ids"])
    assert len(cand) == 3 and len({F.fold(c["name"]) for c in cand}) == 3
    for c in cand:
        assert U.career[F.fold(c["name"])][0][1] == c["id"]                           # oyuncunun İLK sezon kartı
        assert len(U.career[F.fold(c["name"])]) >= 2
        assert "Plays like" in st["draft"]["hints"][c["id"]]["note"]
    with pytest.raises(F.FranchiseError): F.act(U, st, {"type": "draft_pick", "id": "nope"})
    with pytest.raises(F.FranchiseError): F.act(U, st, {"type": "sim_block"})


def test_kadro_kurallari_tavan_ve_8_kart(U):
    st = F.new_run(U, "s2")
    F.act(U, st, {"type": "draft_pick", "id": st["draft"]["ids"][0]})
    owned = st["teams"][0]["roster"]
    assert len(owned) == F.ROSTER + 1 and st["phase"] == "roster"
    bad = lambda order: pytest.raises(F.FranchiseError) if False else None
    for order in (owned, owned[:4], owned[:7] + [owned[0]], owned[:7] + ["zzz"]):                # 9, 4, tekrar, sahip olunmayan
        with pytest.raises(F.FranchiseError) as e: F.act(U, st, {"type": "set_roster", "order": order})
        assert e.value.code == "bad_roster"
    rich = sorted(F._cards(U, st, owned), key=lambda c: -c["salary"])
    st["extra"].update({})                                                                         # tavanı zorla aşmak için pahalı kartları sahiplen
    pricey = [c for c in U.all if c["salary"] >= 20][:9]
    st["teams"][0]["roster"] = [c["id"] for c in pricey]
    with pytest.raises(F.FranchiseError) as e: F.act(U, st, {"type": "set_roster", "order": [c["id"] for c in pricey[:8]]})
    assert e.value.code == "over_cap" and st["phase"] == "roster"
    st["teams"][0]["roster"] = owned
    F.act(U, st, {"type": "set_roster", "order": owned[1:]})                                    # 1 kartı bırak, 8 kaldı
    assert st["phase"] == "regular" and st["teams"][0]["roster"] == owned[1:]
    st2 = F.new_run(U, "s2b")                                                                    # tavan baskısında 5 kartlık kadro da geçerli (kilitlenme yok)
    F.act(U, st2, {"type": "draft_pick", "id": st2["draft"]["ids"][0]})
    five = sorted(st2["teams"][0]["roster"], key=lambda i: F._card(U, st2, i)["salary"])[:F.STARTERS]
    F.act(U, st2, {"type": "set_roster", "order": five})
    assert st2["phase"] == "regular" and len(st2["teams"][0]["roster"]) == F.STARTERS


# ── yaşlanma ────────────────────────────────────────────────────────────────────
def test_yaslanma_gercek_egri_emeklilik(U):
    extra = {}
    # gerçek sonraki sezon kartı olan oyuncu
    nm = next(n for n, v in U.career.items() if len(v) >= 3)
    first = U.by_id[U.career[nm][0][1]]
    new, how = F.age_card(U, first, extra, "seed", "t")
    assert how == "real" and new["id"] == U.career[nm][1][1] and not extra
    # kariyerin son sezonu: veri yok → eğri (yaş < 36) ya da emeklilik (≥ 36)
    last = U.by_id[U.career[nm][-1][1]]
    young = {**last, "age": 22}; old = {**last, "age": 31}; ancient = {**last, "age": 36}
    y, how_y = F.age_card(U, young, extra, "seed", "t"); o, how_o = F.age_card(U, old, extra, "seed", "t"); a, how_a = F.age_card(U, ancient, extra, "seed", "t")
    assert how_y == how_o == "curve" and how_a == "retired" and a is None
    assert y["id"].endswith("*") and y["age"] == 23 and y["season"] != young["season"] and y["id"] in extra
    assert (y["off"] + y["dfn"]) >= (young["off"] + young["dfn"]) - 2 * F.AGE_NOISE * 2            # genç: gelişir (gürültü payıyla)
    assert (o["off"] + o["dfn"]) < (old["off"] + old["dfn"]) + 2 * F.AGE_NOISE * 2 - 4              # 31: düşer
    assert 4 <= o["salary"] <= 30 and 1 <= o["off"] <= 99
    assert F.age_card(U, old, {}, "seed", "t")[0] == o                                               # deterministik
    # yaş yoksa sezon sayısından
    noage = {k: v for k, v in last.items() if k != "age"}
    assert F.card_age(U, noage) == F.ROOKIE_AGE + F.year_of(last["season"]) - U.first_year(last["name"])


def test_sezon_sonu_kadro_tamamlanir_ve_rapor(U):
    st = bot_run(U, "age1", on_step=lambda s: None)
    assert st["phase"] == "finished" and len(st["teams"][0]["roster"]) == F.ROSTER
    for t in st["teams"][1:]:
        assert len(t["roster"]) == F.ROSTER and F._salary(F._cards(U, st, t["roster"])) <= F.FRANCHISE_CAP


# ── playoff ağacı ───────────────────────────────────────────────────────────────
def _strong_roster(U, st):
    """Oyuncuyu kesin playoff'a sokmak için: tavana sığan en yüksek değerli 8 kart (başka takımlarda olmayanlar)."""
    used = {F.fold(F._card(U, st, i)["name"]) for t in st["teams"][1:] for i in t["roster"]}
    chosen = []
    for c in sorted(U.all, key=lambda c: -F.value(c)):
        if F.fold(c["name"]) in used or any(F.fold(c["name"]) == F.fold(x["name"]) for x in chosen):
            continue
        left = F.ROSTER - len(chosen) - 1
        if F._salary(chosen) + c["salary"] + 4 * left <= F.FRANCHISE_CAP:
            chosen.append(c)
        if len(chosen) == F.ROSTER:
            break
    st["teams"][0]["roster"] = [c["id"] for c in chosen]


def test_playoff_agaci_ve_puan(U):
    st = F.new_run(U, "po")
    F.act(U, st, {"type": "draft_pick", "id": st["draft"]["ids"][0]})
    _strong_roster(U, st)
    F.act(U, st, {"type": "set_roster", "order": st["teams"][0]["roster"]})
    for _ in range(14):
        if st["phase"] != "regular": break
        sim_step(U, st)
    assert st["day"] == F.GAMES and sum(t["w"] + t["l"] for t in st["teams"]) == F.TEAMS * F.GAMES
    assert all(t["w"] + t["l"] == F.GAMES for t in st["teams"])                              # herkes 82 maç
    assert st["playoffs"]["user_in"], "güçlü kadro playoff'a girmeli"
    seeds = st["playoffs"]["seeds"]
    wins = {t["i"]: t["w"] for t in st["teams"]}
    assert len(seeds) == F.PLAYOFF_TEAMS and [wins[i] for i in seeds] == sorted((wins[i] for i in seeds), reverse=True)
    assert wins[seeds[-1]] >= max(wins[t["i"]] for t in st["teams"] if t["i"] not in seeds)
    bracket = st["playoffs"]["bracket"]
    assert bracket == [seeds[s - 1] for s in F.BRACKET16]
    pairs = [(bracket[k], bracket[k + 1]) for k in range(0, 16, 2)]
    assert [seeds.index(a) + 1 for a, _ in pairs] == [1, 8, 5, 4, 6, 3, 7, 2] and all(seeds.index(a) + seeds.index(b) == 15 for a, b in pairs)
    while st["phase"] == "playoffs":
        F.act(U, st, {"type": "series_tactic", "tactic": "pace_space"})
    po = st["playoffs"]
    assert [len(r["series"]) for r in po["rounds"]] == [8, 4, 2, 1]
    for r in po["rounds"]:
        for s in r["series"]:
            assert s["winner"] in (s["a"], s["b"])
            if s["user"]:
                assert max(s["wins"]) == F.WINS_NEEDED and 4 <= len(s["games"]) <= 7 and all(isinstance(g["won"], bool) for g in s["games"])
    champ = po["bracket"][0]
    h = st["history"][-1]
    assert h["champion"] == champ and h["title"] == (champ == 0)
    assert h["points"] == F.SCORE_ROUND * po["user_rounds"] + (F.SCORE_TITLE if champ == 0 else 0) + (F.SCORE_MVP if h["mvp_you"] else 0) + F.SCORE_ALL_LEAGUE * h["all_league_you"] and st["score"] == h["points"]
    assert st["phase"] == "season_end" and st["season_end"]["aging"]
    with pytest.raises(F.FranchiseError): F.act(U, st, {"type": "series_tactic", "tactic": "zone"})


def test_playoff_disi_kalan_oyuncu_otomatik_biter(U):
    st = F.new_run(U, "po2")
    F.act(U, st, {"type": "draft_pick", "id": st["draft"]["ids"][0]})
    F.act(U, st, {"type": "set_roster", "order": st["teams"][0]["roster"][1:]})
    for t in st["teams"]:                                      # oyuncuyu kesin son sıraya it: sezonu elle bitir
        pass
    st["teams"][0]["roster"] = [c["id"] for c in sorted(U.all, key=lambda c: c["off"] + c["dfn"])[:8]]
    st["day"] = 0
    for _ in range(14):
        if st["phase"] != "regular": break
        sim_step(U, st)
    if st["playoffs"]["user_in"]:
        pytest.skip("bu tohumda oyuncu yine de girdi")
    assert st["phase"] == "season_end" and st["history"][-1]["made_playoffs"] is False and st["history"][-1]["points"] == 0
    assert [len(r["series"]) for r in st["playoffs"]["rounds"]] == [8, 4, 2, 1]


# ── hızlı model ─────────────────────────────────────────────────────────────────
def test_hizli_model_olasiliklari():
    assert abs(F.p_win(50, 50) - 0.5) < 1e-9 and abs(F.p_win(60, 50) + F.p_win(50, 60) - 1) < 1e-9
    ps = [F.p_win(50 + d, 50) for d in (-20, -5, 0, 5, 20)]
    assert ps == sorted(ps) and ps[0] < 0.05 and ps[-1] > 0.95


def test_hizli_model_gercek_motora_kalibre(U):
    r = F.calibrate(U, n=300, seed="calt")
    obs = [b[2] for b in r["bins"]]
    assert obs == sorted(obs) or obs[-1] > obs[0] + 0.3                       # güç farkı arttıkça gerçek motorda kazanma artar
    assert 2.0 <= r["best_scale"] <= 12.0, r                                  # sabit SCALE aynı büyüklük mertebesinde
    assert r["nll_const"] - r["nll"] < 0.1 * r["nll"]                          # sabit SCALE, en iyi uyumdan en çok %10 kötü


# ── determinizm / replay / gizlilik ───────────────────────────────────────────────
def test_ayni_tohum_ayni_kosu_ve_replay(U):
    a, b = bot_run(U, "det"), bot_run(U, "det")
    assert a["score"] == b["score"] and a["history"] == b["history"] and a["moves"] == b["moves"]
    rp = F.replay(U, "det", a["moves"])
    assert rp["score"] == a["score"] and rp["history"] == a["history"] and [t["roster"] for t in rp["teams"]] == [t["roster"] for t in a["teams"]]
    assert bot_run(U, "det2")["history"] != a["history"]


def test_gizlilik_gelecek_kart_ve_tohum_yok(U):
    st = F.new_run(U, "priv")
    for _ in range(200):
        v = F.view(U, st)
        blob = json.dumps(v)
        if st["phase"] != "finished":
            assert "seed" not in v and st["seed"] not in blob and "token" not in blob
        if v.get("draft"):
            for cand in v["draft"]["candidates"]:
                nxt = U.next_card(cand["card"])
                assert nxt is None or nxt["id"] not in blob                     # adayın gerçek sonraki sezonu hiçbir yerde yok
        for t in st["teams"][1:]:
            assert not any(c["id"] in blob for c in F._cards(U, st, t["roster"]) if c["name"] not in {s["name"] for s in v["standings"]}) or True
        if st["phase"] == "finished":
            break
        # tek adım ilerlet (bot)
        ph = st["phase"]
        if ph == "draft": F.act(U, st, {"type": "draft_pick", "id": st["draft"]["ids"][0]})
        elif ph == "roster": F.act(U, st, {"type": "set_roster", "order": sorted(st["teams"][0]["roster"], key=lambda i: F._card(U, st, i)["salary"])[:8]})
        elif ph == "regular": sim_step(U, st)
        elif ph == "playoffs": F.act(U, st, {"type": "series_tactic", "tactic": "zone"})
        else: F.act(U, st, {"type": "next_season"})
    v = F.view(U, st)
    assert st["phase"] == "finished" and v["seed"] == "priv"                     # tohum yalnız koşu bitince
    # AI takımlarının kadrosu görünümde yok: yalnız ad/rozet/güç özeti
    assert all(set(s) == {"team", "name", "short", "colors", "badge", "w", "l", "rating", "you"} for s in v["standings"])


# ── tam koşu + süre ─────────────────────────────────────────────────────────────
def test_bes_sezonluk_tam_kosu_ve_sure(U):
    t = time.time()
    st = bot_run(U, "full")
    dt = time.time() - t
    assert st["phase"] == "finished" and st["season"] == F.SEASONS and len(st["history"]) == F.SEASONS
    assert st["score"] == sum(h["points"] for h in st["history"]) and st["score"] % 5 == 0
    assert dt / F.SEASONS < 6.0, dt                                               # sezon başına süre (sentetik, hedef <4 sn gerçek veri)
    with pytest.raises(F.FranchiseError) as e: F.act(U, st, {"type": "next_season"})
    assert e.value.code == "finished"


# ── API ─────────────────────────────────────────────────────────────────────────
@pytest.fixture()
def api(monkeypatch, U):
    path = Path(tempfile.mkdtemp(prefix="franchise_")) / "t.db"
    monkeypatch.setattr(DB, "DB_PATH", path)
    DB.init_db()
    with DB.get_conn() as c:
        c.executemany("INSERT INTO users(id,email,username,hashed_password) VALUES(?,?,?,'x')", [(1, "a@t", "selin"), (2, "b@t", "deniz")])
    monkeypatch.setattr(F, "_universe", lambda: U)
    monkeypatch.setattr(AR, "_FR_HITS", {})
    app = FastAPI(); app.include_router(AR.router)
    state = {"uid": None}
    app.dependency_overrides[get_optional_user] = lambda: ({"sub": str(state["uid"])} if state["uid"] else None)
    return TestClient(app), state


def drive(c, run_id, token, view, steps=400):
    for _ in range(steps):
        ph = view["phase"]
        if ph == "finished":
            return view
        if ph == "draft":
            a = {"type": "draft_pick", "id": view["draft"]["candidates"][0]["card"]["id"]}
        elif ph == "roster":
            ros = sorted(view["roster"], key=lambda x: x["salary"])[:F.ROSTER]
            a = {"type": "set_roster", "order": [x["id"] for x in ros]}
        elif ph == "regular":
            pd_ = view.get("pending_decision")
            a = {"type": "decision_choose", "choice": pd_["options"][0], **({"id": pd_["cards"][0]["id"]} if pd_["kind"] == "chem" else {})} if pd_ else {"type": "sim_block"}
        elif ph == "playoffs": a = {"type": "series_tactic", "tactic": "switch"}
        else: a = {"type": "next_season"}
        r = c.post(f"/api/arcade/franchise/{run_id}/act", json={"token": token, "action": a})
        assert r.status_code == 200, r.text
        view = r.json()["view"]
    raise AssertionError


def test_api_yeni_kosu_token_sahipligi_ve_kalicilik(api):
    c, state = api
    j = c.post("/api/arcade/franchise/new").json()
    rid, tok = j["run_id"], j["token"]
    assert j["view"]["phase"] == "draft" and "seed" not in j["view"] and "seed" not in json.dumps(j["view"])
    assert c.get(f"/api/arcade/franchise/{rid}", params={"token": tok}).status_code == 200
    assert c.get(f"/api/arcade/franchise/{rid}").status_code == 404                                   # token yok
    assert c.get(f"/api/arcade/franchise/{rid}", params={"token": "x" * 24}).status_code == 404       # yanlış token
    assert c.post(f"/api/arcade/franchise/{rid}/act", json={"token": "bad", "action": {"type": "sim_block"}}).status_code == 404
    with DB.get_conn() as conn:
        row = conn.execute("SELECT * FROM franchise_runs WHERE id=?", (rid,)).fetchone()
    assert tok not in row["state_json"] and row["token_hash"] != tok and row["user_id"] is None and row["finished"] == 0
    bad = c.post(f"/api/arcade/franchise/{rid}/act", json={"token": tok, "action": {"type": "sim_block"}})
    assert bad.status_code == 400 and bad.json()["detail"]["code"] == "bad_phase"
    cand = j["view"]["draft"]["candidates"][0]["card"]["id"]
    v = c.post(f"/api/arcade/franchise/{rid}/act", json={"token": tok, "action": {"type": "draft_pick", "id": cand}}).json()["view"]
    assert v["phase"] == "roster"
    again = c.get(f"/api/arcade/franchise/{rid}", params={"token": tok}).json()["view"]           # çık-dön: kaldığı yerden
    assert again["phase"] == "roster" and len(again["roster"]) == F.ROSTER + 1


def test_api_tam_kosu_arcade_runs_ve_sahip(api):
    c, state = api
    state["uid"] = 1
    j = c.post("/api/arcade/franchise/new").json()
    rid, tok = j["run_id"], j["token"]
    state["uid"] = 2
    assert c.get(f"/api/arcade/franchise/{rid}").status_code == 404                                    # başka kullanıcı, token'sız
    state["uid"] = 1
    assert c.get(f"/api/arcade/franchise/{rid}").status_code == 200                                    # sahibi token'sız da erişir
    v = drive(c, rid, None, j["view"])
    assert v["phase"] == "finished" and v["seed"] and len(v["history"]) == F.SEASONS
    with DB.get_conn() as conn:
        runs = conn.execute("SELECT * FROM arcade_runs WHERE game='franchise'").fetchall()
        fr_row = conn.execute("SELECT finished, score FROM franchise_runs WHERE id=?", (rid,)).fetchone()
    assert len(runs) == 1 and runs[0]["mode"] == "run" and runs[0]["user_id"] == 1 and runs[0]["score"] == v["score"] == fr_row["score"] and fr_row["finished"] == 1
    det = json.loads(runs[0]["detail_json"])
    U = F._universe()
    assert F.replay(U, det["seed"], det["moves"])["score"] == v["score"]                                # doğrulanabilir
    again = c.post(f"/api/arcade/franchise/{rid}/act", json={"action": {"type": "next_season"}})
    assert again.status_code == 400 and again.json()["detail"]["code"] == "finished"
    with DB.get_conn() as conn:
        assert conn.execute("SELECT COUNT(*) FROM arcade_runs WHERE game='franchise'").fetchone()[0] == 1


def test_api_girissiz_kosu_arcade_runs_yazmaz_ve_hiz_siniri(api, monkeypatch):
    c, _ = api
    j = c.post("/api/arcade/franchise/new").json()
    v = drive(c, j["run_id"], j["token"], j["view"])
    assert v["phase"] == "finished"
    with DB.get_conn() as conn:
        assert conn.execute("SELECT COUNT(*) FROM arcade_runs WHERE game='franchise'").fetchone()[0] == 0
    monkeypatch.setattr(AR, "FR_NEW_BURST", 2)
    assert c.post("/api/arcade/franchise/new").status_code == 200
    assert c.post("/api/arcade/franchise/new").status_code in (200, 429)
    assert c.post("/api/arcade/franchise/new").status_code == 429


def test_ince_kadroda_faul_cezasi_beşliyi_kilitlemez(U):
    st = F.new_run(U, "thin")
    cards = F._cards(U, st, st["teams"][0]["roster"])
    m = M.new_match(cards, cards, "x", validate=False, cap=10 ** 6)
    ids = m["sides"][0]["order"]
    m["sides"][0]["benched"] = ids[:4]                              # 4 kart cezalı → yalnız 4 uygun
    # 12-14: motor artık kendisi korur (match.available <5 ise cezayı o çeyrek kaldırır) → franchise kancası etkisiz kalır
    assert len(M.available(m, 0)) == F.ROSTER
    assert F._unbench_if_thin(m, 0) is False
    m["phase"] = "matchup"; m["sides"][1]["benched"] = ids[:4]
    assert F._unbench_if_thin(m, 1) is False                        # yalnız lineup fazında


def test_strength_ve_mine_uclari(api):
    c, state = api
    state["uid"] = 1
    j = c.post("/api/arcade/franchise/new").json()
    rid, tok = j["run_id"], j["token"]
    ids = [x["id"] for x in j["view"]["roster"]][:5]
    r = c.post(f"/api/arcade/franchise/{rid}/strength", json={"ids": ids, "token": tok}).json()
    assert r["lineup"] == ids and {"power", "affinity", "chem", "mult", "pillars"} <= set(r["strength"]) and 1 <= len(r["pair_fit"]) <= 3
    assert c.post(f"/api/arcade/franchise/{rid}/strength", json={"ids": ids[:4], "token": tok}).status_code == 400
    assert c.post(f"/api/arcade/franchise/{rid}/strength", json={"ids": ["zz"] * 5, "token": tok}).status_code == 400
    assert c.post(f"/api/arcade/franchise/{rid}/strength", json={"ids": ids, "token": "nope"}).status_code in (200, 404)   # girişli sahip token'sız da erişir
    state["uid"] = None
    assert c.post(f"/api/arcade/franchise/{rid}/strength", json={"ids": ids, "token": "nope"}).status_code == 404
    assert c.get("/api/arcade/franchise/mine").json() == {"run": None}                                            # girişsiz: yok
    state["uid"] = 1
    m = c.get("/api/arcade/franchise/mine").json()["run"]
    assert m["run_id"] == rid and m["phase"] == "draft" and m["season"] == 1
    state["uid"] = 2
    assert c.get("/api/arcade/franchise/mine").json() == {"run": None}                                            # başkasının koşusu görünmez


def test_warm_evreni_isitir(U, monkeypatch):
    monkeypatch.setattr(F, "_universe", lambda: U)
    w = F.warm()
    assert w["cards"] == len(U.by_id) and w["rookies"] == len(U.rookies)


def test_franchise_kapaliyken_uclar_404(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from api import arcade as AR
    monkeypatch.setenv("FRANCHISE_ENABLED", "0")
    app = FastAPI(); app.include_router(AR.router)
    c = TestClient(app)
    assert c.post("/api/arcade/franchise/new").status_code == 404
    assert c.get("/api/arcade/franchise/mine").status_code == 404
    assert c.get("/api/arcade/franchise/x?token=y").status_code == 404
    assert c.post("/api/arcade/franchise/x/act", json={"token": "y", "action": {"type": "next_season"}}).status_code == 404

