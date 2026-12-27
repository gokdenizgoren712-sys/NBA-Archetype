# -*- coding: utf-8 -*-
"""Sıfatlı etiketlerin CANLI üretimi (Gökdeniz onayı 2026-12-27). Kural: docs/reports/sifatli-etiketler.md v2 + `plus` yasakları (Anchor×Playmaking dahil), Ecosystem A,
All-Around yok, Gravity aktifse birinci (tahminiyse ayrı bayrak), histerezis (c). primary_arch/skor/eşik/overall DEĞİŞMEZ: bu modül yalnız EK alan üretir.

Dönem özellik kümeleri KODDA SABİT (yeniden ölçüm canlıyı sessizce değiştirmesin; ölçüm raporu ayrıdır):
  2013-14+      : tam skor, tüm sıfatlar (All-Around hariç)
  1996-97…2012-13: Playmaking, Shotmaker, Three-Level, Scoring, Stretch  (gerçek NBA.com tabloları; sunucuda ayrı süreç)
  1983-84…1995-96: Scoring, Playmaking, Stretch  (tarihsel tablodan türetilen metrikler)
Çıktı (hepsi küçük parquet): data/trait_labels.parquet (1983-95 + 2013-14…2025-26, repoda), volume trait_labels/live_old.parquet (1996-2012), trait_labels/live_current.parquet (güncel sezon).
Satır: season, nm (normlanmış isim), team, pid, gp, arch (primary_arch; yalnız denetim için), adj, adj2, est. Yalnız havuzdaki (GP×MIN eşiği) sıfatı olan oyuncular yazılır.
CLI: python -m src.build_trait_labels --static | --old --out DIR | --current SEASON --out DIR
"""
from __future__ import annotations

import json
import os
import sys
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "config")]
from src import sifatli_etiket as se                                 # noqa: E402
from src import sifatli_etiket_v3 as v3                              # noqa: E402

VERSION = 1
STATIC = ROOT / "data" / "trait_labels.parquet"
META = ROOT / "data" / "trait_labels_meta.json"
FOLDER = "trait_labels"
ACCEPT_1983_95 = {"Scoring", "Playmaking", "Stretch"}
ACCEPT_1996_2012 = {"Playmaking", "Shotmaker", "Three-Level", "Scoring", "Stretch"}
FIRST_FULL = "2013-14"
COLS = ["season", "nm", "team", "pid", "gp", "arch", "adj", "adj2", "est"]


def norm(s) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", str(s)) if not unicodedata.combining(c)).lower().replace(".", "").replace("'", "").replace("-", " ").strip()


def rows_of(season: str, d: pd.DataFrame, t: pd.DataFrame) -> list[dict]:
    """Etiket tablosu (d ile aynı sıra) → satırlar; havuz dışı ve sıfatsız oyuncu yazılmaz."""
    d = d.reset_index(drop=True)
    pm = se.pool_mask(d)
    out = []
    for i in range(len(d)):
        if not pm[i] or not t.at[i, "adj"]:
            continue
        out.append({"season": season, "nm": norm(d.at[i, "PLAYER_NAME"]), "team": str(d.at[i, "TEAM_ABBREVIATION"]), "pid": int(d.at[i, "PLAYER_ID"]),
                    "gp": int(pd.to_numeric(d.at[i, "GP"], errors="coerce") or 0), "arch": str(t.at[i, "arch"]), "adj": t.at[i, "adj"][0], "adj2": t.at[i, "adj2"] or "", "est": bool(t.at[i, "est"])})
    return out


def chain(frames: dict[str, pd.DataFrame], red: set, prior: dict | None = None) -> tuple[list[dict], dict]:
    rows = []
    for s in sorted(frames):
        t = se.label_season_v2(frames[s], red, "A", "c", prior, plus=True)
        rows += rows_of(s, frames[s], t)
        prior = {int(p): set(a) for p, a in zip(t["PLAYER_ID"], t["adj"])}
    return rows, prior


def build_static() -> dict:
    """2013-14…2025-26 (tam skor, repo data/) + 1983-84…1995-96 (kısıtlı); data/trait_labels.parquet + meta."""
    local = {s: d for s, d in se.load_local().items() if s >= FIRST_FULL}
    red = se.redundancy(local)[0]
    rows, _ = chain(local, red)
    old = {s: d for s, d in v3.load_old().items() if s <= "1995-96"}
    fr = {s: v3.with_scores(d, v3.restricted_scores(d), ACCEPT_1983_95) for s, d in old.items()}
    r2, _ = chain(fr, red)
    df = pd.DataFrame(rows + r2, columns=COLS)
    df.to_parquet(STATIC, index=False)
    meta = {"version": VERSION, "red": sorted([list(x) for x in red]), "seasons": sorted(df["season"].unique()), "rows": int(len(df))}
    META.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    return meta


def _red() -> set:
    return {tuple(x) for x in json.loads(META.read_text(encoding="utf-8"))["red"]}


def _atomic(df: pd.DataFrame, p: Path) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    df.to_parquet(tmp, index=False)
    os.replace(tmp, p)


