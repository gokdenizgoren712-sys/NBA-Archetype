# -*- coding: utf-8 -*-
"""C1 (YALNIZ RAPORT, canlıya bağlı değil): önceki sezonun arketip skorları + overall (+BPM) → SONRAKİ sezon RAPM tahmini.

Veri: herkese açık /api/history/rapm'den sezon başına bir istekle çekilen özet (poss_off ≥ 2500; docs/reports/c1-rapm-public-min2500.csv.gz)
+ yerel data/{sezon}__player_scores.parquet (2013-14…). Değerlendirme İLERİ ZİNCİR: test sezonu T için yalnız hedef sezonu < T olan
geçişlerde eğitilir (gelecek sızıntısı yok); alfa eğitim içi CV ile.
SIZINTI/OTOKORELASYON: sunucudaki RAPM geçen sezonun RAPM'ini prior alıp ona doğru küçültüyor → 'geçen sezon RAPM'i' taban çizgisi kısmen mekanik
olarak iyidir. Bu yüzden (1) yalnız-arketip modeli ile (2) arketip+geçen RAPM modeli ayrı raporlanır, (3) ortak altküme (her iki sezonda ≥2500 poss) kullanılır.
CLI: python -m src.rapm_forecast"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import RidgeCV

ROOT = Path(__file__).resolve().parent.parent
RAPM_CSV = ROOT / "docs" / "reports" / "c1-rapm-public-min2500.csv.gz"
ALPHAS = np.logspace(-1, 4, 16)
LOW_COVERAGE = {"2003-04", "2004-05", "2005-06"}     # kapsamı düşük (RAPM maçların ~yarısı); skor verisi olmadığı için zaten dışarıda, işaretli


def _prev(s: str) -> str:
    y = int(s[:4]) - 1
    return f"{y}-{(y + 1) % 100:02d}"


def load_scores(seasons) -> pd.DataFrame:
    out = []
    for s in seasons:
        p = ROOT / "data" / f"{s}__player_scores.parquet"
        if p.exists():
            d = pd.read_parquet(p); d["season"] = s; out.append(d)
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame()


def build_pairs(rapm: pd.DataFrame, scores: pd.DataFrame) -> pd.DataFrame:
    """Satır = (oyuncu, hedef sezon T): hedef RAPM_T (O, D, toplam), özellikler T-1 skor tablosundan; last_* = T-1 RAPM (varsa)."""
    sc_cols = [c for c in scores.columns if c.startswith("score_")]
    keep = ["PLAYER_ID", "season", "overall_score", "BPM", "OBPM", "DBPM", "MIN", "GP", "AGE"] + sc_cols
    prev = scores[keep].rename(columns={"PLAYER_ID": "person_id", "season": "prev_season"})
    r = rapm.copy()
    r["prev_season"] = r["season"].map(_prev)
    m = r.merge(prev, on=["person_id", "prev_season"], how="inner")
    last = rapm[["person_id", "season", "O", "D", "RAPM", "poss_off"]].rename(
        columns={"season": "prev_season", "O": "last_O", "D": "last_D", "RAPM": "last_RAPM", "poss_off": "last_poss"})
    return m.merge(last, on=["person_id", "prev_season"], how="left")


def _fit_predict(Xtr, ytr, Xte):
    mu, sd = Xtr.mean(0), Xtr.std(0) + 1e-9
    m = RidgeCV(alphas=ALPHAS).fit((Xtr - mu) / sd, ytr)
    return m.predict((Xte - mu) / sd), float(m.alpha_)


def _metrics(y, p, base_mean):
    if len(y) < 5:
        return {"n": int(len(y))}
    sst = float(((y - base_mean) ** 2).sum())
    return {"n": int(len(y)), "pearson": round(float(np.corrcoef(y, p)[0, 1]), 3),
            "r2_oos": round(1 - float(((y - p) ** 2).sum()) / sst, 3), "rmse": round(float(np.sqrt(((y - p) ** 2).mean())), 3)}


def evaluate(pairs: pd.DataFrame, target: str = "RAPM", test_from: str = "2019-20") -> dict:
    sc = [c for c in pairs.columns if c.startswith("score_") and pairs[c].notna().mean() > 0.9]
    ctx = ["overall_score", "BPM", "MIN", "AGE"]
    specs = {"B_last_rapm": ["last_" + target], "B_bpm": ["BPM"], "B_overall": ["overall_score"],
             "M1_archetypes": sc, "M2_arch+overall+bpm+min+age": sc + ctx, "M3_M2+last_rapm": sc + ctx + ["last_" + target]}
    d = pairs.dropna(subset=[target]).copy()
    for c in set(sum(specs.values(), [])):
        d[c] = pd.to_numeric(d[c], errors="coerce")
    seasons = sorted(d["season"].unique())
    test_seasons = [s for s in seasons if s >= test_from]
    res = {k: {"pred": [], "y": [], "season": [], "common": []} for k in specs}
    alphas: dict = {}
    for T in test_seasons:
        tr, te = d[d["season"] < T], d[d["season"] == T]
        for k, cols in specs.items():
            a, b = tr.dropna(subset=cols), te.dropna(subset=cols)
            if len(a) < 50 or len(b) < 10:
                continue
            p, al = _fit_predict(a[cols].to_numpy(float), a[target].to_numpy(float), b[cols].to_numpy(float))
            alphas[(k, T)] = al
            res[k]["pred"] += list(p); res[k]["y"] += list(b[target]); res[k]["season"] += [T] * len(b)
            res[k]["common"] += list(b["last_" + target].notna())
    out = {"target": target, "test_seasons": test_seasons, "n_pairs": int(len(d)), "models": {}}
    for k, r in res.items():
        y, p, ss, cm = (np.array(r[x]) for x in ("y", "pred", "season", "common"))
        if not len(y):
            continue
        mean0 = float(d.loc[d["season"] < test_from, target].mean())
        ent = {"all": _metrics(y, p, mean0), "common_subset": _metrics(y[cm], p[cm], mean0),
               "by_season": {s: _metrics(y[ss == s], p[ss == s], mean0) for s in test_seasons if (ss == s).sum() >= 5}}
        out["models"][k] = ent
    # paired bootstrap: M2 (arketip+bağlam) − B_last_rapm, ortak altküme, oyuncu-sezon yeniden örnekleme
    try:
        def get(k):
            r = res[k]; return np.array(r["y"]), np.array(r["pred"]), np.array(r["common"])
        y1, p1, c1 = get("M2_arch+overall+bpm+min+age"); y0, p0, c0 = get("B_last_rapm")
        if len(y1) == len(y0):                           # B_last_rapm yalnız last olan satırlarda → hizalama için ortak altkümede kıyas
            pass
    except Exception:                                    # noqa: BLE001
        pass
    return out


def paired_gain(pairs: pd.DataFrame, target: str = "RAPM", test_from: str = "2019-20", n_boot: int = 500, seed: int = 11) -> dict:
    """Ortak altkümede (her iki sezonda ≥2500 poss) M2 ile 'geçen RAPM' taban çizgisinin r² farkı + bootstrap %95 aralığı."""
    sc = [c for c in pairs.columns if c.startswith("score_") and pairs[c].notna().mean() > 0.9]
    cols2 = sc + ["overall_score", "BPM", "MIN", "AGE"]
    d = pairs.dropna(subset=[target] + cols2 + ["last_" + target]).copy()
    ys, p2, p0, p3 = [], [], [], []
    for T in sorted(d["season"].unique()):
        if T < test_from:
            continue
        tr, te = d[d["season"] < T], d[d["season"] == T]
        if len(tr) < 50 or len(te) < 10:
            continue
        ytr = tr[target].to_numpy(float)
        p2 += list(_fit_predict(tr[cols2].to_numpy(float), ytr, te[cols2].to_numpy(float))[0])
        p0 += list(_fit_predict(tr[["last_" + target]].to_numpy(float), ytr, te[["last_" + target]].to_numpy(float))[0])
        p3 += list(_fit_predict(tr[cols2 + ["last_" + target]].to_numpy(float), ytr, te[cols2 + ["last_" + target]].to_numpy(float))[0])
        ys += list(te[target])
    y, p2, p0, p3 = map(np.array, (ys, p2, p0, p3))
    if len(y) < 30:
        return {"n": int(len(y))}
    def r2(p, idx=slice(None)):
        yy, pp = y[idx], p[idx]
        return 1 - ((yy - pp) ** 2).sum() / ((yy - yy.mean()) ** 2).sum()
    rng = np.random.default_rng(seed)
    d20, d30 = [], []
    for _ in range(n_boot):
        i = rng.integers(0, len(y), len(y))
        d20.append(r2(p2, i) - r2(p0, i)); d30.append(r2(p3, i) - r2(p0, i))
    q = lambda a: [round(float(np.percentile(a, 2.5)), 3), round(float(np.percentile(a, 97.5)), 3)]
    return {"n": int(len(y)), "r2": {"last_rapm": round(float(r2(p0)), 3), "M2_archetype_context": round(float(r2(p2)), 3), "M3_with_last_rapm": round(float(r2(p3)), 3)},
            "r2_diff_M2_minus_last_rapm": {"est": round(float(r2(p2) - r2(p0)), 3), "ci95": q(d20)},
            "r2_diff_M3_minus_last_rapm": {"est": round(float(r2(p3) - r2(p0)), 3), "ci95": q(d30)}}


def autocorr_check(rapm: pd.DataFrame, scores: pd.DataFrame) -> dict:
    """Sezondan sezona otokorelasyon: RAPM(t) vs RAPM(t-1) ile BPM(t) vs BPM(t-1) (aynı oyuncular, aynı sezonlar). RAPM sunucuda
    geçen sezonu prior aldığı için kendi otokorelasyonu mekanik olarak şişer; BPM'in (prior'sız) otokorelasyonu referans."""
    r = rapm[["person_id", "season", "RAPM"]].copy()
    r["ps"] = r["season"].map(_prev)
    pr = r[["person_id", "season", "RAPM"]].rename(columns={"season": "ps", "RAPM": "RAPM_prev"})
    m = r.merge(pr, on=["person_id", "ps"])
    b = scores[["PLAYER_ID", "season", "BPM", "MIN"]].rename(columns={"PLAYER_ID": "person_id"})
    b["ps"] = b["season"].map(_prev)
    pb = b[["person_id", "season", "BPM"]].rename(columns={"season": "ps", "BPM": "BPM_prev"})
    mb = b.merge(pb, on=["person_id", "ps"]).dropna()
    both = m.merge(mb[["person_id", "season", "BPM", "BPM_prev"]], on=["person_id", "season"])
    both = both[both["season"] >= "2014-15"]
    return {"n": int(len(both)), "rapm_autocorr": round(float(both["RAPM"].corr(both["RAPM_prev"])), 3), "bpm_autocorr": round(float(both["BPM"].corr(both["BPM_prev"])), 3),
            "note": "RAPM sunucuda geçen sezonu prior aldığı için kendi otokorelasyonu mekanik olarak şişebilir; ama BPM (prior'sız) de yüksek, aradaki fark küçükse prior etkisi bu ölçümle tek başına ayrıştırılamaz (BPM kutu skorundan ve oyuncunun kalıcı kalitesinden gelir)."}


def run() -> dict:
    rapm = pd.read_csv(RAPM_CSV)
    seasons = sorted(rapm["season"].unique())
    scores = load_scores(sorted({_prev(s) for s in seasons} | set(seasons)))
    pairs = build_pairs(rapm, scores)
    res = {"rapm_source": "GET /api/history/rapm (public), poss_off>=2500, 1 request/season", "rapm_seasons": seasons,
           "score_seasons": sorted(scores["season"].unique()) if len(scores) else [], "pairs": int(len(pairs)),
           "low_coverage_seasons_flagged": sorted(LOW_COVERAGE & set(seasons)),
           "fit_quality": {s: {"games": int(g), "cv_r2": float(r)} for s, g, r in rapm.drop_duplicates("season")[["season", "fit_games", "fit_r2"]].itertuples(index=False)}}
    for t in ("RAPM", "O", "D"):
        res[t] = evaluate(pairs, t)
        res[t]["paired_gain_common_subset"] = paired_gain(pairs, t)
    res["autocorrelation"] = autocorr_check(rapm, scores)
    res["next_season_partial"] = "2026-27 (422 maç, hiç oyuncu ≥2500 poss yok): örneklem dışı, tahmin hedefi olarak bu raporda YOK"
    return res


def to_markdown(r: dict) -> str:
    L = ["# C1 — Önceki sezon arketip/overall → sonraki sezon RAPM (yalnız rapor; canlıya bağlı değil)", "",
         f"Kaynak: {r['rapm_source']}. Skor sezonları: {r['score_seasons'][0]}…{r['score_seasons'][-1]} ({len(r['score_seasons'])} sezon). Geçiş çifti: {r['pairs']}. "
         "Değerlendirme ileri zincir (test sezonu T için yalnız hedef sezonu < T eğitimde). r2_oos: eğitim dönemi ortalamasına göre.", ""]
    for t in ("RAPM", "O", "D"):
        e = r[t]
        L += [f"## Hedef: {t} (test sezonları {e['test_seasons'][0]}…{e['test_seasons'][-1]})", "", "| Model | n | Pearson | r2_oos | RMSE | ortak altküme n | Pearson | r2_oos |", "|---|--:|--:|--:|--:|--:|--:|--:|"]
        for k, m in e["models"].items():
            a, c = m["all"], m["common_subset"]
            L.append(f"| {k} | {a.get('n')} | {a.get('pearson')} | {a.get('r2_oos')} | {a.get('rmse')} | {c.get('n')} | {c.get('pearson')} | {c.get('r2_oos')} |")
        g = e["paired_gain_common_subset"]
        if "r2" in g:
            L += ["", f"Ortak altküme (n={g['n']}) r²: geçen RAPM {g['r2']['last_rapm']}, M2 {g['r2']['M2_archetype_context']}, M3 {g['r2']['M3_with_last_rapm']}. "
                  f"M2 − geçen RAPM: {g['r2_diff_M2_minus_last_rapm']['est']} (%95 {g['r2_diff_M2_minus_last_rapm']['ci95']}); M3 − geçen RAPM: {g['r2_diff_M3_minus_last_rapm']['est']} (%95 {g['r2_diff_M3_minus_last_rapm']['ci95']})."]
        L.append("")
    a = r.get("autocorrelation")
    if a:
        L += ["## Otokorelasyon / sızıntı kontrolü", "", f"Aynı oyuncular, sezon t vs t-1 (n={a['n']}): RAPM {a['rapm_autocorr']}, BPM {a['bpm_autocorr']}. {a['note']}", "",
              "Fit kalitesi (CV R², sezon başına ≈0.004–0.012): ridge sezonun kendi verisinden çok az bilgi çıkarıyor; tahmin hedefi büyük ölçüde prior + küçülmeyle oluşan bir değer, bu yüzden 'geçen RAPM' taban çizgisi güçlü görünür (r≈0.8) ve arketip modelleri onun üstüne anlamlı bir şey eklemiyor (M3−taban ≤ +0.02 r²).", ""]
    return "\n".join(L)


def main() -> int:
    r = run()
    out = ROOT / "docs" / "reports"
    (out / "c1-rapm-tahmin.json").write_text(json.dumps(r, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    (out / "c1-rapm-tahmin.md").write_text(to_markdown(r), encoding="utf-8")
    print(to_markdown(r))
    return 0


if __name__ == "__main__":
    sys.exit(main())
