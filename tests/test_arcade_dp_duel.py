# -*- coding: utf-8 -*-
"""Games / M3 Daily Player Duel: ortak cevap, rakibe yalnız renk ızgarası (ad/değer/ok yok), cevap bitene dek gizli,
tekrar/bilinmeyen tahmin, puan + eşitlik kuralı, süre/ilk çözüm sonrası bekleme."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from src.arcade import daily_player as dp  # noqa: E402
from src.arcade import dp_duel as dd  # noqa: E402
from src.arcade import rooms as rm  # noqa: E402
from tests.test_arcade_daily_player import frame  # noqa: E402

RECS = dp.build_records([frame(60)])


class Clock:
    t = 7000.0

    def __call__(self):
        return self.t


@pytest.fixture()
def env():
    clock = Clock()
    clock.t = 7000.0
    return rm.Manager(clock=clock, drivers={"daily-duel": dd.DPDuel(lambda: RECS)}), clock


def started(mgr, n=2):
    room, host = mgr.create("daily-duel", "Host")
    ps = [host] + [mgr.join(room.code, f"G{i}")[1] for i in range(n - 1)]
    for p in ps:
        mgr.set_connected(room, p, True)
        if p is not host:
            mgr.handle(room, p, {"t": "ready"})
    mgr.handle(room, host, {"t": "start"})
    return room, ps


def guess(mgr, room, p, name):
    mgr.handle(room, p, {"t": "action", "a": "guess", "name": name})


def wrong_names(room, k):
    return [n for n in RECS if n != room.data["answer"]][:k]


def test_points():
    assert dd.points(1, True) == 8 and dd.points(8, True) == 1 and dd.points(3, False) == 0


def test_opponents_see_only_color_grid_and_answer_hidden(env):
    mgr, _ = env
    room, ps = started(mgr, 3)
    n = wrong_names(room, 1)[0]
    guess(mgr, room, ps[0], n)
    mine = mgr.view(room, ps[0])["game_view"]
    assert mine["me"][0]["guess"]["name"] == n and mine["me"][0]["cells"]["arch"]["value"]
    other = mgr.view(room, ps[1])["game_view"]
    grid = other["others"][ps[0].pid]["grid"]
    assert len(grid) == 1 and len(grid[0]) == 7 and set(grid[0]) <= {"green", "yellow", "gray", "na"}
    blob = repr(other).lower()
    assert n.lower() not in blob and room.data["answer"].lower() not in blob and "answer" not in blob
    assert "dir" not in repr(other["others"]) and other["me"] == []
    assert ps[0].token not in repr(mgr.view(room, ps[1]))


def test_rules_duplicate_unknown_and_accent_insensitive(env):
    mgr, _ = env
    room, ps = started(mgr, 2)
    n = wrong_names(room, 1)[0]
    guess(mgr, room, ps[0], n)
    with pytest.raises(rm.RoomError) as e:
        guess(mgr, room, ps[0], n)
    assert e.value.code == "duplicate"
    with pytest.raises(rm.RoomError) as e:
        guess(mgr, room, ps[0], "Nobody Real")
    assert e.value.code == "unknown_player"
    guess(mgr, room, ps[1], n)                                          # aynı ad başka oyuncuda serbest
    with pytest.raises(rm.RoomError) as e:
        mgr.handle(room, ps[1], {"t": "action", "a": "nope"})
    assert e.value.code == "bad_message"


def test_solve_scores_and_first_solver_wins_ties_with_grace(env):
    mgr, clock = env
    room, ps = started(mgr, 3)
    ans = room.data["answer"]
    guess(mgr, room, ps[0], wrong_names(room, 1)[0])
    guess(mgr, room, ps[0], ans)                                        # 2 tahminde: 7 puan
    assert room.state == "playing" and room.deadline <= 7000.0 + dd.GRACE_SECONDS
    assert mgr.view(room, ps[1])["game_view"]["others"][ps[0].pid]["solved"]
    clock.t += 3
    n2 = wrong_names(room, 3)
    guess(mgr, room, ps[1], n2[0])
    guess(mgr, room, ps[1], n2[1])
    guess(mgr, room, ps[1], n2[2])
    guess(mgr, room, ps[1], ans)                                        # 4 tahmin: 5 puan
    clock.t += dd.GRACE_SECONDS + 1
    assert room.code in mgr.tick() and room.state == "finished"
    v = mgr.view(room, ps[2])["game_view"]
    assert v["over"] and v["winner"] == [ps[0].pid] and v["answer"]["name"] == ans
    assert v["scores"][ps[0].pid] == 7 and v["scores"][ps[1].pid] == 5 and v["scores"][ps[2].pid] == 0


def test_tie_goes_to_earlier_solver(env):
    mgr, clock = env
    room, ps = started(mgr, 2)
    ans = room.data["answer"]
    guess(mgr, room, ps[0], ans)
    clock.t += 2
    guess(mgr, room, ps[1], ans)                                        # ikisi de 1 tahmin; p0 önce
    assert room.state == "finished" and mgr.view(room, ps[1])["game_view"]["winner"] == [ps[0].pid]


def test_out_of_guesses_and_nobody_solves(env):
    mgr, clock = env
    room, ps = started(mgr, 2)
    names = wrong_names(room, 9)
    for i in range(dd.MAX_GUESSES):
        guess(mgr, room, ps[0], names[i])
    with pytest.raises(rm.RoomError) as e:
        guess(mgr, room, ps[0], names[8])
    assert e.value.code == "already_done"
    assert mgr.view(room, ps[1])["game_view"]["others"][ps[0].pid]["done"]
    clock.t += dd.TOTAL_SECONDS + 1
    mgr.tick()
    v = mgr.view(room, ps[0])["game_view"]
    assert room.state == "finished" and v["winner"] == [] and v["answer"]["name"] == room.data["answer"]
    with pytest.raises(rm.RoomError) as e:
        guess(mgr, room, ps[1], names[0])
    assert e.value.code == "not_playing"
