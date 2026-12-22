"""Güncel NBA sezonunun oyuncu verisini baştan üretir: çek -> B-Ref -> skorla.

Sunucuda api/nba_season_sync.py bunu AYRI BİR SÜREÇ olarak çalıştırır (API'nin
belleğini/çökme riskini paylaşmasın, modül global'leri değişmesin). Elle de
çalışır:

    python src/build_season.py --season 2026-27 --work /tmp/w --out data

Adımlar (eskiden scripts/refresh.py'deydi ama sezonu iletmiyor, hep 2025-26
koşuyordu ve çıktıyı deploy'da silinen imaj klasörüne yazıyordu):
  1. fetch_data.fetch_full_season      -> {season}__merged.parquet      (stats.nba.com)
  2. fetch_bref_positions.merge_bref_positions -> __merged_bref.parquet (B-Ref pozisyon + gerçek BPM)
  3. score_compat.build_score_table    -> __player_scores.parquet
  4. versatility.compute_versatility   -> __versatility.parquet

Her tur --work altında TEMİZ başlar: fetch_data tabloları dosya varsa yeniden
çekmiyor, eski klasörde koşmak dünkü veriyi bugünkü gibi gösterirdi.
Çıktılar --out'a ancak tüm adımlar bitince ve oyuncu sayısı makulse yazılır
(yarım/boş bir tur sitenin gösterdiği sezonu bozmasın). Son satır JSON özettir.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUTPUT_KINDS = ("player_scores", "merged_bref", "versatility", "team_standings")
# Sezon başı (Ekim sonu) bile ~400+ oyuncu oynamış olur; bunun altı = eksik çekim.
MIN_PLAYERS = 300


def build(season: str, work: Path, out: Path) -> dict:
    work.mkdir(parents=True, exist_ok=True)
    os.environ["NBA_DATA_DIR"] = str(work)          # modüller import'ta okur
    sys.path.insert(0, str(ROOT / "src"))
    sys.path.insert(0, str(ROOT / "config"))
    import pandas as pd
    from fetch_data import fetch_full_season
    from fetch_bref_positions import merge_bref_positions
    from score_compat import build_score_table
    from versatility import compute_versatility

    started = time.time()
    merged = fetch_full_season(season, save=True)
    if len(merged) < MIN_PLAYERS:
        raise RuntimeError(f"stats.nba.com returned only {len(merged)} players for {season}")

    # Gravity: listede görülen oyuncunun SON değerini (tarih, GP, sezon) volume'da biriktir; puana bağlı değil, best-effort.
    gravity_seen = None
    try:
        from gravity_last_seen import accumulate
        gravity_seen = accumulate(merged, season, out)
    except Exception as exc:                       # noqa: BLE001
        gravity_seen = {"error": f"{type(exc).__name__}: {exc}"[:200]}

    # B-Ref yalnızca pozisyon + gerçek BPM'i düzeltir; çekilemezse (429, sayfa
    # değişikliği) sezon yine üretilir: build_score_table nba_api pozisyonuna ve
    # compute_bpm proxy'sine düşer. Not özet satırına yazılır.
    bref_error = None
    try:
        bref = merge_bref_positions(season)
    except Exception as exc:                       # noqa: BLE001
        bref_error = f"{type(exc).__name__}: {exc}"[:300]
        bref = merged
    scores = build_score_table(season)
    if len(scores) < MIN_PLAYERS:
        raise RuntimeError(f"score table has only {len(scores)} players for {season}")
    scores.to_parquet(work / f"{season}__player_scores.parquet")

    vers_in = scores
    if "PLAYER_ID" in bref.columns and "bref_pos_raw" in bref.columns:
        vers_in = scores.merge(bref[["PLAYER_ID", "bref_pos_raw"]], on="PLAYER_ID", how="left")
    compute_versatility(vers_in).to_parquet(work / f"{season}__versatility.parquet")

    # Takım rekorları (Predictions takım-galibiyet ağırlığı + konferans): best-effort; çekilemezse dosya yazılmaz, eski dosya
    # yerinde kalır, Predictions nötr ağırlık + mesaj gösterir (sezon üretimi bundan ASLA düşmez).
    standings_error = None
    try:
        from nba_api.stats.endpoints import leaguestandingsv3
        st = leaguestandingsv3.LeagueStandingsV3(season=season, season_type="Regular Season", timeout=30).get_data_frames()[0]
        if len(st) >= 20 and {"TeamSlug", "WINS", "LOSSES", "Conference"} <= set(st.columns):
            st.to_parquet(work / f"{season}__team_standings.parquet")
        else:
            standings_error = f"unexpected standings shape: {len(st)} rows"
    except Exception as exc:                       # noqa: BLE001
        standings_error = f"{type(exc).__name__}: {exc}"[:300]

    # Hepsi hazır: önce .tmp, sonra os.replace (okuyan API yarım dosya görmesin)
    out.mkdir(parents=True, exist_ok=True)
    for kind in OUTPUT_KINDS:
        name = f"{season}__{kind}.parquet"
        if kind in ("merged_bref", "team_standings") and not (work / name).exists():
            continue                               # B-Ref / standings düştüyse eski dosya yerinde kalır
        tmp = out / f".{name}.tmp"
        shutil.copyfile(work / name, tmp)
        os.replace(tmp, out / name)

    return {
        "season": season,
        "players": int(len(scores)),
        "ranked": int(scores["overall_score"].notna().sum()) if "overall_score" in scores.columns else None,
        "bref_matched": int(bref["bref_pos"].notna().sum()) if "bref_pos" in bref.columns else None,
        "bref_error": bref_error,
        "standings_error": standings_error,
        "gravity_seen": gravity_seen,
        "seconds": round(time.time() - started, 1),
        "out": str(out),
        "pandas": pd.__version__,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--season", required=True, help='örn. "2026-27"')
    ap.add_argument("--work", required=True, help="geçici çalışma klasörü (temizlenir)")
    ap.add_argument("--out", required=True, help="çıktı klasörü (sunucuda volume)")
    ap.add_argument("--keep-work", action="store_true")
    args = ap.parse_args()
    work = Path(args.work)
    if work.exists():
        shutil.rmtree(work)
    try:
        summary = build(args.season, work, Path(args.out))
    except Exception as exc:                       # noqa: BLE001 — özet satırı her durumda
        print(json.dumps({"ok": False, "season": args.season, "error": f"{type(exc).__name__}: {exc}"[:800]}))
        return 1
    finally:
        if not args.keep_work:
            shutil.rmtree(work, ignore_errors=True)
    print(json.dumps({"ok": True, **summary}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
