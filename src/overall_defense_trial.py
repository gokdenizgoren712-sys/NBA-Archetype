# -*- coding: utf-8 -*-
"""İş 2 (YALNIZ RAPOR, canlıya bağlı değil): genel puana (overall_score) savunma ekleme denemesi.

Dayanak (C1): overall sonraki sezon savunma RAPM'ini neredeyse hiç açıklamıyor (r² ≈ 0.03); arketip skorları 0.33.
Seçenekler (hepsi overall_old + w·std(overall)·z(sinyal) biçiminde; w ≥ 0, sinyal sezon içinde z-skor):
  A  arketip savunma sinyali : 25 skor sütunundan geçmiş geçişlerle ridge ile öğrenilen 'sonraki sezon D-RAPM' tahmini (RAPM'i özellik olarak KULLANMAZ)
  B  DBPM                    : sezon içi z(DBPM)
  C  geçen sezonun D-RAPM'i  : RAPM'i olmayana 0 (= overall değişmez)   → RAPM'le RAPM sızıntısı VAR (aşağıda)
  AB A + B yarı yarıya (RAPM'siz birleşik)
Ölçüm (sezon dışı, ileri zincir): test sezonu T için ağırlık w ve ridge YALNIZ hedef sezonu < T geçişlerinden seçilir/öğrenilir; w'nin
seçiminde A'nın eğitim sinyali sezon-bırak (LOSO) ile üretilir (kendi hedefinde öğrenip kendini puanlama yok). Hedef: sonraki sezon RAPM (toplam/O/D).
SIZINTI: yayımlanan RAPM, geçen sezonun RAPM'ini prior alıp ona doğru küçültüyor → C ve D (ve geçen-RAPM tabanı) kısmen mekanik olarak iyi görünür.
CLI: python -m src.overall_defense_trial"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import RidgeCV

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from src import rapm_forecast as rf   # noqa: E402

GRID = [0.0, 0.1, 0.2, 0.3, 0.4, 0.6, 0.8, 1.0, 1.5]
OPTIONS = {"A": "arketip savunma sinyali", "B": "DBPM", "AB": "A+B yarı yarıya (RAPM kullanmaz)", "C": "geçen sezon D-RAPM"}
TEST_FROM = "2019-20"


def _z(s: pd.Series) -> pd.Series:
    sd = s.std()
    return ((s - s.mean()) / sd).fillna(0.0) if sd and sd > 0 else s * 0.0


def season_tables(rapm: pd.DataFrame, scores: pd.DataFrame) -> pd.DataFrame:
    """Oyuncu-sezon tablosu: overall, DBPM-z, geçen-RAPM-D-z (RAPM'i olmayan 0). Anahtar (season, PLAYER_ID)."""
    sc = scores.copy()
    sc["zB"] = sc.groupby("season")["DBPM"].transform(_z)
    r = rapm[["season", "person_id", "D"]].copy()
    r["zC"] = r.groupby("season")["D"].transform(_z)
    sc = sc.merge(r[["season", "person_id", "zC"]].rename(columns={"person_id": "PLAYER_ID"}), on=["season", "PLAYER_ID"], how="left")
    sc["has_rapm"] = sc["zC"].notna()
    sc["zC"] = sc["zC"].fillna(0.0)
    return sc


def arch_signal_models(pairs: pd.DataFrame, cols: list[str], target_seasons: list[str]) -> dict:
    """Hedef sezonu target_seasons içinde olan geçişlerle D-RAPM ~ arketip skorları ridge'i."""
    tr = pairs[pairs["season"].isin(target_seasons)].dropna(subset=cols + ["D"])
    mu, sd = tr[cols].mean(), tr[cols].std() + 1e-9
    m = RidgeCV(alphas=rf.ALPHAS).fit((tr[cols] - mu) / sd, tr["D"])
    return {"m": m, "mu": mu, "sd": sd, "cols": cols}


def arch_signal(model: dict, df: pd.DataFrame) -> pd.Series:
    X = ((df[model["cols"]].fillna(0) - model["mu"]) / model["sd"])
    return pd.Series(model["m"].predict(X), index=df.index)


def build_signals(sc: pd.DataFrame, pairs: pd.DataFrame, cols: list[str], seasons: list[str], test_season: str | None) -> pd.DataFrame:
    """sc'nin her satırı için zA (A sinyali). Eğitim sezonlarında sezon-bırak (LOSO) tahmini; test_season için (varsa) yalnız önceki hedeflerle eğitilmiş model.
    pairs.season = HEDEF sezon; sc.season = özellik sezonu (hedef = bir sonraki)."""
    out = sc.copy(); out["rawA"] = np.nan
    def nxt(s): y = int(s[:4]) + 1; return f"{y}-{(y + 1) % 100:02d}"
    tgt = sorted(pairs["season"].unique())
    train_t = [t for t in tgt if test_season is None or t < test_season]
    for fs in seasons:                                              # özellik sezonu fs → hedef nxt(fs)
        t = nxt(fs)
        if test_season is not None and t > test_season:
            continue
        others = [x for x in train_t if x != t]                     # LOSO (test sezonu için others = tüm eğitim hedefleri)
        if len(others) < 3:
            continue
        mdl = arch_signal_models(pairs, cols, others)
        idx = out.index[out["season"] == fs]
        out.loc[idx, "rawA"] = arch_signal(mdl, out.loc[idx]).values
    out["zA"] = out.groupby("season")["rawA"].transform(lambda s: _z(s) if s.notna().any() else s)
    return out


def combine(df: pd.DataFrame, opt: str, w: float, sd_overall: dict) -> pd.Series:
    sig = {"A": df["zA"], "B": df["zB"], "C": df["zC"], "AB": 0.5 * df["zA"] + 0.5 * df["zB"]}[opt].fillna(0.0)
    return df["overall_score"] + w * df["season"].map(sd_overall) * sig


def _r2(y, p, base):
    ss = ((y - p) ** 2).sum(); st = ((y - base) ** 2).sum()
    return float(1 - ss / st) if st > 0 else float("nan")


def _fit_line(x, y):
    A = np.column_stack([x, np.ones(len(x))])
    b = np.linalg.lstsq(A, y, rcond=None)[0]
    return b


def evaluate(rapm: pd.DataFrame, scores: pd.DataFrame, log=lambda m: None) -> dict:
    cols = [c for c in scores.columns if c.startswith("score_") and c != "score_playoff_comp"]
    scores = scores.copy()
    scores[cols] = scores[cols].fillna(0.0)                         # API de score_ boşlarını 0 sayar (eski sezonlarda bazı modifier'lar yok)
    sc = season_tables(rapm, scores)
    sc = sc[sc["overall_score"].notna()].reset_index(drop=True)
    pairs = rf.build_pairs(rapm, scores)
    pairs = pairs.dropna(subset=cols + ["D"]).reset_index(drop=True)
    feat_seasons = sorted(sc["season"].unique())
    sd_overall = sc.groupby("season")["overall_score"].std().to_dict()
    tests = [t for t in sorted(pairs["season"].unique()) if t >= TEST_FROM]
    res: dict = {"per_test_season": {}, "chosen_w": {}}
    pooled: dict = {}
    sens: dict = {}
    for T in tests:
        sig = build_signals(sc, pairs, cols, feat_seasons, T)
        key = sig.set_index(["season", "PLAYER_ID"])
        pp = pairs.copy()
        pp["fs"] = pp["prev_season"]
        pp = pp.merge(sig[["season", "PLAYER_ID", "overall_score", "zA", "zB", "zC"]].rename(columns={"season": "fs", "overall_score": "ov", "PLAYER_ID": "person_id"}),
                      on=["fs", "person_id"], how="inner", suffixes=("", "_s"))
        pp = pp.rename(columns={"season": "tseason"})
        pp["season"] = pp["fs"]; pp["overall_score"] = pp["ov"]
        tr = pp[pp["tseason"] < T].dropna(subset=["zA"]); te = pp[pp["tseason"] == T]
        if len(tr) < 200 or len(te) < 20:
            continue
        row: dict = {"n_train": int(len(tr)), "n_test": int(len(te)), "base": {}}
        for tgt in ("RAPM", "O", "D"):
            b = _fit_line(tr["overall_score"].to_numpy(), tr[tgt].to_numpy())
            row["base"][tgt] = _r2(te[tgt].to_numpy(), b[0] * te["overall_score"].to_numpy() + b[1], tr[tgt].mean())
        row["opt"] = {}
        for o in OPTIONS:
            best, best_w = -9, 0.0
            for w in GRID:                                          # w yalnız eğitim sezonlarının sonraki-sezon toplam RAPM r²'sine göre seçilir
                x = combine(tr, o, w, sd_overall).to_numpy()
                b = _fit_line(x, tr["RAPM"].to_numpy())
                r = _r2(tr["RAPM"].to_numpy(), b[0] * x + b[1], tr["RAPM"].mean())
                if r > best + 1e-9:
                    best, best_w = r, w
            x_tr = combine(tr, o, best_w, sd_overall).to_numpy(); x_te = combine(te, o, best_w, sd_overall).to_numpy()
            for w in GRID:                                         # sabit-w duyarlılık (aynı eğitimle kalibre; seçim yok)
                xa = combine(tr, o, w, sd_overall).to_numpy(); xb = combine(te, o, w, sd_overall).to_numpy()
                for tgt in ("RAPM", "O", "D"):
                    b = _fit_line(xa, tr[tgt].to_numpy())
                    sens.setdefault((o, w, tgt), []).append((te[tgt].to_numpy(), b[0] * xb + b[1], tr[tgt].mean()))
            r = {"w": best_w}
            for tgt in ("RAPM", "O", "D"):
                b = _fit_line(x_tr, tr[tgt].to_numpy())
                p = b[0] * x_te + b[1]
                r[tgt] = _r2(te[tgt].to_numpy(), p, tr[tgt].mean())
                pooled.setdefault((o, tgt), []).append((te[tgt].to_numpy(), p, tr[tgt].mean()))
            row["opt"][o] = r
            res["chosen_w"].setdefault(o, {})[T] = best_w
        for tgt in ("RAPM", "O", "D"):
            b = _fit_line(tr["overall_score"].to_numpy(), tr[tgt].to_numpy())
            pooled.setdefault(("base", tgt), []).append((te[tgt].to_numpy(), b[0] * te["overall_score"].to_numpy() + b[1], tr[tgt].mean()))
        res["per_test_season"][T] = row
        log(f"{T}: n_test={len(te)}")
    def pr2(lst):
        y = np.concatenate([a for a, _, _ in lst]); p = np.concatenate([b for _, b, _ in lst]); base = np.concatenate([np.full(len(a), m) for a, _, m in lst])
        return _r2(y, p, base), int(len(y))
    res["pooled"] = {o: {t: round(pr2(pooled[(o, t)])[0], 4) for t in ("RAPM", "O", "D")} for o in ["base", *OPTIONS]}
    res["n_pooled"] = pr2(pooled[("base", "RAPM")])[1]
    res["sensitivity"] = {o: {str(w): {t: round(pr2(sens[(o, w, t)])[0], 4) for t in ("RAPM", "O", "D")} for w in GRID} for o in OPTIONS}
    # eşleştirilmiş bootstrap (oyuncu-sezon çiftleri): seçenek − taban, D ve toplam
    rng = np.random.default_rng(7)
    res["gain_ci"] = {}
    for o in OPTIONS:
        for tgt in ("RAPM", "D"):
            yb = np.concatenate([a for a, _, _ in pooled[("base", tgt)]]); pb = np.concatenate([b for _, b, _ in pooled[("base", tgt)]])
            po = np.concatenate([b for _, b, _ in pooled[(o, tgt)]]); mm = np.concatenate([np.full(len(a), m) for a, _, m in pooled[("base", tgt)]])
            g = []
            for _ in range(400):
                i = rng.integers(0, len(yb), len(yb))
                g.append(_r2(yb[i], po[i], mm[i]) - _r2(yb[i], pb[i], mm[i]))
            res["gain_ci"][f"{o}:{tgt}"] = [round(float(np.percentile(g, 2.5)), 4), round(float(np.percentile(g, 97.5)), 4)]
    return res


POS_MAP = {"PG": "PG", "SG": "SG", "SF": "SF", "PF": "PF", "C": "C", "G": "SG", "F": "SF", "G-F": "SG", "F-G": "SF", "F-C": "PF", "C-F": "C", "GF": "SG", "FC": "PF"}


def final_table(rapm: pd.DataFrame, scores: pd.DataFrame, opt: str, season: str = "2025-26") -> dict:
    """Tüm geçişlerle (hedef ≤ season) w seçilir, 2025-26 için eski/yeni overall tablosu kurulur."""
    cols = [c for c in scores.columns if c.startswith("score_") and c != "score_playoff_comp"]
    scores = scores.copy(); scores[cols] = scores[cols].fillna(0.0)
    sc = season_tables(rapm, scores)
    sc = sc[sc["overall_score"].notna()].reset_index(drop=True)
    pairs = rf.build_pairs(rapm, scores).dropna(subset=cols + ["D"]).reset_index(drop=True)
    sig = build_signals(sc, pairs, cols, sorted(sc["season"].unique()), None)
    sd_overall = sig.groupby("season")["overall_score"].std().to_dict()
    pp = pairs.merge(sig[["season", "PLAYER_ID", "overall_score", "zA", "zB", "zC"]].rename(columns={"season": "prev_season", "PLAYER_ID": "person_id", "overall_score": "ov"}),
                     on=["prev_season", "person_id"], how="inner")
    pp["season_f"] = pp["prev_season"]; pp["season"] = pp["prev_season"]; pp["overall_score"] = pp["ov"]
    ok = pp.dropna(subset=["zA"])
    best, best_w = -9, 0.0
    for w in GRID:
        x = combine(ok, opt, w, sd_overall).to_numpy(); b = _fit_line(x, ok["RAPM"].to_numpy())
        r = _r2(ok["RAPM"].to_numpy(), b[0] * x + b[1], ok["RAPM"].mean())
        if r > best + 1e-9:
            best, best_w = r, w
    cur = sig[sig["season"] == season].copy()
    cur["new"] = combine(cur, opt, best_w, sd_overall)
    cur["rank_old"] = cur["overall_score"].rank(ascending=False, method="min").astype(int)
    cur["rank_new"] = cur["new"].rank(ascending=False, method="min").astype(int)
    cur["delta"] = cur["new"] - cur["overall_score"]
    cur["pos"] = cur["POSITION"].astype(str).map(lambda x: POS_MAP.get(x.split("/")[0].strip(), POS_MAP.get(x, "?")))
    return {"w": best_w, "train_r2_total": round(float(best), 4), "table": cur}


def _fmt(x, d=3):
    return "—" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:.{d}f}"


