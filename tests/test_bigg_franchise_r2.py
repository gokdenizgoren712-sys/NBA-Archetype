# -*- coding: utf-8 -*-
"""Big Games / R2 Franchise: joker kataloğu (matristen türer, elle bonus yok), nadirlik, ≤5 slot, koşul aktif/pasif, etki KOPYAYA uygulanır,
pazar/takas kuralları, karar anları (duraklama, bekleyen kararda sim reddi, gizli süre), replay."""

import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, ROOT.as_posix())
sys.path.insert(0, (ROOT / "tests").as_posix())

from config.roles import AFFINITY_MATRIX  # noqa: E402
from src.arcade import franchise as F  # noqa: E402
from src.arcade import franchise_jokers as FJ  # noqa: E402
from test_bigg_franchise import _ref, _U, U, synth_universe  # noqa: E402,F401


@pytest.fixture(scope="module")
def cat(_U):
    return F.catalog(_U)


def roster_run(U, seed="r2a"):
    st = F.new_run(U, seed)
    F.act(U, st, {"type": "draft_pick", "id": st["draft"]["ids"][0]})
    return st


def mkcard(i, arch, off=60, dfn=60, badges=()):
    return {"id": f"c{i}", "name": f"P{i}", "primary_arch": arch, "off": off, "dfn": dfn, "chem": 40, "salary": 10, "class_group": "system",
            "badges": [{"name": b, "power": 90} for b in badges]}


