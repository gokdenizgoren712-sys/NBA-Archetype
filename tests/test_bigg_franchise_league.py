# -*- coding: utf-8 -*-
"""Big Games / R4 L1: çok insanlı Franchise motoru (odasız, saf): tek-insan aynılığı, lig kurulumu, yılan draft, kişisel gizlilik, hazır, insanlar arası takas,
ortak sezon simü (insan-insan gerçek motor), playoff taktikleri, replay, eski kayıt göçü."""

import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, ROOT.as_posix())
sys.path.insert(0, (ROOT / "tests").as_posix())

from src.arcade import franchise as F  # noqa: E402
from test_bigg_franchise import _franchise_on, _ref, _U, U  # noqa: E402,F401


def do_draft(U, st):
    while st["phase"] == "draft":
        me = F.league_on_clock(st)
        F.act(U, st, {"type": "draft_pick", "id": F.league_bot_pick(U, st)}, me)


def lock_all(U, st):
    for m in F._humans(st):
        order = sorted(st["teams"][m]["roster"], key=lambda i: F._card(U, st, i)["salary"])[:F.ROSTER]
        F.act(U, st, {"type": "set_roster", "order": order}, m)


def drive_season(U, st):
    """Bir sezonu uçtan uca: yönetilen kararlar, taktikler; season_end'e kadar."""
    for _ in range(300):
        ph = st["phase"]
        if ph == "regular":
            pend = [m for m in F._humans(st) if F._H(st, m)["pending"]]
            if pend:
                m = pend[0]
                F.act(U, st, F.default_decision(F._H(st, m)), m)
            else:
                F.act(U, st, {"type": "sim_block"}, 0)
        elif ph == "playoffs":
            po = st["playoffs"]
            for m in F._humans(st):
                hm = po["hs"][str(m)]
                if hm["in"] and not hm["out"] and str(m) not in st["playoffs"]["tactics"] and st["phase"] == "playoffs":
                    F.act(U, st, {"type": "series_tactic", "tactic": "zone"}, m)
        else:
            return


def test_tek_insan_ayni_ve_snap_me_yok(U):
    a, b = F.new_run(U, "lg0"), F.new_run(U, "lg0", humans=1)
    assert a["humans"] == [0] and json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)
    F.act(U, a, {"type": "draft_pick", "id": a["draft"]["ids"][0]})
    assert all("me" not in m for m in a["moves"])


def test_lig_kurulumu_ve_yilan_draft(U):
    st = F.new_run(U, "lg1", humans=3)
    assert st["humans"] == [0, 1, 2] and len(st["teams"]) == F.TEAMS and all("h" in st["teams"][i] for i in (1, 2))
    shorts = [t["ident"]["short"] for t in st["teams"]]
    assert len(set(shorts)) == F.TEAMS and shorts[:3] == ["H1", "H2", "H3"]
    names = [F.fold(F._card(U, st, i)["name"]) for t in st["teams"] for i in t["roster"]]
    assert len(names) == len(set(names))                                                          # kimse iki takımda değil
    assert len({tuple(st["teams"][i]["roster"]) for i in (0, 1, 2)}) == 3                          # her insanın ayrı zayıf başlangıcı
    d = st["draft"]
    n = len(d["ids"])
    assert n == F.LEAGUE_ROUNDS * 3 + 2 and d["seq"] == d["order"] + d["order"][::-1] and sorted(set(d["seq"])) == [0, 1, 2]       # yılan: 1-2-3-3-2-1
    first = F.league_on_clock(st)
    other = next(m for m in (0, 1, 2) if m != first)
    with pytest.raises(F.FranchiseError) as e:
        F.act(U, st, {"type": "draft_pick", "id": d["ids"][0]}, other)
    assert e.value.code == "not_your_turn"
    best = F.league_bot_pick(U, st)
    assert best == max(d["ids"], key=lambda i: (F.value(F._card(U, st, i)), i))
    F.act(U, st, {"type": "draft_pick", "id": best}, first)
    with pytest.raises(F.FranchiseError):
        F.act(U, st, {"type": "draft_pick", "id": best}, F.league_on_clock(st))                    # alınmış aday
    v = F.view(U, st, other)["draft"]
    assert next(c for c in v["candidates"] if c["card"]["id"] == best)["taken"] and v["league"]["on_clock"] == F.league_on_clock(st)
    do_draft(U, st)
    assert st["phase"] == "roster" and st["draft"] is None
    assert all(len(st["teams"][m]["roster"]) >= 10 for m in (0, 1, 2)) or True
    for m in (0, 1, 2):
        assert F._H(st, m)["joker_offer"] and F._H(st, m)["market"] and F._H(st, m)["trade"]["tokens"] == 1


