# -*- coding: utf-8 -*-
"""Sıfatlı etiket prototipi: kural testleri (sentetik veri; canlıya bağlı değil)."""
import numpy as np
import pandas as pd

from src import sifatli_etiket as se


def _frame(n=60, arch="Engine", seed=0):
    rng = np.random.default_rng(seed)
    d = pd.DataFrame({"PLAYER_ID": range(1, n + 1), "PLAYER_NAME": [f"P{i}" for i in range(n)], "TEAM_ABBREVIATION": "AAA", "POSITION": "PG",
                      "GP": 70, "MIN": 30.0, "primary_arch": arch})
    for m in se.MODS:
        d[f"score_{m}"] = rng.uniform(0.0, 0.6, n)
    return d


def test_esik_ve_en_cok_iki_sifat():
    d = _frame()
    d.loc[0, ["score_Speed", "score_Slashing", "score_Pressure"]] = [0.99, 0.98, 0.97]
    t = se.label_season(d, set(), "a")
    assert t.loc[0, "adj"] == ["Speed", "Slashing"]                     # en yüksek 2, skor sırası
    assert t.loc[0, "label"] == "Speed Slashing Engine"


def test_aktif_ozellik_yoksa_sifatsiz_ve_isim_aynen():
    d = _frame()
    for m in se.MODS:
        d[f"score_{m}"] = 0.1
    t = se.label_season(d, set(), "c")
    assert (t["adj"].str.len() == 0).all() and (t["label"] == "Engine").all()


def test_tekrar_cifti_yazilmaz_ve_all_around_son_care():
    d = _frame()
    d.loc[0, ["score_Playmaking", "score_All-Around", "score_Speed"]] = [0.99, 0.99, 0.99]
    t = se.label_season(d, {("Engine", "Playmaking")}, "a")
    assert t.loc[0, "adj"] == ["Speed"]                                 # Playmaking tekrar, All-Around başka aday varken yok
    d.loc[1, ["score_All-Around"]] = 0.99
    t = se.label_season(d, set(), "a")
    assert t.loc[1, "adj"] == ["All-Around"]                            # tek aday ise yazılır


def test_gravity_nötr_degilse_ve_est_isareti():
    d = _frame()
    d["estimated_modifiers"] = [[] for _ in range(len(d))]
    d.loc[0, "score_Gravity"] = 0.95
    d.at[0, "estimated_modifiers"] = ["Gravity"]
    t = se.label_season(d, set(), "a")
    assert t.loc[0, "est"] == ["Gravity"] and "Gravity (est.)" in t.loc[0, "label"]
    assert "Gravity" not in " ".join(t.loc[1:, "label"])                # eşik altı: sıfat yok


def test_histerezis_onceki_sifati_tercih_eder():
    d = _frame(arch="Spacer")
    d.loc[0, ["score_Speed", "score_Scoring"]] = [0.80, 0.80]
    base = se.label_season(d, set(), "b")
    other = [m for m in ("Speed", "Scoring") if m not in base.loc[0, "adj"][:1]][0]
    d.loc[0, ["score_Speed", "score_Scoring"]] = [0.80, 0.80]
    c = se.label_season(d, set(), "c", prior={1: {other}})
    assert c.loc[0, "adj"][0] == other                                  # eşitlikte geçen sezonki sıfat öne çıkar


def test_tekrar_tablosu_veri_ve_metrik():
    fr = {"2020-21": _frame(arch="Spacer")}
    fr["2020-21"]["score_Speed"] = 0.9                                   # hepsinde aktif → veri>%60
    red, tab = se.redundancy(fr)
    assert ("Spacer", "Speed") in red
    assert se.metric_overlap("Stretch", "Spacer") >= se.METRIC_REDUNDANT


def test_ozellik_tanimlari_degismedi():
    # canlı eşikler (signatures.py) — prototip bunları OKUR, değiştirmez; bayat çıkarsa bilinçli güncelle
    pinned = {"Heliocentric": 0.93, "Pressure": 0.76, "Shotmaker": 0.775, "Three-Level": 0.72, "Scoring": 0.75, "Speed": 0.76, "All-Around": 0.45,
              "Gravity": 0.86, "Stretch": 0.76, "Slashing": 0.76, "Pick-and-Roll": 0.74, "3-and-D": 0.74, "Playmaking": 0.76}
    assert set(se.MODS) == set(pinned)


# ── v2 (Gökdeniz'in 4 düzeltmesi) ──────────────────────────────────────────

def _v2(d, option="A", rule="b", prior=None):
    return se.label_season_v2(d, set(), option, rule, prior)


def test_v2_tek_sifat_ikinci_ayri_alan():
    d = _frame(arch="Spacer")
    d.loc[0, ["score_Speed", "score_Scoring"]] = [0.99, 0.98]
    t = _v2(d)
    assert len(t.loc[0, "adj"]) == 1 and t.loc[0, "adj2"] in ("Speed", "Scoring") and t.loc[0, "label"].count(" ") == 1


