"""Admin "Content Studio": sosyal medya için tekrarlanan veri tabloları (dün gece, geçen hafta).

Yalnız MEVCUT veriyi okur: volume'daki günlük maç kaydı (api/content_sync.py yazar) + güncel sezon
player_scores (arketip rozeti). Dış istek yok, LLM çağrısı yok. Tablo hesabı src/content/tables.py (saf).

Uçlar (hepsi yalnız admin):
  GET  /api/admin/content/status            veri tazeliği, son oyun günü, saklı hafta anlık görüntüleri
  GET  /api/admin/content/last-night?date=  son oyun günü (ya da seçilen gün)
  GET  /api/admin/content/last-week?start=  Pazar→Cumartesi (varsayılan son tamamlanmış); saklı anlık görüntü varsa o
  POST /api/admin/content/refresh           günlük maç kaydı turunu hemen başlat

SÖZLEŞME — Fantasy sekmesi: `GET /api/admin/content/fantasy-week?week=…` Fantasy oturumunun (fantasy dalı).
Bu dosya o ucu TANIMLAMAZ; arayüz (ContentStudio.jsx) çağırır, 404 ise "henüz yok" der. Yanıt biçimi bu
modülün diğer uçlarıyla AYNI: {"week": ..., "weeks": [...], "tables": [{key,title,columns:[{key,label,align?}],rows,note?}]}.

Dosyalar (season_data.SEASON_DIR/content/):
  {sezon}__gamelog_player.parquet, {sezon}__gamelog_team.parquet   günlük yenilenir
  snapshots/last-week__{pazar}.json                                 her hafta bir kez saklanır (donmuş)
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query

from . import season_data
from .auth import require_admin

from src.content import tables as ct

router = APIRouter(prefix="/api/admin/content", tags=["admin"])

_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_SEASON_FILE = re.compile(r"^(\d{4}-\d{2})__gamelog_player\.parquet$")


def content_dir() -> Path:
    return season_data.SEASON_DIR / "content"


def snapshot_dir() -> Path:
    return content_dir() / "snapshots"


def latest_season() -> str | None:
    d = content_dir()
    found = sorted((m.group(1) for p in d.glob("*__gamelog_player.parquet") if (m := _SEASON_FILE.match(p.name))),
                   reverse=True) if d.is_dir() else []
    return found[0] if found else None


def _paths(season: str) -> tuple[Path, Path]:
    d = content_dir()
    return d / f"{season}__gamelog_player.parquet", d / f"{season}__gamelog_team.parquet"


@lru_cache(maxsize=2)
def _load_cached(season: str, pp: str, pm: float, tp: str, tm: float):
    return ct.prepare(pd.read_parquet(pp), pd.read_parquet(tp))


def load() -> tuple[pd.DataFrame, pd.DataFrame, str] | None:
    """(oyuncu, takım, sezon) — hazırlanmış (GMSC/DD/TD/sezon-yüksek dahil). Dosya (yol, mtime) anahtarında:
    sync yeni dosya yazınca kendiliğinden yeniden okunur."""
    season = latest_season()
    if not season:
        return None
    pp, tp = _paths(season)
    if not tp.exists():
        return None
    p, t = _load_cached(season, str(pp), pp.stat().st_mtime, str(tp), tp.stat().st_mtime)
    return p, t, season


def invalidate() -> None:
    _load_cached.cache_clear()
    arch_map.cache_clear()


@lru_cache(maxsize=2)
def _arch_cached(path: str, _mtime: float) -> dict:
    cols = ["PLAYER_ID", "primary_arch"]
    df = pd.read_parquet(path, columns=cols)
    return {int(r.PLAYER_ID): str(r.primary_arch) for r in df.itertuples() if isinstance(r.primary_arch, str) and r.primary_arch}


def arch_map() -> dict:
    """{PLAYER_ID: arketip} — güncel NBA sezonunun player_scores'undan (yoksa boş: rozet boş kalır, sayfa çalışır)."""
    try:
        p = season_data.season_file(season_data.current_season(), "player_scores")
        return _arch_cached(str(p), p.stat().st_mtime) if p.exists() else {}
    except Exception:                                   # noqa: BLE001
        return {}


arch_map.cache_clear = _arch_cached.cache_clear         # invalidate() için tek ad


