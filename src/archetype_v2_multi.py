# -*- coding: utf-8 -*-
"""E1 çok sezonlu koşu (YALNIZ RAPOR): hangi sezonlarda 42 tarz özelliğinin tamamı var, gruplar sezonlar arası kararlı mı, K=5 hâlâ en iyisi mi,
dominant grup RAPM O/D'yi (betimleyici) açıklıyor mu. Ham sezon tabloları ({sezon}__merged_bref.parquet) hangi klasörlerde varsa orada aranır
(yerelde yalnız bir sezon, sunucuda volume/season_data da). Olmayan sezon 'ham dosya yok' diye işaretlenir; hiçbir şey uydurulmaz.
CLI: python -m src.archetype_v2_multi [--seasons 2013-14:2025-26] [--dirs a,b]"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "config"))
import archetype_v2 as av                                # noqa: E402

COV_MIN = 0.90          # özellik 'var' sayılır: havuzdaki oyuncuların ≥%90'ında dolu
RAPM_CSV = ROOT / "docs" / "reports" / "c1-rapm-public-min2500.csv.gz"


def season_list(spec: str) -> list[str]:
    if ":" in spec:
        a, b = spec.split(":")
        y0, y1 = int(a[:4]), int(b[:4])
        return [f"{y}-{(y + 1) % 100:02d}" for y in range(y0, y1 + 1)]
    return [s for s in spec.split(",") if s]


def pick_raw(season: str, dirs: list[Path]) -> tuple[Path | None, dict]:
    """Sezonun ham tablosu: volume'daki/repodaki merged_bref ve merged'den DAHA YENİ olanı (eşitse merged_bref). B-Ref düşünce eski
    merged_bref yerinde kalabildiği için yalnız 'var mı' değil 'hangisi taze' bakılır. Kullanılan dosya ve gerekçe info'da."""
    cands = []
    for base in dirs:
        for kind in ("merged_bref", "merged"):
            q = Path(base) / f"{season}__{kind}.parquet"
            if q.exists():
                cands.append((q.stat().st_mtime + (1e-3 if kind == "merged_bref" else 0.0), kind, q))
    if not cands:
        return None, {"raw_file": None}
    cands.sort(reverse=True)
    _, kind, q = cands[0]
    info = {"raw_file": q.name, "raw_kind": kind}
    other = [c for c in cands if c[1] != kind]
    if kind == "merged" and any(c[1] == "merged_bref" for c in cands):
        info["note"] = "merged_bref bayat (merged daha yeni); ham tablo kullanıldı"
    return q, info


def find_raw(season: str, dirs: list[Path]) -> Path | None:
    return pick_raw(season, dirs)[0]


def availability(seasons: list[str], dirs: list[Path]) -> dict:
    out = {}
    names = av.feature_names("full")
    for s in seasons:
        p = find_raw(s, dirs)
        if p is None:
            out[s] = {"raw": False}
            continue
        d = pd.read_parquet(p).reset_index(drop=True)
        raw = av.style_features(d)[names]
        pool = (av.total_minutes(d) >= av.MIN_POOL_MIN).to_numpy()
        cov = raw[pool].notna().mean()
        miss = {c: round(float(v), 2) for c, v in cov.items() if v < COV_MIN}
        out[s] = {"raw": True, "file": p.name, "pool": int(pool.sum()), "features_total": len(names), "features_ok": int((cov >= COV_MIN).sum()),
                  "all_ok": bool((cov >= COV_MIN).all()), "missing": miss}
    return out


def _rapm_r2(W: np.ndarray, ids: np.ndarray, rapm: pd.DataFrame, season: str) -> dict:
    r = rapm[rapm["season"] == season].drop_duplicates("person_id").set_index("person_id")
    ok = ~np.isnan(W).any(1) & np.isin(ids, r.index)
    if ok.sum() < 40:
        return {"n": int(ok.sum())}
    X = np.column_stack([W[ok][:, :-1], np.ones(ok.sum())])        # simplex: son sütun çıkarıldı (toplam=1)
    res = {"n": int(ok.sum())}
    for t in ("O", "D", "RAPM"):
        y = r.loc[ids[ok], t].to_numpy(float)
        beta = np.linalg.lstsq(X, y, rcond=None)[0]
        res[t] = round(float(1 - ((y - X @ beta) ** 2).sum() / ((y - y.mean()) ** 2).sum()), 3)
    dom = W[ok].argmax(1)
    res["dominant_group_means_RAPM"] = {f"A{k+1}": round(float(r.loc[ids[ok], "RAPM"].to_numpy(float)[dom == k].mean()), 2) for k in range(W.shape[1]) if (dom == k).sum() >= 5}
    return res


