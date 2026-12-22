# -*- coding: utf-8 -*-
"""B2 — Çift sayım (multicollinearity) denetimi (EK RAPOR; imzaları DEĞİŞTİRMEZ).

Her noun imzasında: (1) metrik çiftlerinin persantil korelasyonu (|r| > 0.8 → aynı bilgiyi iki kez sayıyor olabilir);
(2) "Thybulle testi" — bir metriğin noun skorunun VARYANSINA katkı payı: share_i = Cov(w_i·p_i, S) / Var(S) (toplamı 1).
Tek metrik > %50 taşıyorsa bayrak (noun fiilen o metriğe indirgeniyor). Ağırlık ≠ etki: korele metrikler birleşince
etkin ağırlık toplam ağırlığın üstüne çıkar; bu yüzden pay (etki) ve ağırlık (niyet) yan yana verilir.

Canlı tabloyla AYNI ön işleme: score_compat.build_score_table çağrılır, predict_components'a giren df yakalanır.

Kullanım:  python -m src.collinearity_report [--season 2025-26] [--out docs/reports] [--r 0.8] [--share 0.5]
"""
from __future__ import annotations

import argparse
import json
import sys
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
for _p in (ROOT / "src", ROOT / "config"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))


def analyze(df: pd.DataFrame, sigset: dict, r_thr: float = 0.8, share_thr: float = 0.5) -> dict:
    """df: ham metrik tablosu (canlı ön işlemli); sigset: imza sözlüğü. Dönen: noun → {pairs, shares, flags}."""
    import engine
    cols = sorted({m for c in sigset.values() for m in c["metrics"]})
    pct = engine.compute_percentiles(df, cols)
    out = {}
    for noun, spec in sigset.items():
        av = {m: s for m, s in spec["metrics"].items() if m in pct.columns}
        if len(av) < 2:
            continue
        if spec.get("mode") == "min":                       # AND-kapısı: ağırlık/pay tanımlı değil, yalnız korelasyon
            ws = {m: 1.0 / len(av) for m in av}
        else:
            tw = sum(s["w"] for s in av.values())
            ws = {m: s["w"] / tw for m, s in av.items()}
        P = pd.DataFrame({m: (pct[m].fillna(0.5) if av[m]["higher"] else 1 - pct[m].fillna(0.5)) for m in av})
        corr = P.corr()
        pairs = [{"a": a, "b": b, "r": round(float(corr.loc[a, b]), 3)} for a, b in combinations(av, 2) if abs(corr.loc[a, b]) >= r_thr]
        S = sum(ws[m] * P[m] for m in av)
        var = float(S.var(ddof=0)) or 1e-12
        shares = {m: round(float(np.cov(ws[m] * P[m], S, ddof=0)[0, 1] / var), 3) for m in av}
        top = max(shares, key=shares.get)
        infl = {m: round(shares[m] / ws[m], 2) for m in av}                  # etki / niyet: >1 ⇒ korele metrikler birleşip ağırlığı şişiriyor
        inflated = sorted([m for m in av if infl[m] >= 1.5 and shares[m] >= 0.3], key=lambda m: -infl[m])
        # ters yönlü korele çift: imza biri için "yüksek iyi", diğeri için "düşük iyi" derken ham metrikler birlikte hareket ediyor → birbirini götürür
        opposing = [p for p in pairs if p["r"] <= -r_thr]
        out[noun] = {"inflation": infl, "inflated": inflated, "opposing": opposing,"n_metrics": len(av), "pairs": sorted(pairs, key=lambda x: -abs(x["r"])),
                     "shares": dict(sorted(shares.items(), key=lambda kv: -kv[1])),
                     "weights": {m: round(ws[m], 3) for m in av}, "top_metric": top, "top_share": shares[top],
                     "flag_dominant": bool(shares[top] > share_thr)}
    return out


def to_markdown(rep: dict, season: str, r_thr: float, share_thr: float) -> str:
    L = [f"# B2 — Çift sayım denetimi ({season})", "",
         f"|r| ≥ {r_thr} metrik çiftleri ve tek metriğin noun skoru varyansındaki payı (bayrak: > {int(share_thr * 100)}%). "
         "Pay = Cov(w·p, S)/Var(S); ağırlık = imzadaki niyet. Korele çiftler etkin ağırlığı şişirir.", "",
         "Şişme = pay/ağırlık (≥1.5 ve pay ≥0.30 → 'şişmiş'). Ters yönlü çift = ham metrikler birlikte hareket ederken imza biri için yüksek, diğeri için düşük değeri ödüllendiriyor (etki birbirini götürür; niyet kontrolü gerekir).", "",
         "| Noun | En yüksek pay metrik | Pay | Ağırlığı | Şişme | Baskın (>%50) | Yüksek korele çift | Ters yönlü çift |", "|---|---|---|---|---|---|---|---|"]
    for n, v in rep.items():
        t = v["top_metric"]
        L.append(f"| {n} | {t} | {v['top_share']:.2f} | {v['weights'][t]:.2f} | {v['inflation'][t]:.2f}{' ⚑' if t in v['inflated'] else ''} | {'⚑' if v['flag_dominant'] else ''} | {len(v['pairs'])} | {len(v['opposing'])} |")
    L += ["", "## Yüksek korelasyonlu çiftler", ""]
    for n, v in rep.items():
        if v["pairs"]:
            L.append(f"- **{n}:** " + ", ".join(f"{p['a']}–{p['b']} ({p['r']:+.2f})" for p in v["pairs"][:8]))
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--season", default="2025-26")
    ap.add_argument("--out", default=str(ROOT / "docs" / "reports"))
    ap.add_argument("--r", type=float, default=0.8)
    ap.add_argument("--share", type=float, default=0.5)
    a = ap.parse_args(argv)
    import score_compat as sc
    data = Path(sc.SEASON_INPUT_DIR)
    if not (data / f"{a.season}__merged.parquet").exists() and (data / f"{a.season}__merged_bref.parquet").exists():
        import shutil, tempfile
        tmp = Path(tempfile.mkdtemp(prefix="b2_"))
        for n in (f"{a.season}__merged.parquet", f"{a.season}__merged_bref.parquet"):
            shutil.copy(data / f"{a.season}__merged_bref.parquet", tmp / n)
        sc.SEASON_INPUT_DIR = tmp
    cap = {}
    orig = sc.predict_components

    def spy(df, *args, **kw):
        cap.setdefault("df", df.copy()); cap.setdefault("sigset", kw.get("sigset"))
        return orig(df, *args, **kw)
    sc.predict_components = spy
    try:
        sc.build_score_table(a.season)
    finally:
        sc.predict_components = orig
    rep = analyze(cap["df"], cap["sigset"], a.r, a.share)
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    (out / f"b2-collinearity-{a.season}.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    md = to_markdown(rep, a.season, a.r, a.share)
    (out / f"b2-collinearity-{a.season}.md").write_text(md, encoding="utf-8")
    print(md)


if __name__ == "__main__":
    main()
