# -*- coding: utf-8 -*-
"""F1 takım tarihi: Elo, Scorigami, Margins, One of One + türetme + API (sahte veri, ağ yok)."""
import pandas as pd
import pytest

from src.pbp import common, derived, history


def team_log(games):
    """games: [(gid, date, season, home, away, hpts, apts)] → takım-maç satırları (2/maç)."""
    rows = []
    for gid, date, season, h, a, hp, ap in games:
        base = dict(GAME_ID=gid, GAME_DATE=date, SEASON=season, SEASON_TYPE="Regular Season", MIN=240)
        rows.append({**base, "TEAM_ID": 1, "TEAM_ABBREVIATION": h, "TEAM_NAME": h, "MATCHUP": f"{h} vs. {a}", "PTS": hp})
        rows.append({**base, "TEAM_ID": 2, "TEAM_ABBREVIATION": a, "TEAM_NAME": a, "MATCHUP": f"{a} @ {h}", "PTS": ap})
    return pd.DataFrame(rows)


GAMES = [("0000000001", "1947-01-01", "1946-47", "BOS", "NYK", 90, 80),
         ("0000000002", "1947-01-02", "1946-47", "NYK", "BOS", 85, 90),
         ("0000000003", "1947-01-03", "1946-47", "LAL", "BOS", 100, 99),
         ("0000000004", "1948-01-01", "1947-48", "SEA", "BOS", 90, 80)]


def test_clock_ve_clutch():
    assert common.parse_clock("PT05M32.00S") == 332
    assert common.parse_clock("PT00M00.00S") == 0
    assert common.parse_clock("PT45.5S") == 45.5
    assert common.parse_clock("") is None and common.parse_clock(None) is None
    assert common.seconds_elapsed(1, 720) == 0
    assert common.seconds_elapsed(5, 0) == 48 * 60 + 5 * 60
    assert common.seconds_remaining_regulation(4, 100) == 100
    assert common.is_clutch(4, 200, -3) and not common.is_clutch(4, 200, 9) and not common.is_clutch(3, 100, 0)
    assert not common.is_clutch(4, 400, 0)


def test_archetype_map():
    s = pd.DataFrame({"PLAYER_ID": [1, 2, 3], "primary_arch": ["Engine", None, "Hub"]})
    assert common.archetype_map(s) == {1: "Engine", 3: "Hub"}
    assert common.archetype_map(None) == {} and common.archetype_map(pd.DataFrame({"x": [1]})) == {}


def test_games_from_team_log_ev_deplasman():
    g = history.games_from_team_log(team_log(GAMES))
    assert len(g) == 4
    r = g.iloc[0]
    assert (r.HOME, r.AWAY, r.HOME_PTS, r.AWAY_PTS) == ("BOS", "NYK", 90, 80)
    assert history.games_from_team_log(pd.DataFrame()).empty


def test_franchise_eslemesi():
    assert history.franchise("SEA") == "OKC" and history.franchise("NJN") == "BKN"
    assert history.franchise("CHH") == "NOP" and history.franchise("CHA") == "CHA"
    assert history.franchise("XYZ") == "XYZ"
    for old, new in {"UTH": "UTA", "SAN": "SAS", "SDC": "LAC", "BUF": "LAC", "KCK": "SAC", "VAN": "MEM", "NOH": "NOP",
                     "NOK": "NOP", "SEA": "OKC", "NJN": "BKN", "NYN": "BKN", "SDR": "HOU", "WSB": "WAS", "PHO": "PHX",
                     "CHO": "CHA", "CHP": "WAS", "SFW": "GSW", "SYR": "PHI", "MNL": "LAL"}.items():
        assert history.franchise(old) == new, old


def test_elo_kazanan_yukselir_franchise_surer():
    g = history.games_from_team_log(team_log(GAMES))
    e = history.compute_elo(g)
    cur = e["current"]
    assert "OKC" in cur and "SEA" not in cur            # SEA → OKC zinciri
    first = e["games"].iloc[0]
    assert first.HOME_ELO_POST > first.HOME_ELO_PRE and first.AWAY_ELO_POST < first.AWAY_ELO_PRE
    assert abs(first.HOME_ELO_POST + first.AWAY_ELO_POST - 3000) < 0.2         # sıfır toplamlı
    lb = history.elo_leaderboard(e, "peak", 3)
    assert lb and lb[0]["peak_elo"] >= lb[-1]["peak_elo"]
    ch = history.champion_elo(e, {1946: "BOS"})
    assert ch[0]["franchise"] == "BOS" and ch[0]["rank"] >= 1


def test_beraberlik_elo_atlanir():
    g = history.games_from_team_log(team_log([("1", "1947-01-01", "1946-47", "BOS", "NYK", 90, 90)]))
    assert history.compute_elo(g)["games"].empty


def test_scorigami_sayim_lookup_ve_yeni():
    g = history.games_from_team_log(team_log(GAMES + [("0000000005", "1948-01-02", "1947-48", "NYK", "BOS", 80, 90)]))
    s = history.scorigami(g)
    pair90_80 = [r for r in s["table"] if (r["winner"], r["loser"]) == (90, 80)][0]
    assert pair90_80["count"] == 3 and pair90_80["first_date"] == "1947-01-01"
    assert s["unique"] == 2 and s["distinct"] == 3
    assert history.scorigami_lookup(g, 90, 80)["count"] == 3
    assert history.scorigami_lookup(g, 120, 100) == {"winner": 120, "loser": 100, "count": 0, "scorigami": True}
    new = history.new_scorigamis(g, "1947-01-03")
    assert [n["home_pts"] for n in new] == [100]
    assert history.new_scorigamis(g, "1948-01-01") == []         # 90-80 daha önce görülmüştü


