"""PBP türetme işçisi: ham maç kaydı/olaylar → season_data/pbp/derived/*.parquet (src/pbp/derived.py).

Kural: ağ yok (yalnız volume'daki ham dosyalar), nba_season_sync ile AYNI kilit (çakışan ağır iş yok).
Günde bir (UTC 11:00'dan sonra: content_gamelog 09:00'da yeni maçları getirmiş olur) + ham maç kaydı değiştiyse.
Hata olursa RETRY_HOURS sonra. Yönetici: POST /api/admin/pbp/derive. Durum: sync-health → pbp.derived.
"""
from __future__ import annotations

import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import nba_season_sync
from .db import get_conn

JOB_NAME = "pbp_derive"
DAILY_AFTER_UTC_HOUR = 11
RETRY_HOURS = 1
STARTUP_DELAY_SECONDS = 15 * 60
POLL_SECONDS = 30 * 60
RUN_BUDGET_SECONDS = 15 * 60      # TOPLAM koşu bütçesi (F1–F4 dahil): RAPM'e kalan = bütçe − önceki adımların süresi (en az 1 sezon/kısmi ilerleme garantili)
RAPM_HARD_EXTRA_SECONDS = 5 * 60  # sezon İÇİ sert sınır = kalan bütçe + bu; aşılırsa kısmi dilimler yazılıp çıkılır (kilit uzun tutulmaz)

_lock = nba_season_sync._lock
_last: dict | None = None


_PROC_START = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")   # SQLite datetime() ile aynı biçim (UTC)


def pbp_dir() -> Path:
    from .pbp_sync import pbp_dir as _d
    return _d()


def derived_dir() -> Path:
    from src.pbp import derived
    return derived.derived_dir(pbp_dir())


def _threshold(now: datetime) -> str:
    t = now.astimezone(timezone.utc).replace(hour=DAILY_AFTER_UTC_HOUR, minute=0, second=0, microsecond=0)
    if now.astimezone(timezone.utc) < t:
        t -= timedelta(days=1)
    return t.strftime("%Y-%m-%d %H:%M:%S")


def claim(force: bool = False, now: datetime | None = None, missing: bool = False) -> bool:
    now = now or datetime.now(timezone.utc)
    if force:
        rule, args = "last_attempt IS NULL OR last_attempt < datetime('now','-1 minutes')", ()
    elif missing:
        # Eksik/eski çıktı: normalde RETRY_HOURS bekler (hata döngüsüne karşı); ama deneme BU süreç başlamadan önceyse
        # (yeni deploy = yeni kod) bekletme — aksi halde bir önceki deploy'un denemesi yeni sürümü saatlerce geciktirir.
        rule = f"last_attempt IS NULL OR last_attempt < datetime('now','-{RETRY_HOURS} hours') OR last_attempt < ?"
        args = (_PROC_START,)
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


def _allow_continue() -> None:
    """Bütçeyle kesilen (ama ilerleyen) koşu: last_attempt'i RETRY penceresinin ötesine al ki claim(missing=True) hemen geçsin."""
    with get_conn() as conn:
        conn.execute(f"UPDATE rankit_sync_state SET last_attempt=datetime('now','-{RETRY_HOURS + 1} hours') WHERE job_name=?", (JOB_NAME,))