# ── Hafta anlık görüntüleri ─────────────────────────────────────────────────

def _snap_path(start: str) -> Path:
    return snapshot_dir() / f"last-week__{start}.json"


def list_snapshots() -> list[str]:
    d = snapshot_dir()
    if not d.is_dir():
        return []
    return sorted((p.stem.split("__", 1)[1] for p in d.glob("last-week__*.json")), reverse=True)


def week_payload(start: str, live: bool = False) -> dict | None:
    """Hafta tabloları. Saklı anlık görüntü varsa o (donmuş), yoksa canlı hesap. Veri yoksa None."""
    start, end = ct.week_of(start)
    sp = _snap_path(start)
    if not live and sp.exists():
        try:
            return json.loads(sp.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass                                        # bozuk dosya → canlı hesaba düş
    loaded = load()
    if loaded is None:
        return None
    p, t, season = loaded
    out = ct.last_week(p, t, arch_map(), start=start, end=end)
    out["season"] = season
    out["snapshot"] = None
    return out


def write_week_snapshot(start: str, now: datetime | None = None) -> bool:
    """Haftayı donmuş olarak yazar (varsa dokunmaz). Veri/maç yoksa False."""
    start, _ = ct.week_of(start)
    sp = _snap_path(start)
    if sp.exists():
        return False
    payload = week_payload(start, live=True)
    if not payload or not payload.get("tables"):
        return False
    payload["snapshot"] = {"created_at": (now or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                           "frozen": True}
    sp.parent.mkdir(parents=True, exist_ok=True)
    tmp = sp.with_name(f".{sp.name}.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, sp)
    return True


def ensure_last_week_snapshot(now: datetime | None = None) -> str | None:
    """Son TAMAMLANMIŞ haftanın anlık görüntüsü yoksa üretir (Pazar sabahı ilk yenilemede, ya da kaçırıldıysa sonra)."""
    start, _ = ct.last_completed_week(ct.et_now(now).date())
    return start if write_week_snapshot(start, now) else None


# ── Uçlar ───────────────────────────────────────────────────────────────────

def _need_data() -> tuple[pd.DataFrame, pd.DataFrame, str]:
    loaded = load()
    if loaded is None:
        raise HTTPException(503, "No game log yet — the daily fetch has not run. Use Refresh on the Content tab.")
    return loaded


@router.get("/status")
def status(user=Depends(require_admin)):
    loaded = load()
    out: dict = {"season": None, "latest_date": None, "dates": 0, "fetched_at": None, "snapshots": list_snapshots(),
                 "default_week": ct.last_completed_week(ct.et_now().date())[0]}
    if loaded:
        p, _t, season = loaded
        pp, _ = _paths(season)
        out.update({"season": season, "latest_date": ct.available_dates(p)[0], "dates": int(p["GAME_DATE"].nunique()),
                    "fetched_at": datetime.fromtimestamp(pp.stat().st_mtime, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "arch_players": len(arch_map())})
    from . import content_sync
    out["job"] = content_sync.job_state()
    return out


@router.get("/last-night")
def last_night(date: str | None = Query(None), user=Depends(require_admin)):
    if date is not None and not _DATE.match(date):
        raise HTTPException(422, "date must be YYYY-MM-DD")
    p, t, season = _need_data()
    out = ct.last_night(p, t, arch_map(), day=date)
    out["season"] = season
    return out


@router.get("/last-week")
def last_week(start: str | None = Query(None), live: bool = False, user=Depends(require_admin)):
    if start is not None and not _DATE.match(start):
        raise HTTPException(422, "start must be YYYY-MM-DD")
    _need_data()
    default = ct.last_completed_week(ct.et_now().date())[0]
    out = week_payload(start or default, live=live)
    if out is None:
        raise HTTPException(503, "No game log yet")
    out["default_start"] = default
    out["weeks"] = sorted(set(list_snapshots()) | {default}, reverse=True)
    return out


@router.post("/refresh")
def refresh_now(user=Depends(require_admin)):
    from . import content_sync
    if content_sync.nba_season_sync.is_running():
        return {"ok": False, "reason": "another season job is running; try again in a few minutes"}
    if not content_sync.start_now():
        return {"ok": False, "reason": "already running"}
    return {"ok": True, "started": True}
