# -*- coding: utf-8 -*-
"""Games / M4 Deal or Dunk Showdown: ortak tahta, kapalı kutu değeri yok, rakip yalnız ilerleme görür, geçersiz hamle,
bitişte herkesin sonucu, süre dolunca otomatik oynatma, eşitlik."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from src.arcade import deal as dl  # noqa: E402
from src.arcade import deal_showdown as ds  # noqa: E402
from src.arcade import rooms as rm  # noqa: E402
from tests.test_arcade_deal import frame  # noqa: E402

POOL = dl.build_pool([frame()])


class Clock:
    t = 3000.0

    def __call__(self):
        return self.t


@pytest.fixture()
def env():
    clock = Clock()
    clock.t = 3000.0
    return rm.Manager(clock=clock, drivers={"deal-showdown": ds.DealShowdown(lambda: POOL)}), clock


def started(mgr, n=2):
    room, host = mgr.create("deal-showdown", "Host")
    ps = [host] + [mgr.join(room.code, f"G{i}")[1] for i in range(n - 1)]
    for p in ps:
        mgr.set_connected(room, p, True)
        if p is not host:
            mgr.handle(room, p, {"t": "ready"})
    mgr.handle(room, host, {"t": "start"})
    return room, ps


def act(mgr, room, p, a, box=None):
    m = {"t": "action", "a": a}
    if box is not None:
        m["box"] = box
    mgr.handle(room, p, m)


def play(mgr, room, p, route="deal"):
    """p'yi sonuna kadar oynatır: kutu 0'ı seç, açıp teklifi al (deal) ya da hep dunk → keep."""
    act(mgr, room, p, "pick", 0)
    while True:
        mgr.clock.t += 1                                                  # mesaj hız sınırı gerçek zamanda yaşar
        st = room.data["states"][p.pid]
        if dl.is_done(st):
            return
        ph = st["phase"]
        if ph == "open":
            act(mgr, room, p, "open", next(b for b in range(26) if b != st["mine"] and b not in st["opened"]))
        elif ph == "offer":
            act(mgr, room, p, "deal" if route == "deal" else "dunk")
        else:
            act(mgr, room, p, "keep")


def test_same_board_no_closed_values_and_rivals_see_only_progress(env):
    mgr, _ = env
    room, ps = started(mgr, 3)
    v = [mgr.view(room, p)["game_view"] for p in ps]
    assert all([b["name"] for b in x["me"]["boxes"]] == [b["name"] for b in v[0]["me"]["boxes"]] for x in v)   # aynı tahta
    assert all("value" not in b for b in v[0]["me"]["boxes"])
    act(mgr, room, ps[0], "pick", 3)
    act(mgr, room, ps[0], "open", 0)
    o = mgr.view(room, ps[1])["game_view"]["others"][ps[0].pid]
    assert o == {"phase": "open", "round": 1, "opened": 1, "done": False}
    blob = repr(mgr.view(room, ps[1])["game_view"])
    assert "results" not in blob and ps[0].token not in repr(mgr.view(room, ps[1]))
    me0 = mgr.view(room, ps[0])["game_view"]["me"]
    assert [b for b in me0["boxes"] if b["state"] == "opened"][0]["value"] is not None
    assert all("value" not in b for b in mgr.view(room, ps[1])["game_view"]["me"]["boxes"])        # rakibin açtığı bende görünmez


def test_invalid_moves(env):
    mgr, _ = env
    room, ps = started(mgr, 2)
    with pytest.raises(rm.RoomError) as e:
        act(mgr, room, ps[0], "open", 1)                                  # önce kutu seçilmeli
    assert e.value.code == "bad_move"
    with pytest.raises(rm.RoomError) as e:
        act(mgr, room, ps[0], "zap")
    assert e.value.code == "bad_message"
    with pytest.raises(rm.RoomError) as e:
        mgr.handle(room, ps[0], {"t": "action", "a": "pick", "box": "1"})
    assert e.value.code == "bad_message"
    with pytest.raises(rm.RoomError):
        act(mgr, room, ps[0], "pick", 99)


def test_finish_reveals_everyones_result_and_winner(env):
    mgr, _ = env
    room, ps = started(mgr, 2)
    play(mgr, room, ps[0], "deal")
    assert room.state == "playing"
    with pytest.raises(rm.RoomError) as e:
        act(mgr, room, ps[0], "keep")
    assert e.value.code == "already_done"
    assert mgr.view(room, ps[1])["game_view"]["others"][ps[0].pid]["done"] and "results" not in mgr.view(room, ps[1])["game_view"]
    play(mgr, room, ps[1], "dunk")
    assert room.state == "finished"
    r = mgr.view(room, ps[0])["game_view"]["results"]
    assert set(r) == {p.pid for p in ps} and any(x["winner"] for x in r.values())
    assert r[ps[0].pid]["end"]["route"] == "deal" and r[ps[1].pid]["end"]["route"] in ("swap", "keep")
    assert all(x["end"]["value"] >= 1 for x in r.values())
    best = max(x["score"] for x in r.values())
    assert {pid for pid, x in r.items() if x["winner"]} == {pid for pid, x in r.items() if x["score"] == best}
    assert room.players[0].score == r[ps[0].pid]["score"]


def test_timeout_autoplays_unfinished_players(env):
    mgr, clock = env
    room, ps = started(mgr, 3)
    play(mgr, room, ps[0], "deal")
    act(mgr, room, ps[1], "pick", 5)                                      # ps[1] yarıda, ps[2] hiç başlamadı
    clock.t += ds.TOTAL_SECONDS + 1
    assert room.code in mgr.tick() and room.state == "finished"
    r = mgr.view(room, ps[2])["game_view"]["results"]
    assert all(x["score"] >= 1 for x in r.values()) and len(r) == 3
    with pytest.raises(rm.RoomError) as e:
        act(mgr, room, ps[1], "open", 1)
    assert e.value.code == "not_playing"


def test_tie_is_shared(env):
    mgr, _ = env
    room, ps = started(mgr, 2)
    for p in ps:
        play(mgr, room, p, "dunk")                                        # aynı kutu (0), aynı yol → aynı skor
    r = mgr.view(room, ps[0])["game_view"]["results"]
    assert r[ps[0].pid]["score"] == r[ps[1].pid]["score"] and all(x["winner"] for x in r.values())
