# -*- coding: utf-8 -*-
"""Arketip v2 eski sezon DOĞRULAMASI (SUNUCU adımı; yalnız rapor, canlıya hiçbir şey bağlı değil).

Girdi: `raw_history/{sezon}/{tablo}.parquet` (src/raw_history.py), repoda 2025-26 `merged_bref` (yayımlanan K=5 uzayının eğitimi).
Çıktı: `archetype_v2/_era_validation.json` (sync-health → raw_history.validation). Ham dosyalar sunucudan inmediği için SONUÇ özeti burada hesaplanır.
Plan: docs/plans/arketip-v2-gecis.md §4 (madde 1-6) ve docs/reports/arketip-v2-donemler.md.

Ölçüler (sezon başına, ≥700 dk havuzu):
* tablo/özellik kapsamı → hangi özellik kümesiyle yerleştirildi (≥%90 dolu özellikler; eksikler maskelenir)
* grup payları (ölçüt: hiçbiri %10'dan az / %40'tan çok değil)
* GERÇEK dönem kayması: o sezonun tam(en geniş) yerleştirmesi ile 17/35 özellikli yerleştirmenin baskın-grup uyumu (2025-26'dan öğrenilmiş ridge; ölçüt ≥ %85)
* ardışık sezon tutarlılığı: ≥700 dk iki sezonda da olan oyuncuların aynı baskın grupta kalma oranı, YAN YANA bugünkü primary_arch'ın aynı oranıyla
* ~60 tanınan oyuncunun sezon sezon "SIFAT + İSİM" etiketi (sıfat = canlı player_scores'taki score_<modifier>; Gravity eski sezonda yok)
Bootstrap baskın-grup tutarlılığı ve sıfat sezonlar arası kararlılığı bu adımda ÖLÇÜLMEZ (ayrıca belirtilir)."""
from __future__ import annotations

import json
import os
import sys
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import RidgeCV

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "config")]
from src import archetype_v2 as av                                  # noqa: E402
from src import archetype_v2_era as era                             # noqa: E402
from src import archetype_v2_analysis as an                         # noqa: E402
from src import archetype_v2_pooled as pl                           # noqa: E402
from src import raw_history as rh                                   # noqa: E402

VALIDATION_VERSION = 4          # hesap/ölçüt/oyuncu listesi değişince artır: sunucudaki eski sonuç yeniden hesaplanır
FULL = av.feature_names("full")
COV_MIN = 0.90
GROUPS = era.GROUP_NAMES
CRITERIA = {"era_shift_same_dominant_min": 0.85, "group_share_min": 0.10, "group_share_max": 0.40}
RECOGNIZED = ["LeBron James", "Stephen Curry", "Kevin Durant", "Giannis Antetokounmpo", "Nikola Jokic", "Joel Embiid", "Luka Doncic", "James Harden",
              "Chris Paul", "Russell Westbrook", "Kawhi Leonard", "Anthony Davis", "Damian Lillard", "Kyrie Irving", "Klay Thompson", "Draymond Green",
              "Rudy Gobert", "DeAndre Jordan", "Dwight Howard", "Marc Gasol", "Kevin Love", "Karl-Anthony Towns", "Kyle Korver", "Jimmy Butler",
              "Paul George", "Kemba Walker", "Jrue Holiday", "Al Horford", "Bam Adebayo", "Domantas Sabonis", "Jayson Tatum", "Devin Booker",
              "Donovan Mitchell", "Trae Young", "Ja Morant", "Zion Williamson", "Anthony Edwards", "Shai Gilgeous-Alexander", "Jalen Brunson", "Tyrese Haliburton",
              "Victor Wembanyama", "Chris Bosh", "Tim Duncan", "Dirk Nowitzki", "Tony Parker", "Manu Ginobili", "Andre Iguodala", "Kyle Lowry", "Mike Conley",
              "DeMar DeRozan", "Blake Griffin", "Carmelo Anthony", "Dwyane Wade", "Derrick Rose", "Lonzo Ball", "Alex Caruso", "Steven Adams", "Clint Capela",
              "Brook Lopez", "Robert Covington"]