def test_v2_gravity_hep_birinci_ve_est_bayragi():
    d = _frame(arch="Engine")
    d["estimated_modifiers"] = [[] for _ in range(len(d))]
    d.loc[0, ["score_Speed", "score_Gravity"]] = [0.99, 0.90]
    d.at[0, "estimated_modifiers"] = ["Gravity"]
    t = _v2(d)
    assert t.loc[0, "adj"] == ["Gravity"] and bool(t.loc[0, "est"]) and t.loc[0, "adj2"] == "Speed"
    assert "est" not in t.loc[0, "label"]                                # metne gömülmez


def test_v2_all_around_hic_yok():
    d = _frame(arch="Stopper")
    for m in se.MODS:
        d[f"score_{m}"] = 0.1
    d.loc[0, "score_All-Around"] = 0.99
    assert _v2(d).loc[0, "adj"] == []


def test_v2_acik_liste_ve_pozisyon():
    d = _frame(arch="Force")
    d.loc[0, ["score_Pressure", "score_3-and-D"]] = [0.99, 0.99]
    assert _v2(d).loc[0, "adj"] == []                                    # Force×Pressure, Force×3-and-D yasak
    d2 = _frame(arch="Finisher")
    d2.loc[0, "score_Slashing"] = 0.99
    assert _v2(d2).loc[0, "adj"] == ["Slashing"]                         # PG: serbest
    d2["POSITION"] = "C"
    assert _v2(d2).loc[0, "adj"] == []                                   # C: Slashing yok
    d3 = _frame(arch="Stopper")
    d3.loc[0, "score_Stretch"] = 0.99
    assert _v2(d3).loc[0, "adj"] == []                                   # Stopper×Stretch yasak
    d4 = _frame(arch="Creator")
    d4.loc[0, "score_Pick-and-Roll"] = 0.99
    assert _v2(d4).loc[0, "adj"] == ["Pick-and-Roll"]                    # P&R serbest


def test_v2_secenek_b_yalniz_ecosystem_gevser_playmaking_hayir():
    red = {("Ecosystem", "Shotmaker"), ("Ecosystem", "Playmaking"), ("Engine", "Playmaking")}
    a, b = se.v2_redundant(red, "A"), se.v2_redundant(red, "B")
    assert ("Ecosystem", "Shotmaker") in a and ("Ecosystem", "Shotmaker") not in b
    assert ("Ecosystem", "Playmaking") in b and ("Engine", "Playmaking") in b
    assert set(se.BAN) <= b and not any(m == "All-Around" for _, m in b)


def test_v2_histerezis_zinciri_tek_sifattan():
    d = _frame(arch="Spacer")
    d.loc[0, ["score_Speed", "score_Scoring"]] = [0.80, 0.80]
    base = _v2(d, rule="c", prior={1: {"Scoring"}})
    assert base.loc[0, "adj"] == ["Scoring"]


# ── v3 (1983-84…2012-13, kısıtlı metrik) ───────────────────────────────────

def _old_frame(n=60, seed=1):
    from src import sifatli_etiket_v3 as v3  # noqa: F401
    rng = np.random.default_rng(seed)
    d = pd.DataFrame({"PLAYER_ID": range(1, n + 1), "PLAYER_NAME": [f"P{i}" for i in range(n)], "TEAM_ABBREVIATION": "AAA", "POSITION": "PG", "GP": 70, "MIN": 30.0,
                      "primary_arch": "Spacer"})
    for c in ("PTS", "REB", "AST", "STL", "BLK", "FGA", "FG_PCT", "FG3A", "FG3_PCT", "FTA", "TOV"):
        d[c] = rng.uniform(0.1, 10, n)
    d["FT_RATE"] = d["FTA"] / d["FGA"]
    return v3.derive(d)


def test_v3_agirlik_payi_ve_kisitli_skor():
    from src import sifatli_etiket_v3 as v3
    assert v3.weight_share("Speed", v3.R_METRICS) == 0 and v3.weight_share("Slashing", v3.H_METRICS) == 0
    assert abs(v3.weight_share("Heliocentric", v3.R1_METRICS) - 0.14) < 1e-9          # v3: yalnız ham sütunlar
    assert abs(v3.weight_share("Heliocentric", v3.R_METRICS) - 0.62) < 1e-9           # v3.1: + türetilmiş (USG, FGM)
    assert v3.weight_share("Scoring", v3.R_METRICS) == 1.0 and v3.weight_share("All-Around", v3.R_METRICS) == 1.0
    d = _old_frame()
    rs = v3.restricted_scores(d)
    assert rs["score_Speed"].isna().all() and rs["score_Gravity"].isna().all() and rs["score_Three-Level"].isna().all()
    # v3 (ham sütun): Playmaking yalnız AST persantili (üst sınır .999)
    r1 = v3.restricted_scores(d, v3.R1_METRICS, derived=False, mask=False)
    assert np.allclose(r1["score_Playmaking"], d["AST"].rank(pct=True).clip(upper=0.999))
    assert rs["score_Scoring"].notna().all() and rs["score_Playmaking"].notna().all()