def test_margins():
    g = history.games_from_team_log(team_log(GAMES))
    m = history.margins(g, 2)
    assert m["games"] == 4 and m["biggest"][0]["margin"] == 10 and m["closest"][0]["margin"] == 1
    assert {"margin": 1, "games": 1} in m["histogram"]
    assert history.margins(pd.DataFrame())["games"] == 0


def player_log():
    rows = [(1, "A", "BOS", "g1", "1950-01-01", 30, 10, 5), (2, "B", "NYK", "g1", "1950-01-01", 30, 10, 5),
            (3, "C", "LAL", "g2", "1951-01-01", 41, 7, 3), (4, "D", "LAL", "g3", "1952-01-01", 20, 3, None)]
    return pd.DataFrame(rows, columns=["PLAYER_ID", "PLAYER_NAME", "TEAM_ABBREVIATION", "GAME_ID", "GAME_DATE",
                                       "PTS", "REB", "AST"])


def test_one_of_one():
    r = history.one_of_one(player_log())
    assert r["games"] == 3 and r["unique"] == 1 and r["total_lines"] == 2        # AST yok → satır atlanır
    assert r["lines"][0]["player"] == "C" and r["lines"][0]["line"] == "41-7-3"
    assert history.one_of_one(pd.DataFrame())["lines"] == []


@pytest.fixture
def raw_dir(tmp_path):
    from tests.pbp_fakes import HOME_PLAYERS  # noqa: F401  (paket yolu doğrulaması)
    d = tmp_path / "pbp"
    d.mkdir()
    team_log(GAMES[:3]).to_parquet(d / "1946-47__gamelog_team.parquet", index=False)
    team_log(GAMES[3:]).to_parquet(d / "1947-48__gamelog_team.parquet", index=False)
    pl = player_log()
    pl["SEASON"] = "1946-47"
    pl.to_parquet(d / "1946-47__gamelog_player.parquet", index=False)
    return d


def test_derive_f1_yazar_ve_meta(raw_dir):
    s = derived.build_f1(raw_dir)
    assert s["ok"] and s["games"] == 4 and s["seasons"] == 2
    out = derived.derived_dir(raw_dir)
    for n in ("games", "elo_games", "elo_seasons", "scorigami", "one_of_one"):
        assert (out / f"_all__{n}.parquet").exists(), n
    assert derived.read_meta(out)["last_game_date"] == "1948-01-01"


def test_derive_ham_yoksa_dokunmaz(tmp_path):
    assert derived.build_f1(tmp_path)["skipped"] == "no raw gamelog"
    assert not (tmp_path / "derived").exists()


@pytest.fixture
def client(raw_dir, monkeypatch):
    from fastapi.testclient import TestClient

    from api import main, pbp_derive, pbp_history
    monkeypatch.setattr(pbp_derive, "pbp_dir", lambda: raw_dir)
    pbp_history.invalidate()
    return TestClient(main.app)


def test_api_veri_yokken_503(client, tmp_path, monkeypatch):
    from api import pbp_derive
    monkeypatch.setattr(pbp_derive, "pbp_dir", lambda: tmp_path / "bos")
    r = client.get("/api/history/elo/leaderboard")
    assert r.status_code == 503 and r.json()["code"] == "history.no_data"


def test_api_uclari(client, raw_dir):
    derived.build_f1(raw_dir)
    from api import pbp_history
    pbp_history.invalidate()
    assert client.get("/api/history/elo/leaderboard?kind=peak&limit=3").json()["rows"]
    cur = client.get("/api/history/elo/current").json()
    assert cur["as_of"] == "1948-01-01" and cur["rows"][0]["elo"] >= cur["rows"][-1]["elo"]
    assert {r["franchise"] for r in cur["rows"]} == {"BOS", "OKC"}         # 1947-48'de oynayanlar; NYK/LAL düşer
    assert client.get("/api/history/elo/team/okc").json()["seasons"]
    assert client.get("/api/history/elo/team/ZZZ").json()["code"] == "history.team_not_found"
    sc = client.get("/api/history/scorigami").json()
    assert sc["distinct"] == 3 and sc["pairs"][0]["count"] >= sc["pairs"][-1]["count"]
    assert client.get("/api/history/scorigami/lookup?winner=90&loser=80").json()["count"] == 2
    assert client.get("/api/history/scorigami/lookup?winner=80&loser=90").json()["code"] == "history.invalid_score"
    assert client.get("/api/history/scorigami/new").json()["date"] == "1948-01-01"
    assert client.get("/api/history/margins?season=1946-47").json()["games"] == 3
    oo = client.get("/api/history/one-of-one?min_pts=40").json()
    assert oo["total"] == 1 and oo["lines"][0]["player"] == "C"
    assert client.get("/api/history/one-of-one?player=zz").json()["total"] == 0
