"""Güncel NBA sezonunun oyuncu verisini SUNUCUDA, düzenli üretir.

Neden
-----
2025-26 verisi geliştiricinin bilgisayarında üretilip commit'lenmişti;
2026-27 için zincir hiç koşmadı ve site eski sezonda kaldı (2026-12). Railway
stats.nba.com'a erişebiliyor (RankIt NBA fikstür senkronu oradan çalışıyor),
geliştirme ortamı erişemiyor. Sahibin kararı (2026-12-02): üretim sunucuda,
otomatik.

Kurallar
--------
* Sezon: Ekim'den itibaren yeni sezon (2026-10 -> "2026-27"). Temmuz-Eylül
  sezon dışı: iş koşmaz (biten sezonu her gün yeniden çekmenin anlamı yok).
* Günde bir tur (REFRESH_HOURS); hata olursa RETRY_HOURS sonra yeniden.
  Deploy'da hemen KOŞMAZ — tur stats.nba.com'a onlarca istek atıyor; yalnızca
  son başarılı tur REFRESH_HOURS'tan eskiyse açılışta STARTUP_DELAY sonra.
* Üretim ayrı süreçte: src/build_season.py. Çıktı season_data.SEASON_DIR
  (Railway volume); site season_data üzerinden önce oradan okur, yeni sezonun
  dosyası gelince kendiliğinden ona geçer.
* Her tur rankit_sync_runs'a provider='nba_season' olarak yazılır ->
  /api/rankit/sync-health'te görünür.
* Birden fazla process: claim rankit_sync_state üzerinden (katalog işiyle aynı).
"""
from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from . import season_data
from .db import get_conn

ROOT = Path(__file__).resolve().parent.parent
JOB_NAME = "nba_season_build"
PROVIDER = "nba_season"
REFRESH_HOURS = 24
RETRY_HOURS = 6
STARTUP_DELAY_SECONDS = 5 * 60
POLL_SECONDS = 15 * 60
TIMEOUT_SECONDS = 45 * 60

_lock = threading.Lock()
LOCK_OWNER: str | None = None               # kilidi hangi işin tuttuğu (sync-health: "running" yerine kimin çalıştığı)


def take(name: str) -> bool:
    """Ortak kilidi (nba_season/gleague/content/pbp_derive/gravity_history) beklemeden al; sahibini yaz."""
    global LOCK_OWNER
    ok = _lock.acquire(blocking=False)
    if ok:
        LOCK_OWNER = name
    return ok


def drop() -> None:
    global LOCK_OWNER
    LOCK_OWNER = None
    _lock.release()


def lock_owner() -> str | None:
    return LOCK_OWNER if _lock.locked() else None


def season_for(moment: datetime) -> str | None:
    """NBA sezonu: Ekim'de başlar. Temmuz-Eylül sezon dışı -> None."""
    if moment.month in (7, 8, 9):
        return None
    start = moment.year if moment.month >= 10 else moment.year - 1
    return f"{start}-{str(start + 1)[-2:]}"


def claim(force: bool = False) -> bool:
    """Bu process turu alabilir mi? Başarı REFRESH_HOURS'ta, hata tekrarı
    RETRY_HOURS'ta bir. force (yönetici): yalnızca 10 dk'lık çift-tetik koruması."""
    if force:
        rule = "last_attempt IS NULL OR last_attempt < datetime('now','-10 minutes')"
    else:
        rule = f"""(last_success IS NULL OR last_success < datetime('now','-{REFRESH_HOURS} hours'))
                   AND (last_attempt IS NULL OR last_attempt < datetime('now','-{RETRY_HOURS} hours'))"""
    with get_conn() as conn:
        cur = conn.execute(
            f"""INSERT INTO rankit_sync_state(job_name,last_attempt,last_error)
                VALUES(?,datetime('now'),'')
                ON CONFLICT(job_name) DO UPDATE SET last_attempt=datetime('now')
                WHERE {rule}""",
            (JOB_NAME,))
        return cur.rowcount > 0


def _mark(ok: bool, note: str) -> None:
    with get_conn() as conn:
        conn.execute(
            """UPDATE rankit_sync_state SET
                 last_success=CASE WHEN ? THEN datetime('now') ELSE last_success END,
                 last_error=? WHERE job_name=?""",
            (int(ok), note[:1000], JOB_NAME))


def _record(season: str, ok: bool, summary: dict, error: str, ms: int) -> None:
    from src.rankit_sync import _record_run
    _record_run(PROVIDER, season, ok, {"players": summary.get("players") or 0}, error, ms)


LAST_FILE = "_nba_season_last.json"
_HEALTH_KEYS = ("season", "ok", "players", "ranked", "seconds", "bref_error", "bref_stage", "bref_http_status", "bref_matched", "standings_error",
                "position_source", "position_counts", "position_fallback_report", "bref_block", "merged_written", "merged_columns")


