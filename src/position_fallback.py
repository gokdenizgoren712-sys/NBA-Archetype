# -*- coding: utf-8 -*-
"""Yedek pozisyon kuralı (CANLIDA, 2026-12-23 onayı; POSITION_FALLBACK_ENABLED=0 kapatır) ve 'ya olsaydı' raporu.

Sorun (2026-12-22): B-Ref birleştirmesi sunucuda gerçekleşmeyince POSITION nba_api çıkarımına düşüyor (PG az, SF/PF fazla); POSITION noun
maskesine girdiği için primary_arch da etkileniyor.
Kural (genel): B-Ref'ten bu sezon pozisyon alınamadıysa oyuncunun PLAYER_ID ile bilinen EN SON B-Ref pozisyonu (önceki sezonların
`{sezon}__merged_bref.parquet` dosyalarında `bref_pos`), o da yoksa bugünkü nba_api çıkarımı. İsim eşleştirmesi YOK (yalnız PLAYER_ID).
Bu modül puan tablosunu DEĞİŞTİRMEZ: `last_known()` kuralı, `whatif()` ise skor tablosunu geçici klasörde yeniden kurup önce/sonra özetini üretir.
B-Ref engeli dolanılmaz: bu modül hiçbir şey çekmez, yalnız diskteki dosyaları okur."""
from __future__ import annotations

import os
import re
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
_FILE = re.compile(r"^(\d{4}-\d{2})__merged_bref\.parquet$")
POS5 = ("PG", "SG", "SF", "PF", "C")
ENV_FLAG = "POSITION_FALLBACK_ENABLED"


def enabled() -> bool:
    """Varsayılan AÇIK (Gökdeniz onayı 2026-12-23); POSITION_FALLBACK_ENABLED=0 kapatır. Açıkken build_season B-Ref pozisyonu olmayan oyuncuya geçen sezonun gerçek B-Ref pozisyonunu verir."""
    return os.environ.get(ENV_FLAG, "1").strip().lower() not in ("0", "false", "no", "off")


def season_before(season: str) -> str:
    y = int(season[:4]) - 1
    return f"{y}-{(y + 1) % 100:02d}"


def last_known(dirs: list[Path], before: str) -> pd.DataFrame:
    """PLAYER_ID → en son B-Ref pozisyonu (önce `before`'dan eski sezonlar, yeniden eskiye). Döner: PLAYER_ID, bref_pos, from_season."""
    files: dict[str, list[Path]] = {}
    for d in dirs:
        d = Path(d)
        if not d.is_dir():
            continue
        for p in d.iterdir():
            m = _FILE.match(p.name)
            if m and m.group(1) < before:
                files.setdefault(m.group(1), []).append(p)
    seen: dict[int, tuple[str, str]] = {}
    for s in sorted(files, reverse=True):
        for p in files[s]:                                       # aynı sezon birden çok klasörde: ilk bulunan (volume önce)
            try:
                d = pd.read_parquet(p, columns=["PLAYER_ID", "bref_pos"])
            except Exception:                                   # noqa: BLE001
                continue
            d = d.dropna(subset=["PLAYER_ID", "bref_pos"])
            for pid, pos in zip(d["PLAYER_ID"].astype(int), d["bref_pos"].astype(str)):
                if pid not in seen and pos in POS5:
                    seen[pid] = (pos, s)
            break
    return pd.DataFrame([{"PLAYER_ID": k, "bref_pos": v[0], "from_season": v[1]} for k, v in seen.items()],
                        columns=["PLAYER_ID", "bref_pos", "from_season"])


def _dist(s: pd.Series) -> dict:
    vc = s.fillna("?").astype(str).value_counts()
    return {k: int(vc.get(k, 0)) for k in (*POS5, "?") if k in vc.index or k in POS5}


def _scores_with_positions(season: str, work: Path, raw: pd.DataFrame, bref_pos: pd.Series) -> pd.DataFrame:
    """Geçici klasörde raw'ı bref_pos ile yazıp build_score_table'ı o klasörle koştur (collinearity_report ile aynı kalıp)."""
    import score_compat as sc
    tmp = Path(work) / "_posfb"
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    d = raw.copy()
    d["bref_pos"] = bref_pos.values
    d.to_parquet(tmp / f"{season}__merged_bref.parquet")
    for kind in ("merged", "playoff_merged"):
        p = Path(work) / f"{season}__{kind}.parquet"
        if p.exists():
            shutil.copyfile(p, tmp / p.name)
    old = sc.SEASON_INPUT_DIR
    sc.SEASON_INPUT_DIR = tmp
    try:
        return sc.build_score_table(season)
    finally:
        sc.SEASON_INPUT_DIR = old
        shutil.rmtree(tmp, ignore_errors=True)