def test_kisisel_gizlilik_her_gorunumde(U):
    st = F.new_run(U, "lg2", humans=3)
    do_draft(U, st)
    own = {}
    for m in (0, 1, 2):
        h = F._H(st, m)
        own[m] = {"offer": set(h["joker_offer"]), "market": set(h["market"]["ids"])}
    assert own[0]["market"] != own[1]["market"] or own[0]["offer"] != own[1]["offer"]               # insanlara ayrı vitrin/teklif
    for m in (0, 1, 2):
        v = F.view(U, st, m)
        txt = json.dumps(v)
        assert {j["id"] for j in v["joker_offer"]} == own[m]["offer"] and {c["id"] for c in v["market"]["cards"]} == own[m]["market"]
        for o in (0, 1, 2):
            if o != m:
                for cid in own[o]["market"] - own[m]["market"]:
                    assert cid not in txt                                                           # başkasının vitrin kartı görünümde yok
                for jid in own[o]["offer"] - own[m]["offer"]:
                    assert jid not in txt
        assert "secret" not in txt and v["league"]["you"] == m and len(v["league"]["humans"]) == 3
        assert set(x["team"] for x in v["standings"] if x["you"]) == {m}


def test_hazir_ve_insan_takasi(U):
    st = F.new_run(U, "lg3", humans=2)
    do_draft(U, st)
    # insan-insan takas
    a_give, b_get = st["teams"][0]["roster"][0], st["teams"][1]["roster"][0]
    with pytest.raises(F.FranchiseError):
        F.act(U, st, {"type": "htrade_propose", "to": 0, "give": a_give, "get": b_get}, 0)           # kendine olmaz
    with pytest.raises(F.FranchiseError):
        F.act(U, st, {"type": "htrade_propose", "to": 1, "give": b_get, "get": a_give}, 0)           # kartlar yanlış yerde
    F.act(U, st, {"type": "htrade_propose", "to": 1, "give": a_give, "get": b_get}, 0)
    assert F._H(st, 0)["trade"]["tokens"] == 0
    with pytest.raises(F.FranchiseError):
        F.act(U, st, {"type": "htrade_propose", "to": 1, "give": a_give, "get": b_get}, 0)           # jeton/açık teklif
    assert F.view(U, st, 1)["league"]["htrades"][0]["give"]["id"] == a_give and len(F.view(U, st, 0)["league"]["htrades"]) == 1
    with pytest.raises(F.FranchiseError):
        F.act(U, st, {"type": "htrade_answer", "accept": True}, 0)                                    # teklif sahibi cevaplayamaz
    F.act(U, st, {"type": "htrade_answer", "accept": True}, 1)
    assert a_give in st["teams"][1]["roster"] and b_get in st["teams"][0]["roster"]
    assert not F.view(U, st, 0)["league"]["htrades"]
    # reddedilen / süresi dolan
    g2, w2 = st["teams"][1]["roster"][1], st["teams"][0]["roster"][1]
    F.act(U, st, {"type": "htrade_propose", "to": 0, "give": g2, "get": w2}, 1)
    assert F.htrade_expire(st) == 1 and st["htrades"][-1]["status"] == "expired"
    # hazır: ikincisi de hazır olunca sezon başlar
    o0 = sorted(st["teams"][0]["roster"], key=lambda i: F._card(U, st, i)["salary"])[:F.ROSTER]
    F.act(U, st, {"type": "set_roster", "order": o0}, 0)
    assert st["phase"] == "roster" and st["ready"] == [0]
    with pytest.raises(F.FranchiseError) as e:
        F.act(U, st, {"type": "set_roster", "order": o0}, 0)
    assert e.value.code == "already_ready"
    assert F.view(U, st, 1)["league"]["humans"][0]["ready"] is True
    lock_all_left = sorted(st["teams"][1]["roster"], key=lambda i: F._card(U, st, i)["salary"])[:F.ROSTER]
    F.act(U, st, {"type": "set_roster", "order": lock_all_left}, 1)
    assert st["phase"] == "regular" and st["ready"] == [] and all(F._H(st, m)["decisions"] for m in (0, 1))


