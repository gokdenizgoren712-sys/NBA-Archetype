# -*- coding: utf-8 -*-
"""D2 — Gerçeklik kontrolleri (SALT RAPOR; hiçbir şeyi düzeltmez). Canlı skor tablosuna (player_scores) karşı ~15 sağduyu
denetimi: aralıklar, dağılım, korelasyon işaretleri, pozisyon/boy tutarlılığı, kanıt eşikleri, ground-truth elit oyuncular.
Her madde: ad, ölçülen değer, eşik, durum (OK/UYARI). Eşikler "bozuk mu?" için gevşek tutuldu; UYARI = bakılmalı.

Kullanım:  python -m src.reality_checks [--season 2025-26] [--out docs/reports]"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
CORE = ["Engine", "Ecosystem", "Hub", "Connector", "Creator", "Anchor", "Spacer", "Finisher", "Force", "Initiator", "Stopper", "Rim Runner"]


def _c(d, a, b):
    m = d[a].notna() & d[b].notna()
    return float(np.corrcoef(d.loc[m, a].rank(), d.loc[m, b].rank())[0, 1]) if m.sum() > 10 else float("nan")


def run_checks(d: pd.DataFrame, gt: dict | None = None) -> list[dict]:
    out = []

    def add(name, value, rule, ok, note=""):
        out.append({"check": name, "value": None if value is None or (isinstance(value, float) and np.isnan(value)) else round(float(value), 3) if not isinstance(value, (str, dict)) else value,
                    "rule": rule, "status": "OK" if ok else "UYARI", "note": note})

    sc = [f"score_{n}" for n in CORE if f"score_{n}" in d.columns]
    allsc = [c for c in d.columns if c.startswith("score_") and c != "score_playoff_comp"]
    # 1 aralık
    lo, hi = float(d[allsc].min().min()), float(d[allsc].max().max())
    add("Skorlar [0,1] aralığında", hi, "min≥0 ve max≤1", lo >= 0 and hi <= 1.0000001, f"min={lo:.3f}")
    # 2 kimlik tekil
    dup = int(d["PLAYER_ID"].duplicated().sum())
    add("PLAYER_ID tekil", dup, "çift kayıt = 0", dup == 0)
    # 3 yaş
    a = d["AGE"].dropna()
    add("Yaş makul (18–45)", float(a.max()), "min≥18, max≤45", a.min() >= 18 and a.max() <= 45, f"min={a.min():.0f}")
    # 4 boy
    h = d["PLAYER_HEIGHT_INCHES"].dropna()
    add("Boy makul (60–94 inç)", float(h.max()), "60≤boy≤94", h.min() >= 60 and h.max() <= 94, f"min={h.min():.0f}")
    # 5 dağılım: tek arketip baskın değil
    vc = d["primary_arch"].value_counts(normalize=True)
    add("primary_arch tek noun'a yığılmıyor", float(vc.iloc[0]), "en büyük pay ≤ %25", vc.iloc[0] <= 0.25, f"{vc.index[0]}")
    # 6 çekirdek noun'ların hepsi en az bir kez primary
    miss = [n for n in CORE if n not in set(d["primary_arch"].dropna())]
    add("Her çekirdek noun en az bir primary", len(miss), "eksik = 0", not miss, ",".join(miss))
    # 7 primary var (GP≥20)
    na = int(d[d["GP"] >= 20]["primary_arch"].isna().sum())
    add("GP≥20 oyuncuların primary_arch'ı var", na, "NaN = 0", na == 0)
    # 8 overall vs BPM
    r = _c(d, "overall_score", "BPM")
    add("overall_score ↔ BPM (Spearman)", r, "≥ 0.60", r >= 0.60)
    # 9 overall vs NET_RATING
    r = _c(d, "overall_score", "NET_RATING")
    add("overall_score ↔ NET_RATING (Spearman)", r, "≥ 0.20", r >= 0.20)
    # 10 az dakika → overall boş
    low = d[(d["eff_games"] < 100)] if "eff_games" in d.columns else d.iloc[0:0]
    add("Çok az dakikalıda (eff<100) overall boş", int(low["overall_score"].notna().sum()), "dolu = 0", low["overall_score"].notna().sum() == 0)
    # 11 yön: Spacer ↔ FG3A
    r = _c(d, "score_Spacer", "FG3A")
    add("Spacer ↔ FG3A", r, "≥ 0.50", r >= 0.50)
    # 12 Ecosystem ↔ AST
    r = _c(d, "score_Ecosystem", "AST")
    add("Ecosystem ↔ AST", r, "≥ 0.50", r >= 0.50)
    # 13 Stopper ↔ STL+BLK
    d2 = d.assign(_sb=d["STL"] + d["BLK"])
    r = _c(d2, "score_Stopper", "_sb")
    add("Stopper ↔ STL+BLK", r, "≥ 0.30", r >= 0.30)
    # 14 Anchor ↔ boy
    r = _c(d, "score_Anchor", "PLAYER_HEIGHT_INCHES")
    add("Anchor ↔ boy", r, "≥ 0.30", r >= 0.30)
    # 15 Pozisyon tutarlılığı
    pos = d["POSITION"].astype(str).str.upper()
    big, guard = d[pos.isin(["C"])], d[pos.isin(["PG", "SG"])]
    rr = float(big["score_Rim Runner"].mean() - guard["score_Rim Runner"].mean())
    ii = float(guard["score_Initiator"].mean() - big["score_Initiator"].mean())
    add("C'ler Rim Runner'da, guard'lar Initiator'da önde", min(rr, ii), "iki fark da > 0", rr > 0 and ii > 0, f"RimRunner C−G={rr:.3f}, Initiator G−C={ii:.3f}")
    # 16 overall dağılımı makul (ortanca rotasyon oyuncusu)
    ov = d["overall_score"].dropna()
    add("overall_score dağılımı (p10<p50<p90 ve p90−p10 ≥ 0.3)", float(ov.quantile(0.9) - ov.quantile(0.1)), "yayılım ≥ 0.3", ov.quantile(0.9) - ov.quantile(0.1) >= 0.3, f"p10={ov.quantile(.1):.2f} p50={ov.median():.2f} p90={ov.quantile(.9):.2f}")
    # 17 elit (ground-truth) oyuncular overall'da üst yarıda
    if gt:
        t = d.set_index("PLAYER_NAME")
        names = [n for n in gt if n in t.index and pd.notna(t.loc[n, "overall_score"])]
        pct = d["overall_score"].rank(pct=True)
        pr = pd.Series(pct.values, index=d["PLAYER_NAME"].values)
        med = float(np.mean([pr[n] for n in names])) if names else float("nan")
        add("Ground-truth elitlerin ort. overall persantili", med, "≥ 0.80", med >= 0.80, f"n={len(names)}")
        lowg = sorted([(round(float(pr[n]), 2), n) for n in names])[:3]
        out[-1]["note"] += f"; en düşük: {lowg}"
    return out


def to_markdown(rows: list[dict], season: str) -> str:
    n_ok = sum(r["status"] == "OK" for r in rows)
    L = [f"# D2 — Gerçeklik kontrolleri ({season})", "", f"Salt rapor, hiçbir şey düzeltilmedi. **{n_ok}/{len(rows)} OK**, {len(rows) - n_ok} UYARI.", "",
         "| # | Kontrol | Değer | Kural | Durum | Not |", "|---|---|---|---|---|---|"]
    for i, r in enumerate(rows, 1):
        L.append(f"| {i} | {r['check']} | {r['value']} | {r['rule']} | {r['status']} | {r['note']} |")
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--season", default="2025-26")
    ap.add_argument("--out", default=str(ROOT / "docs" / "reports"))
    a = ap.parse_args(argv)
    sys.path[:0] = [str(ROOT / "src"), str(ROOT / "config")]
    import validation_report as vr
    d = pd.read_parquet(ROOT / "data" / f"{a.season}__player_scores.parquet")
    try:
        gt = vr.load_ground_truth()
    except Exception:                                     # noqa: BLE001
        gt = None
    rows = run_checks(d, gt)
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    (out / f"d2-reality-{a.season}.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    md = to_markdown(rows, a.season)
    (out / f"d2-reality-{a.season}.md").write_text(md, encoding="utf-8")
    print(md)


if __name__ == "__main__":
    main()
