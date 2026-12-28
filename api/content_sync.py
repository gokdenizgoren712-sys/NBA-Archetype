"""Content Studio için güncel NBA sezonunun oyuncu + takım maç kaydını SUNUCUDA günde bir çeker.

Neden ayrı: stats.nba.com bulut geliştirme ortamından erişilemiyor, Railway erişiyor. PBP işçisi
(api/pbp_sync.py) bayrakla kapalı ve çok daha geniş; Content Studio'nun ihtiyacı küçük (güncel sezon, 4 istek:
oyuncu + takım × normal sezon + playoff). Ham tablo, PBP'nin A/B tablolarıyla AYNI uç ve doğrulama
(src/pbp/fetch.fetch_gamelog) — yalnız dosya yeri farklı: season_data.SEASON_DIR/content/.

Kurallar
--------
* Sezon: nba_season_sync.season_for (Temmuz-Eylül iş koşmaz).
* Zamanlama: oyun günü ET gece yarısını geçer; tur UTC 09:00'dan SONRA günde bir (ET sabah 04-05, son maç bitmiştir).
  Dosya hiç yoksa hemen. Hata olursa RETRY_HOURS sonra. Yönetici: POST /api/admin/content/refresh.
* nba_season_sync ile AYNI kilit (_lock paylaşılır): bu process'te iki stats.nba.com turu birlikte koşmaz.
  Başka process için ayrı iş adı (rankit_sync_state) + claim.
* Başarılı turdan sonra, son TAMAMLANMIŞ haftanın anlık görüntüsü yoksa üretilir (Pazar sabahı ilk tur).
* Her tur rankit_sync_runs'a provider='content_gamelog' → /api/rankit/sync-health.
"""
from __future__ import annotations

import os
import threading
import time
from datetime import datetime, timedelta, timezone

import pandas as pd

from . import content_studio, nba_season_sync
from .db import get_conn

JOB_NAME = "content_gamelog"
PROVIDER = "content_gamelog"
DAILY_AFTER_UTC_HOUR = 9
RETRY_HOURS = 1
STARTUP_DELAY_SECONDS = 12 * 60          # nba_season (5 dk) ve G-League (10 dk) önce gelsin
POLL_SECONDS = 15 * 60
PACE_SECONDS = 1.0                       # istekler arası

_lock = nba_season_sync._lock            # PAYLAŞILAN kilit
_last: dict | None = None                # son turun özeti (status ucu)


def _threshold(now: datetime) -> str:
    """Bugünün (UTC) 09:00'ı; henüz gelmediyse dünün 09:00'ı. last_success bundan eskiyse tur gerekir."""
    t = now.astimezone(timezone.utc).replace(hour=DAILY_AFTER_UTC_HOUR, minute=0, second=0, microsecond=0)
    if now.astimezone(timezone.utc) < t:
        t -= timedelta(days=1)
    return t.strftime("%Y-%m-%d %H:%M:%S")


def claim(force: bool = False, now: datetime | None = None, missing: bool = False) -> bool:
    """Sıra bu process'te mi? Günlük kural (eşik) — dosya hiç yoksa (missing) yalnız RETRY_HOURS koruması."""
    now = now or datetime.now(timezone.utc)
    if force:
        rule, args = "last_attempt IS NULL OR last_attempt < datetime('now','-10 minutes')", ()
    elif missing:
        rule, args = f"last_attempt IS NULL OR last_attempt < datetime('now','-{RETRY_HOURS} hours')", ()
    else:
        rule = f"""(last_success IS NULL OR last_success < ?)
                   AND (last_attempt IS NULL OR last_attempt < datetime('now','-{RETRY_HOURS} hours'))"""
        args = (_threshold(now),)
    with get_conn() as conn:
        cur = conn.execute(
            f"""INSERT INTO rankit_sync_state(job_name,last_attempt,last_error)
                VALUES(?,datetime('now'),'')
                ON CONFLICT(job_name) DO UPDATE SET last_attempt=datetime('now') WHERE {rule}""",
            (JOB_NAME, *args))
        return cur.rowcount > 0


def _mark(ok: bool, note: str) -> None:
    with get_conn() as conn:
        conn.execute(
            """UPDATE rankit_sync_state SET
                 last_success=CASE WHEN ? THEN datetime('now') ELSE last_success END,
                 last_error=? WHERE job_name=?""", (int(ok), note[:1000], JOB_NAME))


def _record(season: str, ok: bool, rows: int, error: str, ms: int) -> None:
    from src.rankit_sync import _record_run
    _record_run(PROVIDER, season, ok, {"players": rows}, error, ms)


