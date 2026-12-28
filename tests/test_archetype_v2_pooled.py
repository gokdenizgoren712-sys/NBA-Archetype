# -*- coding: utf-8 -*-
"""Arketip v2 ortak uzay çalışması: gerçek çağrılar (sessiz yutulan yollar dahil), kural varyantları, süre bütçesi, health boyutu."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from api import raw_history_sync as rhs
from src import archetype_v2 as av
from src import archetype_v2_analysis as an
from src import archetype_v2_era as era
from src import archetype_v2_pooled as pl
from src import archetype_v2_validate as v2v
from src import raw_history as rh

ROOT = Path(__file__).resolve().parent.parent
FULL = av.feature_names("full")


@pytest.fixture(scope="module")
def base25():
    d = pd.read_parquet(ROOT / "data" / "2025-26__merged_bref.parquet").reset_index(drop=True)
    P, pm, _ = av.season_matrix(d, "full")
    return d, P, pm


@pytest.fixture(scope="module")
def seasons4(base25):
    d, P, pm = base25
    rng = np.random.default_rng(3)
    out = {}
    for i, s in enumerate(("2022-23", "2023-24", "2024-25", "2025-26")):
        Pn = pd.DataFrame(np.clip(P[FULL].to_numpy(float) + rng.normal(0, 0.04, P[FULL].shape), 0, 1), columns=FULL)
        out[s] = {"P": Pn, "pool": pm, "ids": d["PLAYER_ID"].astype(int).to_numpy(), "avail": list(FULL)}
    return out


def test_k_table_yapi_ve_butce(seasons4):
    pool = pl.stack(seasons4, FULL)
    t = pl.k_table(pool, ks=(4, 5), n_boot=3, folds=3)
    assert set(t["by_K"]) == {"4", "5"} and t["n_boot"] == 3 and t["truncated"] is False and t["players"] > 100
    v = t["by_K"]["5"]
    assert 0.3 < v["bootstrap_dominant"]["mean"] <= 1 and v["bootstrap_dominant"]["n"] == 3 and 0 < v["profile_cosine"] <= 1
    assert v["heldout_rmse"] < v["baseline_rmse"] and 0 < v["heldout_gain"] < 1                  # model tabandan iyi
    assert set(v["leave_season_out"]["by_season"]) == set(seasons4)
    cut = pl.k_table(pool, ks=(4, 5), n_boot=3, budget=0.0)
    assert cut["truncated"] is True and cut["by_K"] == {}                                        # bütçe 0 → hiçbir K koşmaz, dürüstçe işaretli


def test_hizalama_ve_dönem_uyumu(seasons4, base25):
    d, P, pm = base25
    pool = pl.stack(seasons4, FULL)
    base = pl.fit_pooled(pool, 5)
    sp = av.ArchetypeSpace("nmf", 5, "full", 0).fit({"2025-26": d})
    perm, c, mapping = pl.align_to(sp.model, base, pool["X"], era.GROUP_NAMES)
    assert sorted(perm.tolist()) == [0, 1, 2, 3, 4] and c > 0.7 and set(mapping) == set(era.GROUP_NAMES.values())
    ea, Wfull, pmask = pl.era_agreement(base, perm, seasons4, FULL, {"1996+": era.ERAS["1996+"]})
    per = ea["1996+"]
    assert set(per) == set(seasons4) and all(0.5 < v["ridge"] <= 1 and 0.5 < v["masked"] <= 1 for v in per.values())
    amb = pl.ambiguity(per["2025-26"]["_Wr"], per["2025-26"]["_tru"])
    assert amb["truth_in_two_names_among_ambiguous"] >= amb["single_agree_among_ambiguous"] and amb["overall_label_contains_truth"] >= amb["overall_single_agree"]


def test_ambiguity_elle():
    Wp = np.array([[0.40, 0.38, 0.22], [0.80, 0.10, 0.10], [0.34, 0.33, 0.33]])
    Wt = np.array([[0.1, 0.8, 0.1], [0.9, 0.05, 0.05], [0.05, 0.05, 0.9]])
    r = pl.ambiguity(Wp, Wt)
    assert r["ambiguous_share"] == round(2 / 3, 3) and r["truth_in_two_names_among_ambiguous"] == 0.5 and r["single_agree_among_clear"] == 1.0


def test_combo_ve_hybrid_margin(base25):
    d, P, pm = base25
    sp = av.ArchetypeSpace("nmf", 5, "full", 0).fit({"2025-26": d})
    W, _, _ = sp.place(d)
    live = pd.read_parquet(ROOT / "data" / "2025-26__player_scores.parquet")
    comp = av.live_modifier_scores(d, live)
    rows = np.where(pm & ~np.isnan(W.to_numpy()).any(1))[0]
    Wm, C = W.to_numpy()[rows], comp.iloc[rows].reset_index(drop=True)
    allc = av.make_labels(Wm, C, era.GROUP_NAMES, max_adj=20)
    cmb = av.make_labels(Wm, C, era.GROUP_NAMES, rank="combo")
    n_aa = 0
    for a, full in zip(cmb, allc):
        if "All-Around" in a["adjectives"]:
            n_aa += 1
            assert set(full["adjectives"]) == {"All-Around"}                                  # yalnız başka aday yoksa
    assert n_aa < sum("All-Around" in c["adjectives"] for c in av.make_labels(Wm, C, era.GROUP_NAMES))
    base = av.make_labels(Wm, C, era.GROUP_NAMES)
    hyb = av.make_labels(Wm, C, era.GROUP_NAMES, hybrid_margin=0.05)
    srt = np.sort(Wm, axis=1); marg = srt[:, -1] - srt[:, -2]
    assert all((h["second"] is not None) == (b["second"] is not None or m < 0.05) for h, b, m in zip(hyb, base, marg))
    assert sum(h["second"] is not None for h in hyb) > sum(b["second"] is not None for b in base)


def test_chain_labels_zincirleme(base25):
    d, P, pm = base25
    sp = av.ArchetypeSpace("nmf", 5, "full", 0).fit({"2025-26": d})
    W, _, _ = sp.place(d)
    live = pd.read_parquet(ROOT / "data" / "2025-26__player_scores.parquet")
    comp = av.live_modifier_scores(d, live)
    ids = d["PLAYER_ID"].astype(int).to_numpy()
    pooled = pm & ~np.isnan(W.to_numpy()).any(1)
    S1 = {"season": "2024-25", "ids": ids, "W": W.to_numpy(), "comp": comp, "pooled": pooled, "arch": {}}
    S2 = {**S1, "season": "2025-26"}
    ch = an.chain_labels([S2, S1], era.GROUP_NAMES)
    assert list(ch) == ["2024-25", "2025-26"]
    same = sum(ch["2024-25"][i]["label"] == ch["2025-26"][i]["label"] for i in ch["2024-25"])
    assert same / len(ch["2024-25"]) > 0.9 and all("hybrid" in c for c in ch["2025-26"].values())     # aynı girdi + histerezis → aynı etiket
