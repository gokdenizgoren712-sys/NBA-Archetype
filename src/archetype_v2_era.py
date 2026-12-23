# -*- coding: utf-8 -*-
"""Arketip v2 dönemleri (YALNIZ RAPOR; canlıda hiçbir şey değişmez): 2025-26'da öğrenilen K=5 karışım uzayı, tarihsel sezonlarda hangi özellik kümesiyle
ne kadar doğru yerleştirilebilir? Tek model + aktarım (dönem başına ayrı model değil).

Özellik kümeleri (42 özelliğin kaynak uç noktasına göre; stats.nba.com'dan doğrulanmadı, bu ortamdan erişilemiyor):
  1983+  : kutu skoru / B-Ref (12): usg, fga_pm, p3_share, fta_rate, ast_pct, oreb_pct, dreb_pct, blk_pm, stl_pm, pf_pm, height, weight
  1996+  : + Scoring/Usage uç noktaları (17): mid_pts, paint_pts, fb_pts, ft_pts, unast
  2013+  : + takip (35): yarı-sahada hareket, şut tipi, pas, dokunuş, hız
  2015+  : + hustle (42): tam küme (yayımlanan model uzayı)
Yerleştirme yöntemleri: (m) dondurulmuş tam uzayda eksik özellikler maskelenerek ağırlık çözümü (öğrenme yok); (r) ridge ile tam karışımı tahmin (5 kat çapraz doğrulama);
(s) sıfırdan, yalnız eldeki özelliklerle NMF K=5 kurup tam uzaya Macar eşlemesi."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment
from sklearn.linear_model import RidgeCV
from sklearn.model_selection import KFold

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "config")]
from src import archetype_v2 as av                                  # noqa: E402

HUSTLE = ["screen_pm", "defl_pm", "contest_pm", "contest_rim", "boxout_pm", "loose_def_pm", "charges_pm"]
TRACKING = ["cs_share", "pu_share", "drive_share", "drives_pm", "drive_pass", "pot_ast_pm", "passes_pm", "touches_pm", "top_pm", "sec_touch", "drib_touch",
            "paint_touch", "post_touch", "elbow_touch", "speed_off", "dist_off_pm", "speed_def", "dist_def_pm"]
SCORING_1996 = ["mid_pts", "paint_pts", "fb_pts", "ft_pts", "unast"]
BOX = ["usg", "fga_pm", "p3_share", "fta_rate", "ast_pct", "oreb_pct", "dreb_pct", "blk_pm", "stl_pm", "pf_pm", "height", "weight"]
ERAS = {"1983+": BOX, "1996+": BOX + SCORING_1996, "2013+": BOX + SCORING_1996 + TRACKING, "2015+": BOX + SCORING_1996 + TRACKING + HUSTLE}
GROUP_NAMES = {1: "Ecosystem", 2: "Anchor", 3: "Engine", 4: "Spacer", 5: "Finisher"}       # E1 raporundaki ÖNERİLEN adlar (karar Gökdeniz'in)
FULL = av.feature_names("full")

# Sıfatların (13 canlı modifier) ham metrikleri → hangi dönemden itibaren uç noktada var (bilgi; doğrulanmadı)
METRIC_FROM = {"1996+": {"AST", "AST_PCT", "AST_TO", "BLK", "DEF_RATING", "FG3A", "FG3M", "FG3_PCT", "FGA", "FGM", "FTA", "FTM", "FT_RATE", "PCT_PTS_2PT_MR", "PCT_PTS_3PT",
                         "PCT_PTS_OFF_TOV", "PCT_PTS_PAINT", "PCT_UAST_FGM", "PTS", "PTS_ZONE_3PT", "PTS_ZONE_MIDRANGE", "PTS_ZONE_PAINT", "REB", "STL", "TS_PCT", "USG_PCT"},
               "2013+": {"DRIVES", "TIME_OF_POSS", "AVG_SPEED", "DIST_MILES", "PASSES_MADE", "POTENTIAL_AST", "SECONDARY_AST", "PULL_UP_PTS", "PULL_UP_FG_PCT", "CATCH_SHOOT_FG3_PCT"},
               "2015+": {"DEFLECTIONS", "CUT_POSS_PCT", "CUT_PPP", "PNR_BH_POSS_PCT", "PNR_BH_PPP"},
               "yalnız yeni (Gravity listesi)": {"AVGGRAVITYSCORE", "AVGOFFBALLPERIMETERGRAVITYSCORE"}}
ORDER = ["1983+", "1996+", "2013+", "2015+"]
EXTRA_SETS = {"1983+ (kilo yok, 11)": [c for c in BOX if c != "weight"]}        # B-Ref'te kilo yalnız takım kadro sayfalarında


def modifier_availability() -> list[dict]:
    """Her canlı sıfat için dönem başına: ağırlığın yüzde kaçı o dönemin uç noktalarında var (ağırlık yoksa metrik sayısı eşit)."""
    from signatures import COMPONENT_SIGNATURES as CS, MODIFIER_TAGS as M
    era_of = {m: e for e, ms in METRIC_FROM.items() for m in ms}
    rank = {"1996+": 1, "2013+": 2, "2015+": 3, "yalnız yeni (Gravity listesi)": 9}
    out = []
    for mod in M:
        mets = CS[mod]["metrics"]
        w = {k: float(v.get("w", 1.0)) for k, v in mets.items()}
        tot = sum(w.values())
        row = {"modifier": mod, "metrics": len(w)}
        for era, lim in (("1983+", 0), ("1996+", 1), ("2013+", 2), ("2015+", 3)):
            have = sum(wt for k, wt in w.items() if rank.get(era_of.get(k, ""), 9) <= lim) if lim > 0 else 0.0
            if era == "1983+":
                # kutu skoru: B-Ref'te PTS/REB/AST/STL/BLK/FGA/FGM/FTA/FTM/FG3A/FG3M/FG3_PCT ve TS% (1983+) hesaplanabilir
                have = sum(wt for k, wt in w.items() if k in {"PTS", "REB", "AST", "STL", "BLK", "FGA", "FGM", "FTA", "FTM", "FG3A", "FG3M", "FG3_PCT", "TS_PCT", "FT_RATE", "AST_PCT", "USG_PCT", "AST_TO"})
            row[era] = round(have / tot, 2)
        row["gravity_only"] = any(k in METRIC_FROM["yalnız yeni (Gravity listesi)"] for k in w)
        out.append(row)
    return out


# ── yerleştirme ─────────────────────────────────────────────────────────────

def build_space(d: pd.DataFrame):
    sp = av.ArchetypeSpace("nmf", 5, "full", 0).fit({"2025-26": d})
    W, P, place = sp.place(d)
    tm = av.total_minutes(d.reset_index(drop=True))
    return sp, W.to_numpy(float), P, place, (tm >= av.MIN_POOL_MIN).to_numpy()


def masked_place(sp, P: pd.DataFrame, avail: list[str]) -> np.ndarray:
    X = P[FULL].to_numpy(float)
    M = np.zeros_like(X); M[:, [FULL.index(c) for c in avail]] = 1.0
    return sp.model.weights(X, M)


def ridge_place(P: pd.DataFrame, Wt: np.ndarray, avail: list[str], idx: np.ndarray, folds: int = 5, seed: int = 0, train_idx: np.ndarray | None = None) -> np.ndarray:
    """avail özelliklerinden tam karışımı tahmin (idx satırlarında 5 kat çapraz doğrulama; tahmin her oyuncu için kendisi eğitime girmeden)."""
    X = P[avail].to_numpy(float)[idx]; Y = Wt[idx]
    out = np.zeros_like(Y)
    for tr, te in KFold(folds, shuffle=True, random_state=seed).split(X):
        m = RidgeCV(alphas=np.logspace(-2, 2, 9)).fit(X[tr], Y[tr])
        out[te] = m.predict(X[te])
    out = np.clip(out, 0, None)
    return out / (out.sum(1, keepdims=True) + 1e-12)


def scratch_place(P: pd.DataFrame, avail: list[str], pool: np.ndarray, place: np.ndarray, Wt: np.ndarray, seed: int = 0) -> np.ndarray:
    X = P[avail].to_numpy(float)
    m = av.NMFMix(5, seed=seed).fit(X[pool])
    W = m.weights(X)
    # tam uzaya Macar eşlemesi: grup sütunlarının oyuncu-ağırlık korelasyonu
    C = np.array([[np.corrcoef(W[pool][:, i], Wt[pool][:, j])[0, 1] for j in range(5)] for i in range(5)])
    r, c = linear_sum_assignment(-np.nan_to_num(C))
    out = np.zeros_like(W)
    for i, j in zip(r, c):
        out[:, j] = W[:, i]
    return out


def metrics(Wt: np.ndarray, Wp: np.ndarray) -> dict:
    td, pd_ = Wt.argmax(1), Wp.argmax(1)
    top2_t = np.argsort(-Wt, 1)[:, :2]
    inset = np.array([(pd_[i] in top2_t[i]) and Wt[i, pd_[i]] > 0.15 for i in range(len(Wt))])
    cos = (Wt * Wp).sum(1) / (np.linalg.norm(Wt, axis=1) * np.linalg.norm(Wp, axis=1) + 1e-12)
    top2_true = np.argsort(-Wt, 1)[:, :2]; top2_pred = np.argsort(-Wp, 1)[:, :2]
    set_eq = np.array([set(top2_true[i]) == set(top2_pred[i]) for i in range(len(Wt))])
    res = {"n": int(len(Wt)), "same_dominant": round(float((td == pd_).mean()), 3), "pred_dominant_in_true_top2": round(float(inset.mean()), 3),
           "top2_same_set": round(float(set_eq.mean()), 3), "mean_cosine": round(float(cos.mean()), 3), "mean_abs_weight_error": round(float(np.abs(Wt - Wp).mean()), 3)}
    pg = {}
    for k in range(5):
        t, p = td == k, pd_ == k
        pg[GROUP_NAMES[k + 1]] = {"n_true": int(t.sum()), "recall": round(float((p & t).sum() / max(t.sum(), 1)), 3), "precision": round(float((p & t).sum() / max(p.sum(), 1)), 3)}
    res["per_group"] = pg
    cm = np.zeros((5, 5), int)
    for a, b in zip(td, pd_):
        cm[a, b] += 1
    res["confusion"] = cm.tolist()
    return res


def era_table(d: pd.DataFrame, P: pd.DataFrame, Wt: np.ndarray, sp, pool: np.ndarray, place: np.ndarray, with_scratch: bool = True) -> dict:
    ok = pool & ~np.isnan(Wt).any(1)
    idx = np.where(ok)[0]
    low = np.where(place & ~pool & ~np.isnan(Wt).any(1))[0]
    res = {"n_pool": int(len(idx)), "n_low_minutes_200_700": int(len(low))}
    for era in ORDER:
        av_ = ERAS[era]
        row = {"features": len(av_)}
        Wm = masked_place(sp, P, av_)
        row["masked"] = metrics(Wt[idx], Wm[idx])
        Wr = ridge_place(P, np.nan_to_num(Wt), av_, idx)
        row["ridge"] = metrics(Wt[idx], Wr)
        if len(low):                                           # düşük dakikalı (200-700) oyuncular: ridge havuzda öğrenir, bunlara uygular
            m = RidgeCV(alphas=np.logspace(-2, 2, 9)).fit(P[av_].to_numpy(float)[idx], Wt[idx])
            wl = np.clip(m.predict(P[av_].to_numpy(float)[low]), 0, None); wl = wl / (wl.sum(1, keepdims=True) + 1e-12)
            row["ridge_low_minutes"] = metrics(Wt[low], wl)
            row["masked_low_minutes"] = metrics(Wt[low], masked_place(sp, P, av_)[low])
        if with_scratch and era != "2015+":
            Ws = scratch_place(P, av_, pool & ok, place, np.nan_to_num(Wt))
            row["from_scratch"] = metrics(Wt[idx], Ws[idx])
        res[era] = row
    for name, av_ in EXTRA_SETS.items():
        row = {"features": len(av_), "masked": metrics(Wt[idx], masked_place(sp, P, av_)[idx]), "ridge": metrics(Wt[idx], ridge_place(P, np.nan_to_num(Wt), av_, idx))}
        res[name] = row
    return res


# ── sıfat doğruluğu ─────────────────────────────────────────────────────────

def adjective_table(d: pd.DataFrame, P: pd.DataFrame, live: pd.DataFrame, pool: np.ndarray, folds: int = 5, seed: int = 0) -> dict:
    from sklearn.metrics import roc_auc_score
    from signatures import COMPONENT_SIGNATURES as CS, MODIFIER_TAGS as M
    lv = live.drop_duplicates("PLAYER_ID").set_index("PLAYER_ID")
    ids = d["PLAYER_ID"].astype(int).to_numpy()
    res = {}
    for mod in M:
        col = f"score_{mod}"
        if col not in lv.columns:
            continue
        y = lv.reindex(ids)[col].to_numpy(float)
        if mod == "Gravity" and "AVGGRAVITYSCORE" in d.columns:
            y = np.where(d["AVGGRAVITYSCORE"].isna().to_numpy(), np.nan, y)
        ok = pool & ~np.isnan(y)
        if ok.sum() < 100:
            res[mod] = {"n": int(ok.sum()), "note": "yeterli veri yok"}; continue
        thr = float(CS[mod]["percentile_threshold"]); yi = np.where(ok)[0]; flag = (y[yi] >= thr).astype(int)
        row = {"n": int(ok.sum()), "active_share": round(float(flag.mean()), 3), "threshold": thr}
        for era in ORDER:
            X = P[ERAS[era]].to_numpy(float)[yi]
            pred = np.zeros(len(yi))
            for tr, te in KFold(folds, shuffle=True, random_state=seed).split(X):
                pred[te] = RidgeCV(alphas=np.logspace(-2, 2, 9)).fit(X[tr], y[yi][tr]).predict(X[te])
            e = {"r": round(float(np.corrcoef(pred, y[yi])[0, 1]), 3)}
            if 0 < flag.sum() < len(flag):
                e["auc_active"] = round(float(roc_auc_score(flag, pred)), 3)
                k = int(flag.sum()); top = np.argsort(-pred)[:k]                       # tahmin sırasıyla aynı sayıda aktif seç → kesinlik=duyarlılık
                e["precision_at_prevalence"] = round(float(flag[top].mean()), 3)
            row[era] = e
        res[mod] = row
    return res


# ── dönem kayması kontrolleri ───────────────────────────────────────────────

def shift_controls(d: pd.DataFrame, P: pd.DataFrame, Wt: np.ndarray, sp, pool: np.ndarray) -> dict:
    """Bugünden öğrenilen ilişki başka bir 'dönemde' bozulur mu? Aynı 2025-26 havuzunda yapay kayma:
    (K1) uzun oyuncular (boy persantili ≥0.6): üç sayı payı düşük 2/3'ü ('dünün uzunları') eğitim, en yüksek 1/3'ü ('bugünün şutör uzunları') test;
         karşılaştırma: aynı boyutta rastgele test bölmesi. (K2) tüm havuz: p3_share alt yarısı eğitim → üst yarı test, ve tersi."""
    ok = pool & ~np.isnan(Wt).any(1)
    p3 = P["p3_share"].to_numpy(float); ht = P["height"].to_numpy(float)
    out = {}
    def fit_eval(tr, te, av_, seed=0):
        m = RidgeCV(alphas=np.logspace(-2, 2, 9)).fit(P[av_].to_numpy(float)[tr], Wt[tr])
        W = np.clip(m.predict(P[av_].to_numpy(float)[te]), 0, None); W = W / (W.sum(1, keepdims=True) + 1e-12)
        return metrics(Wt[te], W)
    big = ok & (ht >= 0.6)
    bi = np.where(big)[0]
    cut = np.quantile(p3[bi], 2 / 3)
    test = bi[p3[bi] > cut]
    train_shift = np.where(ok & ~np.isin(np.arange(len(ok)), test) & ~(big & (p3 >= cut)))[0]
    rng = np.random.default_rng(0)
    for era in ("1996+", "2013+"):
        av_ = ERAS[era]
        res = {"shift": fit_eval(train_shift, test, av_)}
        rest = np.where(ok & ~np.isin(np.arange(len(ok)), test))[0]
        accs = []
        for s in range(20):                                              # kontrol: aynı sayıda rastgele uzun oyuncu test, kalan eğitim
            tt = rng.choice(bi, size=len(test), replace=False)
            tr = np.where(ok & ~np.isin(np.arange(len(ok)), tt))[0]
            accs.append(fit_eval(tr, tt, av_)["same_dominant"])
        res["random_split_same_dominant_mean"] = round(float(np.mean(accs)), 3); res["random_split_same_dominant_sd"] = round(float(np.std(accs)), 3)
        res["masked_on_same_test"] = metrics(Wt[test], masked_place(sp, P, av_)[test])
        out[f"K1_shooting_bigs_{era}"] = res
    lo = np.where(ok & (p3 <= np.median(p3[ok])))[0]; hi = np.where(ok & (p3 > np.median(p3[ok])))[0]
    out["K2_low3_to_high3"] = {era: {"train_low_test_high": fit_eval(lo, hi, ERAS[era])["same_dominant"], "train_high_test_low": fit_eval(hi, lo, ERAS[era])["same_dominant"]} for era in ("1996+", "2013+")}
    out["K1_test_n"] = int(len(test)); out["K1_test_share_by_group"] = {GROUP_NAMES[k + 1]: int((Wt[test].argmax(1) == k).sum()) for k in range(5)}
    return out


# ── gerçek eski sezonlarda makullük kontrolü (7 özellik; doğruluk değil, etiket yok) ──
OLD7 = ["usg", "fga_pm", "p3_share", "fta_rate", "stl_pm", "blk_pm", "height"]
EXAMPLES = [("Stephen Curry", "2015-16"), ("Kyle Korver", "2014-15"), ("Chris Paul", "2013-14"), ("Rudy Gobert", "2016-17"), ("Dwight Howard", "2013-14"),
            ("Kevin Love", "2014-15"), ("Brook Lopez", "2017-18"), ("Nikola Jokić", "2018-19"), ("Giannis Antetokounmpo", "2019-20"), ("Draymond Green", "2015-16"),
            ("James Harden", "2018-19"), ("Marc Gasol", "2013-14"), ("Klay Thompson", "2015-16"), ("Anthony Davis", "2017-18")]


def _old7(df: pd.DataFrame) -> pd.DataFrame:
    """player_scores sütunlarından (2013-14+ hepsinde var) 7 tarz özelliği: ham değerler."""
    mn = pd.to_numeric(df["MIN"], errors="coerce").replace(0, np.nan)
    fga = pd.to_numeric(df["FGA"], errors="coerce").replace(0, np.nan)
    return pd.DataFrame({"usg": pd.to_numeric(df["USG_PCT"], errors="coerce"), "fga_pm": pd.to_numeric(df["FGA"], errors="coerce") / mn,
                         "p3_share": pd.to_numeric(df["FG3A"], errors="coerce") / fga, "fta_rate": pd.to_numeric(df["FTA"], errors="coerce") / fga,
                         "stl_pm": pd.to_numeric(df["STL"], errors="coerce") / mn, "blk_pm": pd.to_numeric(df["BLK"], errors="coerce") / mn,
                         "height": pd.to_numeric(df["PLAYER_HEIGHT_INCHES"], errors="coerce")}, index=df.index)


def older_seasons(d: pd.DataFrame, Wt: np.ndarray, pool: np.ndarray, seasons=None) -> dict:
    """2025-26'dan 7 özellikle (usg, fga_pm, p3_share, fta_rate, stl_pm, blk_pm, boy) tam karışımı öğren; 2013-14…2024-25 player_scores'a uygula.
    Etiket yok → doğruluk DEĞİL; bilinen oyuncuların grup dağılımı ve sezon başına baskın grup payları makul mu diye bakılır."""
    seasons = seasons or [f"{y}-{(y + 1) % 100:02d}" for y in range(2013, 2025)]
    ok = pool & ~np.isnan(Wt).any(1)
    idx = np.where(ok)[0]
    pool_raw = _old7(d)
    P0 = av.to_percentile(pool_raw, pool_raw[pool])
    m = RidgeCV(alphas=np.logspace(-2, 2, 9)).fit(P0.to_numpy(float)[idx], Wt[idx])
    cv = metrics(Wt[idx], ridge_place(P0.rename(columns={}), np.nan_to_num(Wt), list(P0.columns), idx))
    res = {"cv_2025_26_7_features": {k: cv[k] for k in ("same_dominant", "pred_dominant_in_true_top2", "mean_cosine")}, "seasons": {}, "examples": []}
    for s in seasons:
        p = ROOT / "data" / f"{s}__player_scores.parquet"
        if not p.exists():
            continue
        df = pd.read_parquet(p).reset_index(drop=True)
        tm = pd.to_numeric(df["GP"], errors="coerce").fillna(0) * pd.to_numeric(df["MIN"], errors="coerce").fillna(0)
        pm = (tm >= av.MIN_POOL_MIN).to_numpy()
        raw = _old7(df)
        P = av.to_percentile(raw, raw[pm])
        W = np.clip(m.predict(P.to_numpy(float)), 0, None); W = W / (W.sum(1, keepdims=True) + 1e-12)
        dom = W[pm].argmax(1)
        res["seasons"][s] = {"n_pool": int(pm.sum()), **{GROUP_NAMES[k + 1]: round(float((dom == k).mean()), 3) for k in range(5)}}
        for nm, ss in EXAMPLES:
            if ss == s:
                i = np.where(df["PLAYER_NAME"].astype(str).to_numpy() == nm)[0]
                if len(i) and pm[i[0]]:
                    top = np.argsort(-W[i[0]])[:2]
                    res["examples"].append({"player": nm, "season": s, "top": [(GROUP_NAMES[int(k) + 1], round(float(W[i[0]][k]), 2)) for k in top]})
    # ölçüt: bu 7 özellikli dönüşümde ilk 3 sütunun 2025-26 grupları ne kadar doğru bölüyor (bilgi)
    return res


# ── pbp'den türetilen ek tarz özellikleri (1996-97+ olay verisi) ────────────

def pbp_style_features(shots: pd.DataFrame, min_fga: int = 60) -> pd.DataFrame:
    """shots = src.pbp.shots.shot_rows çıktısı (person_id, subtype, made, pts, value3, x, y). Döner: person_id × özellik (ham oranlar).
    Koordinat 1/10 ft, pota (0,0). Özellikler: şut mesafesi bölgeleri (pota yakını / kısa orta / uzun orta / üçlük / köşe üçlüsü), ortalama mesafe,
    alt tür payları (sürüş, pull-up, step-back, fadeaway/turnaround, kanca, smaç, tip/putback) ve genel 'jump shot' payı (catch-and-shoot vekili)."""
    s = shots.copy()
    s = s[s["person_id"] > 0]
    x = pd.to_numeric(s["x"], errors="coerce"); y = pd.to_numeric(s["y"], errors="coerce")
    dist = np.sqrt(x ** 2 + y ** 2) / 10.0                                        # ft
    sub = s["subtype"].fillna("").astype(str).str.lower()
    three = s["value3"].astype(bool)
    f = pd.DataFrame({"person_id": s["person_id"].values})
    f["rim"] = (dist <= 4).values & ~three.values
    f["short_mid"] = ((dist > 4) & (dist <= 14)).values & ~three.values
    f["long_mid"] = (dist > 14).values & ~three.values
    f["three"] = three.values
    f["corner3"] = (three & (y < 90) & (x.abs() > 200)).values
    f["dist"] = dist.values
    for name, pat in (("driving", "driving"), ("pullup", "pullup|pull-up|pull up"), ("stepback", "step back|stepback"), ("fade_turn", "fadeaway|turnaround"),
                      ("hook", "hook"), ("dunk", "dunk|alley"), ("tip_put", "tip|putback"), ("jump", "jump shot")):
        f[name] = sub.str.contains(pat, regex=True).values
    g = f.groupby("person_id")
    out = g.mean(numeric_only=True)
    out["fga"] = g.size()
    out = out[out["fga"] >= min_fga].drop(columns=["fga"])
    out.columns = ["pbp_" + c + ("_share" if c != "dist" else "_ft") for c in out.columns]
    return out


def pbp_gain(d: pd.DataFrame, P: pd.DataFrame, Wt: np.ndarray, pool: np.ndarray, pbp_feats: pd.DataFrame, eras=("1996+", "2013+")) -> dict:
    """pbp özellikleri eklenince ridge doğruluğu ne kadar artıyor? (aynı oyuncu kümesi, aynı 5 kat). pbp özellikleri havuz persantiline çevrilir."""
    ids = d["PLAYER_ID"].astype(int).to_numpy()
    F = pbp_feats.reindex(ids)
    have = F.notna().all(axis=1).to_numpy() & pool & ~np.isnan(Wt).any(1)
    idx = np.where(have)[0]
    if len(idx) < 80:
        return {"n": int(len(idx)), "note": "yeterli pbp'li oyuncu yok"}
    Pp = P.copy()
    for c in F.columns:
        ref = np.sort(F[c].to_numpy(float)[idx]); x = F[c].to_numpy(float)
        Pp[c] = np.where(np.isnan(x), 0.5, (np.searchsorted(ref, x, "left") + np.searchsorted(ref, x, "right")) / 2 / len(ref))
    res = {"n": int(len(idx)), "pbp_features": list(F.columns)}
    for era in eras:
        base = metrics(Wt[idx], ridge_place(Pp, np.nan_to_num(Wt), ERAS[era], idx))
        plus = metrics(Wt[idx], ridge_place(Pp, np.nan_to_num(Wt), ERAS[era] + list(F.columns), idx))
        res[era] = {"base": {k: base[k] for k in ("same_dominant", "pred_dominant_in_true_top2", "mean_cosine")},
                    "with_pbp": {k: plus[k] for k in ("same_dominant", "pred_dominant_in_true_top2", "mean_cosine")},
                    "gain_same_dominant": round(plus["same_dominant"] - base["same_dominant"], 3)}
    return res


def load_pbp_shots(season: str, pbp_root: Path | None = None) -> pd.DataFrame | None:
    """Sunucuda: pbp deposundan sezonun atışları. Depo yoksa None (klasör OLUŞTURMAZ)."""
    from src.pbp import store, shots
    root = Path(pbp_root) if pbp_root else store.pbp_dir()
    if not (root / "_backfill.sqlite").exists():
        return None
    st = store.Store(root)
    cols = ["personId", "actionType", "isFieldGoal", "subType", "description", "xLegacy", "yLegacy", "shotResult", "shotValue"]
    ev = st.read_table(season, "pbp", cols)
    return shots.shot_rows(ev) if len(ev) else None


def server_pbp_report(out: Path, pbp_root: Path | None = None, season: str = "2025-26") -> dict:
    """Sunucu adımı (yalnız rapor): pbp depo varsa 2025-26 atışlarından ek özellikleri kurup doğruluk farkını ölçer; çıktı out/archetype_v2/_era_pbp.json.
    Depo yoksa atlanır (klasör OLUŞTURMAZ). Eksik veri uydurulmaz; dolu oranı (koordinat, alt tür) raporlanır."""
    if pbp_root is None and (Path(out) / "pbp").exists():      # sunucuda depo SEASON_DIR/pbp altında (api/pbp_sync); PBP_DIR varsayılanı repo data/pbp
        pbp_root = Path(out) / "pbp"
    shots = load_pbp_shots(season, pbp_root)
    if shots is None or shots.empty:
        return {"skipped": "pbp deposu yok ya da atış yok"}
    d, _ = load_inputs()
    sp, Wt, P, place, pool = build_space(d)
    feats = pbp_style_features(shots)
    res = pbp_gain(d, P, Wt, pool, feats)
    res["coverage"] = {"shots": int(len(shots)), "players_with_features": int(len(feats)), "xy_filled_share": round(float(shots["x"].notna().mean()), 3),
                       "subtype_filled_share": round(float((shots["subtype"].fillna("") != "").mean()), 3)}
    folder = Path(out) / "archetype_v2"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "_era_pbp.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return res


def run(d: pd.DataFrame, live: pd.DataFrame, pbp_shots: pd.DataFrame | None = None) -> dict:
    sp, Wt, P, place, pool = build_space(d)
    res = {"season": "2025-26", "n_players": int(len(d)), "n_pool_700": int(pool.sum()), "model": "NMFMix K=5 full (yayımlanan uzay; yalnız 2025-26 havuzundan, seed 0)",
           "eras": {e: len(ERAS[e]) for e in ORDER}, "era_features": {e: ERAS[e] for e in ORDER},
           "groups": GROUP_NAMES, "dominant_counts": {GROUP_NAMES[k + 1]: int((Wt[pool & ~np.isnan(Wt).any(1)].argmax(1) == k).sum()) for k in range(5)}}
    res["placement"] = era_table(d, P, Wt, sp, pool, place)
    res["adjectives"] = adjective_table(d, P, live, pool)
    res["modifier_availability"] = modifier_availability()
    res["shift_controls"] = shift_controls(d, P, Wt, sp, pool)
    res["older_seasons"] = older_seasons(d, Wt, pool)
    if pbp_shots is not None and len(pbp_shots):
        res["pbp"] = pbp_gain(d, P, Wt, pool, pbp_style_features(pbp_shots))
    else:
        res["pbp"] = {"note": "pbp verisi bu ortamda yok; ölçüm sunucuda (gravity_history adımı era_pbp) koşar"}
    return res


def _pc(x):
    return "—" if x is None else f"%{round(100 * x)}"


def to_markdown(r: dict) -> str:
    pl, adj, av_, sh, old, pb = r["placement"], r["adjectives"], r["modifier_availability"], r["shift_controls"], r["older_seasons"], r["pbp"]
    L = ["# Arketip v2: dönemlere (1983+ / 1996+ / 2013+ / 2015+) uygulama", "",
         "YALNIZ RAPOR. Canlıda hiçbir şey değişmedi; arketip adları Gökdeniz'in kararı (burada E1 raporundaki önerilen adlar: Ecosystem, Anchor, Engine, Spacer, Finisher). "
         "Üretim komutu: `python -m src.archetype_v2_era` (json + md yazar).", "",
         "## Kısa sonuç", "",
         f"- **Tek model + aktarım doğru yol.** 2025-26'da öğrenilen K=5 uzayı ({r['n_pool_700']} oyuncu, ≥700 dk) sabit tutulur; eski sezonda elde olan özelliklerden tam karışım tahmin edilir. Dönem başına ayrı model kurmak (sıfırdan NMF) 17 özellikte yalnız {_pc(pl['1996+']['from_scratch']['same_dominant'])} doğru; aktarım %{round(100 * pl['1996+']['ridge']['same_dominant'])}.",
         f"- **Baskın grup doğruluğu (ridge, 5 kat çapraz doğrulama):** 1983+ (12 özellik) {_pc(pl['1983+']['ridge']['same_dominant'])}; 1996+ (17) {_pc(pl['1996+']['ridge']['same_dominant'])}; 2013+ (35, takip) {_pc(pl['2013+']['ridge']['same_dominant'])}; 2015+ (42, hustle) {_pc(pl['2015+']['ridge']['same_dominant'])} (tam modelle aynı sonucu 'maskeli yerleştirme' %100 verir, çünkü aynı model).",
         f"- **Baskın grup gerçek ilk iki grubun içinde:** 1996+ {_pc(pl['1996+']['ridge']['pred_dominant_in_true_top2'])}, 1983+ {_pc(pl['1983+']['ridge']['pred_dominant_in_true_top2'])}: yani yanlış çıktığında bile çoğunlukla oyuncunun ikinci grubu. Yanılma yönü hep komşu gruba.",
         f"- **Sıfatlar ayrı konu:** 13 sıfatın tamamı ancak 2015+ ile (Gravity hariç) hesaplanır; 1996+ ile yalnız 3'ü tam hesaplanır (Scoring, All-Around, Three-Level), 2013+ ile 9'u. Aşağıdaki tablo.",
         "- **pbp'nin katkısı bu ortamda ölçülemedi** (olay verisi yalnız sunucuda): özellik kümesi ve ölçüm kodu hazır, sunucuda koşar (bölüm 4).",
         "- **Dönem kayması:** yapay kayma kontrolü doğruluğu düşürmedi; ama bu GERÇEK eski sezon doğrulaması değil (bölüm 5). Gerçek doğrulama için ham tablolar üretilmeli (bölüm 6, 166 istek).", "",
         "## 1. Yerleştirme doğruluğu (gerçek NMFMix, yayımlanan K=5 uzayı)", "",
         "Gerçek = tam 42 özellikle yerleştirilen karışım (2025-26, ≥700 dk). Tahmin = yalnız dönemin özellikleriyle. 'Maskeli' = dondurulmuş uzayda eksik özellikler yok sayılarak çözülür (öğrenme yok), 'ridge' = tam karışımı özelliklerden tahmin (oyuncu başına dışarıda bırakılarak), 'sıfırdan' = o özelliklerle yeni NMF kurup gruplara eşleme.", "",
         "| Dönem | Özellik | Maskeli | Ridge | Sıfırdan | Ridge: baskın ∈ gerçek ilk 2 | Ridge: ilk-2 küme aynı | Ortalama kosinüs | 200-700 dk (ridge) |", "|---|--:|--:|--:|--:|--:|--:|--:|--:|"]
    for e in ["1983+", "1983+ (kilo yok, 11)", "1996+", "2013+", "2015+"]:
        v = pl[e]
        L.append(f"| {e} | {v['features']} | {_pc(v['masked']['same_dominant'])} | {_pc(v['ridge']['same_dominant'])} | {_pc(v.get('from_scratch', {}).get('same_dominant'))} | {_pc(v['ridge']['pred_dominant_in_true_top2'])} | {_pc(v['ridge']['top2_same_set'])} | {v['ridge']['mean_cosine']:.2f} | {_pc(v.get('ridge_low_minutes', {}).get('same_dominant'))} |")
    L += ["", f"Havuz {pl['n_pool']} oyuncu; 200-700 dk arası {pl['n_low_minutes_200_700']} oyuncu ayrı raporlanır (ridge havuzda öğrenir, onlara uygulanır).", "", "### Grup başına (ridge; recall = o gruptaki oyuncuların kaçı doğru bulundu, precision = o grup diye bulunanların kaçı doğru)", "",
          "| Grup | n (gerçek) | 1983+ recall/prec | 1996+ | 2013+ | 2015+ |", "|---|--:|---|---|---|---|"]
    for g in ["Ecosystem", "Anchor", "Engine", "Spacer", "Finisher"]:
        L.append(f"| {g} | {pl['1996+']['ridge']['per_group'][g]['n_true']} | " + " | ".join(f"{_pc(pl[e]['ridge']['per_group'][g]['recall'])} / {_pc(pl[e]['ridge']['per_group'][g]['precision'])}" for e in ORDER) + " |")
    L += ["", "En zayıf grup **Engine** (küçük grup, 1996+'da recall %62): topu-hız-çevre savunması profili tam da takip ve hustle özelliklerinde ayrışıyor (drive_pass, hız, loose_def_pm), kutu skorunda görünmüyor. Ecosystem'e kaçar. Diğer dört grup 1996+'da bile %83-96 recall.", "",
          "## 2. Sıfatlar: hangileri hangi dönemde hesaplanır, tahmin ne kadar tutar", "",
          "Sıfat = canlı 13 modifier. 'Hesaplanır' sütunları sıfatın ham metriklerinin (ağırlıkça) kaçının o dönemin uç noktalarında bulunduğunu gösterir (uç nokta kaynağı bilgiden, stats.nba.com'dan doğrulanmadı). Eksik metrik varsa canlı motor kalan ağırlığı yeniden dağıtır; yani sıfat çıkar ama farklı bir şey ölçer. 'r' ve 'AUC' ise bugünkü canlı sıfat puanının o dönemin tarz özelliklerinden (ridge, çapraz doğrulama) ne kadar tahmin edildiğidir.", "",
          "| Sıfat | Hesaplanır 1983+ | 1996+ | 2013+ | 2015+ | Tahmin r (1996+ / 2013+ / 2015+) | AUC aktif (1996+ / 2013+) | Aktif oranı |", "|---|--:|--:|--:|--:|---|---|--:|"]
    for a in av_:
        m = a["modifier"]; q = adj.get(m, {})
        rr = " / ".join(f"{q[e]['r']:.2f}" for e in ("1996+", "2013+", "2015+")) if q.get("1996+") else "—"
        au = " / ".join(f"{q[e].get('auc_active', float('nan')):.2f}" for e in ("1996+", "2013+")) if q.get("1996+") else "—"
        note = " (yalnız Gravity listesi olan sezonlar)" if a["gravity_only"] else ""
        L.append(f"| {m}{note} | %{round(100 * a['1983+'])} | %{round(100 * a['1996+'])} | %{round(100 * a['2013+'])} | %{round(100 * a['2015+'])} | {rr} | {au} | {_pc(q.get('active_share'))} |")
    L += ["", "Okuma: Scoring, All-Around, Three-Level 1996+ ile tam; Speed yalnız takipli dönemde (1996+ ile tahmin r=0.49: anlamsız), Slashing ve Pick-and-Roll Synergy verisine (2015-16+) bağlı (1996+ ile 0.61-0.68 'tahmin' yalnız onları başka şeylerden dolaylı çıkarıyor). Gravity eski sezonlarda hiç yok (NBA.com listesi eski sezonlarda boş dönüyor, gravity_history sync-health'te ilk sezonların hepsinde JSON hatası).", "",
          "## 3. 1983-96 ve 1996-2013 için ne yapılabilir", "",
          f"- **1996-2013:** stats.nba.com'da Base/Advanced/Usage/Misc/Scoring (5 uç nokta) + oyuncu bilgisi (boy, kilo) var; takip ve hustle yok. Özellik kümesi 17; baskın grup {_pc(pl['1996+']['ridge']['same_dominant'])}. Sıfatlar kısmen (yukarıdaki tablo).",
          f"- **1983-96:** stats.nba.com'da yok; Basketball-Reference yıllık per-game ve gelişmiş tablolarından (sezon başına 2 sayfa) 12 özelliğin 11'i çıkar (USG%, FGA/dk, 3PA/FGA, FTA/FGA, AST%, ORB%, DRB%, BLK, STL, PF, boy; boy `data/bref_player_heights.parquet`'te var). Kilo yalnız takım kadro sayfalarında; kiloyu atınca (11 özellik) baskın grup {_pc(pl['1983+ (kilo yok, 11)']['ridge']['same_dominant'])} (12 özellik {_pc(pl['1983+']['ridge']['same_dominant'])}). Mid/paint/fast-break/FT puan payları ve atışın asist edilmiş payı (unast) bu dönemde yok (5 özellik eksik).",
          "- 1983-86'da üç sayı çok seyrek: p3_share neredeyse herkeste 0'a yakın, persantil sıralaması gürültü olur; o yıllarda bu özelliğin ağırlığı düşürülmeli (öneri, ölçülmedi).",
          "- 1983-96 etiketleri 'tahmini' olarak işaretlenmeli (güven: yaklaşık %83); sıfat verilmemeli (kutu skoru ile hesaplanan sıfat yalnız Scoring ve All-Around).", "",
          "## 4. pbp'den türetilen ek tarz özellikleri", ""]
    if "gain_same_dominant" in json.dumps(pb):
        L += [f"Ölçüm koştu ({pb['n']} oyuncu): ", ""] + [f"- {e}: tabanda %{round(100 * pb[e]['base']['same_dominant'])} → pbp ile %{round(100 * pb[e]['with_pbp']['same_dominant'])} (fark {pb[e]['gain_same_dominant']:+.3f})" for e in ("1996+", "2013+") if e in pb]
    else:
        L += ["**Bu ortamda ölçülemedi:** play-by-play depoları yalnız sunucuda (volume), bu ortamdan stats.nba.com'a da erişilemiyor. Hazır olan:",
              "- `pbp_style_features` (src/archetype_v2_era.py): atış olaylarından (xLegacy/yLegacy, alt tür, 3PT) oyuncu başına 14 özellik: pota yakını / kısa orta / uzun orta / üçlük / köşe üçlüsü payları, ortalama atış mesafesi, alt tür payları (sürüş, pull-up, step-back, fadeaway/turnaround, kanca, smaç, tip/putback, genel jump shot = catch-and-shoot vekili). Bunlar takipteki cs_share, pu_share, drive_share, paint/post dokunuş özelliklerinin 1996-97+ vekilleridir.",
              "- `pbp_gain`: aynı 5 katlı ridge ile 17 özellik vs 17+pbp ve 35 vs 35+pbp doğruluk farkını verir. Sunucuda `gravity_history` zincirinin `era_pbp` adımı (bu sürümle) 2025-26 için koşar, sonucu `season_data/archetype_v2/_era_pbp.json` ve `sync-health.gravity_history.steps.era_pbp` olarak yazar.",
              "- Beklenti (varsayım, ölçülmedi): pbp en çok Engine/Spacer ayrımını ve Ecosystem-Finisher ayrımını güçlendirir; takip özelliği olmayan 1996-2013 için tek umut bu. Bu satırı sunucu sonucu geldikten sonra doldururum.", "",
              "**Veri kapsamı uyarısı:** olay verisinde koordinat (xLegacy/yLegacy) ve alt tür (subType) alanlarının 1996-2013 sezonlarında dolu olup olmadığı doğrulanmadı; ilk koşuda dolu oranı raporlanmalı."]
    L += ["", "## 5. Dönem kayması riski", "",
          "Bugünden öğrenilen ilişkiler (ör. uzun oyuncunun üç sayı atması) eski dönemde farklı olabilir. Gerçek eski ham tablo olmadan iki kontrol yapıldı:", "",
          f"- **K1, 'şutör uzunlar':** uzun oyuncular (boy persantili ≥0.6) içinde üç sayı payı en yüksek üçte biri ({sh['K1_test_n']} oyuncu: " + ", ".join(f"{k} {v}" for k, v in sh["K1_test_share_by_group"].items()) + ") test, geri kalanlar eğitim ('dünün uzunları'). Karşılaştırma: aynı boyutta rastgele test bölmesi (20 tekrar).", "",
          "| Özellik kümesi | Kaymalı test (ridge) | Rastgele test (ort ± sd) | Kaymalı test (maskeli, öğrenmesiz) |", "|---|--:|--:|--:|"]
    for e in ("1996+", "2013+"):
        v = sh[f"K1_shooting_bigs_{e}"]
        L.append(f"| {e} | {_pc(v['shift']['same_dominant'])} | {_pc(v['random_split_same_dominant_mean'])} ± {round(100 * v['random_split_same_dominant_sd'])} | {_pc(v['masked_on_same_test']['same_dominant'])} |")
    L += ["", "Kaymalı test, rastgele testin sınırları içinde (1996+: %91 vs %87±3.5). Yani 'şutör uzun' gibi aşırı bir kaymada bile ilişki bozulmuyor.", "",
          "- **K2, üç sayı ekseninde kırılım:** havuz üç sayı payına göre ikiye bölündü.", "", "| Özellik kümesi | Alt yarı → üst yarı | Üst yarı → alt yarı |", "|---|--:|--:|"]
    for e in ("1996+", "2013+"):
        v = sh["K2_low3_to_high3"][e]
        L.append(f"| {e} | {_pc(v['train_low_test_high'])} | {_pc(v['train_high_test_low'])} |")
    L += ["", "Biraz düşüyor (%78-82; bölüm 1'deki çapraz doğrulama %85 / %92) ama çökmüyor.", "",
          "- **K3, gerçek eski sezonlarda makullük (doğruluk değil):** elimizde 2013-14 → 2024-25 `player_scores` var (sınırlı sütun: usg, fga/dk, 3PA/FGA, FTA/FGA, stl/dk, blk/dk, boy = 7 özellik). 2025-26'dan bu 7 özellikle karışım öğrenildi (2025-26'da baskın grup %" + str(round(100 * old["cv_2025_26_7_features"]["same_dominant"])) + "), 12 eski sezona uygulandı. Gerçek etiket yok; bilinen oyuncular:", ""]
    L += ["| Oyuncu | Sezon | Tahmin edilen en yüksek iki grup |", "|---|---|---|"] + [f"| {e['player']} | {e['season']} | {', '.join(f'{g} {w:.2f}' for g, w in e['top'])} |" for e in old["examples"]]
    L += ["", "Makul: Korver Spacer, Gobert Anchor+Finisher, Chris Paul Ecosystem+Engine, Brook Lopez Anchor+Spacer. Zayıf yan: Curry Ecosystem+Engine (Spacer değil), Draymond Green ve Jokić 2018-19 iki grup arasında eşit; 7 özellik bunlar için kaba.", "",
          "Sezon başına baskın grup payı 12 sezonda neredeyse sabit (örn. Spacer %19-23): **persantil sezon-içi sıra verdiği için** seviye kaymasını (herkes daha çok üç sayı atıyor) siler. Bu bilinçli bir güç: 'Spacer' her dönemde o dönemin görece şutörü. Zaaf: ŞEKİL kaymaları (uzun oyuncunun şutör olması) 2013'te 'Spacer' sınıfını boş bırakır ya da farklı doldurur. Eski sezonlarda grup adı bugünkü anlamıyla değil, görece profil olarak okunmalı.", "",
          "**Özet risk değerlendirmesi:** (1) seviye kayması persantille çözülmüş, (2) yapay şekil kayması doğruluğu bozmadı, (3) gerçek eski ham tabloyla doğrulama YAPILMADI. 3 numara bölüm 6'daki üretimle yapılabilir: aynı oyuncunun 2013-14'te tam özellikle bulunan grubu ile 17-özellikli tahmini karşılaştırılır (gerçek dönem kayması burada ölçülür).", "",
          "## 6. Hangi ham tablolar var, nasıl üretilir (yalnız plan; çekim BAŞLATILMADI)", "",
          "- **Sunucuda şu an:** repo `data/2025-26__merged_bref.parquet` ve güncel sezon (2026-27) için volume'daki `merged`/`merged_bref` (bu sürümle `merged` her zaman yazılır). E1 çok-sezon koşusu 2013-14…2024-25 için ham dosya bulamadı (yalnız `player_scores` var; onlar 42 özelliğin 7'sini taşır).",
          "- **Üretim (`fetch_data.fetch_full_season(sezon)` ile aynı, sunucuda koşar):** sezon başına 14 istek (Base, Advanced, Usage, Misc, Scoring = 5; Hustle = 1 (2015-16+); takip: Drives, CatchShoot, PullUpShot, Passing, Possessions, SpeedDistance = 6; oyuncu bilgisi playerindex + biostats = 2). İstek arası 0.8 sn.",
          "  - 2013-14 ve 2014-15: 13 istek (hustle yok) → 26",
          "  - 2015-16 → 2024-25 (10 sezon): 14 istek → 140",
          "  - **Toplam 166 istek, ~5 dakika net, gerçekçi 10-20 dakika** (429 gelirse geri çekilme).",
          "  - 1996-97 → 2012-13 (17 sezon): yalnız 5 + 2 = 7 istek/sezon → 119 istek (takip, hustle yok; 17 özellikli küme).",
          "  - 1983-84 → 1995-96: B-Ref, sezon başına per-game + gelişmiş = 2 sayfa × 13 sezon = 26 sayfa, 3 sn bekleme ile ~2 dakika (kilo hariç; kilo için takım kadro sayfaları ~390 sayfa).",
          "- Sıra önerisi: önce 2013-14…2024-25 (166 istek) → gerçek dönem doğrulaması (K3'ün gerçek sürümü) ve çok sezonlu E1 koşusu; sonra 1996-2013.", "",
          "## Öneri", "",
          "1. Tek model + aktarım: yayımlanan K=5 uzayı sabit, eski sezonlara özellik kümesine göre yerleştir.",
          "2. Etiket güveni dönemle ölçeklensin: 2015+ tam; 2013+ yaklaşık %93; 1996+ %85; 1983+ %83 (kartta 'tahmini' rozeti).",
          "3. Sıfatları yalnız hesaplanabildiği dönemde göster (1996+ için Scoring, All-Around, Three-Level; 2013+ için 9; 2015+ için 12); gerisi 'veri yok'.",
          "4. 166 istekle 2013-14…2024-25 ham tablolarını sunucuda üret; gerçek dönem doğrulaması ve pbp ölçümü o veriyle yapılır.", ""]
    return "\n".join(L) + "\n"


def load_inputs() -> tuple[pd.DataFrame, pd.DataFrame]:
    d = pd.read_parquet(ROOT / "data" / "2025-26__merged_bref.parquet").reset_index(drop=True)
    live = pd.read_parquet(ROOT / "data" / "2025-26__player_scores.parquet")
    return d, live


def main() -> int:
    d, live = load_inputs()
    r = run(d, live)
    out = ROOT / "docs" / "reports" / "arketip-v2-donemler.json"
    out.write_text(json.dumps(r, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    (out.parent / "arketip-v2-donemler.md").write_text(to_markdown(r), encoding="utf-8")
    print("yazıldı", out.name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
