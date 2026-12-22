"""Geçmiş sezonların NBA.com GravityLeaders tablosunu tek tek çeker ve özetler (yalnız VERİ TOPLAMA).

Neden: canlı score_Gravity, oyuncu o sezon GravityLeaders listesine girmediyse (GP<~58) nötr 0.50
kullanıyor. "En yakın geçmiş sezon değeri" ile doldurmak ancak ölçülürse karar verilebilir: hangi
sezonlarda veri var, kaç oyuncu, en düşük GP kaç. stats.nba.com bulut geliştirme ortamından kapalı,
Railway'den açık → bu modül sunucuda api/gravity_history_sync.py tarafından çalıştırılır.

PUANLARA DOKUNMAZ: yalnız `{out}/gravity_history/{sezon}__gravity.parquet` + `_summary.json` yazar.
Sıfır satır (sezonda veri yok) ile hata (istek patladı) ayrı yazılır; yalnız hata olan sezon yeniden denenir.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

FIRST_SEASON = 2013                      # optik takip dönemi (2013-14)
SUMMARY = "_summary.json"


def seasons_before(current: str) -> list[str]:
    """2013-14 .. `current`'tan ÖNCEKİ sezon (güncel sezon zaten canlı yolda)."""
    end = int(current[:4])
    return [f"{y}-{str(y + 1)[-2:]}" for y in range(FIRST_SEASON, end)]


def _fetch_one(season: str):
    from nba_api.stats.endpoints import gravityleaders
    return gravityleaders.GravityLeaders(season=season, season_type_all_star="Regular Season", timeout=60).get_data_frames()[0]


def _load_summary(folder: Path) -> dict:
    p = folder / SUMMARY
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:                    # noqa: BLE001
        return {}


def _row_info(df) -> dict:
    cols = list(df.columns)
    gp = next((c for c in cols if c.upper() in ("GP", "G", "GAMES_PLAYED")), None)
    info = {"rows": int(len(df)), "columns": cols}
    if gp is not None and len(df):
        info["min_gp"] = int(df[gp].min())
    return info


def run(seasons: list[str], out: Path, fetch=None, sleep: float = 4.0, stop=None) -> dict:
    """Sezon başına TEK istek, düşük hız. Veri gelmiş (rows>0) ya da kesin boş (rows==0, hata yok) sezon
    tekrar çekilmez; hata olanlar bir sonraki turda yeniden denenir. Dönüş: sezon -> özet."""
    fetch = fetch or _fetch_one
    folder = Path(out) / "gravity_history"
    folder.mkdir(parents=True, exist_ok=True)
    summary = _load_summary(folder)
    for season in seasons:
        if stop is not None and stop():
            break
        prev = summary.get(season)
        if prev and not prev.get("error"):
            continue
        started = time.time()
        try:
            df = fetch(season)
            info = _row_info(df)
            if info["rows"]:
                tmp = folder / f"{season}__gravity.parquet.tmp"
                df.to_parquet(tmp)
                tmp.replace(folder / f"{season}__gravity.parquet")
            entry = {"season": season, **info, "error": None}
        except Exception as exc:         # noqa: BLE001
            entry = {"season": season, "rows": None, "error": f"{type(exc).__name__}: {exc}"[:300]}
        entry["fetched_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        entry["seconds"] = round(time.time() - started, 1)
        summary[season] = entry
        tmp = folder / (SUMMARY + ".tmp")
        tmp.write_text(json.dumps(summary, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
        tmp.replace(folder / SUMMARY)
        time.sleep(sleep)
    return summary


def digest(summary: dict) -> list[dict]:
    """sync-health için: sezon, satır, min GP, hata (sıfır satır ve hata ayrı)."""
    out = []
    for season in sorted(summary):
        e = summary[season]
        out.append({"season": season, "rows": e.get("rows"), "min_gp": e.get("min_gp"), "error": e.get("error"),
                    "status": "error" if e.get("error") else ("empty" if not e.get("rows") else "ok")})
    return out