def norm_name(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", str(s)) if not unicodedata.combining(c)).lower().replace(".", "").replace("'", "").strip()


def build_merged(season: str, out: Path) -> pd.DataFrame | None:
    """raw_history tablolarından fetch_full_season ile AYNI birleştirme (BPM/Gravity yok: tarz özelliklerine girmez). Base yoksa None."""
    from fetch_data import merge_player_tables
    folder = Path(out) / rh.FOLDER / season
    tabs = {}
    for t in rh.TABLE_NAMES:
        p = folder / f"{t}.parquet"
        if p.exists():
            try:
                tabs[t] = pd.read_parquet(p)
            except Exception:                                   # noqa: BLE001
                pass
    base = tabs.get("Base")
    if base is None or len(base) == 0 or "PLAYER_ID" not in base.columns:
        return None
    use = {k: v for k, v in tabs.items() if k in ("Base", "Advanced", "Usage", "Misc", "Scoring", "Hustle") or k.startswith("PT_")}
    df = merge_player_tables({"Base": base, **{k: v for k, v in use.items() if k != "Base" and len(v) and "PLAYER_ID" in v.columns}})
    bios = tabs.get("Bios")
    if bios is not None and len(bios) and "PLAYER_ID" in bios.columns:
        cols = ["PLAYER_ID"] + [c for c in ("PLAYER_HEIGHT_INCHES", "PLAYER_WEIGHT") if c in bios.columns]
        df = df.merge(bios[cols].drop_duplicates("PLAYER_ID"), on="PLAYER_ID", how="left", suffixes=("", "_bio"))
    return df.reset_index(drop=True)


def _features(d: pd.DataFrame):
    d = d.reset_index(drop=True)
    raw = av.style_features(d)[FULL]
    tm = av.total_minutes(d)
    pool = (tm >= av.MIN_POOL_MIN).to_numpy()
    place = (tm >= av.MIN_PLACE_MIN).to_numpy()
    cov = raw[pool].notna().mean() if pool.any() else raw.notna().mean()
    avail = [c for c in FULL if cov[c] >= COV_MIN]
    return d, av.to_percentile(raw, raw[pool] if pool.any() else raw), pool, place, avail, {c: round(float(v), 2) for c, v in cov.items() if v < COV_MIN}


def weights_masked(sp, P: pd.DataFrame, avail: list[str], rows: np.ndarray) -> np.ndarray:
    X = P[FULL].to_numpy(float)[rows]
    M = np.zeros_like(X); M[:, [FULL.index(c) for c in avail]] = 1.0
    return sp.model.weights(X, M)


def _ridge(P25: pd.DataFrame, W25: np.ndarray, pool25: np.ndarray, cols: list[str]):
    ok = pool25 & ~np.isnan(W25).any(1)
    return RidgeCV(alphas=np.logspace(-2, 2, 9)).fit(P25[cols].to_numpy(float)[ok], W25[ok])


def _norm_rows(M: np.ndarray) -> np.ndarray:
    M = np.clip(M, 0, None)
    return M / (M.sum(1, keepdims=True) + 1e-12)


def _label_cell(lab: dict, w: float | None) -> dict | None:
    return None if not lab or not lab.get("label") else {"label": lab["label"], "share": None if w is None else round(float(w), 2)}


def _scored_frames(out: Path, data_dir: Path) -> dict[str, pd.DataFrame]:
    frames = {}
    for base in (Path(data_dir), Path(out)):                     # sunucu volume'u (out) aynı sezonda önceliklidir
        for p in sorted(base.glob("????-??__player_scores.parquet")):
            try:
                frames[p.name[:7]] = pd.read_parquet(p)
            except Exception:                                    # noqa: BLE001
                pass
    return frames


def _era_pbp_summary(out: Path) -> dict:
    try:
        e = json.loads((Path(out) / "archetype_v2" / "_era_pbp.json").read_text(encoding="utf-8"))
        return {"present": True, **{k: e.get(k) for k in ("n", "note", "pbp_features", "1996+", "2013+", "coverage") if k in e}}
    except Exception:                                            # noqa: BLE001
        return {"present": False, "note": "henüz hesaplanmadı"}


def _store(out: Path, res: dict) -> None:
    """Atomik yazım: yarım JSON okunmaz, hata olursa önceki sağlam sonuç kalır."""
    folder = Path(out) / "archetype_v2"
    folder.mkdir(parents=True, exist_ok=True)
    tmp = folder / "_era_validation.json.tmp"
    try:
        tmp.write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        os.replace(tmp, folder / "_era_validation.json")
    finally:
        tmp.unlink(missing_ok=True)


def add_era_pbp(out: Path) -> None:
    """pbp katkısı: gravity_history turu başarılı bitince 30 gün beklediği için ölçüm burada, ANA SONUÇ YAZILDIKTAN SONRA koşar
    (bellek/hata sorunu ana sonucu götürmez). Hata sonuca yazılır."""
    if (Path(out) / "archetype_v2" / "_era_pbp.json").exists():
        return
    try:
        rep = era.server_pbp_report(Path(out))
        info = {"present": False, "skipped": rep["skipped"]} if rep.get("skipped") else _era_pbp_summary(out)
    except Exception as exc:                                     # noqa: BLE001
        info = {"present": False, "error": f"{type(exc).__name__}"}
    res = read_stored(out)
    if res:
        res.setdefault("analysis", {})["era_pbp"] = info
        _store(out, res)


def analysis(keep: dict, boot: dict, curves: dict, out: Path, data_dir: Path) -> dict:
    """Ek analizler (docs/plans/arketip-v2-gecis.md): sıfat seçim kuralı, kappa, bootstrap, net-baskınlık eğrisi, savunma puanı açıklaması."""
    res: dict = {}
    S = [dict(ids=v["ids"], W=v["W"], comp=v["comp"], pooled=v["pooled"], arch=v["arch"], season=v["season"]) for v in keep.values() if v.get("comp") is not None]
    for name, fn in (("adjectives", lambda: an.adjective_study(S, GROUPS)), ("kappa", lambda: an.kappa_study(S, GROUPS))):
        try:
            res[name] = fn() if len(S) >= 1 else {"status": "no_labelled_seasons"}
        except Exception as exc:                                 # noqa: BLE001
            res[name] = {"error": f"{type(exc).__name__}: {exc}"[:160]}
    res["bootstrap_dominant"] = {"criterion": 0.69, "seasons": boot}
    ok = [v["consistency"] for v in boot.values() if "consistency" in v]
    res["bootstrap_dominant"]["mean"] = round(float(np.mean(ok)), 3) if ok else None
    res["bootstrap_dominant"]["seasons_below"] = [k for k, v in boot.items() if v.get("ok") is False]
    cs = list(curves.values())
    res["margin_curve_1996_17_features"] = {"seasons": len(cs), "columns": "[kapsam, baskın-grup uyumu] pay farkı eşiğine göre",
                                            "mean": {t: [round(float(np.mean([c[t][0] for c in cs])), 3), round(float(np.mean([c[t][1] for c in cs if c[t][1] is not None])), 3)] for t in cs[0]} if cs else None,
                                            "by_season": {k: {t: v[t] for t in ("0.00", "0.10", "0.20")} for k, v in curves.items()}}
    try:
        res["defense"] = an.defense_trajectory(_scored_frames(out, data_dir))
    except Exception as exc:                                     # noqa: BLE001
        res["defense"] = {"error": f"{type(exc).__name__}: {exc}"[:160]}
    res["era_pbp"] = _era_pbp_summary(out)
    return res


def pooled_stage(keep: dict, sp, res: dict, budget: float = 1080.0) -> dict:
    """Ortak uzay (docs/plans/arketip-v2-gecis.md): 42 özelliği tam sezonların havuzundan öğrenilen K=5 + K=4..7 ölçü tablosu; mevcut ölçüler yan yana."""
    full = {s: {"P": v["P"], "pool": v["pool"], "ids": v["ids"], "avail": v["avail"]} for s, v in keep.items() if len(v["avail"]) == len(FULL) and int(v["pool"].sum()) >= 100}
    if len(full) < 3:
        return {"summary": {"status": "too_few_full_seasons", "full_seasons": sorted(full)}}
    pool = pl.stack(full, FULL)
    ktab = pl.k_table(pool, budget=budget)
    base = pl.fit_pooled(pool, 5)
    perm, cosv, mapping = pl.align_to(sp.model, base, pool["X"], GROUPS)
    Wp = {}
    for s, v in keep.items():
        rows = np.where(v["place"])[0]
        W = np.full_like(v["W"], np.nan)
        if len(v["avail"]) >= 12 and len(rows):
            W[rows] = pl.weights_masked(base, v["P"], FULL, v["avail"], rows)[:, perm]
        Wp[s] = W
    Sp = []
    shares_ok, share_min, share_max = [], 1.0, 0.0
    for s, v in keep.items():
        pm = v["pool"] & ~np.isnan(Wp[s]).any(1)
        if pm.sum() >= 50:
            sh = np.bincount(Wp[s][pm].argmax(1), minlength=5) / pm.sum()
            shares_ok.append(bool(sh.min() >= 0.10 and sh.max() <= 0.40)); share_min = min(share_min, float(sh.min())); share_max = max(share_max, float(sh.max()))
        if v.get("comp") is not None:
            Sp.append(dict(ids=v["ids"], W=Wp[s], comp=v["comp"], pooled=pm, arch=v["arch"], season=s))
    cur_ok = [i.get("group_share_ok") for i in res["seasons"].values() if i.get("status") == "ok"]
    kap = an.kappa_study(Sp, GROUPS) if Sp else {}
    cur_kap = (res.get("analysis") or {}).get("kappa", {}).get("pooled")
    era_cols = {"1996+": era.ERAS["1996+"], "2013+": era.ERAS["2013+"]}
    ea, Wfull, pmask = pl.era_agreement(base, perm, full, FULL, era_cols)
    ageem, amb = {}, {}
    for e, per in ea.items():
        ss = [s for s in per if s != "2025-26"]
        cur = [res["seasons"][s]["era_shift_vs_full_placement"][e] for s in ss if (res["seasons"].get(s, {}).get("era_shift_vs_full_placement") or {}).get(e)]
        ageem[e] = {"seasons": len(ss), "pooled_ridge_mean": round(float(np.mean([per[s]["ridge"] for s in ss])), 3) if ss else None, "pooled_ridge_min": round(float(np.min([per[s]["ridge"] for s in ss])), 3) if ss else None,
                    "pooled_masked_mean": round(float(np.mean([per[s]["masked"] for s in ss])), 3) if ss else None,
                    "pooled_seasons_below_.85": [s for s in ss if per[s]["ridge"] < 0.85],
                    "current_ridge_mean": round(float(np.mean([c["ridge_same_dominant"] for c in cur if "ridge_same_dominant" in c])), 3) if cur else None,
                    "current_masked_mean": round(float(np.mean([c["masked_same_dominant"] for c in cur])), 3) if cur else None}
        if ss:
            amb[e] = pl.ambiguity(np.vstack([per[s]["_Wr"] for s in ss]), np.vstack([per[s]["_tru"] for s in ss]))
    chg = {}
    cur25, new25 = keep.get("2025-26"), Wp.get("2025-26")
    if cur25 is not None and new25 is not None:
        ok = cur25["pooled"] & ~np.isnan(new25).any(1) & ~np.isnan(cur25["W"]).any(1)
        a, b = cur25["W"][ok].argmax(1), new25[ok].argmax(1)
        nm = np.array(cur25["names"])[ok] if cur25["names"] else None
        want = {norm_name(n): n for n in RECOGNIZED}
        known = [{"player": want[norm_name(n)], "now": GROUPS[int(x) + 1], "pooled": GROUPS[int(y) + 1]} for n, x, y in zip(nm, a, b) if x != y and norm_name(n) in want] if nm is not None else []
        chg = {"players": int(ok.sum()), "changed": int((a != b).sum()), "changed_share": round(float((a != b).mean()), 3), "known_names_changed": known[:30]}
    chain_now = an.chain_labels(Sp, GROUPS, rule="combo", hybrid_margin=pl.AMBIG) if Sp else {}
    want = {norm_name(n): n for n in RECOGNIZED}
    table: dict[str, dict] = {}
    for s, v in keep.items():
        for n, nm in enumerate(v["names"]):
            key = norm_name(nm)
            if key in want and int(v["ids"][n]) in chain_now.get(s, {}):
                c = dict(chain_now[s][int(v["ids"][n])])
                cur = (res.get("players") or {}).get(want[key], {}).get(s)
                c["label_now"] = cur["label"] if isinstance(cur, dict) else None
                table.setdefault(want[key], {})[s] = c
    summary = {"full_seasons": sorted(full), "k_table": ktab, "chosen_K": 5, "chosen_K_note": "K=5 yayımlanan karardır; tablo karşılaştırma içindir, K sonuca bakarak seçilmedi",
               "alignment": {"mean_profile_cosine_to_current": round(cosv, 3), "pooled_column_for_group": mapping},
               "group_share": {"seasons_ok_pooled": f"{sum(shares_ok)}/{len(shares_ok)}", "seasons_ok_current": f"{sum(1 for x in cur_ok if x)}/{len(cur_ok)}", "min_share": round(share_min, 3), "max_share": round(share_max, 3)},
               "kappa": {"pooled_space": kap.get("pooled"), "current_space": cur_kap}, "era_agreement": ageem, "ambiguity_pg_05": amb, "changes_2025_26": chg}
    return {"summary": summary, "adjectives_pooled": an.adjective_study(Sp, GROUPS) if Sp else None, "players_v2": table}


def validate(out: Path, data_dir: Path | None = None, seasons: list[str] | None = None) -> dict:
    out = Path(out)
    data_dir = Path(data_dir or ROOT / "data")
    d25 = pd.read_parquet(data_dir / "2025-26__merged_bref.parquet").reset_index(drop=True)
    sp, W25, P25, place25, pool25 = era.build_space(d25)
    ridges = {e: _ridge(P25, W25, pool25, era.ERAS[e]) for e in ("1996+", "2013+")}
    todo = [s for s in (seasons or sorted(rh.seasons())) if rh.season_complete(out, s)]
    res = {"version": VALIDATION_VERSION, "criteria": CRITERIA, "groups": GROUPS, "seasons_complete": todo, "seasons": {}, "not_measured": ["bootstrap baskın-grup tutarlılığı", "sıfatların sezonlar arası kararlılığı", "K seçimi sezon başına"]}
    keep: dict[str, dict] = {}
    boot: dict[str, dict] = {}
    curves: dict[str, dict] = {}
    for s in todo + ["2025-26"]:
        d = d25 if s == "2025-26" else build_merged(s, out)
        if d is None:
            res["seasons"][s] = {"status": "no_base_table"}
            continue
        d, P, pool, place, avail, missing = _features(d)
        rows = np.where(place)[0]
        W = np.full((len(d), 5), np.nan)
        if len(avail) >= 12 and pool.sum() >= 100:
            W[rows] = weights_masked(sp, P, avail, rows)
        pooled = pool & ~np.isnan(W).any(1)
        dom = W[pooled].argmax(1) if pooled.any() else np.array([], int)
        shares = {GROUPS[k + 1]: round(float((dom == k).mean()), 3) for k in range(5)} if len(dom) else {}
        info = {"status": "ok", "features_available": len(avail), "features_missing": missing, "pool_700": int(pool.sum()), "placed_200": int(place.sum()),
                "group_share": shares, "group_share_ok": bool(shares) and all(CRITERIA["group_share_min"] <= v <= CRITERIA["group_share_max"] for v in shares.values())}
        shift = {}
        for e in ("1996+", "2013+"):
            sub = [c for c in era.ERAS[e] if c in avail]
            if len(sub) < len(avail) and len(sub) >= 8 and pooled.sum() >= 50:
                Wr = _norm_rows(ridges[e].predict(P[sub].to_numpy(float)[pooled])) if sub == era.ERAS[e] else None
                Wm = weights_masked(sp, P, sub, np.where(pooled)[0])
                row = {"features": len(sub), "masked_same_dominant": round(float((Wm.argmax(1) == W[pooled].argmax(1)).mean()), 3)}
                if Wr is not None:
                    if e == "1996+":
                        curves[s] = an.margin_curve(Wr, W[pooled])
                    row["ridge_same_dominant"] = round(float((Wr.argmax(1) == W[pooled].argmax(1)).mean()), 3)
                    row["ridge_ok"] = row["ridge_same_dominant"] >= CRITERIA["era_shift_same_dominant_min"]
                shift[e] = row
        info["era_shift_vs_full_placement"] = shift
        try:                                                    # sezon-içi NMF'nin profilleri yayımlanan uzaya eşleşiyor mu
            X = P[avail].to_numpy(float)[pool]
            m = av.NMFMix(5, seed=0).fit(X)
            Pm = m.profiles(X, m.weights(X))
            Xr = P25[FULL].to_numpy(float)[pool25]
            ref = sp.model.profiles(Xr, sp.model.weights(Xr))[:, [FULL.index(c) for c in avail]]
            info["profile_match_cosine"] = round(av.match_archetypes(ref, Pm)[1], 3)
        except Exception as exc:                                # noqa: BLE001
            info["profile_match_cosine"] = None
        if len(avail) >= 12 and pool.sum() >= 100:
            try:
                boot[s] = an.bootstrap_dominant(P[avail].to_numpy(float)[pool], n_boot=6)
            except Exception as exc:                            # noqa: BLE001
                boot[s] = {"error": f"{type(exc).__name__}: {exc}"[:120]}
        live = None
        for base in (out, data_dir):
            q = Path(base) / f"{s}__player_scores.parquet"
            if q.exists():
                live = pd.read_parquet(q)
                break
        labels = None
        comp = None
        arch_map = {}
        if live is not None:
            try:
                comp = av.live_modifier_scores(d, live)
                comp["Gravity"] = np.nan                         # eski sezon ham tabloda Gravity yok: VERİ YOK
                labels = av.make_labels(W, comp, GROUPS)
                arch_map = dict(zip(live["PLAYER_ID"].astype(int), live["primary_arch"])) if "primary_arch" in live.columns else {}
            except Exception as exc:                            # noqa: BLE001
                info["labels_error"] = f"{type(exc).__name__}: {exc}"[:160]
        keep[s] = {"ids": d["PLAYER_ID"].astype(int).to_numpy(), "W": W, "pooled": pooled, "arch": arch_map, "names": d["PLAYER_NAME"].tolist() if "PLAYER_NAME" in d.columns else [],
                   "labels": labels, "comp": comp, "season": s, "P": P, "pool": pool, "place": place, "avail": avail}
        res["seasons"][s] = info
    # ardışık sezon tutarlılığı (+ bugünkü primary_arch ile yan yana)
    order = [s for s in sorted(keep)]
    pairs = []
    for a, b in zip(order, order[1:]):
        A, B = keep[a], keep[b]
        ia = {int(i): n for n, i in enumerate(A["ids"]) if A["pooled"][n]}
        ib = {int(i): n for n, i in enumerate(B["ids"]) if B["pooled"][n]}
        common = sorted(set(ia) & set(ib))
        if len(common) < 20:
            continue
        xa = A["W"][[ia[c] for c in common]]; xb = B["W"][[ib[c] for c in common]]
        cos = (xa * xb).sum(1) / (np.linalg.norm(xa, axis=1) * np.linalg.norm(xb, axis=1) + 1e-12)
        both = [c for c in common if A["arch"].get(c) and B["arch"].get(c)]
        base = float(np.mean([A["arch"][c] == B["arch"][c] for c in both])) if len(both) >= 20 else None
        v2 = float((xa.argmax(1) == xb.argmax(1)).mean())
        pairs.append({"pair": f"{a}→{b}", "players": len(common), "v2_same_dominant": round(v2, 3), "v2_mean_cosine": round(float(cos.mean()), 3),
                      "primary_arch_same": None if base is None else round(base, 3), "v2_not_worse": None if base is None else bool(v2 >= base - 0.02)})
    res["consecutive"] = pairs
    # ~60 tanınan oyuncu
    want = {norm_name(n): n for n in RECOGNIZED}
    table: dict[str, dict] = {}
    for s in order:
        K = keep[s]
        if K["labels"] is None:
            continue
        for n, nm in enumerate(K["names"]):
            key = norm_name(nm)
            if key in want and K["pooled"][n]:
                w = float(np.nanmax(K["W"][n]))
                table.setdefault(want[key], {})[s] = _label_cell(K["labels"][n], w)
    res["players"] = table
    ok_shift = [v.get("ridge_ok") for i in res["seasons"].values() for v in (i.get("era_shift_vs_full_placement") or {}).values() if v.get("ridge_ok") is not None]
    res["analysis"] = analysis(keep, boot, curves, out, data_dir)
    try:
        ps = pooled_stage(keep, sp, res)
        res["analysis"]["pooled_space"] = ps.pop("summary")
        res["analysis"]["adjectives_pooled"] = ps.pop("adjectives_pooled", None)
        res["players_v2"] = ps.pop("players_v2", None)
    except Exception as exc:                                    # noqa: BLE001
        res["analysis"]["pooled_space"] = {"error": f"{type(exc).__name__}: {exc}"[:200]}
    res["summary"] = {"seasons_validated": len([s for s in res["seasons"] if res["seasons"][s].get("status") == "ok" and s != "2025-26"]),
                      "group_share_ok_all": all(i.get("group_share_ok") for i in res["seasons"].values() if i.get("status") == "ok") if res["seasons"] else None,
                      "era_shift_ok_all": (all(ok_shift) if ok_shift else None), "consecutive_not_worse_all": (all(p["v2_not_worse"] for p in pairs if p["v2_not_worse"] is not None) if pairs else None),
                      "players_found": len(table)}
    return res


def run_and_store(out: Path, **kw) -> dict:
    res = validate(out, **kw)
    _store(out, res)
    return res["summary"]


def main(argv=None) -> int:
    """Ayrı süreç girişi (api/raw_history_sync): python -m src.archetype_v2_validate --out DIR [--data-dir DIR] [--seasons a,b].
    Son stdout satırı JSON: {ok, summary|error, seconds, peak_mb}."""
    import argparse
    import resource
    import time
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--data-dir", default=None)
    ap.add_argument("--seasons", default=None)
    a = ap.parse_args(argv)
    t = time.time()
    try:
        os.nice(10)                                             # canlı siteyi yavaşlatmasın
    except Exception:                                           # noqa: BLE001
        pass
    try:
        kw = {"data_dir": Path(a.data_dir)} if a.data_dir else {}
        if a.seasons:
            kw["seasons"] = a.seasons.split(",")
        summary = run_and_store(Path(a.out), **kw)
        add_era_pbp(Path(a.out))
        msg = {"ok": True, "summary": summary}
        code = 0
    except Exception as exc:                                    # noqa: BLE001
        msg = {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:300]}
        code = 1
    msg["seconds"] = round(time.time() - t, 1)
    try:
        msg["nice"] = os.nice(0)
    except Exception:                                           # noqa: BLE001
        pass
    msg["peak_mb"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 0)      # Linux: KB
    print(json.dumps(msg, default=str), flush=True)
    return code


def read_stored(out: Path) -> dict | None:
    try:
        return json.loads((Path(out) / "archetype_v2" / "_era_validation.json").read_text(encoding="utf-8"))
    except Exception:                                       # noqa: BLE001
        return None


if __name__ == "__main__":
    raise SystemExit(main())
