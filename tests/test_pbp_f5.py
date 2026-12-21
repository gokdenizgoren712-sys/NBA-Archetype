# -*- coding: utf-8 -*-
"""F5: Free Throw Lab, Holiday games, Time Machine — sahte veri."""
import pandas as pd
import pytest

from src.pbp import derived, freethrows as ftl

GID = "0022400001"


def ft_pbp():
    rows, n = [], 0

    def add(pid, action, desc, per, clock, hs=None, as_=None, sub=""):
        nonlocal n
        n += 1
        rows.append(dict(gameId=GID, actionNumber=n, clock=clock, period=per, teamId=1, personId=pid, actionType=action,
                         subType=sub, isFieldGoal=int(action == "Made Shot"), shotValue=0, shotResult="", scoreHome=hs,
                         scoreAway=as_, description=desc, xLegacy=None, yLegacy=None))
    add(11, "Free Throw", "Free Throw 1 of 2 (1 PTS)", 1, "PT10M00.00S", 1, 0)            # normal
    add(11, "Free Throw", "MISS Free Throw 2 of 2", 1, "PT10M00.00S")                      # kaçan
    add(12, "Made Shot", "Layup (3 PTS)", 4, "PT05M30.00S", 3, 0)                          # fark 3
    add(11, "Free Throw", "Free Throw 1 of 2 (4 PTS)", 4, "PT04M00.00S", 4, 0)             # clutch (fark 3, son 5 dk)
    add(11, "Free Throw", "Free Throw 2 of 2 (5 PTS)", 4, "PT04M00.00S", 5, 0)             # clutch
    add(11, "Free Throw", "Free Throw Technical (6 PTS)", 4, "PT03M00.00S", 6, 0, sub="Technical")
    add(12, "Free Throw", "MISS Free Throw 1 of 1", 4, "PT00M30.00S")                      # clutch (fark 6 > 5 → değil)
    return pd.DataFrame(rows)


def test_trip_of():
    assert ftl.trip_of("Free Throw 2 of 3 (4 PTS)") == "2of3"
    assert ftl.trip_of("MISS Free Throw Flagrant 1 of 2") == "1of2"
    assert ftl.trip_of("Free Throw Technical (1 PTS)") == "technical"
    assert ftl.trip_of("", "Technical") == "technical" and ftl.trip_of("Free Throw") == "other"


def test_satirlar_ve_clutch():
    r = ftl.free_throw_rows(ft_pbp())
    assert len(r) == 6
    p11 = r[r["person_id"] == 11]
    assert list(p11["made"]) == [1, 0, 1, 1, 1] and list(p11["clutch"]) == [False, False, True, True, True]
    assert bool(r[r["person_id"] == 12]["clutch"].iloc[0]) is False                       # fark 6
    s = ftl.summarize(r).set_index(["person_id", "trip", "clutch"])
    assert s.loc[(11, "1of2", False), "fta"] == 1 and s.loc[(11, "1of2", True), "ftm"] == 1
    assert ftl.free_throw_rows(pd.DataFrame()).empty and ftl.summarize(ftl.free_throw_rows(pd.DataFrame())).empty


@pytest.fixture
def ft_client(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from api import main, pbp_derive, pbp_history
    from src.pbp.store import Store
    raw = tmp_path / "pbp"
    Store(raw).write_table("2024-25", "pbp", ft_pbp())
    pd.DataFrame([dict(GAME_ID=GID, TEAM_ID=1, PLAYER_ID=11, PLAYER_NAME="Ann Shooter"),
                  dict(GAME_ID=GID, TEAM_ID=1, PLAYER_ID=12, PLAYER_NAME="Bob Other")]).to_parquet(
        raw / "2024-25__gamelog_player.parquet", index=False)
    monkeypatch.setattr(pbp_derive, "pbp_dir", lambda: raw)
    derived.build_f4(raw, arch_loader=lambda s: {})
    pbp_history.invalidate()
    return TestClient(main.app)


def test_api_free_throws(ft_client):
    c = ft_client
    r = c.get("/api/history/free-throws?player=shooter").json()
    assert r["player"] == "Ann Shooter" and r["overall"] == {"fta": 5, "ftm": 4, "ft_pct": 0.8}
    assert r["clutch"]["fta"] == 3 and r["clutch"]["ft_pct"] == 1.0 and r["non_clutch"]["ft_pct"] == 0.5
    trips = {t["trip"]: t for t in r["by_trip"]}
    assert trips["1of2"]["fta"] == 2 and trips["technical"]["ftm"] == 1 and trips["2of2"]["league_ft_pct"] == 0.5
    assert c.get("/api/history/free-throws").json()["code"] == "history.player_required"
    assert c.get("/api/history/free-throws?player=zzz").json()["code"] == "history.player_not_found"
    lg = c.get("/api/history/free-throws/league").json()
    assert lg["overall"]["fta"] == 6 and lg["clutch"]["fta"] == 3
    ld = c.get("/api/history/free-throws/leaders?min_fta=1").json()["players"]
    assert ld[0]["player"] == "Ann Shooter" and ld[0]["ft_pct"] == 0.8
    assert c.get("/api/history/free-throws/leaders?min_fta=4&clutch=true").json()["players"] == []
