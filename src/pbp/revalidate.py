# -*- coding: utf-8 -*-
"""Yeniden doğrulama: diskteki olay/rotasyon verisini, YENİDEN ÇEKMEDEN, güncel kurallarla kontrol eder.

Neden: mutabakat kuralı yanlışsa (ör. pointsTotal varsayımı) maçlar 'mismatch' damgası yer
ama ham veri diskte sağlamdır (mismatch maç da kaydedilir). Kural düzelince 39 bin maçı
stats.nba.com'dan tekrar çekmek yerine bu araç parquet'i okuyup durumu günceller:
mismatch→done (artık tutuyor) ya da done→mismatch (yeni kural daha sıkı).
Ağ isteği YOKTUR; yalnız sqlite durumu değişir, parquet'e dokunulmaz.

CLI:  python -m src.pbp.revalidate [--season 2026-27] [--tables pbp,rotation] [--all] [--limit N]
API:  POST /api/admin/pbp/revalidate  (api/pbp_sync.py)
"""
from __future__ import annotations

import argparse
import sys

import pandas as pd

from . import store as st
from . import validate

GAME_COL = {"pbp": "gameId", "rotation": "GAME_ID"}


def _seasons(store: st.Store, season: str | None, tables, statuses) -> list[str]:
    if season:
        return [season]
    found = set()
    for t in tables:
        for s in statuses:
            found.update(sn for sn, _ in store.games_with_status(s, t))
    return sorted(found, reverse=True)


def revalidate(store: st.Store, *, season: str | None = None, tables=st.GAME_TABLES,
               include_done: bool = False, limit: int | None = None, log=print) -> dict:
    """Dönüş: {checked, to_done, to_mismatch, unchanged, missing_data, by_table, seasons}."""
    statuses = ("mismatch", "done") if include_done else ("mismatch",)
    out = {"checked": 0, "to_done": 0, "to_mismatch": 0, "unchanged": 0, "missing_data": 0,
           "by_table": {}, "seasons": []}
    budget_left = limit
    for sn in _seasons(store, season, tables, statuses):
        box = store.read_table(sn, "gamelog_player")
        box_by_game = {str(g): d for g, d in box.groupby("GAME_ID")} if not box.empty else {}
        touched = False
        for tbl in tables:
            wanted = {gid for status in statuses for s2, gid in store.games_with_status(status, tbl, sn)}
            if not wanted:
                continue
            df = store.read_table(sn, tbl)
            if df.empty:
                out["missing_data"] += len(wanted)
                continue
            col = GAME_COL[tbl]
            df = df.assign(**{col: df[col].astype(str)})
            by_game = {g: d for g, d in df[df[col].isin(wanted)].groupby(col, observed=True)}
            status_now = store.status_map(sn, tbl)
            marks, pending = [], 0
            had_detail = store.games_with_detail(tbl)
            stats = out["by_table"].setdefault(tbl, {"checked": 0, "to_done": 0, "to_mismatch": 0, "unchanged": 0})
            for gid in sorted(wanted):
                if budget_left is not None and budget_left <= 0:
                    break
                g = by_game.get(gid)
                if g is None or g.empty:
                    out["missing_data"] += 1
                    continue
                box_g = box_by_game.get(gid)
                check = (validate.reconcile_pbp(g, box_g) if tbl == "pbp" else validate.check_rotation(g, box_g))
                new = validate.status_of(check)
                detail = ""
                # Ayrıntısı zaten dolu mismatch maçlar yeni kuralla YENİLENİR (bütçeden sayılmaz); yeni ayrıntı bütçeyle sınırlı
                if not check.ok and (gid in had_detail or store.detail_budget() - pending > 0):
                    detail = check.detail_json()
                    pending += 1 if (detail and gid not in had_detail) else 0
                old = status_now[gid]["status"] if gid in status_now else None
                out["checked"] += 1
                stats["checked"] += 1
                if budget_left is not None:
                    budget_left -= 1
                if new == old:
                    out["unchanged"] += 1
                    stats["unchanged"] += 1
                    if not (new in ("mismatch", "empty") and detail):
                        continue                       # değişiklik yok; yalnız yeni ayrıntı varsa satır yazılır
                else:
                    key = {"done": "to_done", "empty": "to_source_missing"}.get(new, "to_mismatch")
                    out[key] = out.get(key, 0) + 1
                    stats[key] = stats.get(key, 0) + 1
                marks.append({"game_id": gid, "status": new, "note": check.note(), "detail": detail})
            store.mark_many(sn, tbl, marks)
            touched = touched or bool(marks)
        if touched or out["checked"]:
            out["seasons"].append(sn)
        if budget_left is not None and budget_left <= 0:
            break
    log(f"[revalidate] {out}")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Re-run reconciliation on stored PBP/rotation data (no network)")
    ap.add_argument("--dir", help="PBP directory (default: $PBP_DIR or data/pbp)")
    ap.add_argument("--season", help="only this season, e.g. 2026-27")
    ap.add_argument("--tables", default="pbp,rotation")
    ap.add_argument("--all", action="store_true", help="also re-check games currently marked done")
    ap.add_argument("--limit", type=int, help="check at most N games")
    a = ap.parse_args(argv)
    tables = tuple(t.strip() for t in a.tables.split(",") if t.strip())
    bad = [t for t in tables if t not in st.GAME_TABLES]
    if bad:
        ap.error(f"tables must be among {st.GAME_TABLES}, got {bad}")
    store = st.Store(a.dir)
    out = revalidate(store, season=a.season, tables=tables, include_done=a.all, limit=a.limit)
    return 0 if out["missing_data"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
