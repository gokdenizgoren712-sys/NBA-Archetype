# -*- coding: utf-8 -*-
"""Big Games / R3 Franchise backend: ödüller + skor + hanedan, meta ağaç (statü artırmaz), koç yan değişimi, era havuzu, capped modu,
günlük koşu (tohum gizliliği, tek deneme, replay doğrulaması), 10 sezonluk koşu replay."""

import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, ROOT.as_posix())
sys.path.insert(0, (ROOT / "tests").as_posix())

import api.arcade as AR  # noqa: E402
import api.arcade_franchise_meta as AFM  # noqa: E402
import api.db as DB  # noqa: E402
from src.arcade import franchise as F  # noqa: E402
from src.arcade import franchise_jokers as FJ  # noqa: E402
from src.arcade import franchise_meta as FM  # noqa: E402
from test_bigg_franchise import _franchise_on, _ref, _U, U, api, drive, sim_step, synth_universe  # noqa: E402,F401
from test_bigg_franchise_r2 import mkcard  # noqa: E402


def to_playoffs(U, st):
    for _ in range(400):
        if st["phase"] == "playoffs":
            return
        if st["phase"] == "draft":
            F.act(U, st, {"type": "draft_pick", "id": st["draft"]["ids"][0]})
        elif st["phase"] == "roster":
            F.act(U, st, {"type": "set_roster", "order": sorted(st["teams"][0]["roster"], key=lambda i: F._card(U, st, i)["salary"])[:F.ROSTER]})
        elif st["phase"] == "regular":
            sim_step(U, st)
        else:
            return


