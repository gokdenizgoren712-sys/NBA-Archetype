# -*- coding: utf-8 -*-
"""A2: validation_report — optimizer ile tutarlılık + sızıntı dedektörü (sentetik)."""
import numpy as np
import pandas as pd

from src import engine, validation_report as vr


def _league(n=400, n_gt=40, seed=0, informative=True):
    rng = np.random.default_rng(seed)
    names = [f"P{i}" for i in range(n)]
    base = rng.uniform(0, 1, n)
    df = pd.DataFrame({"PLAYER_NAME": names, "score_A": base, "score_B": rng.uniform(0, 1, n)})
    gt_names = list(df.sort_values("score_A", ascending=False)["PLAYER_NAME"][:n_gt])
    gt = {}
    for i, nm in enumerate(gt_names):
        s = set()
        a = float(df.loc[df.PLAYER_NAME == nm, "score_A"].iloc[0])
        if (informative and a > 0.985) or (not informative and rng.random() < 0.3):
            s.add("A")
        if rng.random() < 0.3:                      # B: skordan bağımsız (saf gürültü etiket)
            s.add("B")
        gt[nm] = s
    return df, gt


def test_learn_q_engine_optimize_ile_ayni():
    df, gt = _league()
    names = list(gt)
    sub = df.set_index("PLAYER_NAME").loc[names]
    scores = sub[["score_A", "score_B"]].rename(columns={"score_A": "A", "score_B": "B"}).reset_index(drop=True)
    ref = engine.optimize_thresholds(scores, {n: gt[n] for n in names}, pd.Series(names))
    for c in ("A", "B"):
        truth = np.array([c in gt[n] for n in names])
        if c in ref:
            assert round(vr.learn_q(scores[c].to_numpy(), truth), 3) == ref[c]["percentile"]


def test_gurultu_etikette_ornekleme_ici_sismeli_dis_degil():
    """Saf gürültü etikette örneklem-içi F1 > LOO F1 (aşırı uyum yakalanıyor); bilgi veren etikette fark küçük."""
    df, gt = _league(informative=False, seed=3)
    thr = {"A": 0.8, "B": 0.8}
    rep = vr.run(df, gt, ["A", "B"], thr)
    s = rep["summary"]
    assert s["subset_in_sample"]["macro_F1"] >= s["subset_loo"]["macro_F1"] - 1e-9
    assert set(rep["validatable"]) <= {"A", "B"}


def test_protokoller_ve_alanlar():
    df, gt = _league()
    rep = vr.run(df, gt, ["A", "B"], {"A": 0.8, "B": 0.8})
    for p in vr.PROTOCOLS:
        for k in ("in_sample", "loo", "k5"):
            assert 0.0 <= rep[p][k]["jaccard"] <= 1.0
            assert rep[p][k]["n_players"] == len(gt)
    md = vr.to_markdown(rep, "test")
    assert "league_native" in md and "Özet" in md


def test_folds_kapsam():
    for kind, n_folds in (("loo", 17), ("k5", 5)):
        fs = vr.folds(17, kind)
        assert len(fs) == n_folds
        assert sorted(np.concatenate(fs).tolist()) == list(range(17))     # her oyuncu tam bir kez test


def test_candidate_effect_sifir_agirlik_ve_gurultu_kontrolu(tmp_path):
    """weight=0 → aday = baseline (delta 0); sütun/anahtarlar tam. Sentetik lig (test_invariants.synth)."""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).parent))
    import test_invariants as ti
    df = ti.synth(n=200)
    df.to_parquet(tmp_path / "2025-26__merged.parquet", index=False)
    rng = np.random.default_rng(1)
    metric = pd.DataFrame({"PLAYER_ID": df["PLAYER_ID"], "CAND": rng.normal(size=len(df))})
    # GT: skorları yüksek 12 oyuncuya Engine/Spacer etiketi (yalnız kablolama testi)
    gt = {f"P{i}": ({"Engine"} if i % 2 else {"Spacer"}) for i in range(1, 13)}
    r = vr.candidate_effect("2025-26", metric, ["Spacer"], 0.0, gt, data_dir=tmp_path)
    assert r["metric"] == "CAND" and all(abs(v) < 1e-9 for v in r["delta"].values())
    assert "manual_league" in r["delta"] and "league_native_loo" in r["delta"] and "Spacer" in r["per_noun_manual"]


def test_learn_thresholds_lig_kuantili_ve_sinyalsiz_atlanir():
    """A2-2: elitler lig üst ucunda → q yüksek; n_true<2 ve sinyalsiz noun atlanır."""
    rng = np.random.default_rng(0)
    n = 500
    names = [f"P{i}" for i in range(n)]
    sc = rng.uniform(0, 1, n)
    sc[:10] = 0.97 + rng.uniform(0, 0.03, 10)               # 10 elit en üstte
    lg = pd.DataFrame({"PLAYER_NAME": names, "score_Engine": sc, "score_Spacer": rng.uniform(0, 1, n), "score_Hub": sc})
    gt = {f"P{i}": {"Engine"} for i in range(10)}
    gt["P100"] = {"Spacer"}                                  # tek pozitif → atlanır
    for i in range(200, 240):                                # ground-truth'taki negatifler (başka noun etiketli, ortalama skor)
        gt[f"P{i}"] = {"Hub2"}
        lg.loc[i, "score_Engine"] = 0.9
    out = vr.learn_thresholds(lg, gt, ["Engine", "Spacer", "Hub"])
    assert "Spacer" not in out and "Hub" not in out          # n_true<2
    assert out["Engine"]["percentile"] >= 0.9 and out["Engine"]["F1"] > 0.8
