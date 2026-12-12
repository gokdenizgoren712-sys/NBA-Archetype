"""Güncel G-League sezonunun skor tablosunu baştan üretir: çek -> birleştir -> BPM proxy -> skorla.

Sunucuda api/gleague_season_sync.py bunu AYRI BİR SÜREÇ olarak çalıştırır
(src/build_season.py ile aynı gerekçe: API'nin belleğini paylaşmasın, modül
global'leri değişmesin). Elle de çalışır:

    python src/build_gleague.py --season 2026-27 --work /tmp/gl --out /data/season_data

Neden var: G-League verisi stats.nba.com'dan geliyor ve bulut geliştirme
ortamından zaman aşımı veriyor; Railway erişiyor. Eskiden yalnız src/fetch_gleague.py
elle koşuyordu ve sonucu repo data/'sına yazıyordu, yani yeni sezon hiç üretilemedi
(gleague__2026-27__player_scores.parquet, 2026-12).

Kurallar
--------
* Her tur --work altında TEMİZ başlar (fetch tabloları dosya varsa yeniden çekmez).
* Çıktı yalnızca `gleague__{sezon}__player_scores.parquet`, --out'a atomik yazılır
  (okuyan API yarım dosya görmesin). Tüm adımlar bitmeden yazılmaz.
* Sezon henüz başlamadıysa (Base tablosu BOŞ döndü) hata DEĞİL: {"ok": true,
  "players": 0, "skipped": "no games yet"}, dosya yazılmaz.
* Çekme hatası ise (Base/Advanced/Usage tablosu hiç gelmedi; fetch_gleague bunları
  yutup yazdırıyor) hata: yarım tablo sitenin gösterdiği sezonu bozmasın.
* Havuz küçülmesi koruması SEZON-GÖRELİ: aynı sezonun --out'taki mevcut dosyası N
  oyunculuysa yeni tur N/2'nin altına düşerse yazılmaz (kısmi çekim). Sabit bir
  oyuncu/maç eşiği YOK: sezon başında az maç = az oyuncu normaldir ve oyuncu sayısı
  sezon boyunca yalnız artar. Skorlama eşikleri (eff_games) zaten sezon-göreli.
Son satır JSON özettir.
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
REQUIRED_TABLES = ("Base", "Advanced", "Usage")      # Bio yoksa pozisyon tahminle dolar
SHRINK_RATIO = 0.5


def build(season: str, work: Path, out: Path) -> dict:
    work.mkdir(parents=True, exist_ok=True)
    os.environ["NBA_DATA_DIR"] = str(work)            # fetch_gleague + score_compat import'ta okur
    sys.path.insert(0, str(ROOT / "src"))
    sys.path.insert(0, str(ROOT / "config"))
    import pandas as pd
    import fetch_gleague
    from score_compat import build_score_table

    started = time.time()
    tables = fetch_gleague.fetch_gleague_stats(season)
    missing = [t for t in REQUIRED_TABLES if tables.get(t) is None]
    if missing:
        raise RuntimeError(f"stats.nba.com returned no {', '.join(missing)} table for G-League {season}")
    if tables["Base"].empty:                          # sezon henüz başlamadı: hata değil
        return {"season": season, "players": 0, "skipped": "no games yet",
                "seconds": round(time.time() - started, 1)}

    merged = fetch_gleague.merge_gleague(tables, season)
    try:
        from compute_bpm import compute_bpm
        merged = compute_bpm(merged)
    except Exception as exc:                          # noqa: BLE001 — build_score_table da proxy'ye düşer
        print(f"[uyarı] BPM proxy: {exc}", file=sys.stderr)
    merged.to_parquet(work / f"gleague__{season}__merged.parquet")

    scores = build_score_table(season, league="gleague")
    if scores.empty:
        raise RuntimeError(f"G-League {season}: score table is empty")

    name = f"gleague__{season}__player_scores.parquet"
    target = out / name
    if target.exists():
        try:
            previous = len(pd.read_parquet(target, columns=["PLAYER_ID"]))
        except Exception:                             # noqa: BLE001 — bozuk eski dosya engel değil
            previous = 0
        if previous and len(scores) < previous * SHRINK_RATIO:
            raise RuntimeError(f"G-League {season}: {len(scores)} players vs {previous} already published "
                               f"(under {int(SHRINK_RATIO * 100)}%), partial fetch? not replacing")

    scores.to_parquet(work / name)
    out.mkdir(parents=True, exist_ok=True)
    tmp = out / f".{name}.tmp"
    shutil.copyfile(work / name, tmp)
    os.replace(tmp, target)
    return {
        "season": season,
        "players": int(len(scores)),
        "ranked": int(scores["overall_score"].notna().sum()) if "overall_score" in scores.columns else None,
        "bio": tables.get("Bio") is not None,
        "seconds": round(time.time() - started, 1),
        "out": str(target),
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
    except Exception as exc:                          # noqa: BLE001 — özet satırı her durumda
        print(json.dumps({"ok": False, "season": args.season, "error": f"{type(exc).__name__}: {exc}"[:800]}))
        return 1
    finally:
        if not args.keep_work:
            shutil.rmtree(work, ignore_errors=True)
    print(json.dumps({"ok": True, **summary}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