def run_once() -> dict:
    global _last
    from src.pbp import derived
    started = time.time()
    beat = derived.make_beat(derived_dir(), started)         # F1–F4 adımlarında da kalp atışı (RAPM kendi atışını sürdürür)
    try:
        beat(None, "f1")
        summary = derived.build_f1(pbp_dir())
        beat(None, "f2")
        try:                                              # F2 hatası F1'i ve işin başarısını bozmasın; ayrı raporlanır
            seasons = derived.pbp_seasons(pbp_dir())
            summary["f2"] = derived.build_f2(pbp_dir(), seasons=seasons[-1:] or None) if seasons else {"skipped": "no pbp"}
        except Exception as exc:                          # noqa: BLE001
            summary["f2"] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        beat(None, "f4")
        try:                                              # F4 (asist ağı, hamleler, şut haritası…): aynı kural
            seasons = derived.pbp_seasons(pbp_dir())
            summary["f4"] = derived.build_f4(pbp_dir(), seasons=seasons[-1:] or None)
        except Exception as exc:                          # noqa: BLE001
            summary["f4"] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        beat(None, "f3")
        try:                                              # F3 (beşli/on-off): aynı kural, ayrı hata raporu
            seasons = derived.pbp_seasons(pbp_dir())
            summary["f3"] = derived.build_f3(pbp_dir(), seasons=seasons[-1:] or None)
        except Exception as exc:                          # noqa: BLE001
            summary["f3"] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        summary["pre_rapm_ms"] = int((time.time() - started) * 1000)      # F1–F4 toplam süresi (teşhis: RAPM'e ne kadar kaldı)
        beat(None, "rapm_start")
        try:                                              # B3 RAPM (F3'ün yazdığı gözlemlerden): aynı kural, ayrı hata raporu
            seasons = derived.pbp_seasons(pbp_dir())
            left = max(0.0, RUN_BUDGET_SECONDS - (time.time() - started))
            summary["rapm"] = derived.build_rapm(pbp_dir(), seasons=seasons[-1:] or None, budget_s=left,
                                                 hard_s=left + RAPM_HARD_EXTRA_SECONDS)
        except Exception as exc:                          # noqa: BLE001
            summary["rapm"] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        try:                                              # rotasyon dakika kuralı ölçümü: RAPM bitince, kalan bütçeyle (kural DEĞİŞMEZ, yalnız ölçer)
            if derived.rapm_progress(pbp_dir(), derived_dir())["pending"] == []:
                left = max(0.0, RUN_BUDGET_SECONDS - (time.time() - started))
                if left > 60:
                    from src.pbp import rotation_audit
                    beat(None, "rotation_audit")
                    summary["rotation_audit"] = rotation_audit.run(pbp_dir(), budget_s=left)
                    left = max(0.0, RUN_BUDGET_SECONDS - (time.time() - started))
                    if left > 60:
                        from src.pbp import rotation_study
                        beat(None, "rotation_study")
                        summary["rotation_study"] = rotation_study.run(pbp_dir(), budget_s=left)
        except Exception as exc:                          # noqa: BLE001
            summary["rotation_audit"] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        from . import pbp_history as history
        history.invalidate()
    except Exception as exc:                            # noqa: BLE001
        summary = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    ok = bool(summary.get("ok"))
    _mark(ok, "" if ok else str(summary.get("error")))
    rp = summary.get("rapm") or {}
    if rp.get("ok") and rp.get("complete") is False and (rp.get("seasons") or rp.get("partial")):
        _allow_continue()                                  # RAPM bütçeyle kesildi ama ilerledi → bir sonraki turda RETRY_HOURS beklemeden sür
    _last = {**summary, "ms": int((time.time() - started) * 1000),
             "at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    print(f"[pbp-derive] {summary}", flush=True)
    return summary


def refresh(force: bool = False, now: datetime | None = None) -> dict | None:
    from src.pbp import derived
    if not nba_season_sync.take("pbp_derive"):
        return None
    try:
        missing = derived.needs_rebuild(pbp_dir()) is not None     # eksik/eski sürüm → günlük saati beklemeden
        if not claim(force=force, now=now, missing=missing):
            return None
        return run_once()
    finally:
        nba_season_sync.drop()


def start_now() -> bool:
    if _lock.locked():
        return False
    threading.Thread(target=refresh, kwargs={"force": True}, name="pbp-derive-manual", daemon=True).start()
    return True


def health() -> dict:
    from src.pbp import derived
    out: dict = {"running": nba_season_sync.lock_owner() == "pbp_derive", "lock_owner": nba_season_sync.lock_owner(), "last_run": _last, "meta": derived.read_meta(derived_dir())}
    try:                                                  # RAPM "biten / toplam sezon" (kontrol noktalı geri doldurma ilerlemesi)
        prog = derived.rapm_progress(pbp_dir(), derived_dir())
        out["rapm_progress"] = {"done": prog["done"], "total": prog["total"], "next": prog["pending"][:3]}
        rm = derived._read_json(derived_dir() / derived.RAPM_META) or {}
        st = rm.get("stats") or {}
        if st:                                             # en son biten sezonun adım süreleri (ms): okuma/dilimleme/gözlem/fit/yazma
            last = max(st)
            out["rapm_progress"]["last_season"] = {"season": last, "ms": st[last].get("ms"), "games": st[last].get("games")}
        cv = _coverage_cached()
        if cv:
            out["rapm_progress"]["coverage"] = cv          # sezon başına: takvim maçının kaçı RAPM'e girdi ve neden dışarıda kaldı
        try:
            from src.pbp import rotation_audit
            ra = rotation_audit.summary(pbp_dir())
            if ra:
                out["rotation_audit"] = ra                 # rotasyon dakika kuralı ölçümü (sezon başına; RAPM'den sonra koşar)
            from src.pbp import minutes_rule
            mrs = {}
            for f in sorted(derived_dir().glob("*__minutes_rule.json")):
                c = minutes_rule.read_cache(derived_dir(), f.name.split("__")[0])
                if c:
                    mrs[c["season"]] = {k: c.get(k) for k in ("min_only", "min_mismatch_total", "evaluated", "accepted", "rejected_by", "state", "at")}
            if mrs:
                out["minutes_rule"] = {"version": minutes_rule.MINUTES_RULE_VERSION, "rule": minutes_rule.ACCEPT, "seasons": mrs}
            from src.pbp import rotation_study
            rs = rotation_study.summary(pbp_dir())
            if rs:
                out["rotation_study"] = rs                 # pozitif kontrol, not_in_rotation dökümü, kutu yuvarlaması, kural simülasyonu, RAPM duyarlılığı
        except Exception:                                  # noqa: BLE001
            pass
        import os
        out["rapm_progress"]["cpu_count"] = os.cpu_count()
        out["rapm_progress"]["effective_cpus"] = derived.effective_cpus()
        out["rapm_progress"]["blas_now"] = derived.blas_info()           # sınırsız (süreç geneli) mevcut thread sayıları
        hb = derived._read_json(derived_dir() / derived.HEARTBEAT_FILE)
        if hb:                                             # kalp atışı: koşu bitmeden de hangi adımda olduğu görünsün
            import time as _t
            now = _t.time()
            out["rapm_progress"]["heartbeat"] = {**{k: hb.get(k) for k in ("season", "step", "games_done", "games_total", "obs_rows", "fit_combo", "fit_combos")},
                "run_started_at": datetime.fromtimestamp(hb["run_started_at"], timezone.utc).isoformat(timespec="seconds") if hb.get("run_started_at") else None,
                "run_elapsed_s": round(now - hb["run_started_at"]) if hb.get("run_started_at") else None,
                "step_elapsed_s": round(now - hb["step_started_at"]) if hb.get("step_started_at") else None,
                "last_beat_age_s": round(now - hb["updated_at"]) if hb.get("updated_at") else None}
    except Exception:                                      # noqa: BLE001
        pass
    with get_conn() as conn:
        row = conn.execute("SELECT last_attempt,last_success,last_error FROM rankit_sync_state WHERE job_name=?",
                           (JOB_NAME,)).fetchone()
    if row:
        out.update({"last_attempt": row[0], "last_success": row[1], "last_error": row[2]})
    return out


BUSY_RETRY_SECONDS = 60                         # ortak kilit başka işte → 30 dk değil ~1 dk sonra yeniden dene


_COV: dict = {"t": 0.0, "v": None}


def _coverage_cached(ttl: float = 120.0) -> dict:
    """Tüm sezonlar için kapsam özeti (yalnız sqlite; mevcut fit'lerin coverage'ı olmasa da görünür). 2 dk önbellek."""
    now = time.time()
    if _COV["v"] is not None and now - _COV["t"] < ttl:
        return _COV["v"]
    try:
        from src.pbp import coverage, derived
        from src.pbp.store import Store
        if not (pbp_dir() / "_backfill.sqlite").exists():     # pbp kapalı/boş: sağlık sorgusu diske dokunmaz (Store klasörü oluşturur)
            return {}
        gm = derived._read_games(derived_dir())
        allc = coverage.all_seasons(Store(pbp_dir()), gm)
        v = {k: {"schedule": c.get("schedule_games"), "used": c.get("used_games"), "pct": c.get("used_pct_of_schedule"),
                 "accepted_by_minutes_rule": c.get("accepted_by_minutes_rule"),
                 **({k: c[k] for k in ("schedule_source", "not_in_games_frame_n", "not_in_games_frame", "not_in_games_frame_by_prefix", "used_not_in_team_log_n", "used_not_in_team_log") if k in c}),
                 "why": dict(list((c.get("excluded_by_reason") or {}).items())[:4]), "systematic": c.get("systematic")}
             for k, c in allc.items()}
    except Exception as exc:                               # noqa: BLE001
        v = {"error": f"{type(exc).__name__}: {exc}"}
    _COV["t"], _COV["v"] = now, v
    return v


def pending() -> bool:
    """Üretilecek (eksik/eski/RAPM yarım) pbp türetmesi var mı — bekleyen iş varken gravity_history öne geçmesin."""
    try:
        from src.pbp import derived
        return derived.needs_rebuild(pbp_dir()) is not None
    except Exception:                                   # noqa: BLE001
        return False


def _worker() -> None:
    time.sleep(STARTUP_DELAY_SECONDS)
    while True:
        wait = POLL_SECONDS
        try:
            if refresh() is None and nba_season_sync.lock_owner() not in (None, "pbp_derive") and pending():
                wait = BUSY_RETRY_SECONDS                # kilit doluydu (iş çalışmadı) ve yapılacak iş var: kısa bekle
        except Exception as exc:                        # noqa: BLE001
            print(f"[pbp-derive] failed: {exc}", flush=True)
        time.sleep(wait)


def start_pbp_derive() -> None:
    from .rankit_live_sync import background_jobs_enabled
    if not background_jobs_enabled():
        return
    threading.Thread(target=_worker, name="pbp-derive", daemon=True).start()
