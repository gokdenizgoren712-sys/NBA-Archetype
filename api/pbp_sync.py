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

from fastapi import APIRouter, Depends, Query

from . import season_data
from .auth import require_admin
from .db import get_conn

ENV_FLAG = "PBP_BACKFILL"
ENV_LIMIT = "PBP_BACKFILL_LIMIT"
ENV_REQUEUE = "PBP_REQUEUE_MISMATCH"
JOB_NAME = "pbp_backfill"
LEASE_MINUTES = 10
STARTUP_DELAY_SECONDS = 5 * 60
POLL_SECONDS = 60 * 60
NBA_SEASON_JOB = "nba_season_build"
CONTENT_JOB = "content_gamelog"                   # api/content_sync.py
GLEAGUE_SEASON_JOB = "gleague_season_build"      # api/gleague_season_sync.py: aynı kilit, aynı yol verme
NBA_SEASON_TIMEOUT_MINUTES = 45

_lock = threading.Lock()
_reval_last: dict | None = None          # son yeniden doğrulamanın özeti (sync-health'te "revalidate")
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


def requeue_n() -> int:
    """PBP_REQUEUE_MISMATCH=N: açılışta N mismatch maçı BİR KEZ yeniden çekilmek üzere kuyruğa alınır (varsayılan 0)."""
    try:
        return max(int(os.environ.get(ENV_REQUEUE, "0").strip() or 0), 0)
    except ValueError:
        return 0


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
            f"""SELECT 1 FROM rankit_sync_state WHERE job_name IN (?,?,?)
                AND last_attempt IS NOT NULL
                AND last_attempt > datetime('now','-{NBA_SEASON_TIMEOUT_MINUTES} minutes')
                AND (last_success IS NULL OR last_success < last_attempt)""",
            (NBA_SEASON_JOB, GLEAGUE_SEASON_JOB, CONTENT_JOB)).fetchone()
    return row is not None


# ── Açılış görevleri (admin oturumu gerektirmeden teşhis) ───────────────────