def _save_last(season: str, ok: bool, summary: dict) -> None:
    """Son turun özeti volume'a (sağlık için): hata metni maskeli, yol/anahtar yok. Yazılamazsa sessizce geçer."""
    try:
        from src.build_season import mask_text
        rec = {k: summary.get(k) for k in _HEALTH_KEYS if k in summary}
        rec.update({"season": season, "ok": ok, "finished_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")})
        for k in ("bref_error", "standings_error"):
            if rec.get(k):
                rec[k] = mask_text(rec[k])
        if not ok:
            rec["error"] = mask_text(summary.get("error") or "")
        out = season_data.SEASON_DIR
        out.mkdir(parents=True, exist_ok=True)
        tmp = out / (LAST_FILE + ".tmp")
        tmp.write_text(json.dumps(rec, ensure_ascii=False, default=str), encoding="utf-8")
        tmp.replace(out / LAST_FILE)
    except Exception:                                  # noqa: BLE001
        pass


def health() -> dict | None:
    """sync-health: nba_season turunun son özeti (B-Ref hatası/aşaması, eşleşen sayısı, pozisyon kaynağı, standings, yedek kural raporu)."""
    try:
        p = season_data.SEASON_DIR / LAST_FILE
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
    except Exception:                                  # noqa: BLE001
        return None


def run_build(season: str, runner=None) -> dict:
    """Sezonu üret. runner: testlerde subprocess.run yerine geçer."""
    runner = runner or subprocess.run
    out = season_data.SEASON_DIR
    work = out / "_work" / season
    started = time.time()
    try:
        proc = runner(
            [sys.executable, str(ROOT / "src" / "build_season.py"),
             "--season", season, "--work", str(work), "--out", str(out)],
            capture_output=True, text=True, timeout=TIMEOUT_SECONDS, cwd=str(ROOT))
        lines = [ln for ln in (proc.stdout or "").splitlines() if ln.strip().startswith("{")]
        summary = json.loads(lines[-1]) if lines else {
            "ok": False, "error": f"no summary (exit {proc.returncode}): {(proc.stderr or '')[-400:]}"}
    except subprocess.TimeoutExpired:
        summary = {"ok": False, "error": f"timed out after {TIMEOUT_SECONDS // 60} min"}
    except Exception as exc:                      # noqa: BLE001
        summary = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    ok = bool(summary.get("ok"))
    ms = int((time.time() - started) * 1000)
    _record(season, ok, summary, "" if ok else str(summary.get("error") or ""), ms)
    _mark(ok, "" if ok else str(summary.get("error") or ""))
    _save_last(season, ok, summary)
    if ok:
        season_data.invalidate()
        try:                                                  # sıfatlı etiketler: güncel sezon (static'te yoksa) ayrı süreçte; hata etiketi bozmaz, sağlıkta görünür
            from . import trait_labels_live
            trait_labels_live.refresh_current()
        except Exception as exc:                              # noqa: BLE001
            print(f"[nba-season] trait labels failed: {exc}", flush=True)
    print(f"[nba-season] {season}: {summary}", flush=True)
    return summary


def refresh(force: bool = False, now: datetime | None = None, runner=None) -> dict | None:
    """Sezon içindeyse ve sıra bu process'teyse turu yap. Aynı process'te
    eşzamanlı iki tur olmaz (_lock)."""
    season = season_for(now or datetime.now(timezone.utc))
    if season is None:
        return None
    if not take("nba_season"):
        return None
    try:
        if not claim(force=force):
            return None
        return run_build(season, runner=runner)
    finally:
        drop()


def start_now() -> bool:
    """Yönetici tetiği: arka planda hemen bir tur. Zaten koşuyorsa False."""
    if _lock.locked():
        return False
    threading.Thread(target=refresh, kwargs={"force": True}, name="nba-season-manual", daemon=True).start()
    return True


def is_running() -> bool:
    return _lock.locked()


def fallback_not_applied() -> bool:
    """Yedek pozisyon kuralı açık ama son başarılı tur onsuz mu üretildi (yeni sürümün ilk açılışı)? Öyleyse günlük tur beklenmez."""
    try:
        from src.position_fallback import enabled
        last = health()
        return bool(enabled() and last and last.get("ok") and not (last.get("position_source") or {}).get("fallback_enabled"))
    except Exception:                          # noqa: BLE001
        return False


def _worker() -> None:
    time.sleep(STARTUP_DELAY_SECONDS)
    first = True
    while True:
        try:
            force, first = first and fallback_not_applied(), False      # süreç başına en çok bir kez zorlanır
            refresh(force=force)
        except Exception as exc:                  # noqa: BLE001
            print(f"[nba-season] failed: {exc}", flush=True)
        time.sleep(POLL_SECONDS)


def start_nba_season_sync() -> None:
    from .rankit_live_sync import background_jobs_enabled
    if not background_jobs_enabled():
        return
    threading.Thread(target=_worker, name="nba-season-sync", daemon=True).start()