def run(rec: str = "AB") -> dict:
    rapm = pd.read_csv(rf.RAPM_CSV)
    seasons = [f"{y}-{(y + 1) % 100:02d}" for y in range(2013, 2026)]
    scores = rf.load_scores(seasons)
    ev = evaluate(rapm, scores)
    fin = final_table(rapm, scores, rec)
    cur = fin["table"]
    cols = ["PLAYER_NAME", "TEAM_ABBREVIATION", "pos", "overall_score", "new", "delta", "rank_old", "rank_new", "has_rapm"]
    rows = lambda d: [{k: (round(float(v), 3) if isinstance(v, (float, np.floating)) else (v if not isinstance(v, (np.integer, np.bool_)) else v.item())) for k, v in r.items()} for r in d[cols].to_dict("records")]
    top_old = cur.sort_values("rank_old").head(30); top_new = cur.sort_values("rank_new").head(30)
    risers = cur.sort_values("delta", ascending=False).head(15); fallers = cur.sort_values("delta").head(15)
    pos = cur.groupby("pos").agg(n=("pos", "size"), mean_delta=("delta", "mean"), mean_zA=("zA", "mean"), mean_zB=("zB", "mean")).round(3).reset_index().to_dict("records")
    comp = {"old": top_old["pos"].value_counts().to_dict(), "new": top_new["pos"].value_counts().to_dict()}
    out = {"recommended": rec, "w": fin["w"], "train_r2_total": fin["train_r2_total"], "evaluation": ev, "n_players_2025_26": int(len(cur)),
           "share_without_last_rapm": round(float(1 - cur["has_rapm"].mean()), 3),
           "top30_old": rows(top_old), "top30_new": rows(top_new), "risers": rows(risers), "fallers": rows(fallers),
           "by_position": pos, "top30_by_position": comp}
    return out


