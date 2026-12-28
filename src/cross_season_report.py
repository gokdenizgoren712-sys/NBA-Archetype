# -*- coding: utf-8 -*-
"""C2 — Sezonlar arası yumuşatma ÖLÇÜMÜ (EK RAPOR; canlı skoru DEĞİŞTİRMEZ).

Soru: t sezonu noun skoru yerine, önceki sezon(lar)la dakika-ağırlıklı harmanlanmış skor t+1 sezonunu örneklem dışında
daha iyi yordar mı? Yoksa ham değer mi? (A3'teki gibi: kazanç yoksa eklenmez.)

Tahmin ediciler (t sezonunda, hedef = t+1 sezonu aynı noun skoru, yalnız t+1'de ≥MIN_TARGET dk olanlar):
  raw     : x_t
  blend_λ : (N_t·x_t + λ·N_{t-1}·x_{t-1}) / (N_t + λ·N_{t-1})   (t-1 yoksa raw)   λ ∈ LAMS
  trend_β : x_t + β·(x_t − x_{t-1})  yalnız genç (AGE ≤ YOUNG) oyuncularda, ötekilerde raw  (yaş eğrisiyle tutarlılık)
Ölçüt: Spearman ve MSE (kalibrasyonsuz, aynı ölçek) farkı raw'a göre; sezon üçlüsü bazında ortalama ± SE; yaş ve dakika alt grupları.

Kullanım:  python -m src.cross_season_report [--data data] [--out docs/reports]"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
CORE = ["Engine", "Ecosystem", "Hub", "Connector", "Creator", "Anchor", "Spacer", "Finisher", "Force", "Initiator", "Stopper", "Rim Runner"]
MIN_TARGET = 1500.0
MIN_PRED = 300.0
LAMS = (0.25, 0.5, 1.0)
BETAS = (0.25, 0.5)
YOUNG = 24.0


def _prep(df):
    d = df.copy()
    d["N"] = d["GP"].fillna(0) * d["MIN"].fillna(0)
    return d


def _sp(a, b):
    a, b = pd.Series(a).rank(), pd.Series(b).rank()
    return float(np.corrcoef(a, b)[0, 1]) if len(a) > 10 else float("nan")


def triple_stats(p, c, n, nouns=CORE, lams=LAMS, betas=BETAS) -> list[dict]:
    """p=t-1, c=t, n=t+1 tabloları. Her (noun, tahminci) için raw'a göre Δ Spearman / ΔMSE (tüm, genç, az-dakika)."""
    p, c, n = _prep(p), _prep(c), _prep(n)
    rows = []
    for noun in nouns:
        col = f"score_{noun}"
        if not all(col in t.columns for t in (p, c, n)):
            continue
        m = c[["PLAYER_ID", col, "N", "AGE"]].merge(p[["PLAYER_ID", col, "N"]].rename(columns={col: "xp", "N": "Np"}), on="PLAYER_ID", how="left")
        m = m.merge(n[["PLAYER_ID", col, "N"]].rename(columns={col: "y", "N": "Ny"}), on="PLAYER_ID")
        m = m[(m["N"] >= MIN_PRED) & (m["Ny"] >= MIN_TARGET)].dropna(subset=[col, "y"])
        if len(m) < 40:
            continue
        x, xp, N, Np = m[col], m["xp"], m["N"], m["Np"].fillna(0)
        has = xp.notna()
        preds = {"raw": x}
        for lam in lams:
            w = N / (N + lam * Np)
            preds[f"blend_{lam}"] = (w * x + (1 - w) * xp.fillna(x)).where(has, x)
        young = m["AGE"] <= YOUNG
        for b in betas:
            preds[f"trend_{b}"] = (x + b * (x - xp)).where(has & young, x).clip(0, 1)
        groups = {"all": pd.Series(True, index=m.index), "young": young, "low_min": N < 800, "has_prior": has}
        for g, mask in groups.items():
            if mask.sum() < 20:
                continue
            yy = m.loc[mask, "y"]
            base_r, base_mse = _sp(x[mask], yy), float(((x[mask] - yy) ** 2).mean())
            for k, pr in preds.items():
                if k == "raw":
                    continue
                rows.append({"noun": noun, "pred": k, "group": g, "n": int(mask.sum()),
                             "d_rho": _sp(pr[mask], yy) - base_r, "d_mse": float(((pr[mask] - yy) ** 2).mean()) - base_mse})
    return rows


def run(data_dir: Path, nouns=CORE) -> dict:
    files = sorted(Path(data_dir).glob("20??-??__player_scores.parquet"))
    seasons = [f.name[:7] for f in files]
    fr = {s: pd.read_parquet(f) for s, f in zip(seasons, files)}
    rows = []
    for a, b, c in zip(seasons, seasons[1:], seasons[2:]):
        if int(b[:4]) != int(a[:4]) + 1 or int(c[:4]) != int(b[:4]) + 1:
            continue
        for r in triple_stats(fr[a], fr[b], fr[c], nouns):
            rows.append({"triple": f"{a}>{b}>{c}", **r})
    df = pd.DataFrame(rows)
    out = {"triples": int(df["triple"].nunique()) if len(df) else 0, "table": []}
    if df.empty:
        return out
    per = df.groupby(["pred", "group", "triple"])[["d_rho", "d_mse"]].mean().reset_index()
    for (pred, g), x in per.groupby(["pred", "group"]):
        k = len(x)
        out["table"].append({"pred": pred, "group": g, "triples": k,
                             "d_rho": round(float(x["d_rho"].mean()), 4), "d_rho_se": round(float(x["d_rho"].std(ddof=1) / np.sqrt(k)), 4),
                             "d_mse": round(float(x["d_mse"].mean()), 5), "triples_rho_up": int((x["d_rho"] > 0).sum()),
                             "triples_mse_down": int((x["d_mse"] < 0).sum())})
    return out


def to_markdown(rep: dict) -> str:
    L = ["# C2 — Sezonlar arası yumuşatma ölçümü: t+1 sezonu yordama", "",
         f"{rep['triples']} ardışık sezon üçlüsü (t-1, t, t+1), 12 çekirdek noun. Δ = tahminci − ham x_t; **pozitif Δρ ve negatif ΔMSE = iyileşme**. "
         f"Hedef ≥{int(MIN_TARGET)} dk. blend_λ: dakika-ağırlıklı harman (önceki sezon ağırlığı λ); trend_β: yalnız ≤{int(YOUNG)} yaş, x_t + β(x_t − x_t-1).", "",
         "| Tahminci | Grup | ΔSpearman | SE | ΔMSE | ρ artan üçlü | MSE azalan üçlü |", "|---|---|---|---|---|---|---|"]
    for r in sorted(rep["table"], key=lambda r: (r["group"], r["pred"])):
        L.append(f"| {r['pred']} | {r['group']} | {r['d_rho']:+.4f} | {r['d_rho_se']:.4f} | {r['d_mse']:+.5f} | {r['triples_rho_up']}/{r['triples']} | {r['triples_mse_down']}/{r['triples']} |")
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(ROOT / "data"))
    ap.add_argument("--out", default=str(ROOT / "docs" / "reports"))
    a = ap.parse_args(argv)
    rep = run(Path(a.data))
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    (out / "c2-cross-season.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    md = to_markdown(rep)
    (out / "c2-cross-season.md").write_text(md, encoding="utf-8")
    print(md)


if __name__ == "__main__":
    main()
