# -*- coding: utf-8 -*-
"""Sıfatlı etiket (trait) doğrulaması — GERÇEK NBA.com tablolarıyla (SUNUCUDA, ayrı süreçte; YALNIZ ölçüm, canlıya bağlı DEĞİL).

Girdi: raw_history/{sezon}/{Base,Advanced,Usage,Misc,Scoring}.parquet (1996-97…2012-13 + 2013-14…2024-25) + repo data/ (player_scores = tam skor, historical__labeled = bugünkü etiket).
Çıktı: trait_labels/_trait_labels.json (atomik). Adımlar: (1) gerçek-tablo metrik kümesiyle kısıtlı skor ↔ 2013-26 TAM skor kesinliği (kabul ≥ .80; en kötü sezon + <.70 sezonlar),
(2) 1996-97…2012-13 etiketleri (yalnız kabul edilen özelliklerle), (3) dikiş / sıfatsız oran / kararlılık, (4) ~60 tanınan oyuncu satırı.
Canlı formül/eşik/config DEĞİŞMEZ: eşikler config'ten OKUNUR (sifatli_etiket.THR), skor motoru kendi fonksiyonlarıyla çağrılır.
Çalıştırma: python -m src.trait_labels_validate --out DIR [--data-dir DIR]   (son stdout satırı JSON {ok, summary|error, seconds, peak_mb})
"""
from __future__ import annotations

import json
import os
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "config")]
from src import raw_history as rh                                    # noqa: E402
from src import sifatli_etiket as se                                 # noqa: E402
from src import sifatli_etiket_v3 as v3                              # noqa: E402

FOLDER = "trait_labels"
FILE = "_trait_labels.json"
VERSION = 1
TABLES = rh.OLD_TABLE_NAMES                                          # Base, Advanced, Usage, Misc, Scoring (eski+yeni sezonda AYNI küme → metrik kümesi aynı)
PRECISION_MIN = 0.80
WORST_FLAG = 0.70
COVER_MIN = 0.85
NEW_FIRST = "2013-14"


def norm(s) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", str(s)) if not unicodedata.combining(c)).lower().replace(".", "").replace("'", "").replace("-", " ").strip()


def add_zone_points(d: pd.DataFrame) -> pd.DataFrame:
    """Three-Level imzasının bölge puanları (score_compat ile AYNI türetme: PTS × pay); Scoring tablosu yeterli, ek istek gerekmez."""
    d = d.copy()
    for pct, out in (("PCT_PTS_PAINT", "PTS_ZONE_PAINT"), ("PCT_PTS_2PT_MR", "PTS_ZONE_MIDRANGE"), ("PCT_PTS_3PT", "PTS_ZONE_3PT")):
        if "PTS" in d.columns and pct in d.columns:
            d[out] = pd.to_numeric(d["PTS"], errors="coerce") * pd.to_numeric(d[pct], errors="coerce").fillna(0)
    return d


def real_frame(season: str, out: Path) -> pd.DataFrame | None:
    """raw_history'nin 5 gerçek tablosu, PLAYER_ID üzerinde tek satır/oyuncu (fetch_data.merge_player_tables ile aynı birleştirme). Base yoksa/boşsa None."""
    from fetch_data import merge_player_tables
    folder = Path(out) / rh.FOLDER / season
    tabs = {}
    for t in TABLES:
        p = folder / f"{t}.parquet"
        if p.exists():
            try:
                tabs[t] = pd.read_parquet(p)
            except Exception:                                        # noqa: BLE001
                pass
    base = tabs.get("Base")
    if base is None or len(base) == 0 or "PLAYER_ID" not in base.columns:
        return None
    rest = {k: v for k, v in tabs.items() if k != "Base" and len(v) and "PLAYER_ID" in v.columns}
    d = merge_player_tables({"Base": base, **rest}).drop_duplicates("PLAYER_ID").reset_index(drop=True)
    return add_zone_points(d)