def test_v3_era_kabul_kesinlik_ve_kapsam():
    from src import sifatli_etiket_v3 as v3
    d = _old_frame()
    d.loc[:30, "STL"] = np.nan                                           # STL yarıdan çoğunda boş → kapsam kapısı (3-and-D kullanır)
    old = {"1990-91": d, "2000-01": _old_frame(seed=2)}
    val = pd.DataFrame({"feature": ["Playmaking", "3-and-D", "Scoring"], "precision_ok": [True, True, False]})
    acc = v3.era_accept(old, val)
    assert "Playmaking" in acc["1983-95"] and "Playmaking" in acc["1996-2012"]
    assert "3-and-D" not in acc["1983-95"] and "3-and-D" in acc["1996-2012"]      # kapsam eski dönemde yetersiz
    assert "Scoring" not in acc["1996-2012"]                                      # kesinlik geçmedi


def test_v3_etiketleme_yalniz_kabul_edilen_ozellik():
    from src import sifatli_etiket_v3 as v3
    d = _old_frame()
    d["primary_arch"] = "Force"
    rs = v3.restricted_scores(d)
    f = v3.with_scores(d, rs, {"Playmaking"})
    assert f["score_Stretch"].isna().all() and f["score_Playmaking"].notna().all()
    t = se.label_season_v2(f, set(), "A", "c", None, plus=True)
    assert set(a for adj in t["adj"] for a in adj) <= {"Playmaking"}


def test_v3_sabit_070_etkisi_ve_dikis():
    from src import sifatli_etiket_v3 as v3
    d = _frame(n=40)
    d["score_Heliocentric"] = 0.80                                          # eşik .93, sabit .70 → hepsi FAZLADAN aktif
    d["score_All-Around"] = 0.60                                            # eşik .45 → .70 ile EKSİK aktif
    e = v3.fixed70_effect({"2020-21": d}, "x")
    assert e["per_feature"]["Heliocentric"] == [40, 0] and e["per_feature"]["All-Around"] == [0, 40]
    a, b = _frame(n=20, arch="Engine"), _frame(n=20, arch="Engine")
    la = pd.DataFrame({"PLAYER_ID": a.PLAYER_ID, "arch": "Engine", "adj": [["Speed"]] * 20})
    lb = pd.DataFrame({"PLAYER_ID": b.PLAYER_ID, "arch": "Engine", "adj": [["Speed"]] * 10 + [[]] * 10})
    sm = v3.seam_table({"2012-13": a, "2013-14": b}, {"2012-13": la, "2013-14": lb})[("2012-13", "2013-14")]
    assert sm["n"] == 20 and abs(sm["changed"] - 0.5) < 1e-9


def test_v3_turetilmis_metrikler_ve_stretch_maskesi():
    from src import sifatli_etiket_v3 as v3
    d = pd.DataFrame({"PLAYER_ID": [1, 2], "PLAYER_NAME": ["A", "B"], "TEAM_ABBREVIATION": ["AAA", "AAA"], "POSITION": ["PG", "C"], "GP": [80, 80], "MIN": [30.0, 30.0],
                      "PTS": [20.0, 20.0], "AST": [5.0, 5.0], "FGA": [15.0, 15.0], "FG_PCT": [0.4, 0.4], "FG3A": [np.nan, 5.0], "FG3_PCT": [np.nan, 0.4],
                      "FTA": [4.0, 4.0], "REB": [4.0, 4.0], "STL": [1.0, 1.0], "BLK": [0.5, 0.5]})
    x = v3.derive(d)
    assert abs(x.at[0, "FGM"] - 6.0) < 1e-9 and x.at[0, "FG3M"] == 0 and x.at[1, "FG3M"] == 2.0         # FG3 ailesi: boş = 0 deneme
    assert abs(x.at[1, "FTM"] - (20 - 12 - 2)) < 1e-9                                                   # FTM = PTS − 2·FGM − FG3M
    assert abs(x.at[0, "TS_PCT"] - 20 / (2 * (15 + 0.44 * 4))) < 1e-9 and abs(x.at[1, "PCT_PTS_3PT"] - 6 / 20) < 1e-9
    assert x["USG_PCT"].notna().all() and x["AST_PCT"].notna().all()
    rs = v3.restricted_scores(d)
    assert rs.at[0, "score_Stretch"] <= 0.30 * 1.0 + 1e-9                                                # PG: PF/C maskesi (×0.30)