def run_multi(seasons: list[str], dirs: list[Path], ks=(3, 4, 5, 6, 7), seed: int = 0, K_fixed: int = 5, n_boot: int = 6, reps: int = 2) -> dict:
    avl = availability(seasons, dirs)
    ok = [s for s in seasons if avl[s].get("all_ok")]
    res: dict = {"seasons_requested": seasons, "availability": avl, "seasons_complete": ok}
    if not ok:
        res["note"] = "Hiçbir sezonda 42 özelliğin tamamı yok ya da ham dosya bulunamadı; koşu yapılmadı."
        return res
    frames = {s: pd.read_parquet(find_raw(s, dirs)).reset_index(drop=True) for s in ok}
    per_k = {}
    for s, f in frames.items():
        P, pm, _ = av.season_matrix(f, "full")
        df = av.sweep(P[pm].to_numpy(float), kinds=("nmf",), ks=list(ks), n_boot=n_boot, reps=reps, seed=seed)
        pick = av.select_k(df, 0.80)
        per_k[s] = {"selected_K_nmf": pick.get("nmf"), "table": df.to_dict("records")}
    res["per_season_K"] = {s: v["selected_K_nmf"] for s, v in per_k.items()}
    res["K_equals_5_share"] = round(float(np.mean([v["selected_K_nmf"] == K_fixed for v in per_k.values()])), 3)
    res["per_season_K_tables"] = {s: v["table"] for s, v in per_k.items()}
    sp = av.ArchetypeSpace("nmf", K_fixed, "full", seed).fit(frames)
    placed = {}
    for s, f in frames.items():
        W, P, m = sp.place(f)
        placed[s] = (f["PLAYER_ID"].astype(int).to_numpy(), W.to_numpy(float))
    pairs = []
    for a, b in zip(ok, ok[1:]):
        ia, Wa = placed[a]; ib, Wb = placed[b]
        common = np.intersect1d(ia[~np.isnan(Wa).any(1)], ib[~np.isnan(Wb).any(1)])
        if len(common) < 20:
            continue
        xa = Wa[[np.where(ia == c)[0][0] for c in common]]; xb = Wb[[np.where(ib == c)[0][0] for c in common]]
        cos = (xa * xb).sum(1) / (np.linalg.norm(xa, axis=1) * np.linalg.norm(xb, axis=1) + 1e-12)
        pairs.append({"pair": f"{a}→{b}", "players": int(len(common)), "mean_cosine": round(float(cos.mean()), 3), "same_dominant": round(float((xa.argmax(1) == xb.argmax(1)).mean()), 3)})
    res["consecutive_stability"] = pairs
    # grup profillerinin sezonlar arası kararlılığı: her sezonda ayrı NMF (K=5) öğren, sabit uzayın gruplarına eşleştir
    prof = {}
    for s, f in frames.items():
        P, pm, _ = av.season_matrix(f, "full")
        X = P[pm].to_numpy(float)
        m = av.NMFMix(K_fixed, seed=seed).fit(X)
        prof[s] = m.profiles(X, m.weights(X))
    Xr = np.vstack([av.season_matrix(f, "full")[0][av.season_matrix(f, "full")[1]].to_numpy(float) for f in frames.values()])
    ref = sp.model.profiles(Xr, sp.model.weights(Xr))
    cs = []
    for s, Pm in prof.items():
        try:
            _, cosv = av.match_archetypes(ref, Pm)
            cs.append({"season": s, "mean_matched_cosine": round(float(cosv), 3)})
        except Exception as exc:                          # noqa: BLE001
            cs.append({"season": s, "error": f"{type(exc).__name__}: {exc}"})
    res["profile_match_to_pooled"] = cs
    if RAPM_CSV.exists():
        rapm = pd.read_csv(RAPM_CSV)
        res["rapm_descriptive"] = {s: _rapm_r2(placed[s][1], placed[s][0], rapm, s) for s in ok if s in set(rapm["season"])}
        res["rapm_note"] = "Betimleyici: sezon içi en küçük kareler R² (K−1 karışım ağırlığı → RAPM O/D/toplam). Tahmin ya da nedensellik iddiası değil; RAPM geçen sezon prior'u taşır."
    return res


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--seasons", default="2013-14:2025-26")
    ap.add_argument("--dirs", default=str(ROOT / "data"))
    ap.add_argument("--out", default=str(ROOT / "docs" / "reports"))
    a = ap.parse_args(argv)
    r = run_multi(season_list(a.seasons), [Path(x) for x in a.dirs.split(",")])
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    (out / "e1-cok-sezon.json").write_text(json.dumps(r, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(json.dumps({k: v for k, v in r.items() if k != "per_season_K_tables"}, ensure_ascii=False, indent=1, default=str)[:4000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