def _write(df: pd.DataFrame, path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    df.to_parquet(tmp, index=False, compression="zstd")
    os.replace(tmp, path)


def fetch_and_store(season: str, client=None, sleep=time.sleep) -> dict:
    """4 istek (oyuncu/takım × normal sezon/playoff) → doğrula → volume'a atomik yaz.
    Gerekli sütun eksikse ya da hiç maç yoksa HİÇBİR dosyaya dokunmaz."""
    from src.content.tables import REQUIRED_PLAYER, REQUIRED_TEAM
    from src.pbp import fetch

    client = client or fetch.NbaClient()
    frames: dict[str, list] = {"player": [], "team": []}
    for kind in ("player", "team"):
        for stype in fetch.SEASON_TYPES:
            df = fetch.fetch_gamelog(client, season, stype, kind)
            if not df.empty:
                frames[kind].append(df)
            sleep(PACE_SECONDS)
    if not frames["player"] or not frames["team"]:
        return {"ok": True, "skipped": "no games yet", "players": 0}
    player, team = pd.concat(frames["player"], ignore_index=True), pd.concat(frames["team"], ignore_index=True)
    for df, need, what in ((player, REQUIRED_PLAYER, "player"), (team, REQUIRED_TEAM, "team")):
        missing = [c for c in need if c not in df.columns]
        if missing:
            raise fetch.SchemaError(f"content gamelog[{what}] {season}: endpoint dropped columns {missing}")
    pp, tp = content_studio._paths(season)
    _write(player, pp)
    _write(team, tp)
    return {"ok": True, "players": int(len(player)), "team_rows": int(len(team)),
            "last_date": str(player["GAME_DATE"].astype(str).str[:10].max())}


def run_once(season: str, client=None, now: datetime | None = None, sleep=time.sleep) -> dict:
    global _last
    started = time.time()
    try:
        summary = fetch_and_store(season, client=client, sleep=sleep)
        content_studio.invalidate()
        if not summary.get("skipped"):
            try:
                snap = content_studio.ensure_last_week_snapshot(now)
                if snap:
                    summary["snapshot"] = snap
            except Exception as exc:                  # noqa: BLE001  (anlık görüntü hatası veri turunu bozmasın)
                summary["snapshot_error"] = f"{type(exc).__name__}: {exc}"
    except Exception as exc:                          # noqa: BLE001
        summary = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    ok = bool(summary.get("ok"))
    note = "" if ok and not summary.get("skipped") else str(summary.get("skipped") or summary.get("error") or "")
    _record(season, ok, summary.get("players") or 0, note, int((time.time() - started) * 1000))
    _mark(ok, "" if ok else note)
    _last = {**summary, "season": season, "at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    print(f"[content-sync] {season}: {summary}", flush=True)
    return summary


def refresh(force: bool = False, now: datetime | None = None, client=None, sleep=time.sleep) -> dict | None:
    now = now or datetime.now(timezone.utc)
    season = nba_season_sync.season_for(now)
    if season is None:
        return None
    if not nba_season_sync.take("content_sync"):
        return None
    try:
        missing = content_studio.latest_season() != season
        if not claim(force=force, now=now, missing=missing):
            return None
        return run_once(season, client=client, now=now, sleep=sleep)
    finally:
        nba_season_sync.drop()


def start_now() -> bool:
    if _lock.locked():
        return False
    threading.Thread(target=refresh, kwargs={"force": True}, name="content-sync-manual", daemon=True).start()
    return True


def job_state() -> dict:
    with get_conn() as conn:
        row = conn.execute("SELECT last_attempt,last_success,last_error FROM rankit_sync_state WHERE job_name=?",
                           (JOB_NAME,)).fetchone()
    base = {"running": nba_season_sync.lock_owner() == "content_sync", "lock_owner": nba_season_sync.lock_owner(), "last_run": _last}
    if row:
        base.update({"last_attempt": row[0], "last_success": row[1], "last_error": row[2]})
    return base


def _worker() -> None:
    time.sleep(STARTUP_DELAY_SECONDS)
    while True:
        try:
            refresh()
        except Exception as exc:                      # noqa: BLE001
            print(f"[content-sync] failed: {exc}", flush=True)
        time.sleep(POLL_SECONDS)


def start_content_sync() -> None:
    from .rankit_live_sync import background_jobs_enabled
    if not background_jobs_enabled():
        return
    threading.Thread(target=_worker, name="content-sync", daemon=True).start()
