# -*- coding: utf-8 -*-
"""F3: dilimleme, beşli/ikili/üçlü net rating, on/off, kapatan beşli, arketip uyumu + türetme + API (sahte veri)."""
import numpy as np
import pandas as pd
import pytest

from src.pbp import derived, lineups as L

GID = "0022400001"
HOME, AWAY = 1, 2
H = [11, 12, 13, 14, 15]            # 15 ilk yarı, 16 ikinci yarı
H_SUB = 16
A = [21, 22, 23, 24, 25]


def rotation():
    rows = []
    for p in H[:4] + A:
        rows.append((HOME if p < 20 else AWAY, p, 0.0, 28800.0))
    rows.append((HOME, 15, 0.0, 14400.0))
    rows.append((HOME, H_SUB, 14400.0, 28800.0))
    return pd.DataFrame([dict(GAME_ID=GID, TEAM_ID=t, PERSON_ID=p, IN_TIME_REAL=i, OUT_TIME_REAL=o) for t, p, i, o in rows])


def pbp():
    """Olay çizgisi: (periyot, kalan sn, takım, oyuncu, puan). Skor kümülatif; 2'lik şutlar."""
    plan = [(1, 600, HOME, 11), (1, 400, HOME, 12), (1, 200, HOME, 13), (2, 300, AWAY, 21),
            (3, 600, AWAY, 21), (3, 500, AWAY, 22), (3, 400, AWAY, 23), (3, 300, AWAY, 24),
            (4, 250, HOME, 12)]
    rows, hs, as_ = [], 0, 0
    for n, (per, left, team, pid) in enumerate(plan, 1):
        hs, as_ = (hs + 2, as_) if team == HOME else (hs, as_ + 2)
        rows.append(dict(gameId=GID, actionNumber=n, clock=f"PT{left // 60:02d}M{left % 60:02d}.00S", period=per, teamId=team,
                         personId=pid, playerName=f"P{pid}", actionType="Made Shot", subType="", isFieldGoal=1, shotValue=2,
                         shotResult="Made", scoreHome=hs, scoreAway=as_, description="X Layup"))
    # kaçan şut + turnover (top sayımı): ilk yarı, ev takım
    rows.append(dict(gameId=GID, actionNumber=100, clock="PT09M00.00S", period=1, teamId=HOME, personId=11, playerName="P11",
                     actionType="Turnover", subType="", isFieldGoal=0, shotResult="", scoreHome=None, scoreAway=None, description="TO"))
    return pd.DataFrame(rows)


def pick(lin, team, players):
    m = (lin["team_id"] == team) & (lin["players"] == tuple(sorted(players)))
    assert m.sum() == 1, (team, players)
    return lin[m].iloc[0]


@pytest.fixture(scope="module")
def segs():
    return L.game_segments(rotation(), pbp())


def test_dilimler_beşli_ve_puan(segs):
    lin = L.aggregate_lineups(segs)
    a = pick(lin, HOME, H[:4] + [15])
    b = pick(lin, HOME, H[:4] + [H_SUB])
    assert (a.pts_for, a.pts_against) == (6, 2) and a.secs == 1440
    assert (b.pts_for, b.pts_against) == (2, 8) and b.secs == 1440
    assert a.poss_for == 4 and a.poss_against == 1                  # 3 şut + 1 turnover; rakip 1 şut
    assert b.closing_games == 1 and a.closing_games == 0            # ikinci yarının beşlisi kapatır
    away = pick(lin, AWAY, A)
    assert away.secs == 2880 and away.pts_for == 10 and away.pts_against == 8 and away.closing_games == 1


def test_clutch_dilimi_sinir_ve_fark(segs):
    lin = L.aggregate_lineups(segs)
    b = pick(lin, HOME, H[:4] + [H_SUB])
    # son 5 dk başlangıcında fark -4 (≤5) → clutch; içinde ev 2 sayı attı
    assert b.c_pts_for == 2 and b.c_pts_against == 0 and b.c_secs == 300


def test_net_rating_ve_on_off(segs):
    lin = L.aggregate_lineups(segs)
    oo = L.on_off(lin).set_index("person_id")
    assert oo.loc[15, "on_pts_for"] == 6 and oo.loc[H_SUB, "on_pts_for"] == 2
    # 15 sahadayken iyi, yokken kötü; 16 tersi
    assert oo.loc[15, "on_off"] > 0 > oo.loc[H_SUB, "on_off"]
    assert oo.loc[11, "off_secs"] == 0                              # 11 hep sahada → off yok
    assert np.isnan(L.net_rating([5], [3], [0], [0])[0])
    assert L.net_rating([10], [0], [100], [100])[0] == 10.0


def test_ikili_uclu_genisletme(segs):
    lin = L.aggregate_lineups(segs)
    d = L.expand(lin, 2)
    secs = lambda g: float(d[(d["team_id"] == HOME) & (d["group"] == g)]["secs"].iloc[0])  # noqa: E731
    assert secs((11, 12)) == 2880                                   # ikisi de hep sahada
    assert secs((11, 15)) == 1440
    assert len(L.expand(lin, 3)) > len(d) / 2 and L.expand(pd.DataFrame(), 2).empty


