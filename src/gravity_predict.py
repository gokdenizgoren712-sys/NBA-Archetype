# -*- coding: utf-8 -*-
"""Listede olmayan oyuncular için Gravity TAHMİNİ (prototip/rapor; canlıya bağlı DEĞİL).

NBA.com GravityLeaders yalnız ~GP≥58 oyuncuları listeler (2025-26: 234). Burada o 234 oyuncuda iki sütunu
(AVGGRAVITYSCORE, AVGOFFBALLPERIMETERGRAVITYSCORE) takip/şut istatistiklerinden tahmin eden sade bir ridge modeli,
oyuncu-bazlı (out-of-fold) doğrulanır. Hedef = sezon-içi LİSTEDEKİLER arasındaki persantil (ham değer taşınmaz).
Varyantlar: A = hacim/tarz (isabet ve sonuç metriği YOK); B = A + atış isabeti; C = B + sonuç (TS, EFG, PTS/dk).
Canlı bileşik = 0.6·p(AVGGRAVITY) + 0.4·p(OFFBALL) (config/signatures.py Gravity ağırlıkları); eşik 0.86 (canlı percentile_threshold).
SINIRLAMA: listede olmayanlar farklı kitle (az maç/sakat); model yalnız listede olanlarda doğrulandı.
CLI: python -m src.gravity_predict [--season 2025-26] [--out docs/reports]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
for _p in (ROOT / "config",):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from signatures import COMPONENT_SIGNATURES as CS   # noqa: E402

T1, T2 = "AVGGRAVITYSCORE", "AVGOFFBALLPERIMETERGRAVITYSCORE"
W1, W2 = (CS["Gravity"]["metrics"][T1]["w"], CS["Gravity"]["metrics"][T2]["w"])
THR = float(CS["Gravity"]["percentile_threshold"])


def _per_min(d, c):
    if c not in d.columns or "MIN" not in d.columns:
        return pd.Series(np.nan, index=d.index)
    return pd.to_numeric(d[c], errors="coerce") / pd.to_numeric(d["MIN"], errors="coerce").replace(0, np.nan)


def features(d: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Üç varyant (A hacim/tarz, B +isabet, C +sonuç). Oran/dakika başına; persantil dönüşümü modelde."""
    A = pd.DataFrame(index=d.index)
    for c in ("FGA", "FG3A", "CATCH_SHOOT_FGA", "CATCH_SHOOT_FG3A", "PULL_UP_FGA", "PULL_UP_FG3A", "DRIVES", "TOUCHES",
              "POST_TOUCHES", "PAINT_TOUCHES", "PASSES_MADE", "POTENTIAL_AST", "FTA"):
        if c in d.columns:
            A[c.lower() + "_pm"] = _per_min(d, c)
    for c in ("USG_PCT", "PCT_FGA_3PT", "PCT_UAST_FGM", "PCT_UAST_3PM", "PNR_BH_POSS_PCT", "CUT_POSS_PCT", "AVG_SPEED_OFF",
              "AVG_DRIB_PER_TOUCH", "AVG_SEC_PER_TOUCH", "MIN"):
        if c in d.columns:
            A[c.lower()] = pd.to_numeric(d[c], errors="coerce")
    if "DIST_MILES_OFF" in d.columns:
        A["dist_off_pm"] = _per_min(d, "DIST_MILES_OFF")
    B = A.copy()
    for c in ("CATCH_SHOOT_FG3_PCT", "PULL_UP_FG3_PCT", "FG3_PCT", "FT_PCT"):
        if c in d.columns:
            B[c.lower()] = pd.to_numeric(d[c], errors="coerce")
    C = B.copy()
    for c in ("TS_PCT", "EFG_PCT"):
        if c in d.columns:
            C[c.lower()] = pd.to_numeric(d[c], errors="coerce")
    C["pts_pm"] = _per_min(d, "PTS")
    return {"A": A, "B": B, "C": C}


def _pct(s: pd.Series, ref: pd.Series) -> pd.Series:
    r = np.sort(ref.dropna().to_numpy(float))
    x = pd.to_numeric(s, errors="coerce").to_numpy(float)
    p = (np.searchsorted(r, x, "left") + np.searchsorted(r, x, "right")) / 2 / max(len(r), 1)
    return pd.Series(np.where(np.isnan(x), np.nan, p), index=s.index)


