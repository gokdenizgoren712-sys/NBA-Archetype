# -*- coding: utf-8 -*-
"""ADP kıyası: sezon öncesi Yahoo ADP ↔ sezon başından bugüne değer sırası ↔ güncellenmiş projeksiyon."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, ROOT.as_posix())

from config.fantasy_formats import get_format  # noqa: E402
from src.fantasy import adp_compare as ac  # noqa: E402
from src.fantasy.valuation import value_players  # noqa: E402

PROJ = ROOT / "data" / "2026-27__fantasy_projections.parquet"
TW = ROOT / "data" / "2026-27__fantasy_team_weeks.parquet"
needs = pytest.mark.skipif(not PROJ.exists(), reason="cache'lenmiş projeksiyon yok")


def _synth(proj: pd.DataFrame, games: int = 20, boost: dict | None = None, skip: set | None = None, seed: int = 0) -> pd.DataFrame:
    """Projeksiyondan sentetik maç logları; boost: PLAYER_ID → üretim çarpanı, skip: hiç oynamayanlar."""
    rng = np.random.default_rng(seed)
    boost, skip = boost or {}, skip or set()
    stats = ["PTS", "REB", "OREB", "DREB", "AST", "STL", "BLK", "TOV", "FG3M", "FG3A", "FGA", "FTA", "PF"]
    rows = []
    src = proj.rename(columns={"FG%": "FGP", "FT%": "FTP"}).dropna(subset=["TEAM"])
    for t, sub in src.groupby("TEAM"):
        for g in range(games):
            for r in sub.itertuples():
                if r.PLAYER_ID in skip or rng.random() > min(r.PROJ_GP / 82, 1):
                    continue
                m = boost.get(r.PLAYER_ID, 1.0)
                st = {c: max(0.0, rng.normal(getattr(r, c) * m, 0.25 * getattr(r, c) + 0.1)) for c in stats}
                st["FGM"], st["FTM"] = st["FGA"] * r.FGP, st["FTA"] * r.FTP
                rows.append({"PLAYER_ID": r.PLAYER_ID, "PLAYER_NAME": r.PLAYER_NAME, "TEAM_ABBREVIATION": t,
                             "GAME_ID": f"{t}{g}", "GAME_DATE": f"2026-11-{g % 28 + 1:02d}", "MIN": r.PROJ_MPG,
                             **st, "DD2": 0, "TD3": 0})
    return pd.DataFrame(rows)


def test_log_edge_is_relative_and_smoothed():
    assert ac.log_edge(50, 50) == 0
    assert ac.log_edge(50, 20) > 0 > ac.log_edge(20, 50)
    # tepe sıralarda 3 basamak, derinde 30 basamak benzer büyüklükte
    assert abs(float(ac.log_edge(3, 6)) - float(ac.log_edge(120, 160))) < 0.2


def test_verdict_rules():
    cut = 156.0
    assert ac._verdict(20, 5, 20, cut) == "steal"
    assert ac._verdict(10, 40, 20, cut) == "bust"
    assert ac._verdict(6, 14, 20, cut) == "on_track"
    assert ac._verdict(100, 150, 20, cut) == "bust"
    assert ac._verdict(10, 12, 20, cut) == "on_track"
    assert ac._verdict(10, np.nan, 0, cut) == "bust"              # draft edildi, oynamadı
    assert ac._verdict(10, np.nan, 3, cut) == "small_sample"
    assert ac._verdict(np.nan, 80, 20, cut) == "undrafted"
    assert ac._verdict(200, 300, 20, cut) == "none"


def test_signal_buy_low_and_sell_high():
    assert ac._signal("steal", 10, 60) == "sell_high"
    assert ac._signal("bust", 120, 30) == "buy_low"
    assert ac._signal("steal", 10, 12) is None


@needs
def test_compare_end_to_end_flags_boosted_and_missing_players():
    proj = pd.read_parquet(PROJ)
    tw = pd.read_parquet(TW)
    fmt = get_format("yahoo_h2h_9cat")
    pv = value_players(proj, fmt, tw)
    from src.fantasy import reference as ref
    adp = ref.load_adp("2026-27")
    adp = adp[adp["reliable"]].sort_values("adp")
    key = proj.assign(key=proj["PLAYER_NAME"].map(ref.norm_name)).set_index("key")["PLAYER_ID"]
    late = [int(key[k]) for k in adp["key"] if k in key.index and adp.set_index("key").loc[k, "adp"] > 100][:3]
    early = int(key[adp["key"].iloc[2]])
    cur = _synth(proj, boost={p: 2.2 for p in late}, skip={early})
    res = ac.compare(cur, pv, proj, fmt, tw, "2026-27")
    rows = res["rows"].set_index("PLAYER_ID")
    assert res["team_games"] == 20 and res["min_gp"] == 5
    assert all(rows.loc[p, "VERDICT"] == "steal" for p in late)
    assert rows.loc[early, "VERDICT"] == "bust" and rows.loc[early, "CAUSE"] == "availability" and rows.loc[early, "GP"] == 0
    assert set(res["rows"]["VERDICT"]) <= {"steal", "on_track", "bust", "undrafted", "small_sample"}


@needs
def test_api_returns_503_without_gamelogs_and_rows_with_them(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from api import main as api_main          # önce main: fantasy → fantasy_adp sırasıyla yüklensin
    from api import fantasy_adp
    from api.main import app
    client = TestClient(app)
    api_main._RL.clear()
    monkeypatch.setattr(fantasy_adp, "GAMELOGS", tmp_path / "none.parquet")
    assert client.get("/api/fantasy/adp-compare").status_code == 503
    proj = pd.read_parquet(PROJ)
    p = tmp_path / "logs.parquet"
    _synth(proj, games=12).to_parquet(p, index=False)
    monkeypatch.setattr(fantasy_adp, "GAMELOGS", p)
    fantasy_adp._cache.clear()
    r = client.get("/api/fantasy/adp-compare", params={"limit": 300})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["as_of"] and d["adp_snapshot"] == "2026-10-05" and d["players"]
    adps = [x["adp"] for x in d["players"] if x["adp"] is not None]
    assert adps == sorted(adps)                                  # varsayılan: ADP sırası
    v = client.get("/api/fantasy/adp-compare", params={"verdict": "steal", "sort": "edge"}).json()
    assert all(x["verdict"] == "steal" for x in v["players"])
    edges = [x["edge"] for x in v["players"]]
    assert edges == sorted(edges, reverse=True)
    pg = client.get("/api/fantasy/adp-compare", params={"basis": "per_game", "format": "yahoo_h2h_points"})
    assert pg.status_code == 200 and pg.json()["basis"] == "per_game"
    assert client.get("/api/fantasy/adp-compare", params={"sort": "bogus"}).status_code == 422


def _rows(rows):
    out = []
    for r in rows:
        base = {"adp": 50.0, "VERDICT": "on_track", "SIGNAL": None}
        r = {**base, **r}
        r.setdefault("STD_VALUE", r.get("ROS_VALUE", 0.0))
        out.append(r)
    return pd.DataFrame(out)


def _league():
    """Benim: 1 (sell_high, şimdi iyi / ROS kötü), 5 (orta), 6 (orta). Rakip 2: 2 (buy_low yıldız), 3 (buy_low orta). Rakip 3: 4."""
    return _rows([
        {"PLAYER_ID": 1, "STD_RANK": 8, "ROS_RANK": 70, "SIGNAL": "sell_high", "VERDICT": "steal", "STD_VALUE": 4.0, "ROS_VALUE": 1.0},
        {"PLAYER_ID": 5, "STD_RANK": 20, "ROS_RANK": 30, "STD_VALUE": 2.5, "ROS_VALUE": 2.2},
        {"PLAYER_ID": 6, "STD_RANK": 25, "ROS_RANK": 35, "STD_VALUE": 2.2, "ROS_VALUE": 2.0},
        {"PLAYER_ID": 2, "STD_RANK": 12, "ROS_RANK": 3, "SIGNAL": "buy_low", "VERDICT": "bust", "STD_VALUE": 3.0, "ROS_VALUE": 5.0},
        {"PLAYER_ID": 3, "STD_RANK": 40, "ROS_RANK": 18, "SIGNAL": "buy_low", "STD_VALUE": 1.2, "ROS_VALUE": 3.0},
        {"PLAYER_ID": 4, "STD_RANK": 60, "ROS_RANK": 60, "STD_VALUE": 0.5, "ROS_VALUE": 0.5},
    ])


def test_trade_ideas_packages_and_rules():
    from src.fantasy.trade_ideas import signal_map, trade_ideas
    rows = _league()
    rosters = {1: [1, 5, 6], 2: [2, 3], 3: [4]}
    out = trade_ideas(rows, rosters, slot=1, n_pool=6, teams=2)
    assert out["ideas"], "en az bir paket"
    shapes = {i["shape"] for i in out["ideas"]}
    assert shapes <= {"1x1", "2x1", "1x2", "3x2", "2x3"} and len(shapes) > 1
    for i in out["ideas"]:
        assert set(i["give"]) <= {1, 5, 6} and set(i["get"]) <= {2, 3} and i["partner"] == 2     # tek takas ortağı
        assert i["ros_gain"] >= 0.05
        assert i["give_now"] * 1.10 >= i["get_now"]                                               # karşı taraf için adil görünür
        assert any(p["signal"] == "sell_high" for p in i["give_info"]) or any(p["signal"] == "buy_low" for p in i["get_info"])
    assert len({(tuple(sorted(i["give"])), tuple(sorted(i["get"]))) for i in out["ideas"]}) == len(out["ideas"])
    sig = signal_map(rows, {1, 2, 3, 4, 5, 6})
    assert sig[1]["signal"] == "sell_high" and sig[2]["signal"] == "buy_low" and 5 not in sig


def test_two_average_players_do_not_buy_a_star():
    from src.fantasy.trade_ideas import trade_ideas
    rows = _league()
    out = trade_ideas(rows, {1: [1, 5, 6], 2: [2, 3], 3: [4]}, slot=1, n_pool=6, teams=2)
    # 5 + 6 (orta) → 2 (yıldız): değer toplamı yetmiyor, önerilmemeli
    assert not any(set(i["give"]) == {5, 6} and i["get"] == [2] for i in out["ideas"])


def test_extra_players_cost_the_weakest_on_my_roster():
    from src.fantasy.trade_ideas import trade_ideas
    rows = _league()
    rosters = {1: [1, 5, 6], 2: [2, 3], 3: [4]}
    big = trade_ideas(rows, rosters, slot=1, n_pool=6, teams=2, shapes=((1, 2),))["ideas"]
    for i in big:   # 1 ver 2 al: kadro bir fazla; en zayıf kalan oyuncu bırakılır, net kazanç brüt farktan küçük olmalı
        gross = sum(p["ros_value"] for p in i["get_info"]) - sum(p["ros_value"] for p in i["give_info"])
        assert i["ros_gain"] <= gross + 1e-6


@needs
def test_trade_ideas_api(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from api import main as api_main
    from api import fantasy_adp
    client = TestClient(api_main.app)
    api_main._RL.clear()
    proj = pd.read_parquet(PROJ)
    ids = proj["PLAYER_ID"].tolist()
    boost = {p: (1.8 if i % 7 == 0 else 0.5 if i % 5 == 0 else 1.0) for i, p in enumerate(ids)}
    p = tmp_path / "logs.parquet"
    _synth(proj, games=15, boost=boost).to_parquet(p, index=False)
    monkeypatch.setattr(fantasy_adp, "GAMELOGS", p)
    fantasy_adp._cache.clear()
    top = client.get("/api/fantasy/rankings", params={"limit": 13, "offset": 60}).json()["players"]
    r = client.post("/api/fantasy/trade/ideas", json={"format": "yahoo_h2h_9cat", "slot": 1, "roster": [x["player_id"] for x in top], "league_seed": 1})
    assert r.status_code == 200, r.text
    d = r.json()
    assert set(d) >= {"signals", "sell_high", "buy_low", "ideas", "shapes"}
    assert {i["shape"] for i in d["ideas"]} == {"1x1", "2x1", "1x2", "3x2", "2x3"}      # beş paket şeklinin hepsi
    for i in d["ideas"]:
        assert 1 <= len(i["give"]) <= 3 and 1 <= len(i["get"]) <= 3 and i["partner"] != 1
        assert [x["player_id"] for x in i["give_info"]] == i["give"] and all(x["name"] for x in i["get_info"])
    # öneri, analizörün kabul ettiği gövdeyle doğrudan çalışır
    i = next(x for x in d["ideas"] if x["shape"] == "2x1")
    a = client.post("/api/fantasy/trade/analyze", json={"format": "yahoo_h2h_9cat", "slot": 1, "roster": [x["player_id"] for x in top],
                                                         "league_seed": 1, "give": i["give"], "get": i["get"], "sims": 50})
    assert a.status_code == 200, a.text