def startup_tasks(store, log=lambda m: print(f"[pbp] {m}", flush=True)) -> dict:
    """Tur başlamadan, bir kez: (1) ayrıntısı boş mismatch'leri revalidate et (ağ yok), (2) PBP_REQUEUE_MISMATCH=N
    ise N mismatch maçını requeue et. İşaretler volume'daki `_auto.json`'da; restart'ta tekrar etmez.
    Kural sürümü (validate.RULES_VERSION) ya da N değişirse yeniden çalışır. Sonuç sync-health.pbp'de."""
    from src.pbp import revalidate, validate
    auto = store.read_auto()
    ver = validate.RULES_VERSION
    did: dict = {}

    mark = auto.get("auto_revalidate") or {}
    # Kural sürümü değiştiyse (ve mismatch varsa) HER ZAMAN yeniden doğrula. Eskiden koşul "ayrıntısız mismatch var mı"ydı:
    # ayrıntılar bir kez dolunca kural değişse bile revalidate hiç koşmuyordu (v5/v6 atlandı, 2026-12-13).
    if mark.get("rules_version") != ver and (store.mismatch_total() > 0 or store.mismatches_without_detail() > 0):
        out = revalidate.revalidate(store, log=log)
        auto["auto_revalidate"] = {"rules_version": ver, "done_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                   **{k: out.get(k, 0) for k in ("checked", "to_done", "to_mismatch", "to_source_missing", "unchanged", "missing_data")}}
        store.write_auto(auto)
        did["auto_revalidate"] = auto["auto_revalidate"]
    elif mark.get("rules_version") != ver:               # mismatch yok → sürümü işle, bir sonraki açılışta tekrar bakma
        auto["auto_revalidate"] = {"rules_version": ver, "done_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                   "checked": 0, "note": "no mismatches"}
        store.write_auto(auto)

    n = requeue_n()
    mark = auto.get("requeue") or {}
    if n > 0 and not (mark.get("env_n") == n and mark.get("rules_version") == ver):
        got = store.requeue("pbp", "mismatch", None, n)
        auto["requeue"] = {"env_n": n, "n": got, "rules_version": ver, "table": "pbp",
                           "done_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        store.write_auto(auto)
        did["requeue"] = auto["requeue"]
        log(f"requeued {got} pbp mismatch games ({ENV_REQUEUE}={n})")
    return did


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
        try:
            startup_tasks(store)
        except Exception as exc:                       # noqa: BLE001  (teşhis görevi turu asla durdurmasın)
            print(f"[pbp] startup tasks failed: {type(exc).__name__}: {exc}", flush=True)
            try:                                       # sync-health'te görünsün (log'a erişim yok)
                a = store.read_auto()
                a["startup_error"] = {"error": f"{type(exc).__name__}: {exc}"[:300],
                                      "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
                store.write_auto(a)
            except Exception:                          # noqa: BLE001
                pass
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


def _projection(disk: dict, prog: dict) -> dict:
    """Tam geri doldurma için tahmini volume ihtiyacı (ölçülen maç başı bayt × bilinen maç sayısı).
    Küçük örnekten çıkar (ilk deneme 50 maç); sezon dosyaları büyüdükçe sıkıştırma iyileşir, yani
    bu üst sınıra yakın bir tahmindir. Gerçek ihtiyaç tur ilerledikçe yeniden hesaplanır."""
    per_game = disk.get("bytes_per_game_total")
    games_total = sum((v or {}).get("games", 0) for v in (prog.get("seasons") or {}).values())
    if not per_game or not games_total:
        return {"games_total": games_total or None, "estimate": None}
    by_table = disk.get("bytes_by_table") or {}
    gamelog = (by_table.get("gamelog_player") or 0) + (by_table.get("gamelog_team") or 0)
    games_bytes = int(per_game * games_total)
    total = games_bytes + gamelog
    free = disk.get("volume_free_bytes")
    others = max((disk.get("season_data_bytes") or 0) - (disk.get("pbp_bytes") or 0), 0)
    need_more = max(total - (disk.get("pbp_bytes") or 0), 0)
    return {"games_total": games_total, "bytes_per_game_total": per_game,
            "projected_games_bytes": games_bytes, "gamelog_bytes": gamelog, "projected_pbp_dir_bytes": total,
            "additional_bytes_needed": need_more, "volume_free_bytes": free,
            "fits_in_free_space": (need_more < free) if free is not None else None,
            "suggested_volume_bytes": int((total + others) * 1.5) if total else None,
            "estimate": "per-game size measured on a small sample; recheck after more games"}


def health() -> dict:
    """sync-health 'pbp' bölümü. Kapalıyken de disk kullanımı döner (plan §3: önce boyutu bilmemiz lazım)."""
    out: dict = {"enabled": enabled(), "limit": limit(), "running": is_running(), "disk": _disk()}
    try:
        from . import pbp_derive
        out["derived"] = pbp_derive.health()           # F0: türetilmiş tablolar (ham yedekleme kapalıyken de görünür)
    except Exception as exc:                            # noqa: BLE001
        out["derived"] = {"error": f"{type(exc).__name__}: {exc}"}
    d = pbp_dir()
    if not d.exists() or not (d / "_backfill.sqlite").exists():
        out["state"] = "idle" if enabled() else "disabled"
        out["paused"] = False
        return out
    store = _store()
    prog = store.read_progress()
    counts = store.counts()
    fetched = store.fetched_games()
    ver = store.verification_counts()
    games_ver = store.game_verification()
    out["paused"] = store.is_paused()
    out["fetched_games"] = fetched
    out["counts"] = counts
    # Mutabakat (2026-12-12 düzeltildi): önceki mismatch_pct payda olarak pbp+rotation birimlerini
    # ve 'empty' maçları da topluyordu → pbp %100 mismatch iken %50 görünüyordu.
    #   mismatch_pct          : MAÇ bazlı (herhangi bir tablosu tutmayan / doğrulanmış maç) — plan §5 hedefi
    #   mismatch_pct_by_table : tablo bazlı (mismatch / (verified+mismatch)); empty ve unverified payda dışı
    out["mismatch"] = sum(v["mismatch"] for v in ver.values())                      # birim sayısı (geri uyumluluk)
    out["mismatch_games"] = games_ver["mismatch_games"]
    out["verified_games"] = games_ver["verified_games"]
    out["mismatch_pct"] = games_ver["mismatch_pct"]
    out["mismatch_pct_by_table"] = {
        t: (round(100.0 * v["mismatch"] / (v["verified"] + v["mismatch"]), 2)
            if (v["verified"] + v["mismatch"]) else None) for t, v in ver.items()}
    out["verification"] = ver
    out["source_missing"] = store.source_missing_count()      # kaynağın eksik döndürdüğü maçlar (mismatch_pct dışı)
    out["source_missing_kinds"] = store.source_missing_kinds()   # team: takım verisi eksik · out: OUT zamanı hatalı
    if out["mismatch"]:
        out["mismatch_rules"] = store.mismatch_rule_counts()      # {tbl: {PTS: maç, FGA: maç, REB: maç, not5…}}
        out["mismatch_samples"] = store.mismatch_samples(limit=6)
    out["disk"].update(store.size_report())
    out["disk"]["projection"] = _projection(out["disk"], prog)
    out["revalidate"] = _reval_last
    auto = store.read_auto()
    out["auto_revalidate"] = auto.get("auto_revalidate")
    if auto.get("startup_error"):
        out["startup_error"] = auto["startup_error"]
    out["requeue"] = auto.get("requeue") or {"n": 0, "env_n": requeue_n() or None, "done_at": None}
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


@router.get("/mismatches")
def admin_mismatches(limit: int = Query(5, ge=1, le=20), table: str | None = Query(None, pattern="^(pbp|rotation)$"),
                     user=Depends(require_admin)):
    """Ayrıntısı kayıtlı mismatch maçları: hangi kural, hangi oyuncu, kutu skoru vs olaylar, ham alan özeti."""
    store = _store()
    return {"verification": store.verification_counts(), "game": store.game_verification(),
            "samples": store.mismatch_samples(limit=limit, tbl=table)}


@router.get("/game/{game_id}")
def admin_game(game_id: str, table: str = Query("pbp", pattern="^(pbp|rotation)$"),
               limit: int = Query(60, ge=1, le=400), user=Depends(require_admin)):
    """Diskte saklı bir maçın ham satırları (+ kutu skoru) — kural düzeltmesi için ham veriyi gözle görmek."""
    import json

    store = _store()
    season = store.game_season(game_id, table)
    if not season:
        return {"ok": False, "reason": "game not tracked"}
    col = "gameId" if table == "pbp" else "GAME_ID"
    df = store.read_table(season, table)
    rows = df[df[col].astype(str) == game_id] if not df.empty else df
    box = store.read_table(season, "gamelog_player")
    box = box[box["GAME_ID"].astype(str) == game_id] if not box.empty else box
    to_json = lambda f: json.loads(f.to_json(orient="records"))      # noqa: E731  (NaN→null, numpy→yerel)
    return {"ok": True, "season": season, "table": table, "rows_total": int(len(rows)),
            "columns": [str(c) for c in rows.columns], "rows": to_json(rows.head(limit)),
            "box": to_json(box.drop(columns=[c for c in ("SEASON_ID", "VIDEO_AVAILABLE") if c in box.columns]))}


def _run_revalidate(season, include_done, limit, tables) -> None:
    global _reval_last
    if not _lock.acquire(blocking=False):
        _reval_last = {"state": "busy", "reason": "backfill round running"}
        return
    started = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    _reval_last = {"state": "running", "started_at": started}
    try:
        from src.pbp import revalidate
        out = revalidate.revalidate(_store(), season=season, tables=tables, include_done=include_done,
                                    limit=limit, log=lambda m: print(f"[pbp] {m}", flush=True))
        _reval_last = {"state": "done", "started_at": started,
                       "finished_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **out}
    except Exception as exc:                            # noqa: BLE001
        print(f"[pbp] revalidate failed: {type(exc).__name__}: {exc}", flush=True)
        _reval_last = {"state": "error", "started_at": started, "error": f"{type(exc).__name__}: {exc}"}
    finally:
        _lock.release()


@router.post("/revalidate")
def admin_revalidate(season: str | None = None, all: bool = False, limit: int | None = Query(None, ge=1),
                     tables: str = "pbp,rotation", user=Depends(require_admin)):
    """Diskteki veriyi YENİDEN ÇEKMEDEN güncel kurallarla tekrar doğrular (mismatch→done / done→mismatch).
    Arka planda koşar; sonuç sync-health.pbp.revalidate'te. Geri doldurma turu koşarken reddedilir."""
    tbls = tuple(t for t in (x.strip() for x in tables.split(",")) if t in ("pbp", "rotation"))
    if not tbls:
        return {"ok": False, "reason": "tables must be pbp and/or rotation"}
    if _lock.locked():
        return {"ok": False, "reason": "backfill round or revalidate already running"}
    threading.Thread(target=_run_revalidate, args=(season, all, limit, tbls), name="pbp-revalidate",
                     daemon=True).start()
    print(f"ADMIN AUDIT: user {user['sub']} started PBP revalidate season={season} all={all}", flush=True)
    return {"ok": True, "started": True}


@router.post("/requeue-mismatch")
def admin_requeue(table: str = Query("pbp", pattern="^(pbp|rotation)$"), season: str | None = None,
                  status: str = Query("mismatch", pattern="^(mismatch|source_missing)$"),
                  limit: int | None = Query(None, ge=1), user=Depends(require_admin)):
    """Mismatch maçları yeniden ÇEKİLMEK üzere kuyruğa alır (veri değiştiyse; kural hatası için revalidate yeter).
    Sayaç 'çekilmiş maç' olduğundan PBP_BACKFILL_LIMIT bunları yeniden çekerken de tüketilir."""
    n = (_store().requeue(table, "empty", season, limit, note_prefix="source_missing") if status == "source_missing"
         else _store().requeue(table, "mismatch", season, limit))
    print(f"ADMIN AUDIT: user {user['sub']} requeued {n} {table} mismatch games", flush=True)
    return {"ok": True, "requeued": n, "next": "POST /api/admin/pbp/start (limit applies)"}


# ── F0: gerçek veriyle geliştirme için dışa aktarım + türetme ─────────────────

EXPORT_TABLES = "^(pbp|rotation|gamelog_player|gamelog_team)$"


@router.get("/export")
def admin_export(season: str = Query(..., pattern=r"^\d{4}-\d{2}$"), table: str = Query(..., pattern=EXPORT_TABLES),
                 user=Depends(require_admin)):
    """Ham tablonun bir sezonunu parquet olarak indirir (geliştirme: gerçek veriyle türetme kodu yazmak için).
    Maç başına en son kaynak kazanır (bekleyen parçalar dahil), yani diskte ne varsa o."""
    import io

    from fastapi import Response

    from .errors import api_error

    df = _store().read_table(season, table)
    if df.empty:
        raise api_error(404, "pbp.export_empty", "No data for this season/table")
    buf = io.BytesIO()
    df.to_parquet(buf, index=False, compression="zstd")
    return Response(buf.getvalue(), media_type="application/octet-stream",
                    headers={"Content-Disposition": f'attachment; filename="{season}__{table}.parquet"',
                             "X-Rows": str(len(df))})


@router.get("/export/derived")
def admin_export_derived(name: str = Query(..., pattern=r"^[A-Za-z0-9_\-]+$"), user=Depends(require_admin)):
    """Türetilmiş bir tabloyu (derived/{name}.parquet, ör. _all__elo_games) indirir."""
    from fastapi.responses import FileResponse

    from .errors import api_error
    from .pbp_derive import derived_dir

    p = derived_dir() / f"{name}.parquet"
    if not p.exists():
        raise api_error(404, "pbp.export_empty", "No data for this season/table")
    return FileResponse(p, media_type="application/octet-stream", filename=p.name)


@router.post("/derive")
def admin_derive(user=Depends(require_admin)):
    """Türetme turunu hemen başlatır (arka planda)."""
    from . import pbp_derive
    return {"started": pbp_derive.start_now()}
