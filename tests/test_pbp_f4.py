# -*- coding: utf-8 -*-
"""F4: asist ağı (+ ileride hamleler, şut haritası, rivalries, nemesis, milestone) — sahte veri."""
import pandas as pd
import pytest

from src.pbp import derived, network

GID = "0022400001"
HOME, AWAY = 1, 2
ROSTER = {11: ("Curry", HOME), 12: ("Green", HOME), 13: ("Thompson", HOME), 21: ("James", AWAY), 22: ("Green", AWAY)}


def pbp():
    rows, n = [], 0

    def add(pid, action="Made Shot", desc="", sub="Jump Shot", pts=2, **kw):
        nonlocal n
        n += 1
        name, team = ROSTER[pid]
        rows.append(dict(gameId=GID, actionNumber=n, clock="PT10M00.00S", period=1, teamId=team, personId=pid,
                         playerName=name, actionType=action, subType=sub, isFieldGoal=int(action in ("Made Shot", "Missed Shot")),
                         shotValue=pts, shotResult="Made" if action == "Made Shot" else "Missed", scoreHome=None, scoreAway=None,
                         description=desc, xLegacy=kw.get("x", 0), yLegacy=kw.get("y", 100)))
    add(13, desc="Thompson 26' 3PT Jump Shot (3 PTS) (Curry 1 AST)", pts=3)
    add(13, desc="Thompson 24' 3PT Jump Shot (6 PTS) (Curry 2 AST)", pts=3)
    add(11, desc="Curry Layup (2 PTS) (Green 1 AST)")                 # Green: yalnız ev takımında bir Green → eşlenir
    add(21, desc="James Driving Layup (2 PTS) (Green 1 AST)")         # deplasmanda Green(22) → AWAY'in Green'i
    add(11, desc="Curry 3PT Jump Shot (5 PTS)", pts=3)                # asistsiz
    add(11, action="Missed Shot", desc="MISS Curry Layup (Green 2 AST)")  # kaçan şut sayılmaz
    return pd.DataFrame(rows)


def players():
    names = {11: "Stephen Curry", 12: "Draymond Green", 13: "Klay Thompson", 21: "LeBron James", 22: "Jalen Green",
             14: "Jaren Jackson Jr."}
    return pd.DataFrame([dict(GAME_ID=GID, TEAM_ID=ROSTER[p][1] if p in ROSTER else HOME, PLAYER_ID=p, PLAYER_NAME=n)
                         for p, n in names.items()])


def test_parse_assister():
    assert network.parse_assister("X (3 PTS) (Curry 5 AST)") == "Curry"
    assert network.parse_assister("X (3 PTS)") is None and network.parse_assister(None) is None
    assert network.parse_assister("X (De'Aaron Fox 12 AST)") == "De'Aaron Fox"


def test_asist_kenarlari():
    e = network.assist_edges(pbp(), players())
    assert len(e) == 4
    got = {(r.passer_id, r.scorer_id): r.pts for r in e.itertuples()}
    assert got[(11, 13)] == 3 and got[(12, 11)] == 2 and got[(22, 21)] == 2
    net = network.aggregate_edges(e).set_index(["passer_id", "scorer_id"])
    assert net.loc[(11, 13), "ast"] == 2 and net.loc[(11, 13), "pts"] == 6 and net.loc[(11, 13), "games"] == 1


def test_ayni_soyadli_iki_oyuncu_atlanir():
    pl = pd.concat([players(), pd.DataFrame([dict(GAME_ID=GID, TEAM_ID=HOME, PLAYER_ID=99, PLAYER_NAME="Other Green")])])
    e = network.assist_edges(pbp(), pl)
    assert (12, 11) not in {(r.passer_id, r.scorer_id) for r in e.itertuples()}               # ev takımda 2 Green → belirsiz, atla
    assert network.assist_edges(pd.DataFrame()).empty and network.assist_edges(pbp()).empty   # kutu kaydı yoksa eşleşme yok


def test_soyadi_ekleri():
    assert network.surname_keys("Jaren Jackson Jr.") == {"jackson jr.", "jackson"}
    assert network.surname_keys("Nene") == {"nene"}


def test_arketip_agi():
    net = network.aggregate_edges(network.assist_edges(pbp(), players()))
    arch = {11: "Engine", 12: "Connector", 13: "Spacer", 21: "Finisher", 22: "Connector"}
    a = network.archetype_network(net, arch).set_index(["passer_arch", "scorer_arch"])
    assert a.loc[("Engine", "Spacer"), "ast"] == 2 and a.loc[("Engine", "Spacer"), "share_of_passer"] == 1.0
    assert network.archetype_network(net, {}).empty


@pytest.fixture
def built(tmp_path):
    from src.pbp.store import Store
    raw = tmp_path / "pbp"
    Store(raw).write_table("2024-25", "pbp", pbp())
    players().assign(SEASON="2024-25").to_parquet(raw / "2024-25__gamelog_player.parquet", index=False)
    return raw, {11: "Engine", 12: "Connector", 13: "Spacer", 21: "Finisher", 22: "Connector"}


def test_build_f4_ve_meta(built):
    raw, arch = built
    r = derived.build_f4(raw, arch_loader=lambda s: arch)
    assert r["ok"] and r["full"] and r["seasons"] == 1
    out = derived.derived_dir(raw)
    assert (out / "2024-25__assists.parquet").exists() and (out / "2024-25__assist_arch.parquet").exists()
    m = derived._read_json(out / "_f4_meta.json")
    assert m["seasons_built"] == ["2024-25"] and m["archetype_seasons"] == ["2024-25"] and "assists" in m["steps"]
    assert not derived.build_f4(raw, seasons=["2024-25"], arch_loader=lambda s: arch)["full"]
    assert derived.build_f4(raw.parent / "yok")["skipped"] == "no raw pbp"


@pytest.fixture
def client(built, monkeypatch):
    from fastapi.testclient import TestClient

    from api import main, pbp_derive, pbp_history
    raw, arch = built
    monkeypatch.setattr(pbp_derive, "pbp_dir", lambda: raw)
    derived.build_f4(raw, arch_loader=lambda s: arch)
    pbp_history.invalidate()
    return TestClient(main.app)


def test_api_asist_agi(client):
    r = client.get("/api/history/assist-network?min_ast=1").json()
    assert r["season"] == "2024-25" and r["edges"][0]["ast"] == 2
    assert client.get("/api/history/assist-network?min_ast=1&player=thomp").json()["edges"]
    assert client.get("/api/history/assist-network?min_ast=5").json()["edges"] == []
    a = client.get("/api/history/assist-network/archetypes?min_ast=1").json()
    assert a["archetypes_available"] and a["pairs"]
    assert client.get("/api/history/assist-network?season=1999-00").json()["code"] == "history.season_not_found"
