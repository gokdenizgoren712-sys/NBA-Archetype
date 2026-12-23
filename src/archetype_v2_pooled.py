# -*- coding: utf-8 -*-
"""Arketip v2 ORTAK UZAY çalışması (YALNIZ RAPOR; canlı tanım/eşik/formül DEĞİŞMEZ).
Gruplar yalnız 2025-26'dan değil, 42 özelliği TAM olan sezonların havuzundan öğrenilir (yüzdelik sezon içinde, sezonlar eşit ağırlık).
Aynı oyuncunun çok sezonu olduğu için bootstrap/ayrılmış küme OYUNCU bazında (küme-bootstrap). K tablosu yazılır; K sonucu beğenmek için SEÇİLMEZ:
yayımlanan K=5 kalır (önceden verilmiş karar), K=4..7 yalnız karşılaştırma.
Ölçüler (her K): bootstrap baskın-grup tutarlılığı (≥ .69), profil kararlılığı (eşleşen kosinüs), oyuncu bazlı ayrılmış kümede yeniden kurma hatası
(taban: eğitim ortalaması), bir sezonu dışarıda bırakıp öğrenince o sezonda aynı baskın grup oranı.
Süre/bellek: n_init=2 (taban 4), zaman bütçesi aşılırsa kalan K/bootstrap atlanır ve `truncated` yazılır."""
from __future__ import annotations

import time

import numpy as np
import pandas as pd
from sklearn.linear_model import RidgeCV

from src import archetype_v2 as av

KS = (4, 5, 6, 7)
N_BOOT = 20
FOLDS = 5
CRITERION = 0.69
AMBIG = 0.05


def stack(seasons: dict[str, dict], cols: list[str]) -> dict:
    """seasons: {sezon: {P: DataFrame(cols), pool: bool, ids: array}} → havuzlanmış X, oyuncu kimliği, sezon etiketi."""
    X, ids, seas = [], [], []
    for s in sorted(seasons):
        v = seasons[s]
        m = np.asarray(v["pool"], bool)
        X.append(v["P"][cols].to_numpy(float)[m]); ids.append(np.asarray(v["ids"])[m].astype(int)); seas.append(np.full(int(m.sum()), s))
    return {"X": np.vstack(X), "ids": np.concatenate(ids), "season": np.concatenate(seas), "seasons": sorted(seasons)}


def _equalize(idx: np.ndarray, seas: np.ndarray, n_min: int, rng) -> np.ndarray:
    out = []
    for s in np.unique(seas[idx]):
        r = idx[seas[idx] == s]
        out.append(rng.choice(r, size=min(n_min, len(r)), replace=False))
    return np.concatenate(out)


def fit_pooled(pool: dict, K: int, seed: int = 0, n_init: int = 4, idx: np.ndarray | None = None):
    rng = np.random.default_rng(seed)
    n_min = int(min((pool["season"] == s).sum() for s in pool["seasons"]))
    use = _equalize(np.arange(len(pool["X"])) if idx is None else idx, pool["season"], n_min, rng)
    return av.NMFMix(K, seed=seed, n_init=n_init).fit(pool["X"][use])


def k_table(pool: dict, ks=KS, n_boot: int = N_BOOT, folds: int = FOLDS, budget: float = 360.0, seed: int = 0) -> dict:
    X, ids, seas = pool["X"], pool["ids"], pool["season"]
    uniq = np.unique(ids)
    rows_of = {u: np.where(ids == u)[0] for u in uniq}
    n_min = int(min((seas == s).sum() for s in pool["seasons"]))
    t0 = time.time()
    out = {"criterion": CRITERION, "seasons": pool["seasons"], "rows": int(len(X)), "players": int(len(uniq)), "n_min_per_season": n_min, "n_boot": n_boot, "by_K": {}, "truncated": False}
    rng = np.random.default_rng(seed + 11)
    for K in ks:
        if time.time() - t0 > budget:
            out["truncated"] = True
            break
        base = fit_pooled(pool, K, seed=seed)
        Wb = base.weights(X); Pb = base.profiles(X, Wb); db = Wb.argmax(1)
        cons, cos = [], []
        for b in range(n_boot):
            if time.time() - t0 > budget:
                out["truncated"] = True
                break
            pick = rng.choice(uniq, size=len(uniq), replace=True)
            idx = np.concatenate([rows_of[u] for u in pick])
            m = fit_pooled(pool, K, seed=seed + 1 + b, n_init=2, idx=idx)
            W = m.weights(X)
            perm, c = av.match_archetypes(Pb, m.profiles(X, W))
            cons.append(float((W[:, perm].argmax(1) == db).mean())); cos.append(c)
        # oyuncu bazlı ayrılmış kümede yeniden kurma hatası
        order = rng.permutation(uniq)
        rm, rb = [], []
        for f in range(folds):
            te_ids = set(order[f::folds].tolist())
            te = np.array([i for i, u in enumerate(ids) if u in te_ids])
            tr = np.setdiff1d(np.arange(len(X)), te)
            m = fit_pooled(pool, K, seed=seed + 100 + f, n_init=2, idx=tr)
            rec = m.recon(m.weights(X[te]))
            rm.append(float(np.sqrt(((rec - X[te]) ** 2).mean()))); rb.append(float(np.sqrt(((X[te] - X[tr].mean(0)) ** 2).mean())))
        # bir sezon dışarıda
        loo = {}
        for s in pool["seasons"]:
            if time.time() - t0 > budget:
                out["truncated"] = True
                break
            rest = np.where(seas != s)[0]
            m = fit_pooled(pool, K, seed=seed + 200, n_init=2, idx=rest)
            Wr = m.weights(X[rest]); perm, _ = av.match_archetypes(Pb, m.profiles(X[rest], Wr))
            sm = seas == s
            loo[s] = round(float((m.weights(X[sm])[:, perm].argmax(1) == db[sm]).mean()), 3)
        out["by_K"][str(K)] = {"bootstrap_dominant": {"mean": round(float(np.mean(cons)), 3) if cons else None, "min": round(float(np.min(cons)), 3) if cons else None, "sd": round(float(np.std(cons)), 3) if cons else None,
                                                     "n": len(cons), "ok": bool(cons and np.mean(cons) >= CRITERION)},
                               "profile_cosine": round(float(np.mean(cos)), 3) if cos else None,
                               "heldout_rmse": round(float(np.mean(rm)), 4), "baseline_rmse": round(float(np.mean(rb)), 4), "heldout_gain": round(1 - float(np.mean(rm)) / float(np.mean(rb)), 3),
                               "leave_season_out": {"mean": round(float(np.mean(list(loo.values()))), 3) if loo else None, "min": round(float(np.min(list(loo.values()))), 3) if loo else None, "by_season": loo,
                                                    "ok": bool(loo and np.mean(list(loo.values())) >= CRITERION)}}
    out["seconds"] = round(time.time() - t0, 1)
    return out


