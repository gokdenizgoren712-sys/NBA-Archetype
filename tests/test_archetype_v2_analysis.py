# -*- coding: utf-8 -*-
"""Arketip v2 ek analizleri: saf fonksiyonların gerçek çağrısı (sessiz yutulan yollar dahil), health boyutu ve detail ucu."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src import archetype_v2 as av
from src import archetype_v2_analysis as an
from src import archetype_v2_era as era
from src import archetype_v2_validate as v2v

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def S25():
    d = pd.read_parquet(ROOT / "data" / "2025-26__merged_bref.parquet").reset_index(drop=True)
    live = pd.read_parquet(ROOT / "data" / "2025-26__player_scores.parquet")
    sp, W, P, place, pool = era.build_space(d)
    comp = av.live_modifier_scores(d, live)
    S = {"season": "2025-26", "ids": d["PLAYER_ID"].astype(int).to_numpy(), "W": W, "comp": comp, "pooled": pool, "arch": dict(zip(live["PLAYER_ID"].astype(int), live["primary_arch"]))}
    return S, P


def _prev(S):
    rng = np.random.default_rng(1)
    W = np.clip(S["W"] + rng.normal(0, 0.04, S["W"].shape), 0, None)
    W /= W.sum(1, keepdims=True)
    return {**S, "season": "2024-25", "W": W}


def test_make_labels_varsayilan_ayni_ve_adaylar_ayni(S25):
    S, _ = S25
    rows = np.where(S["pooled"] & ~np.isnan(S["W"]).any(1))[0]
    W, C = S["W"][rows], S["comp"].iloc[rows].reset_index(drop=True)
    base = av.make_labels(W, C, era.GROUP_NAMES)
    assert base == av.make_labels(W, C, era.GROUP_NAMES, rank="z")
    allc = av.make_labels(W, C, era.GROUP_NAMES, max_adj=20)
    for rule, kw in (("pct", {}), ("rarity", {"freq": {"All-Around": 0.3}}), ("hyst", {"prior": [{"Speed"}] * len(rows)})):
        alt = av.make_labels(W, C, era.GROUP_NAMES, rank=rule, **kw)
        for a, full in zip(alt, allc):
            assert set(a["adjectives"]) <= set(full["adjectives"])                 # aday kümesi sabit
            assert len(a["adjectives"]) == min(2, len(full["adjectives"]))


def test_adjective_study(S25):
    S, _ = S25
    r = an.adjective_study([_prev(S), S], era.GROUP_NAMES)
    assert set(r["rules"]) == set(an.RULES)
    z, h = r["rules"]["z"], r["rules"]["hyst"]
    assert z["pairs"] > 50 and 0 <= z["empty_share"] <= 1 and z["max_prevalence"] > 0
    assert h["first_adjective_same"] >= z["first_adjective_same"]                    # histerezis geçen sezonu tercih eder
    aa = r["all_around"]
    assert aa["labeled_players"] > 0 and 0 <= aa["another_candidate_has_higher_own_pct_share"] <= 1


def test_kappa_study(S25):
    S, _ = S25
    k = an.kappa_study([_prev(S), S], era.GROUP_NAMES)
    p = k["pooled"]
    assert p["v2_5"]["kappa"] < p["v2_5"]["agree"] and p["primary_12"]["chance"] < p["primary_as_5"]["chance"] + 0.5
    assert k["noun_to_group"] and set(k["pairs"][0]) == {"pair", "v2_5", "primary_12", "primary_as_5"}
    assert an._kappa(np.array([0, 1] * 20), np.array([0, 1] * 20))["kappa"] == 1.0
    assert abs(an._kappa(np.array([0, 1] * 20), np.array([0, 0, 1, 1] * 10))["kappa"]) < 0.1


def test_bootstrap_ve_egri(S25):
    S, P = S25
    X = P[era.FULL].to_numpy(float)[S["pooled"]]
    b = an.bootstrap_dominant(X, n_boot=2)
    assert 0.3 < b["consistency"] <= 1.0 and b["players"] == X.shape[0] and isinstance(b["ok"], bool)
    Wt = S["W"][S["pooled"]]
    Wp = np.clip(Wt + np.random.default_rng(0).normal(0, 0.08, Wt.shape), 0, None)
    Wp /= Wp.sum(1, keepdims=True)
    c = an.margin_curve(Wp, Wt)
    cov = [c[f"{t:.2f}"][0] for t in an.MARGINS]
    assert cov == sorted(cov, reverse=True) and cov[0] == 1.0 and c["0.20"][1] >= c["0.00"][1]


def test_defense_trajectory_gercek_veri():
    fr = {s: pd.read_parquet(ROOT / "data" / f"{s}__player_scores.parquet") for s in ("2024-25", "2025-26")}
    r = an.defense_trajectory(fr)
    assert "error" not in r and set(r["coverage"]) == {"2024-25", "2025-26"}
    shai = r["players"]["Shai Gilgeous-Alexander"]["2025-26"]
    assert shai["rank"] > 0 and shai["of"] > 300 and "Stopper" in shai["up"] and len(shai["down"]) == 4
    assert "Shai Gilgeous-Alexander" in r["delta_latest"]["players"]
    assert set(r["position_mask"]["pg_sg_separating_features"]) == {"Finisher", "Force"}
    assert r["position_mask"]["upper_bound_by_player"]["Shai Gilgeous-Alexander"]["max_sig_change_if_unmasked"] >= 0
    assert an.defense_trajectory({})["status"] == "no_model_or_data"
