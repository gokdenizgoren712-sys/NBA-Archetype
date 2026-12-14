# -*- coding: utf-8 -*-
"""Cap Space çekirdeği (src/arcade/capspace.py) — gerçek 2025-26 kartlarıyla (dosya yoksa atlanır)."""

import pytest

from src.arcade import capspace as C

DAY = "2026-12-15"      # ilk denemede geçerli tahta veren gün (hızlı)


@pytest.fixture(scope="module")
def day():
    from src.arcade.cards import build_cards
    cards = build_cards("2025-26")
    if not cards:
        pytest.skip("2025-26 kartları yok")
    b = C.build_day(cards, DAY)
    return b, C.score_range(b)


def test_board_shape_and_budget(day):
    b, _ = day
    board = b["board"]
    assert len(board) == 25 and len({c["player_id"] for c in board}) == 25
    for name, _, _ in C.BANDS:
        band = [c for c in board if C.band_of(c) == name]
        assert len(band) == 5
        assert any(c["position"] in ("PG", "SG") for c in band)
        assert any(c["position"] in ("PF", "C") for c in band)
    prices = sorted(c["salary"] for c in board)
    assert sum(prices[:5]) <= b["budget"] < sum(prices[-5:])
    assert not {c["player_id"] for c in b["house"]} & {c["player_id"] for c in board}


def test_deterministic(day):
    from src.arcade.cards import build_cards
    b, _ = day
    b2 = C.build_day(build_cards("2025-26"), DAY)
    assert [c["id"] for c in b2["board"]] == [c["id"] for c in b["board"]] and b2["budget"] == b["budget"]


def test_multiple_strategies_viable(day):
    b, _ = day
    top = max(b["strategies"].values())
    assert sum(1 for v in b["strategies"].values() if v >= top - C.STRATEGY_TOL) >= 2


def test_score_pick_and_rules(day):
    b, rr = day
    feas = sorted(C._feasible(b["board"], b["budget"]), key=lambda c: sum(x["salary"] for x in c))
    cheap = [c["id"] for c in feas[0]]
    r1 = C.score_pick(b, cheap, rr)
    assert 0 <= r1["score"] <= 100 and r1["spent"] <= b["budget"]
    assert C.score_pick(b, cheap, rr) == r1                       # aynı beşli = aynı puan
    with pytest.raises(C.CapSpaceError):
        C.score_pick(b, cheap[:4], rr)
    with pytest.raises(C.CapSpaceError):
        C.score_pick(b, cheap[:4] + ["0:1999-00"], rr)
    priciest = sorted(b["board"], key=lambda c: -c["salary"])[:5]
    with pytest.raises(C.CapSpaceError):
        C.score_pick(b, [c["id"] for c in priciest], rr)


def test_greedy_max_spend_not_best(day):
    b, _ = day
    feas = list(C._feasible(b["board"], b["budget"]))
    greedy = max(feas, key=lambda c: (sum(x["salary"] for x in c), C._proxy(list(c))))
    assert C.margin(list(greedy), b["house"], DAY) <= max(b["strategies"].values()) - C.GREEDY_GAP
