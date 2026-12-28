# -*- coding: utf-8 -*-
"""Admin Content Studio — Fantasy "geçen hafta" tablosu (Pazartesi sosyal medya paylaşımı). LLM çağrısı YOK.

  GET /api/admin/content/fantasy-week?week=YYYY-Www[&refresh=1]   (yalnız admin; week yoksa son tamamlanmış fantezi haftası)
  GET /api/admin/content/fantasy-week/weeks                         seçilebilir haftalar (tamamlanmış + anlık görüntü var mı)

Hesap src/fantasy/week_table.py (maç bazlı gamelog: data/{season}__player_gamelogs.parquet — sunucuda api/fantasy_live.py saatte bir
günceller). Her PAZARTESİ (ET) sunucu son tamamlanmış haftanın anlık görüntüsünü DB'ye yazar (fantasy_week_snapshots); tamamlanmış hafta
bir kez hesaplanıp saklanır (`refresh=1` yeniden hesaplar). Tamamlanmamış hafta saklanmaz, her seferinde canlı hesaplanır (`completed:false`).
Kapatmak: FANTASY_WEEK_SNAPSHOTS=0 (yalnız bu iş) ya da RANKIT_BACKGROUND_JOBS=0.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import sys
import threading
import time
from pathlib import Path
from typing import Optional

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.fantasy import week_table as wt  # noqa: E402

from .auth import require_admin  # noqa: E402
from .db import get_conn  # noqa: E402
from .rankit_live_sync import background_jobs_enabled  # noqa: E402

SEASON = "2026-27"
DATA_DIR = ROOT / "data"
SNAPSHOT_HOUR_ET = 8          # Pazartesi bu saatten (ET) sonra
router = APIRouter(prefix="/api/admin/content", tags=["Admin content"])


def _read(name: str) -> pd.DataFrame | None:
    p = DATA_DIR / f"{SEASON}__{name}.parquet"
    return pd.read_parquet(p) if p.exists() else None


def _inputs():
    weeks, gl = _read("fantasy_weeks"), _read("player_gamelogs")
    if weeks is None:
        raise HTTPException(503, "Fantasy calendar is not available")
    if gl is None or gl.empty:
        raise HTTPException(404, "No game logs yet for this season")
    return gl, _read("fantasy_projections"), weeks, _read("fantasy_team_weeks")


def _owned_change() -> dict | None:
    """Yahoo bağlı ligler varsa gerçek percent_owned değişimi (waiver yükselenleri); yoksa/hata → None (üretim proxy'sine düşer)."""
    try:
        from .fantasy_yahoo import global_owned_change
        with get_conn() as conn:
            return global_owned_change(conn, 7) or None
    except Exception:  # noqa: BLE001
        return None


def compute(label: Optional[str], today: dt.date | None = None) -> dict:
    gl, proj, weeks, tw = _inputs()
    try:
        return wt.build_week_table(gl, proj, weeks, tw, label, today, owned_change=_owned_change())
    except ValueError as e:
        raise HTTPException(422, str(e))
    except LookupError as e:
        raise HTTPException(404, str(e))


def _stored(label: str) -> dict | None:
    with get_conn() as conn:
        r = conn.execute("SELECT payload FROM fantasy_week_snapshots WHERE season=? AND week_label=?", (SEASON, label)).fetchone()
    return json.loads(r["payload"]) if r else None


def _store(table: dict, replace: bool = False) -> None:
    with get_conn() as conn:
        conn.execute(f"INSERT OR {'REPLACE' if replace else 'IGNORE'} INTO fantasy_week_snapshots (week_label, season, payload, generated_at) VALUES (?,?,?,?)",
                     (table["week"], SEASON, json.dumps(table, ensure_ascii=False), table["generated_at"]))
        conn.commit()


def get_table(label: Optional[str] = None, refresh: bool = False, today: dt.date | None = None) -> dict:
    if label:
        try:
            wt.parse_week_label(label)
        except ValueError as e:
            raise HTTPException(422, str(e))
    weeks = _read("fantasy_weeks")
    if weeks is not None and not refresh:
        try:
            w = wt.resolve_week(weeks, label, today)
            if w["completed"]:
                hit = _stored(w["label"])
                if hit:
                    return {**hit, "snapshot": True}
        except LookupError as e:
            raise HTTPException(404, str(e))
        except ValueError as e:
            raise HTTPException(422, str(e))
    t = compute(label, today)
    if t["completed"]:
        _store(t, replace=refresh)
    return {**t, "snapshot": False}


@router.get("/fantasy-week")
def fantasy_week(week: Optional[str] = Query(None, description="ISO week YYYY-Www (Mon→Sun ET); default = last completed fantasy week"),
                 refresh: bool = False, _admin=Depends(require_admin)):
    return get_table(week, refresh)


@router.get("/fantasy-week/weeks")
def fantasy_weeks(_admin=Depends(require_admin)):
    weeks = _read("fantasy_weeks")
    if weeks is None:
        raise HTTPException(503, "Fantasy calendar is not available")
    today = dt.datetime.now(wt.ET).date()
    with get_conn() as conn:
        have = {r["week_label"] for r in conn.execute("SELECT week_label FROM fantasy_week_snapshots WHERE season=?", (SEASON,)).fetchall()}
    rows = [{"week": w["label"], "week_no": w["week_no"], "start": str(w["start"]), "end": str(w["end"]), "completed": w["end"] < today,
             "snapshot": w["label"] in have} for w in wt.week_rows(weeks) if w["start"] <= today]
    return {"season": SEASON, "weeks": rows[::-1]}


# ── Pazartesi otomatik anlık görüntü ────────────────────────────────────────

def snapshot_tick(now: dt.datetime | None = None) -> str | None:
    """Son tamamlanmış hafta için anlık görüntü yoksa ve zamanı geldiyse üret. Üretilen hafta etiketini ya da None döner."""
    now = (now or dt.datetime.now(wt.ET)).astimezone(wt.ET)
    weeks = _read("fantasy_weeks")
    if weeks is None:
        return None
    try:
        w = wt.resolve_week(weeks, None, now.date())
    except LookupError:
        return None
    due = dt.datetime.combine(w["end"] + dt.timedelta(days=1), dt.time(SNAPSHOT_HOUR_ET), tzinfo=wt.ET)     # Pazar sonrası Pazartesi 08:00 ET
    if now < due or _stored(w["label"]):
        return None
    gl = _read("player_gamelogs")
    if gl is None or gl.empty or pd.to_datetime(gl["GAME_DATE"]).dt.date.max() < w["end"] - dt.timedelta(days=1):
        return None                                   # loglar henüz haftanın sonuna ulaşmadı → sonraki tur
    try:
        t = compute(w["label"], now.date())
    except HTTPException:
        return None
    _store(t)
    return t["week"]


def _worker() -> None:
    time.sleep(90)
    while True:
        try:
            got = snapshot_tick()
            if got:
                print(f"[fantasy-week] snapshot {got}", flush=True)
        except Exception as exc:  # noqa: BLE001 — iş parçacığı asla ölmesin
            print(f"[fantasy-week] failed: {exc}", flush=True)
        time.sleep(1800)


def start_fantasy_week_snapshots() -> None:
    if not (background_jobs_enabled() and os.environ.get("FANTASY_WEEK_SNAPSHOTS", "1") != "0"):
        return
    threading.Thread(target=_worker, name="fantasy-week-snapshots", daemon=True).start()
