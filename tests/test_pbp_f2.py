# -*- coding: utf-8 -*-
"""F2: kazanma olasılığı modeli, WPA, maç metrikleri, Worth Watching, closers + türetme + API (sahte veri)."""
import numpy as np
import pandas as pd
import pytest

from src.pbp import common, derived, f2, history, winprob


def fake_pbp(season_start: int, n_games: int = 40, seed: int = 0) -> pd.DataFrame:
    """Rastgele yürüyüş maçları: ev takımın hafif üstünlüğü, her skor olayı tek satır, saat dakikaya yayılı."""
    rng = np.random.default_rng(seed + season_start)
    rows = []
    yy = season_start % 100
    for g in range(n_games):
        gid = f"002{yy:02d}{g:05d}"
        n_ev, hs, as_, an = 110, 0, 0, 0
        strength = rng.normal(0.4, 0.8)
        for i in range(n_ev):
            t = i / n_ev * 48 * 60
            period = min(int(t // 720) + 1, 4)
            left = 720 - (t - (period - 1) * 720)
            home = rng.random() < 0.5 + 0.08 * np.tanh(strength)
            pts = int(rng.choice([1, 2, 2, 3]))
            hs, as_ = (hs + pts, as_) if home else (hs, as_ + pts)
            an += 1
            pid = 100 + (i % 5) if home else 200 + (i % 5)
            rows.append(dict(gameId=gid, actionNumber=an, clock=f"PT{int(left // 60):02d}M{left % 60:05.2f}S", period=period,
                             teamId=1 if home else 2, personId=pid, playerName=f"P{pid}", actionType="Made Shot",
                             isFieldGoal=1, shotValue=pts, scoreHome=hs, scoreAway=as_, description="X Layup",
                             shotResult="Made"))
        if hs == as_:                                  # beraberlik olmasın: ev son sayıyı atar
            hs += 1
            an += 1
            rows.append(dict(gameId=gid, actionNumber=an, clock="PT00M01.00S", period=4, teamId=1, personId=100,
                             playerName="P100", actionType="Made Shot", isFieldGoal=1, shotValue=1, scoreHome=hs,
                             scoreAway=as_, description="X Layup", shotResult="Made"))
    return pd.DataFrame(rows)


def test_game_states_ve_sonuc():
    st = winprob.game_states(fake_pbp(2022, 5))
    assert {"margin", "t_reg", "home_won", "pre_home"} <= set(st.columns)
    assert st.groupby("game_id")["home_won"].nunique().max() == 1
    last = st.groupby("game_id").tail(1)
    assert ((last["margin"] > 0).astype(int) == last["home_won"]).all()
    assert winprob.game_states(pd.DataFrame()).empty


def test_model_yonu_ve_brier():
    st = winprob.game_states(fake_pbp(2022, 150))
    m = winprob.fit(st)
    assert m and m["games"] == 150
    p_late_lead = winprob.predict(m, [10], [60], [4])[0]
    p_early_lead = winprob.predict(m, [10], [2000], [1])[0]
    assert p_late_lead > p_early_lead > 0.5                 # aynı fark geç olunca daha belirleyici
    assert winprob.predict(m, [-10], [60], [4])[0] < 0.1
    assert winprob.brier_and_calibration(m, st)["brier"] < 0.2
    assert winprob.fit(pd.DataFrame()) is None


def test_walk_forward_yalniz_gecmisle_egitir():
    by = {f"{y}-{(y + 1) % 100:02d}": winprob.game_states(fake_pbp(y, 60)) for y in range(2019, 2024)}
    wf = winprob.walk_forward(by, min_train=3)
    assert [w["season"] for w in wf] == ["2022-23", "2023-24"]
    assert all(w["brier"] < w["baseline_brier"] for w in wf)


@pytest.fixture(scope="module")
def model_and_data():
    pbp = fake_pbp(2024, 80)
    st = winprob.game_states(pbp)
    m = winprob.fit(st)
    return pbp, m, f2.with_wp(st, m)


def test_wpa_toplami_son_wp_degisimine_esit(model_and_data):
    pbp, m, d = model_and_data
    g = d[d["game_id"] == d["game_id"].iloc[0]]
    # ev takımın olay-sonrası WP değişimi toplamı = ilk olay öncesi WP → son WP farkı
    home_sum = np.where(g["home_scored"], g["wpa"], -g["wpa"]).sum()
    assert abs(home_sum - (g["wp"].iloc[-1] - g["wp_before"].iloc[0])) < 1e-6


def test_game_metrics_ve_worth_watching(model_and_data):
    pbp, m, d = model_and_data
    gm = f2.game_metrics(d)
    assert len(gm) == 80 and gm["excitement"].min() > 0 and gm["heartbreak"].between(0, 100).all()
    fq = f2.feature_quantiles(gm)
    gm["composite"] = f2.composite(gm, fq)
    q = f2.quantiles_of(gm["composite"])
    ww = f2.worth_watching(gm["composite"], q)
    assert ww.min() >= 1 and ww.max() <= 10 and 4.5 <= np.median(ww) <= 6.5
    top = gm.assign(ww=ww).sort_values("ww", ascending=False).iloc[0]
    assert top["ww"] >= 9
    assert len(set(np.round(ww[ww >= 9], 1))) >= 3              # üst uçta ayrışma var (doymuyor)
    t = f2.tags({"ot": 1, "periods": 6, "lead_changes": 9, "min_wp_winner": 0.05, "final_margin": 2,
                 "clutch_swing": 2.0})
    assert {"multiple_overtimes", "many_lead_changes", "big_comeback", "decided_in_final_possessions", "wild_finish"} <= set(t)


def test_wpa_events_ve_closers(model_and_data):
    pbp, m, d = model_and_data
    e = f2.wpa_events(d, pbp, min_abs=0.05)
    assert len(e) and (e["wpa"].abs() >= 0.05).all() and e["player"].str.startswith("P").all()
    c = f2.closers(d, pbp)
    assert len(c) and (c["clutch_pts"] > 0).all() and c["person_id"].isin(list(range(100, 105)) + list(range(200, 205))).all()


@pytest.fixture
def built(tmp_path):
    from src.pbp.store import Store
    raw = tmp_path / "pbp"
    store = Store(raw)
    for y in range(2021, 2025):
        store.write_table(f"{y}-{(y + 1) % 100:02d}", "pbp", fake_pbp(y, 40))
    out = derived.derived_dir(raw)
    return raw, out


def test_build_f2_tam_ve_artimli(built):
    raw, out = built
    r = derived.build_f2(raw)
    assert r["ok"] and r["full"] and r["seasons"] == 4 and r["games"] == 160
    for s in ("2021-22", "2024-25"):
        for n in ("game_metrics", "wpa_events", "closers"):
            assert (out / f"{s}__{n}.parquet").exists()
    gm = pd.read_parquet(out / "2024-25__game_metrics.parquet")
    assert gm["worth_watching"].between(1, 10).all() and (gm["coverage_used"] == 40).all()
    before = (out / "2021-22__game_metrics.parquet").stat().st_mtime_ns
    r2 = derived.build_f2(raw, seasons=["2024-25"])
    assert not r2["full"] and r2["seasons"] == 1
    assert (out / "2021-22__game_metrics.parquet").stat().st_mtime_ns == before      # eski sezona dokunmadı


def test_build_f2_dogrulanmamis_maci_dislar(built):
    raw, out = built
    from src.pbp.store import Store
    gid = "0022400000"
    items = [{"game_id": f"0022400{g:03d}", "status": "mismatch" if g == 0 else "done"} for g in range(40)]
    Store(raw).mark_many("2024-25", "pbp", items)
    derived.build_f2(raw)
    gm = pd.read_parquet(out / "2024-25__game_metrics.parquet")
    assert gid not in set(gm["game_id"]) and int(gm["coverage_used"].iloc[0]) == 39 and int(gm["coverage_games"].iloc[0]) == 40


def test_build_f2_ham_yoksa(tmp_path):
    assert derived.build_f2(tmp_path)["skipped"] == "no raw pbp"


def test_champions_from_games():
    g = pd.DataFrame([("1", "1950-04-01", "1949-50", "MNL", "SYR", 90, 80, "Playoffs"),
                      ("2", "1950-04-05", "1949-50", "SYR", "MNL", 70, 80, "Playoffs"),
                      ("3", "1950-03-01", "1949-50", "SYR", "MNL", 99, 80, "Regular Season")],
                     columns=["GAME_ID", "GAME_DATE", "SEASON", "HOME", "AWAY", "HOME_PTS", "AWAY_PTS", "SEASON_TYPE"])
    assert history.champions_from_games(g) == {1949: "LAL"}


def test_sezon_cikarimi():
    from api import pbp_history
    assert pbp_history._season_of_game("0022500620") == "2025-26"
    assert pbp_history._season_of_game("0029600001") == "1996-97"
    assert pbp_history._season_of_game("bad") is None
    assert common.season_label(1999) == "1999-00"


@pytest.fixture
def client(built, monkeypatch, tmp_path):
    from fastapi.testclient import TestClient

    import api.db as db
    from api import main, pbp_derive, pbp_history
    raw, out = built
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    db.init_db()
    monkeypatch.setattr(pbp_derive, "pbp_dir", lambda: raw)
    # F1 çıktıları (games) için sahte takım log'u: fake_pbp maçlarının kimlikleri
    rows = []
    for y in range(2021, 2025):
        for g in range(40):
            gid = f"002{y % 100:02d}{g:05d}"
            base = dict(GAME_ID=gid, GAME_DATE=f"{y}-11-{1 + g % 28:02d}", SEASON=f"{y}-{(y + 1) % 100:02d}",
                        SEASON_TYPE="Regular Season")
            rows.append({**base, "TEAM_ID": 1, "TEAM_ABBREVIATION": "AAA", "TEAM_NAME": "A", "MATCHUP": "AAA vs. BBB", "PTS": 100 + g})
            rows.append({**base, "TEAM_ID": 2, "TEAM_ABBREVIATION": "BBB", "TEAM_NAME": "B", "MATCHUP": "BBB @ AAA", "PTS": 95})
    pd.DataFrame(rows).to_parquet(raw / "2021-22__gamelog_team.parquet", index=False)
    derived.build_f1(raw)
    derived.build_f2(raw)
    pbp_history.invalidate()
    return TestClient(main.app), raw


def test_api_f2_uclari(client):
    c, raw = client
    wp = c.get("/api/history/wp/model").json()
    assert wp["walk_forward"] and wp["features"]
    gid = "0022400005"
    w = c.get(f"/api/history/worth-watching/{gid}").json()
    assert 1 <= w["worth_watching"] <= 10 and set(w) == {"game_id", "worth_watching", "tags", "season", "coverage"}
    assert "home_pts" not in w and "winner" not in w                   # sonuç sızmaz
    assert c.get("/api/history/worth-watching/0022400999").json()["code"] == "history.game_not_found"
    assert c.get("/api/history/worth-watching/abc").json()["code"] == "history.invalid_game_id"
    day = c.get("/api/history/worth-watching?date=2024-11-06").json()
    assert day["games"] and all("home_pts" not in g for g in day["games"])
    assert c.get("/api/history/worth-watching?season=2024-25&min_score=9&limit=3").json()["games"]
    assert len(c.get("/api/history/craziest?limit=3").json()["games"]) == 3
    hb = c.get("/api/history/heartbreak?season=2023-24&limit=2").json()["games"]
    assert hb[0]["heartbreak"] >= hb[1]["heartbreak"]
    assert c.get("/api/history/heartbreak?season=bad").json()["code"] == "history.invalid_season"
    bs = c.get("/api/history/biggest-shots?limit=5").json()["shots"]
    assert bs and abs(bs[0]["wpa"]) >= abs(bs[-1]["wpa"])
    cl = c.get("/api/history/closers?min_clutch_pts=1&limit=5").json()
    assert cl["players"] and cl["players"][0]["clutch_wpa"] >= cl["players"][-1]["clutch_wpa"]
    assert c.get("/api/history/closers/archetypes?min_clutch_pts=1").json()["season"] == "2024-25"
    ch = c.get("/api/history/elo/champions").json()
    assert ch["rows"] == []                                           # sahte veride playoff yok


def test_api_rankit_eslemesi(client):
    from api.db import get_conn
    c, _ = client
    with get_conn() as conn:
        conn.execute("""INSERT INTO rankit_matches(id,sport,season,starts_at,provider,provider_match_id)
                        VALUES(900,'Basketball','2024-25','2024-11-06T00:00:00Z','nba','0022400005')""")
        conn.execute("""INSERT INTO rankit_matches(id,sport,season,starts_at,provider,provider_match_id)
                        VALUES(901,'Football','2024-25','2024-11-06T00:00:00Z','fotmob','123')""")
    r = c.get("/api/history/worth-watching/rankit/900").json()
    assert r["game_id"] == "0022400005" and 1 <= r["worth_watching"] <= 10
    assert c.get("/api/history/worth-watching/rankit/901").json()["code"] == "history.game_not_found"
    assert c.get("/api/history/worth-watching/rankit/12345").json()["code"] == "history.game_not_found"


def test_needs_rebuild_surum_ve_eksik_f2(built, monkeypatch):
    raw, out = built
    assert derived.needs_rebuild(raw) == "no derived meta"
    derived.build_f1(raw) if list(raw.glob("*gamelog_team*")) else None
    derived.build_f2(raw)
    (out / "_meta.json").write_text('{"version": "1"}', encoding="utf-8")
    assert "version 1" in derived.needs_rebuild(raw)
    (out / "_meta.json").write_text(f'{{"version": "{derived.DERIVE_VERSION}"}}', encoding="utf-8")
    derived.build_f4(raw, arch_loader=lambda s: {})
    assert derived.needs_rebuild(raw) is None
    (out / "_all__wp_model.json").unlink()
    assert derived.needs_rebuild(raw) == "f2 model missing or stale"


def test_eski_model_surumu_tam_yeniden_egitir(built):
    raw, out = built
    derived.build_f2(raw)
    p = out / "_all__wp_model.json"
    import json
    d = json.loads(p.read_text())
    d["version"] = "0"
    p.write_text(json.dumps(d))
    assert derived.build_f2(raw, seasons=["2024-25"])["full"] is True


def test_ham_yokken_rebuild_gerekmez(tmp_path):
    assert derived.needs_rebuild(tmp_path) is None


def test_closers_ve_buyuk_sutlar_oyuncu_adi_kutu_kaydindan(built):
    """Diskteki pbp'de playerName YOK (store._compact atar); adlar gamelog_player'dan gelmeli."""
    raw, out = built
    ids = list(range(100, 105)) + list(range(200, 205))
    for y in range(2021, 2025):
        s = f"{y}-{(y + 1) % 100:02d}"
        pd.DataFrame([dict(PLAYER_ID=i, PLAYER_NAME=f"Name {i}", TEAM_ID=1, GAME_ID="x") for i in ids]).to_parquet(
            raw / f"{s}__gamelog_player.parquet", index=False)
    derived.build_f2(raw)
    cl = pd.read_parquet(out / "2024-25__closers.parquet")
    assert len(cl) and cl["player"].str.startswith("Name ").all()
    ev = pd.read_parquet(out / "2024-25__wpa_events.parquet")
    assert len(ev) and ev["player"].str.startswith("Name ").all()
