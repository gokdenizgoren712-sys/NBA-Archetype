# -*- coding: utf-8 -*-
"""Arketip v2 (E1) rapor üretici. Canlıda hiçbir şeyi değiştirmez; docs/reports/e1-arketip-v2-<sezon>.{md,json} yazar.

Kullanım:  python -m src.archetype_v2_report [--season 2025-26] [--fast] [--seasons 2013-14:2025-26]
Çok sezon (volume): --seasons verilirse arketipler HAVUZLANMIŞ sezonlardan BİR KEZ öğrenilir, sezonlar arası tutarlılık ölçülür.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
for _p in (ROOT / "src", ROOT / "config", ROOT):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from src import archetype_v2 as av                       # noqa: E402

NOUNS = ["Engine", "Ecosystem", "Hub", "Connector", "Creator", "Anchor", "Spacer", "Finisher", "Force", "Initiator", "Stopper", "Rim Runner"]
RECOGNIZED = [  # (isim, grup) — yıldız + rol, pozisyon dengeli; havuzda olmayanlar atlanır, her pozisyondan ≤12
    "Stephen Curry", "Luka Doncic", "Shai Gilgeous-Alexander", "Jalen Brunson", "Tyrese Maxey", "Donovan Mitchell", "Trae Young",
    "Chris Paul", "Jrue Holiday", "Derrick White", "Alex Caruso", "Dyson Daniels", "Fred VanVleet", "Cade Cunningham", "Darius Garland",
    "LeBron James", "Kevin Durant", "Jayson Tatum", "Jaylen Brown", "Kawhi Leonard", "Mikal Bridges", "OG Anunoby", "Jalen Williams",
    "Franz Wagner", "Brandon Ingram", "DeMar DeRozan", "Herb Jones", "Jaden McDaniels", "Klay Thompson", "Scottie Barnes", "Cooper Flagg",
    "Michael Porter Jr.", "Aaron Gordon", "Draymond Green", "Pascal Siakam", "Paolo Banchero", "Giannis Antetokounmpo",
    "Nikola Jokić", "Joel Embiid", "Anthony Davis", "Bam Adebayo", "Domantas Sabonis", "Rudy Gobert", "Evan Mobley", "Jarrett Allen",
    "Alperen Sengun", "Karl-Anthony Towns", "Chet Holmgren", "Walker Kessler", "Victor Wembanyama", "Clint Capela", "Ivica Zubac",
    "Nic Claxton", "Mitchell Robinson", "Daniel Gafford", "Isaiah Hartenstein", "Jalen Duren", "Brook Lopez", "Al Horford", "Steven Adams",
    "Jusuf Nurkić", "Myles Turner", "Devin Booker", "James Harden", "Anthony Edwards", "Kyrie Irving", "LaMelo Ball", "Zion Williamson", "Jimmy Butler", "Bradley Beal", "Desmond Bane", "Jalen Green", "Lonzo Ball", "Gary Trent Jr.", "Duncan Robinson", "Dillon Brooks", "Kentavious Caldwell-Pope", "Nikola Vučević", "Jakob Poeltl", "Onyeka Okongwu", "Naz Reid", "Santi Aldama", "Deandre Ayton", "Jonas Valanciunas", "Mark Williams", "Kel'el Ware", "Donovan Clingan",
]


def _norm(s):
    import unicodedata
    return unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower().replace(".", "").replace("'", "").strip()


def load_season(season: str) -> pd.DataFrame:
    import validation_report as vr                       # noqa: F401 (SEASON_INPUT_DIR kurulumu için live_league ile aynı kaynak)
    import score_compat as sc
    for base in (Path(sc.SEASON_INPUT_DIR), ROOT / "data"):
        for n in (f"{season}__merged_bref.parquet", f"{season}__merged.parquet"):
            if (base / n).exists():
                return pd.read_parquet(base / n)
    raise FileNotFoundError(season)


def _coverage(d: pd.DataFrame, pool: np.ndarray) -> dict:
    raw = av.style_features(d)
    pooled = raw[pool]
    return {"features": {c: round(float(pooled[c].notna().mean()), 3) for c in raw.columns},
            "optional": {c: round(float(pd.to_numeric(d[c], errors="coerce")[pool].notna().mean()), 3) if c in d.columns else 0.0
                         for c in ("AVGGRAVITYSCORE", "AVGOFFBALLPERIMETERGRAVITYSCORE", "PNR_BH_POSS_PCT", "CUT_POSS_PCT")}}


def lineup_validation(lineups: pd.DataFrame, ids: np.ndarray, W: np.ndarray, primary: np.ndarray, old: np.ndarray,
                      min_minutes: float = 40.0, n_rep: int = 10, seed: int = 0) -> dict:
    """Beşli NET_RATING'i bileşimle açıklama: örneklem-dışı (takım-gruplu CV) ağırlıklı R². Karışım (K) vs bugünkü primary_arch sayıları
    (12) vs bugünkü score_* toplamı (12) vs karışımın sert (argmax) sayıları (K). Ridge, dakika ağırlıklı."""
    from sklearn.linear_model import Ridge
    pos = {int(i): k for k, i in enumerate(ids)}
    K = W.shape[1]
    prim_levels = sorted(set(primary))
    rows = []
    for r in lineups.itertuples():
        if r.MIN < min_minutes:
            continue
        pl = [int(x) for x in str(r.GROUP_ID).strip("-").split("-")]
        if len(pl) != 5 or any(p not in pos for p in pl):
            continue
        ix = [pos[p] for p in pl]
        soft = W[ix].sum(0)
        hard = np.bincount(np.argmax(W[ix], 1), minlength=K).astype(float)
        pri = np.array([sum(primary[j] == lv for j in ix) for lv in prim_levels], float)
        rows.append((r.TEAM_ID, float(r.NET_RATING), float(r.MIN), soft, hard, pri, old[ix].sum(0)))
    if len(rows) < 60:
        return {"n": len(rows), "note": "yetersiz beşli"}
    team = np.array([r[0] for r in rows]); y = np.array([r[1] for r in rows]); w = np.array([r[2] for r in rows])
    feats = {"karışım (soft, K)": np.vstack([r[3] for r in rows]), "karışım sert (argmax, K)": np.vstack([r[4] for r in rows]),
             "bugünkü primary_arch (12 sayım)": np.vstack([r[5] for r in rows]), "bugünkü score_* toplamı (12)": np.vstack([r[6] for r in rows])}
    teams = np.unique(team)
    res = {k: [] for k in feats}
    res["boş model (ort.)"] = []
    rng = np.random.default_rng(seed)
    for rep in range(n_rep):
        perm = rng.permutation(teams); fold_of = {t: i % 5 for i, t in enumerate(perm)}
        f = np.array([fold_of[t] for t in team])
        for name, Xf in feats.items():
            sse = sst = 0.0
            for fo in range(5):
                tr, te = f != fo, f == fo
                mu = Xf[tr].mean(0); sd = Xf[tr].std(0) + 1e-9
                m = Ridge(alpha=20.0).fit((Xf[tr] - mu) / sd, y[tr], sample_weight=w[tr])
                pr = m.predict((Xf[te] - mu) / sd)
                ybar = np.average(y[tr], weights=w[tr])
                sse += (w[te] * (y[te] - pr) ** 2).sum(); sst += (w[te] * (y[te] - ybar) ** 2).sum()
            res[name].append(1 - sse / sst)
        res["boş model (ort.)"].append(0.0)
    return {"n": len(rows), "oos_weighted_R2": {k: [round(float(np.mean(v)), 4), round(float(np.std(v)), 4)] for k, v in res.items() if k != "boş model (ort.)"}}


def transition_list() -> list[tuple[str, int]]:
    out = subprocess.run(["grep", "-rlE", r"primary_arch|score_(Engine|Ecosystem|Hub|Connector|Creator|Anchor|Spacer|Finisher|Force|Initiator|Stopper|Rim)",
                          "--include=*.py", "--include=*.js", "--include=*.jsx", "api", "src", "config", "frontend/src"],
                         cwd=ROOT, capture_output=True, text=True).stdout.split()
    res = []
    for f in sorted(out):
        if "/scratch/" in f or f.startswith("src/archetype_v2") or "node_modules" in f:
            continue
        n = len(re.findall(r"primary_arch|score_(?:Engine|Ecosystem|Hub|Connector|Creator|Anchor|Spacer|Finisher|Force|Initiator|Stopper|Rim)", (ROOT / f).read_text(errors="ignore")))
        res.append((f, n))
    return sorted(res, key=lambda x: -x[1])


def run(season: str, fast: bool = False, seed: int = 0, seasons: list[str] | None = None, cache: Path | None = None) -> dict:
    import validation_report as vr
    d = load_season(season).reset_index(drop=True)
    cov_pool = (av.total_minutes(d) >= av.MIN_POOL_MIN).to_numpy()
    rep: dict = {"season": season, "n_pool": int(cov_pool.sum()), "coverage": _coverage(d, cov_pool)}
    if "AVGGRAVITYSCORE" in d.columns:
        has = d["AVGGRAVITYSCORE"].notna().to_numpy()
        gp = pd.to_numeric(d["GP"], errors="coerce").to_numpy()
        rep["gravity_cause"] = {"pool_with": int((has & cov_pool).sum()), "pool_without": int((~has & cov_pool).sum()),
                                "min_GP_with_data": int(np.nanmin(gp[has])) if has.any() else None,
                                "max_GP_without_data_in_pool": int(np.nanmax(gp[~has & cov_pool])) if (~has & cov_pool).any() else None,
                                "pool_gp_ge_58_missing": int((~has & cov_pool & (gp >= 58)).sum()),
                                "pool_gp_lt_58_with_data": int((has & cov_pool & (gp < 58)).sum())}
    ks = range(2, 9) if fast else range(2, 11)
    nb, reps = (4, 2) if fast else (10, 3)
    rep["groups"] = {}
    fits = {}
    for group in ("full", "off", "def"):
        P, pm, plm = av.season_matrix(d, group)
        X = P[pm].to_numpy(float)
        cf = (cache / f"sweep_{season}_{group}_{'fast' if fast else 'full'}.json") if cache else None
        if cf is not None and cf.exists():
            sw = pd.DataFrame(json.loads(cf.read_text()))
        else:
            sw = av.sweep(X, ks=ks, n_boot=nb, reps=reps, seed=seed)
            if cf is not None:
                cache.mkdir(parents=True, exist_ok=True); cf.write_text(json.dumps(sw.to_dict("records")))
        picks = av.select_k(sw)
        kind = av.choose_model(sw, picks)
        rep["groups"][group] = {"sweep": sw.to_dict("records"), "picks": picks, "chosen_model": kind, "chosen_K": picks[kind]}
        fits[group] = (P, pm, plm, X, kind, picks[kind])
    # ana model: full grubu
    P, pm, plm, X, kind, K = fits["full"]
    model = av.MODELS[kind](K, seed=seed).fit(X)
    Wall = np.full((len(d), K), np.nan)
    Wall[plm] = model.weights(P.to_numpy(float)[plm])
    W = Wall[pm]
    names = d.loc[pm, "PLAYER_NAME"].tolist()
    desc = av.describe(W, P[pm], names)
    live = vr.live_league(season)
    live = live.drop_duplicates("PLAYER_ID").set_index("PLAYER_ID")
    pid = d["PLAYER_ID"].astype(int).to_numpy()
    sdf = live.reindex(pid[pm])
    nn = av.nearest_nouns(W, sdf[[f"score_{n}" for n in NOUNS]].reset_index(drop=True).rename(columns=lambda c: c), NOUNS)
    prim = sdf["primary_arch"].to_numpy()
    for e in desc:
        e["noun"] = nn[e["k"]]
        hard = np.argmax(W, 1) == e["k"] - 1
        e["n_dominant"] = int(hard.sum())
        e["primary_overlap"] = {k: int(v) for k, v in pd.Series(prim[hard]).value_counts().head(3).items()}
    noun_of = {e["k"]: (e["noun"]["assigned"] if e["noun"]["assigned"] != "yeni" else f"Yeni-{e['k']}") for e in desc}
    rep["model"] = {"kind": kind, "K": K, "archetypes": desc}
    # tamlama (+ bootstrap kararlılığı)
    raw_full = av.style_features(d)
    comp = av.live_modifier_scores(d, live.reset_index())                 # canlı score_<modifier> (tek kaynak)
    comp_prop = av.proposal_composites(raw_full, d, pm)                     # canlıda olmayan öneri sıfatları
    # varyantlar: main = grup-içi z + lig tabanı; active = + canlı percentile_threshold; prop = öneri sıfatları (ayrı bölüm)
    # main = z + sıfat başına canlı eşik (VARSAYILAN, sıfat ⊆ kart); "floor" = eski global 0.75 tabanı (karşılaştırma); prop = öneri sıfatları
    VAR = {"main": dict(comp=comp, kw={}), "active": dict(comp=comp, kw=dict(min_pct=av.ADJ_MIN_PCT, active_thr=None)),
           "prop": dict(comp=comp_prop, kw=dict(min_pct=av.ADJ_MIN_PCT, active_thr=None))}
    def mk(Wm, v):
        return av.make_labels(Wm, VAR[v]["comp"], noun_of, **VAR[v]["kw"])
    labs = {v: mk(Wall, v) for v in VAR}
    labels = labs["main"]
    B = 6 if fast else 20
    rng = np.random.default_rng(seed + 99)
    Pn = P.to_numpy(float)
    freq_adj = {v: [{} for _ in range(len(d))] for v in VAR}; freq_noun = np.zeros(len(d)); cnt = 0
    base_prof = model.profiles(X, model.weights(X))
    for b in range(B):
        idx = rng.integers(0, X.shape[0], X.shape[0])
        mb = av.MODELS[kind](K, seed=seed + 1 + b).fit(X[idx])
        Wb = np.full((len(d), K), np.nan); Wb[plm] = mb.weights(Pn[plm])
        perm, _ = av.match_archetypes(base_prof, mb.profiles(X, mb.weights(X)))
        Wb = Wb[:, perm]
        for v in VAR:
            lb = mk(Wb, v)
            for i, (l0, l1) in enumerate(zip(labs[v], lb)):
                if l0["label"] is None:
                    continue
                for a_ in l0["adjectives"]:
                    freq_adj[v][i][a_] = freq_adj[v][i].get(a_, 0) + int(a_ in l1["adjectives"])
                if v == "main":
                    freq_noun[i] += int(l1["noun"] == l0["noun"])
        cnt += 1
    kept = dropped = 0
    for v in VAR:
        for i, l in enumerate(labs[v]):
            if l["label"] is None:
                continue
            keep = [a_ for a_ in l["adjectives"] if freq_adj[v][i].get(a_, 0) / cnt >= av.ADJ_MIN_FREQ]
            l["adj_dropped"] = [a_ for a_ in l["adjectives"] if a_ not in keep]
            if v == "main":
                dropped += len(l["adjectives"]) - len(keep); kept += len(keep)
            l["adj_freq"] = {a_: round(freq_adj[v][i].get(a_, 0) / cnt, 2) for a_ in l["adjectives"]}
            l["noun_freq"] = round(float(freq_noun[i] / cnt), 2)
            l["adjectives"] = keep
            l["detail"] = [x for x in l["detail"] if x["adj"] in keep]
            base = l["noun"] if l["second"] is None else f"{l['noun']}/{l['second']}"
            l["label"] = " ".join(keep + [base])
    pl_mask = np.array([l["label"] is not None for l in labels])
    rep["round2"] = second_round(d, P, pm, plm, X, Wall, model, noun_of, comp, labels, kind, K, seed, base_prof, comp_prop=comp_prop, labs=labs, freq_adj=freq_adj, cnt=cnt)
    rep["adjective_stability"] = {"bootstraps": cnt, "adjective_slots_kept": kept, "dropped_unstable": dropped,
                                  "mean_noun_freq": round(float(freq_noun[pl_mask].mean() / cnt), 3),
                                  "share_with_adjective": round(float(np.mean([bool(l["adjectives"]) for l in labels if l["label"]])), 3),
                                  "share_hybrid": round(float(np.mean([l["second"] is not None for l in labels if l["label"]])), 3)}
    # 60 oyuncu karşılaştırma
    norm = {_norm(n): i for i, n in enumerate(d["PLAYER_NAME"])}
    from collections import defaultdict
    per_pos = defaultdict(int); table = []
    live_all = live.reset_index()
    qual = d["BPM"] if "BPM" in d.columns else pd.Series(np.nan, index=d.index)
    gt = {}
    try:
        gt = vr.load_ground_truth()
    except Exception:                                    # noqa: BLE001
        pass
    from signatures import COMPONENT_SIGNATURES as CS
    try:
        r2map = json.loads((ROOT / "docs" / "reports" / "e1-r2-tamlama.json").read_text(encoding="utf-8"))
    except Exception:                                    # noqa: BLE001
        r2map = {}
    for nm in RECOGNIZED:
        i = norm.get(_norm(nm))
        if i is None or labels[i]["label"] is None:
            continue
        pos = d.loc[i, "bref_pos"]
        if per_pos[pos] >= 14 or len(table) >= 60:
            continue
        per_pos[pos] += 1
        lr = live_all[live_all["PLAYER_ID"] == int(pid[i])]
        old_p = lr["primary_arch"].iloc[0] if len(lr) else None
        mods = [m for m in CS if CS[m]["type"] == "modifier" and len(lr) and f"score_{m}" in lr.columns and float(lr[f"score_{m}"].iloc[0]) >= CS[m]["percentile_threshold"]]
        mix = sorted([(noun_of[k + 1], Wall[i, k]) for k in range(K)], key=lambda x: -x[1])[:3]
        lab = labels[i]; la = labs["active"][i]; lp_ = labs["prop"][i]
        reason = "; ".join(f"{x['adj']}: bileşik %{int(x['pct']*100)} persantil, grup içi z={x['z']:+.1f}" for x in lab["detail"])
        if not reason:
            reason = "grup içinde belirgin sapma yok (yalın isim)"
        if lab.get("missing"):
            reason += (" — " if lab["detail"] else "; ") + "VERİ YOK: " + ", ".join(lab["missing"])
        boot = f"isim %{int(lab.get('noun_freq', 0)*100)}" + "".join(f", {a} %{int(f*100)}" for a, f in (lab.get("adj_freq") or {}).items())
        sus = []
        if lab.get("noun_freq", 1) < 0.6:
            sus.append(f"baskın arketip bootstrap'ta %{int(lab['noun_freq']*100)} tutarlı")
        if len(mix) > 1 and mix[0][1] - mix[1][1] < 0.10:
            sus.append("ilk iki arketip arası <10 puan")
        if lab.get("adj_dropped"):
            sus.append("kararsız sıfat düşürüldü: " + ", ".join(lab["adj_dropped"]))
        if int(av.total_minutes(d).iloc[i]) < 1000:
            sus.append("az dakika (<1000)")
        table.append({"player": d.loc[i, "PLAYER_NAME"], "team": d.loc[i, "TEAM_ABBREVIATION"], "suspect": "; ".join(sus) or None, "boot": boot, "pos": pos, "old_primary": old_p, "old_modifiers": mods[:4],
                      "mix": [(n, round(float(w), 2)) for n, w in mix], "proposed": lab["label"], "reason": reason,
                      "proposed_active": la["label"], "in_card": all(a_ in [m for m in av.LIVE_MODIFIERS if len(lr) and float(lr[f"score_{m}"].iloc[0]) >= av.LIVE_ACTIVE_THR[m]] for a_ in lab["adjectives"]),
                      "proposal_adj": lp_["adjectives"], "proposal_adj_freq": lp_.get("adj_freq"), "r2": r2map.get(d.loc[i, "PLAYER_NAME"]),
                      "quality_BPM": None if pd.isna(qual[i]) else round(float(qual[i]), 1),
                      "tags_xlsx": "/".join(sorted(gt.get(d.loc[i, "PLAYER_NAME"], []))) or None})
    rep["table60"] = table
    # lineup doğrulama
    lp = ROOT / "data" / f"{season}__lineups_5man.parquet"
    if lp.exists():
        lu = pd.read_parquet(lp)
        ids = pid[plm]; Wp = Wall[plm]
        sd2 = live.reindex(ids)
        rep["lineup_validation"] = lineup_validation(lu, ids, Wp, sd2["primary_arch"].fillna("?").to_numpy(),
                                                     sd2[[f"score_{n}" for n in NOUNS]].fillna(0).to_numpy())
    rep["cross_season"] = {"note": "Repoda yalnız 2025-26 ham girdisi var; sezonlar arası tutarlılık volume'da `--seasons` ile ölçülür (kod hazır: ArchetypeSpace.fit → place)."}
    if seasons and len(seasons) > 1:
        rep["cross_season"] = cross_season(seasons, kind, K, seed)
    rep["transition"] = transition_list()
    # kalite ayrı (arketip başına BPM ortalaması)
    if "BPM" in d.columns:
        rep["quality_by_archetype"] = {noun_of[k + 1]: round(float(np.nansum(W[:, k] * d.loc[pm, "BPM"].to_numpy(float)) / W[:, k].sum()), 2) for k in range(K)}
    return rep


from signatures import COMPONENT_SIGNATURES as _CSIG                      # noqa: E402
_CS_MODE = {k: v.get('mode') for k, v in _CSIG.items()}


def second_round(d, P, pm, plm, X, Wall, model, noun_of, comp, labels, kind, K, seed, base_prof, comp_prop=None, labs=None, freq_adj=None, cnt=1) -> dict:
    """İkinci/üçüncü tur ölçümleri: canlı sıfat kararlılığı, taban duyarlılığı, 'min' modlu özellikler, 3-and-D, öneri sıfatları, boy-kilo."""
    out: dict = {}
    names = d["PLAYER_NAME"].tolist()
    ix = {_norm(n): i for i, n in enumerate(names)}
    # (a) sıfat başına kararlılık (filtre ÖNCESİ adaylar) — canlı (main), canlı+aktif, öneri
    out["adjective_stability"] = {}
    for v in ("main", "active", "prop"):
        per = {}
        for l in labs[v]:
            for a, f in (l.get("adj_freq") or {}).items():
                e = per.setdefault(a, {"candidates": 0, "kept": 0, "freq_sum": 0.0})
                e["candidates"] += 1; e["freq_sum"] += f; e["kept"] += int(f >= av.ADJ_MIN_FREQ)
        out["adjective_stability"][v] = {a: {"candidates": e["candidates"], "kept": e["kept"], "mean_freq": round(e["freq_sum"] / e["candidates"], 2)}
                                         for a, e in sorted(per.items(), key=lambda x: -x[1]["candidates"])}
    # (b) taban duyarlılığı (bootstrap'sız)
    probe = ["Anthony Davis", "Stephen Curry", "LeBron James", "Kevin Durant", "Draymond Green"]
    sens = {}
    for fl in (0.0, 0.70, 0.75, 0.80):
        for tag, thr in (("tabansız" if fl == 0 else f"taban {fl}", None), (("aktif" if fl == 0 else f"taban {fl} + aktif"), av.LIVE_ACTIVE_THR)):
            lb = av.make_labels(Wall, comp, noun_of, min_pct=fl, active_thr=thr)
            have = [bool(l["adjectives"]) for l in lb if l["label"]]
            cnts = {}
            for l in lb:
                for a in l["adjectives"] or []:
                    cnts[a] = cnts.get(a, 0) + 1
            sens[tag] = {"share_with_adjective": round(float(np.mean(have)), 3),
                         "mean_adjectives": round(float(np.mean([len(l["adjectives"]) for l in lb if l["label"]])), 2),
                         "by_adjective": dict(sorted(cnts.items(), key=lambda x: -x[1])),
                         "probe": {n: (lb[ix[_norm(n)]]["label"] if _norm(n) in ix else None) for n in probe}}
    out["floor_sensitivity"] = sens
    # (b2) 'min' modlu özellikler (Three-Level, All-Around) ve skor dağılımı: tabansız / taban / aktif aday sayıları
    mm = {}
    for a in ("Three-Level", "All-Around", "Stretch", "Scoring"):
        sc = comp[a].to_numpy(float)
        row = {"min_mode": _CS_MODE.get(a), "live_threshold": av.LIVE_ACTIVE_THR[a],
               "score_q50": round(float(np.nanquantile(sc[pm], .5)), 2), "score_q90": round(float(np.nanquantile(sc[pm], .9)), 2),
               "score_max": round(float(np.nanmax(sc[pm])), 2), "n_score_ge_floor_0.75": int((sc[pm] >= 0.75).sum()), "n_score_ge_active": int((sc[pm] >= av.LIVE_ACTIVE_THR[a]).sum())}
        for tag, kw in (("z_only", dict(min_pct=0.0, active_thr=None)), ("floor_0.75", dict(min_pct=av.ADJ_MIN_PCT, active_thr=None)), ("active", dict())):
            lb = av.make_labels(Wall, comp[[a]], noun_of, max_adj=5, **kw)
            row[f"n_{tag}"] = int(sum(a in l["adjectives"] for l in lb))
        mm[a] = row
    out["min_mode"] = mm
    # (c) 3-and-D: savunmacı kimliği canlı sıfatla ne alıyor
    wanted = ["Alex Caruso", "Dyson Daniels", "OG Anunoby", "Jaden McDaniels", "Mikal Bridges", "Herb Jones", "Rudy Gobert", "Evan Mobley"]
    dq = {}
    for n in wanted:
        i = ix.get(_norm(n))
        if i is None or labels[i]["label"] is None:
            continue
        dq[n] = {"label": labels[i]["label"], "label_active": labs["active"][i]["label"],
                 "score_3and_D": None if np.isnan(comp.loc[i, "3-and-D"]) else round(float(comp.loc[i, "3-and-D"]), 2),
                 "3and_D_active": bool(comp.loc[i, "3-and-D"] >= av.LIVE_ACTIVE_THR["3-and-D"]),
                 "proposal_composites": {a: (None if np.isnan(comp_prop.loc[i, a]) else round(float(comp_prop.loc[i, a]), 2)) for a in av.PROPOSED_ADJ},
                 "proposal_adj": labs["prop"][i]["adjectives"], "dropped": labs["main"][i].get("adj_dropped", [])}
    out["defense"] = {"named": dq}
    # (d) boy-kilo varyantları (K ve model sabit; hata ağırlığı M ile): 1.0 / 0.5 / 0 (çıkarılmış)
    feats = list(P.columns)
    hw = [feats.index(c) for c in ("height", "weight") if c in feats]
    base_noun = {k: noun_of[k + 1] for k in range(K)}
    anchor_k = next((k for k, n in base_noun.items() if n == "Anchor"), None)
    pos = d["bref_pos"].to_numpy()
    wing = np.isin(pos[plm], ["SF", "PF"])
    key = ["Kevin Durant", "LeBron James", "Michael Porter Jr.", "Aaron Gordon", "Jayson Tatum", "Pascal Siakam", "Giannis Antetokounmpo"]
    Pn = P.to_numpy(float)
    var = {}
    Wbase = Wall[plm]
    for sc in (1.0, 0.5, 0.0):
        M = np.ones_like(X); M[:, hw] = sc
        mv = av.MODELS[kind](K, seed=seed).fit(X, M)
        Wv_all = np.full((len(d), K), np.nan)
        Mp = np.ones((int(plm.sum()), Pn.shape[1])); Mp[:, hw] = sc
        Wv_all[plm] = mv.weights(Pn[plm], Mp)
        perm, cosm = av.match_archetypes(base_prof, mv.profiles(X, mv.weights(X, M)))
        Wv_all = Wv_all[:, perm]
        Wv = Wv_all[plm]
        ak = anchor_k
        # kararlılık (4 bootstrap) bu varyantta
        rng = np.random.default_rng(seed + 5); cors = []
        for b in range(4):
            idx = rng.integers(0, X.shape[0], X.shape[0])
            mb = av.MODELS[kind](K, seed=seed + 1 + b).fit(X[idx], M[idx])
            Wb = mb.weights(X, M)
            pm_, _ = av.match_archetypes(mv.profiles(X, mv.weights(X, M)), mb.profiles(X, Wb))
            Wb = Wb[:, pm_]; Wv_x = mv.weights(X, M)
            cors.append(float(np.nanmean([np.corrcoef(Wv_x[:, k], Wb[:, k])[0, 1] for k in range(K)])))
        var[str(sc)] = {"hw_weight": sc, "match_cos_to_base": round(cosm, 3),
                        "anchor_share_mean_wings": None if ak is None else round(float(Wv[wing, ak].mean()), 3),
                        "anchor_dominant_wings": None if ak is None else int((np.argmax(Wv[wing], 1) == ak).sum()),
                        "wings_n": int(wing.sum()), "mix_corr_boot": round(float(np.mean(cors)), 3),
                        "dominant_counts": {base_noun[k]: int((np.argmax(Wv, 1) == k).sum()) for k in range(K)},
                        "key_players": {n: {base_noun[k]: round(float(Wv_all[ix[_norm(n)], k]), 2) for k in np.argsort(-Wv_all[ix[_norm(n)]])[:3]}
                                        for n in key if _norm(n) in ix and not np.isnan(Wv_all[ix[_norm(n)]]).any()}}
    out["height_weight_variants"] = var
    return out


def cross_season(seasons: list[str], kind: str, K: int, seed: int) -> dict:
    frames = {s: load_season(s) for s in seasons}
    sp = av.ArchetypeSpace(kind, K, "full", seed).fit(frames)
    placed = {}
    for s, f in frames.items():
        W, P, m = sp.place(f)
        placed[s] = (f.reset_index(drop=True)["PLAYER_ID"].astype(int).to_numpy(), W.to_numpy(float))
    out = []
    ss = list(frames)
    for a, b in zip(ss, ss[1:]):
        ia, Wa = placed[a]; ib, Wb = placed[b]
        common = np.intersect1d(ia[~np.isnan(Wa).any(1)], ib[~np.isnan(Wb).any(1)])
        if len(common) < 20:
            continue
        xa = Wa[[np.where(ia == c)[0][0] for c in common]]; xb = Wb[[np.where(ib == c)[0][0] for c in common]]
        cos = (xa * xb).sum(1) / (np.linalg.norm(xa, axis=1) * np.linalg.norm(xb, axis=1) + 1e-12)
        out.append({"pair": f"{a}→{b}", "players": int(len(common)), "mean_cosine": round(float(cos.mean()), 3),
                    "same_dominant": round(float((xa.argmax(1) == xb.argmax(1)).mean()), 3)})
    return {"pairs": out}


def to_markdown(r: dict) -> str:
    L = [f"# E1 — Arketip v2 prototipi ({r['season']})", "",
         "**PROTOTİP; canlıda hiçbir şey değişmedi.** TAGS.xlsx hedef/ölçüt değil (yalnız yan yana göz kontrolü). Ad kararı Gökdeniz'in. Plan: `docs/plans/arketip-v2.md`. Araç: `python -m src.archetype_v2_report`.", "",
         f"Havuz: ≥{av.MIN_POOL_MIN} dk, {r['n_pool']} oyuncu; yerleştirme ≥{av.MIN_PLACE_MIN} dk.", "",
         "## 1. Tarz / kalite ayrımı ve veri kapsamı", "",
         f"Tarz özellikleri ({len(r['coverage']['features'])}): kullanım, şut türü/bölgesi payları, yaratım/pas, perde, boya/post teması, hareket, savunma işi, boy-kilo. **Kalite** (TS%, OFF/DEF/NET rating, PIE, BPM, xPts, RAPM) modele GİRMEZ; tabloda ayrı sütun (BPM).", "",
         "Kapsam (havuzda dolu oranı): " + ", ".join(f"{k} {v:.0%}" for k, v in r["coverage"]["features"].items() if v < 0.99) + (" — diğer tüm özellikler ≥%99." if True else ""), "",
         "Opsiyonel sütunlar (yalnız sıfatlar; modele girmez): " + ", ".join(f"`{k}` %{v*100:.0f}" for k, v in r["coverage"]["optional"].items()) + ". **Gravity** (AVGGRAVITYSCORE / AVGOFFBALLPERIMETERGRAVITYSCORE): bu sezonda var (NBA.com GravityLeaders, düşük dakikalı oyuncularda yok); **önceki sezonlarda varlığı repoda doğrulanamadı** (yalnız 2025-26 ham girdisi var) — volume'da `fetch_gravity(sezon)` boş dönen sezonlarda Gravity sıfatı otomatik devre dışı kalır (kapsam <%30 ise bileşik NaN).", "",
         "## 2. Model karşılaştırması ve K seçimi", "",
         "Kriter: (a) tutulan-hücre yeniden kurma RMSE (rastgele %10 hücre gizlenir; persantil birimi), (b) bootstrap karışım kararlılığı (eşleşen arketip sütunlarının oyuncu-ağırlık korelasyonu). Kural: kararlılık ≥0.80 olan K'ler arasında hatası en düşüğün 1-SE içindeki en küçük K.", ""]
    for g, lab in (("full", "Tam (hücum+savunma)"), ("off", "Yalnız hücum"), ("def", "Yalnız savunma")):
        gg = r["groups"][g]
        L += [f"### {lab}: seçilen model **{gg['chosen_model']}**, K={gg['chosen_K']} (model başına: {gg['picks']})", "",
              "| Model | K | tutulan-hücre RMSE (±SE) | arketip kosinüs | karışım korelasyonu |", "|---|--:|--|--:|--:|"]
        for x in gg["sweep"]:
            L.append(f"| {x['model']} | {x['K']} | {x['heldout_rmse']} (±{x['heldout_se']}) | {x['arch_cos']} | {x['mix_corr']} |")
        L.append("")
    dm = r["groups"]["def"]; om = r["groups"]["off"]
    L += ["**Hücum/savunma ayrımı yorumu:** savunma özellikleri (blok, top çalma, deflection, contest, box-out, boy-kilo, hareket) SAYISAL üretimdir; şema/eşleşme/kapsama bilgisi taşımaz. "
          f"Savunma karışımı K={dm['chosen_K']} ({dm['chosen_model']}), hücum K={om['chosen_K']} ({om['chosen_model']}); savunmada kararlılık/ayrışma daha zayıfsa (tabloya bak) savunma arketipi tek başına güvenilir bir 'tarz' değildir, boy/pozisyon etkisi baskındır.", "",
          f"## 3. Seçilen arketipler (tam model: {r['model']['kind']}, K={r['model']['K']})", ""]
    for e in r["model"]["archetypes"]:
        L += [f"### A{e['k']} — önerilen ad: **{e['noun']['assigned'] if e['noun']['assigned']!='yeni' else 'yeni'}** (en yakın noun: " + ", ".join(f"{n} r={c}" for n, c in e["noun"]["nearest"]) + ")",
              f"- Baskın oyuncu sayısı {e['n_dominant']}; bugünkü primary dağılımı (baskın oyuncularda): {e['primary_overlap']}",
              "- Yüksek: " + ", ".join(f"{m} (%{int(p*100)}, z={z:+.1f})" for m, p, z in e["high"]),
              "- Düşük: " + ", ".join(f"{m} (%{int(p*100)}, z={z:+.1f})" for m, p, z in e["low"]),
              "- En saf 10: " + ", ".join(f"{n} ({w})" for n, w in e["pure"]), ""]
    ast = r["adjective_stability"]
    L += ["## 4. Tamlama (SIFAT + İSİM) kararlılığı", "",
          f"{ast['bootstraps']} bootstrap yeniden-öğrenme: ortalama isim (baskın arketip) tutarlılığı **{ast['mean_noun_freq']}**; sıfat verilen oyuncu oranı {ast['share_with_adjective']}; melez (2. arketip >%30) oranı {ast['share_hybrid']}; kararlı olmadığı için düşürülen sıfat sayısı {ast['dropped_unstable']} (kalan {ast['adjective_slots_kept']}). Eşik: bootstrap'ta ≥%{int(av.ADJ_MIN_FREQ*100)} aynı çıkmayan sıfat verilmez.", "",
          "## 5. 60 tanınan oyuncu: bugün vs yeni karışım", "",
          "Kalite sütunu (BPM) tarz modeline girmez, yalnız bilgi. `tags_xlsx` yalnız göz kontrolü için.", "",
          "| Oyuncu | Takım | Poz | Bugün primary + modifier | Yeni karışım (top-3) | Tamlama (3. tur, canlı sıfatlar) | Kartta görünen alt küme mi? | Eski kural (global taban 0.75) | 2. tur tamlama | Gerekçe | Bootstrap sıklığı | Şüpheli mi | BPM | tags_xlsx |", "|---|---|---|---|---|---|---|---|---|---|---|---|--:|---|"]
    for t in r["table60"]:
        L.append(f"| {t['player']} | {t['team']} | {t['pos']} | {t['old_primary']} + {', '.join(t['old_modifiers']) or '—'} | " + ", ".join(f"{n} {int(w*100)}%" for n, w in t["mix"]) + f" | **{t['proposed']}** | {'evet' if t['in_card'] else 'hayır'} | {t['proposed_active']} | {t['r2'] or '—'} | {t['reason']} | {t['boot']} | {'⚠ ' + t['suspect'] if t['suspect'] else 'hayır'} | {t['quality_BPM']} | {t['tags_xlsx'] or ''} |")
    r2 = r.get("round2")
    if r2:
        gc = r.get("gravity_cause", {})
        L += ["", "## 5b. Sıfat kaynağı ve ölçümler (3. tur: sıfatlar CANLI özellikler, puan = canlı score_<modifier>)", "",
              f"**Gravity eksikliğinin nedeni:** NBA.com GravityLeaders yalnız NİTELİKLİ oyuncuları döndürüyor (≈GP ≥ 58). Havuzda veri olan {gc.get('pool_with')} oyuncunun en düşük GP'si {gc.get('min_GP_with_data')}; veri OLMAYAN {gc.get('pool_without')} havuz oyuncusunun en yüksek GP'si {gc.get('max_GP_without_data_in_pool')}; GP≥58 olup verisi eksik: {gc.get('pool_gp_ge_58_missing')}, GP<58 olup verisi dolu: {gc.get('pool_gp_lt_58_with_data')}. Maç sayısı filtresi; doldurulamaz. NOT: canlı `score_Gravity` veri yoksa nötr 0.50 doldurur; burada NaN ('VERİ YOK') yapılır, canlı motorun kendisi değişmedi.", "",
              "**Sıfat başına bootstrap kararlılığı** (canlı sıfatlar; aday sayısı, ≥%60 kalan, ortalama sıklık). `main` = z + lig tabanı; `active` = + canlı percentile_threshold:", ""]
        for v in ("main", "active"):
            L += [f"*{ {'main': 'main (varsayılan: z + sıfat başına canlı eşik)', 'active': 'eski kural (global taban 0.75)'}[v] }*:", "", "| Sıfat | Aday | Kalan | Ort. sıklık |", "|---|--:|--:|--:|"]
            for a, e in r2["adjective_stability"][v].items():
                L.append(f"| {a} | {e['candidates']} | {e['kept']} | {e['mean_freq']} |")
            L.append("")
        L += ["**Taban ve canlı-eşik duyarlılığı** (grup-içi z≥1.0 ve grup ort. <0.70 kuralları aynen):", "",
              "| Kural | Sıfat alan oyuncu % | Ort. sıfat | AD | Curry | LeBron | Durant | Draymond |", "|---|--:|--:|---|---|---|---|---|"]
        for fl, e in r2["floor_sensitivity"].items():
            pr = e["probe"]
            L.append(f"| {fl} | {int(e['share_with_adjective']*100)} | {e['mean_adjectives']} | {pr.get('Anthony Davis')} | {pr.get('Stephen Curry')} | {pr.get('LeBron James')} | {pr.get('Kevin Durant')} | {pr.get('Draymond Green')} |")
        L += ["", f"Varsayılan taban (kodda `ADJ_MIN_PCT`): **{av.ADJ_MIN_PCT}** (canlı skora uygulanır; skor 0–1 persantil-bileşiği).", "",
              "**'min' modlu / düşük dağılımlı özelliklerde kural davranışı** (aday = grup-içi z + grup tanımı filtresinden geçen oyuncu sayısı, sıfat başına):", "",
              "| Sıfat | mod | canlı eşik | skor q50 / q90 / max | skor ≥0.75 | skor ≥ canlı eşik | aday: yalnız z | + taban 0.75 | + canlı eşik |", "|---|---|--:|---|--:|--:|--:|--:|--:|"]
        for a, e in r2["min_mode"].items():
            L.append(f"| {a} | {e['min_mode'] or '—'} | {e['live_threshold']} | {e['score_q50']} / {e['score_q90']} / {e['score_max']} | {e['n_score_ge_floor_0.75']} | {e['n_score_ge_active']} | {e['n_z_only']} | {e['n_floor_0.75']} | {e['n_active']} |")
        mmr = r2["min_mode"]
        L += ["", f"→ 'min' modunda skor bileşen persantillerinin EN DÜŞÜĞÜdür, dağılımı aşağı kayar (All-Around q90 {mmr['All-Around']['score_q90']}, Three-Level {mmr['Three-Level']['score_q90']}). Global 0.75 tabanı All-Around'u fiilen kapatır ({mmr['All-Around']['n_z_only']} aday → {mmr['All-Around']['n_floor_0.75']}; canlı eşik 0.45 ile {mmr['All-Around']['n_active']}); Three-Level'da canlı eşik (0.72) ile 0.75 tabanı yakın ({mmr['Three-Level']['n_z_only']} → {mmr['Three-Level']['n_floor_0.75']}; canlı eşik 0.72 ile {mmr['Three-Level']['n_active']}). Tabansız kural ('yalnız z') 'min' modlu sıfatlarda zayıf oyunculara da sıfat verir (ör. All-Around z-adayı {mmr['All-Around']['n_z_only']} oyuncu, canlıda aktif {mmr['All-Around']['n_score_ge_active']}). Öneri: taban yerine her sıfatın KENDİ canlı eşiğini şart yap (ayrı sıfat başına ölçek).", "",
              "**3-and-D ve savunmacı kimliği** (canlı 3-and-D + canlı sıfatlarla; savunma sıfatları ayrı öneridir):", ""]
        for n, e in r2["defense"]["named"].items():
            L.append(f"- {n}: **{e['label']}** (aktif-eşikli: {e['label_active']}); score_3-and-D={e['score_3and_D']} (canlıda aktif: {'evet' if e['3and_D_active'] else 'hayır'})")
        L += ["", "## 5c. Öneri sıfatları (CANLIDA YOK — ana tabloya girmez)", "",
              "Screener (perde koyan), Point-of-Attack (çalma+deflection+charge), Rim Protecting (blok+rim contest), Hustle (loose ball+box-out): tarz özelliklerinden; canlı liste dışı. Bootstrap kararlılığı:", "",
              "| Sıfat | Aday | Kalan | Ort. sıklık |", "|---|--:|--:|--:|"]
        for a, e in r2["adjective_stability"]["prop"].items():
            L.append(f"| {a} | {e['candidates']} | {e['kept']} | {e['mean_freq']} |")
        L += ["", "Adı geçen oyuncularda öneri sıfat bileşikleri (persantil) ve tabanı + z + kararlılığı geçenler:", ""]
        for n, e in r2["defense"]["named"].items():
            L.append(f"- {n}: bileşikler {e['proposal_composites']}; öneri sıfatı: {e['proposal_adj'] or '—'}")
        L += ["", "Öneri sıfatları oyuncu bazında (60 tablo):", "", "| Oyuncu | Öneri sıfat | Bootstrap |", "|---|---|---|"]
        for t in r["table60"]:
            if t["proposal_adj"]:
                L.append(f"| {t['player']} | {', '.join(t['proposal_adj'])} | {t['proposal_adj_freq']} |")
        L += ["", "**Boy-kilo varyantları** (model ve K sabit; boy+kilo hata ağırlığı 1.0 / 0.5 / 0 = çıkarılmış):", "",
              "| Ağırlık | Baza eşleşme kosinüsü | Kanat/forvet (SF+PF) Anchor payı ort. | Anchor baskın kanat sayısı / n | Karışım kararlılığı (boot) | Baskın sayıları |", "|--:|--:|--:|--:|--:|---|"]
        for sc, e in r2["height_weight_variants"].items():
            L.append(f"| {sc} | {e['match_cos_to_base']} | {e['anchor_share_mean_wings']} | {e['anchor_dominant_wings']}/{e['wings_n']} | {e['mix_corr_boot']} | {e['dominant_counts']} |")
        L += ["", "Anahtar oyuncular (top-3 karışım):", ""]
        for sc, e in r2["height_weight_variants"].items():
            L.append(f"- ağırlık {sc}: " + "; ".join(f"{n} {m}" for n, m in e["key_players"].items()))
    L += ["", "## 6. Doğrulama (etiketsiz)", ""]
    lv = r.get("lineup_validation")
    if lv and "oos_weighted_R2" in lv:
        L += [f"**Lineup NET_RATING (n={lv['n']} beşli, ≥40 dk, takım-gruplu 5-fold CV ×10, ridge, dakika-ağırlıklı R², örneklem dışı):**", "", "| Özellik seti | R² (ort ± sd) |", "|---|--|"]
        for k, (m, s) in lv["oos_weighted_R2"].items():
            L.append(f"| {k} | {m} ± {s} |")
        L += ["", "Yorum: R² küçükse beşli NET'in büyük kısmı bileşimle değil oyuncu kalitesi/gürültüyle belirlenir; karşılaştırma yalnız seçenekler arasındaki göreli farktır."]
    else:
        L += [f"Lineup doğrulaması yapılamadı: {lv}"]
    L += ["", f"**Sezonlar arası tutarlılık:** {r['cross_season']}", "", "**Kalite (BPM) arketip başına ağırlıklı ortalama** (tarza girmez, ayrı gösterim): " + str(r.get("quality_by_archetype")), "",
          "## 7. Geçiş etkisi (yalnız liste; DEĞİŞİKLİK YOK)", "", "`primary_arch` / `score_<noun>` kullanan dosyalar (referans sayısı):", ""]
    for f, n in r["transition"][:40]:
        L.append(f"- `{f}` ({n})")
    L += ["", "Alanlar: duo/lineup uyumu (`score_compat._duo_role_score/_lineup_role_score`, `affinity.py`, `config/roles.py`), comparables (12-arketip vektörü), prospect (arketip dilimi), versatility, Big Games/oyunlar, kartlar/Explore/Compare ön yüzü, diğer ligler (G4 z-skor primary), tarihsel katalog (1983+ primary), RAPM arketip kırılımı, fantasy bağlamı. Geçiş yapılırsa hepsi aynı arketip tablosuna bağlanmalı (tek kaynak) — ayrı iş."]
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--season", default="2025-26")
    ap.add_argument("--seasons", default=None, help="çok sezon: 2013-14:2025-26 ya da virgüllü liste")
    ap.add_argument("--fast", action="store_true")
    ap.add_argument("--out", default=str(ROOT / "docs" / "reports"))
    ap.add_argument("--cache", default=None, help="K-tarama sonuçlarının önbellek klasörü (tekrar koşuyu hızlandırır)")
    a = ap.parse_args(argv)
    seasons = None
    if a.seasons:
        if ":" in a.seasons:
            lo, hi = a.seasons.split(":"); y0, y1 = int(lo[:4]), int(hi[:4])
            seasons = [f"{y}-{(y+1)%100:02d}" for y in range(y0, y1 + 1)]
        else:
            seasons = a.seasons.split(",")
    rep = run(a.season, fast=a.fast, seasons=seasons, cache=Path(a.cache) if a.cache else None)
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    (out / f"e1-arketip-v2-{a.season}.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o)), encoding="utf-8")
    (out / f"e1-arketip-v2-{a.season}.md").write_text(to_markdown(rep), encoding="utf-8")
    print(to_markdown(rep)[:3000])


if __name__ == "__main__":
    main()
