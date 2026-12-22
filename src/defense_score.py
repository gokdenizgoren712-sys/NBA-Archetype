# -*- coding: utf-8 -*-
"""SAVUNMA PUANI (ayrı bir puan; overall/tier/primary_arch/sıralamalara DOKUNMAZ). API alanları bayrakla KAPALI gelir (DEFENSE_SCORE_ENABLED=1).

Tanım (sezon içi 0-100 persantil):
  sinyal = 0.5·z(A) + 0.5·z(B)        A = 25 arketip skorundan ridge ile öğrenilmiş 'sonraki sezon D-RAPM' tahmini (RAPM özellik DEĞİL),
                                      B = DBPM (gerçek B-Ref). z ve persantil yalnız YETERLİ dakikası olan oyuncular arasında (evidence != low).
  defense_score      : tüm uygun oyunculara göre persantil (0-100)
  defense_score_pos  : aynı pozisyondaki uygun oyunculara göre persantil
Puan YOK (None) + defense_note nedeni: low_minutes | proxy_dbpm (DBPM gerçek B-Ref değil) | no_dbpm | no_model.
Katsayılar sürümlü dosyada: data/defense_score_v1.json (eğitim sezonları, üretim komutu, geçerli sezonlar dosyanın içinde).
Üretim: python -m src.defense_score --train
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "config")]

COEF_FILE = ROOT / "data" / "defense_score_v1.json"
SIGNAL_WEIGHTS = {"A": 0.5, "B": 0.5}
REAL_DBPM_DECIMAL_SHARE = 0.90        # gerçek B-Ref DBPM tek ondalık; proxy iki ondalık yazılır (compute_bpm .round(2))
POS_MAP = {"PG": "PG", "SG": "SG", "SF": "SF", "PF": "PF", "C": "C", "G": "SG", "F": "SF", "G-F": "SG", "F-G": "SF", "F-C": "PF", "C-F": "C", "GF": "SG", "FC": "PF",
           "GUARD": "SG", "FORWARD": "SF", "CENTER": "C", "GUARD-FORWARD": "SG", "FORWARD-GUARD": "SF", "CENTER-FORWARD": "C", "FORWARD-CENTER": "PF"}
NOTES = {"low_minutes": "Minutes below the evidence floor", "proxy_dbpm": "DBPM is an estimate, not real Basketball-Reference data",
         "no_dbpm": "No DBPM for this player", "no_model": "Defense model unavailable"}
API_FIELDS = ("defense_score", "defense_score_pos", "defense_confidence", "defense_note")


def enabled() -> bool:
    return os.environ.get("DEFENSE_SCORE_ENABLED", "").strip().lower() in ("1", "true", "yes", "on")


def allow_proxy() -> bool:
    """Varsayılan KAPALI. Açılırsa proxy DBPM'li sezonda da puan üretilir (defense_confidence='low', defense_note='proxy_dbpm')."""
    return os.environ.get("DEFENSE_SCORE_ALLOW_PROXY", "").strip().lower() in ("1", "true", "yes", "on")


def feature_cols(df: pd.DataFrame) -> list[str]:
    return [c for c in df.columns if c.startswith("score_") and c != "score_playoff_comp"]


def dbpm_is_real(df: pd.DataFrame) -> bool:
    """DBPM gerçek B-Ref mi? Gerçek değerler tek ondalık; proxy (compute_bpm) iki ondalık. Doluların ≥%90'ı tek ondalıksa gerçek."""
    x = pd.to_numeric(df.get("DBPM"), errors="coerce").dropna()
    return bool(len(x) >= 20 and (x.round(1) == x).mean() >= REAL_DBPM_DECIMAL_SHARE)


def pos5(s: pd.Series) -> pd.Series:
    return s.map(lambda x: POS_MAP.get(str(x).split("/")[0].strip().upper(), "?") if isinstance(x, str) else "?")


def _z(s: pd.Series) -> pd.Series:
    sd = s.std()
    return ((s - s.mean()) / sd).fillna(0.0) if sd and sd > 0 else s * 0.0


def _evidence(df: pd.DataFrame) -> pd.Series:
    if "evidence" in df.columns and df["evidence"].notna().any():
        return df["evidence"]
    from score_compat import evidence_from_frame
    ev = evidence_from_frame(df)
    return ev if ev is not None else pd.Series("high", index=df.index)


def load_coefs(path: Path | None = None) -> dict | None:
    p = Path(path or COEF_FILE)
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:                                   # noqa: BLE001
        return None


def raw_A(df: pd.DataFrame, coefs: dict) -> pd.Series:
    """A sinyali: standartlaştırılmış 25 skor sütunu · ridge katsayıları (eksik sütun 0)."""
    cols = coefs["features"]
    X = pd.DataFrame({c: pd.to_numeric(df[c], errors="coerce").fillna(0.0) if c in df.columns else 0.0 for c in cols}, index=df.index)
    mu = pd.Series(coefs["mu"]); sd = pd.Series(coefs["sd"])
    return ((X - mu[cols]) / sd[cols]) @ pd.Series(coefs["coef"])[cols] + coefs["intercept"]


def _pct100(s: pd.Series) -> pd.Series:
    return (s.rank(pct=True, method="average") * 100).round()


