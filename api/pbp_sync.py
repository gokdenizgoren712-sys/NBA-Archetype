"""PBP / maç kaydı geri doldurmasını SUNUCUDA (Railway) arka planda yürüten işçi.

Neden burada: stats.nba.com bulut geliştirme ortamından zaman aşımı veriyor (2026-12-11
ölçüldü); Railway erişiyor (nba_season senkronu her gün başarılı). Plan:
docs/plans/pbp-veri-katmani.md. Kalıp: api/nba_season_sync.py.

Kurallar
--------
* KAPALI başlar: yalnızca PBP_BACKFILL=1 ortam değişkeni varsa çalışır (istemeden
  başlamasın). PBP_BACKFILL_LIMIT=N → toplam N maç çekip durur (sync-health'te
  "limit_reached"); boş/yoksa sınırsız. Sayım ilerleme tablosundan gelir, yani
  yeniden başlatma limiti sıfırlamaz; limiti silince kaldığı yerden devam eder.
* Çıktı volume'a: season_data.SEASON_DIR/"pbp"/ ({sezon}__pbp.parquet, __rotation.parquet,
  gamelog'lar). Ham veri repoya girmez.
* nba_season senkronuyla AYNI ANDA koşmaz: o tur çalışırken geri doldurma maçlar arasında
  bekler (aynı process'te is_running(), başka process'te rankit_sync_state kaydı).
* Birden çok process: rankit_sync_state'te 'pbp_backfill' kira (lease) kaydı; her maçta
  yenilenir, 10 dk yenilenmezse başkası alabilir.
* Geri doldurma bitince de çalışmaya devam eder: her saat yoklar, güncel sezon gamelog'u
  12 saatten eskiyse yeniler ve o günün yeni maçlarını ekler (gece modu).
* Elle: POST /api/admin/pbp/start | /pause. Durum: /api/rankit/sync-health → "pbp".
"""
from __future__ import annotations

import os
import shutil
import threading
import time
from pathlib import Path

from fastapi import APIRouter, Depends

from . import season_data
from .auth import require_admin
from .db import get_conn

ENV_FLAG = "PBP_BACKFILL"
ENV_LIMIT = "PBP_BACKFILL_LIMIT"
JOB_NAME = "pbp_backfill"
LEASE_MINUTES = 10
STARTUP_DELAY_SECONDS = 5 * 60
POLL_SECONDS = 60 * 60
NBA_SEASON_JOB = "nba_season_build"
GLEAGUE_SEASON_JOB = "gleague_season_build"      # api/gleague_season_sync.py: aynı kilit, aynı yol verme
NBA_SEASON_TIMEOUT_MINUTES = 45

_lock = threading.Lock()
router = APIRouter(prefix="/api/admin/pbp", tags=["admin"])


# ── Ayarlar ─────────────────────────────────────────────────────────────────

def enabled() -> bool:
    return os.environ.get(ENV_FLAG, "") == "1"


def limit() -> int | None:
    raw = os.environ.get(ENV_LIMIT, "").strip()
    try:
        n = int(raw)
    except ValueError:
        return None
    return n if n > 0 else None


def pbp_dir() -> Path:
    return season_data.SEASON_DIR / "pbp"


def _store():
    from src.pbp.store import Store
    return Store(pbp_dir())


# ── Kira (çoklu process) + nba_season'a yol verme ───────────────────────────

def claim_lease() -> bool:
    with get_conn() as conn:
        cur = conn.execute(
            f"""INSERT INTO rankit_sync_state(job_name,last_attempt,last_error)
                VALUES(?,datetime('now'),'')
                ON CONFLICT(job_name) DO UPDATE SET last_attempt=datetime('now')
                WHERE last_attempt IS NULL OR last_attempt < datetime('now','-{LEASE_MINUTES} minutes')""",
            (JOB_NAME,))
        return cur.rowcount > 0


def heartbeat() -> None:
    with get_conn() as conn:
        conn.execute("UPDATE rankit_sync_state SET last_attempt=datetime('now') WHERE job_name=?", (JOB_NAME,))


def release_lease(note: str = "") -> None:
    with get_conn() as conn:
        conn.execute("UPDATE rankit_sync_state SET last_attempt=NULL, last_error=? WHERE job_name=?",
                     (note[:500], JOB_NAME))


def nba_season_busy() -> bool:
    """Günlük NBA / G-League sezon üretimi koşuyor mu? (Geri doldurma o sürede maçlar arasında bekler.)"""
    try:
        from . import nba_season_sync
        if nba_season_sync.is_running():
            return True
    except Exception:                                  # noqa: BLE001
        pass
    with get_conn() as conn:
        row = conn.execute(
            f"""SELECT 1 FROM rankit_sync_state WHERE job_name IN (?,?)
                AND last_attempt IS NOT NULL
                AND last_attempt > datetime('now','-{NBA_SEASON_TIMEOUT_MINUTES} minutes')
                AND (last_success IS NULL OR last_success < last_attempt)""",
            (NBA_SEASON_JOB, GLEAGUE_SEASON_JOB)).fetchone()
    return row is not None


# ── Tur ─────────────────────────────────────────────────────────────────────

def limit_remaining(store) -> int | None:
    cap = limit()
    if cap is None:
        return None
    return max(cap - store.fetched_games(), 0)