def metric_set(frames: dict[str, pd.DataFrame]) -> list[str]:
    """Modifier imzalarının kullandığı metriklerden, gerçek tablolarda havuz satırlarının ≥ %85'inde dolu olanlar (FT_RATE türetilir)."""
    need = sorted({k for m in se.MODS for k in v3.CS[m]["metrics"]})
    allp = pd.concat([f for f in frames.values()], ignore_index=True)
    allp = allp.assign(FT_RATE=(pd.to_numeric(allp.get("FTA"), errors="coerce") / pd.to_numeric(allp.get("FGA"), errors="coerce").replace(0, np.nan)) if "FTA" in allp.columns else np.nan)
    return [c for c in need if c in allp.columns and pd.to_numeric(allp[c], errors="coerce").notna().mean() >= COVER_MIN]


def attach_labels(d: pd.DataFrame, season: str, hist: pd.DataFrame) -> pd.DataFrame:
    """Eski sezon: bugünkü etiket (primary_arch/POSITION/overall) historical__labeled'dan İSİM+TAKIM ile (PLAYER_ID md5(slug), NBA id DEĞİL); takım tutmazsa yalnız isim (tek satırsa)."""
    h = hist[hist["SEASON"] == season].copy()
    h["nm"] = h["PLAYER_NAME"].map(norm)
    cols = ["primary_arch", "POSITION", "overall_score"]
    d = d.copy()
    d["nm"] = d["PLAYER_NAME"].map(norm)
    byk = {(r.nm, str(r.TEAM_ABBREVIATION)): r for r in h.itertuples()}
    byn = {}
    for r in h.itertuples():
        byn.setdefault(r.nm, []).append(r)
    got, how = [], []
    for r in d.itertuples():
        hit = byk.get((r.nm, str(getattr(r, "TEAM_ABBREVIATION", ""))))
        k = "team"
        if hit is None and len(byn.get(r.nm, [])) == 1:                # takım değiştirenler (2TM/3TM) ya da kısaltma farkı
            hit, k = byn[r.nm][0], "name"
        got.append(None if hit is None else tuple(getattr(hit, c) for c in cols)); how.append(k if hit is not None else "none")
    for j, c in enumerate(cols):
        d[c] = [g[j] if g else None for g in got]
    d["_match"] = how
    return d.drop(columns=["nm"])


def validate_features(new: dict[str, pd.DataFrame], metrics: list[str]) -> pd.DataFrame:
    """2013-14…2025-26: kısıtlı (gerçek-tablo metrikleri + Stretch maskesi) ↔ tam skor; imza eşiği aynen. v3.validate'in türetme KAPALI sürümü."""
    t = v3.validate(new, metrics=metrics, derived=False, mask=True)
    t["precision_ok"] = t["precision"] >= PRECISION_MIN
    return t


def label_old(old: dict[str, pd.DataFrame], accepted: set, red: set) -> dict[str, pd.DataFrame]:
    fr = {s: v3.with_scores(d, v3.restricted_scores(d, METRICS_USED["m"], False, True), accepted) for s, d in old.items()}
    prior, per = None, {}
    for s in sorted(fr):
        t = se.label_season_v2(fr[s], red, "A", "c", prior, plus=True)
        per[s] = t
        prior = {int(p): set(a) for p, a in zip(t["PLAYER_ID"], t["adj"])}
    return per


METRICS_USED: dict = {"m": []}


