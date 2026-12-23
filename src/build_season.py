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
OUTPUT_KINDS = ("player_scores", "merged", "merged_bref", "versatility", "team_standings")      # merged: ham birleşik tablo B-Ref düşse bile volume'a yazılır
# Sezon başı (Ekim sonu) bile ~400+ oyuncu oynamış olur; bunun altı = eksik çekim.
MIN_PLAYERS = 300


def mask_text(text: str, limit: int = 260) -> str:
    """Sağlık çıktısı için: dosya yolu ve uzun anahtar benzeri dizgiler maskelenir, uzunluk sınırlanır."""
    import re
    msg = re.sub(r"(/[\w.\-@]+){2,}", "<yol>", str(text))
    msg = re.sub(r"[A-Za-z0-9_\-]{32,}", "<gizli>", msg)
    return msg[:limit]


def mask_error(exc: BaseException) -> str:
    """Kısa hata metni: tür + (varsa) HTTP durumu."""
    status = getattr(getattr(exc, "response", None), "status_code", None)
    return (f"[HTTP {status}] " if status else "") + mask_text(f"{type(exc).__name__}: {exc}")


def bref_stage_of(exc: BaseException) -> str:
    """B-Ref hatasının hangi aşamada olduğu (ek istek atmadan, traceback'ten): positions | advanced | merge."""
    import traceback
    names = [f.name for f in traceback.extract_tb(exc.__traceback__)]
    if "fetch_bref_positions" in names:
        return "positions"
    if "fetch_bref_advanced" in names:
        return "advanced"
    return "merge"


BREF_BLOCK_FILE = "bref_block.json"
BREF_BLOCK_DAYS = 7


def bref_block_read(out: Path, now: float | None = None) -> dict | None:
    """403 sonrası bekleme kaydı (volume): hâlâ geçerliyse {status, at, until} döner, süre dolmuşsa/yoksa None. Ek istek atmaz."""
    try:
        rec = json.loads((Path(out) / BREF_BLOCK_FILE).read_text(encoding="utf-8"))
        return rec if rec.get("until_ts", 0) > (now if now is not None else time.time()) else None
    except Exception:                              # noqa: BLE001
        return None


def bref_block_write(out: Path, status: int, days: float = BREF_BLOCK_DAYS, now: float | None = None) -> dict:
    t = now if now is not None else time.time()
    fmt = lambda x: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(x))
    rec = {"status": status, "at": fmt(t), "until": fmt(t + days * 86400), "until_ts": t + days * 86400, "days": days}
    try:
        Path(out).mkdir(parents=True, exist_ok=True)
        (Path(out) / BREF_BLOCK_FILE).write_text(json.dumps(rec), encoding="utf-8")
    except Exception:                              # noqa: BLE001
        pass
    return rec


def bref_block_clear(out: Path) -> None:
    try:
        (Path(out) / BREF_BLOCK_FILE).unlink()
    except OSError:
        pass


