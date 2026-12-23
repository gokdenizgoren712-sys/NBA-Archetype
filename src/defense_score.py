# -*- coding: utf-8 -*-
"""SAVUNMA PUANI (ayrı bir puan; overall/tier/primary_arch/sıralamalara DOKUNMAZ). API alanları AÇIK (Gökdeniz onayı 2026-12-23); DEFENSE_SCORE_ENABLED=0 kapatır.

Tanım (sezon içi 0-100 persantil), 2. tur kararı: SİNYAL YALNIZ A.
  A = 25 arketip skorundan ridge ile öğrenilmiş 'sonraki sezon D-RAPM' tahmini (RAPM özellik DEĞİL). DBPM/B-Ref KARIŞMAZ (AB karşılaştırma
      olarak yalnız rapor modülünde: compute(signal="AB")). z ve persantil yalnız YETERLİ dakikası olan oyuncular arasında (evidence != low).
  defense_score      : tüm uygun oyunculara göre persantil (0-100)
  defense_score_pos  : aynı pozisyondaki uygun oyunculara göre persantil; YALNIZ pozisyon kaynağı B-Ref ise (yoksa None + defense_pos_note)
Puan YOK (None) + defense_note: low_minutes | no_model. Puan VAR ama sezonun DBPM'i proxy (B-Ref'siz/erken sezon) ise defense_note="early_season",
güven en çok "med". defense_pos_note: position_not_bref | pos_group_small | unknown_position (yalnız puanı olup pozisyon puanı olmayanda).
Katsayılar sürümlü dosyada: data/defense_score_v2.json (v1 = AB'li ilk sürüm, rapor için dondurulmuş). Üretim: python -m src.defense_score --train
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

COEF_FILE = ROOT / "data" / "defense_score_v2.json"
COEF_FILE_V1 = ROOT / "data" / "defense_score_v1.json"          # AB (0.5·A + 0.5·DBPM) ilk sürüm; rapor karşılaştırması için dondurulmuş
SIGNAL_WEIGHTS = {"A": 1.0}
AB_WEIGHTS = {"A": 0.5, "B": 0.5}
REAL_DBPM_DECIMAL_SHARE = 0.90        # gerçek B-Ref DBPM tek ondalık; proxy iki ondalık yazılır (compute_bpm .round(2))
POS_MAP = {"PG": "PG", "SG": "SG", "SF": "SF", "PF": "PF", "C": "C", "G": "SG", "F": "SF", "G-F": "SG", "F-G": "SF", "F-C": "PF", "C-F": "C", "GF": "SG", "FC": "PF",
           "GUARD": "SG", "FORWARD": "SF", "CENTER": "C", "GUARD-FORWARD": "SG", "FORWARD-GUARD": "SF", "CENTER-FORWARD": "C", "FORWARD-CENTER": "PF"}
NOTES = {"low_minutes": "Minutes below the evidence floor", "early_season": "Early-season estimate: position and BPM data are not final yet",
         "no_model": "Defense model unavailable"}
POS_NOTES = {"position_not_bref": "Position is not from Basketball-Reference", "pos_group_small": "Too few players at this position", "unknown_position": "Position unknown"}
API_FIELDS = ("defense_score", "defense_score_pos", "defense_confidence", "defense_note", "defense_pos_note")


def enabled() -> bool:
    return os.environ.get("DEFENSE_SCORE_ENABLED", "1").strip().lower() not in ("0", "false", "no", "off")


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


def position_is_bref(df: pd.DataFrame, season: str | None, dirs: list | None = None) -> pd.Series:
    """Oyuncu başına: POSITION B-Ref'ten mi? Kanıt sırası: (1) tabloda bref_pos sütunu; (2) sezonun taze ham tablosu: merged_bref ise
    bref_pos dolu olan oyuncular, plain merged (B-Ref düşmüş) ise hiçbiri; (3) ham tablo yok ama {sezon}__bref_advanced.parquet varsa
    (eski sezonlar B-Ref ile kuruldu) hepsi; (4) kanıt yok → False (muhafazakâr)."""
    no = pd.Series(False, index=df.index)
    if "bref_pos" in df.columns:
        return df["bref_pos"].notna()
    if not season:
        return no
    dirs = [Path(d) for d in (dirs or [ROOT / "data"])]
    try:
        from archetype_v2_multi import pick_raw
        q, info = pick_raw(season, dirs)
    except Exception:                                   # noqa: BLE001
        q, info = None, {}
    if q is not None:
        if info.get("raw_kind") != "merged_bref":
            return no
        try:
            r = pd.read_parquet(q, columns=["PLAYER_ID", "bref_pos"])
            ids = set(r.loc[r["bref_pos"].notna(), "PLAYER_ID"].astype(int))
            return df["PLAYER_ID"].astype(int).isin(ids) if "PLAYER_ID" in df.columns else no
        except Exception:                               # noqa: BLE001
            return no
    if any((d / f"{season}__bref_advanced.parquet").exists() for d in dirs):
        return pd.Series(True, index=df.index)
    return no


def compute(df: pd.DataFrame, coefs: dict | None = None, dbpm_real: bool | None = None, explain: bool = False, signal: str = "A",
            pos_bref: pd.Series | bool | None = None, early: bool | None = None) -> pd.DataFrame:
    """df: bir sezonun player_scores tablosu. Döner: df ile AYNI indeks, sütunlar API_FIELDS (+ explain için ek). Girdiyi DEĞİŞTİRMEZ.
    signal="A" (canlı tanım) | "AB" (rapor karşılaştırması: 0.5·A + 0.5·DBPM; gerçek DBPM ister, B-Ref'siz sezonda puan üretmez).
    pos_bref: oyuncu başına (ya da hepsi için bool) pozisyon B-Ref mi; None → bilinmiyor → defense_score_pos None."""
    coefs = coefs if coefs is not None else load_coefs()
    out = pd.DataFrame(index=df.index, columns=[*API_FIELDS], dtype=object)
    out["defense_score"] = np.nan; out["defense_score_pos"] = np.nan
    if coefs is None:
        out["defense_note"] = "no_model"
        return out
    real = dbpm_is_real(df) if dbpm_real is None else bool(dbpm_real)
    ev = _evidence(df)
    ok = ev != "low"
    dbpm = pd.to_numeric(df["DBPM"], errors="coerce") if "DBPM" in df.columns else pd.Series(np.nan, index=df.index)
    if signal == "AB":
        ok = ok & dbpm.notna() & real
    early = (not real) if early is None else bool(early)
    pb = pd.Series(bool(pos_bref), index=df.index) if isinstance(pos_bref, (bool, np.bool_)) else (pos_bref.reindex(df.index).fillna(False).astype(bool) if pos_bref is not None else pd.Series(False, index=df.index))
    pos_note = pd.Series(None, index=df.index, dtype=object)
    sub = df.loc[ok]
    if len(sub) >= 30:
        zA = _z(raw_A(sub, coefs))
        if signal == "AB":
            zB = _z(dbpm[ok]); sig = AB_WEIGHTS["A"] * zA + AB_WEIGHTS["B"] * zB
        else:
            sig = zA
        out.loc[ok, "defense_score"] = _pct100(sig)
        pos = pos5(sub["POSITION"]) if "POSITION" in sub.columns else pd.Series("?", index=sub.index)
        elig = pb[ok] & (pos != "?")
        ps = pd.Series(np.nan, index=sub.index)
        if elig.any():
            ps[elig] = sig[elig].groupby(pos[elig]).transform(lambda x: _pct100(x) if len(x) >= 8 else np.nan)
        out.loc[ok, "defense_score_pos"] = ps
        why = pd.Series(None, index=sub.index, dtype=object)
        why[~pb[ok]] = "position_not_bref"
        why[pb[ok] & (pos == "?")] = "unknown_position"
        why[elig & ps.isna()] = "pos_group_small"
        pos_note[ok] = why
        if explain:
            out["sig"] = np.nan; out["zA"] = np.nan
            out.loc[ok, "sig"] = sig; out.loc[ok, "zA"] = zA
            if signal == "AB":
                out["zB"] = np.nan; out.loc[ok, "zB"] = zB
    has = out["defense_score"].notna()
    conf = pd.Series(np.where(ev == "high", "high", "med"), index=df.index, dtype=object)
    if early:
        conf[:] = "med"                                   # B-Ref'siz/erken sezonda en çok "med"
    out["defense_confidence"] = conf.where(has, None)
    note = pd.Series(None, index=df.index, dtype=object)
    note[ev == "low"] = "low_minutes"
    if early:
        note[has] = "early_season"
    note[~has & note.isna()] = "no_model"
    out["defense_note"] = note
    out["defense_pos_note"] = pos_note.where(has & out["defense_score_pos"].isna(), None)
    return out


def apply_fields(df: pd.DataFrame, season: str | None = None, dirs: list | None = None) -> pd.DataFrame:
    """API katmanı: bayrak KAPALIYKEN df'i AYNEN döner (yeni alan yok). Açıkken API_FIELDS sütunlarını ekler (None → NaN/None)."""
    if not enabled() or df is None or len(df) == 0:
        return df
    try:
        d = compute(df, pos_bref=position_is_bref(df, season, dirs))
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
    rec = {"version": "2", "signal": "A", "created": pd.Timestamp.now("UTC").strftime("%Y-%m-%d"), "league": "NBA",
           "description": "Savunma puanı A sinyali: 25 arketip skoru → sonraki sezon D-RAPM (ridge). RAPM özellik olarak KULLANILMAZ.",
           "features": cols, "mu": {c: float(mu[c]) for c in cols}, "sd": {c: float(sd[c]) for c in cols},
           "coef": {c: float(v) for c, v in zip(cols, m.coef_)}, "intercept": float(m.intercept_), "alpha": float(m.alpha_),
           "signal_weights": SIGNAL_WEIGHTS, "ab_weights_report_only": AB_WEIGHTS, "train_feature_seasons": sorted(pairs["prev_season"].unique()), "train_target_seasons": targets,
           "n_rows": int(len(pairs)), "command": "python -m src.defense_score --train",
           "valid_for": "NBA, player_scores olan sezonlar (2013-14 → güncel). DBPM/B-Ref GEREKMEZ: proxy/B-Ref'siz sezonda puan verilir (defense_note=early_season); pozisyon-içi puan yalnız B-Ref pozisyonunda",
           "rules": {"evidence_low_no_score": True, "early_season_when_dbpm_not_real": True, "dbpm_real_decimal_share": REAL_DBPM_DECIMAL_SHARE, "min_players_for_percentile": 30, "min_players_per_position": 8}}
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