def test_arketip_uyumu_ve_shrink(segs):
    lin = L.aggregate_lineups(segs)
    arch = {p: ("Engine" if p in (11, 15) else "Spacer") for p in H + [H_SUB] + A}
    fit = L.archetype_fit(L.expand(lin, 2), arch, 2).set_index("key")
    assert {"Engine|Spacer", "Spacer|Spacer", "Engine|Engine"} >= set(fit.index) and fit["n_groups"].sum() > 0
    assert (fit["kind"] == "duo").all()
    assert L.archetype_fit(L.expand(lin, 2), {}, 2).empty                              # arketip yoksa boş
    assert abs(float(L.shrunk_net(10, 50, 500))) < abs(10 / 50 * 100)                                              # örnek küçükse 0'a çekilir


def test_eksik_rotasyon_bos_doner():
    assert L.game_segments(pd.DataFrame(), pbp()).empty
    assert L.game_segments(rotation(), pd.DataFrame()).empty


@pytest.fixture
def built(tmp_path):
    from src.pbp.store import Store
    raw = tmp_path / "pbp"
    st = Store(raw)
    st.write_table("2024-25", "pbp", pbp())
    st.write_table("2024-25", "rotation", rotation())
    arch = {p: ("Engine" if p in (11, 15) else "Spacer") for p in H + [H_SUB] + A}
    return raw, arch


def test_build_f3(built):
    raw, arch = built
    r = derived.build_f3(raw, arch_loader=lambda s: arch)
    assert r["ok"] and r["full"] and r["seasons"] == 1 and r["games"] == 1
    out = derived.derived_dir(raw)
    for n in ("lineups", "duos", "trios", "onoff", "arch_fit_duos", "arch_fit_trios"):
        assert (out / f"2024-25__{n}.parquet").exists(), n
    m = derived._read_json(out / "_f3_meta.json")
    assert m["seasons_built"] == ["2024-25"] and m["archetype_seasons"] == ["2024-25"]
    assert m["coverage"]["2024-25"] == {"used": 1, "games": 1}
    again = derived.build_f3(raw, seasons=["2024-25"], arch_loader=lambda s: arch)
    assert not again["full"]


def test_build_f3_dogrulanmamis_rotasyon_dislanir(built):
    raw, arch = built
    from src.pbp.store import Store
    Store(raw).mark_many("2024-25", "rotation", [{"game_id": GID, "status": "mismatch"}])
    r = derived.build_f3_season(raw, "2024-25", arch=arch)
    assert r.get("skipped") == "no usable games" or r["games"] == 0


def test_build_f3_ham_yoksa(tmp_path):
    assert derived.build_f3(tmp_path)["skipped"] == "no raw rotation"


def test_needs_rebuild_f3(built):
    raw, arch = built
    assert derived.needs_rebuild(raw) is not None
    derived.build_f1(raw) if list(raw.glob("*gamelog_team*")) else None
    out = derived.derived_dir(raw)
    out.mkdir(parents=True, exist_ok=True)
    (out / "_all__wp_model.json").write_text(f'{{"version": "{derived.DERIVE_VERSION}"}}')
    (out / "_all__ww_quantiles.json").write_text("{}")
    derived.build_f3(raw, arch_loader=lambda s: arch)
    derived.build_f4(raw, arch_loader=lambda s: arch)
    (derived.derived_dir(raw) / "_meta.json").write_text(f'{{"version": "{derived.DERIVE_VERSION}"}}')
    assert derived.needs_rebuild(raw) == "rapm missing or stale"      # B3: F3 tamam ama RAPM henüz yok
    derived.build_rapm(raw)
    assert derived.needs_rebuild(raw) is None
    (derived.derived_dir(raw) / "_f3_meta.json").unlink()
    assert derived.needs_rebuild(raw) == "f3 missing or stale"


@pytest.fixture
def client(built, monkeypatch):
    from fastapi.testclient import TestClient

    from api import main, pbp_derive, pbp_history
    from src.pbp import common
    raw, arch = built
    monkeypatch.setattr(pbp_derive, "pbp_dir", lambda: raw)
    monkeypatch.setattr(common, "load_archetype_map", lambda season, read=None: arch)
    derived.build_f3(raw, arch_loader=lambda s: arch)
    pbp_history.invalidate()
    return TestClient(main.app)