def bref_block_public(rec: dict | None) -> dict | None:
    return None if not rec else {k: rec[k] for k in ("status", "at", "until", "days") if k in rec}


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
    bref_error, bref_stage, bref_http = None, "ok", None
    block = bref_block_read(out)
    if block:                                      # daha önce 403 aldık: bekleme bitene kadar B-Ref'e HİÇ istek atma
        bref_error = f"B-Ref skipped: HTTP {block['status']} seen {block['at']}, next try not before {block['until']}"
        bref_stage, bref_http = "blocked_wait", block["status"]
        bref = merged
    else:
        try:
            bref = merge_bref_positions(season)
            bref_block_clear(out)
        except Exception as exc:                   # noqa: BLE001
            bref_error = mask_error(exc)
            bref_stage = bref_stage_of(exc)
            bref_http = getattr(getattr(exc, "response", None), "status_code", None)
            if bref_http == 403 or "403" in str(exc)[:200]:
                block = bref_block_write(out, 403)
            bref = merged
    # Yedek pozisyon kuralı (BAYRAK: POSITION_FALLBACK_ENABLED=1, varsayılan KAPALI): B-Ref pozisyonu olmayana geçen sezonun gerçek B-Ref pozisyonu.
    previous_info = None
    try:
        import position_fallback as _pf
        if _pf.enabled():
            bref, previous_info = _pf.apply_previous(bref, season, [out, ROOT / "data"])
            if previous_info["previous_bref"]:
                bref.to_parquet(work / f"{season}__merged_bref.parquet")      # build_score_table bref_pos'u buradan okur
    except Exception as exc:                       # noqa: BLE001
        previous_info = {"error": mask_error(exc)}
    scores = build_score_table(season)
    if len(scores) < MIN_PLAYERS:
        raise RuntimeError(f"score table has only {len(scores)} players for {season}")
    scores.to_parquet(work / f"{season}__player_scores.parquet")

    vers_in = scores
    if "PLAYER_ID" in bref.columns and "bref_pos_raw" in bref.columns:
        vers_in = scores.merge(bref[["PLAYER_ID", "bref_pos_raw"]], on="PLAYER_ID", how="left")
    compute_versatility(vers_in).to_parquet(work / f"{season}__versatility.parquet")

    # Pozisyon kaynağı: bu sezon B-Ref eşleşen kaç oyuncu, kalanı nba_api çıkarımı. Yalnız sayım; puana dokunmaz.
    n_total = int(len(scores))
    n_prev = int((bref["bref_pos_source"] == "previous_bref").sum()) if "bref_pos_source" in bref.columns else 0
    n_bref = (int((bref["bref_pos_source"] == "bref").sum()) if "bref_pos_source" in bref.columns
              else (int(bref["bref_pos"].notna().sum()) if "bref_pos" in bref.columns else 0))
    n_with = n_bref + n_prev
    position_source = {"bref": n_bref, "nba_api": max(n_total - n_with, 0), "label": "bref" if n_bref and n_bref >= 0.9 * n_total else ("mixed" if n_with else "nba_api")}
    if previous_info is not None:
        position_source["previous_bref"] = n_prev                 # geçen sezondan gelen gerçek B-Ref pozisyonu (bayrak AÇIKKEN)
        position_source["fallback_enabled"] = True
        if n_prev:
            position_source["previous_bref_from"] = previous_info.get("from_seasons")
    position_counts = scores["POSITION"].fillna("?").astype(str).value_counts().to_dict() if "POSITION" in scores.columns else None
    # Yedek pozisyon kuralının 'ya olsaydı' raporu (yalnız rapor; puan tablosu DEĞİŞMEZ): volume'a position_fallback/{sezon}.json
    fallback_report = None
    try:
        import position_fallback as pf
        _pf2 = pf
        real = None
        if "bref_pos" in bref.columns and "PLAYER_ID" in bref.columns:
            real = bref.dropna(subset=["bref_pos"]).set_index(bref.dropna(subset=["bref_pos"])["PLAYER_ID"].astype(int))["bref_pos"]
        rep = pf.whatif(season, work, scores, merged, [out, ROOT / "data"], real_bref=real)
        (out / "position_fallback").mkdir(parents=True, exist_ok=True)
        (out / "position_fallback" / f"{season}.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        fallback_report = {k: rep[k] for k in ("players", "with_history", "without_history", "position_changed", "arch_changed", "overall_changed",
                                               "overall_mean_abs_delta", "history_seasons") if k in rep}
        fallback_report["top_changed"] = _pf2.changed_rows(rep)          # ilk 40'tan yalnız pozisyonu/arketipi değişenler (kısa)
        fallback_report["applied"] = bool(previous_info is not None and previous_info.get("previous_bref"))
        if "accuracy_vs_real_bref" in rep:
            fallback_report["accuracy_vs_real_bref"] = rep["accuracy_vs_real_bref"]
    except Exception as exc:                       # noqa: BLE001
        fallback_report = {"error": mask_error(exc)}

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
        "bref_matched": n_bref if "bref_pos" in bref.columns else None,
        "bref_error": bref_error,
        "bref_stage": bref_stage,
        "bref_http_status": bref_http,
        "position_source": position_source,
        "bref_block": bref_block_public(block),
        "position_counts": position_counts,
        "position_fallback_report": fallback_report,
        "merged_written": bool((work / f"{season}__merged.parquet").exists()),
        "merged_columns": int(len(merged.columns)),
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