# ── γ (sürekli EV eşitleme) ─────────────────────────────────────────────────────────
def test_gamma_terimi_matristen_ve_p_den_turer(_U):
    cat = F.catalog(_U)
    ps = sorted(max(FJ.P_MIN, j["p"]) for j in cat)
    p_ref = ps[len(ps) // 2]
    from config.roles import AFFINITY_MATRIX as A
    base = FJ.aff_base()
    for j in cat:
        if j["kind"] == "pair":
            raw = max(FJ.B_FLOOR, FJ.JOKER_K * (float(A.loc[j["pair"][0], j["pair"][1]]) - base))
            assert j["b"] == round(min(FJ.B_MAX, raw * (p_ref / max(FJ.P_MIN, j["p"])) ** FJ.GAMMA) * FJ.calib().get(j["id"], 1.0), 4)
    assert 0 <= FJ.GAMMA <= 1.5


# ── ödüller / skor / hanedan ─────────────────────────────────────────────────────────
def test_odul_mvp_all_league_ve_hanedan_skoru(U):
    st = F.new_run(U, "aw1")
    assert st["total"] == F.SEASONS == 10 and st["mode"] == "campaign"
    to_playoffs(U, st)
    po = st["playoffs"]
    po["user_in"] = True                                                                              # _finish_playoffs yalnız alanları okur
    base = copy.deepcopy(st)
    for streak0, want_streak in ((0, 1), (1, 2), (2, 3)):
        s2 = copy.deepcopy(base)
        s2["streak"] = streak0
        s2["playoffs"]["bracket"], s2["playoffs"]["hs"]["0"]["rounds"] = [0], 4                           # oyuncu şampiyon
        F._finish_playoffs(U, s2)
        h = s2["history"][-1]
        assert h["title"] and h["streak"] == want_streak
        title = F.SCORE_TITLE * (1 + F.DYNASTY_STEP * (want_streak - 1))
        assert h["points"] == round(F.SCORE_ROUND * 4 + title + (F.SCORE_MVP if h["mvp_you"] else 0) + F.SCORE_ALL_LEAGUE * h["all_league_you"])
        assert len(h["all_league"]) == 5 and len(set(h["all_league"])) == 5 and h["mvp"]["id"] in h["all_league"]            # MVP ilk beşte
    lost = copy.deepcopy(base)
    lost["streak"] = 2
    lost["playoffs"]["bracket"], lost["playoffs"]["hs"]["0"]["rounds"] = [1], 1
    F._finish_playoffs(U, lost)
    assert lost["streak"] == 0 and not lost["history"][-1]["title"]                                  # seri kopar
    # ödül sıralaması deterministik ve katkıya göre azalan
    a1, a2 = F._awards(U, base), F._awards(U, copy.deepcopy(base))
    assert a1 == a2


def test_dort_sampiyon_serisi_50_dort_puan_formulu():
    # saf aritmetik: ardışık 1..3 şampiyonluk = 100, 125, 150
    assert [F.SCORE_TITLE * (1 + F.DYNASTY_STEP * (k - 1)) for k in (1, 2, 3)] == [100, 125, 150]


# ── meta ağaç: statü artırmaz ──────────────────────────────────────────────────────────
def test_koc_yan_degisim_toplami_sifir_ve_orijinal_bozulmaz():
    assert FM.COACH_SHIFT > 0
    for cid, c in FM.COACH_BY_ID.items():
        om, dm = FM.coach_mult(cid)
        if c["tag"]:
            assert abs((om - 1) + (dm - 1)) < 1e-12                                                    # toplam değişim sıfır
        else:
            assert (om, dm) == (1.0, 1.0)
    assert FM.coach_mult("steve-kerr")[0] > 1 > FM.coach_mult("steve-kerr")[1]                       # OFF GURU
    assert FM.coach_mult("tom-thibodeau")[1] > 1 > FM.coach_mult("tom-thibodeau")[0]                 # DEF GURU


def test_kilitler_statu_artirmaz_ayni_kartlar_ayni_statu(U):
    plain = F.new_run(U, "mt1")
    for opts in ({"coach": "steve-kerr"}, {"coach": "tom-thibodeau", "scout4": True}):
        st = F.new_run(U, "mt1", "campaign", opts)
        assert [t["roster"] for t in st["teams"]] == [t["roster"] for t in plain["teams"]]            # kadro/AI aynı
        assert st["draft"]["ids"][:3] == plain["draft"]["ids"][:3]                                     # 4. aday yalnız ek seçenek
        assert len(st["draft"]["ids"]) == len(plain["draft"]["ids"]) + (1 if opts.get("scout4") else 0)
        for cid in plain["teams"][0]["roster"]:
            assert F._card(U, st, cid) == F._card(U, plain, cid)                                      # kart statüleri birebir aynı
    # koç yalnız maçta starter KOPYALARINDA yan değişim yapar
    st = F.new_run(U, "mt1", "campaign", {"coach": "steve-kerr"})
    F.act(U, st, {"type": "draft_pick", "id": st["draft"]["ids"][0]})
    snap = copy.deepcopy([F._card(U, st, i) for i in st["teams"][0]["roster"]])
    cards, sid, _ = F._eff_cards(U, st, 0)
    first = cards[0]
    base = F._card(U, st, sid[0])
    assert first["off"] == FJ._clip(base["off"] * 1.03) and first["dfn"] == FJ._clip(base["dfn"] * 0.97)
    assert snap == [F._card(U, st, i) for i in st["teams"][0]["roster"]]


def test_era_havuzu_siniri_ve_capped_modu(U):
    st = F.new_run(U, "era1", "era-00s")
    y0, y1 = FM.ERAS["00s"]
    ids = [i for t in st["teams"] for i in t["roster"]] + st["draft"]["ids"]
    assert ids and all(y0 <= F.year_of(F._card(F._scope(U, st), st, i)["season"]) <= y1 for i in ids)
    assert st["era"] == "00s" and F._scope(U, st) is not U
    for _ in range(6):
        if st["phase"] != "draft" and st["phase"] != "roster":
            break
        if st["phase"] == "draft":
            F.act(U, st, {"type": "draft_pick", "id": st["draft"]["ids"][0]})
        else:
            F.act(U, st, {"type": "set_roster", "order": sorted(st["teams"][0]["roster"], key=lambda i: F._card(U, st, i)["salary"])[:F.ROSTER]})
    cap = F.new_run(U, "cp1", "capped")
    ccap = int(F.FRANCHISE_CAP * F.CAPPED_FRAC)
    assert cap["cap"] == ccap and F._cap(cap) == ccap and F.view(U, cap)["cap"] == ccap
    sal = sorted(c["salary"] for c in U.all)
    thr = sal[int(len(sal) * F.CAPPED_BAND_Q)]
    assert all(F._card(U, cap, i)["salary"] <= thr for i in cap["teams"][0]["roster"])                # yalnız en ucuz maaş bandı
    assert sum(F._card(U, cap, i)["salary"] for i in cap["teams"][0]["roster"]) <= ccap
    assert F._cap(F.new_run(U, "cp1")) == F.FRANCHISE_CAP
    assert all(F._team_cap(t) == F.FRANCHISE_CAP for t in cap["teams"][1:])                          # capped tavanı YALNIZ oyuncuya; AI normal tavanda
    assert sum(F._card(U, cap, i)["salary"] for t in cap["teams"][1:] for i in t["roster"]) > 19 * ccap * 0.9


def test_meta_normalize_ve_gunluk_kilitler_kapali():
    assert FM.normalize_opts("daily", {"coach": "steve-kerr", "scout4": True}) == {"coach": None, "scout4": False}
    with pytest.raises(ValueError):
        FM.normalize_opts("campaign", {"coach": "nobody"})
    assert FM.required_unlocks("era-90s", {"coach": "steve-kerr", "scout4": True}) == ["coach", "scout4", "era-90s"]
    assert FM.meta_points(1480) == 15 and FM.meta_points(40) == 0


# ── API: meta ağaç ────────────────────────────────────────────────────────────────────
def test_api_meta_puan_kilit_akisi(api, monkeypatch):
    c, state = api
    c.app.include_router(AFM.router)
    assert c.get("/api/arcade/franchise/meta").status_code in (401, 403)                           # giriş zorunlu
    from api.auth import get_current_user
    c.app.dependency_overrides[get_current_user] = lambda: {"sub": "1"}
    state["uid"] = 1
    m = c.get("/api/arcade/franchise/meta").json()
    assert m["points"] == 0 and m["unlocks"] == [] and "coach" in m["catalog"] and len(m["coaches"]) == 40
    assert c.post("/api/arcade/franchise/meta/unlock", json={"key": "scout4"}).status_code == 402          # puan yetmez
    assert c.post("/api/arcade/franchise/new", json={"mode": "capped"}).status_code == 403                 # kilitli mod
    assert c.post("/api/arcade/franchise/new", json={"coach": "steve-kerr"}).status_code == 403
    assert c.post("/api/arcade/franchise/new", json={"mode": "daily"}).status_code == 400
    assert c.post("/api/arcade/franchise/meta/unlock", json={"key": "bogus"}).status_code == 422
    with DB.get_conn() as conn:
        conn.execute("INSERT INTO franchise_meta(user_id,points,unlocks_json) VALUES(1,12,'[]')")
    for k in ("scout4", "coach"):
        assert c.post("/api/arcade/franchise/meta/unlock", json={"key": k}).status_code == 200
    assert c.post("/api/arcade/franchise/meta/unlock", json={"key": "capped"}).status_code == 402          # 12 − 5 − 3 = 4 < 6
    m = c.get("/api/arcade/franchise/meta").json()
    assert m["points"] == 4 and set(m["unlocks"]) == {"scout4", "coach"}
    assert c.post("/api/arcade/franchise/meta/unlock", json={"key": "scout4"}).status_code == 409
    j = c.post("/api/arcade/franchise/new", json={"coach": "steve-kerr", "scout4": True})
    assert j.status_code == 200 and len(j.json()["view"]["draft"]["candidates"]) == 4 and j.json()["view"]["coach"] == "steve-kerr"
    # misafir: kilit yok
    c.app.dependency_overrides.pop(get_current_user, None)
    state["uid"] = None
    assert c.post("/api/arcade/franchise/new", json={"coach": "steve-kerr"}).status_code == 403
    assert c.post("/api/arcade/franchise/new").status_code == 200


# ── API: günlük koşu ──────────────────────────────────────────────────────────────────
def drive_to(c, rid, tok, view, stop, steps=600):
    for _ in range(steps):
        if view["phase"] == "finished" or stop(view):
            return view
        ph = view["phase"]
        if ph == "draft":
            a = {"type": "draft_pick", "id": view["draft"]["candidates"][0]["card"]["id"]}
        elif ph == "roster":
            a = {"type": "set_roster", "order": [x["id"] for x in sorted(view["roster"], key=lambda x: x["salary"])[:F.ROSTER]]}
        elif ph == "regular":
            pd_ = view.get("pending_decision")
            a = {"type": "decision_choose", "choice": pd_["options"][0], **({"id": pd_["cards"][0]["id"]} if pd_["kind"] == "chem" else {})} if pd_ else {"type": "sim_block"}
        elif ph == "playoffs":
            a = {"type": "series_tactic", "tactic": "zone"}
        else:
            a = {"type": "next_season"}
        r = c.post(f"/api/arcade/franchise/{rid}/act", json={"token": tok, "action": a})
        if r.status_code != 200:
            return r
        view = r.json()["view"]
    raise AssertionError


def test_api_gunluk_tek_deneme_tohum_gizli_ve_replay_dogrulama(api, monkeypatch):
    c, state = api
    c.app.include_router(AFM.router)
    monkeypatch.setattr(AFM, "SECRET_KEY", "fr-test-secret")
    from src.arcade.common import day_key
    day = day_key()
    seed = FM.daily_seed(day, "fr-test-secret")
    t0 = c.get("/api/arcade/franchise/daily/today").json()
    assert t0["played"] is None and not t0["started"] and t0["seasons"] == 5 and seed not in json.dumps(t0)
    j = c.post("/api/arcade/franchise/daily/start")
    assert j.status_code == 200
    j = j.json()
    assert j["view"]["mode"] == "daily" and j["view"]["seasons"] == 5 and seed not in json.dumps(j)
    again = c.post("/api/arcade/franchise/daily/start").json()                                   # yarım kalan: aynı koşu
    assert again["run_id"] == j["run_id"] and again["token"] != j["token"]
    assert c.get("/api/arcade/franchise/daily/today").json()["started"] is True
    # sezon 5 başında dur: skoru DB'de sahtele → bitişte 409
    v = drive_to(c, j["run_id"], again["token"], again["view"], lambda v: v["phase"] == "season_end" and v["season"] == 5)
    assert not hasattr(v, "status_code") and v["phase"] == "season_end"
    assert seed not in json.dumps(v)
    with DB.get_conn() as conn:
        st = json.loads(conn.execute("SELECT state_json FROM franchise_runs WHERE id=?", (j["run_id"],)).fetchone()["state_json"])
        good = copy_state = json.dumps(st)
        st["score"] += 777
        conn.execute("UPDATE franchise_runs SET state_json=? WHERE id=?", (json.dumps(st), j["run_id"]))
    bad = c.post(f"/api/arcade/franchise/{j['run_id']}/act", json={"token": again["token"], "action": {"type": "next_season"}})
    assert bad.status_code == 409
    with DB.get_conn() as conn:
        assert conn.execute("SELECT COUNT(*) FROM franchise_daily WHERE finished=1").fetchone()[0] == 0
        conn.execute("UPDATE franchise_runs SET state_json=? WHERE id=?", (good, j["run_id"]))
    ok = c.post(f"/api/arcade/franchise/{j['run_id']}/act", json={"token": again["token"], "action": {"type": "next_season"}})
    assert ok.status_code == 200 and ok.json()["view"]["phase"] == "finished" and "seed" not in ok.json()["view"]
    assert seed not in ok.text
    final = ok.json()["view"]["score"]
    t1 = c.get("/api/arcade/franchise/daily/today").json()
    assert t1["played"]["score"] == final and t1["played"]["rank"] == 1 and seed not in json.dumps(t1)
    assert c.post("/api/arcade/franchise/daily/start").status_code == 409                          # günde tek deneme
    board = c.get("/api/arcade/franchise/daily/board").json()
    assert board["entries"] == [{"rank": 1, "name": "Guest", "score": final}] and seed not in json.dumps(board)
    with DB.get_conn() as conn:
        row = conn.execute("SELECT detail_json FROM franchise_daily WHERE finished=1").fetchone()
    assert seed not in row["detail_json"]


# ── 10 sezonluk koşu replay ───────────────────────────────────────────────────────────
def test_on_sezonluk_kosu_replay_ve_emeklilik_uc_durumlari(U):
    st = F.new_run(U, "ten1")
    for _ in range(3000):
        ph = st["phase"]
        if ph == "finished":
            break
        if ph == "draft":
            F.act(U, st, {"type": "draft_pick", "id": st["draft"]["ids"][0]})
        elif ph == "roster":
            if st["joker_offer"]:
                full = len(st["jokers"]) >= FJ.MAX_JOKERS
                F.act(U, st, {"type": "joker_pick", "id": st["joker_offer"][0], **({"drop": st["jokers"][0]} if full else {})})        # dolu slotta değiştir
            F.act(U, st, {"type": "set_roster", "order": sorted(st["teams"][0]["roster"], key=lambda i: F._card(U, st, i)["salary"])[:F.ROSTER]})
        elif ph == "regular":
            sim_step(U, st)
        elif ph == "playoffs":
            F.act(U, st, {"type": "series_tactic", "tactic": "zone"})
        else:
            F.act(U, st, {"type": "next_season"})
            for t in st["teams"]:                                                                        # kadro tamamlama uç durumu: herkes ≥5 kartla devam
                assert len(t["roster"]) >= F.STARTERS
    assert st["phase"] == "finished" and len(st["history"]) == 10 and st["season"] == 10
    assert all(len(h["all_league"]) == 5 for h in st["history"])
    rp = F.replay(U, "ten1", st["moves"])
    assert rp["score"] == st["score"] and rp["history"] == st["history"]


def test_ai_draft_ve_serbest_oyuncu_oyuncuyla_ayni_ekonomi(U):
    """R3b: sezon geçişinde AI takımlar ters standings sırasıyla 1 çaylak draft eder + tavan altındaysa 1 serbest oyuncu imzalar; kadro ≤8, tavan aşılmaz."""
    st = F.new_run(U, "aie1")
    to_playoffs(U, st)
    while st["phase"] == "playoffs":
        F.act(U, st, {"type": "series_tactic", "tactic": "zone"})
    assert st["phase"] == "season_end"
    before = {t["i"]: set(t["roster"]) for t in st["teams"]}
    F.act(U, st, {"type": "next_season"})
    assert st["season"] == 2 and st["prev_order"][-1] != st["prev_order"][0] and sorted(st["prev_order"]) == list(range(F.TEAMS))
    changed = 0
    for t in st["teams"][1:]:
        assert len(t["roster"]) <= F.ROSTER and F._salary(F._cards(U, st, t["roster"])) <= F._team_cap(t)
        changed += t["roster"] != sorted(before[t["i"]]) and set(t["roster"]) != before[t["i"]]
    assert changed >= 10                                                                         # çoğu AI takım kadrosunu yeniledi
    drafted = set(st["draft"]["ids"])
    assert not drafted & {i for t in st["teams"][1:] for i in t["roster"]}                       # oyuncunun adayları AI'ya gitmedi


def test_joker_kalibrasyon_dosyasi_katsayilari_aralikta():
    if not FJ.CALIB_FILE.exists():
        pytest.skip("kalibrasyon dosyası yok")
    d = json.loads(FJ.CALIB_FILE.read_text())
    assert d["coef"] and all(FJ.CALIB_RANGE[0] <= c <= FJ.CALIB_RANGE[1] for c in d["coef"].values())
    assert d["generated"] and d["script"].endswith("--calibrate")


def test_draft_lottery_kotu_sezon_nadirlik_agirligini_yukseltir(U):
    """R3c: aday çekim ağırlığı RARITY_WEIGHT^(1+K·(0,5−pos)); en kötü sezon (pos 0) üs 1,5, en iyi (pos 1) üs 0,5 (formül yorumlu, kart değeri elle yok)."""
    st = F.new_run(U, "lot1")
    assert F._standing_pos(st) == 0.5
    st["prev_order"] = [0] + [i for i in range(1, F.TEAMS)]
    assert F._standing_pos(st) == 0.0
    st["prev_order"] = [i for i in range(1, F.TEAMS)] + [0]
    assert F._standing_pos(st) == 1.0
    top = {r: 0 for r in ("legend", "star", "starter", "rotation", "bench")}
    for pos_order, key in (([0] + list(range(1, F.TEAMS)), "bad"), (list(range(1, F.TEAMS)) + [0], "good")):
        n = 0
        for k in range(120):
            s2 = F.new_run(U, f"lot{k}")
            s2["season"] = 2
            s2["prev_order"] = pos_order
            F._open_draft(U, s2)
            n += sum(F._card(U, s2, i)["rarity"] in ("legend", "star", "starter") for i in s2["draft"]["ids"])
        top[key] = n
    assert top["bad"] > top["good"]                                                              # kötü sezon → daha iyi adaylar


def test_joker_teklifi_agirlikli_ve_arketip_tekrari_yok(U):
    cat = F.catalog(U)
    seen = set()
    for season in range(1, 40):
        ids = FJ.offer(cat, [], "of1", season)
        js = [j for j in cat if j["id"] in ids]
        assert len(ids) == FJ.OFFER_N
        for a in range(len(js)):
            for b in range(a + 1, len(js)):
                assert not (FJ._archs(js[a]) & FJ._archs(js[b]))                                 # aynı arketipi paylaşan iki joker birlikte sunulmaz
        seen |= set(ids)
    assert len(seen) > 10
    low = {j["id"]: dict(j, c=0.3) if j["id"] == cat[0]["id"] else dict(j, c=1.0) for j in cat}
    cnt = sum(cat[0]["id"] in FJ.offer(list(low.values()), [], "of2", k) for k in range(300))
    ref = sum(cat[1]["id"] in FJ.offer(list(low.values()), [], "of2", k) for k in range(300))
    assert cnt < ref                                                                              # düşük c_j (çok seçilen) daha seyrek teklif edilir


def test_rozet_jokeri_ve_saha_avantaji(U):
    cat = F.catalog(U)
    bj = next(j for j in cat if j["kind"] == "badge")
    badge = bj["rule"]["badge"]
    on = [mkcard(i, "Force", badges=(badge,) if i < 2 else ()) for i in range(5)]
    off = [mkcard(i, "Force", badges=(badge,) if i < 1 else ()) for i in range(5)]
    assert FJ.check(bj, on)["active"] and not FJ.check(bj, off)["active"] and bj["b"] <= FJ.B_MAX                 # ≥2 starter rozetli; b tavanlı
    out = FJ.apply(bj, on)
    assert out[0]["off"] == FJ._clip(60 * (1 + bj["b"])) and on[0]["off"] == 60
    # saha avantajı: ev sahibi starter kopyaları ×(1+HOME_MULT); orijinal kartlar bozulmaz
    st = F.new_run(U, "home1")
    F.act(U, st, {"type": "draft_pick", "id": st["draft"]["ids"][0]})
    snap = copy.deepcopy([F._card(U, st, i) for i in st["teams"][0]["roster"]])
    F._user_game(U, st, 1, "h:1", home=True)
    F._user_game(U, st, 1, "h:2", home=False)
    assert snap == [F._card(U, st, i) for i in st["teams"][0]["roster"]]
    # yüksek tohum 1-2-5-7. maçlarda ev sahibi; hızlı seri modeli deterministik
    assert F.HOME_GAMES == (0, 1, 4, 6) and F.HOME_EDGE > 0 and 0 < F.HOME_MULT < 0.1
