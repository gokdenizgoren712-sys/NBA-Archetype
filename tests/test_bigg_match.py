# -*- coding: utf-8 -*-
"""Big Games maç motoru + AI (src/arcade/match.py, match_ai.py) — veri dosyasına bağlı olmayan sentetik kartlarla."""

import json
import random

import pytest

from src.arcade import match as M
from src.arcade import match_ai as AI

NOUNS = ["Engine", "Ecosystem", "Hub", "Connector", "Creator", "Anchor", "Spacer", "Finisher", "Force",
         "Initiator", "Stopper", "Rim Runner"]
GROUP = {**{k: "carrier" for k in ("Engine", "Initiator", "Creator", "Hub")},
         **{k: "finisher" for k in ("Finisher", "Rim Runner", "Spacer", "Force")},
         **{k: "defense" for k in ("Anchor", "Stopper", "Connector")}, "Ecosystem": "system"}


def card(i, arch=None, off=None, dfn=None, badges=(), salary=8, pid=None):
    r = random.Random(i)
    arch = arch or NOUNS[i % len(NOUNS)]
    scores = {n: round(r.random() * 0.6, 3) for n in NOUNS}
    scores[arch] = 0.9
    return {"id": f"c{i}", "player_id": pid if pid is not None else i, "name": f"P{i}", "primary_arch": arch,
            "class_group": GROUP[arch], "off": off if off is not None else r.randint(30, 90),
            "dfn": dfn if dfn is not None else r.randint(30, 90), "chem": r.randint(30, 90),
            "badges": [{"name": b, "power": 90} for b in badges], "salary": salary, "scores": scores}


def deck(start, n=12, **kw):
    return [card(start + i, **kw) for i in range(n)]


def test_validate_deck():
    M.validate_deck(deck(0))
    with pytest.raises(M.MatchError):
        M.validate_deck(deck(0, 11))
    with pytest.raises(M.MatchError):
        M.validate_deck(deck(0, salary=20))                 # 240 > tavan
    d = deck(0)
    d[1] = dict(d[1], player_id=d[0]["player_id"])
    with pytest.raises(M.MatchError):
        M.validate_deck(d)


def test_same_seed_same_result_and_replay():
    a, b = deck(0), deck(100)
    s1 = AI.play_bots(a, b, "seed1")
    s2 = AI.play_bots(a, b, "seed1")
    assert s1["score"] == s2["score"] and s1["log"] == s2["log"]
    rp = M.replay(a, b, "seed1", s1["moves"])
    assert rp["score"] == s1["score"] and rp["winner"] == s1["winner"]
    s3 = AI.play_bots(a, b, "seed2")
    assert s3["score"] != s1["score"] or s3["log"] != s1["log"]
    json.dumps(s1)                                        # durum JSON'a yazılabilir


def test_hidden_lineup_not_leaked_until_both_submit():
    a, b = deck(0), deck(100)
    st = M.new_match(a, b, "s")
    mv = AI.choose_lineup(st, 0, "medium")
    M.act(st, 0, mv)
    v1 = M.view(st, 1)
    blob = json.dumps(v1)
    assert v1["opp_submitted"] and v1["opp_lineup"] == [] and v1["opp_revealed"] == []
    for cid in mv["lineup"]:
        assert f'"{cid}"' not in blob
    assert f'"{mv["tactic"]}"' not in blob
    assert "seed" not in v1
    M.act(st, 1, AI.choose_lineup(st, 1, "medium"))
    v1 = M.view(st, 1)
    assert sorted(v1["opp_lineup"]) == sorted(mv["lineup"])
    # rakibin oynanmamış kartları asla görünmez
    unplayed = [c["id"] for c in a if c["id"] not in mv["lineup"]]
    blob = json.dumps(v1)
    assert all(f'"{cid}"' not in blob for cid in unplayed)


def test_seed_revealed_at_end():
    st = AI.play_bots(deck(0), deck(100), "abc")
    assert st["phase"] == "done" and st["winner"] in (0, 1)
    assert M.view(st, 0)["seed"] == "abc"
    assert len([q for q in st["quarters"] if not q.get("ot")]) == M.QUARTERS