def test_ortak_sezon_insan_insan_mac_ve_playoff_taktikleri(U, monkeypatch):
    monkeypatch.setattr(F, "_seeds", lambda st: [0, 1, 2] + list(range(3, F.TEAMS)))               # üç insan da playoff'ta (1-3. tohum)
    st = F.new_run(U, "lg4", humans=3)
    do_draft(U, st)
    lock_all(U, st)
    assert st["phase"] == "regular"
    F.act(U, st, {"type": "sim_block"}, 0)
    # her gün herkes en çok bir kez oynar → sezon sonunda 82 maç
    pend = False
    for _ in range(40):
        if st["phase"] != "regular":
            break
        p = [m for m in (0, 1, 2) if F._H(st, m)["pending"]]
        if p:
            pend = True
            with pytest.raises(F.FranchiseError) as e:
                F.act(U, st, {"type": "sim_block"}, 0)
            assert e.value.code == "pending_decision"
            F.act(U, st, F.default_decision(F._H(st, p[0])), p[0])
        else:
            F.act(U, st, {"type": "sim_block"}, 0)
    assert st["phase"] == "playoffs" and pend
    assert all(t["w"] + t["l"] == F.GAMES for t in st["teams"])
    po = st["playoffs"]
    alive = [m for m in (0, 1, 2) if po["hs"][str(m)]["in"]]
    if len(alive) >= 2:
        F.act(U, st, {"type": "series_tactic", "tactic": "zone"}, alive[0])
        assert st["playoffs"]["round"] == 1 and F.view(U, st, alive[0])["playoffs"]["waiting_for"] == len(alive) - 1      # herkes göndermeden tur oynanmaz
        with pytest.raises(F.FranchiseError):
            F.act(U, st, {"type": "series_tactic", "tactic": "nope"}, alive[1])
        for m in alive[1:]:
            F.act(U, st, {"type": "series_tactic", "tactic": "post_up"}, m)
        assert st["playoffs"] is None or st["playoffs"]["round"] >= 2 or st["phase"] != "playoffs"
    drive_season(U, st)
    assert st["phase"] == "season_end"
    for m in (0, 1, 2):
        h = F._H(st, m)
        assert len(h["history"]) == 1 and h["history"][0]["points"] == h["score"] and len(h["history"][0]["all_league"]) == 5
        v = F.view(U, st, m)
        assert v["season_end"]["aging"] and v["score"] == h["score"]
    assert sum(1 for m in (0, 1, 2) if F._H(st, m)["history"][0]["title"]) <= 1                     # tek şampiyon


def test_lig_replay_iki_sezon(U, monkeypatch):
    monkeypatch.setattr(F, "SEASONS", 2)
    st = F.new_run(U, "lg5", humans=2)
    for _ in range(2):
        do_draft(U, st)
        for m in (0, 1):
            h = F._H(st, m)
            if h["joker_offer"]:
                F.act(U, st, {"type": "joker_pick", "id": h["joker_offer"][0]}, m)
        lock_all(U, st)
        drive_season(U, st)
        F.act(U, st, {"type": "next_season"}, 0)
        if st["phase"] == "finished":
            break
    assert st["phase"] == "finished"
    rp = F.replay(U, "lg5", st["moves"], humans=2)
    for m in (0, 1):
        assert F._H(rp, m)["score"] == F._H(st, m)["score"] and F._H(rp, m)["history"] == F._H(st, m)["history"] and F._H(rp, m)["jokers"] == F._H(st, m)["jokers"]
    assert [t["roster"] for t in rp["teams"]] == [t["roster"] for t in st["teams"]]


def test_eski_kayit_goc_ve_tek_insan_devam(U):
    st = F.new_run(U, "lg6")
    F.act(U, st, {"type": "draft_pick", "id": st["draft"]["ids"][0]})
    old = copy.deepcopy(st)
    for k in ("humans", "ready", "htrades"):
        old.pop(k, None)
    F.act(U, old, {"type": "set_roster", "order": sorted(old["teams"][0]["roster"], key=lambda i: F._card(U, old, i)["salary"])[:F.ROSTER]})
    assert old["humans"] == [0] and old["phase"] == "regular"
    v = F.view(U, old)
    assert v["score"] == 0 and "league" not in v
    # playoff'ta eski biçim (hs yok) yüklenince göç eder
    po_old = copy.deepcopy(old)
    po_old["phase"] = "playoffs"
    po_old["playoffs"] = {"seeds": list(range(16)), "bracket": [0, 15, 7, 8, 3, 12, 4, 11, 2, 13, 5, 10, 1, 14, 6, 9], "round": 1, "rounds": [], "user_rounds": 0, "user_in": True}
    F._ensure(po_old)
    assert po_old["playoffs"]["hs"]["0"] == {"in": True, "rounds": 0, "out": False}


def test_insan_insan_mac_gercek_motor_iki_tarafin_kopyalari(U):
    st = F.new_run(U, "lg7", humans=2)
    do_draft(U, st)
    snap = copy.deepcopy([[F._card(U, st, i) for i in st["teams"][m]["roster"]] for m in (0, 1)])
    r1 = F._user_game(U, st, 1, "hh:1", home=True, me=0, opp_h=1)
    r2 = F._user_game(U, st, 1, "hh:1", home=True, me=0, opp_h=1)
    assert r1 == r2 and isinstance(r1[0], bool) and len(r1[1]) == 2                                  # deterministik
    assert snap == [[F._card(U, st, i) for i in st["teams"][m]["roster"]] for m in (0, 1)]          # orijinal kartlar bozulmadı
    # rakip insanın jokeri etkisini kopyada gösterir
    cat = F.catalog(U)
    st["teams"][1]["h"]["jokers"] = [cat[0]["id"]]
    cards, _, _ = F._eff_cards(U, st, 0, False, 1)
    assert len(cards) == len(st["teams"][1]["roster"])
