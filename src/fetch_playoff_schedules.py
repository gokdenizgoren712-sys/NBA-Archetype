"""
RankIt tarihsel playoff kataloğu — data/nba_hist_playoffs.parquet üretir.

stats.nba.com bulut IP'lerinden zaman aşımına uğruyor; bu betik LOKAL makinede
çalıştırılmak için. fetch_schedules.fetch_season_schedule'ı "Playoffs" ile
çağırır, sezon başına data/<sezon>__playoffs.parquet cache'ler (varsa atlar),
sonra ev sahibi satırlarını tek dosyada birleştirir. Şema
data/nba_hist_games.parquet ile aynı: GAME_ID (004...), GAME_DATE,
TEAM_ABBREVIATION (ev), OPP_ABBREVIATION, IS_HOME, WL, PTS, OPP_PTS, SEASON.
api/rankit_hist_import.py dosyayı görünce stage='Playoffs' ile içe aktarır.

Çalıştır:  python src/fetch_playoff_schedules.py          (1983-84 → 2024-25)
           python src/fetch_playoff_schedules.py 2004-05  (tek sezon)
"""
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import pandas as pd  # noqa: E402

from fetch_schedules import START_YEAR, END_YEAR, fetch_season_schedule, season_str  # noqa: E402

OUT = ROOT / "data" / "nba_hist_playoffs.parquet"


def fetch_all(seasons: list[str]) -> list[str]:
    failed = []
    for s in seasons:
        cache = ROOT / "data" / f"{s}__playoffs.parquet"
        if cache.exists():
            print(f"• {s}: cache var, atlandı")
            continue
        df = None
        for attempt in range(3):   # stats.nba.com arada bir zaman aşımı veriyor
            try:
                df = fetch_season_schedule(s, season_type="Playoffs")
                break
            except Exception as e:
                print(f"  {s}: deneme {attempt + 1} hata — {e}")
                time.sleep(5 * (attempt + 1))
        if df is None or df.empty:
            print(f"✗ {s}: veri yok")
            failed.append(s)
            continue
        df.to_parquet(cache, index=False)
        print(f"✓ {s}: {len(df) // 2} maç")
        time.sleep(1.0)   # rate-limit
    return failed


def combine(seasons: list[str]) -> pd.DataFrame:
    frames = []
    for s in seasons:
        cache = ROOT / "data" / f"{s}__playoffs.parquet"
        if cache.exists():
            frames.append(pd.read_parquet(cache).assign(SEASON=s))
    games = pd.concat(frames, ignore_index=True)
    games = games[games["IS_HOME"]].drop_duplicates("GAME_ID")
    bad = games[~games["GAME_ID"].astype(str).str.startswith("004")]
    if len(bad):
        raise SystemExit(f"Beklenmeyen GAME_ID (004 değil): {bad['GAME_ID'].head().tolist()}")
    games = games.sort_values(["GAME_DATE", "GAME_ID"]).reset_index(drop=True)
    games.to_parquet(OUT, index=False)
    return games


def main(args: list[str]) -> None:
    seasons = args or [season_str(y) for y in range(START_YEAR, END_YEAR + 1)]
    failed = fetch_all(seasons)
    games = combine(seasons)
    print(f"\n→ {OUT.relative_to(ROOT)}: {len(games)} maç, "
          f"{games['SEASON'].nunique()} sezon ({games['SEASON'].min()} → {games['SEASON'].max()})")
    if failed:
        print(f"Eksik sezonlar (tekrar çalıştır, cache'liler atlanır): {failed}")
        sys.exit(1)


if __name__ == "__main__":
    main(sys.argv[1:])