def whatif(season: str, work: Path, live: pd.DataFrame, raw: pd.DataFrame, dirs: list[Path], top_n: int = 40,
           real_bref: pd.Series | None = None) -> dict:
    """Yedek kuralı uygulansaydı: konum/arketip/overall değişimi. live = şu an üretilen tablo (PLAYER_ID, POSITION, primary_arch, overall_score).
    raw = ham birleşik tablo (PLAYER_ID zorunlu). real_bref: varsa (PLAYER_ID→B-Ref pozisyonu) isabet ölçümü için."""
    sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT / "config"))
    lk = last_known(dirs, season)
    fb_map = dict(zip(lk["PLAYER_ID"].astype(int), lk["bref_pos"]))
    fb = raw["PLAYER_ID"].astype(int).map(fb_map)                 # bilinmeyen → NaN → mevcut nba_api çıkarımı
    alt = _scores_with_positions(season, work, raw, fb)
    cols = ["PLAYER_ID", "PLAYER_NAME", "POSITION", "primary_arch", "overall_score"]
    a = live[cols].copy(); b = alt[cols].copy()
    m = a.merge(b, on="PLAYER_ID", suffixes=("", "_fb"), how="inner")
    m["rank"] = m["overall_score"].rank(ascending=False, method="min")
    m["rank_fb"] = m["overall_score_fb"].rank(ascending=False, method="min")
    m["has_history"] = m["PLAYER_ID"].astype(int).isin(fb_map)
    pos_ch = m["POSITION"] != m["POSITION_fb"]; arch_ch = m["primary_arch"] != m["primary_arch_fb"]
    od = (m["overall_score_fb"] - m["overall_score"]).abs()
    top = m[m["overall_score"].notna() | m["overall_score_fb"].notna()].sort_values("rank").head(top_n)
    rows = [{"name": r["PLAYER_NAME"], "pos": r["POSITION"], "pos_fb": r["POSITION_fb"], "arch": r["primary_arch"], "arch_fb": r["primary_arch_fb"],
             "overall": None if pd.isna(r["overall_score"]) else round(float(r["overall_score"]), 3),
             "overall_fb": None if pd.isna(r["overall_score_fb"]) else round(float(r["overall_score_fb"]), 3),
             "rank": None if pd.isna(r["rank"]) else int(r["rank"]), "rank_fb": None if pd.isna(r["rank_fb"]) else int(r["rank_fb"])} for _, r in top.iterrows()]
    out = {"season": season, "players": int(len(m)), "with_history": int(m["has_history"].sum()), "without_history": int((~m["has_history"]).sum()),
           "history_seasons": sorted(lk["from_season"].unique().tolist()), "position_changed": int(pos_ch.sum()), "arch_changed": int(arch_ch.sum()),
           "both_changed": int((pos_ch & arch_ch).sum()), "overall_changed": int((od > 1e-9).sum()), "overall_mean_abs_delta": round(float(od.mean()), 4),
           "overall_max_abs_delta": round(float(od.max()), 3) if len(od) else None,
           "position_dist": {"live": _dist(m["POSITION"]), "fallback": _dist(m["POSITION_fb"])},
           "arch_dist": {"live": m["primary_arch"].fillna("").value_counts().to_dict(), "fallback": m["primary_arch_fb"].fillna("").value_counts().to_dict()},
           "top": rows,
           "no_history_rule": "geçen sezonlarda B-Ref pozisyonu olmayan oyuncu (çaylak/yeni) bugünkü nba_api çıkarımıyla kalır"}
    if real_bref is not None and len(real_bref):
        rb = m["PLAYER_ID"].astype(int).map(real_bref.to_dict())
        known = rb.notna()
        out["accuracy_vs_real_bref"] = {"compared": int(known.sum()), "live_equals_real": int((m.loc[known, "POSITION"] == rb[known]).sum()),
                                        "fallback_equals_real": int((m.loc[known, "POSITION_fb"] == rb[known]).sum()),
                                        "fallback_equals_real_among_with_history": int((m.loc[known & m["has_history"], "POSITION_fb"] == rb[known & m["has_history"]]).sum()),
                                        "with_history_compared": int((known & m["has_history"]).sum())}
    return out


def apply_previous(df: pd.DataFrame, season: str, dirs: list[Path]) -> tuple[pd.DataFrame, dict]:
    """B-Ref pozisyonu OLMAYAN oyuncuya geçen sezonlardan bilinen en son B-Ref pozisyonunu yazar (yalnız PLAYER_ID eşleşmesi).
    Ekler: bref_pos (yoksa oluşturur), bref_pos_source = "bref" | "previous_bref" | NaN, bref_pos_from = pozisyonun geldiği sezon.
    Gerçek B-Ref pozisyonu ASLA ezilmez. Döner (yeni df, {bref, previous_bref, no_position, from_seasons})."""
    d = df.copy()
    d["bref_pos"] = d["bref_pos"].astype(object) if "bref_pos" in d.columns else pd.Series([None] * len(d), index=d.index, dtype=object)   # tümü NaN float olmasın
    has = d["bref_pos"].notna()
    d["bref_pos_source"] = pd.Series(np.where(has, "bref", None), index=d.index, dtype=object)
    d["bref_pos_from"] = pd.Series(np.where(has, season, None), index=d.index, dtype=object)
    lk = last_known(dirs, season)
    mp = dict(zip(lk["PLAYER_ID"].astype(int), zip(lk["bref_pos"], lk["from_season"])))
    need = d["bref_pos"].isna() & d["PLAYER_ID"].astype(int).isin(mp)
    if need.any():
        got = d.loc[need, "PLAYER_ID"].astype(int).map(mp)
        d.loc[need, "bref_pos"] = [g[0] for g in got]
        d.loc[need, "bref_pos_source"] = "previous_bref"
        d.loc[need, "bref_pos_from"] = [g[1] for g in got]
    info = {"bref": int((d["bref_pos_source"] == "bref").sum()), "previous_bref": int(need.sum()),
            "no_position": int(d["bref_pos"].isna().sum()), "from_seasons": sorted({g[1] for g in map(mp.get, d.loc[need, "PLAYER_ID"].astype(int))}) if need.any() else []}
    return d, info


def changed_rows(rep: dict, limit: int = 40) -> list[dict]:
    """whatif raporunun ilk `limit` satırından YALNIZ pozisyonu ya da arketipi değişenler (sync-health için kısa)."""
    out = []
    for r in (rep.get("top") or [])[:limit]:
        if r.get("pos") != r.get("pos_fb") or r.get("arch") != r.get("arch_fb"):
            out.append({"name": r["name"], "pos": [r["pos"], r["pos_fb"]], "arch": [r["arch"], r["arch_fb"]], "overall": [r["overall"], r["overall_fb"]]})
    return out