def _design(F: pd.DataFrame, ref_mask: np.ndarray) -> np.ndarray:
    """Özellikler: tüm havuz (582) persantili; eksik → 0.5. Hedef kitlesi (listedekiler) ref_mask ile ayrı, burada tüm havuz referans."""
    X = np.column_stack([_pct(F[c], F[c]).fillna(0.5).to_numpy() for c in F.columns])
    return X


def _ridge_cv(X, y, alphas=(0.3, 1, 3, 10, 30, 100)):
    from sklearn.linear_model import RidgeCV
    return RidgeCV(alphas=alphas)


def oof_predict(X: np.ndarray, y: np.ndarray, seeds=(0, 1, 2, 3, 4), k=5):
    from sklearn.model_selection import KFold
    n = len(y)
    acc = np.zeros(n); cnt = np.zeros(n)
    for sd in seeds:
        for tr, te in KFold(k, shuffle=True, random_state=sd).split(X):
            m = _ridge_cv(X, y).fit(X[tr], y[tr])
            acc[te] += m.predict(X[te]); cnt[te] += 1
    return acc / np.maximum(cnt, 1)


def p_pass(pred, sd: float, thr: float = THR):
    """P(gerçek bileşik ≥ eşik | tahmin) — artık ~N(0, sd) varsayımı."""
    from math import erf, sqrt
    pred = np.asarray(pred, float)
    return 0.5 * (1 + np.vectorize(erf)((pred - thr) / (sd * sqrt(2))))


def fit_A(d: pd.DataFrame) -> dict:
    """Varyant A modeli: listedeki oyuncularda iki hedef; döner: modeller, özellik adları, OOF artık SD'si (bileşik)."""
    listed = d[T1].notna().to_numpy()
    F = features(d)["A"]
    X_all = _design(F, listed); X = X_all[listed]
    y1 = _pct(d.loc[listed, T1], d.loc[listed, T1]).to_numpy(); y2 = _pct(d.loc[listed, T2], d.loc[listed, T2]).to_numpy()
    comp = W1 * y1 + W2 * y2
    oof = W1 * oof_predict(X, y1) + W2 * oof_predict(X, y2)
    return {"m1": _ridge_cv(X, y1).fit(X, y1), "m2": _ridge_cv(X, y2).fit(X, y2), "cols": list(F.columns),
            "sd": float((oof - comp).std()), "oof": oof, "actual": comp, "listed_idx": np.where(listed)[0]}


def predict_A(d_new: pd.DataFrame, trained: dict) -> np.ndarray:
    """Eğitilmiş modeli başka bir sezona uygula: özellik persantilleri YENİ sezonun kendi havuzunda; eksik özellik → 0.5."""
    F = features(d_new)["A"]
    X = np.column_stack([(_pct(F[c], F[c]).fillna(0.5).to_numpy() if c in F.columns else np.full(len(d_new), 0.5)) for c in trained["cols"]])
    return np.clip(W1 * trained["m1"].predict(X) + W2 * trained["m2"].predict(X), 0.0, 1.0)


def external_check(d_train: pd.DataFrame, d_new: pd.DataFrame, min_mpg: float = 0.0) -> dict:
    """2025-26'da eğitilmiş modeli başka sezonun LİSTELENEN oyuncularında sına (gerçek dış sınama)."""
    tr = fit_A(d_train)
    listed = d_new[T1].notna().to_numpy()
    if listed.sum() < 30:
        return {"state": "too_few_listed", "n_listed": int(listed.sum())}
    pred = predict_A(d_new, tr)
    a = W1 * _pct(d_new.loc[listed, T1], d_new.loc[listed, T1]) + W2 * _pct(d_new.loc[listed, T2], d_new.loc[listed, T2])
    a = a.to_numpy(); pr = pred[listed]
    err = pr - a; P = p_pass(pr, tr["sd"]); real = a >= THR
    hi = P >= 0.80
    return {"state": "ok", "n_listed": int(listed.sum()), "pearson": round(float(np.corrcoef(pr, a)[0, 1]), 3),
            "median_abs_pct_err": round(float(np.median(np.abs(err))), 3), "resid_sd": round(float(err.std()), 3),
            "train_oof_sd": round(tr["sd"], 3), "actual_pass_n": int(real.sum()),
            "p80": {"n": int(hi.sum()), "actually_pass": int(real[hi].sum()), "share": None if not hi.any() else round(float(real[hi].mean()), 3)},
            "rank_based": {"precision": round(float(real[np.argsort(-pr)[:int(real.sum())]].mean()), 3) if real.any() else None}}