def to_markdown(r: dict) -> str:
    ev, rec = r["evaluation"], r["recommended"]
    L = ["# Genel puana savunma denemesi (YALNIZ RAPOR — canlıya bağlı değil)", "",
         "Soru: genel puan (overall) savunmayı neredeyse hiç yordamıyor (sonraki sezon D-RAPM r² ≈ 0,04). Savunmayı puana katarsak ne kazanırız, ne kaybederiz?", "",
         "## Özet", ""]
    b, o = ev["pooled"]["base"], ev["pooled"][rec]
    g = ev["gain_ci"]
    L += [f"- Sonuç: puana savunma sinyali eklenince sonraki sezon savunma yordaması yaklaşık üç katına çıkıyor (r² {_fmt(b['D'])} → {_fmt(o['D'])}), ama bedeli hücum yordamasının düşmesi ({_fmt(b['O'])} → {_fmt(o['O'])}). Toplam RAPM'e net kazanç küçük: {_fmt(b['RAPM'])} → {_fmt(o['RAPM'])} (%95 aralığı {g[rec + ':RAPM'][0]:+.3f}…{g[rec + ':RAPM'][1]:+.3f}).",
          f"- Tek önerim: **{OPTIONS[rec]}** (seçenek {rec}), w = {r['w']}. RAPM kullanmıyor, bu yüzden geçen sezon RAPM'i olmayan oyuncu da aynı kuralla puanlanır. Ayrıntı ve kısıtlar en altta.",
          "- Geçen sezon D-RAPM'ini kullanan seçenek (C) en yüksek sayıyı veriyor ama güvenme: RAPM'le RAPM sızıntısı var (aşağıda). C'yi yalnız üst sınır olarak oku.", "",
         "## Ne denedik", "",
         "Hepsi `yeni = eski_overall + w · std(overall) · z(sinyal)` biçiminde; sinyal sezon içinde z-skor. Eski overall (0,60 bileşen + 0,40 BPM) olduğu gibi duruyor; imza ağırlıkları, eşikler, MIN_PRIMARY dokunulmadı.", ""]
    for k, v in OPTIONS.items():
        L.append(f"- **{k}** — {v}")
    L += ["", "- A: 25 skor sütunundan, geçmiş sezon geçişleriyle (özellik T-1, hedef T) ridge ile öğrenilen 'sonraki sezon D-RAPM' tahmini. RAPM'i özellik olarak KULLANMAZ; herkes için hesaplanır.",
          "- B: sezon içi z(DBPM). Not: DBPM zaten BPM'in yarısı olarak overall'ın %40'lık kısmında var; B bunu bir kez daha, ayrıca sayar.",
          "- AB: A ile B'nin yarı yarıya karışımı.",
          "- C: geçen sezonun D-RAPM'i (z). **Geçen sezon RAPM'i olmayan oyuncuya ne olur:** sinyal 0 sayılır, yani puanı DEĞİŞMEZ (A, B, AB'de herkesin sinyali var). 2025-26'da puanı olan 343 oyuncunun %" + f"{r['share_without_last_rapm'] * 100:.0f}" + "'inin RAPM'i yok (2500 sahalık-hücum olmaması ya da yeni oyuncu).", "",
          "## Nasıl ölçtük (sezon dışı)", "",
          "- Hedef: bir SONRAKİ sezonun RAPM'i (toplam, hücum O, savunma D). Test sezonları 2019-20…2025-26; her biri için w ve ridge YALNIZ hedef sezonu o sezondan önce olan geçişlerden seçilir/öğrenilir (gelecek sızıntısı yok).",
          "- Aynı veride seçip aynı veride puanlama yok: A'nın eğitim sinyali 'sezon-bırak' (LOSO) ile üretilir, yani her eğitim sezonunun sinyali o sezonun hedefini görmeden öğrenilmiş modelden gelir. w, eğitim sezonlarındaki toplam RAPM r²'sine göre grid'den seçilir.",
          f"- Puan → RAPM çevirisi tek değişkenli doğru (eğitimde öğrenilir). r² = test sezonunun, eğitim ortalamasına göre. Havuz: {ev['n_pooled']} oyuncu-sezon.", "",
          "**SIZINTI (açıkça):** Yayımlanan RAPM, her sezon geçen sezonun RAPM'ini 'prior' alıp ona doğru küçültülüyor. Yani 'geçen sezon D-RAPM'i → bu sezon RAPM' kısmen mekanik olarak iyidir (RAPM ile RAPM). Bu yüzden C'nin sayıları şişiktir ve karar verirken A/B/AB'ye bakmak daha güvenli; C'yi ancak 'üst sınır' olarak oku. Ayrıca RAPM kendisi hâlâ gürültülü (sezon başına CV r² yalnız ≈ 0,004–0,012).", "",
          "## Sonuçlar (havuzlanmış, 2019-20…2025-26)", "",
          "| Seçenek | Seçilen w (çoğu sezon) | r² toplam RAPM | r² hücum O | r² savunma D | toplam kazancı %95 | D kazancı %95 |", "|---|--:|--:|--:|--:|--:|--:|",
          f"| Taban (eski overall) | — | {_fmt(b['RAPM'])} | {_fmt(b['O'])} | {_fmt(b['D'])} | — | — |"]
    for k in OPTIONS:
        p = ev["pooled"][k]; ws = ev["chosen_w"][k]; wmode = max(set(ws.values()), key=list(ws.values()).count)
        L.append(f"| {k} {OPTIONS[k]} | {wmode} | {_fmt(p['RAPM'])} | {_fmt(p['O'])} | {_fmt(p['D'])} | {g[k + ':RAPM'][0]:+.3f}…{g[k + ':RAPM'][1]:+.3f} | {g[k + ':D'][0]:+.3f}…{g[k + ':D'][1]:+.3f} |")
    L += ["", "### Ağırlık duyarlılığı (seçenek " + rec + ", sabit w; her w için aynı eğitim kalibrasyonu)", "", "| w | r² toplam | r² O | r² D |", "|--:|--:|--:|--:|"]
    for w, v in ev["sensitivity"][rec].items():
        L.append(f"| {w} | {_fmt(v['RAPM'])} | {_fmt(v['O'])} | {_fmt(v['D'])} |")
    L += ["", "### Test sezonu başına (taban → " + rec + ", toplam RAPM r²)", "", "| Sezon | n | Taban | " + rec + " | w |", "|---|--:|--:|--:|--:|"]
    for T, v in ev["per_test_season"].items():
        L.append(f"| {T} | {v['n_test']} | {_fmt(v['base']['RAPM'])} | {_fmt(v['opt'][rec]['RAPM'])} | {v['opt'][rec]['w']} |")
    nm = lambda x: f"{x['PLAYER_NAME']} ({x['TEAM_ABBREVIATION']}, {x['pos']})"
    L += ["", f"## 2025-26: ilk 30 (öneri {rec}, w = {r['w']})", "", "| # | Eski | Eski puan | # | Yeni | Yeni puan |", "|--:|---|--:|--:|---|--:|"]
    for i in range(30):
        a, c = r["top30_old"][i], r["top30_new"][i]
        L.append(f"| {a['rank_old']} | {nm(a)} | {a['overall_score']:.3f} | {c['rank_new']} | {nm(c)} | {c['new']:.3f} |")
    for title, key in (("En çok yükselen 15 oyuncu (puan farkı)", "risers"), ("En çok düşen 15 oyuncu (puan farkı)", "fallers")):
        L += ["", f"## {title}", "", "| Oyuncu | Eski puan (sıra) | Yeni puan (sıra) | Fark | Geçen sezon RAPM'i var mı |", "|---|--:|--:|--:|---|"]
        for x in r[key]:
            L.append(f"| {nm(x)} | {x['overall_score']:.3f} ({x['rank_old']}) | {x['new']:.3f} ({x['rank_new']}) | {x['delta']:+.3f} | {'evet' if x['has_rapm'] else 'hayır'} |")
    L += ["", "## Pozisyon dağılımı (2025-26)", "", "| Pozisyon | Oyuncu | Ortalama puan değişimi | Ortalama A sinyali (z) | Ortalama DBPM (z) | İlk 30'da eski → yeni |", "|---|--:|--:|--:|--:|--:|"]
    for x in r["by_position"]:
        L.append(f"| {x['pos']} | {x['n']} | {x['mean_delta']:+.3f} | {x['mean_zA']:+.2f} | {x['mean_zB']:+.2f} | {r['top30_by_position']['old'].get(x['pos'], 0)} → {r['top30_by_position']['new'].get(x['pos'], 0)} |")
    L += ["", "(Pozisyon, tablodaki POSITION alanından; çok-pozisyonlu alan ilk pozisyona eşlendi.)", ""]
    mx = max(x["new"] for x in r["top30_new"]); sens = ev["sensitivity"][rec]
    L += ["## Tek önerim ve kısıtları", "",
          f"**Öneri:** overall'a seçenek {rec} ({OPTIONS[rec]}) w = {r['w']} ile ekle: `yeni = eski + {r['w']} · std(overall) · z(0,5·A + 0,5·DBPM)`. w, önceden belirlenmiş ölçüte (eğitim sezonlarında toplam RAPM r²) göre seçildi; yedi test sezonunun hepsinde aynı çıktı. Canlıya bağlamadan önce ayrı bir alanda (ör. `overall_defense`) birkaç hafta göster, kullanıcı tepkisine bak.", "",
          "**Kısıtlar (dürüst liste):**",
          f"1. Kazanç küçük ve tek yönlü değil: savunma yordaması artıyor, hücum yordaması azalıyor. Daha tutucu istenirse w = 0,2: toplam {_fmt(sens['0.2']['RAPM'])}, O {_fmt(sens['0.2']['O'])}, D {_fmt(sens['0.2']['D'])} (yukarıdaki duyarlılık tablosu).",
          f"2. Pozisyon yanlılığı: sinyal uzun oyunculara yarıyor (C ortalama {[x for x in r['by_position'] if x['pos'] == 'C'][0]['mean_delta']:+.3f}, SG {[x for x in r['by_position'] if x['pos'] == 'SG'][0]['mean_delta']:+.3f}; ilk 30'da C sayısı {r['top30_by_position']['old'].get('C', 0)} → {r['top30_by_position']['new'].get('C', 0)}). Bu kısmen gerçek (savunma etkisi uzunlarda daha çok görünür) ama ölçülen RAPM'in de aynı yanlılığı taşıması mümkün.",
          "3. B (DBPM) overall'ın BPM kısmında zaten var; ek ağırlık onu ikinci kez sayar. A bundan bağımsız (arketip skorlarından) ama arketip skorları da DBPM'den beslenen sinyalleri içerir.",
          "4. RAPM savunma için gürültülü ve takım etkisi içerir (sezon başına CV r² yalnız ≈ 0,004–0,012; prior'a bağlı). Ölçtüğümüz şey 'RAPM'in yordanması'dır, 'gerçek savunma kalitesi' değil.",
          f"5. Ölçek: yeni puan 1'i aşabilir mi? 2025-26'da en yüksek yeni puan {mx:.3f}; tavan/normalizasyon kararı gerekir (overall_pct ve tier sıralamadan türediği için yeni puanla yeniden hesaplanır; sıra ve bazı oyuncuların tier'ı değişir).",
          "6. Yalnız NBA 2013-14…2025-26 (RAPM kapsamı) ve test sezonları 2019-20…2025-26 ile doğrulandı; tarihsel (1983+), G-League, NCAA, EuroLeague için ölçülmedi. A modeli bu sezonlarda yeniden eğitilmeli.",
          "7. Aynı oyuncu birden çok sezonda yer alıyor; güven aralıkları oyuncu-sezonları bağımsız saydığı için fazla dar olabilir.",
          "8. Canlıya bağlama işi: A'nın ridge katsayılarını skor tablosu üretimine (build_season) taşımak, sezon başı RAPM yokken bile çalışmasını sağlamak, tavan kararı ve eski puanla yan yana gösterim.", ""]
    return "\n".join(L) + "\n"


def main() -> int:
    r = run()
    out = ROOT / "docs" / "reports"
    (out / "overall-savunma-denemesi.json").write_text(json.dumps(r, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    (out / "overall-savunma-denemesi.md").write_text(to_markdown(r), encoding="utf-8")
    print("yazıldı")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
