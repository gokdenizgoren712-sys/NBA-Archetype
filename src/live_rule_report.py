# -*- coding: utf-8 -*-
"""A2-3 — KULLANICININ GÖRDÜĞÜ kural üzerinde ölçüm (EK RAPOR; canlı formülü DEĞİŞTİRMEZ).

A2-2'deki "canlı protokol" (q = LİG KUANTİLİ) kullanıcının gördüğü kural DEĞİLDİR. Canlıda (kodla doğrulandı):
  • api/main.py active_modifiers + modifier filtresi, src/versatility.py _active_components: HAM skor (0–1) >= signatures.py'deki
    ELLE percentile_threshold. learned_thresholds.json'u okumazlar.
  • score_compat._pick_arch: learned_thresholds.json'daki değer HAM skor eşiği olarak kullanılır (score >= max(thr, MIN_PRIMARY=0.88));
    kuantil olarak değil. Kuantil kuralı yalnız engine.predict_components `positives`'inde — build_score_table onu çıktıya yazmaz.
Bu modül (1) bugünkü gerçek kuralın F1/Jaccard'ını, (2) eşikleri doğrudan HAM SKOR üzerinde öğrenip LOO/5-fold ile ölçer.

Kullanım:  python -m src.live_rule_report [--season 2025-26] [--out docs/reports]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
for _p in (ROOT / "src", ROOT / "config"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

GRID_RAW = np.round(np.arange(0.30, 0.9901, 0.01), 2)      # ham skor eşiği ızgarası


def _f1(pred: np.ndarray, truth: np.ndarray) -> float:
    tp = int((pred & truth).sum()); fp = int((pred & ~truth).sum()); fn = int((~pred & truth).sum())
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    return 2 * p * r / (p + r) if p + r else 0.0


def learn_raw(s: np.ndarray, truth: np.ndarray, grid=GRID_RAW, floor: float | None = None) -> float | None:
    """HAM skor eşiği: F1'i en yükselten eşiklerin MEDYANI (düz tepeli F1'de ilk-en-iyi yerine ortası: daha kararlı).
    n_true<2 ya da en iyi F1=0 → None (elle eşik kalır). floor: kural gereği alt sınır (ör. primary için MIN_PRIMARY)."""
    if int(truth.sum()) < 2:
        return None
    g = grid if floor is None else grid[grid >= floor]
    f = np.array([_f1(s >= t, truth) for t in g])
    if f.max() <= 0:
        return None
    return float(np.median(g[np.isclose(f, f.max())]))


def jaccard_mean(pred: dict, truth: dict, comps: list[str], n: int) -> float:
    out = []
    for i in range(n):
        p = {c for c in comps if pred[c][i]}; t = {c for c in comps if truth[c][i]}
        u = p | t
        out.append(len(p & t) / len(u) if u else 0.0)
    return float(np.mean(out))


def _folds(n: int, kind: str, seed: int = 0):
    idx = np.arange(n)
    if kind == "loo":
        return [np.array([i]) for i in idx]
    rng = np.random.default_rng(seed); rng.shuffle(idx)
    return [np.sort(a) for a in np.array_split(idx, int(kind.lstrip("k")))]


def run(league: pd.DataFrame, gt: dict, thr_manual: dict, comps: list[str], core: list[str], min_primary: float, seed: int = 0) -> dict:
    names = [n for n in gt if n in set(league["PLAYER_NAME"])]
    lg = league.set_index("PLAYER_NAME")
    sub = lg.loc[names]
    n = len(names)
    truth = {c: np.array([c in gt[nm] for nm in names]) for c in comps}
    val = [c for c in comps if truth[c].sum() >= 2]
    s40 = {c: sub[f"score_{c}"].to_numpy(float) for c in comps}
    s_all = {c: league[f"score_{c}"].to_numpy(float) for c in comps}

    # ── (2) bugünkü gerçek kural ────────────────────────────────────────────
    live_pred = {c: s40[c] >= thr_manual[c] for c in comps}                # aktif mi: ham >= elle eşik (API/versatility)
    prim = sub["primary_arch"].to_numpy()
    live_comp = dict(live_pred)
    for c in core:                                                         # core noun: primary_arch (kullanıcıya gösterilen afiş)
        live_comp[c] = prim == c
    rows = []
    for c in comps:
        r = {"component": c, "type": "core" if c in core else "modifier", "n_true": int(truth[c].sum()), "thr_manual": thr_manual[c],
             "league_active": int((s_all[c] >= thr_manual[c]).sum()), "F1_active_manual": round(_f1(live_pred[c], truth[c]), 3)}
        if c in core:
            r["league_primary"] = int((league["primary_arch"] == c).sum())
            r["F1_primary"] = round(_f1(live_comp[c], truth[c]), 3)
        rows.append(r)
    live = {"per_comp": rows,
            "macro_F1_active_manual": round(float(np.mean([_f1(live_pred[c], truth[c]) for c in val])), 3),
            "jaccard_active_manual": round(jaccard_mean(live_pred, truth, comps, n), 3),
            "jaccard_core_primary_modifier_manual": round(jaccard_mean(live_comp, truth, comps, n), 3),
            "macro_F1_user_rule": round(float(np.mean([_f1(live_comp[c], truth[c]) for c in val])), 3)}

    # ── (3) HAM skor üzerinde eşik öğrenme ────────────────────────────────
    def learned_eval(kind):
        pred = {c: np.zeros(n, bool) for c in comps}
        for test in ([np.arange(n)] if kind is None else _folds(n, kind, seed)):
            train = np.setdiff1d(np.arange(n), test) if kind is not None else np.arange(n)
            for c in comps:
                t = learn_raw(s40[c][train], truth[c][train])
                t = thr_manual[c] if t is None else t
                pred[c][test] = s40[c][test] >= t
        return pred
    res = {}
    for label, kind in (("in_sample", None), ("loo", "loo"), ("k5", "k5")):
        pr = learned_eval(kind)
        res[label] = {"macro_F1": round(float(np.mean([_f1(pr[c], truth[c]) for c in val])), 3),
                      "jaccard": round(jaccard_mean(pr, truth, comps, n), 3),
                      "per_comp_F1": {c: round(_f1(pr[c], truth[c]), 3) for c in comps}}
    new_thr = {c: learn_raw(s40[c], truth[c]) for c in comps}
    prim_floor = {c: learn_raw(s40[c], truth[c], floor=min_primary) for c in core}
    new_pred = {c: (s40[c] >= (new_thr[c] if new_thr[c] is not None else thr_manual[c])) for c in comps}
    table = []
    for c in comps:
        nt = new_thr[c] if new_thr[c] is not None else thr_manual[c]
        la_old, la_new = int((s_all[c] >= thr_manual[c]).sum()), int((s_all[c] >= nt).sum())
        table.append({"component": c, "type": "core" if c in core else "modifier", "n_true": int(truth[c].sum()),
                      "thr_old": thr_manual[c], "thr_new": round(nt, 3), "learned": new_thr[c] is not None,
                      "league_active_old": la_old, "league_active_new": la_new,
                      "league_active_new_outside40": int(((s_all[c] >= nt) & ~league["PLAYER_NAME"].isin(names).to_numpy()).sum()),
                      "F1_old": round(_f1(live_pred[c], truth[c]), 3), "F1_new_in": res["in_sample"]["per_comp_F1"][c],
                      "F1_new_loo": res["loo"]["per_comp_F1"][c], "F1_new_k5": res["k5"]["per_comp_F1"][c],
                      "thr_new_primary_floor": prim_floor.get(c)})
    # belirgin değişen 10 isim: eski ↔ yeni aktif küme farkı (tüm lig)
    cols = {c: (s_all[c] >= thr_manual[c], s_all[c] >= (new_thr[c] if new_thr[c] is not None else thr_manual[c])) for c in comps}
    diff = pd.DataFrame({"PLAYER_NAME": league["PLAYER_NAME"].values})
    diff["gained"] = [[c for c in comps if (not cols[c][0][i]) and cols[c][1][i]] for i in range(len(league))]
    diff["lost"] = [[c for c in comps if cols[c][0][i] and not cols[c][1][i]] for i in range(len(league))]
    diff["n_old"] = [sum(cols[c][0][i] for c in comps) for i in range(len(league))]
    diff["n_new"] = [sum(cols[c][1][i] for c in comps) for i in range(len(league))]
    diff["delta"] = (diff["gained"].str.len() + diff["lost"].str.len())
    top = diff.sort_values("delta", ascending=False).head(10)
    top10 = [{"name": r.PLAYER_NAME, "gained": r.gained, "lost": r.lost, "n_old": int(r.n_old), "n_new": int(r.n_new)} for r in top.itertuples()]
    avg_active = {"old": round(float(diff["n_old"].mean()), 2), "new": round(float(diff["n_new"].mean()), 2)}
    return {"n_players": n, "validatable": val, "live": live, "learned": res, "table": table, "top10_changed": top10,
            "avg_active_per_player_league": avg_active, "seed": seed}


def to_markdown(r: dict, season: str) -> str:
    L, lv, ln = [], r["live"], r["learned"]
    L += [f"# A2-3 — Kullanıcının gördüğü kural üzerinde ölçüm ({season})", "",
          "Ölçüm raporu; canlı formül/eşikler DEĞİŞMEDİ. Kaynak: `src/live_rule_report.py`.", "",
          "## 1. Doğrulama: A2-2'deki \"canlı protokol\" yanlış etiketlenmişti", "",
          "Dispatcher'ın tespiti kodla doğrulandı:", "",
          "- `api/main.py` `active_modifiers` ve modifier filtresi, `src/versatility.py` `_active_components`: **ham skor ≥ `signatures.py` ELLE eşiği**; `learned_thresholds.json` okunmaz.",
          "- `score_compat._pick_arch`: `learned_thresholds.json` değeri **ham skor eşiği** (`score ≥ max(thr, MIN_PRIMARY=0.88)`); kuantil değil. Pratikte 0.88 tabanının altındaki öğrenilmiş değerler (Creator .575, Engine .775…) etkisiz; yalnız Anchor/Connector/Rim Runner (≥0.88) etkili.",
          "- Kuantil kuralı (`s >= s.quantile(q)`) yalnız `engine.predict_components` `positives`'inde; `build_score_table` bunu çıktıya YAZMIYOR (`positives` kullanılmıyor).",
          "- Sonuç: A2-2'de bildirilen F1 (0.23 → 0.44) **kuantil kuralının** sonucuydu; kullanıcıya hiç yansımıyordu, yeni q'lar API'ye olduğu gibi bağlansa da yansımazdı (ham skor eşiği olarak okununca Shotmaker .975, Stretch .95 gibi değerler neredeyse kimseyi aktif bırakmaz).", "",
          "## 2. Bugünkü gerçek kural: F1 / Jaccard", "",
          f"- Aktif mi (ham ≥ elle eşik, tüm bileşenler): makro F1 **{lv['macro_F1_active_manual']}**, Jaccard **{lv['jaccard_active_manual']}**.",
          f"- Kullanıcıya gösterilen kural (core → `primary_arch`, modifier → ham ≥ elle eşik): makro F1 **{lv['macro_F1_user_rule']}**, Jaccard **{lv['jaccard_core_primary_modifier_manual']}**.", "",
          "| Bileşen | Tür | n_true | Elle eşik | Lig'de aktif | F1 (ham≥eşik) | Lig'de primary | F1 (primary) |", "|---|---|--:|--:|--:|--:|--:|--:|"]
    for x in lv["per_comp"]:
        L.append(f"| {x['component']} | {x['type']} | {x['n_true']} | {x['thr_manual']} | {x['league_active']} | {x['F1_active_manual']} | {x.get('league_primary','')} | {x.get('F1_primary','')} |")
    L += ["", "## 3. Eşikleri doğrudan HAM SKOR üzerinde öğrenme", "",
          "Kural: F1'i en yükselten ham eşiklerin medyanı (ızgara 0.30–0.99, adım 0.01); n_true<2 ya da F1=0 → elle eşik kalır. Örneklem dışı: LOO ve 5-fold.", "",
          "| Ölçüt | Makro F1 | Jaccard |", "|---|--:|--:|",
          f"| Bugünkü (ham ≥ elle) | {lv['macro_F1_active_manual']} | {lv['jaccard_active_manual']} |",
          f"| Yeni (öğrenilmiş), örneklem-içi | {ln['in_sample']['macro_F1']} | {ln['in_sample']['jaccard']} |",
          f"| Yeni, LOO | {ln['loo']['macro_F1']} | {ln['loo']['jaccard']} |",
          f"| Yeni, 5-fold | {ln['k5']['macro_F1']} | {ln['k5']['jaccard']} |", "",
          f"Lig genelinde oyuncu başına ortalama aktif bileşen: eski {r['avg_active_per_player_league']['old']} → yeni {r['avg_active_per_player_league']['new']}.", "",
          "| Bileşen | Tür | n_true | Eşik eski→yeni | Lig aktif eski→yeni | (40 dışı yeni) | F1 eski | F1 yeni in/LOO/5f | Primary tabanlı yeni eşik |", "|---|---|--:|---|---|--:|--:|---|--:|"]
    for x in r["table"]:
        L.append(f"| {x['component']} | {x['type']} | {x['n_true']} | {x['thr_old']} → {x['thr_new']}{'' if x['learned'] else ' (öğrenilemedi)'} | {x['league_active_old']} → {x['league_active_new']} | {x['league_active_new_outside40']} | {x['F1_old']} | {x['F1_new_in']}/{x['F1_new_loo']}/{x['F1_new_k5']} | {x['thr_new_primary_floor'] if x['thr_new_primary_floor'] is not None else ''} |")
    L += ["", "### En belirgin değişen 10 oyuncu (aktif bileşen kümesi, tüm lig)", "", "| Oyuncu | Eklenen | Düşen | Aktif sayısı eski→yeni |", "|---|---|---|---|"]
    for t in r["top10_changed"]:
        L.append(f"| {t['name']} | {', '.join(t['gained']) or '—'} | {', '.join(t['lost']) or '—'} | {t['n_old']} → {t['n_new']} |")
    L += ["", "## 4. Dikkat — yalnız elit 40 ile öğrenme yanlılığı", "",
          "- Ground truth 40 elit oyuncu; etiketler oyuncu başına 2–4 bileşenle sınırlı (etiketlenmeyen ≠ olumsuz) ve tüm negatifler de elit. Eşik yönü bileşene göre karışık: Engine .775→.93, Shotmaker .775→.925, 3-and-D .74→.785, Three-Level .72→.83 YUKARI (elit oyuncular arasında ayrım için; lig aktifliği 73→11, 55→3 gibi sert düşer); Scoring .75→.70, Creator .785→.72, Rim Runner .76→.72, Stretch .76→.71 AŞAĞI (lig aktifliği 18→65, 32→77, 38→62, 13→29: 40'ın dışında yüzlerce rol oyuncusu aktif olur).",
          "- Yani öğrenilen eşikler rol oyuncularında hem fazla kısabilir (Engine/Shotmaker/3-and-D: rol oyuncusu bu etiketi neredeyse hiç alamaz) hem fazla gevşetebilir (Scoring/Creator/Rim Runner). Elit-40 dışında etiket olmadığından hangisinin doğru olduğu ölçülemez.",
          "- n_true 2–5 olan bileşenlerde eşik bir-iki oyuncuya bağlı: örneklem-içi 0.499 → LOO 0.397 → 5-fold 0.375 makro F1; kompozit Jaccard kazancı örneklem dışında küçük (0.078 → 0.083/0.090). 12 bileşende (n_true<2 ya da F1=0) öğrenme yapılamadı, eşik değişmedi.",
          "- Sonuç: yeni eşikler öneri değil ölçümdür; canlıya bağlamak için elit-40 dışı (rol oyuncusu) etiketler gerekir."]
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--season", default="2025-26")
    ap.add_argument("--out", default=str(ROOT / "docs" / "reports"))
    a = ap.parse_args(argv)
    import validation_report as vr
    import score_compat as sc
    from signatures import COMPONENT_SIGNATURES as CS
    thr_manual = {c: CS[c]["percentile_threshold"] for c in CS}            # learned dosyası build'den ÖNCE yakalanır
    gt = vr.load_ground_truth()
    league = vr.live_league(a.season)
    comps = [c for c in CS if f"score_{c}" in league.columns]
    core = [c for c in vr.CORE_NOUNS if c in comps]
    rep = run(league, gt, thr_manual, comps, core, sc.MIN_PRIMARY)
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    (out / f"a2-3-kullanici-kurali-{a.season}.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / f"a2-3-kullanici-kurali-{a.season}.md").write_text(to_markdown(rep, a.season), encoding="utf-8")
    print(to_markdown(rep, a.season))


if __name__ == "__main__":
    main()
