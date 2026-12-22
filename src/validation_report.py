# -*- coding: utf-8 -*-
"""A2 — Sızıntı (leakage) denetimi: örneklem-içi vs ÖRNEKLEM-DIŞI doğrulama (EK RAPOR; canlı formülü değiştirmez).

Neden: `engine.optimize_thresholds` eşikleri 40 oyuncudan F1-maksimize ederek öğreniyor ve aynı 40 üzerinde F1 raporluyor
(örneklem-içi). Bu modül aynı öğrenme kuralını leave-one-out ve k-fold ile ÖRNEKLEM DIŞI çalıştırır ve iki protokolü ayırır:

  • "subset"  — optimizer'ın kendi protokolü: persantil eşiği YALNIZ 40 oyuncunun skorlarının kuantili
                (`np.quantile(score_vec_40, q)`), yani run_validation'ın bildirdiği F1 budur.
  • "league"  — LİG-KUANTİL protokolü (engine.predict_components `positives`; NOT: kullanıcıya yansıyan kural DEĞİL, bkz. A2-3 src/live_rule_report.py): aynı q lig-geneli kuantil olarak uygulanır (`score_compat`/`engine.predict_components`:
                `s.quantile(thr)` tüm lig üzerinde). 40 oyuncu liganın en iyileri olduğundan iki protokol aynı q için
                farklı kesim üretir.

Skorlar `score_compat.build_score_table` çıktısı (pozisyon cezalı, canlı). Pozisyon etiketleri (Guard/Wing/…) deterministik
(öğrenilen parametre yok) → sızıntı kapsamı dışı, Jaccard yalnız öğrenilen/skorlanan bileşenler üzerinde.

Kullanım:  python -m src.validation_report [--season 2025-26] [--out docs/reports]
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

GRID = np.arange(0.50, 0.951, 0.025)          # engine.optimize_thresholds ile aynı
GRID_LEAGUE = np.arange(0.50, 0.9751, 0.025)  # lig kuantili: ground-truth ligin en iyileri → q yüksek çıkar, üst sınır 0.975


def _f1(pred: np.ndarray, truth: np.ndarray) -> float:
    tp = int((pred & truth).sum()); fp = int((pred & ~truth).sum()); fn = int((~pred & truth).sum())
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    return 2 * prec * rec / (prec + rec) if prec + rec else 0.0


def learn_q(scores_40: np.ndarray, truth: np.ndarray, grid=GRID, league_scores: np.ndarray | None = None) -> float | None:
    """engine.optimize_thresholds ile AYNI kural (F1-max, eşitlikte İLK en iyi q). n_true<2 → None.
    league_scores=None → optimizer'ın kendi (subset) kuantili; verilirse q'yu LİG kuantiline göre öğrenir ('league_native')."""
    if int(truth.sum()) < 2:
        return None
    ref = scores_40 if league_scores is None else league_scores
    best_f1, best_q = -1.0, None
    for q in grid:
        f = _f1(scores_40 >= np.quantile(ref, q), truth)
        if f > best_f1:
            best_f1, best_q = f, float(q)
    return best_q


def _cut(q: float, protocol: str, train_scores: np.ndarray, league_scores: np.ndarray) -> float:
    return float(np.quantile(train_scores if protocol == "subset" else league_scores, q))


PROTOCOLS = ("subset", "league", "league_native")


def learn_thresholds(league: pd.DataFrame, gt: dict, comps: list[str], grid=GRID_LEAGUE) -> dict:
    """A2-2: eşikleri lig-kuantil protokolüne göre öğrenir (kullanıcıya yansıyan kural değil — A2-3) — q, bileşenin TÜM LİG skor dağılımının kuantili olarak uygulanır
    (`engine.predict_components`'taki `s.quantile(thr)`). n_true<2 ya da F1=0 bileşenler atlanır (elle eşik kalır). Dönen şema
    learned_thresholds.json ile aynı: {comp: {"percentile": q, "F1": örneklem-içi F1}}."""
    names = [n for n in gt if n in set(league["PLAYER_NAME"])]
    sub = league.set_index("PLAYER_NAME").loc[names]
    out = {}
    for c in comps:
        truth = np.array([c in gt[n] for n in names])
        if truth.sum() < 2:
            continue
        s_all = league[f"score_{c}"].to_numpy(float)
        s40 = sub[f"score_{c}"].to_numpy(float)
        q = learn_q(s40, truth, grid, league_scores=s_all)
        f1 = _f1(s40 >= np.quantile(s_all, q), truth)
        if f1 <= 0:                       # hiçbir eşik gerçek pozitifi yakalamıyor → sinyal yok, elle eşik kalır (q'yu ızgara tabanına yapıştırma)
            continue
        out[c] = {"percentile": round(float(q), 3), "F1": round(float(f1), 3)}
    return out


def load_ground_truth(overrides_path: Path | None = None) -> dict:
    """TAGS.xlsx 'Top 41' + (varsa) data/arch_overrides.json onaylı düzeltmeleri — run_validation ile aynı kaynak."""
    import run_validation as rv
    tags = pd.read_excel(rv.TAGS_XLSX, sheet_name="Top 41", header=1).dropna(subset=["Oyuncu"])
    gt = {}
    for _, r in tags.iterrows():
        nm = rv.normalize_name(r["Oyuncu"])
        if nm:
            gt[nm] = rv.parse_label(r["Etiket"])
    p = overrides_path or ROOT / "data" / "arch_overrides.json"
    if Path(p).exists():
        try:
            for player, season_map in json.loads(Path(p).read_text()).items():
                if isinstance(season_map, dict) and season_map:
                    arch = next(reversed(list(season_map.values())), None)
                    if arch:
                        gt[player] = gt.get(player, set()) | {arch}
        except Exception:                                   # noqa: BLE001
            pass
    return gt


def live_league(season: str):
    """build_score_table (canlı skorlar). merged.parquet yalnız volume'daysa repodaki merged_bref geçici dizinde merged yerine kullanılır."""
    import score_compat as sc
    data = Path(sc.SEASON_INPUT_DIR)
    if not (data / f"{season}__merged.parquet").exists() and (data / f"{season}__merged_bref.parquet").exists():
        import shutil, tempfile
        tmp = Path(tempfile.mkdtemp(prefix="a2_"))
        for n in (f"{season}__merged.parquet", f"{season}__merged_bref.parquet"):
            shutil.copy(data / f"{season}__merged_bref.parquet", tmp / n)
        sc.SEASON_INPUT_DIR = tmp
    return sc.build_score_table(season)


def folds(n: int, kind: str, seed: int = 0) -> list[np.ndarray]:
    """Test indeks kümeleri: 'loo' → n adet tekil, 'kN' → N-fold (karıştırılmış, sabit tohum)."""
    idx = np.arange(n)
    if kind == "loo":
        return [np.array([i]) for i in idx]
    k = int(kind.lstrip("k"))
    rng = np.random.default_rng(seed)
    rng.shuffle(idx)
    return [np.sort(a) for a in np.array_split(idx, k)]


def evaluate(league: pd.DataFrame, gt: dict, comps: list[str], manual_thr: dict, kind: str | None,
             protocol: str, seed: int = 0) -> dict:
    """Bir (protokol, doğrulama türü) için bileşen F1'leri + oyuncu Jaccard'ları.
    kind=None → örneklem-içi (eşik 40'ın tamamından öğrenilir ve aynı 40'ta ölçülür);
    kind='loo'/'k5' → her oyuncu/fold, eşiği DIŞARIDA bırakılmışken öğrenilmiş eşikle tahmin edilir.
    n_true<2 olan bileşenler (öğrenilemez) elle eşikte kalır (canlıdaki davranış)."""
    names = [n for n in gt if n in set(league["PLAYER_NAME"])]
    gt_idx = league.set_index("PLAYER_NAME").loc[names]
    n = len(names)
    pred = {c: np.zeros(n, bool) for c in comps}
    truth = {c: np.array([c in gt[nm] for nm in names]) for c in comps}
    test_sets = [np.arange(n)] if kind is None else folds(n, kind, seed)
    for test in test_sets:
        train = np.setdiff1d(np.arange(n), test) if kind is not None else np.arange(n)
        for c in comps:
            col = f"score_{c}"
            s_all = league[col].to_numpy(float)
            s40 = gt_idx[col].to_numpy(float)
            q = (learn_q(s40[train], truth[c][train], GRID_LEAGUE, league_scores=s_all) if protocol == "league_native"
                 else learn_q(s40[train], truth[c][train]))
            if q is None:
                q = manual_thr[c]
            cut = _cut(q, protocol, s40[train], s_all)
            pred[c][test] = s40[test] >= cut
    per_comp = {c: {"n_true": int(truth[c].sum()), "F1": round(_f1(pred[c], truth[c]), 3)} for c in comps}
    jac = []
    for i, nm in enumerate(names):
        p = {c for c in comps if pred[c][i]}
        t = {c for c in comps if truth[c][i]}
        u = p | t
        jac.append(len(p & t) / len(u) if u else 0.0)
    return {"per_comp": per_comp, "jaccard": round(float(np.mean(jac)), 3), "n_players": n}


def manual_eval(league: pd.DataFrame, gt: dict, comps: list[str], thr: dict) -> dict:
    """Öğrenme YOK: sabit eşiklerle (signatures.py) lig-kuantil protokolünde F1/Jaccard (sızıntısız referans)."""
    names = [n for n in gt if n in set(league["PLAYER_NAME"])]
    gt_idx = league.set_index("PLAYER_NAME").loc[names]
    pred, truth = {}, {}
    for c in comps:
        s_all = league[f"score_{c}"].to_numpy(float)
        pred[c] = gt_idx[f"score_{c}"].to_numpy(float) >= np.quantile(s_all, thr[c])
        truth[c] = np.array([c in gt[nm] for nm in names])
    jac = []
    for i, nm in enumerate(names):
        p = {c for c in comps if pred[c][i]}; t = {c for c in comps if truth[c][i]}
        u = p | t
        jac.append(len(p & t) / len(u) if u else 0.0)
    return {"per_comp": {c: {"n_true": int(truth[c].sum()), "F1": round(_f1(pred[c], truth[c]), 3)} for c in comps},
            "jaccard": round(float(np.mean(jac)), 3), "n_players": len(names)}


def macro(res: dict, validatable: list[str]) -> float:
    return round(float(np.mean([res["per_comp"][c]["F1"] for c in validatable])), 3)


def run(league: pd.DataFrame, gt: dict, comps: list[str], manual_thr: dict, seed: int = 0) -> dict:
    """Tüm tabloyu üretir. validatable = ground-truth'ta ≥2 pozitifi olan bileşenler."""
    names = set(league["PLAYER_NAME"])
    gt = {k: v for k, v in gt.items() if k in names}
    validatable = [c for c in comps if sum(c in v for v in gt.values()) >= 2]
    out = {"n_players": len(gt), "validatable": validatable, "seed": seed, "manual": manual_eval(league, gt, comps, manual_thr)}
    for protocol in PROTOCOLS:
        out[protocol] = {}
        for label, kind in (("in_sample", None), ("loo", "loo"), ("k5", "k5")):
            out[protocol][label] = evaluate(league, gt, comps, manual_thr, kind, protocol, seed)
    out["summary"] = {"manual_league": {"macro_F1": macro(out["manual"], validatable), "jaccard": out["manual"]["jaccard"]}}
    for protocol in PROTOCOLS:
        for label in ("in_sample", "loo", "k5"):
            r = out[protocol][label]
            out["summary"][f"{protocol}_{label}"] = {"macro_F1": macro(r, validatable), "jaccard": r["jaccard"]}
    return out


def to_markdown(rep: dict, season: str) -> str:
    v = rep["validatable"]
    s = rep["summary"]
    L = [f"# A2 — Örneklem-içi vs örneklem-dışı doğrulama ({season})", "",
         f"{rep['n_players']} ground-truth oyuncu; {len(v)} doğrulanabilir bileşen (≥2 pozitif). Makro F1 = doğrulanabilir bileşenlerin F1 ortalaması.",
         "`subset` = optimizer'ın raporladığı protokol (q 40 oyuncunun kuantili olarak öğrenilir ve uygulanır). `league` = lig-kuantil uygulaması: q subset'te öğrenilir ama lig kuantili olarak uygulanır (engine.predict_components davranışı; kullanıcıya yansıyan kural değil — A2-3). `league_native` = q doğrudan lig kuantiline göre öğrenilir (öneri: öğrenme ile uygulamayı aynı protokole getirir).", "",
         "## Özet", "", "| Protokol | Örneklem-içi F1 | LOO F1 | 5-fold F1 | Örneklem-içi Jaccard | LOO Jaccard | 5-fold Jaccard |", "|---|---|---|---|---|---|---|"]
    for p in PROTOCOLS:
        L.append(f"| {p} | {s[p+'_in_sample']['macro_F1']} | {s[p+'_loo']['macro_F1']} | {s[p+'_k5']['macro_F1']} | "
                 f"{s[p+'_in_sample']['jaccard']} | {s[p+'_loo']['jaccard']} | {s[p+'_k5']['jaccard']} |")
    L += ["", f"Öğrenme yok (signatures.py sabit eşikler, lig-kuantil protokolü): makro F1 **{s['manual_league']['macro_F1']}**, Jaccard **{s['manual_league']['jaccard']}**.", "",
          "## Bileşen bazında F1", "", "| Bileşen | n_true | elle (league) | subset in/LOO/5f | | | league in/LOO/5f | | | league_native in/LOO/5f | | |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for c in v:
        row = [rep["manual"]["per_comp"][c]["F1"]]
        for p in PROTOCOLS:
            row += [rep[p][k]["per_comp"][c]["F1"] for k in ("in_sample", "loo", "k5")]
        L.append(f"| {c} | {rep['manual']['per_comp'][c]['n_true']} | " + " | ".join(str(x) for x in row) + " |")
    return "\n".join(L) + "\n"


# ── Aday metrik etkisi: bir noun imzasına yeni metrik katınca F1/Jaccard ne olur? (CANLI İMZA DEĞİŞMEZ) ──────────

def candidate_effect(season: str, metric: pd.DataFrame, nouns: list[str], weight: float, gt: dict,
                     data_dir: Path | None = None, seed: int = 0) -> dict:
    """`metric`: PLAYER_ID + tek metrik sütunu (higher=True). Aday: ilgili noun imzalarına `weight` payıyla eklenir
    (mevcut ağırlıklar (1−weight) ile ölçeklenir). Baseline ve aday için `run` (örneklem-içi/LOO/5-fold, 3 protokol) koşar.
    Sentezlenen tablo canlı yolla aynı: score_compat.build_score_table, yalnız imza kümesi geçici olarak değiştirilir.
    Dönen: {"baseline": rapor, "candidate": rapor, "delta": {protokol_label: makro F1 farkı}}. Yalnız ÖLÇÜM."""
    import copy
    import shutil
    import tempfile
    import score_compat as sc
    import engine
    from signatures import COMPONENT_SIGNATURES

    mcol = [c for c in metric.columns if c != "PLAYER_ID"][0]
    data = Path(data_dir) if data_dir else Path(sc.SEASON_INPUT_DIR)
    src = data / f"{season}__merged.parquet"
    if not src.exists():
        src = data / f"{season}__merged_bref.parquet"
    base = pd.read_parquet(src).drop(columns=[mcol], errors="ignore").merge(metric, on="PLAYER_ID", how="left")
    tmp = Path(tempfile.mkdtemp(prefix="cand_"))
    base.to_parquet(tmp / f"{season}__merged.parquet")
    base.to_parquet(tmp / f"{season}__merged_bref.parquet")
    old_dir, old_sel = sc.SEASON_INPUT_DIR, sc.select_signatures
    sc.SEASON_INPUT_DIR = tmp
    try:
        def table(sigmod):
            def sel(df, force_fallback=False):
                s = copy.deepcopy(engine.select_signatures(df, force_fallback))
                if sigmod:
                    for n in nouns:
                        if n in s and s[n].get("mode") != "min":
                            s[n]["metrics"] = {k: {**v, "w": v["w"] * (1 - weight)} for k, v in s[n]["metrics"].items()}
                            s[n]["metrics"][mcol] = {"w": weight, "higher": True}
                return s
            sc.select_signatures = sel
            return sc.build_score_table(season)
        t0, t1 = table(False), table(True)
    finally:
        sc.SEASON_INPUT_DIR, sc.select_signatures = old_dir, old_sel
        shutil.rmtree(tmp, ignore_errors=True)
    comps = [c for c in COMPONENT_SIGNATURES if f"score_{c}" in t0.columns]
    thr = {c: COMPONENT_SIGNATURES[c]["percentile_threshold"] for c in comps}
    r0, r1 = run(t0, gt, comps, thr, seed), run(t1, gt, comps, thr, seed)
    delta = {k: round(r1["summary"][k]["macro_F1"] - r0["summary"][k]["macro_F1"], 3) for k in r0["summary"] if k != "manual_league"}
    delta["manual_league"] = round(r1["summary"]["manual_league"]["macro_F1"] - r0["summary"]["manual_league"]["macro_F1"], 3)
    return {"metric": mcol, "nouns": nouns, "weight": weight, "baseline": r0["summary"], "candidate": r1["summary"], "delta": delta,
            "per_noun_manual": {n: {"before": r0["manual"]["per_comp"].get(n, {}).get("F1"), "after": r1["manual"]["per_comp"].get(n, {}).get("F1")}
                                for n in nouns}}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--season", default="2025-26")
    ap.add_argument("--out", default=str(ROOT / "docs" / "reports"))
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--candidate", choices=["poe_per100", "xpts_per_shot"], help="B1 aday metrik etkisi (türetilmiş shot_xpts gerekir)")
    ap.add_argument("--derived-dir", help="--candidate için türetilmiş dizin (varsayılan: Railway volume season_data/pbp/derived)")
    ap.add_argument("--nouns", default="Spacer,Shotmaker", help="adayın ekleneceği noun'lar (virgüllü)")
    ap.add_argument("--weight", type=float, default=0.15)
    ap.add_argument("--min-fga", type=int, default=200)
    a = ap.parse_args(argv)
    import run_validation as rv
    import score_compat as sc
    from signatures import COMPONENT_SIGNATURES
    tags = pd.read_excel(rv.TAGS_XLSX, sheet_name="Top 41", header=1).dropna(subset=["Oyuncu"])
    gt = {}
    for _, r in tags.iterrows():
        nm = rv.normalize_name(r["Oyuncu"])
        if nm:
            gt[nm] = rv.parse_label(r["Etiket"])
    # merged.parquet yalnız Railway volume'unda olabilir; repoda yalnız merged_bref varsa onu merged yerine kullan (geçici dizin).
    data = Path(sc.SEASON_INPUT_DIR)
    if not (data / f"{a.season}__merged.parquet").exists() and (data / f"{a.season}__merged_bref.parquet").exists():
        import shutil, tempfile
        tmp = Path(tempfile.mkdtemp(prefix="a2_"))
        shutil.copy(data / f"{a.season}__merged_bref.parquet", tmp / f"{a.season}__merged.parquet")
        shutil.copy(data / f"{a.season}__merged_bref.parquet", tmp / f"{a.season}__merged_bref.parquet")
        sc.SEASON_INPUT_DIR = tmp
    if a.candidate:
        from src.pbp import xpts as xp
        dd = Path(a.derived_dir) if a.derived_dir else __import__("api.pbp_derive", fromlist=["x"]).derived_dir()
        f = pd.read_parquet(Path(dd) / f"{a.season}__shot_xpts.parquet")
        sm = xp.summarize(f)
        sm = sm[sm["fga"] >= a.min_fga]
        met = sm[["person_id", a.candidate]].rename(columns={"person_id": "PLAYER_ID"})
        res = candidate_effect(a.season, met, [n for n in a.nouns.split(",") if n], a.weight, gt, seed=a.seed)
        out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
        (out / f"b1-candidate-{a.candidate}-{a.season}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return
    league = sc.build_score_table(a.season)
    comps = [c for c in COMPONENT_SIGNATURES if f"score_{c}" in league.columns]
    thr = {c: COMPONENT_SIGNATURES[c]["percentile_threshold"] for c in comps}
    rep = run(league, gt, comps, thr, a.seed)
    md = to_markdown(rep, a.season)
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    (out / f"a2-leakage-{a.season}.md").write_text(md, encoding="utf-8")
    (out / f"a2-leakage-{a.season}.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    print(md)


if __name__ == "__main__":
    main()


CORE_NOUNS = ["Engine", "Ecosystem", "Hub", "Connector", "Creator", "Anchor", "Spacer", "Finisher", "Force", "Initiator", "Stopper", "Rim Runner"]


def primary_match(table: pd.DataFrame, gt: dict) -> tuple[int, int]:
    """Etiketinde çekirdek noun olan oyuncularda primary_arch ∈ etiketteki çekirdek nounlar → (eşleşen, toplam)."""
    t = table.set_index("PLAYER_NAME")
    hit = tot = 0
    for n, labs in gt.items():
        core = set(labs) & set(CORE_NOUNS)
        if core and n in t.index:
            tot += 1
            hit += int(t.loc[n, "primary_arch"] in core)
    return hit, tot


def signature_edit_effect(season: str, gt: dict, edits: dict, learned_path: Path | None = None, seed: int = 0) -> dict:
    """B2 önerisi etkisi: `edits` = {noun: fn(metrics_dict)->metrics_dict}. Baseline (imza aynen) ve değişiklik için üç ölçüt:
    manual makro F1 (signatures.py eşikleri, lig-kuantil protokolü), LOO F1 (lig kuantili öğrenme), kompozit Jaccard (manual) ve
    primary_arch == etiketteki çekirdek noun sayısı. `learned_path` verilirse primary_arch ölçümü o learned_thresholds.json ile
    yapılır (canlı dosya geçici değiştirilir, sonunda geri yüklenir). Canlı imzalara DOKUNMAZ."""
    import copy
    import shutil
    import tempfile
    import score_compat as sc
    import engine
    from signatures import COMPONENT_SIGNATURES

    live = ROOT / "config" / "learned_thresholds.json"
    backup = live.read_text() if live.exists() else None
    data = Path(sc.SEASON_INPUT_DIR)
    src = data / f"{season}__merged.parquet"
    if not src.exists():
        src = data / f"{season}__merged_bref.parquet"
    tmp = Path(tempfile.mkdtemp(prefix="sig_"))
    base = pd.read_parquet(src)
    base.to_parquet(tmp / f"{season}__merged.parquet")
    base.to_parquet(tmp / f"{season}__merged_bref.parquet")
    old_dir, old_sel = sc.SEASON_INPUT_DIR, sc.select_signatures
    thr_manual = {c: COMPONENT_SIGNATURES[c]["percentile_threshold"] for c in COMPONENT_SIGNATURES}
    sc.SEASON_INPUT_DIR = tmp
    try:
        if learned_path is not None:
            shutil.copy(learned_path, live)

        def table(apply):
            def sel(df, force_fallback=False):
                s = copy.deepcopy(engine.select_signatures(df, force_fallback))
                if apply:
                    for n, fn in edits.items():
                        if n in s and s[n].get("mode") != "min":
                            m = fn(s[n]["metrics"])
                            tw = sum(v["w"] for v in m.values())
                            s[n]["metrics"] = {k: {**v, "w": v["w"] / tw} for k, v in m.items()}      # toplam ağırlık 1'e yeniden normalize
                return s
            sc.select_signatures = sel
            return sc.build_score_table(season)
        t0, t1 = table(False), table(True)
    finally:
        sc.SEASON_INPUT_DIR, sc.select_signatures = old_dir, old_sel
        if learned_path is not None:
            if backup is None:
                live.unlink(missing_ok=True)
            else:
                live.write_text(backup)
        shutil.rmtree(tmp, ignore_errors=True)
    comps = [c for c in COMPONENT_SIGNATURES if f"score_{c}" in t0.columns]
    thr = {c: thr_manual[c] for c in comps}
    out = {}
    for lab, t in (("baseline", t0), ("edited", t1)):
        r = run(t, gt, comps, thr, seed)["summary"]
        h, n = primary_match(t, gt)
        out[lab] = {"manual_F1": r["manual_league"]["macro_F1"], "manual_jaccard": r["manual_league"]["jaccard"],
                    "loo_F1": r["league_native_loo"]["macro_F1"], "loo_jaccard": r["league_native_loo"]["jaccard"],
                    "primary_match": f"{h}/{n}",
                    "per_noun_manual_F1": {c: run(t, gt, comps, thr, seed)["manual"]["per_comp"].get(c, {}).get("F1") for c in edits}}
    return out
