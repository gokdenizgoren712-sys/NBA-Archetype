# -*- coding: utf-8 -*-
"""A3 — Kanıt miktarı + büzme (shrinkage) ÖLÇÜMÜ (EK RAPOR; canlı skor formülünü DEĞİŞTİRMEZ).

Soru: az dakikalı oyuncunun noun skoru lig ortasına doğru büzülürse, ARDINDAN gelen sezonun (kanıtı yüksek) skorunu daha iyi
yordar mı? Plan kabul koşulu: "iyileşmiyorsa girmez".

Yöntem: ardışık sezon çiftleri (t → t+1), her çekirdek noun için
  tahminci  x_t   = ham skor            |  x̃_t(k) = m + w·(x_t − m),  w = N/(N+k),  N = GP·MIN (toplam dakika)
  hedef     y_t+1 = ertesi sezonun aynı noun skoru, yalnız N_{t+1} ≥ MIN_TARGET olan oyuncular (hedef gürültüsü düşük)
  örneklem  t sezonunda N_t ≥ MIN_PRED olan oyuncular (az dakikalılar dahil — büzmenin etkisi orada)
  ölçüt     Pearson r(x, y) (havuz) ve YALNIZ az-kanıt grubunda (N_t < LOW) r; fark = büzmeli − ham.
Pozitif fark = büzme yordamayı iyileştiriyor. Sezon çiftleri bağımsız tekrar sayılır (ortalama ± SE).

Kanıt rozeti (evidence): dakikaya göre low/med/high — Kart tarafındaki UNRATED_PCT_CAP / eff_games eşikleriyle uyumlu bir
GÖSTERİM katmanı; skoru değiştirmez.

Kullanım:  python -m src.evidence_report [--data data] [--out docs/reports]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
CORE = ["Engine", "Ecosystem", "Hub", "Connector", "Creator", "Anchor", "Spacer", "Finisher", "Force", "Initiator", "Stopper", "Rim Runner"]
MIN_PRED = 150.0       # t sezonunda bu kadar toplam dakikası olanlar örnekte
MIN_TARGET = 1500.0    # t+1'de hedef güvenilir sayılan dakika
LOW = 800.0            # az-kanıt grubu üst sınırı (toplam dakika)
KS = (250.0, 500.0, 1000.0, 2000.0)
EVIDENCE_BANDS = ((0.0, 700.0, "low"), (700.0, 1400.0, "med"), (1400.0, float("inf"), "high"))   # score_compat EFF_GAMES eşikleri


def evidence_label(total_minutes) -> str:
    """Toplam dakika → low/med/high (eşikler score_compat'taki 700 / 1400 dk ile aynı)."""
    if total_minutes is None or (isinstance(total_minutes, float) and np.isnan(total_minutes)):
        return "low"
    for lo, hi, lab in EVIDENCE_BANDS:
        if lo <= float(total_minutes) < hi:
            return lab
    return "high"


def shrink(x: pd.Series, n: pd.Series, k: float, center: float) -> pd.Series:
    w = n / (n + k)
    return center + w * (x - center)


def _season_frame(df: pd.DataFrame) -> pd.DataFrame:
    d = df.copy()
    d["N"] = d["GP"].fillna(0) * d["MIN"].fillna(0)
    return d


def pair_stats(a: pd.DataFrame, b: pd.DataFrame, nouns=CORE, ks=KS) -> list[dict]:
    """Bir sezon çifti için (noun, k) başına r_ham, r_büzme (havuz ve az-kanıt)."""
    a, b = _season_frame(a), _season_frame(b)
    m = a.merge(b[["PLAYER_ID", "N"] + [f"score_{n}" for n in nouns if f"score_{n}" in b.columns]], on="PLAYER_ID", suffixes=("", "_y"))
    m = m[(m["N"] >= MIN_PRED) & (m["N_y"] >= MIN_TARGET)]
    rows = []
    for n in nouns:
        cx, cy = f"score_{n}", f"score_{n}_y"
        if cx not in m.columns or cy not in m.columns:
            continue
        mm = m.dropna(subset=[cx, cy])
        if len(mm) < 30:
            continue
        stable = a[a["N"] >= MIN_TARGET][cx].dropna()
        center = float(stable.mean()) if len(stable) else float(mm[cx].mean())
        low = mm["N"] < LOW
        raw_all = float(np.corrcoef(mm[cx], mm[cy])[0, 1])
        raw_low = float(np.corrcoef(mm.loc[low, cx], mm.loc[low, cy])[0, 1]) if low.sum() >= 15 else np.nan
        mse_raw_low = float(((mm.loc[low, cx] - mm.loc[low, cy]) ** 2).mean()) if low.sum() >= 15 else np.nan
        for k in ks:
            xs = shrink(mm[cx], mm["N"], k, center)
            r_all = float(np.corrcoef(xs, mm[cy])[0, 1])
            r_low = float(np.corrcoef(xs[low], mm.loc[low, cy])[0, 1]) if low.sum() >= 15 else np.nan
            mse_low = float(((xs[low] - mm.loc[low, cy]) ** 2).mean()) if low.sum() >= 15 else np.nan
            rows.append({"noun": n, "k": k, "n": int(len(mm)), "n_low": int(low.sum()), "raw_all": raw_all, "shr_all": r_all,
                         "raw_low": raw_low, "shr_low": r_low, "mse_raw_low": mse_raw_low, "mse_shr_low": mse_low})
    return rows


def run(data_dir: Path, nouns=CORE, ks=KS) -> dict:
    files = sorted(Path(data_dir).glob("20??-??__player_scores.parquet"))
    seasons = [f.name[:7] for f in files]
    frames = {s: pd.read_parquet(f) for s, f in zip(seasons, files)}
    rows = []
    for s0, s1 in zip(seasons, seasons[1:]):
        if int(s1[:4]) != int(s0[:4]) + 1:
            continue
        for r in pair_stats(frames[s0], frames[s1], nouns, ks):
            rows.append({"pair": f"{s0}->{s1}", **r})
    df = pd.DataFrame(rows)
    out = {"pairs": int(df["pair"].nunique()) if len(df) else 0, "by_k": {}, "by_noun_best_k": {}}
    if df.empty:
        return out
    df["d_all"] = df["shr_all"] - df["raw_all"]
    df["d_low"] = df["shr_low"] - df["raw_low"]
    df["d_mse_low"] = df["mse_shr_low"] - df["mse_raw_low"]
    for k, g in df.groupby("k"):
        per_pair = g.groupby("pair")[["d_all", "d_low", "d_mse_low"]].mean()
        out["by_k"][str(int(k))] = {
            "d_all_mean": round(float(per_pair["d_all"].mean()), 4), "d_all_se": round(float(per_pair["d_all"].std(ddof=1) / np.sqrt(len(per_pair))), 4),
            "d_low_mean": round(float(per_pair["d_low"].mean()), 4), "d_low_se": round(float(per_pair["d_low"].std(ddof=1) / np.sqrt(len(per_pair))), 4),
            "d_mse_low_mean": round(float(per_pair["d_mse_low"].mean()), 5), "pairs_mse_improved_low": int((per_pair["d_mse_low"] < 0).sum()),
            "pairs_improved_low": int((per_pair["d_low"] > 0).sum()), "pairs": int(len(per_pair))}
    best = min(out["by_k"], key=lambda k: -out["by_k"][k]["d_low_mean"])
    out["best_k"] = int(best)
    nb = df[df["k"] == float(best)].groupby("noun")[["d_all", "d_low"]].mean().round(4)
    out["by_noun_best_k"] = nb.to_dict("index")
    out["raw_r"] = {"all": round(float(df[df["k"] == float(best)]["raw_all"].mean()), 4), "low": round(float(df[df["k"] == float(best)]["raw_low"].mean()), 4)}
    return out


def to_markdown(rep: dict) -> str:
    L = ["# A3 — Büzme (shrinkage) ölçümü: ertesi sezon skorunu yordama", "",
         f"{rep['pairs']} ardışık sezon çifti, 12 çekirdek noun. Tahminci: t sezonu skoru (ham ya da N/(N+k) ile lig ortasına büzülmüş); hedef: t+1 sezonu aynı noun skoru (≥{int(MIN_TARGET)} dk). "
         f"Fark = r(büzmeli) − r(ham); pozitif = iyileşme. 'Az kanıt' = N<{int(LOW)} dk.", "",
         "Ek: `ΔMSE az-kanıt` = (büzmeli − ham skor − hedef)² ortalaması farkı, YENİDEN KALİBRASYONSUZ (negatif = büyüklük kalibrasyonu iyileşiyor; sıralama değil).", "",
         "| k (dk) | Δr havuz | SE | Δr az-kanıt | SE | az-kanıtta r iyileşen çift | ΔMSE az-kanıt | MSE iyileşen çift |", "|---|---|---|---|---|---|---|---|"]
    for k, v in rep["by_k"].items():
        L.append(f"| {k} | {v['d_all_mean']:+.4f} | {v['d_all_se']:.4f} | {v['d_low_mean']:+.4f} | {v['d_low_se']:.4f} | {v['pairs_improved_low']}/{v['pairs']} | {v['d_mse_low_mean']:+.5f} | {v['pairs_mse_improved_low']}/{v['pairs']} |")
    if rep.get("raw_r"):
        L += ["", f"Ham skorun ertesi sezonu yordaması: havuz r≈{rep['raw_r']['all']}, az-kanıt r≈{rep['raw_r']['low']}. En iyi k={rep['best_k']}.", "",
              "## Noun bazında (en iyi k)", "", "| Noun | Δr havuz | Δr az-kanıt |", "|---|---|---|"]
        for n, v in rep["by_noun_best_k"].items():
            L.append(f"| {n} | {v['d_all']:+.4f} | {v['d_low']:+.4f} |")
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(ROOT / "data"))
    ap.add_argument("--out", default=str(ROOT / "docs" / "reports"))
    a = ap.parse_args(argv)
    rep = run(Path(a.data))
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    (out / "a3-shrinkage.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    md = to_markdown(rep)
    (out / "a3-shrinkage.md").write_text(md, encoding="utf-8")
    print(md)


if __name__ == "__main__":
    main()