def run(season: str = "2025-26", live_dir: Path | None = None) -> dict:
    d = pd.read_parquet(ROOT / "data" / f"{season}__merged_bref.parquet").reset_index(drop=True)
    ps = pd.read_parquet(ROOT / "data" / f"{season}__player_scores.parquet")
    d = d.merge(ps[["PLAYER_ID", "score_Gravity", "score_3-and-D"]], on="PLAYER_ID", how="left") if "score_Gravity" not in d.columns else d
    listed = d[T1].notna().to_numpy()
    n_l = int(listed.sum())
    p1 = _pct(d.loc[listed, T1], d.loc[listed, T1]); p2 = _pct(d.loc[listed, T2], d.loc[listed, T2])
    comp = W1 * p1 + W2 * p2
    res: dict = {"season": season, "n_listed": n_l, "n_pool": int(len(d)), "threshold": THR, "weights": [W1, W2],
                 "target_vs_live_score_corr": round(float(np.corrcoef(comp, d.loc[listed, "score_Gravity"])[0, 1]), 3),
                 "variants": {}}
    feats = features(d)
    thr_pass = d.loc[listed, "score_Gravity"].to_numpy() >= THR            # canlı skorun eşiği
    res["actual_pass_n"] = int(thr_pass.sum())
    names = d.loc[listed, "PLAYER_NAME"].to_numpy()
    dd = d.loc[listed].reset_index(drop=True)
    preds_all = {}
    for v, F in feats.items():
        X_all = _design(F, listed)
        X = X_all[listed]
        out = {"n_features": X.shape[1], "targets": {}}
        oof = {}
        for tname, y in (("AVGGRAVITYSCORE", p1.to_numpy()), ("OFFBALL", p2.to_numpy())):
            o = oof_predict(X, y)
            oof[tname] = o
            err = o - y
            top = y >= np.quantile(y, 0.8)
            out["targets"][tname] = {"pearson": round(float(np.corrcoef(o, y)[0, 1]), 3),
                                     "spearman": round(float(pd.Series(o).corr(pd.Series(y), method="spearman")), 3),
                                     "median_abs_pct_err": round(float(np.median(np.abs(err))), 3),
                                     "resid_sd": round(float(err.std()), 3),
                                     "top20_mean_err": round(float(err[top].mean()), 3),
                                     "calib_slope": round(float(np.polyfit(o, y, 1)[0]), 3)}
        pc = W1 * oof["AVGGRAVITYSCORE"] + W2 * oof["OFFBALL"]
        pc_pct = _pct(pd.Series(pc), pd.Series(pc))
        # kıyas: gerçek bileşik de listedekiler arasında yeniden persantile çevrilir (canlı skor yaklaşık ona eşit)
        errc = pc - comp.to_numpy()
        pred_pass = pc >= THR
        fp = np.where(pred_pass & ~thr_pass)[0]; fn = np.where(~pred_pass & thr_pass)[0]
        out["composite"] = {"pearson": round(float(np.corrcoef(pc, comp)[0, 1]), 3),
                            "median_abs_pct_err": round(float(np.median(np.abs(errc))), 3),
                            "resid_sd": round(float(errc.std()), 3),
                            "pass_accuracy": round(float(((pred_pass == thr_pass)).mean()), 3),
                            "pass_precision": round(float(thr_pass[pred_pass].mean()), 3) if pred_pass.any() else None,
                            "pass_recall": round(float(pred_pass[thr_pass].mean()), 3) if thr_pass.any() else None,
                            "false_positive": [str(names[i]) for i in fp][:12], "false_negative": [str(names[i]) for i in fn][:12],
                            "n_pred_pass": int(pred_pass.sum())}
        # sıra-tabanlı eşik: tahminde en üstteki N (N = gerçekte geçen sayı) → regresyon-ortalamaya-çekilme (üst uç sıkışması) etkisini ayırır
        rk = np.argsort(-pc)[:int(thr_pass.sum())]
        rp = np.zeros(len(pc), bool); rp[rk] = True
        out["composite"]["rank_based"] = {"precision": round(float(thr_pass[rp].mean()), 3), "recall": round(float(rp[thr_pass].mean()), 3),
                                          "false_positive": [str(names[i]) for i in np.where(rp & ~thr_pass)[0]][:12],
                                          "false_negative": [str(names[i]) for i in np.where(~rp & thr_pass)[0]][:12]}
        a3 = pd.to_numeric(dd["score_3-and-D"], errors="coerce").to_numpy()
        out["corr_with_3and_D"] = {"actual_gravity": round(float(np.corrcoef(comp, a3)[0, 1]), 3), "predicted_oof": round(float(np.corrcoef(pc, a3)[0, 1]), 3)}
        # tüm listelenmeyenlere son model (tüm 234 ile) + belirsizlik
        mod = {}
        for tname, y in (("AVGGRAVITYSCORE", p1.to_numpy()), ("OFFBALL", p2.to_numpy())):
            mod[tname] = _ridge_cv(X, y).fit(X, y)
        Pall = W1 * mod["AVGGRAVITYSCORE"].predict(X_all) + W2 * mod["OFFBALL"].predict(X_all)
        out["_pred_all"] = Pall
        out["_sd"] = float(errc.std())
        preds_all[v] = out
        res["variants"][v] = {k: x for k, x in out.items() if not k.startswith("_")}
    # örnek oyuncular
    want = ["Stephen Curry", "Anthony Davis", "Trae Young", "Darius Garland", "Jayson Tatum", "Kevin Durant", "Jalen Brunson"]
    ex = {}
    for nm in want:
        i = d.index[d["PLAYER_NAME"].str.lower() == nm.lower()]
        if len(i) == 0:
            continue
        i = i[0]
        row = {"listed": bool(listed[i]), "GP": None if pd.isna(d.loc[i, "GP"]) else int(d.loc[i, "GP"])}
        if listed[i]:
            row["actual_composite_pct"] = round(float(comp[listed.cumsum()[i] - 1]) if False else float(comp.reset_index(drop=True)[int(listed[:i + 1].sum()) - 1]), 3)
            row["live_score_Gravity"] = round(float(d.loc[i, "score_Gravity"]), 3)
        for v in ("A", "B", "C"):
            pcv = float(preds_all[v]["_pred_all"][i]); sd = preds_all[v]["_sd"]
            row[v] = {"pred": round(pcv, 3), "interval90": [round(max(0.0, pcv - 1.645 * sd), 3), round(min(1.0, pcv + 1.645 * sd), 3)],
                      "p_pass": round(float(1 - __import__("math").erf((THR - pcv) / (sd * 2 ** 0.5)) / 2 - 0.5), 3)}
        ex[nm] = row
    res["examples"] = ex
    # listelenmeyen oyuncu sayısı ve geçme tahmini (A, C)
    res["unlisted"] = {"n": int((~listed).sum()),
                       "median_gp": float(pd.to_numeric(d.loc[~listed, "GP"], errors="coerce").median()),
                       "median_mpg": float(pd.to_numeric(d.loc[~listed, "MIN"], errors="coerce").median()),
                       "listed_median_mpg": float(pd.to_numeric(d.loc[listed, "MIN"], errors="coerce").median()),
                       "pred_pass_n": {v: int((preds_all[v]["_pred_all"][~listed] >= THR).sum()) for v in "ABC"}}
    res["limitations"] = ["Hedef sezon-içi listedekiler arasındaki persantil; listede olmayanlar (az maç/sakat/düşük dakika) farklı kitle, model orada doğrulanmadı.",
                          "Model ridge (tek sezon, n=234); belirsizlik OOF artık SD'sinden (normal varsayım).",
                          "Üst uç yanlılığı: tahminler ortalamaya çekilir (üst %20'de ortalama hata negatif); mutlak eşikte duyarlılık düşer, sıra-tabanlı eşik bunu ayırır.",
                          "3-and-D ile korelasyon: gerçek Gravity r≈0.55, tahmin r≈0.57–0.60; eski proxy r=0.865 idi, yani tahmin 3-and-D'den bağımsız değil ama o ölçüde örtüşmüyor; yine de tahmin gerçekten biraz daha 3-and-D'ye benziyor (özellikle B/C: isabet ve sonuç metrikleri)."]
    return res


