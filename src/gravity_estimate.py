# -*- coding: utf-8 -*-
"""2025-26 NBA: NBA.com Gravity listesinde olmayan oyuncu için TAHMİNİ Gravity özelliği (Gökdeniz onayı, 2026-12-22).

Kapsam (bilinçli dar): yalnız 2025-26, yalnız P(bileşik ≥ eşik) ≥ 0.80 kuralını geçen oyuncu (+ dakika/GP tabanı: MPG≥12, GP≥10).
Kural isimle yazılmaz; sonuç `data/2025-26__gravity_estimates.json`'da durur (CLI ile üretilir, test yeniden üretilebilirliği denetler).
İlkeler:
  * NBA'in gerçek değeri varsa HER ZAMAN o kullanılır: tahmin yalnız listede OLMAYAN oyuncu için; parquet'te gerçek (nötr 0.5 dışı) değer
    varsa kaplama uygulanmaz.
  * Tahmin skor parquet'ine ve eğitim/ölçüm verisine YAZILMAZ; yalnız API'nin okuduğu çerçeveye kaplanır (`est_score_Gravity`,
    `gravity_estimated`, `estimated_modifiers`). Overall, primary_arch ve başka oyuncunun hiçbir değeri değişmez.
  * İmza ağırlıkları, eşikler, MIN_PRIMARY değişmez. 2026-27 tahminleri BAĞLI DEĞİL.
CLI: python -m src.gravity_estimate [--write]
"""
from __future__ import annotations

import argparse
import json
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
SEASON = "2025-26"
P_RULE, MIN_MPG, MIN_GP = 0.80, 12.0, 10
NEUTRAL = 0.5                                   # build_score_table'ın listede olmayana verdiği nötr Gravity skoru
MODIFIER = "Gravity"
FILE = ROOT / "data" / f"{SEASON}__gravity_estimates.json"


def compute(season: str = SEASON) -> dict:
    from src import gravity_impact as gi
    from src import gravity_predict as gp
    d = pd.read_parquet(ROOT / "data" / f"{season}__merged_bref.parquet").reset_index(drop=True)
    tr = gp.fit_A(d)
    pred = gp.predict_A(d, tr)
    listed = d[gp.T1].notna().to_numpy()
    g = gi.gainers(d, pred, tr["sd"], listed, MIN_MPG, MIN_GP)
    ids = d["PLAYER_ID"].astype(int).to_numpy()
    rows = []
    for i in g.index:
        rows.append({"player_id": int(ids[i]), "estimate": float(round(pred[i], 3)), "p_pass": float(g.loc[i, "P"]),
                     "mpg": float(g.loc[i, "MPG"]), "gp": int(g.loc[i, "GP"])})
    return {"season": season, "modifier": MODIFIER, "threshold": gp.THR, "rule": {"p_min": P_RULE, "min_mpg": MIN_MPG, "min_gp": MIN_GP},
            "model": "ridge varyant A (hacim/tarz), eğitim: o sezon listedeki oyuncular", "resid_sd": round(float(tr["sd"]), 4),
            "neutral_score": NEUTRAL, "players": rows}


@lru_cache(maxsize=1)
def _load(path: str, _mtime: float) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def estimates(season: str) -> dict[int, float]:
    """{PLAYER_ID: tahmin} — yalnız 2025-26 ve dosya varsa; aksi halde boş."""
    if season != SEASON or not FILE.exists():
        return {}
    d = _load(str(FILE), FILE.stat().st_mtime)
    return {int(p["player_id"]): float(p["estimate"]) for p in d.get("players", [])}


def apply(df: pd.DataFrame, season: str) -> pd.DataFrame:
    """API çerçevesine kaplama (kopya döner). Her çerçeveye `gravity_estimated` ve `estimated_modifiers` eklenir (2025-26 dışında boş),
    böylece uçların şeması sezondan bağımsız aynı kalır. Gerçek değer (nötr olmayan score_Gravity) varsa kaplama YOK."""
    out = df.copy()
    out["gravity_estimated"] = False
    out["estimated_modifiers"] = [[] for _ in range(len(out))]
    est = estimates(season)
    if not est or "PLAYER_ID" not in out.columns or f"score_{MODIFIER}" not in out.columns:
        return out
    out["est_score_Gravity"] = np.nan
    col = f"score_{MODIFIER}"
    for idx in out.index[out["PLAYER_ID"].isin(est)]:
        v = float(out.at[idx, col]) if pd.notna(out.at[idx, col]) else 0.0
        if abs(v - NEUTRAL) > 1e-9 and v != 0.0:           # NBA'in gerçek değeri var → onu kullan
            continue
        out.at[idx, "est_score_Gravity"] = est[int(out.at[idx, "PLAYER_ID"])]
        out.at[idx, col] = est[int(out.at[idx, "PLAYER_ID"])]
        out.at[idx, "gravity_estimated"] = True
        out.at[idx, "estimated_modifiers"] = [MODIFIER]
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    r = compute()
    print(json.dumps(r, ensure_ascii=False, indent=1))
    if a.write:
        FILE.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
        print("yazıldı:", FILE)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
