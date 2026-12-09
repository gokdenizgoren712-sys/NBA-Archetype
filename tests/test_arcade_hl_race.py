# -*- coding: utf-8 -*-
"""Games / M2 Higher/Lower Race: ortak zincir, puan (doğru + hız), tur açılmadan seçim/cevap sızıntısı yok, süre dolumu,
bağlantısız oyuncu, kazanan, WebSocket uçtan uca."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from src.arcade import higher_lower as hl  # noqa: E402
from src.arcade import hl_race as hr  # noqa: E402
from src.arcade import rooms as rm  # noqa: E402
from tests.test_arcade_higher_lower import synthetic  # noqa: E402


class Clock:
    t = 9000.0

    def __call__(self):
        return self.t


POOL = hl.build_pool([synthetic(600)])


@pytest.fixture()
def env():
    clock = Clock()
    clock.t = 9000.0
    drv = hr.HLRace(lambda: POOL)
    return rm.Manager(clock=clock, drivers={"hl-race": drv}), clock


def started(mgr, n=2):
    room, host = mgr.create("hl-race", "Host")
    ps = [host] + [mgr.join(room.code, f"G{i}")[1] for i in range(n - 1)]
    for p in ps:
        mgr.set_connected(room, p, True)
        if p is not host:
            mgr.handle(room, p, {"t": "ready"})
    mgr.handle(room, host, {"t": "start"})
    return room, ps


def ans(mgr, room, p, side):
    mgr.handle(room, p, {"t": "action", "a": "answer", "side": side})


def correct_side(room):
    d = room.data
    return hl.check_answer(POOL, hr.MODE, d["key"], d["i"], "left")["answer"]


def test_points_formula():
    assert hr.points(False, 12) == 0
    assert hr.points(True, 0) == hr.BASE_POINTS
    assert hr.points(True, hr.ROUND_SECONDS) == hr.BASE_POINTS + hr.SPEED_BONUS
    assert hr.points(True, 99) == hr.BASE_POINTS + hr.SPEED_BONUS


def test_everyone_sees_same_round_without_values_or_others_picks(env):
    mgr, _ = env
    room, ps = started(mgr, 3)
    views = [mgr.view(room, p)["game_view"] for p in ps]
    assert all(v["round"] == views[0]["round"] and v["i"] == 0 for v in views)
    blob = repr(views[0]["round"]).lower()
    assert "left_value" not in blob and "answer" not in blob
    ans(mgr, room, ps[0], "left")
    v1, v0 = mgr.view(room, ps[1])["game_view"], mgr.view(room, ps[0])["game_view"]
    assert v1["answered"] == [ps[0].pid] and v1["my_side"] is None and v0["my_side"] == "left"
    assert "reveal" not in v1 and "picks" not in repr(v1)
    with pytest.raises(rm.RoomError) as e:
        ans(mgr, room, ps[0], "right")
    assert e.value.code == "already_answered"
    with pytest.raises(rm.RoomError) as e:
        mgr.handle(room, ps[1], {"t": "action", "a": "answer", "side": "middle"})
    assert e.value.code == "bad_message"


def test_round_resolves_when_all_in_and_scores_speed(env):
    mgr, clock = env
    room, ps = started(mgr, 2)
    good = correct_side(room)
    ans(mgr, room, ps[0], good)
    clock.t += 6
    ans(mgr, room, ps[1], good)                                       # daha yavaş → daha az bonus
    assert room.state == "round_reveal"
    v = mgr.view(room, ps[0])["game_view"]["reveal"]
    assert v["answer"] == good and v["picks"][ps[0].pid]["points"] > v["picks"][ps[1].pid]["points"] > hr.BASE_POINTS
    assert v["left_value"] != v["right_value"]
    with pytest.raises(rm.RoomError) as e:
        ans(mgr, room, ps[0], good)
    assert e.value.code == "not_playing"
    clock.t += hr.REVEAL_SECONDS + 0.1
    mgr.tick()
    assert room.state == "playing" and room.data["i"] == 1
    g = mgr.view(room, ps[0])["game_view"]
    assert g["i"] == 1 and "reveal" not in g and g["answered"] == []
    ans(mgr, room, ps[0], correct_side(room))
    ans(mgr, room, ps[1], "left" if correct_side(room) == "right" else "right")
    r = mgr.view(room, ps[1])["game_view"]["reveal"]["picks"]
    assert r[ps[1].pid]["points"] == 0 and r[ps[0].pid]["points"] > 0


def test_timeout_scores_zero_and_disconnected_does_not_block(env):
    mgr, clock = env
    room, ps = started(mgr, 3)
    ans(mgr, room, ps[0], correct_side(room))
    mgr.set_connected(room, ps[2], False)
    ans(mgr, room, ps[1], correct_side(room))                          # bağlı herkes cevapladı → tur açılır
    assert room.state == "round_reveal"
    clock.t += hr.REVEAL_SECONDS + 0.1
    mgr.tick()
    clock.t += hr.ROUND_SECONDS + 0.1                                  # kimse cevaplamadı → süre dolumu
    assert room.code in mgr.tick() and room.state == "round_reveal"
    picks = mgr.view(room, ps[0])["game_view"]["reveal"]["picks"]
    assert all(v["side"] is None and v["points"] == 0 for v in picks.values())


def test_full_race_finishes_with_winner_and_history(env):
    mgr, clock = env
    room, ps = started(mgr, 2)
    for i in range(hr.ROUNDS):
        assert room.data["i"] == i
        ans(mgr, room, ps[0], correct_side(room))                      # p0 hep doğru
        ans(mgr, room, ps[1], "left" if correct_side(room) == "right" else "right")   # p1 hep yanlış
        clock.t += (hr.FINAL_SECONDS if i == hr.ROUNDS - 1 else hr.REVEAL_SECONDS) + 0.1
        mgr.tick()
    assert room.state == "finished"
    g = mgr.view(room, ps[1])["game_view"]
    assert g["final"] and g["winners"] == [ps[0].pid] and len(g["history"]) == hr.ROUNDS
    assert g["scores"][ps[0].pid] > 0 == g["scores"][ps[1].pid]
    assert ps[0].token not in repr(mgr.view(room, ps[1]))


def test_tie_is_shared(env):
    mgr, clock = env
    room, ps = started(mgr, 2)
    for i in range(hr.ROUNDS):
        wrong = "left" if correct_side(room) == "right" else "right"
        for p in ps:
            ans(mgr, room, p, wrong)
        clock.t += (hr.FINAL_SECONDS if i == hr.ROUNDS - 1 else hr.REVEAL_SECONDS) + 0.1
        mgr.tick()
    assert set(mgr.view(room, ps[0])["game_view"]["winners"]) == {p.pid for p in ps}