def to_markdown(r: dict) -> str:
    L = [f"# Gravity tahmini — {r['season']} (prototip, canlıya bağlı değil)", "",
         f"Listede {r['n_listed']}/{r['n_pool']} oyuncu; hedef = listedekiler arası persantil; canlı bileşik 0.6·AVGGRAVITY + 0.4·OFFBALL (hedef ile canlı score_Gravity korelasyonu {r['target_vs_live_score_corr']}); eşik {r['threshold']} (gerçekte geçen {r['actual_pass_n']} oyuncu).", "",
         "## Doğrulama (oyuncu bazlı out-of-fold, 5-katlı ×5 tohum)", "",
         "| Varyant | Hedef | Pearson | Spearman | Medyan |persantil hata| | Artık SD | Üst %20 ort. hata | Kalibrasyon eğimi |", "|---|---|--:|--:|--:|--:|--:|--:|"]
    for v, o in r["variants"].items():
        for t, m in o["targets"].items():
            L.append(f"| {v} ({o['n_features']} özellik) | {t} | {m['pearson']} | {m['spearman']} | {m['median_abs_pct_err']} | {m['resid_sd']} | {m['top20_mean_err']} | {m['calib_slope']} |")
    L += ["", "### Bileşik ve eşik (canlı Gravity eşiği)", "", "| Varyant | Pearson | Medyan hata | Artık SD | Eşik doğruluğu | Kesinlik (precision) | Duyarlılık (recall) | Tahmin geçen | 3-and-D ile r (gerçek / tahmin) |", "|---|--:|--:|--:|--:|--:|--:|--:|---|"]
    for v, o in r["variants"].items():
        c = o["composite"]
        L.append(f"| {v} | {c['pearson']} | {c['median_abs_pct_err']} | {c['resid_sd']} | {c['pass_accuracy']} | {c['pass_precision']} | {c['pass_recall']} | {c['n_pred_pass']} | {o['corr_with_3and_D']['actual_gravity']} / {o['corr_with_3and_D']['predicted_oof']} |")
    L += ["", "Yanlış pozitif / negatif (eşik 0.86):", ""]
    for v, o in r["variants"].items():
        c = o["composite"]
        L.append(f"- **{v}** (mutlak eşik): FP {c['false_positive']}; FN {c['false_negative']}")
        rb = c["rank_based"]
        L.append(f"- **{v}** (sıra-tabanlı: tahminde en üst {r['actual_pass_n']}): kesinlik {rb['precision']}, duyarlılık {rb['recall']}; FP {rb['false_positive']}; FN {rb['false_negative']}")
    L += ["", "## Örnek oyuncular (A/B/C tahmini, %90 aralık, eşiği geçme olasılığı)", "", "| Oyuncu | Listede | GP | Gerçek (varsa) | A | B | C |", "|---|---|--:|---|---|---|---|"]
    for n, e in r["examples"].items():
        f = lambda v: f"{e[v]['pred']} [{e[v]['interval90'][0]}–{e[v]['interval90'][1]}] P={e[v]['p_pass']}"   # noqa: E731
        L.append(f"| {n} | {'evet' if e['listed'] else 'hayır'} | {e['GP']} | {e.get('actual_composite_pct', '—')} | {f('A')} | {f('B')} | {f('C')} |")
    u = r["unlisted"]
    L += ["", f"Listede olmayan {u['n']} oyuncu: medyan GP {u['median_gp']}, medyan dakika {u['median_mpg']} (listedekilerde {u['listed_median_mpg']}). Modele göre eşiği geçecek tahmin sayısı A/B/C: {u['pred_pass_n']}.", "",
          "## Sınırlamalar", ""] + [f"- {x}" for x in r["limitations"]]
    return "\n".join(L) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--season", default="2025-26")
    ap.add_argument("--out", default=str(ROOT / "docs" / "reports"))
    a = ap.parse_args()
    r = run(a.season)
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    (out / f"gravity-tahmin-{a.season}.json").write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / f"gravity-tahmin-{a.season}.md").write_text(to_markdown(r), encoding="utf-8")
    print(to_markdown(r))
    return 0


if __name__ == "__main__":
    sys.exit(main())
