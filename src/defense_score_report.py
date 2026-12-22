# -*- coding: utf-8 -*-
"""Savunma puanı raporu (docs/reports/savunma-puani.{md,json}). YALNIZ RAPOR; canlıya bağlı değil.
Ölçüt: puanın KENDİSİ (sezon içi 0-100 persantil) bir SONRAKİ sezonun D-RAPM'ini ne kadar açıklıyor. İleri zincir: test sezonu T için doğrusal kalibrasyon
ve A modeli YALNIZ hedef sezonu < T geçişlerle öğrenilir (A'nın eğitim sinyali sezon-bırak); test sezonları 2019-20…2025-26 (RAPM olan son hedef).
Sızıntı notu: yayımlanan RAPM geçen sezonu prior aldığı için 'geçen sezon D-RAPM' referansı mekanik olarak iyi görünür; yalnız bakmak için eklidir."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "config")]
from src import rapm_forecast as rf                      # noqa: E402
from src import overall_defense_trial as odt             # noqa: E402
from src import defense_score as ds                      # noqa: E402

TEST_FROM = "2019-20"
FLOOR_BUCKETS = [(0, 350), (350, 700), (700, 1400), (1400, 99999)]


def _nxt(s: str) -> str:
    y = int(s[:4]) + 1
    return f"{y}-{(y + 1) % 100:02d}"


def _pct(s: pd.Series) -> pd.Series:
    return s.rank(pct=True, method="average") * 100


def _spearman(a, b) -> float:
    return float(pd.Series(a).rank().corr(pd.Series(b).rank()))


def _r2(y, p, base):
    return odt._r2(y, p, base)


def _tables(scores: pd.DataFrame, eligible_only: bool, proxy: bool = False) -> pd.DataFrame:
    sc = scores.copy()
    cols = ds.feature_cols(sc)
    sc[cols] = sc[cols].fillna(0.0)
    sc["pos5"] = ds.pos5(sc["POSITION"])
    sc["tot_min"] = sc["GP"].fillna(0) * sc["MIN"].fillna(0)
    from score_compat import evidence_labels
    ev = []
    for s, g in sc.groupby("season"):
        frac = float(min(1.0, max(0.15, g["GP"].max() / 82.0)))
        ev.append(pd.Series(evidence_labels(g["tot_min"].to_numpy(), frac), index=g.index))
    sc["ev"] = pd.concat(ev).reindex(sc.index)
    if proxy:
        from compute_bpm import compute_bpm
        parts = []
        for s, g in sc.groupby("season"):
            parts.append(compute_bpm(g.drop(columns=["OBPM", "DBPM", "BPM"], errors="ignore"))[["DBPM"]].rename(columns={"DBPM": "DBPM_p"}))
        sc["DBPM"] = pd.concat(parts).reindex(sc.index)["DBPM_p"]
    if eligible_only:
        sc = sc[sc["ev"] != "low"]
    sc = sc[sc["DBPM"].notna() & sc["overall_score"].notna()].reset_index(drop=True)
    sc["zB"] = sc.groupby("season")["DBPM"].transform(ds._z)
    return sc


def _variants(sig: pd.DataFrame) -> pd.DataFrame:
    sig = sig.copy()
    sig["zAB"] = 0.5 * sig["zA"] + 0.5 * sig["zB"]
    for v, col in (("A", "zA"), ("B", "zB"), ("AB", "zAB"), ("OV", "overall_score")):
        sig["p" + v] = sig.groupby("season")[col].transform(_pct)
        sig["pp" + v] = sig.groupby(["season", "pos5"])[col].transform(lambda x: _pct(x) if len(x) >= 8 else np.nan)
    return sig


def evaluate(rapm: pd.DataFrame, scores: pd.DataFrame, proxy: bool = False, eligible_only: bool = True, log=lambda m: None) -> dict:
    cols = ds.feature_cols(scores)
    scores = scores.copy(); scores[cols] = scores[cols].fillna(0.0)
    sc = _tables(scores, eligible_only, proxy)
    r = rapm[["season", "person_id", "D"]].copy(); r["zC"] = r.groupby("season")["D"].transform(odt._z)
    sc = sc.merge(r[["season", "person_id", "zC"]].rename(columns={"person_id": "PLAYER_ID"}), on=["season", "PLAYER_ID"], how="left")
    sc["zC"] = sc["zC"].fillna(0.0)
    pairs = rf.build_pairs(rapm, scores).dropna(subset=cols + ["D"]).reset_index(drop=True)
    fseasons = sorted(sc["season"].unique())
    tests = [t for t in sorted(pairs["season"].unique()) if t >= TEST_FROM]
    rows = []
    for T in tests:
        sig = _variants(odt.build_signals(sc, pairs, cols, fseasons, T))
        sig["pC"] = sig.groupby("season")["zC"].transform(_pct)
        m = pairs.rename(columns={"season": "tseason"}).merge(
            sig[["season", "PLAYER_ID", "pos5", "tot_min", "pA", "pB", "pAB", "pOV", "pC", "ppA", "ppB", "ppAB", "ppOV"]].rename(columns={"season": "prev_season", "PLAYER_ID": "person_id"}),
            on=["prev_season", "person_id"], how="inner").dropna(subset=["pA"])
        tr, te = m[m["tseason"] < T], m[m["tseason"] == T]
        if len(tr) < 200 or len(te) < 20:
            continue
        te = te.copy(); te["T"] = T
        for v in ("A", "B", "AB", "OV", "C"):
            for tg in ("D", "RAPM"):
                b = odt._fit_line(tr["p" + v].to_numpy(), tr[tg].to_numpy())
                te[f"fit_{v}_{tg}"] = b[0] * te["p" + v] + b[1]; te[f"base_{tg}"] = tr[tg].mean()
        for v in ("AB",):
            b = odt._fit_line(tr["pp" + v].fillna(50).to_numpy(), tr["D"].to_numpy())
            te["fit_ABpos_D"] = b[0] * te["pp" + v].fillna(50) + b[1]
        rows.append(te); log(f"{T}: {len(te)}")
    te = pd.concat(rows, ignore_index=True)
    out: dict = {"n_test": int(len(te)), "test_seasons": sorted(te["T"].unique().tolist()), "r2": {}, "spearman": {}, "per_season": {}}
    for v in ("A", "B", "AB", "OV", "C"):
        out["r2"][v] = {tg: round(_r2(te[tg].to_numpy(), te[f"fit_{v}_{tg}"].to_numpy(), te[f"base_{tg}"].to_numpy()), 4) for tg in ("D", "RAPM")}
        out["spearman"][v] = round(_spearman(te["p" + v], te["D"]), 4)
    out["r2"]["ABpos"] = {"D": round(_r2(te["D"].to_numpy(), te["fit_ABpos_D"].to_numpy(), te["base_D"].to_numpy()), 4)}
    out["spearman"]["ABpos"] = round(_spearman(te["ppAB"].fillna(50), te["D"]), 4)
    for T, g in te.groupby("T"):
        out["per_season"][T] = {"n": int(len(g)), **{v: round(_r2(g["D"].to_numpy(), g[f"fit_{v}_D"].to_numpy(), g["base_D"].to_numpy()), 3) for v in ("A", "B", "AB")}}
    rng = np.random.default_rng(5); out["gain_ci"] = {}
    y = te["D"].to_numpy(); base = te["base_D"].to_numpy()
    for lab, p1, p0 in (("AB-B", "fit_AB_D", "fit_B_D"), ("A-B", "fit_A_D", "fit_B_D"), ("AB-A", "fit_AB_D", "fit_A_D")):
        a, b0 = te[p1].to_numpy(), te[p0].to_numpy(); g = []
        for _ in range(500):
            i = rng.integers(0, len(y), len(y)); g.append(_r2(y[i], a[i], base[i]) - _r2(y[i], b0[i], base[i]))
        out["gain_ci"][lab] = {"mean": round(float(np.mean(g)), 4), "lo": round(float(np.percentile(g, 2.5)), 4), "hi": round(float(np.percentile(g, 97.5)), 4)}
    # pozisyon yanlılığı: tüm-oyuncu vs pozisyon-içi
    pos = {}
    for p, g in te.groupby("pos5"):
        if len(g) < 25:
            continue
        pos[p] = {"n": int(len(g)), "mean_D_actual": round(float(g["D"].mean()), 3), "mean_score_all": round(float(g["pAB"].mean()), 1), "mean_score_pos": round(float(g["ppAB"].mean()), 1),
                  "bias_all": round(float((g["D"] - g["fit_AB_D"]).mean()), 3), "bias_pos": round(float((g["D"] - g["fit_ABpos_D"]).mean()), 3),
                  "spearman_within": round(_spearman(g["pAB"], g["D"]), 3)}
    out["by_position"] = pos
    # dakika tabanı: feature-sezon toplam dakikasına göre (eligible_only=False koşusunda anlamlı)
    bk = {}
    for lo, hi in FLOOR_BUCKETS:
        g = te[(te["tot_min"] >= lo) & (te["tot_min"] < hi)]
        if len(g) >= 15:
            bk[f"{lo}-{hi if hi < 99999 else '+'}"] = {"n": int(len(g)), "spearman_AB": round(_spearman(g["pAB"], g["D"]), 3), "spearman_B": round(_spearman(g["pB"], g["D"]), 3),
                                                       "r2_AB": round(_r2(g["D"].to_numpy(), g["fit_AB_D"].to_numpy(), g["base_D"].to_numpy()), 3)}
    out["minute_buckets"] = bk
    return out


def final(season: str = "2025-26") -> dict:
    rapm = pd.read_csv(rf.RAPM_CSV)
    scores = rf.load_scores([season])
    coefs = ds.load_coefs()
    cur = scores.copy().reset_index(drop=True)
    d = ds.compute(cur, coefs, explain=True)
    cur = pd.concat([cur, d], axis=1)
    cur["pos5"] = ds.pos5(cur["POSITION"])
    cur["tot_min"] = (cur["GP"] * cur["MIN"]).round()
    r = rapm[rapm["season"] == season][["person_id", "D", "poss_def"]].rename(columns={"person_id": "PLAYER_ID", "D": "D_rapm_same"})
    cur = cur.merge(r, on="PLAYER_ID", how="left")
    el = cur[cur["defense_score"].notna()].copy()
    el["rank"] = el["sig"].rank(ascending=False, method="min").astype(int)
    el["rapm_rank"] = el["D_rapm_same"].rank(ascending=False, method="min")
    cols = ["rank", "PLAYER_NAME", "TEAM_ABBREVIATION", "pos5", "defense_score", "defense_score_pos", "DBPM", "zA", "zB", "tot_min", "D_rapm_same", "rapm_rank", "defense_confidence"]
    def rows(df):
        out = []
        for _, x in df[cols].iterrows():
            out.append({k: (None if pd.isna(v) else (round(float(v), 2) if isinstance(v, (float, np.floating)) else (int(v) if isinstance(v, (np.integer,)) else v))) for k, v in x.items()})
        return out
    top = el.sort_values("rank").head(30); bot = el.sort_values("rank", ascending=False).head(15).sort_values("rank")
    per_pos = {p: rows(g.sort_values("rank").head(5)) for p, g in el.groupby("pos5") if p in ds.POS_MAP.values()}
    per_pos_in = {p: rows(g.sort_values("defense_score_pos", ascending=False).head(5)) for p, g in el.groupby("pos5") if p in ds.POS_MAP.values()}
    # göze ters gelenler: A ve B ayrışan + savunma puanı yüksek ama D-RAPM düşük (veya tersi)
    el["gap"] = (el["zA"] - el["zB"]).abs()
    el["rapm_gap"] = (el["defense_score"] - (100 - (el["rapm_rank"] / el["rapm_rank"].max() * 100))).abs()
    odd = pd.concat([el.sort_values("gap", ascending=False).head(4), el[el["rapm_rank"].notna()].sort_values("rapm_gap", ascending=False).head(4)]).drop_duplicates("PLAYER_ID").head(8)
    coef = pd.Series(coefs["coef"])
    mu = pd.Series(coefs["mu"]); sd = pd.Series(coefs["sd"])
    odds = []
    for _, x in odd.iterrows():
        z = ((pd.Series({c: x.get(c, 0.0) for c in coefs["features"]}).fillna(0) - mu) / sd)
        contrib = (z * coef).sort_values()
        odds.append({"name": x["PLAYER_NAME"], "pos": x["pos5"], "defense_score": x["defense_score"], "DBPM": x["DBPM"], "zA": round(float(x["zA"]), 2), "zB": round(float(x["zB"]), 2),
                     "D_rapm_same_season": None if pd.isna(x["D_rapm_same"]) else round(float(x["D_rapm_same"]), 2), "rapm_rank_of": int(el["rapm_rank"].notna().sum()),
                     "rapm_rank": None if pd.isna(x["rapm_rank"]) else int(x["rapm_rank"]), "tot_min": int(x["tot_min"]),
                     "up": [c.replace("score_", "") for c in contrib.index[::-1][:2]], "down": [c.replace("score_", "") for c in contrib.index[:2]]})
    return {"season": season, "n_scored": int(len(el)), "n_total": int(len(cur)), "notes": cur["defense_note"].value_counts(dropna=True).to_dict(),
            "top30": rows(top), "bottom15": rows(bot), "per_position_all": per_pos, "per_position_within": per_pos_in, "odd": odds,
            "pos_dist_top30": top["pos5"].value_counts().to_dict(), "mean_score_by_pos": el.groupby("pos5")["defense_score"].mean().round(1).to_dict(),
            "dbpm_real": ds.dbpm_is_real(cur)}


def run(log=lambda m: None) -> dict:
    rapm = pd.read_csv(rf.RAPM_CSV)
    scores = rf.load_scores([f"{y}-{(y + 1) % 100:02d}" for y in range(2013, 2026)])
    out = {"version": "1", "main": evaluate(rapm, scores, False, True, log)}
    log("proxy")
    out["proxy"] = evaluate(rapm, scores, True, True, log)
    log("floor")
    out["floor"] = evaluate(rapm, scores, False, False, log)
    out["final"] = final()
    out["coefs"] = {k: v for k, v in ds.load_coefs().items() if k not in ("mu", "sd", "coef")}
    return out


def _f(x, d=3):
    return "—" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:.{d}f}"


def _why(o: dict) -> str:
    zA, zB = o["zA"], o["zB"]
    pre = (f"Aynı sezon D-RAPM sırası {o['rapm_rank']}/{o['rapm_rank_of']}." if o["rapm_rank"] is not None
           else "Bu sezon D-RAPM'i yok (ölçüt için yeterli savunma sayısı yok).")
    pre += f" Arketip sinyalini yukarı çeken: {', '.join(o['up'])}; aşağı çeken: {', '.join(o['down'])}."
    rk = o["rapm_rank"]; n = o["rapm_rank_of"]
    if o["DBPM"] is not None and o["DBPM"] >= 2 and rk and rk > 0.5 * n:
        why = "DBPM kutu skorundan (ribaund, top çalma, blok) hesaplanır; yüksek DBPM takımın savunmasına gerçek etkiyi her zaman göstermez, bu yüzden puan D-RAPM'den çok iyi görünüyor"
    elif o["DBPM"] is not None and o["DBPM"] <= -1 and rk and rk < 0.4 * n:
        why = "DBPM düşük ama D-RAPM iyi: kutu skoruna yansımayan savunma (yer değiştirme, takım düzeni) puanda görünmüyor"
    elif rk and ((o["defense_score"] > 60 and rk < 0.4 * n) or (o["defense_score"] < 40 and rk > 0.6 * n)):
        why = "iki sinyal ve D-RAPM aynı yönde; puan tutarlı" + (f" (DBPM {o['DBPM']:+.1f} çok uç, puanı tek başına en aşağı çekiyor)" if abs(zB) > 3 else "")
    elif zA * zB < 0 and min(abs(zA), abs(zB)) > 0.4:
        why = "iki sinyal ters yönde (arketip sinyali ile DBPM birbirini götürüyor); puan ikisinin ortalaması"
    elif abs(zA - zB) > 1.2:
        hi, lo = ("arketip sinyali", "DBPM") if zA > zB else ("DBPM", "arketip sinyali")
        why = f"{hi} {lo}'den belirgin yüksek; puan ikisinin ortalaması" + (", D-RAPM de iyi olduğu için tutarlı" if rk and rk < 0.4 * n else "")
    elif rk and ((o["defense_score"] > 60 and rk > 0.6 * n) or (o["defense_score"] < 40 and rk < 0.4 * n)):
        why = "iki sinyal aynı yönde ama D-RAPM'le ayrışıyor; tek sezonluk gürültü olabilir" + (" ve dakikası az (az örnek, 'med' güven)" if o["tot_min"] < 1300 else "")
    elif o["tot_min"] < 1300:
        why = "dakikası az; puan az örnekle çıkıyor ('med' güven)"
    else:
        why = "iki sinyal ve D-RAPM tutarlı; ölçülen puan bu oyuncuda uç bir değeri doğru yansıtıyor"
    return f"{pre} Olası neden: {why}."


def _tbl(rows, extra=False):
    L = ["| # | Oyuncu | Takım | Poz. | Puan | Poz. içi | DBPM | D-RAPM sırası (aynı sezon) |", "|--:|---|---|---|--:|--:|--:|--:|"]
    for x in rows:
        L.append(f"| {x['rank']} | {x['PLAYER_NAME']} | {x['TEAM_ABBREVIATION']} | {x['pos5']} | {int(x['defense_score'])} | {int(x['defense_score_pos']) if x['defense_score_pos'] is not None else '—'} | {_f(x['DBPM'], 1)} | {int(x['rapm_rank']) if x['rapm_rank'] else '—'} |")
    return L


def to_markdown(r: dict) -> str:
    m, p, fl, fi = r["main"], r["proxy"], r["floor"], r["final"]
    r2, sp = m["r2"], m["spearman"]; g = m["gain_ci"]
    pos = m["by_position"]
    L = ["# Savunma puanı (hazırlık, canlıya BAĞLI DEĞİL)", "",
         "Bu bir ayrı puandır. Genel puan (overall), genel puan yüzdesi, seviye, ana arketip ve sıralamalar değişmez; bir testle kilitli.", "",
         "## Kısa sonuç", "",
         f"- **Puan:** sezon içi 0-100 sıra puanı. Sinyal = arketip savunma sinyali (A) ile DBPM'in (B) yarı yarıya karışımı (AB). RAPM puanın girdisi değildir, yalnız ölçüt olarak kullanılır.",
         f"- **Ne kadar açıklıyor:** puanın kendisi bir sonraki sezonun savunma RAPM'inin (D-RAPM) farkının yaklaşık **%{round(100 * r2['AB']['D'])}**'ini açıklıyor (sezon dışı test, {m['test_seasons'][0]}…{m['test_seasons'][-1]}, {m['n_test']} oyuncu-sezon). Genel puan aynı ölçüte yalnız %{round(100 * r2['OV']['D'])}.",
         f"- **A'nın katkısı:** DBPM tek başına %{round(100 * r2['B']['D'])}; A eklenince +{g['AB-B']['mean'] * 100:.1f} puan (%95 aralık {g['AB-B']['lo'] * 100:.1f} … {g['AB-B']['hi'] * 100:.1f}). Yani A **gerçekten ekliyor**. Ama DBPM'in A'nın üstüne katkısı sıfırdan ayırt edilemiyor (AB − A = {g['AB-A']['mean'] * 100:+.1f}, aralık {g['AB-A']['lo'] * 100:.1f} … {g['AB-A']['hi'] * 100:.1f}). Öneri: AB'yi tut (şeffaf bir kutu skoru sinyali kalır, genel isabet en iyi, toplam RAPM'de de en yüksek); A tek başına da olur ama istatistiksel fark yok.",
         f"- **Pozisyon:** kartta **tüm oyunculara göre** puanı göster, pozisyon içi puanı ikinci satır olarak ver (aşağıda gerekçe).",
         f"- **Az dakika:** evidence 'low' olanlarda puan yok (not: `low_minutes`); 'med' puanla gelir ('med' güven); 'high' tam güven.",
         f"- **Gerçek DBPM yoksa (proxy):** puan üretilmez, `defense_note = proxy_dbpm`. Önemli bulgu: proxy ile ölçülen isabet DÜŞMÜYOR, tersine yükseliyor (aşağıda). Bu yüzden kararı sana bırakıyorum; kapalı ve bir bayrakla açılabilir.", "",
         "## 1. Puanın kendisi sonraki sezon D-RAPM'ini ne kadar açıklıyor", "",
         "Ölçüt: puan (0-100) → doğrusal kalibrasyon yalnız önceki sezonlarla → sonraki sezon D-RAPM. Test sezonu için A modeli de yalnız önceki hedeflerle öğrenilir (A'nın eğitim sinyali sezon-bırak). Her test sezonu ayrı ayrı sınandı, havuz sonucu aşağıda.", "",
         "| Puan | D-RAPM açıklanan (r²) | Sıra korelasyonu | Toplam RAPM r² |", "|---|--:|--:|--:|"]
    for k, lab in (("B", "DBPM tek başına (taban)"), ("A", "A: arketip savunma sinyali"), ("AB", "AB: ikisinin karışımı (önerilen)"), ("OV", "Genel puan (şimdiki overall)"), ("C", "Geçen sezonun D-RAPM'i (yalnız bakmak için, sızıntılı)")):
        L.append(f"| {lab} | {r2[k]['D']:.3f} | {sp[k]:.3f} | {r2[k]['RAPM']:.3f} |")
    L += ["", f"Fark ve %95 güven aralığı (oyuncu-sezon çiftlerinde bootstrap, D-RAPM r²): AB − DBPM = {g['AB-B']['mean']:+.3f} [{g['AB-B']['lo']:+.3f}, {g['AB-B']['hi']:+.3f}]; A − DBPM = {g['A-B']['mean']:+.3f} [{g['A-B']['lo']:+.3f}, {g['A-B']['hi']:+.3f}]; AB − A = {g['AB-A']['mean']:+.3f} [{g['AB-A']['lo']:+.3f}, {g['AB-A']['hi']:+.3f}].", "",
          "Sezon sezon (AB / A / DBPM, r²): " + "; ".join(f"{t} {v['AB']:.2f}/{v['A']:.2f}/{v['B']:.2f} (n={v['n']})" for t, v in m["per_season"].items()) + ".", "",
          "Uyarı: 'geçen sezonun D-RAPM'i' satırı sızıntılıdır (yayımlanan RAPM geçen sezonu başlangıç olarak kullanıp ona doğru küçülüyor), yalnız tavanı görmek için eklidir. RAPM'i olmayan oyuncuda kullanılamaz.", "",
          "## 2. Pozisyon yanlılığı: tüm oyunculara göre mi, pozisyon içi mi?", "",
          f"Gerçek D-RAPM pozisyona göre farklı: ortalama {', '.join(f'{k} {v['mean_D_actual']:+.2f}' for k, v in pos.items())}. Yani pivotlar gerçekten daha iyi savunma yapıyor görünüyor. Pozisyon içi puan bu farkı siler (herkesin ortalaması ~53 olur); tüm-oyuncu puanı korur.", "",
          "| Pozisyon | n | Gerçek D-RAPM ort. | Ort. puan (tümü) | Ort. puan (poz. içi) | Hata ort. (tümü) | Hata ort. (poz. içi) | Poz. içi sıra korelasyonu |", "|---|--:|--:|--:|--:|--:|--:|--:|"]
    for k, v in pos.items():
        L.append(f"| {k} | {v['n']} | {v['mean_D_actual']:+.2f} | {v['mean_score_all']:.0f} | {v['mean_score_pos']:.0f} | {v['bias_all']:+.2f} | {v['bias_pos']:+.2f} | {v['spearman_within']:.2f} |")
    L += ["", f"Genel isabet: tüm-oyuncu puanı D-RAPM'in %{round(100 * r2['AB']['D'])}'ini, pozisyon içi puan %{round(100 * r2['ABpos']['D'])}'ini açıklıyor (sıra korelasyonu {sp['AB']:.2f} / {sp['ABpos']:.2f}). Pozisyon içi puan her pozisyonda ±0.2-0.4'e varan sistematik hata bırakıyor (guardları fazla, pivotları az puanlıyor); tüm-oyuncu puanında hata ±0.15 içinde.",
          "", "**Tek öneri:** kartta ana puan olarak `defense_score` (tüm oyunculara göre). `defense_score_pos` yalnız 'pozisyonunda kaçıncı' ikinci bilgisi olarak. Not: tüm-oyuncu puanında pivotlar öne çıkar (ilk 30'un yarısına yakını); bu bir hata değil, ölçülen gerçek (ama arayüzde bir not iyi olur). Pozisyon sağlam sezon olan 2025-26 B-Ref pozisyonudur; test havuzundaki eski sezonlarda da B-Ref pozisyonu var.", "",
          "## 3. Az dakika oynayanlar", "",
          "Sonraki sezon D-RAPM'i yalnız çok oynayanlar için var; bu yüzden düşük dakikalı oyuncuların isabeti ölçülemiyor (350 dakika altı ve 350-700 aralığında test örneği 15'in altında kaldı). Ölçülebilen aralıklar:", "",
          "| Toplam dakika (özellik sezonu) | n | Sıra korelasyonu AB | DBPM | r² AB |", "|---|--:|--:|--:|--:|"]
    for k, v in fl["minute_buckets"].items():
        L.append(f"| {k} | {v['n']} | {v['spearman_AB']:.2f} | {v['spearman_B']:.2f} | {v['r2_AB']:.2f} |")
    L += ["", "Karar: mevcut evidence alanıyla birebir uyumlu. `evidence = low` (toplam dakika 700×sezon oranı altı) → puan yok, `defense_note = low_minutes`. `med` (700-1400) → puan var, `defense_confidence = med` (isabet yüksek dakikalıdan düşük değil, örnek az). `high` → `high`. Puan ve persantil yalnız uygun oyuncular arasında hesaplanır; 2025-26'da 582 oyuncunun " f"{fi['n_scored']}'ine puan verilir, geri kalan {fi['n_total'] - fi['n_scored']}'i low_minutes.", "",
          "## 4. Gerçek DBPM yoksa (proxy)", "",
          "2026-27'nin şu anki hâlinde DBPM proxy (iki ondalık). Puan sessizce üretilmez: puan yok + `defense_note = proxy_dbpm`. Proxy tespiti: DBPM değerlerinin %90'ı tek ondalıksa gerçek B-Ref (proxy iki ondalık yazılıyor). Aynı eğitim ve test düzeni, yalnız DBPM yerine proxy DBPM konarak yeniden ölçüldü (proxy her sezon için kendi dağılımından hesaplandı, `compute_bpm`):", "",
          "| Sinyal | Gerçek DBPM ile r² | Proxy DBPM ile r² | Sıra korelasyonu (gerçek → proxy) |", "|---|--:|--:|--:|"]
    for k, lab in (("B", "DBPM tek başına"), ("AB", "AB karışımı")):
        L.append(f"| {lab} | {r2[k]['D']:.3f} | {p['r2'][k]['D']:.3f} | {sp[k]:.2f} → {p['spearman'][k]:.2f} |")
    L += ["", f"Beklenenin tersi: proxy isabeti düşürmüyor, artırıyor. Neden (olası): proxy DBPM'in içinde takımın sahadayken savunma rating'i (DEF_RATING) var; gerçek B-Ref DBPM ise yalnız kutu skoru tabanlı. DEF_RATING takım bağlamı taşıdığı için sonraki sezon D-RAPM ile de ilişkili. Bu proxy'yi yine de güvenilir yapmaz: proxy 'DBPM' değil başka bir şey ölçüyor ve 2026-27'de dağılımı henüz oturmadı (erken sezon, az maç). Önerim: proxy'de puanı KAPALI tut; açmak istersen `DEFENSE_SCORE_ALLOW_PROXY=1` ile puan gelir ama `defense_confidence = low` ve `defense_note = proxy_dbpm` kalır.", "",
          "## 5. Koefisyan dosyası, sürüm ve geçerlilik", "",
          "- Dosya: `data/defense_score_v1.json` (sürüm 1). İçinde 25 özellik adı, ortalama/sapma, ridge katsayıları, alpha, eğitim sezonları, satır sayısı, üretim komutu, karışım ağırlıkları ve kurallar.",
          f"- Eğitim: özellik sezonları {', '.join([r['coefs']['train_feature_seasons'][0], '…', r['coefs']['train_feature_seasons'][-1]])}; hedef sezonlar {r['coefs']['train_target_seasons'][0]} … {r['coefs']['train_target_seasons'][-1]}; {r['coefs']['n_rows']} oyuncu-sezon çifti; alpha {r['coefs']['alpha']:.0f}.",
          "- Üretim komutu: `python -m src.defense_score --train` (tam rapor: `python -m src.defense_score_report`).",
          "- RAPM özellik olarak kullanılmaz (testle kilitli: özellik adlarında rapm yok).",
          "- Geçerlilik: yalnız NBA, `player_scores` olan sezonlar (2013-14 → güncel), DBPM'i gerçek B-Ref olan sezonlar. Diğer ligler (G-League/NCAA/EuroLeague) için kapalı.",
          "- Yeniden eğitim: yeni sezon RAPM'i gelince komut tekrar koşulur, sürüm numarası artırılır.", "",
          "## 6. API alanları (bayrakla KAPALI)", "",
          "Bayrak: ortam değişkeni `DEFENSE_SCORE_ENABLED=1`. Kapalıyken yanıtlarda bu alanlar HİÇ yok (testle kilitli). Açıkken `/api/players`, `/api/players/{ad}/scores`, `/api/historical/{sezon}` ve `/api/historical/{sezon}/player/{ad}/scores` bu alanları taşır:", "",
          "| Alan | Tür | Anlamı |", "|---|---|---|",
          "| `defense_score` | tamsayı 0-100 veya null | Tüm uygun oyunculara göre sezon içi sıra puanı. Ana puan. |",
          "| `defense_score_pos` | tamsayı 0-100 veya null | Aynı pozisyondakilere göre. İkinci bilgi. |",
          "| `defense_confidence` | `high` / `med` / `low` / null | high/med = evidence; low = yalnız proxy açıkken. |",
          "| `defense_note` | metin veya null | Puan yoksa nedeni: `low_minutes`, `proxy_dbpm`, `no_dbpm`, `no_model`. Proxy açıkken puanla birlikte `proxy_dbpm`. |", "",
          "Kart metni önerisi (İngilizce): low_minutes → \"Not enough minutes\"; proxy_dbpm → \"Waiting for real DBPM\".", "",
          f"## 7. 2025-26 sonuçları ({fi['n_scored']} oyuncu puanlı, {fi['n_total']} oyuncu)", "", "### İlk 30", ""]
    L += _tbl(fi["top30"])
    L += ["", f"İlk 30'un pozisyon dağılımı: {', '.join(f'{k} {v}' for k, v in fi['pos_dist_top30'].items())}. Ortalama puan pozisyona göre: {', '.join(f'{k} {v:.0f}' for k, v in fi['mean_score_by_pos'].items())}.", "", "### Son 15", ""]
    L += _tbl(fi["bottom15"])
    L += ["", "### Pozisyon başına ilk 5 (tüm oyunculara göre sıra)", ""]
    for p_, rows in fi["per_position_all"].items():
        L += [f"**{p_}**", ""] + _tbl(rows) + [""]
    L += ["### Göze ters gelenler ve nedenleri", ""]
    for o in fi["odd"]:
        L.append(f"- **{o['name']}** ({o['pos']}): puan {int(o['defense_score'])}, DBPM {o['DBPM']:+.1f}, dakika {o['tot_min']}. {_why(o)}")
    L += ["", "## Kısıtlar", "",
          "- Ölçüt sonraki sezon D-RAPM'idir; RAPM'in kendisi gürültülü (az örnekli oyuncuda geniş hata payı) ve yayımlanan sürümü geçen sezonu başlangıç alır.",
          "- Puan sezon içi sıradır, mutlak seviye değildir; liglerin ve sezonların puanları birbirine kıyaslanmaz.",
          "- Test havuzu 2019-20 sonrası 7 sezon; 2019-20 ve 2020-21 kısa sezon (toplam dakika eşikleri sezon oranıyla küçülür).",
          "- 2026-27 henüz proxy DBPM'de; sezon içinde gerçek DBPM gelince (B-Ref birleşmesi çalışınca) puan kendiliğinden açılır.", ""]
    return "\n".join(L) + "\n"


def main() -> int:
    res = run(log=lambda m: print(m, flush=True))
    out = ROOT / "docs" / "reports"
    (out / "savunma-puani.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    (out / "savunma-puani.md").write_text(to_markdown(res), encoding="utf-8")
    print("yazıldı")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