def align_to(sp_model, pooled_model, X: np.ndarray, names: dict[int, str]) -> tuple[np.ndarray, float, dict]:
    """Ortak uzay gruplarını bugünkü uzayın gruplarına eşle (profil kosinüsü): pooled sütun perm[k] ↔ bugünkü grup k."""
    ref = sp_model.profiles(X, sp_model.weights(X))
    perm, c = av.match_archetypes(ref, pooled_model.profiles(X, pooled_model.weights(X)))
    return perm, c, {names[k + 1]: int(perm[k]) for k in range(len(perm))}


def weights_masked(model, P: pd.DataFrame, cols: list[str], avail: list[str], rows: np.ndarray) -> np.ndarray:
    X = P[cols].to_numpy(float)[rows]
    M = np.zeros_like(X); M[:, [cols.index(c) for c in avail]] = 1.0
    return model.weights(X, M)


def era_agreement(model, perm: np.ndarray, seasons: dict[str, dict], cols: list[str], era_cols: dict[str, list[str]], loso: bool = True) -> dict:
    """Her sezon: tam yerleştirme (hizalı) ile az özellikli tahmin (maskeli ve ridge) baskın-grup uyumu; ridge LOSO (sezon dışarıda). Pooled uzayda ölçülür."""
    Wfull, pooled = {}, {}
    for s, v in seasons.items():
        m = np.asarray(v["pool"], bool)
        W = np.full((len(v["P"]), model.K if hasattr(model, "K") else len(perm)), np.nan)
        W[m] = model.weights(v["P"][cols].to_numpy(float)[m])[:, perm]
        Wfull[s], pooled[s] = W, m
    res = {}
    for e, ec in era_cols.items():
        per = {}
        for s, v in seasons.items():
            m = pooled[s]
            if not all(c in v["avail"] for c in ec) or m.sum() < 50:
                continue
            tr = [t for t in seasons if t != s] if loso else list(seasons)
            Xt = np.vstack([seasons[t]["P"][ec].to_numpy(float)[pooled[t]] for t in tr]); Yt = np.vstack([Wfull[t][pooled[t]] for t in tr])
            r = RidgeCV(alphas=np.logspace(-2, 2, 9)).fit(Xt, Yt)
            Wr = np.clip(r.predict(v["P"][ec].to_numpy(float)[m]), 0, None); Wr /= Wr.sum(1, keepdims=True) + 1e-12
            Wm = weights_masked(model, v["P"], cols, ec, np.where(m)[0])[:, perm]
            tru = Wfull[s][m]
            per[s] = {"ridge": round(float((Wr.argmax(1) == tru.argmax(1)).mean()), 3), "masked": round(float((Wm.argmax(1) == tru.argmax(1)).mean()), 3), "_Wr": Wr, "_tru": tru}
        res[e] = per
    return res, Wfull, pooled


def ambiguity(Wpred: np.ndarray, Wtrue: np.ndarray, thr: float = AMBIG) -> dict:
    """Pay farkı < thr (belirsiz) ise iki adlı melez yazılır: kapsam ve gerçek baskın grubun yazılan iki addan biri olma oranı."""
    s = np.sort(Wpred, axis=1); margin = s[:, -1] - s[:, -2]
    top2 = np.argsort(-Wpred, axis=1)[:, :2]; tru = Wtrue.argmax(1)
    amb = margin < thr
    in2 = (top2 == tru[:, None]).any(1)
    single = Wpred.argmax(1) == tru
    return {"n": int(len(tru)), "ambiguous_share": round(float(amb.mean()), 3), "truth_in_two_names_among_ambiguous": round(float(in2[amb].mean()), 3) if amb.any() else None,
            "single_agree_among_ambiguous": round(float(single[amb].mean()), 3) if amb.any() else None, "single_agree_among_clear": round(float(single[~amb].mean()), 3) if (~amb).any() else None,
            "overall_single_agree": round(float(single.mean()), 3), "overall_label_contains_truth": round(float(np.where(amb, in2, single).mean()), 3)}