def test_turn_order_and_rules():
    st = M.new_match(deck(0), deck(100), "s")
    with pytest.raises(M.MatchError):
        M.act(st, 0, {"type": "assign", "defender": "c0", "attacker": "c100"})
    with pytest.raises(M.MatchError):
        M.act(st, 0, {"type": "lineup", "lineup": ["c0", "c1", "c2", "c3"], "tactic": "zone"})
    with pytest.raises(M.MatchError):
        M.act(st, 0, {"type": "lineup", "lineup": ["c0", "c1", "c2", "c3", "c4"], "tactic": "blitz"})
    M.act(st, 0, {"type": "lineup", "lineup": ["c0", "c1", "c2", "c3", "c4"], "tactic": "zone"})
    with pytest.raises(M.MatchError):
        M.act(st, 0, {"type": "lineup", "lineup": ["c0", "c1", "c2", "c3", "c4"], "tactic": "zone"})
    M.act(st, 1, {"type": "lineup", "lineup": ["c100", "c101", "c102", "c103", "c104"], "tactic": "switch"})
    assert st["phase"] == "matchup" and st["matchup"]["turn"] == 0
    with pytest.raises(M.MatchError):
        M.act(st, 1, {"type": "assign", "defender": "c100", "attacker": "c0"})


def test_tactic_cycle():
    t = M.TACTICS
    for i in range(len(t)):
        assert M._tactic_edge(t[i], t[(i + 1) % len(t)]) > 0
        assert M._tactic_edge(t[(i + 1) % len(t)], t[i]) < 0
        assert M._tactic_edge(t[i], t[(i + 2) % len(t)]) == 0


def test_fatigue_consecutive_quarters():
    st = M.new_match(deck(0), deck(100), "s")
    lu = ["c0", "c1", "c2", "c3", "c4"]
    for q in (1, 2):
        M.act(st, 0, {"type": "lineup", "lineup": lu, "tactic": "zone"})
        M.act(st, 1, {"type": "lineup", "lineup": [f"c{100 + i}" for i in range(5)], "tactic": "zone"})
        if q == 1:
            assert M.fatigue_mult(st, 0, "c0") == 1.0
        while st["phase"] == "matchup":
            M.act(st, st["matchup"]["turn"], AI.bot_move(st, st["matchup"]["turn"], "medium"))
    # 2. çeyrekte üst üste oynadı → −%10 (çeyrek bittikten sonra streak korunur)
    assert st["sides"][0]["streak"]["c0"] == 2
    assert M.fatigue_mult(st, 0, "c0") == pytest.approx(0.9)


def test_gravity_locks_best_defender():
    a = deck(0)
    a[0] = card(0, arch="Spacer", badges=("Gravity",))
    b = deck(100)
    b[2] = card(102, dfn=99)
    st = M.new_match(a, b, "s")
    M.act(st, 0, {"type": "lineup", "lineup": [c["id"] for c in a[:5]], "tactic": "zone"})
    M.act(st, 1, {"type": "lineup", "lineup": [c["id"] for c in b[:5]], "tactic": "zone"})
    assert st["matchup"]["pairs"][1]["c0"] == "c102"
    assert [1, "c0"] in st["matchup"]["locked"]


def test_pressure_fouls_bench_defender():
    a = [card(i, off=99, badges=("Pressure",)) for i in range(12)]
    b = deck(100)
    benched_any = False
    for seed in range(15):
        st = M.new_match(a, b, f"p{seed}")
        while st["phase"] != "done":
            for side in (0, 1):
                mv = AI.bot_move(st, side, "medium")
                if mv:
                    M.act(st, side, mv)
            if st["sides"][1]["benched"]:
                benched_any = True
                assert all(cid not in M.available(st, 1) for cid in st["sides"][1]["benched"])
                break
        if benched_any:
            break
    assert benched_any


def test_all_ai_levels_finish():
    for lv in AI.LEVELS:
        st = AI.play_bots(deck(0), deck(100), f"lv-{lv}", levels=(lv, "medium"))
        assert st["phase"] == "done"


def test_better_deck_usually_wins():
    strong = [card(i, off=85, dfn=85) for i in range(12)]
    weak = [card(100 + i, off=35, dfn=35) for i in range(12)]
    wins = sum(AI.play_bots(strong, weak, f"bw{i}")["winner"] == 0 for i in range(20))
    assert wins >= 17


def test_scores_plausible():
    st = AI.play_bots(deck(0), deck(100), "pl")
    for s in st["score"]:
        assert 60 <= s <= 170


def test_fatigue_not_cumulative():
    # G0c (12-13): üst üste 3. çeyrek de −%10 (birikimsiz)
    st = M.new_match(deck(0), deck(100), "s")
    st["sides"][0]["streak"]["c0"] = 3
    assert M.fatigue_mult(st, 0, "c0") == pytest.approx(0.9)


def test_small_roster_never_unplayable():
    # 8 kartlık kadroda 4 kart cezalıysa ceza o çeyrek kalkar (Franchise; İŞ-07 bulgusu)
    st = M.new_match(deck(0, 8), deck(100, 8), "s", validate=False)
    st["sides"][0]["benched"] = [f"c{i}" for i in range(4)]
    assert len(M.available(st, 0)) == 8
    assert AI.choose_lineup(st, 0, "medium")["type"] == "lineup"

