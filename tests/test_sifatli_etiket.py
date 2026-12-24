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
