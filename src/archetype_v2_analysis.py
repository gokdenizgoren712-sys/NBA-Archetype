# -*- coding: utf-8 -*-
"""Arketip v2 doğrulamasının ek analizleri (YALNIZ RAPOR; canlı tanım/eşik/formül DEĞİŞMEZ). Saf fonksiyonlar: girdi sezon sözlükleri, çıktı küçük JSON.
Çağıran: src/archetype_v2_validate.py (sunucu, ham tablolar orada). Her sezon sözlüğü: {season, ids, W[n×5], comp(DataFrame n×13 sıfat skoru),
pooled(bool n), arch{id→primary_arch}}.
1) adjective_study: SEÇİM kuralı karşılaştırması (aday kümesi ve eşikler sabit; yalnız hangi 2 aday, hangi sırayla).
2) kappa_study: şansa göre düzeltilmiş ardışık sezon tutarlılığı (v2 5 sınıf, primary_arch 12 sınıf, primary_arch→5 indirgenmiş).
3) bootstrap_dominant: sezon içi bootstrap baskın-grup tutarlılığı (ölçüt ≥ 0.69).
4) margin_curve: net baskınlıkta etiketle → kapsam/uyum eğrisi.
5) defense_trajectory: savunma puanı (sinyal A) sezon sezon + katkı katkı açıklama (+ pozisyon maskesinin üst sınırı)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from src import archetype_v2 as av

RULES = ("z", "pct", "rarity", "hyst", "combo")
RULE_NOTE = {"z": "bugünkü kural: grup-içi z büyükten küçüğe", "pct": "oyuncunun kendi yüzdeliği büyükten küçüğe",
             "rarity": "z × (1 − sıfatın havuzdaki aday payı): yaygın sıfat geriye", "hyst": "z + 0.5 (geçen sezon aynı sıfat etiketliyse): histerezis",
             "combo": "kendi yüzdeliği + 0.05 histerezis (zincirleme kendi etiketimiz) + All-Around yalnız başka aday yoksa"}


def _groups(noun_names: dict[int, str]) -> dict[int, str]:
    return noun_names


def _label_rule(S: dict, rule: str, noun_of: dict, freq: dict | None, prior: dict | None):
    """Havuzdaki oyuncular için etiketler. Döner (satır indeksleri, etiket listesi)."""
    rows = np.where(S["pooled"] & ~np.isnan(S["W"]).any(1))[0]
    W = S["W"][rows]
    comp = S["comp"].iloc[rows].reset_index(drop=True)
    pr = None
    if rule in ("hyst", "combo"):
        pr = [(prior or {}).get(int(S["ids"][r]), set()) for r in rows]
    return rows, av.make_labels(W, comp, noun_of, rank=rule, freq=freq, prior=pr)


def _cand_freq(S: dict, noun_of: dict) -> dict:
    rows, labs = None, None
    rows = np.where(S["pooled"] & ~np.isnan(S["W"]).any(1))[0]
    L = av.make_labels(S["W"][rows], S["comp"].iloc[rows].reset_index(drop=True), noun_of, max_adj=20)
    n = max(len(L), 1)
    cnt: dict = {}
    for l in L:
        for a in l["adjectives"]:
            cnt[a] = cnt.get(a, 0) + 1
    return {a: c / n for a, c in cnt.items()}


def adjective_study(seasons: list[dict], noun_of: dict) -> dict:
    out = {"rules": {}, "rule_note": RULE_NOTE, "all_around": {}}
    seasons = sorted(seasons, key=lambda S: S["season"])
    for rule in RULES:
        per, prior_prev, prev_lab = [], None, None
        stab_first, stab_both, jac, pairs_n = [], [], [], 0
        for S in seasons:
            freq = _cand_freq(S, noun_of) if rule == "rarity" else None
            rows, labs = _label_rule(S, rule, noun_of, freq, prior_prev)
            ids = S["ids"][rows].astype(int)
            cur = {int(i): tuple(l["adjectives"]) for i, l in zip(ids, labs)}
            n = max(len(labs), 1)
            prev_sets = {i: set(v) for i, v in cur.items()}
            cnt: dict = {}
            for l in labs:
                for a in l["adjectives"]:
                    cnt[a] = cnt.get(a, 0) + 1
            per.append({"empty": sum(1 for l in labs if not l["adjectives"]) / n, "mean_adj": sum(len(l["adjectives"]) for l in labs) / n,
                        "prev": {a: c / n for a, c in cnt.items()}})
            if prev_lab is not None:                     # ardışık sezon (ikisinde de havuzda)
                for i, t in cur.items():
                    if i in prev_lab and t and prev_lab[i]:
                        pairs_n += 1
                        stab_first.append(t[0] == prev_lab[i][0])
                        jac.append(len(set(t) & set(prev_lab[i])) / len(set(t) | set(prev_lab[i])))
                        if len(t) == 2 and len(prev_lab[i]) == 2:
                            stab_both.append(set(t) == set(prev_lab[i]))
            prev_lab, prior_prev = cur, prev_sets
        allp: dict = {}
        for p in per:
            for a, v in p["prev"].items():
                allp.setdefault(a, []).append(v)
        mean_prev = {a: float(np.mean(v)) for a, v in allp.items()}
        top = sorted(mean_prev.items(), key=lambda x: -x[1])
        out["rules"][rule] = {"empty_share": round(float(np.mean([p["empty"] for p in per])), 3), "mean_adjectives": round(float(np.mean([p["mean_adj"] for p in per])), 2),
                              "first_adjective_same": round(float(np.mean(stab_first)), 3) if stab_first else None,
                              "both_adjectives_same": round(float(np.mean(stab_both)), 3) if stab_both else None,
                              "mean_jaccard": round(float(np.mean(jac)), 3) if jac else None, "pairs": pairs_n,
                              "adjectives_used": len(mean_prev), "top_prevalence": {a: round(v, 3) for a, v in top[:4]},
                              "max_prevalence": round(top[0][1], 3) if top else None}
    # All-Around: seçilince ne kaybediliyor (bugünkü kural üstünde)
    aa = {"n": 0, "n_labeled": 0, "not_best_by_own_pct": 0, "only_candidate": 0, "gap": [], "lost": {}}
    for S in seasons:
        rows = np.where(S["pooled"] & ~np.isnan(S["W"]).any(1))[0]
        L = av.make_labels(S["W"][rows], S["comp"].iloc[rows].reset_index(drop=True), noun_of, max_adj=20)
        chosen = av.make_labels(S["W"][rows], S["comp"].iloc[rows].reset_index(drop=True), noun_of)
        for l, c in zip(L, chosen):
            if c["adjectives"]:
                aa["n_labeled"] += 1
            if "All-Around" not in c["adjectives"]:
                continue
            aa["n"] += 1
            pct = {d["adj"]: d["pct"] for d in l["detail"]}
            others = {a: v for a, v in pct.items() if a != "All-Around"}
            if not others:
                aa["only_candidate"] += 1
                continue
            best = max(others, key=others.get)
            gap = others[best] - pct.get("All-Around", 0.0)
            if gap > 0:
                aa["not_best_by_own_pct"] += 1
                aa["gap"].append(gap)
                aa["lost"][best] = aa["lost"].get(best, 0) + 1
    n = max(aa["n"], 1)
    out["all_around"] = {"labeled_players": aa["n"], "share_of_labeled": round(aa["n"] / max(aa["n_labeled"], 1), 3), "only_candidate_share": round(aa["only_candidate"] / n, 3),
                         "another_candidate_has_higher_own_pct_share": round(aa["not_best_by_own_pct"] / n, 3),
                         "mean_pct_gap_when_displaced": round(float(np.mean(aa["gap"])), 3) if aa["gap"] else None,
                         "displaced_best_alternatives": dict(sorted(aa["lost"].items(), key=lambda x: -x[1])[:5])}
    return out


def _kappa(a: np.ndarray, b: np.ndarray) -> dict:
    a = np.asarray(a); b = np.asarray(b)
    if len(a) < 20:
        return {"n": int(len(a))}
    po = float((a == b).mean())
    cats = np.union1d(a, b)
    pe = float(sum((a == c).mean() * (b == c).mean() for c in cats))
    return {"n": int(len(a)), "agree": round(po, 3), "chance": round(pe, 3), "kappa": round((po - pe) / (1 - pe + 1e-12), 3)}


def kappa_study(seasons: list[dict], group_names: dict) -> dict:
    seasons = sorted(seasons, key=lambda S: S["season"])
    # primary_arch → v2 grubu: havuzlanmış ortalama karışımın en büyüğü (12 → 5 indirgeme)
    acc: dict = {}
    for S in seasons:
        for n, i in enumerate(S["ids"]):
            a = S["arch"].get(int(i))
            if a and S["pooled"][n] and not np.isnan(S["W"][n]).any():
                acc.setdefault(a, []).append(S["W"][n])
    to5 = {a: int(np.mean(v, axis=0).argmax()) for a, v in acc.items() if len(v) >= 10}
    res = {"noun_to_group": {a: group_names[g + 1] for a, g in sorted(to5.items())}, "pairs": []}
    agg = {"v2_5": [[], []], "primary_12": [[], []], "primary_as_5": [[], []]}
    for A, B in zip(seasons, seasons[1:]):
        ia = {int(i): n for n, i in enumerate(A["ids"]) if A["pooled"][n] and not np.isnan(A["W"][n]).any()}
        ib = {int(i): n for n, i in enumerate(B["ids"]) if B["pooled"][n] and not np.isnan(B["W"][n]).any()}
        common = sorted(set(ia) & set(ib))
        v2a = np.array([A["W"][ia[c]].argmax() for c in common]); v2b = np.array([B["W"][ib[c]].argmax() for c in common])
        both = [c for c in common if A["arch"].get(c) and B["arch"].get(c)]
        pa = np.array([A["arch"][c] for c in both]); pb = np.array([B["arch"][c] for c in both])
        r5a = np.array([to5.get(x, -1) for x in pa]); r5b = np.array([to5.get(x, -1) for x in pb])
        ok = (r5a >= 0) & (r5b >= 0)
        res["pairs"].append({"pair": f"{A['season']}→{B['season']}", "v2_5": _kappa(v2a, v2b), "primary_12": _kappa(pa, pb), "primary_as_5": _kappa(r5a[ok], r5b[ok])})
        for k, (x, y) in (("v2_5", (v2a, v2b)), ("primary_12", (pa, pb)), ("primary_as_5", (r5a[ok], r5b[ok]))):
            agg[k][0].extend(x.tolist()); agg[k][1].extend(y.tolist())
    res["pooled"] = {k: _kappa(np.array(v[0]), np.array(v[1])) for k, v in agg.items()}
    res["note"] = "kappa = şansa göre düzeltilmiş uyum ((po−pe)/(1−pe)); primary_as_5 = 12 noun, havuzlanmış ortalama karışıma göre 5 gruba indirgenmiş. Sonuç aleyhe çıkarsa da olduğu gibi yazılır."
    return res


def bootstrap_dominant(X: np.ndarray, n_boot: int = 6, seed: int = 0) -> dict:
    """Sezon havuzunda satır bootstrap'i: her yeniden öğrenilen NMF K=5, tabana eşlenir; baskın grup aynı kalan oyuncu payı."""
    base = av.NMFMix(5, seed=seed).fit(X)
    Wb = base.weights(X); Pb = base.profiles(X, Wb); db = Wb.argmax(1)
    rng = np.random.default_rng(seed + 7)
    cons = []
    for b in range(n_boot):
        idx = rng.integers(0, X.shape[0], X.shape[0])
        m = av.NMFMix(5, seed=seed + 1 + b).fit(X[idx])
        W = m.weights(X)
        perm, _ = av.match_archetypes(Pb, m.profiles(X, W))
        cons.append(float((W[:, perm].argmax(1) == db).mean()))
    return {"consistency": round(float(np.mean(cons)), 3), "sd": round(float(np.std(cons)), 3), "n_boot": n_boot, "players": int(X.shape[0]), "ok": bool(np.mean(cons) >= 0.69)}


