"""Geçmiş sezon HAM tablolarını (2013-14…2024-25) SUNUCUDA toplayan iş (yalnız arketip v2 ölçümü için; puanlara/canlı sayfalara DOKUNMAZ).

Varsayılan AÇIK (Gökdeniz onayı 2026-12-23). RAW_HISTORY_BACKFILL=0 kapatır: işçi başlamaz, admin ucu çalışmaz, klasör oluşmaz.
Çekirdek: src/raw_history.py. Çıktı: season_data.SEASON_DIR/raw_history/{sezon}/{tablo}.parquet (+ _manifest.json, _state.json).
* nba_season_sync ile AYNI kilit; bekleyen pbp türetmesi varken öne geçmez.
* Tur başına en çok MAX_REQUESTS_PER_RUN istek (nazik hız), turlar arası RUN_GAP_MINUTES; ilk hatada tur durur ve hata türüne göre
  24-48 saat (429/403) ya da 6-12 saat bekler (WAIT_HOURS); force bile beklemeyi atlamaz.
* İlerleme /api/rankit/sync-health → "raw_history".
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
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
VALIDATION_STARTUP_SECONDS = 15 * 60       # doğrulama çekimi beklemez
VALIDATION_RETRY_HOURS = 6                 # hata sonrası en erken yeniden deneme
VALIDATION_TIMEOUT_SECONDS = 30 * 60       # ayrı süreç; aşılırsa öldürülür, önceki sağlam sonuç kalır
TRAIT_RUNNER = None                        # testlerde sıfat-doğrulama subprocess.run yerine geçer
TRAIT_RETRY_HOURS = 6
VALIDATION_RUNNER = None                   # testlerde subprocess.run yerine geçer
ROOT = Path(__file__).resolve().parent.parent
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


def validation_needed(out: Path) -> str | None:
    """Doğrulama gerekiyorsa nedeni, değilse None. Gerekir: tamamlanmış sezon var VE (sonuç yok | sezon kümesi değişti | rapor sürümü eski);
    son deneme hata verdiyse VALIDATION_RETRY_HOURS dolmadan yeniden denenmez."""
    import json as _json
    from src import archetype_v2_validate as v2v
    from src import raw_history as rh
    done = sorted(s for s in rh.seasons() if rh.season_complete(out, s))
    if not done:
        return None
    try:
        st = _json.loads((Path(out) / "archetype_v2" / "_era_validation_status.json").read_text(encoding="utf-8"))
    except Exception:                                      # noqa: BLE001
        st = None
    if st and not st.get("ok"):
        try:
            at = datetime.strptime(st["at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
            if (datetime.now(timezone.utc) - at).total_seconds() < VALIDATION_RETRY_HOURS * 3600:
                return None
        except Exception:                                  # noqa: BLE001
            pass
    prev = v2v.read_stored(out)
    if prev is None:
        return "no_result"
    if prev.get("version") != v2v.VALIDATION_VERSION:
        return "version_changed"
    if sorted(prev.get("seasons_complete") or []) != done:
        return "seasons_changed"
    return None


def _run_validation_process(out: Path, runner=None) -> dict:
    """Doğrulamayı AYRI süreçte koşar (web sürecinin GIL'ini/CPU'sunu tutmasın): düşük öncelik (çocuk kendi nice'ını 10 yapar; çok iş parçacıklı süreçte preexec_fn kullanılmaz), tek BLAS iş parçacığı, zaman aşımı.
    Döner {ok, summary|error, seconds, peak_mb}; sonucu çocuk atomik yazar, hata/zaman aşımında önceki sağlam sonuç dokunulmaz."""
    runner = runner or VALIDATION_RUNNER or subprocess.run
    env = {**os.environ, **{k: "1" for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS", "VECLIB_MAXIMUM_THREADS")}}
    started = time.time()
    try:
        proc = runner([sys.executable, "-m", "src.archetype_v2_validate", "--out", str(out)], capture_output=True, text=True,
                      timeout=VALIDATION_TIMEOUT_SECONDS, cwd=str(ROOT), env=env)
        lines = [ln for ln in (proc.stdout or "").splitlines() if ln.strip().startswith("{")]
        res = json.loads(lines[-1]) if lines else {"ok": False, "error": f"no summary (exit {proc.returncode}): {(proc.stderr or '')[-300:]}"}
        if proc.returncode != 0 and res.get("ok"):
            res = {"ok": False, "error": f"exit {proc.returncode}"}
    except subprocess.TimeoutExpired:
        res = {"ok": False, "error": f"timed out after {VALIDATION_TIMEOUT_SECONDS // 60} min"}
    except Exception as exc:                               # noqa: BLE001
        res = {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:300]}
    res.setdefault("seconds", round(time.time() - started, 1))
    return res


def _validate_locked(out: Path, runner=None) -> bool:
    """Kilit ELİNDEYKEN çağrılır. Gerekiyorsa AYRI süreçte hesaplar; hata yutulmaz, status dosyasına (seconds/peak_mb dahil) yazılır. True = çalıştı."""
    try:
        why = validation_needed(out)
        if not why:
            return False
        res = _run_validation_process(out, runner)
        _validation_status(out, bool(res.get("ok")), None if res.get("ok") else str(res.get("error"))[:300], seconds=res.get("seconds"), peak_mb=res.get("peak_mb"))
        print(f"[raw-history] validation {'ok' if res.get('ok') else 'FAILED'} ({why}) {res.get('seconds')}s" + ("" if res.get("ok") else f": {res.get('error')}"), flush=True)
        return bool(res.get("ok"))
    except Exception as exc:                               # noqa: BLE001
        print(f"[raw-history] validation failed: {exc}", flush=True)
        _validation_status(out, False, f"{type(exc).__name__}: {exc}"[:300])
        return False


def validate_if_needed(runner=None) -> bool:
    """Çekimden bağımsız doğrulama (işçi her uyanışta çağırır). Aynı kilit; meşgulse atlar. Bayrak kapalıysa hiçbir şey yapmaz."""
    if not enabled():
        return False
    out = Path(season_data.SEASON_DIR)
    if not (out / "raw_history").exists():
        return False
    if not nba_season_sync.take("raw_history"):
        return False
    try:
        return _validate_locked(out, runner)
    finally:
        nba_season_sync.drop()


# ── sıfat (trait) doğrulaması: 1996-97…2012-13 gerçek tablolar; arketip v2 doğrulamasından BAĞIMSIZ (onun sezon kümesi 2013+ sabit) ────────

def trait_needed(out: Path) -> str | None:
    from src import trait_labels_validate as tlv
    from src import raw_history as rh
    if not rh.old_complete(out):
        return None                                         # tüm eski tablolar bitmeden ölçmez (kısmi veri yanıltır)
    try:
        st = json.loads((Path(out) / tlv.FOLDER / "_status.json").read_text(encoding="utf-8"))
    except Exception:                                      # noqa: BLE001
        st = None
    if st and not st.get("ok"):
        try:
            at = datetime.strptime(st["at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
            if (datetime.now(timezone.utc) - at).total_seconds() < TRAIT_RETRY_HOURS * 3600:
                return None
        except Exception:                                  # noqa: BLE001
            pass
    prev = tlv.read_stored(out)
    if prev is None:
        return "no_result"
    if prev.get("version") != tlv.VERSION:
        return "version_changed"
    if sorted(prev.get("old_seasons_complete") or []) != sorted(s for s in rh.old_seasons() if all(rh.table_done(out, s, t) for t in tlv.TABLES)):
        return "seasons_changed"
    if sorted(prev.get("new_seasons_complete") or []) != sorted(s for s in rh.seasons() if all(rh.table_done(out, s, t) for t in tlv.TABLES)):
        return "seasons_changed"
    return None


def _trait_status(out: Path, ok: bool, err: str | None, seconds=None, peak_mb=None) -> None:
    try:
        folder = Path(out) / "trait_labels"
        folder.mkdir(parents=True, exist_ok=True)
        tmp = folder / "_status.json.tmp"
        tmp.write_text(json.dumps({"at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "ok": ok, "error": err, "seconds": seconds, "peak_mb": peak_mb}), encoding="utf-8")
        os.replace(tmp, folder / "_status.json")
    except Exception:                                      # noqa: BLE001
        pass


def _trait_locked(out: Path, runner=None) -> bool:
    """Kilit ELİNDEYKEN: ayrı süreç (nice 10, tek BLAS iş parçacığı, zaman aşımı), atomik yazım; hata yutulmaz, _status.json'a yazılır."""
    try:
        why = trait_needed(out)
        if not why:
            return False
        runner = runner or TRAIT_RUNNER or subprocess.run
        env = {**os.environ, **{k: "1" for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS")}}
        started = time.time()
        try:
            proc = runner([sys.executable, "-m", "src.trait_labels_validate", "--out", str(out)], capture_output=True, text=True, timeout=VALIDATION_TIMEOUT_SECONDS, cwd=str(ROOT), env=env)
            lines = [ln for ln in (proc.stdout or "").splitlines() if ln.strip().startswith("{")]
            res = json.loads(lines[-1]) if lines else {"ok": False, "error": f"no summary (exit {proc.returncode}): {(proc.stderr or '')[-300:]}"}
        except subprocess.TimeoutExpired:
            res = {"ok": False, "error": f"timed out after {VALIDATION_TIMEOUT_SECONDS // 60} min"}
        except Exception as exc:                           # noqa: BLE001
            res = {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:300]}
        _trait_status(out, bool(res.get("ok")), None if res.get("ok") else str(res.get("error"))[:300], res.get("seconds") or round(time.time() - started, 1), res.get("peak_mb"))
        print(f"[raw-history] trait validation {'ok' if res.get('ok') else 'FAILED'} ({why})" + ("" if res.get("ok") else f": {res.get('error')}"), flush=True)
        return bool(res.get("ok"))
    except Exception as exc:                               # noqa: BLE001
        print(f"[raw-history] trait validation failed: {exc}", flush=True)
        _trait_status(out, False, f"{type(exc).__name__}: {exc}"[:300])
        return False


def _live_old_locked(out: Path) -> None:
    """1996-2012 CANLI etiket dosyası: eski tablolar tamam ve dosya yok/tablolardan eski ise ayrı süreçte üretir (atomik; hata sağlıkta)."""
    from src import raw_history as rh
    try:
        if not rh.old_complete(out):
            return
        from . import trait_labels_live as tl
        p = Path(out) / "trait_labels" / "live_old.parquet"
        newest = max((Path(out) / rh.FOLDER / s_ / "_manifest.json").stat().st_mtime for s_ in rh.old_seasons())
        if p.exists() and p.stat().st_mtime >= newest:
            return
        tl.build_old()
    except Exception as exc:                                  # noqa: BLE001
        print(f"[raw-history] live old labels failed: {exc}", flush=True)


def ensure_live_labels() -> bool:
    """Yeni sürüm açılışında eksik canlı etiket dosyalarını (1996-2012 + güncel sezon) çekim gecikmesini beklemeden üretir; ağ isteği yok."""
    if not nba_season_sync.take("raw_history"):
        return False
    try:
        from . import trait_labels_live as tl
        _live_old_locked(Path(season_data.SEASON_DIR))
        tl.ensure_current()
        return True
    except Exception as exc:                                  # noqa: BLE001
        print(f"[raw-history] live labels failed: {exc}", flush=True)
        return False
    finally:
        nba_season_sync.drop()


def trait_validate_if_needed(runner=None) -> bool:
    if not enabled():
        return False
    out = Path(season_data.SEASON_DIR)
    if not (out / "raw_history").exists() or not nba_season_sync.take("raw_history"):
        return False
    try:
        return _trait_locked(out, runner)
    finally:
        nba_season_sync.drop()


def trait_health(out: Path) -> dict | None:
    """Kısa özet (tam satırlar ?detail=trait_labels). 'bitti' = state 'done' (older.complete) ve trait.status 'ok'. Klasör OLUŞTURMAZ."""
    from src import trait_labels_validate as tlv
    try:
        v = tlv.read_stored(out)
        st = None
        try:
            st = json.loads((Path(out) / tlv.FOLDER / "_status.json").read_text(encoding="utf-8"))
        except Exception:                                  # noqa: BLE001
            pass
        if v is None:
            return {"status": st} if st else None
        return {"status": st, "result": v.get("status"), "summary": v.get("summary"), "accepted": v.get("accepted"), "features": v.get("features"), "measures": v.get("measures"),
                "old_seasons_complete": len(v.get("old_seasons_complete") or []), "version": v.get("version"), "rows": len(v.get("trait_labels") or []),
                "detail": "GET /api/rankit/sync-health?detail=trait_labels"}
    except Exception:                                      # noqa: BLE001
        return None


def trait_labels() -> list[dict]:
    from src import trait_labels_validate as tlv
    v = tlv.read_stored(Path(season_data.SEASON_DIR)) if enabled() else None
    return (v or {}).get("trait_labels") or []


def refresh(force: bool = False, fetch=None, sleep: float = 1.5, max_requests: int = MAX_REQUESTS_PER_RUN) -> dict | None:
    """Bayrak kapalıysa HİÇBİR ŞEY yapmaz (klasör da oluşturmaz)."""
    from src import raw_history as rh
    from src.rankit_sync import _record_run
    if not enabled():
        return None
    out = Path(season_data.SEASON_DIR)
    if (not rh.pending(out) and not rh.pending_old(out)) or rh.waiting_until(out):       # çekim bitti ya da bekliyor (force da atlayamaz): doğrulama yine de gerekebilir
        validate_if_needed()
        trait_validate_if_needed()
        if nba_season_sync.take("raw_history"):
            try:
                _live_old_locked(Path(season_data.SEASON_DIR))
            finally:
                nba_season_sync.drop()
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
        summary = rh.run(out, fetch=fetch, sleep=sleep, max_requests=max_requests, older=True)
        halted = summary.get("halted")
        note = f"{halted['season']} {halted['table']}: {halted['kind']} {halted['error']}"[:300] if halted else ""
        _validate_locked(out)
        _trait_locked(out)
        _live_old_locked(out)
        _record_run(PROVIDER, "1996-97:2024-25", not halted, {"players": summary["requests"]}, note, int((time.time() - started) * 1000))
        _mark(not halted, note)
        print(f"[raw-history] {summary['requests']} istek, kalan {summary['remaining']}" + (f", DURDU: {note}" if halted else ""), flush=True)
        return summary
    finally:
        nba_season_sync.drop()


def _validation_status(out: Path, ok: bool, err: str | None = None, seconds=None, peak_mb=None) -> None:
    try:
        folder = Path(out) / "archetype_v2"
        folder.mkdir(parents=True, exist_ok=True)
        tmp = folder / "_era_validation_status.json.tmp"
        tmp.write_text(json.dumps({"at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "ok": ok, "error": err, "seconds": seconds, "peak_mb": peak_mb}), encoding="utf-8")
        os.replace(tmp, folder / "_era_validation_status.json")
    except Exception:                                          # noqa: BLE001
        pass


def _validation_health(out: Path) -> dict | None:
    _json = json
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
                "version": v.get("version"), "seasons": v.get("seasons"), "consecutive": v.get("consecutive"),
                "players_found": len(v.get("players") or {}), "players_at": "GET /api/rankit/sync-health?detail=era_players",
                "analysis": _analysis_compact(v.get("analysis"))}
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
    left_old = len(rh.pending_old(out))
    state = "done" if left == 0 else ("waiting" if wait else ("running" if _lock.locked() and nba_season_sync.lock_owner() == "raw_history" else "idle"))
    if not (out / rh.FOLDER).exists():
        state = "not_run"
    return {"enabled": True, "state": state, "waiting_until": wait, "requests_left": left, **d, "validation": _validation_health(out),
            "older": {**rh.digest_old(out), "requests_left": left_old}, "trait": trait_health(out)}


def _pooled_compact(p: dict | None) -> dict | None:
    if not p or p.get("error") or p.get("status"):
        return p
    k = p.get("k_table") or {}
    return {**{x: p.get(x) for x in ("full_seasons", "chosen_K", "chosen_K_note", "alignment", "group_share", "kappa", "era_agreement", "ambiguity_pg_05")},
            "k_table": {"criterion": k.get("criterion"), "rows": k.get("rows"), "players": k.get("players"), "n_boot": k.get("n_boot"), "seconds": k.get("seconds"), "truncated": k.get("truncated"),
                        "by_K": {K: {"bootstrap_dominant": v["bootstrap_dominant"], "profile_cosine": v["profile_cosine"], "heldout_gain": v["heldout_gain"],
                                     "leave_season_out": {x: v["leave_season_out"].get(x) for x in ("mean", "min", "ok")}} for K, v in (k.get("by_K") or {}).items()}},
            "changes_2025_26": {**{x: (p.get("changes_2025_26") or {}).get(x) for x in ("players", "changed", "changed_share")}, "known_names_changed": ((p.get("changes_2025_26") or {}).get("known_names_changed") or [])[:30]}}


def _analysis_compact(a: dict | None) -> dict | None:
    """sync-health için kısa özet (tam çıktı ?detail=era_analysis); <60 KB sınırı testle kilitli."""
    if not a:
        return None
    k = a.get("kappa") or {}
    d = a.get("defense") or {}
    shai = (d.get("players") or {}).get("Shai Gilgeous-Alexander") or {}
    return {"adjectives": a.get("adjectives"), "kappa": {"pooled": k.get("pooled"), "noun_to_group": k.get("noun_to_group"), "note": k.get("note"), "error": k.get("error")},
            "pooled_space": _pooled_compact(a.get("pooled_space")), "adjectives_pooled": (a.get("adjectives_pooled") or {}).get("rules"),
            "bootstrap_dominant": a.get("bootstrap_dominant"), "margin_curve_1996_17_features": a.get("margin_curve_1996_17_features"), "era_pbp": a.get("era_pbp"),
            "defense": {"coverage": d.get("coverage"), "shai_rank_by_season": {sn: [e.get("rank"), e.get("of"), e.get("pos"), e.get("gp")] for sn, e in shai.items()},
                        "delta_latest_shai": ((d.get("delta_latest") or {}).get("players") or {}).get("Shai Gilgeous-Alexander"), "delta_latest_seasons": [(d.get("delta_latest") or {}).get("from"), (d.get("delta_latest") or {}).get("to")],
                        "position_mask": d.get("position_mask"), "error": d.get("error")},
            "detail": "GET /api/rankit/sync-health?detail=era_analysis (tam: sıfat/kappa çiftleri/5 oyuncu savunma yörüngesi)"}


def era_analysis() -> dict | None:
    from src import archetype_v2_validate as v2v
    v = v2v.read_stored(Path(season_data.SEASON_DIR)) if enabled() else None
    return (v or {}).get("analysis")


def era_players() -> list[dict]:
    """~60 tanınan oyuncunun sezon sezon v2 etiketi (YENİ kurallar: ortak uzay + pct+histerezis+All-Around kuralı + belirsizde iki adlı melez);
    label_now = bugünkü uzay/kural. Yalnız {player, season, label, share, label_now, hybrid} (sync-health?detail=era_players)."""
    from src import archetype_v2_validate as v2v
    v = v2v.read_stored(Path(season_data.SEASON_DIR)) if enabled() else None
    table = (v or {}).get("players_v2") or (v or {}).get("players") or {}
    rows = []
    for name, by in table.items():
        for season, cell in sorted(by.items(), reverse=True):
            if isinstance(cell, dict) and cell.get("label"):
                rows.append({"player": name, "season": season, "label": cell["label"], "share": cell.get("share"), "label_now": cell.get("label_now"), "hybrid": cell.get("hybrid")})
    return rows


def start_now() -> bool:
    if not enabled() or _lock.locked():
        return False
    threading.Thread(target=refresh, kwargs={"force": True}, name="raw-history-manual", daemon=True).start()
    return True


def _worker() -> None:
    time.sleep(VALIDATION_STARTUP_SECONDS)
    try:
        validate_if_needed()                               # çekim gecikmesini beklemeden
    except Exception as exc:                               # noqa: BLE001
        print(f"[raw-history] validation failed: {exc}", flush=True)
    ensure_live_labels()
    time.sleep(max(STARTUP_DELAY_SECONDS - VALIDATION_STARTUP_SECONDS, 0))
    while True:
        try:
            refresh()
            validate_if_needed()                           # çekim yapılmasa da (tur atlandı/bitti/bekliyor)
        except Exception as exc:                           # noqa: BLE001
            print(f"[raw-history] failed: {exc}", flush=True)
        time.sleep(POLL_SECONDS)


def start_raw_history_sync() -> None:
    from .rankit_live_sync import background_jobs_enabled
    if not background_jobs_enabled() or not enabled():
        return
    threading.Thread(target=_worker, name="raw-history-sync", daemon=True).start()