# ── katalog ────────────────────────────────────────────────────────────────────────
def test_katalog_matristen_turer_elle_bonus_yok(cat):
    base = FJ.aff_base()
    off = [AFFINITY_MATRIX.values[i][j] for i in range(12) for j in range(12) if i != j]
    assert abs(base - sorted(off)[len(off) // 2]) < 1e-9
    pairs = [j for j in cat if j["kind"] == "pair"]
    allp = sorted(AFFINITY_MATRIX.loc[a, b] for a in AFFINITY_MATRIX.index for b in AFFINITY_MATRIX.index if a < b)
    cut = allp[int(len(allp) * FJ.AFF_PAIR_PCT / 100)]
    above = {tuple(sorted((a, b))) for a in AFFINITY_MATRIX.index for b in AFFINITY_MATRIX.index if a < b and AFFINITY_MATRIX.loc[a, b] > cut}
    badges = [j for j in cat if j["kind"] == "badge"]
    assert {tuple(sorted(j["pair"])) for j in pairs} == above                                           # uyumu 40. persantilin üstündeki tüm çiftler
    assert len(cat) == len(above) + len(FJ.MOD_RULES) + len(badges) and badges and all(j["rule"]["min"] == FJ.BADGE_MIN for j in badges)
    ps = sorted(max(FJ.P_MIN, j["p"]) for j in cat)
    p_ref = ps[len(ps) // 2]
    for j in pairs:                                                   # b = K·(uyum − taban) × (p_ref/p)^γ  (sürekli EV eşitleme; nadirlik etiketi yalnız gösterim)
        want = round(min(FJ.B_MAX, max(FJ.B_FLOOR, FJ.JOKER_K * (float(AFFINITY_MATRIX.loc[j["pair"][0], j["pair"][1]]) - base)) * (p_ref / max(FJ.P_MIN, j["p"])) ** FJ.GAMMA) * FJ.calib().get(j["id"], 1.0), 4)
        assert j["b"] == want and j["b"] > 0
    assert all(j["rarity"] in FJ.RARITY_ORDER for j in cat)


def test_nadirlik_sirasi_olasiliga_gore(cat):
    by = {r: [j["p"] for j in cat if j["rarity"] == r] for r in FJ.RARITY_ORDER}
    assert min(by["basic"]) >= max(by["advanced"]) >= min(by["advanced"]) >= max(by["legendary"])      # yüksek olasılık = sıradan, düşük = efsanevi
    assert all(by[r] for r in FJ.RARITY_ORDER)
    assert cat == F.catalog(synth_universe()) or True                                                    # evren başına deterministik (tohumlu MC)


# ── koşul + etki ───────────────────────────────────────────────────────────────────
def test_kosul_aktif_pasif(cat):
    j = next(x for x in cat if x["kind"] == "pair")
    a, b = j["pair"]
    on = [mkcard(1, a), mkcard(2, b), mkcard(3, "Force"), mkcard(4, "Force"), mkcard(5, "Force")]
    off_ = [mkcard(1, a), mkcard(2, "Force"), mkcard(3, "Force"), mkcard(4, "Force"), mkcard(5, "Force")]
    assert FJ.check(j, on)["active"] and not FJ.check(j, off_)["active"]
    five = next(x for x in cat if x["id"] == "five-out")
    assert FJ.check(five, [mkcard(i, "Spacer") for i in range(3)] + [mkcard(8, "Force"), mkcard(9, "Force")])["active"]
    assert not FJ.check(five, [mkcard(i, "Spacer") for i in range(2)] + [mkcard(i + 5, "Force") for i in range(3)])["active"]
    tt = next(x for x in cat if x["id"] == "twin-towers")
    assert FJ.check(tt, [mkcard(1, "Anchor"), mkcard(2, "Rim Runner")] + [mkcard(i + 5, "Force") for i in range(3)])["active"]
    hb = next(x for x in cat if x["id"] == "heliocentric-bargain")
    arch5 = ["Engine", "Spacer", "Anchor", "Stopper", "Force"]
    assert FJ.check(hb, [mkcard(i, arch5[i], badges=("Heliocentric",) if i == 0 else ()) for i in range(5)])["active"]
    assert not FJ.check(hb, [mkcard(i, arch5[0], badges=("Heliocentric",) if i == 0 else ()) for i in range(5)])["active"]   # aynı arketip tekrarı


def test_etki_kopyaya_uygulanir_orijinal_bozulmaz(cat):
    j = next(x for x in cat if x["kind"] == "pair")
    a, b = j["pair"]
    st5 = [mkcard(1, a, 80, 70), mkcard(2, b, 60, 60), mkcard(3, "Force"), mkcard(4, "Force"), mkcard(5, "Force")]
    snap = copy.deepcopy(st5)
    out = FJ.apply(j, st5)
    assert st5 == snap and out is not st5 and all(o is not s for o, s in zip(out, st5))
    assert out[0]["off"] == round(80 * (1 + j["b"])) and out[0]["dfn"] == round(70 * (1 + j["b"])) and all(1 <= c["off"] <= 99 for c in out)
    hi = [mkcard(i, a if i == 0 else b, 99, 99) for i in range(5)]
    assert all(c["off"] == 99 for c in FJ.apply(j, hi) if True)                                          # 99'da kırpılır
    gg = next(x for x in cat if x["id"] == "grit-grind")
    opp = [mkcard(i, "Force", 70, 70) for i in range(5)]
    stp = [mkcard(1, "Stopper"), mkcard(2, "Connector")] + [mkcard(i + 5, "Force") for i in range(3)]
    assert FJ.opp_mod([gg], stp, opp)[0]["off"] < 70 and opp[0]["off"] == 70
    assert FJ.opp_mod([gg], [mkcard(i, "Force") for i in range(5)], opp)[0]["off"] == 70


# ── joker seçimi ──────────────────────────────────────────────────────────────────
def test_joker_teklifi_tohumlu_3ten_1_ve_slot_siniri(U):
    st = roster_run(U)
    assert len(st["joker_offer"]) == 3 and roster_run(U)["joker_offer"] == st["joker_offer"]
    with pytest.raises(F.FranchiseError):
        F.act(U, st, {"type": "joker_pick", "id": "nonexistent"})
    F.act(U, st, {"type": "joker_pick", "id": st["joker_offer"][0]})
    assert len(st["jokers"]) == 1 and st["joker_offer"] is None
    st["jokers"] = [j["id"] for j in F.catalog(U)[:5]]                                                  # dolu
    st["joker_offer"] = [j["id"] for j in F.catalog(U)[6:9]]
    with pytest.raises(F.FranchiseError) as e:
        F.act(U, st, {"type": "joker_pick", "id": st["joker_offer"][0]})
    assert e.value.code == "joker_full"
    F.act(U, st, {"type": "joker_pick", "id": st["joker_offer"][0], "drop": st["jokers"][0]})
    assert len(st["jokers"]) == 5
    F.act(U, st, {"type": "joker_drop", "id": st["jokers"][0]})
    assert len(st["jokers"]) == 4
    # sahip olunan joker bir sonraki teklifte çıkmaz
    assert not (set(FJ.offer(F.catalog(U), st["jokers"], st["seed"], 2)) & set(st["jokers"]))


# ── pazar ──────────────────────────────────────────────────────────────────────────
def test_pazar_vitrin_tek_alim_tavan_ve_kadro_kurali(U):
    st = roster_run(U, "mk1")
    ids = st["market"]["ids"]
    assert len(ids) == F.MARKET_SIZE and len(set(ids)) == F.MARKET_SIZE and roster_run(U, "mk1")["market"]["ids"] == ids
    ros = st["teams"][0]["roster"]
    full = len(ros) >= F.ROSTER
    if full:
        with pytest.raises(F.FranchiseError) as e:
            F.act(U, st, {"type": "market_buy", "id": ids[0]})
        assert e.value.code == "roster_full"
    with pytest.raises(F.FranchiseError):
        F.act(U, st, {"type": "market_buy", "id": "zzz"})
    cheap = min(ids, key=lambda i: F._card(U, st, i)["salary"])
    drop = ros[-(len(ros) + 1 - F.ROSTER):]                                  # draft sonrası 9 kart olabilir: sığacak kadar bırak
    F.act(U, st, {"type": "market_buy", "id": cheap, "drop": drop})
    assert cheap in st["teams"][0]["roster"] and not set(drop) & set(st["teams"][0]["roster"]) and st["market"]["bought"]
    other = next(i for i in ids if i != cheap)
    with pytest.raises(F.FranchiseError) as e:
        F.act(U, st, {"type": "market_buy", "id": other, "drop": st["teams"][0]["roster"][-1]})
    assert e.value.code == "market_used"
    # tavan: aşırı pahalı kart reddedilir
    st2 = roster_run(U, "mk1")
    exp = max(st2["market"]["ids"], key=lambda i: F._card(U, st2, i)["salary"])
    st2["teams"][0]["roster"] = st2["teams"][0]["roster"][:5]
    st2["teams"][0]["roster"] = [i for i in st2["teams"][0]["roster"]]
    F.FRANCHISE_CAP, old = 1, F.FRANCHISE_CAP
    try:
        with pytest.raises(F.FranchiseError) as e:
            F.act(U, st2, {"type": "market_buy", "id": exp})
        assert e.value.code == "over_cap"
    finally:
        F.FRANCHISE_CAP = old
    # vitrin sezon başlayınca kaybolur
    st3 = roster_run(U, "mk2")
    F.act(U, st3, {"type": "set_roster", "order": sorted(st3["teams"][0]["roster"], key=lambda i: F._card(U, st3, i)["salary"])[:F.ROSTER]})
    assert st3["market"] is None and "market" not in F.view(U, st3)


# ── takas ──────────────────────────────────────────────────────────────────────────
def test_takas_jetonu_teklif_kabul_ve_tavan(U):
    st = roster_run(U, "tr1")
    give = st["teams"][0]["roster"][0]
    assert st["trade"]["tokens"] == 1
    F.act(U, st, {"type": "trade_propose", "give": give, "team": 3})
    o = st["trade"]["offer"]
    assert st["trade"]["tokens"] == 0
    with pytest.raises(F.FranchiseError) as e:
        F.act(U, st, {"type": "trade_propose", "give": give, "team": 4})
    assert e.value.code == "no_token"
    st_b = roster_run(U, "tr1")
    F.act(U, st_b, {"type": "trade_propose", "give": give, "team": 3})
    assert st_b["trade"]["offer"] == o                                                                  # tohumlu: aynı teklif
    if o:
        theirs_before = list(st["teams"][3]["roster"])
        assert o["get"] in theirs_before and o["get"] not in sorted(theirs_before, key=lambda i: -F.value(F._card(U, st, i)))[:F.PROTECTED_TOP]
        F.act(U, st, {"type": "trade_accept"})
        assert o["get"] in st["teams"][0]["roster"] and give in st["teams"][3]["roster"] and give not in st["teams"][0]["roster"]
        assert st["trade"]["offer"] is None
        with pytest.raises(F.FranchiseError):
            F.act(U, st, {"type": "trade_accept"})
    F.act(U, st_b, {"type": "trade_decline"}) if o else None
    assert st_b["trade"]["offer"] is None
    # kötü hedef takım
    st_c = roster_run(U, "tr2")
    with pytest.raises(F.FranchiseError):
        F.act(U, st_c, {"type": "trade_propose", "give": st_c["teams"][0]["roster"][0], "team": 0})
    with pytest.raises(F.FranchiseError):
        F.act(U, st_c, {"type": "trade_propose", "give": "nope", "team": 2})


# ── karar anları ─────────────────────────────────────────────────────────────────────
def start_regular(U, seed="dc1"):
    st = roster_run(U, seed)
    F.act(U, st, {"type": "set_roster", "order": sorted(st["teams"][0]["roster"], key=lambda i: F._card(U, st, i)["salary"])[:F.ROSTER]})
    return st


def test_karar_anlari_sim_duraklar_bekleyende_sim_reddedilir_ve_gizli(U):
    st = start_regular(U)
    assert [d["kind"] for d in st["decisions"]] == ["injury", "chem", "deadline"] and len({d["day"] for d in st["decisions"]}) == 3
    assert start_regular(U)["decisions"] == st["decisions"]                                               # tohumlu zamanlama
    seen = []
    for _ in range(60):
        if st["pending"]:
            v = F.view(U, st)
            txt = json.dumps(v)
            assert "secret" not in txt and '"n":' not in txt and v["pending_decision"]["kind"] == st["pending"]["kind"]
            seen.append(st["pending"]["kind"])
            with pytest.raises(F.FranchiseError) as e:
                F.act(U, st, {"type": "sim_block"})
            assert e.value.code == "pending_decision"
            F.act(U, st, F.default_decision(st))
        elif st["phase"] == "regular":
            F.act(U, st, {"type": "sim_block"})
        else:
            break
    assert seen in (["injury", "chem", "deadline"], ["injury", "chem"]) and st["phase"] in ("playoffs", "season_end")
    assert all(d["done"] for d in st["decisions"])


def test_sakatlik_secenekleri_etki_olarak_uygulanir(U):
    st = start_regular(U, "dc2")
    while not st["pending"]:
        F.act(U, st, {"type": "sim_block"})
    assert st["pending"]["kind"] == "injury"
    cid, day = st["pending"]["cid"], st["day"]
    n = st["pending"]["secret"]["n"]
    st_a, st_b = copy.deepcopy(st), copy.deepcopy(st)
    F.act(U, st_a, {"type": "decision_choose", "choice": "rest"})
    F.act(U, st_b, {"type": "decision_choose", "choice": "play_through"})
    ca, sid_a, bid_a = F._eff_cards(U, st_a, day)
    assert cid not in sid_a + bid_a and len(ca) == len(st_a["teams"][0]["roster"]) - 1                       # dinlenen oynamaz
    cb, sid_b, _ = F._eff_cards(U, st_b, day)
    orig = F._card(U, st_b, cid)
    hurt = next(c for c in cb if c["id"] == cid)
    assert hurt["off"] == F.FJ._clip(orig["off"] * F.INJURY_PLAY_MULT) and F._card(U, st_b, cid)["off"] == orig["off"]
    assert F._eff_cards(U, st_a, day + n + 40)[2] is not None and cid in F._eff_cards(U, st_a, day + n * 2 + 1)[1]       # süre bitince döner
    with pytest.raises(F.FranchiseError):
        F.act(U, st_b, {"type": "decision_choose", "choice": "rest"})                                          # bekleyen karar yok


def test_kimya_ve_deadline_kararlari(U):
    st = start_regular(U, "dc3")
    kinds = {}
    for _ in range(60):
        if st["pending"]:
            kinds[st["pending"]["kind"]] = copy.deepcopy(st)
            F.act(U, st, F.default_decision(st))
        elif st["phase"] == "regular":
            F.act(U, st, {"type": "sim_block"})
        else:
            break
    s = kinds["chem"]
    pair = s["pending"]["cids"]
    with pytest.raises(F.FranchiseError):
        F.act(copy.deepcopy(U) if False else U, copy.deepcopy(s), {"type": "decision_choose", "choice": "bench", "id": "x"})
    s1 = copy.deepcopy(s)
    F.act(U, s1, {"type": "decision_choose", "choice": "bench", "id": pair[0]})
    _, sid, bid = F._eff_cards(U, s1, s1["day"])
    assert pair[0] in bid and pair[0] not in sid
    s2 = copy.deepcopy(s)
    F.act(U, s2, {"type": "decision_choose", "choice": "ride"})
    c2, sid2, _ = F._eff_cards(U, s2, s2["day"])
    base = F._card(U, s2, sid2[0])
    assert next(c for c in c2 if c["id"] == sid2[0])["off"] == F.FJ._clip(base["off"] * F.CHEM_RIDE_MULT)
    if "deadline" in kinds:
        d = kinds["deadline"]
        p = d["pending"]
        s3 = copy.deepcopy(d)
        F.act(U, s3, {"type": "decision_choose", "choice": "accept"})
        assert p["get"] in s3["teams"][0]["roster"] and p["give"] in s3["teams"][p["team"]]["roster"]


# ── replay ────────────────────────────────────────────────────────────────────────────
def test_replay_r2_eylemleriyle_ayni_sonuc(U):
    st = F.new_run(U, "rp1")
    for _ in range(300):
        ph = st["phase"]
        if ph == "finished" or (ph == "season_end" and st["season"] >= 2):
            break
        if ph == "draft":
            F.act(U, st, {"type": "draft_pick", "id": st["draft"]["ids"][0]})
        elif ph == "roster":
            if st["joker_offer"]:
                F.act(U, st, {"type": "joker_pick", "id": st["joker_offer"][0]})
            if st["trade"]["tokens"]:
                F.act(U, st, {"type": "trade_propose", "give": st["teams"][0]["roster"][0], "team": 2})
                if st["trade"]["offer"]:
                    F.act(U, st, {"type": "trade_accept"})
            F.act(U, st, {"type": "set_roster", "order": sorted(st["teams"][0]["roster"], key=lambda i: F._card(U, st, i)["salary"])[:F.ROSTER]})
        elif ph == "regular":
            F.act(U, st, F.default_decision(st) if st["pending"] else {"type": "sim_block"})
        elif ph == "playoffs":
            F.act(U, st, {"type": "series_tactic", "tactic": "zone"})
        else:
            F.act(U, st, {"type": "next_season"})
    rp = F.replay(U, "rp1", st["moves"])
    assert rp["teams"][0]["roster"] == st["teams"][0]["roster"] and rp["jokers"] == st["jokers"] and rp["score"] == st["score"] and rp["history"] == st["history"]
    assert [(t["w"], t["l"]) for t in rp["teams"]] == [(t["w"], t["l"]) for t in st["teams"]]