def _prior_from(df: pd.DataFrame, season: str, d: pd.DataFrame, by: str) -> dict:
    """Önceki etiketlerden histerezis girdisi: {PLAYER_ID: {sıfat}} (by='pid' NBA id | 'nm' isimle eşleme)."""
    p = df[df["season"] == season]
    if p.empty:
        return {}
    if by == "pid":
        m = {int(r.pid): {r.adj} | ({r.adj2} if r.adj2 else set()) for r in p.itertuples()}
        return {int(x): m[int(x)] for x in d["PLAYER_ID"] if int(x) in m}
    m = {}
    for r in p.itertuples():
        m.setdefault(r.nm, {r.adj} | ({r.adj2} if r.adj2 else set()))
    return {int(pid): m[norm(n)] for pid, n in zip(d["PLAYER_ID"], d["PLAYER_NAME"]) if norm(n) in m}


def build_old(out: Path) -> dict:
    """1996-97…2012-13: gerçek raw_history tabloları (sunucu). Havuz GP×MIN; eşleme isim+takım. volume/trait_labels/live_old.parquet (atomik)."""
    from src import raw_history as rh
    from src import trait_labels_validate as tlv
    out = Path(out)
    static = pd.read_parquet(STATIC)
    hist = pd.read_parquet(ROOT / "data" / "historical__labeled.parquet", columns=["SEASON", "PLAYER_NAME", "TEAM_ABBREVIATION", "POSITION", "primary_arch", "overall_score"])
    ss = sorted(rh.old_seasons())
    raw = {s: tlv.real_frame(s, out) for s in ss}
    missing = [s for s in ss if raw[s] is None]
    if missing:
        raise RuntimeError(f"eski sezon tabloları eksik: {missing[:3]}")
    metrics = tlv.metric_set(raw)
    frames, prior = {}, None
    red = _red()
    rows = []
    for s in ss:
        g = tlv.attach_labels(raw[s], s, hist)
        g = g[g["primary_arch"].notna()].reset_index(drop=True)
        g["PLAYER_ID"] = pd.to_numeric(g["PLAYER_ID"]).astype(int)
        f = v3.with_scores(g, v3.restricted_scores(g, metrics, False, True), ACCEPT_1996_2012)
        if prior is None:
            prior = _prior_from(static, "1995-96", f, "nm")                  # 1995-96 etiketinden (isimle) devam
        t = se.label_season_v2(f, red, "A", "c", prior, plus=True)
        rows += rows_of(s, f, t)
        prior = {int(p): set(a) for p, a in zip(t["PLAYER_ID"], t["adj"])}
    df = pd.DataFrame(rows, columns=COLS)
    _atomic(df, out / FOLDER / "live_old.parquet")
    return {"seasons": ss, "rows": int(len(df)), "metrics": metrics}


def build_current(out: Path, season: str, data_file: Path | None = None) -> dict:
    """Güncel sezon (static'te olmayan): player_scores'tan; histerezis girdisi = aynı sezonun ÖNCEKİ günkü etiketi (varsa), yoksa bir önceki sezonun etiketi.
    Aynı sezon için günlük yeniden hesap böylece sıfatı oynatmaz. volume/trait_labels/live_current.parquet (atomik)."""
    out = Path(out)
    from api import season_data as sd
    p = data_file or sd.season_file(season, "player_scores")
    d = pd.read_parquet(p).reset_index(drop=True)
    if "estimated_modifiers" in d.columns:                                  # parquet'ten numpy dizisi gelir; etiketleyici liste bekler
        d["estimated_modifiers"] = d["estimated_modifiers"].map(lambda x: [] if x is None or isinstance(x, float) else [str(v) for v in list(x)])
    cur_p = out / FOLDER / "live_current.parquet"
    prev_cur = pd.read_parquet(cur_p) if cur_p.exists() else pd.DataFrame(columns=COLS)
    if (prev_cur["season"] == season).any():
        prior = _prior_from(prev_cur, season, d, "pid")                      # dün/önceki çalıştırma
        source = "previous_run"
    else:
        y = int(season[:4]) - 1
        prev_season = f"{y}-{str(y + 1)[2:]}"
        st = pd.read_parquet(STATIC)
        allprev = pd.concat([st, prev_cur], ignore_index=True)
        prior = _prior_from(allprev, prev_season, d, "pid")
        source = f"season:{prev_season}"
    t = se.label_season_v2(d, _red(), "A", "c", prior, plus=True)
    df = pd.DataFrame(rows_of(season, d, t), columns=COLS)
    _atomic(df, cur_p)
    return {"season": season, "rows": int(len(df)), "prior_source": source, "prior_players": len(prior), "pool": int(se.pool_mask(d).sum())}


def main(argv=None) -> int:
    import argparse
    import resource
    import time
    ap = argparse.ArgumentParser()
    ap.add_argument("--static", action="store_true")
    ap.add_argument("--old", action="store_true")
    ap.add_argument("--current", default=None)
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)
    t0 = time.time()
    try:
        os.nice(10)
    except Exception:                                                        # noqa: BLE001
        pass
    try:
        if a.static:
            res = build_static()
        elif a.old:
            res = build_old(Path(a.out))
        else:
            res = build_current(Path(a.out), a.current)
        msg, code = {"ok": True, "summary": res}, 0
    except Exception as exc:                                                 # noqa: BLE001
        msg, code = {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:300]}, 1
    msg["seconds"] = round(time.time() - t0, 1)
    msg["peak_mb"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 0)
    print(json.dumps(msg, default=str), flush=True)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