def run(out: Path, data_dir: Path | None = None) -> dict:
    out = Path(out); data_dir = Path(data_dir or ROOT / "data")
    hist = pd.read_parquet(data_dir / "historical__labeled.parquet", columns=["SEASON", "PLAYER_NAME", "TEAM_ABBREVIATION", "POSITION", "primary_arch", "overall_score"])
    old_ss = [s for s in sorted(rh.old_seasons()) if all(rh.table_done(out, s, t) for t in TABLES)]
    new_ss = [s for s in sorted(rh.seasons()) if all(rh.table_done(out, s, t) for t in TABLES)]
    res = {"version": VERSION, "at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "old_seasons_complete": old_ss, "new_seasons_complete": new_ss,
           "criteria": {"precision_min": PRECISION_MIN, "worst_season_flag_below": WORST_FLAG}, "live_unchanged": True}
    if not old_ss:
        res["status"] = "no_old_tables"
        return res
    local = se.load_local()                                            # 2013-14…2025-26 tam skor + POSITION + primary_arch (repo data/)
    realn: dict[str, pd.DataFrame] = {}
    for s in new_ss:
        f = real_frame(s, out)
        if f is None:
            continue
        sc = local.get(s)
        if sc is None:
            continue
        cols = ["PLAYER_ID", "POSITION", "primary_arch", "overall_score", "estimated_modifiers"] + [f"score_{m}" for m in se.MODS]
        f = f.merge(sc[[c for c in cols if c in sc.columns]].drop_duplicates("PLAYER_ID"), on="PLAYER_ID", how="inner")
        realn[s] = f
    p25 = ROOT / "data" / "2025-26__merged_bref.parquet"                # 2025-26: yayımlanmış gerçek birleşik tablo (repo)
    if "2025-26" in local and (data_dir / "2025-26__merged_bref.parquet").exists():
        f = pd.read_parquet(data_dir / "2025-26__merged_bref.parquet").drop_duplicates("PLAYER_ID")
        sc = local["2025-26"]
        cols = ["PLAYER_ID", "POSITION", "primary_arch", "overall_score", "estimated_modifiers"] + [f"score_{m}" for m in se.MODS]
        f = f.drop(columns=[c for c in cols if c != "PLAYER_ID" and c in f.columns]).merge(sc[[c for c in cols if c in sc.columns]].drop_duplicates("PLAYER_ID"), on="PLAYER_ID", how="inner")
        realn["2025-26"] = add_zone_points(f)
    old_raw = {s: real_frame(s, out) for s in old_ss}
    old_raw = {s: f for s, f in old_raw.items() if f is not None}
    if not realn or not old_raw:
        res["status"] = "no_frames"
        return res
    metrics = metric_set({**old_raw, **{s: f for s, f in realn.items()}})
    METRICS_USED["m"] = metrics
    res["metrics_used"] = metrics
    res["weight_share"] = {m: round(v3.weight_share(m, metrics), 2) for m in se.MODS if m not in v3.EXCLUDED_ALWAYS}
    # (1) doğrulama
    val = validate_features(realn, metrics)
    accepted = set(val.loc[val["precision_ok"], "feature"])
    res["features"] = [{"feature": r.feature, "weight_share": r.weight_share_R, "precision": r.precision, "recall": r.recall, "worst_season": r.min_season_precision,
                        "seasons_below_070": list(r.seasons_below_070), "accepted": bool(r.precision_ok)} for r in val.itertuples()]
    res["accepted"] = sorted(accepted)
    res["validated_seasons"] = sorted(realn)
    # (2) eski sezon etiketleri
    old = {}
    for s, f in old_raw.items():
        g = attach_labels(f, s, hist)
        g = g[g["primary_arch"].notna()].reset_index(drop=True)
        g["PLAYER_ID"] = pd.to_numeric(g["PLAYER_ID"]).astype(int)
        old[s] = g
    res["name_match"] = {s: {"rows": int(len(f)), "matched_to_today_label": int(len(old[s])), "by": f.get("_match", pd.Series(dtype=str)).value_counts().to_dict() if "_match" in f else {}} for s, f in old_raw.items() if s in old}
    red = se.redundancy({s: d for s, d in local.items() if s >= NEW_FIRST})[0]
    per = label_old(old, accepted, red)
    # (3) ölçüler
    em, cons, same = {}, [], []
    for s in sorted(per):
        pm = se.pool_mask(old[s]); t = per[s]
        em[s] = round(float((t["adj"].map(len).to_numpy()[pm] == 0).mean()), 3)
    ss = sorted(per)
    for a, b in zip(ss, ss[1:]):
        ta, tb = per[a].set_index("PLAYER_ID"), per[b].set_index("PLAYER_ID")
        com = ta.index.intersection(tb.index)
        if len(com):
            fa = ta.loc[com, "adj"].map(lambda x: x[0] if x else ""); fb = tb.loc[com, "adj"].map(lambda x: x[0] if x else "")
            cons.append(float((fa != fb).mean()))
    seam = None
    if new_ss and "2012-13" in per:
        first = min(realn)
        nf = {first: v3.with_scores(realn[first], v3.restricted_scores(realn[first], metrics, False, True), accepted)}
        tn = se.label_season_v2(nf[first], red, "A", "c", {int(p): set(a) for p, a in zip(per["2012-13"]["PLAYER_ID"], per["2012-13"]["adj"])}, plus=True)
        ta, tb = per["2012-13"].set_index("PLAYER_ID"), tn.set_index("PLAYER_ID")
        com = ta.index.intersection(tb.index)
        if len(com):
            fa = ta.loc[com, "adj"].map(lambda x: x[0] if x else ""); fb = tb.loc[com, "adj"].map(lambda x: x[0] if x else "")
            seam = {"from": "2012-13", "to": first, "common_players": int(len(com)), "card_adjective_changed": round(float((fa != fb).mean()), 3), "neighbor_avg_old": round(float(np.mean(cons)), 3) if cons else None}
    res["measures"] = {"empty_share": em, "empty_share_mean": round(float(np.mean(list(em.values()))), 3), "adjective_change_between_seasons_mean": round(float(np.mean(cons)), 3) if cons else None, "seam": seam}
    # (4) tanınan oyuncular
    names = {norm(n): n for n in v3.RECOG_V3}
    rows = []
    for s in sorted(per, reverse=True):
        d, t = old[s], per[s].set_index("PLAYER_ID")
        for i in range(len(d)):
            n = norm(d.at[i, "PLAYER_NAME"])
            if n in names and se.pool_mask(d)[i]:
                r = t.loc[int(d.at[i, "PLAYER_ID"])]
                rows.append({"player": names[n], "season": s, "arch": r["arch"], "adjective": (r["adj"] or [""])[0], "adjective2": r["adj2"], "label": r["label"]})
    res["trait_labels"] = rows
    res["status"] = "ok"
    res["summary"] = {"accepted": res["accepted"], "precision": {r["feature"]: r["precision"] for r in res["features"]}, "worst_season": {r["feature"]: r["worst_season"] for r in res["features"]},
                      "empty_share_mean": res["measures"]["empty_share_mean"], "seam": seam, "old_seasons": len(per), "players_found": len({r["player"] for r in rows})}
    return res


def store(out: Path, res: dict) -> None:
    folder = Path(out) / FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    tmp = folder / (FILE + ".tmp")
    tmp.write_text(json.dumps(res, ensure_ascii=False, default=str), encoding="utf-8")
    os.replace(tmp, folder / FILE)


def read_stored(out: Path) -> dict | None:
    try:
        return json.loads((Path(out) / FOLDER / FILE).read_text(encoding="utf-8"))
    except Exception:                                                # noqa: BLE001
        return None


def main(argv=None) -> int:
    import argparse
    import resource
    import time
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--data-dir", default=None)
    a = ap.parse_args(argv)
    t = time.time()
    try:
        os.nice(10)
    except Exception:                                                # noqa: BLE001
        pass
    try:
        res = run(Path(a.out), Path(a.data_dir) if a.data_dir else None)
        store(Path(a.out), res)
        msg = {"ok": res.get("status") == "ok", "summary": res.get("summary") or {"status": res.get("status")}}
        code = 0
    except Exception as exc:                                         # noqa: BLE001
        msg, code = {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:300]}, 1
    msg["seconds"] = round(time.time() - t, 1)
    msg["peak_mb"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 0)
    print(json.dumps(msg, default=str), flush=True)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
