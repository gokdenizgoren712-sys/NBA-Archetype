"""Geçmiş sezonların GravityLeaders verisini SUNUCUDA bir kez çeker (yalnız ölçüm için veri toplama).

Neden: eksik Gravity için "en yakın geçmiş sezon değeri" kararı ölçüme bağlı (docs/plans/arketip-v2.md);
stats.nba.com bulut geliştirme ortamından kapalı, Railway'den açık. Puanlara DOKUNMAZ.

* nba_season_sync ile AYNI kilit (aynı anda tek ağır iş); sezon başına tek istek, düşük hız (src/gravity_history.py).
* Çıktı: season_data.SEASON_DIR/gravity_history/{sezon}__gravity.parquet + _summary.json (volume).
* Özet /api/rankit/sync-health → "gravity_history" {state, seasons:[{season, rows, min_gp, error, status}]}.
  Sıfır satır ("empty") ile hata ("error") ayrı. Veri gelmiş ya da kesin boş sezon tekrar çekilmez; hata olan
  sezon RETRY_HOURS sonra yeniden denenir, hepsi bitince tur REFRESH_HOURS (30 gün) beklemeye geçer.
"""
from __future__ import annotations

import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from . import nba_season_sync, season_data
from .db import get_conn

JOB_NAME = "gravity_history_build"
PROVIDER = "gravity_history"
REFRESH_HOURS = 24 * 30
RETRY_HOURS = 6
STARTUP_DELAY_SECONDS = 40 * 60              # pbp_derive (15 dk) ve diğer turlardan sonra
POLL_SECONDS = 30 * 60

_lock = nba_season_sync._lock


