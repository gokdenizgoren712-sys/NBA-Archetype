# -*- coding: utf-8 -*-
"""A2-2 — eşik değişiminin primary_arch'a etkisi (ESKİ vs YENİ learned_thresholds.json).

Kullanım:  python -m src.threshold_diff --old eski.json [--new config/learned_thresholds.json] [--season 2025-26] [--league nba] [--top 15] [--out docs/reports]
Aynı sezon girdisiyle build_score_table iki kez (eski/yeni eşik) çalışır; primary_arch değişen oyuncuları listeler.
Sezon girdisi (…__merged*.parquet) repoda yalnız NBA 2025-26 için var; 2026-27 ve diğer ligler Railway volume'unda —
orada `SEASON_INPUT_DIR` ortam/volume ile aynı komut koşulur."""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
for _p in (ROOT / "src", ROOT / "config"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))


def _table(sc, season: str, league: str, learned_path: Path) -> pd.DataFrame:
    """learned_thresholds.json'u geçici olarak değiştirip tabloyu üretir (dosya sonunda geri yüklenir)."""
    live = ROOT / "config" / "learned_thresholds.json"
    backup = live.read_text() if live.exists() else None
    try:
        shutil.copy(learned_path, live)
        return sc.build_score_table(season, league) if league != "nba" else sc.build_score_table(season)
    finally:
        if backup is None:
            live.unlink(missing_ok=True)
        else:
            live.write_text(backup)


def diff(season: str, league: str, old: Path, new: Path, top: int = 15) -> dict:
    import score_compat as sc
    data = Path(sc.SEASON_INPUT_DIR)
    pref = "" if league == "nba" else f"{league}__"
    if not (data / f"{pref}{season}__merged.parquet").exists() and (data / f"{pref}{season}__merged_bref.parquet").exists():
        tmp = Path(tempfile.mkdtemp(prefix="td_"))
        for n in ("merged", "merged_bref"):
            shutil.copy(data / f"{pref}{season}__merged_bref.parquet", tmp / f"{pref}{season}__{n}.parquet")
        sc.SEASON_INPUT_DIR = tmp
    a, b = _table(sc, season, league, old), _table(sc, season, league, new)
    m = a[["PLAYER_ID", "PLAYER_NAME", "primary_arch", "overall_score"]].merge(
        b[["PLAYER_ID", "primary_arch", "overall_score"]], on="PLAYER_ID", suffixes=("_old", "_new"))
    ch = m[m["primary_arch_old"].fillna("") != m["primary_arch_new"].fillna("")].copy()
    ch["ov"] = ch[["overall_score_old", "overall_score_new"]].max(axis=1)
    ch = ch.sort_values("ov", ascending=False)
    return {"season": season, "league": league, "players": int(len(m)), "changed": int(len(ch)),
            "changed_pct": round(100 * len(ch) / max(len(m), 1), 1),
            "arch_counts_old": a["primary_arch"].value_counts(dropna=False).to_dict(),
            "arch_counts_new": b["primary_arch"].value_counts(dropna=False).to_dict(),
            "top": [{"name": r.PLAYER_NAME, "old": r.primary_arch_old, "new": r.primary_arch_new,
                     "overall": None if pd.isna(r.ov) else round(float(r.ov), 1)} for r in ch.head(top).itertuples()]}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--old", required=True)
    ap.add_argument("--new", default=str(ROOT / "config" / "learned_thresholds.json"))
    ap.add_argument("--season", default="2025-26")
    ap.add_argument("--league", default="nba")
    ap.add_argument("--top", type=int, default=15)
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)
    new_copy = Path(tempfile.mkdtemp()) / "new.json"
    shutil.copy(a.new, new_copy)
    r = diff(a.season, a.league, Path(a.old), new_copy, a.top)
    print(json.dumps(r, ensure_ascii=False, indent=1))
    if a.out:
        out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
        (out / f"a2-2-primary-diff-{a.league}-{a.season}.json").write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()


CORE = ["Engine", "Ecosystem", "Hub", "Connector", "Creator", "Anchor", "Spacer", "Finisher", "Force", "Initiator", "Stopper", "Rim Runner"]


def label_match(season: str, old: Path, new: Path) -> dict:
    """A2-2 varyant ölçümü: etiketinde çekirdek noun olan oyuncularda `primary_arch ∈ etiketteki çekirdek nounlar` oranı.
    eski / yeni / varyant (primary eski eşiklerle, 'aktif mi' yeni eşiklerle → primary = eski tablonun primary'si).
    'Aktif mi' tarafı (F1/Jaccard) varyantta yeni eşiklerle aynıdır; farkı yalnız primary_arch yaratır."""
    import score_compat as sc
    import validation_report as vr
    gt = vr.load_ground_truth()
    new = Path(shutil.copy(new, Path(tempfile.mkdtemp()) / "new.json"))     # canlı dosyayla aynı yol olabilir
    a = _table(sc, season, "nba", old).set_index("PLAYER_NAME")
    b = _table(sc, season, "nba", new).set_index("PLAYER_NAME")
    rows = []
    for n, labs in gt.items():
        core = set(labs) & set(CORE)
        if core and n in a.index:
            pa, pb = a.loc[n, "primary_arch"], b.loc[n, "primary_arch"]
            rows.append({"player": n, "label_core": sorted(core), "old": pa, "new": pb, "old_ok": pa in core, "new_ok": pb in core})
    d = pd.DataFrame(rows)
    return {"n": int(len(d)), "old_match": int(d["old_ok"].sum()), "new_match": int(d["new_ok"].sum()),
            "variant_match": int(d["old_ok"].sum()),
            "lost": d[d["old_ok"] & ~d["new_ok"]][["player", "label_core", "old", "new"]].to_dict("records"),
            "gained": d[~d["old_ok"] & d["new_ok"]][["player", "label_core", "old", "new"]].to_dict("records")}
