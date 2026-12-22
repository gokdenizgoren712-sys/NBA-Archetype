"""Güncel G-League sezonunun skor tablosunu SUNUCUDA, düzenli üretir.

Neden
-----
G-League verisi stats.nba.com'dan geliyor; bulut geliştirme ortamından zaman aşımı
veriyor (2026-12 tekrar ölçüldü), Railway erişiyor (nba_season senkronu her gün ok).
Bu yüzden gleague__2026-27__player_scores.parquet hiç üretilemedi ve G-League sayfası
eski sezonda kaldı. Kalıp api/nba_season_sync.py ile aynı; fark yalnız üretilen şey.

Kurallar
--------
* Sezon: nba_season_sync.season_for (Ekim'den itibaren yeni sezon, Temmuz-Eylül iş
  koşmaz). G-League normal sezonu geç başlar (Aralık-Ocak): o zamana dek Base tablosu
  boş gelir, tur "no games yet" notuyla BAŞARILI kaydedilir, dosya yazılmaz.
* Günde bir tur (REFRESH_HOURS); hata olursa RETRY_HOURS sonra. Deploy'da hemen
  koşmaz (STARTUP_DELAY): açılışı ve nba_season turunu geçsin.
* NBA sezon işiyle AYNI kilit: nba_season_sync._lock paylaşılır, yani bu process'te iki
  tur birlikte koşmaz; nba_season_sync.is_running() bu turu da gösterir, PBP işçisi
  (api/pbp_sync.py) ikisinde de maçlar arasında bekler. Başka process için iş adı
  rankit_sync_state'te ayrı satır (claim).
* Üretim ayrı süreçte: src/build_gleague.py. Çıktı season_data.SEASON_DIR (volume);
  API _load_gleague_scores önce oradan okur, dosya (yol, mtime) anahtarında olduğu için
  yeni dosya gelince kendiliğinden yeniden okunur — ayrıca cache temizlemek gerekmez.
* Her tur rankit_sync_runs'a provider='gleague_season' yazılır → /api/rankit/sync-health.
"""
from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from . import nba_season_sync, season_data
from .db import get_conn

ROOT = Path(__file__).resolve().parent.parent
JOB_NAME = "gleague_season_build"
PROVIDER = "gleague_season"
REFRESH_HOURS = 24
RETRY_HOURS = 6
STARTUP_DELAY_SECONDS = 10 * 60          # nba_season (5 dk) önce gelsin
POLL_SECONDS = 15 * 60
TIMEOUT_SECONDS = 20 * 60                # 3 tablo + bio, NBA turundan çok kısa

# nba_season_sync ile PAYLAŞILAN kilit (yukarıdaki not).
_lock = nba_season_sync._lock


def season_for(moment: datetime) -> str | None:
    return nba_season_sync.season_for(moment)


def claim(force: bool = False) -> bool:
    """nba_season_sync.claim ile aynı kural, kendi iş adı: başarı REFRESH_HOURS'ta,
    hata tekrarı RETRY_HOURS'ta bir; force (yönetici) yalnızca 10 dk'lık çift-tetik koruması."""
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


def run_build(season: str, runner=None) -> dict:
    """Sezonu üret. runner: testlerde subprocess.run yerine geçer."""
    runner = runner or subprocess.run
    out = season_data.SEASON_DIR
    work = out / "_work" / f"gleague__{season}"
    started = time.time()
    try:
        proc = runner(
            [sys.executable, str(ROOT / "src" / "build_gleague.py"),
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
    # Sezon henüz başlamadıysa başarılı ama not düşülür (sağlıkta "hata yok, veri yok" görünsün)
    note = "" if ok and not summary.get("skipped") else str(summary.get("skipped") or summary.get("error") or "")
    _record(season, ok, summary, note, ms)
    _mark(ok, "" if ok else note)
    print(f"[gleague-season] {season}: {summary}", flush=True)
    return summary


def refresh(force: bool = False, now: datetime | None = None, runner=None) -> dict | None:
    """Sezon içindeyse, kilit boşsa ve sıra bu process'teyse turu yap."""
    season = season_for(now or datetime.now(timezone.utc))
    if season is None:
        return None
    if not nba_season_sync.take("gleague_season"):             # nba_season turu (ya da başka G-League turu) sürüyor
        return None
    try:
        if not claim(force=force):
            return None
        return run_build(season, runner=runner)
    finally:
        nba_season_sync.drop()


def start_now() -> bool:
    """Yönetici tetiği: arka planda hemen bir tur. Kilit doluysa False."""
    if _lock.locked():
        return False
    threading.Thread(target=refresh, kwargs={"force": True}, name="gleague-season-manual", daemon=True).start()
    return True


def _worker() -> None:
    time.sleep(STARTUP_DELAY_SECONDS)
    while True:
        try:
            refresh()
        except Exception as exc:                  # noqa: BLE001
            print(f"[gleague-season] failed: {exc}", flush=True)
        time.sleep(POLL_SECONDS)


def start_gleague_season_sync() -> None:
    from .rankit_live_sync import background_jobs_enabled
    if not background_jobs_enabled():
        return
    threading.Thread(target=_worker, name="gleague-season-sync", daemon=True).start()
