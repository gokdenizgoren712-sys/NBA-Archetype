"""Geçmiş sezon HAM tablolarını (2013-14…2024-25) SUNUCUDA toplayan iş (yalnız arketip v2 ölçümü için; puanlara/canlı sayfalara DOKUNMAZ).

Varsayılan AÇIK (Gökdeniz onayı 2026-12-23). RAW_HISTORY_BACKFILL=0 kapatır: işçi başlamaz, admin ucu çalışmaz, klasör oluşmaz.
Çekirdek: src/raw_history.py. Çıktı: season_data.SEASON_DIR/raw_history/{sezon}/{tablo}.parquet (+ _manifest.json, _state.json).
* nba_season_sync ile AYNI kilit; bekleyen pbp türetmesi varken öne geçmez.
* Tur başına en çok MAX_REQUESTS_PER_RUN istek (nazik hız), turlar arası RUN_GAP_MINUTES; ilk hatada tur durur ve hata türüne göre
  24-48 saat (429/403) ya da 6-12 saat bekler (WAIT_HOURS); force bile beklemeyi atlamaz.
* İlerleme /api/rankit/sync-health → "raw_history".
"""
from __future__ import annotations

import os
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from . import nba_season_sync, season_data
from .db import get_conn

JOB_NAME = "raw_history_build"
PROVIDER = "raw_history"
MAX_REQUESTS_PER_RUN = 40
RUN_GAP_MINUTES = 60
STARTUP_DELAY_SECONDS = 55 * 60
POLL_SECONDS = 30 * 60
FLAG = "RAW_HISTORY_BACKFILL"

_lock = nba_season_sync._lock


def enabled() -> bool:
    return os.environ.get(FLAG, "1").strip().lower() not in ("0", "false", "no", "off")


def claim(force: bool = False) -> bool:
    rule = ("last_attempt IS NULL OR last_attempt < datetime('now','-10 minutes')" if force
            else f"last_attempt IS NULL OR last_attempt < datetime('now','-{RUN_GAP_MINUTES} minutes')")
    with get_conn() as conn:
        cur = conn.execute(
            f"""INSERT INTO rankit_sync_state(job_name,last_attempt,last_error)
                VALUES(?,datetime('now'),'')
                ON CONFLICT(job_name) DO UPDATE SET last_attempt=datetime('now')
                WHERE {rule}""", (JOB_NAME,))
        return cur.rowcount > 0


def _mark(ok: bool, note: str) -> None:
    with get_conn() as conn:
        conn.execute("""UPDATE rankit_sync_state SET
                 last_success=CASE WHEN ? THEN datetime('now') ELSE last_success END,
                 last_error=? WHERE job_name=?""", (int(ok), note[:1000], JOB_NAME))


def refresh(force: bool = False, fetch=None, sleep: float = 1.5, max_requests: int = MAX_REQUESTS_PER_RUN) -> dict | None:
    """Bayrak kapalıysa HİÇBİR ŞEY yapmaz (klasör da oluşturmaz)."""
    from src import raw_history as rh
    from src.rankit_sync import _record_run
    if not enabled():
        return None
    out = Path(season_data.SEASON_DIR)
    if not rh.pending(out):
        return None
    if rh.waiting_until(out):                              # hata/ret sonrası uzun bekleme: force da atlayamaz
        return None
    try:
        from . import pbp_derive
        if not force and pbp_derive.pending():
            return None
    except Exception:                                      # noqa: BLE001
        pass
    if not nba_season_sync.take("raw_history"):
        return None
    try:
        if not claim(force=force):
            return None
        started = time.time()
        summary = rh.run(out, fetch=fetch, sleep=sleep, max_requests=max_requests)
        halted = summary.get("halted")
        note = f"{halted['season']} {halted['table']}: {halted['kind']} {halted['error']}"[:300] if halted else ""
        try:                                                   # tamamlanan sezon varsa arketip v2 eski sezon doğrulaması (yalnız rapor; sunucuda hesaplanır)
            from src import archetype_v2_validate as v2v
            done_ = [s_ for s_ in rh.seasons() if rh.season_complete(out, s_)]
            prev_ = v2v.read_stored(out)
            if done_ and sorted(done_) != sorted((prev_ or {}).get("seasons_complete") or []):   # yalnız tamamlanan sezon kümesi değişince (ağır hesap)
                v2v.run_and_store(out)
                _validation_status(out, True)
        except Exception as exc:                               # noqa: BLE001
            print(f"[raw-history] validation failed: {exc}", flush=True)
            _validation_status(out, False, rh.short_err(exc))
        _record_run(PROVIDER, "2013-14:2024-25", not halted, {"players": summary["requests"]}, note, int((time.time() - started) * 1000))
        _mark(not halted, note)
        print(f"[raw-history] {summary['requests']} istek, kalan {summary['remaining']}" + (f", DURDU: {note}" if halted else ""), flush=True)
        return summary
    finally:
        nba_season_sync.drop()


def _validation_status(out: Path, ok: bool, err: str | None = None) -> None:
    import json as _json
    try:
        folder = Path(out) / "archetype_v2"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "_era_validation_status.json").write_text(_json.dumps({"at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "ok": ok, "error": err}), encoding="utf-8")
    except Exception:                                          # noqa: BLE001
        pass


def _validation_health(out: Path) -> dict | None:
    import json as _json
    try:
        from src import archetype_v2_validate as v2v
        v = v2v.read_stored(out)
        st = None
        try:
            st = _json.loads((Path(out) / "archetype_v2" / "_era_validation_status.json").read_text(encoding="utf-8"))
        except Exception:                                      # noqa: BLE001
            pass
        if v is None:
            return {"status": st} if st else None
        return {"status": st, "summary": v.get("summary"), "criteria": v.get("criteria"), "seasons_complete": v.get("seasons_complete"), "not_measured": v.get("not_measured"),
                "seasons": v.get("seasons"), "consecutive": v.get("consecutive"), "players": v.get("players")}
    except Exception:                                          # noqa: BLE001
        return None


def health() -> dict:
    """sync-health için. Bayrak kapalıyken yalnız {enabled: False}; diskte klasör oluşturmaz, yoksa 'not_run'."""
    from src import raw_history as rh
    if not enabled():
        return {"enabled": False, "state": "off"}
    out = Path(season_data.SEASON_DIR)
    d = rh.digest(out)
    wait = rh.waiting_until(out)
    left = len(rh.pending(out))
    state = "done" if left == 0 else ("waiting" if wait else ("running" if _lock.locked() and nba_season_sync.lock_owner() == "raw_history" else "idle"))
    if not (out / rh.FOLDER).exists():
        state = "not_run"
    return {"enabled": True, "state": state, "waiting_until": wait, "requests_left": left, **d, "validation": _validation_health(out)}


def start_now() -> bool:
    if not enabled() or _lock.locked():
        return False
    threading.Thread(target=refresh, kwargs={"force": True}, name="raw-history-manual", daemon=True).start()
    return True


def _worker() -> None:
    time.sleep(STARTUP_DELAY_SECONDS)
    while True:
        try:
            refresh()
        except Exception as exc:                           # noqa: BLE001
            print(f"[raw-history] failed: {exc}", flush=True)
        time.sleep(POLL_SECONDS)


def start_raw_history_sync() -> None:
    from .rankit_live_sync import background_jobs_enabled
    if not background_jobs_enabled() or not enabled():
        return
    threading.Thread(target=_worker, name="raw-history-sync", daemon=True).start()