MARGINS = (0.0, 0.05, 0.10, 0.15, 0.20, 0.30)


def margin_curve(W_pred: np.ndarray, W_true: np.ndarray) -> dict:
    """W_pred: az özellikli tahmin; baskın grup uyumu, tahminin (1.−2.) pay farkı ≥ t olanlarda."""
    s = np.sort(W_pred, axis=1)
    margin = s[:, -1] - s[:, -2]
    same = W_pred.argmax(1) == W_true.argmax(1)
    out = {}
    for t in MARGINS:
        m = margin >= t
        out[f"{t:.2f}"] = [round(float(m.mean()), 3), round(float(same[m].mean()), 3) if m.any() else None]      # [kapsam, uyum]
    return out


DEF_PLAYERS = ["Shai Gilgeous-Alexander", "Nikola Jokic", "Rudy Gobert", "Alex Caruso", "Draymond Green"]


def defense_trajectory(frames: dict[str, pd.DataFrame], names: list[str] | None = None, coefs: dict | None = None, top: int = 4) -> dict:
    """frames: {sezon: player_scores}. Sinyal A (canlı tanım) sezon sezon sıra + katkı katkı açıklama; en yeni iki sezon arasındaki fark ayrıca."""
    from src import defense_score as ds
    coefs = coefs if coefs is not None else ds.load_coefs()
    if not coefs or not frames:
        return {"status": "no_model_or_data"}
    feats = coefs["features"]; mu = pd.Series(coefs["mu"])[feats]; sd = pd.Series(coefs["sd"])[feats]; cf = pd.Series(coefs["coef"])[feats]
    from signatures import NOUN_POSITION_MASK as MASK
    out = {"players": {}, "coverage": {}}
    contrib_by: dict = {}
    for s in sorted(frames):
        d = frames[s].reset_index(drop=True)
        r = ds.compute(d, explain=True)
        sig = r["sig"].astype(float)
        rank = sig.rank(ascending=False, method="min")
        X = (d[feats].apply(pd.to_numeric, errors="coerce").fillna(0.0) - mu) / sd
        C = X * cf
        gp = pd.to_numeric(d["GP"], errors="coerce") if "GP" in d.columns else pd.Series(np.nan, index=d.index)
        out["coverage"][s] = {"scored": int(sig.notna().sum()), "max_gp": int(gp.max()) if gp.notna().any() else None}
        for nm in (names or DEF_PLAYERS):
            hit = d.index[d["PLAYER_NAME"].astype(str).str.contains(nm.split()[-1], case=False, na=False) & d["PLAYER_NAME"].astype(str).str.contains(nm.split()[0], case=False, na=False)]
            if len(hit) == 0 or pd.isna(sig[hit[0]]):
                continue
            i = hit[0]
            c = C.loc[i].sort_values()
            e = out["players"].setdefault(nm, {}).setdefault(s, {})
            e.update({"rank": int(rank[i]), "of": int(sig.notna().sum()), "score": None if pd.isna(r["defense_score"][i]) else float(r["defense_score"][i]), "gp": None if pd.isna(gp[i]) else int(gp[i]),
                      "pos": str(d["POSITION"][i]) if "POSITION" in d.columns else None, "arch": str(d["primary_arch"][i]) if "primary_arch" in d.columns else None,
                      "down": {k.replace("score_", ""): round(float(v), 2) for k, v in c.head(top).items()}, "up": {k.replace("score_", ""): round(float(v), 2) for k, v in c.tail(top)[::-1].items()}})
            contrib_by.setdefault(nm, {})[s] = (C.loc[i], X.loc[i], d.loc[i, feats].apply(pd.to_numeric, errors="coerce"))
    seasons = sorted(frames)
    if len(seasons) >= 2:
        a, b = seasons[-2], seasons[-1]
        out["delta_latest"] = {"from": a, "to": b, "players": {}}
        for nm, bys in contrib_by.items():
            if a in bys and b in bys:
                dlt = (bys[b][0] - bys[a][0]).sort_values()
                out["delta_latest"]["players"][nm] = {"total": round(float(dlt.sum()), 2), "down": {k.replace("score_", ""): round(float(v), 2) for k, v in dlt.head(top).items()},
                                                      "up": {k.replace("score_", ""): round(float(v), 2) for k, v in dlt.tail(top)[::-1].items()},
                                                      "score_change": {k.replace("score_", ""): [round(float(bys[a][2][k]), 2), round(float(bys[b][2][k]), 2)] for k in dlt.abs().sort_values(ascending=False).head(top).index}}
    # pozisyon maskesi: PG↔SG ayrımını yapan kaynaklar ve en kötü durum etkisi (üst sınır)
    def sep(m):
        return m is not None and (("PG" in m) != ("SG" in m))
    sep_feats = [f"score_{n}" for n, m in MASK.items() if sep(m) and f"score_{n}" in feats]
    ub = {}
    for nm, bys in contrib_by.items():
        s = max(bys)
        ub[nm] = {"season": s, "max_sig_change_if_unmasked": round(float(sum(max(0.0, cf[f] * (1.0 - bys[s][2][f]) / sd[f]) for f in sep_feats)), 2), "sig_sd_units": "z"}
    out["position_mask"] = {"pg_sg_separating_features": [f.replace("score_", "") for f in sep_feats],
                            "note": "Savunma puanı lig-geneli sıralamadır; POSITION yalnız NOUN_POSITION_MASK üzerinden skorlara girer. PG↔SG ayrımı yalnız bu özellikleri etkiler; en kötü durum (skor 1.0'a çıksa) sinyal üst sınırı aşağıda.",
                            "upper_bound_by_player": ub}
    return out


def chain_labels(seasons: list[dict], noun_of: dict, rule: str = "combo", hybrid_margin: float | None = 0.05) -> dict:
    """Sezonları sırayla etiketle; histerezis ÖNCEKİ SEZONUN KENDİ ÜRETTİĞİMİZ etiketinden (zincir). {sezon: {oyuncu_id: {label, share, hybrid}}}."""
    out, prior = {}, {}
    for S in sorted(seasons, key=lambda x: x["season"]):
        rows = np.where(S["pooled"] & ~np.isnan(S["W"]).any(1))[0]
        pr = [prior.get(int(S["ids"][r]), set()) for r in rows]
        labs = av.make_labels(S["W"][rows], S["comp"].iloc[rows].reset_index(drop=True), noun_of, rank=rule, prior=pr, hybrid_margin=hybrid_margin)
        cur, nxt = {}, {}
        for r, l in zip(rows, labs):
            i = int(S["ids"][r])
            cur[i] = {"label": l["label"], "share": round(float(S["W"][r].max()), 2), "hybrid": l["second"] is not None}
            nxt[i] = set(l["adjectives"])
        out[S["season"]] = cur
        prior = nxt
    return out