def compute(df: pd.DataFrame, coefs: dict | None = None, dbpm_real: bool | None = None, explain: bool = False, proxy_ok: bool | None = None) -> pd.DataFrame:
    """df: bir sezonun player_scores tablosu. Döner: df ile AYNI indeks, sütunlar API_FIELDS (+ explain için ek). Girdiyi DEĞİŞTİRMEZ."""
    coefs = coefs if coefs is not None else load_coefs()
    out = pd.DataFrame(index=df.index, columns=[*API_FIELDS], dtype=object)
    out["defense_score"] = np.nan; out["defense_score_pos"] = np.nan
    if coefs is None:
        out["defense_note"] = "no_model"
        return out
    real = dbpm_is_real(df) if dbpm_real is None else bool(dbpm_real)
    ev = _evidence(df)
    dbpm = pd.to_numeric(df["DBPM"], errors="coerce") if "DBPM" in df.columns else pd.Series(np.nan, index=df.index)
    proxy_ok = allow_proxy() if proxy_ok is None else bool(proxy_ok)
    ok = (ev != "low") & dbpm.notna() & (real | proxy_ok)
    note = pd.Series(None, index=df.index, dtype=object)
    note[ev == "low"] = "low_minutes"
    note[(ev != "low") & dbpm.isna()] = "no_dbpm"
    if not real:
        note[(ev != "low") & dbpm.notna()] = "proxy_dbpm"
    sub = df.loc[ok]
    if len(sub) >= 30:
        zA = _z(raw_A(sub, coefs)); zB = _z(dbpm[ok])
        sig = SIGNAL_WEIGHTS["A"] * zA + SIGNAL_WEIGHTS["B"] * zB
        out.loc[ok, "defense_score"] = _pct100(sig)
        pos = pos5(sub["POSITION"]) if "POSITION" in sub.columns else pd.Series("?", index=sub.index)
        out.loc[ok, "defense_score_pos"] = sig.groupby(pos).transform(lambda x: _pct100(x) if len(x) >= 8 else np.nan)
        if explain:
            out["sig"] = np.nan; out["zA"] = np.nan; out["zB"] = np.nan
            out.loc[ok, "sig"] = sig; out.loc[ok, "zA"] = zA; out.loc[ok, "zB"] = zB
    conf = np.where(ev == "high", "high", "med") if real else np.full(len(df), "low", dtype=object)
    out["defense_confidence"] = np.where(out["defense_score"].notna(), conf, None)
    out["defense_note"] = note.where(out["defense_score"].isna() | (not real), None)
    out.loc[out["defense_score"].isna() & out["defense_note"].isna(), "defense_note"] = "no_model"
    return out


def apply_fields(df: pd.DataFrame, season: str | None = None) -> pd.DataFrame:
    """API katmanı: bayrak KAPALIYKEN df'i AYNEN döner (yeni alan yok). Açıkken API_FIELDS sütunlarını ekler (None → NaN/None)."""
    if not enabled() or df is None or len(df) == 0:
        return df
    try:
        d = compute(df)
        out = df.copy()
        for c in API_FIELDS:
            out[c] = d[c].values
        return out
    except Exception:                                   # noqa: BLE001
        return df


# ── Eğitim: koefisyan dosyasını üret ────────────────────────────────────────
def train(seasons: list[str] | None = None, write: bool = True) -> dict:
    from sklearn.linear_model import RidgeCV
    from src import rapm_forecast as rf
    seasons = seasons or [f"{y}-{(y + 1) % 100:02d}" for y in range(2013, 2026)]
    rapm = pd.read_csv(rf.RAPM_CSV)
    scores = rf.load_scores(seasons)
    cols = feature_cols(scores)
    scores[cols] = scores[cols].fillna(0.0)
    pairs = rf.build_pairs(rapm, scores).dropna(subset=cols + ["D"])
    mu, sd = pairs[cols].mean(), pairs[cols].std() + 1e-9
    m = RidgeCV(alphas=rf.ALPHAS).fit((pairs[cols] - mu) / sd, pairs["D"])
    targets = sorted(pairs["season"].unique())
    rec = {"version": "1", "created": pd.Timestamp.now("UTC").strftime("%Y-%m-%d"), "league": "NBA",
           "description": "Savunma puanı A sinyali: 25 arketip skoru → sonraki sezon D-RAPM (ridge). RAPM özellik olarak KULLANILMAZ.",
           "features": cols, "mu": {c: float(mu[c]) for c in cols}, "sd": {c: float(sd[c]) for c in cols},
           "coef": {c: float(v) for c, v in zip(cols, m.coef_)}, "intercept": float(m.intercept_), "alpha": float(m.alpha_),
           "signal_weights": SIGNAL_WEIGHTS, "train_feature_seasons": sorted(pairs["prev_season"].unique()), "train_target_seasons": targets,
           "n_rows": int(len(pairs)), "command": "python -m src.defense_score --train",
           "valid_for": "NBA, player_scores olan sezonlar (2013-14 → güncel) ve DBPM'i gerçek B-Ref olan sezonlar; proxy DBPM'de puan üretilmez",
           "rules": {"evidence_low_no_score": True, "dbpm_real_decimal_share": REAL_DBPM_DECIMAL_SHARE, "min_players_for_percentile": 30, "min_players_per_position": 8}}
    if write:
        COEF_FILE.write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    return rec


def main() -> int:
    if "--train" in sys.argv:
        r = train()
        print(f"yazıldı: {COEF_FILE.name} satır={r['n_rows']} alpha={r['alpha']:.2f} hedef sezonlar {r['train_target_seasons'][0]}…{r['train_target_seasons'][-1]}")
        return 0
    print(__doc__)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