def run_once(client=None, cfg=None) -> dict | None:
    """Bir geri doldurma turu. Kapalıysa, duraklatılmışsa, başka process/tur koşuyorsa None."""
    if not enabled():
        return None
    if not _lock.acquire(blocking=False):
        return None
    try:
        from src.pbp import backfill, fetch
        store = _store()
        if store.is_paused():
            return None
        remaining = limit_remaining(store)
        if remaining == 0:
            snap = store.read_progress() or {}
            snap.update({"state": "limit_reached", "limit": limit()})
            store.write_progress(snap)
            return {"state": "limit_reached"}
        if not claim_lease():
            return None
        try:
            cfg = cfg or backfill.Config()
            cfg.limit = remaining if cfg.limit is None else (min(cfg.limit, remaining) if remaining is not None else cfg.limit)
            out = backfill.run(store, client or fetch.NbaClient(), cfg,
                               should_pause=lambda: store.is_paused() or nba_season_busy(),
                               heartbeat=heartbeat, log=lambda m: print(f"[pbp] {m}", flush=True))
            if limit() is not None and store.fetched_games() >= limit() and out.get("state") != "schema_error":
                out["state"] = "limit_reached"
                store.write_progress({**store.read_progress(), "state": "limit_reached", "limit": limit()})
            print(f"[pbp] run finished: {out.get('state')} games={out.get('run_games')} "
                  f"progress={out.get('known_progress_pct')}%", flush=True)
            return out
        except Exception as exc:                       # noqa: BLE001
            print(f"[pbp] run failed: {type(exc).__name__}: {exc}", flush=True)
            release_lease(f"{type(exc).__name__}: {exc}")
            return {"state": "error", "error": str(exc)}
        finally:
            release_lease()
    finally:
        _lock.release()


def is_running() -> bool:
    return _lock.locked()


def _worker() -> None:
    time.sleep(STARTUP_DELAY_SECONDS)
    while True:
        try:
            run_once()
        except Exception as exc:                       # noqa: BLE001
            print(f"[pbp] worker error: {exc}", flush=True)
        time.sleep(POLL_SECONDS)


def start_pbp_sync() -> None:
    """Açılışta çağrılır. PBP_BACKFILL=1 değilse HİÇBİR ŞEY başlatmaz."""
    from .rankit_live_sync import background_jobs_enabled
    if not background_jobs_enabled() or not enabled():
        return
    threading.Thread(target=_worker, name="pbp-sync", daemon=True).start()


# ── Sağlık ──────────────────────────────────────────────────────────────────

def _disk() -> dict:
    root = season_data.SEASON_DIR
    probe = root
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    try:
        total, used, free = shutil.disk_usage(probe)
    except OSError:
        total = used = free = None
    from src.pbp.store import dir_size
    return {"volume_total_bytes": total, "volume_used_bytes": used, "volume_free_bytes": free,
            "season_data_bytes": dir_size(root), "pbp_bytes": dir_size(pbp_dir())}


def health() -> dict:
    """sync-health 'pbp' bölümü. Kapalıyken de disk kullanımı döner (plan §3: önce boyutu bilmemiz lazım)."""
    out: dict = {"enabled": enabled(), "limit": limit(), "running": is_running(), "disk": _disk()}
    d = pbp_dir()
    if not d.exists() or not (d / "_backfill.sqlite").exists():
        out["state"] = "idle" if enabled() else "disabled"
        out["paused"] = False
        return out
    store = _store()
    prog = store.read_progress()
    counts = store.counts()
    fetched = store.fetched_games()
    terminal = sum(sum(v for k, v in c.items() if k in ("done", "empty", "mismatch"))
                   for t, c in counts.items() if t in ("pbp", "rotation"))
    mismatch = sum(c.get("mismatch", 0) for t, c in counts.items() if t in ("pbp", "rotation"))
    out["paused"] = store.is_paused()
    out["fetched_games"] = fetched
    out["counts"] = counts
    out["mismatch"] = mismatch
    out["mismatch_pct"] = round(100.0 * mismatch / terminal, 2) if terminal else None
    out["failed"] = sum(c.get("failed", 0) for c in counts.values())
    out["last_error"] = store.last_error()
    for k in ("updated_at", "run_started", "current_season", "units_per_hour", "eta_hours",
              "known_progress_pct", "known_units_done", "known_units_total", "seasons", "errors_this_run"):
        out[k] = prog.get(k)
    state = prog.get("state") or "idle"
    cap = limit()
    if not enabled():
        state = "disabled"
    elif cap is not None and fetched >= cap:
        state = "limit_reached"
    elif out["paused"]:
        state = "paused"
    elif not out["running"] and state in ("running", "cooldown"):
        state = "idle"                                  # işçi süreci düştü; eski "running" kalıntısı
    out["state"] = state
    return out


# ── Yönetici uçları ─────────────────────────────────────────────────────────

@router.post("/start")
def admin_start(user=Depends(require_admin)):
    if not enabled():
        return {"ok": False, "reason": f"{ENV_FLAG}=1 is not set on this server"}
    _store().set_paused(False)
    if is_running():
        return {"ok": True, "started": False, "reason": "already running"}
    threading.Thread(target=run_once, name="pbp-manual", daemon=True).start()
    print(f"ADMIN AUDIT: user {user['sub']} started the PBP backfill", flush=True)
    return {"ok": True, "started": True, "limit": limit()}


@router.post("/pause")
def admin_pause(user=Depends(require_admin)):
    _store().set_paused(True)
    print(f"ADMIN AUDIT: user {user['sub']} paused the PBP backfill", flush=True)
    return {"ok": True, "paused": True}