def claim(force: bool = False) -> bool:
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
                WHERE {rule}""", (JOB_NAME,))
        return cur.rowcount > 0


def _mark(ok: bool, note: str) -> None:
    with get_conn() as conn:
        conn.execute("""UPDATE rankit_sync_state SET
                 last_success=CASE WHEN ? THEN datetime('now') ELSE last_success END,
                 last_error=? WHERE job_name=?""", (int(ok), note[:1000], JOB_NAME))


def _short_err(exc: BaseException) -> str:
    """Kısa hata metni; dosya yolu, sır/anahtar benzeri uzun dizgi sızdırmaz."""
    import re
    msg = re.sub(r"(/[\w.\-@]+){2,}", "<yol>", f"{type(exc).__name__}: {exc}")
    msg = re.sub(r"[A-Za-z0-9_\-]{32,}", "<gizli>", msg)
    return msg[:160]


def _pick_raw(season, dirs):
    from src.archetype_v2_multi import pick_raw
    return pick_raw(season, dirs)


def _step_status(out: Path, name: str, ok: bool, err: str | None = None, skipped: str | None = None, **info) -> None:
    """predict_current / e1_multi son çalışma zamanı ve (varsa) kısa hata: health'te görünür (yalnız sunucu logu yetmiyor)."""
    import json as _json
    folder = Path(out) / "gravity_history"
    try:
        folder.mkdir(parents=True, exist_ok=True)
        p = folder / "_steps.json"
        cur = _json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
        cur[name] = {"at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "ok": bool(ok), "error": err, "skipped": skipped, **info}
        p.write_text(_json.dumps(cur, ensure_ascii=False), encoding="utf-8")
    except Exception:                                      # noqa: BLE001
        pass


def refresh(force: bool = False, now: datetime | None = None, fetch=None, sleep: float = 4.0) -> dict | None:
    from src import gravity_history as gh
    from src.rankit_sync import _record_run
    season = nba_season_sync.season_for(now or datetime.now(timezone.utc))
    if season is None:
        return None
    try:
        from . import pbp_derive
        if not force and pbp_derive.pending():          # bekleyen pbp türetmesi varken öne geçme
            return None
    except Exception:                                   # noqa: BLE001
        pass
    if not nba_season_sync.take("gravity_history"):
        return None
    try:
        if not claim(force=force):
            return None
        started = time.time()
        out = Path(season_data.SEASON_DIR)
        summary = gh.run(gh.seasons_before(season), out, fetch=fetch, sleep=sleep)
        rows = gh.digest(summary)
        try:                                              # ölçüm sunucuda, çekim bittikten sonra; yalnız toplu sonuç saklanır
            import json as _json
            result = gh.measure(out, search=[season_data.DATA], current=season)
            (out / "gravity_history" / gh.MEASURE).write_text(_json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
        except Exception as exc:                          # noqa: BLE001
            print(f"[gravity-history] measure failed: {exc}", flush=True)
        try:                                              # tahmin modeli: 2025-26'da eğit, güncel sezonun listelenenlerinde sına (yalnız rapor)
            import json as _json
            from src import gravity_impact
            cur, raw_info = _pick_raw(season, [out, season_data.DATA])
            trn = next((q for q in (out / "2025-26__merged_bref.parquet", season_data.DATA / "2025-26__merged_bref.parquet") if q.exists()), None)
            if cur is not None and trn is not None and season != "2025-26":
                rep = gravity_impact.current_report(trn, cur)
                (out / "gravity_history" / "_predict_current.json").write_text(_json.dumps(rep, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
                _step_status(out, "predict_current", True, **raw_info)
            else:
                _step_status(out, "predict_current", True, skipped="current season is the training season" if season == "2025-26" else "raw table missing", **raw_info)
        except Exception as exc:                          # noqa: BLE001
            print(f"[gravity-history] predict check failed: {exc}", flush=True)
            _step_status(out, "predict_current", False, _short_err(exc))
        try:                                              # E1 çok sezonlu koşu (yalnız rapor): ham sezon tabloları hangi klasörlerde varsa
            import json as _json
            from src import archetype_v2_multi as e1m
            dirs = [out, season_data.DATA]
            rep = e1m.run_multi(e1m.season_list("2013-14:" + season), dirs)
            (out / "archetype_v2").mkdir(exist_ok=True)
            (out / "archetype_v2" / "_multi.json").write_text(_json.dumps(rep, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
            raws = {}
            for sn in e1m.season_list("2013-14:" + season):
                q, ri = _pick_raw(sn, dirs)
                if q is not None:
                    raws[sn] = ri["raw_file"]
            _step_status(out, "e1_multi", True, raw_files=raws, raw_missing=[sn for sn in e1m.season_list("2013-14:" + season) if sn not in raws][:30])
        except Exception as exc:                          # noqa: BLE001
            print(f"[gravity-history] e1 multi failed: {exc}", flush=True)
            _step_status(out, "e1_multi", False, _short_err(exc))
        try:                                              # arketip v2 dönem raporu: pbp'den ek özelliklerin doğruluk katkısı (yalnız rapor; depo yoksa atlanır)
            from src import archetype_v2_era as era
            rep = era.server_pbp_report(out)
            gains = {e: rep[e].get("gain_same_dominant") for e in ("1996+", "2013+") if isinstance(rep.get(e), dict)}
            _step_status(out, "era_pbp", True, skipped=rep.get("skipped"), n=rep.get("n"), gains=gains or None, coverage=rep.get("coverage"))
        except Exception as exc:                          # noqa: BLE001
            print(f"[gravity-history] era pbp failed: {exc}", flush=True)
            _step_status(out, "era_pbp", False, _short_err(exc))
        errors = [r for r in rows if r["status"] == "error"]            # yeniden denenecekler; error_final denemesi bitmiş (iş başarısız sayılmaz)
        ok = not errors
        note = "; ".join(f"{r['season']}: {r['error']}" for r in errors)[:500]
        _record_run(PROVIDER, season, ok, {"players": sum(r["rows"] or 0 for r in rows)}, note, int((time.time() - started) * 1000))
        _mark(ok, note)
        print(f"[gravity-history] {len(rows)} sezon, hata {len(errors)}", flush=True)
        return {"ok": ok, "seasons": rows}
    finally:
        nba_season_sync.drop()


def health() -> dict:
    """sync-health için: sezon başına özet (sıfır satır ≠ hata)."""
    import json as _json
    from src import gravity_history as gh
    folder = Path(season_data.SEASON_DIR) / "gravity_history"
    rows = gh.digest(gh._load_summary(folder)) if folder.exists() else []
    measure = None
    try:
        import json as _json
        measure = _json.loads((folder / gh.MEASURE).read_text(encoding="utf-8"))
    except Exception:                                      # noqa: BLE001
        pass
    steps = None
    try:
        steps = _json.loads((folder / "_steps.json").read_text(encoding="utf-8"))
    except Exception:                                      # noqa: BLE001
        pass
    e1_multi = None
    try:
        m = _json.loads((Path(season_data.SEASON_DIR) / "archetype_v2" / "_multi.json").read_text(encoding="utf-8"))
        e1_multi = {k: m.get(k) for k in ("seasons_complete", "per_season_K", "K_equals_5_share", "consecutive_stability", "profile_match_to_pooled", "rapm_descriptive", "note")}
        e1_multi["availability"] = {s_: ({"raw": True, "features_ok": a.get("features_ok"), "missing": a.get("missing")} if a.get("raw") else {"raw": False})
                                    for s_, a in (m.get("availability") or {}).items()}
    except Exception:                                      # noqa: BLE001
        pass
    predict_current = None
    try:
        predict_current = _json.loads((folder / "_predict_current.json").read_text(encoding="utf-8"))
    except Exception:                                      # noqa: BLE001
        pass
    last_seen = None
    try:
        import pandas as _pd
        ls = _pd.read_parquet(Path(season_data.SEASON_DIR) / "gravity_last_seen.parquet")
        last_seen = {"players": int(len(ls)), "latest_seen_on": str(ls["SEEN_ON"].max()), "seasons": sorted(ls["SEASON"].unique().tolist())}
    except Exception:                                      # noqa: BLE001
        pass
    return {"state": "idle" if rows else "not_run", "seasons": rows, "measure": measure, "last_seen": last_seen, "predict_current": predict_current, "e1_multi": e1_multi, "steps": steps}


def start_now() -> bool:
    if _lock.locked():
        return False
    threading.Thread(target=refresh, kwargs={"force": True}, name="gravity-history-manual", daemon=True).start()
    return True


def _worker() -> None:
    time.sleep(STARTUP_DELAY_SECONDS)
    while True:
        try:
            refresh()
        except Exception as exc:                  # noqa: BLE001
            print(f"[gravity-history] failed: {exc}", flush=True)
        time.sleep(POLL_SECONDS)


def start_gravity_history_sync() -> None:
    from .rankit_live_sync import background_jobs_enabled
    if not background_jobs_enabled():
        return
    threading.Thread(target=_worker, name="gravity-history-sync", daemon=True).start()