def test_api_f3(client):
    r = client.get("/api/history/lineups?min_minutes=0&limit=5").json()
    assert r["season"] == "2024-25" and r["coverage"] == {"used": 1, "games": 1}
    assert r["lineups"][0]["net_rating"] >= r["lineups"][-1]["net_rating"]
    cl = client.get("/api/history/lineups?min_minutes=0&clutch=true").json()["lineups"]
    assert any(x["pts_for"] == 2 for x in cl)
    assert client.get("/api/history/lineups?season=1999-00").json()["code"] == "history.season_not_found"
    assert client.get("/api/history/duos?min_minutes=0&player=P1").status_code == 200
    d = client.get("/api/history/duos?min_minutes=0&limit=3").json()
    assert d["duos"] and "group" in d["duos"][0]
    assert client.get("/api/history/trios?min_minutes=0").json()["trios"]
    oo = client.get("/api/history/on-off?min_minutes=0&limit=50").json()["players"]
    assert {p["archetype"] for p in oo} <= {"Engine", "Spacer"}
    assert client.get("/api/history/on-off?min_minutes=0&archetype=engine").json()["players"]
    cb = client.get("/api/history/closing-lineups").json()["lineups"]
    assert {c["closing_games"] for c in cb} == {1}
    fit = client.get("/api/history/archetype-fit?kind=duo&min_poss=0").json()
    assert fit["seasons"] == ["2024-25"] and fit["pairs"] and "hand_affinity" in fit["pairs"][0]
    assert "rank_correlation_with_hand_matrix" in fit
    tf = client.get("/api/history/archetype-fit?kind=trio&min_poss=0").json()
    assert tf["trios"]


def test_build_rapm_ve_api(built, monkeypatch):
    """F3'ün yazdığı gözlemlerden RAPM türetilir; 1 maçlık veride CV atlanır (r2 None) ama bozulmaz."""
    from fastapi.testclient import TestClient

    from api import main, pbp_derive, pbp_history
    from src.pbp import common
    raw, arch = built
    derived.build_f1(raw) if list(raw.glob("*gamelog_team*")) else None
    derived.build_f3(raw, arch_loader=lambda s: arch)
    r = derived.build_rapm(raw)
    assert r["ok"] and r["seasons"] == 1
    out = derived.derived_dir(raw)
    assert (out / "2024-25__rapm_obs.parquet").exists() and (out / "_all__rapm.parquet").exists()
    meta = derived._read_json(out / "_rapm_meta.json")
    assert meta["seasons_built"] == ["2024-25"] and meta["stats"]["2024-25"]["r2"] is None
    df = pd.read_parquet(out / "_all__rapm.parquet")
    assert len(df) >= 10 and np.allclose(df["RAPM"], df["O"] + df["D"], atol=2e-3)
    # F3 yeniden koşunca (obs dosyası var) RAPM ikinci koşuda aynı sonucu verir; yalnız-son-sezon yolu mevcut dosyayı korur
    r2 = derived.build_rapm(raw, seasons=["2024-25"])
    assert r2["ok"] and r2["full"] is False
    monkeypatch.setattr(pbp_derive, "pbp_dir", lambda: raw)
    monkeypatch.setattr(common, "load_archetype_map", lambda season, read=None: arch)
    pbp_history.invalidate()
    c = TestClient(main.app)
    j = c.get("/api/history/rapm?min_poss=0").json()
    assert j["season"] == "2024-25" and len(j["players"]) >= 10 and j["fit"]["lam"] == 2000.0
    assert {"O", "D", "RAPM", "archetype"} <= set(j["players"][0])
    assert {"schedule_games", "used_games", "used_pct"} <= set(j["fit"]) and "coverage" not in j["fit"]
    assert {"schedule_games", "used_pct"} <= set(pbp_history._fit_info(derived._read_json(derived.derived_dir(raw) / "_rapm_meta.json"), "2024-25"))
    assert c.get("/api/history/rapm?season=2024-25&min_poss=0&sort=d&limit=3").json()["players"][0]["D"] >= \
        c.get("/api/history/rapm?season=2024-25&min_poss=0&sort=d&limit=3").json()["players"][-1]["D"]
    assert c.get("/api/history/rapm?season=1999-00").json()["code"] == "history.season_not_found"
    assert c.get("/api/history/rapm?player=zzzz").json()["code"] == "history.player_not_found"
    assert "2024-25" in c.get("/api/history/seasons").json()["rapm"]


def test_rapm_sensitivity_runs_on_real_pipeline(built):
    """rotation_study.rapm_sensitivity (try/except ile yutulan yol) gerçek RAPM çıktısı + ek maç kümesiyle çağrılır."""
    from src.pbp import rotation_study
    raw, arch = built
    derived.build_f1(raw) if list(raw.glob("*gamelog_team*")) else None
    derived.build_f3(raw, arch_loader=lambda s: arch)
    derived.build_rapm(raw)
    from src.pbp.store import Store
    gid = str(Store(raw).read_table("2024-25", "rotation")["GAME_ID"].iloc[0]).zfill(10)
    r = rotation_study.rapm_sensitivity(raw, "2024-25", {gid})
    assert r.get("season") == "2024-25" and "error" not in r and (r.get("state") or r.get("players") is not None)
    assert rotation_study.rapm_sensitivity(raw, "2024-25", set())["state"] == "no_published_or_no_extra"
