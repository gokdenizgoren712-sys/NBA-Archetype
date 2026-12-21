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


# ── Signature Moves + şut haritası ───────────────────────────────────────────

from src.pbp import shots  # noqa: E402


def shot_pbp():
    rows = []
    n = 0
    plan = [(11, "Made Shot", "Step Back Jump Shot", 3, 0, 230), (11, "Made Shot", "Step Back Jump Shot", 3, 5, 232),
            (11, "Missed Shot", "Step Back Jump Shot", 3, 3, 231), (11, "Made Shot", "Driving Layup", 2, 0, 10),
            (13, "Missed Shot", "Driving Layup", 2, 4, 12), (13, "Made Shot", "Pullup Jump Shot", 2, -150, 80),
            (11, "Missed Shot", "", 2, 0, 600)]                   # alt tür boş + saha dışı koordinat
    for pid, at, sub, val, x, y in plan:
        n += 1
        d = ("MISS " if at == "Missed Shot" else "") + f"X {val}PT"
        rows.append(dict(gameId=GID, actionNumber=n, clock="PT10M00.00S", period=1, teamId=HOME, personId=pid, actionType=at,
                         subType=sub, isFieldGoal=1, shotValue=val, shotResult="Made" if at == "Made Shot" else "Missed",
                         scoreHome=None, scoreAway=None, description=d, xLegacy=x, yLegacy=y))
    return pd.DataFrame(rows)


def test_atis_satirlari_ve_hamleler():
    s = shots.shot_rows(shot_pbp())
    assert len(s) == 7 and s["made"].sum() == 4 and s["pts"].sum() == 3 + 3 + 2 + 2
    m = shots.signature_moves(s).set_index(["person_id", "subtype"])
    assert m.loc[(11, "Step Back Jump Shot")].to_dict() == {"fga": 3, "fgm": 2, "pts": 6}
    assert (11, "") not in m.index and len(m) == 4


def test_altigen_merkez_dusme_ve_komsu():
    q, r = shots.hex_of([0.0], [0.0])
    cx, cy = shots.hex_center(q, r)
    assert abs(cx[0]) < 1e-9 and abs(cy[0]) < 1e-9                         # pota merkezli kutu
    # kutunun merkezine yakın her nokta aynı kutuya düşer
    for dx, dy in ((5, 5), (-8, 3), (0, -10)):
        q2, r2 = shots.hex_of([cx[0] + dx], [cy[0] + dy])
        assert (q2[0], r2[0]) == (q[0], r[0])
    q3, r3 = shots.hex_of([100.0], [0.0])
    assert (q3[0], r3[0]) != (q[0], r[0])
    ux, uy = shots.hex_center(q3, r3)
    assert abs(ux[0] - 100) <= shots.HEX_SIZE and abs(uy[0]) <= shots.HEX_SIZE


def test_sut_hex_saha_disini_atar():
    h = shots.shot_hex(shots.shot_rows(shot_pbp()))
    assert h["fga"].sum() == 6                                              # y=600 atıldı
    sb = h[h["person_id"] == 11]
    assert sb["fga"].max() == 3 and sb["fgm"].max() == 2                    # üç step-back aynı/komşu kutu: yakın x,y
    assert shots.shot_hex(pd.DataFrame(columns=["person_id", "subtype", "made", "pts", "x", "y"])).empty


@pytest.fixture
def shot_client(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from api import main, pbp_derive, pbp_history
    from src.pbp.store import Store
    raw = tmp_path / "pbp"
    Store(raw).write_table("2024-25", "pbp", shot_pbp())
    players().assign(SEASON="2024-25").to_parquet(raw / "2024-25__gamelog_player.parquet", index=False)
    monkeypatch.setattr(pbp_derive, "pbp_dir", lambda: raw)
    derived.build_f4(raw, arch_loader=lambda s: {})
    pbp_history.invalidate()
    return TestClient(main.app)


def test_api_hamleler_ve_sut_haritasi(shot_client):
    c = shot_client
    r = c.get("/api/history/signature-moves?player=curry&min_fga=1").json()
    assert r["person_id"] == 11 and r["moves"][0]["move"] == "Step Back Jump Shot" and r["moves"][0]["share"] == 0.75
    assert r["moves"][0]["league_fg_pct"] == round(2 / 3, 4)
    assert c.get("/api/history/signature-moves?player=nobody").json()["code"] == "history.player_not_found"
    assert c.get("/api/history/signature-moves").json()["code"] == "history.player_required"
    ld = c.get("/api/history/signature-moves/leaders?move=step back jump shot&min_fga=1").json()
    assert ld["players"][0]["person_id"] == 11 and ld["players"][0]["fg_pct"] == round(2 / 3, 4)
    assert c.get("/api/history/signature-moves/leaders?move=nope").json()["code"] == "history.move_not_found"
    assert {m["move"] for m in c.get("/api/history/signature-moves/list?min_fga=1").json()["moves"]} >= {"Driving Layup"}
    sm = c.get("/api/history/shot-map?person_id=11").json()
    assert sm["total_fga"] == 4 and sm["hex_size"] == shots.HEX_SIZE and sm["hexes"][0]["league_pct"] is not None
    assert c.get("/api/history/shot-map?player=zzz").json()["code"] == "history.player_not_found"
