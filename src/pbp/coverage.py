# -*- coding: utf-8 -*-
"""Sezon başına RAPM/F3 kapsamı: kaç maç neden dışarıda kaldı (pbp ve rotasyon doğrulama durumu), eleme sistematik mi.

RAPM yalnız HER İKİ tablosu 'done' olan maçları kullanır (derived._season_segments). Bu modül veri çekmeden (yalnız
_backfill.sqlite + varsa _all__games.parquet) şunu söyler: takvim maçı, ikisi de done olan, nedenine göre dışarıda kalanlar
(mismatch kuralı, source_missing, empty, hata), ay/takım/sezon-türü bazında dışarıda kalma oranı. CLI:
python -m src.pbp.coverage [--dir <pbp>] [--season 2003-04]"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))


def _reasons(status: str, note: str) -> list[str]:
    """Bir tablonun dışarıda kalma nedeni etiketleri (mismatch: kural adları; empty: source_missing/boş)."""
    if status == "mismatch":
        return [p.strip().split(":")[0] for p in (note or "").split(";") if p.strip()] or ["mismatch"]
    if status == "empty":
        return ["source_missing" if (note or "").startswith("source_missing") else "empty"]
    return [status]


def season_coverage(store, season: str, games: pd.DataFrame | None = None, top_teams: int = 5) -> dict:
    with store._conn() as c:
        rows = [dict(r) for r in c.execute(
            "SELECT game_id,tbl,status,note FROM pbp_backfill WHERE season=? AND tbl IN ('pbp','rotation')", (season,))]
    per: dict[str, dict] = {}
    for r in rows:
        per.setdefault(str(r["game_id"]).zfill(10), {})[r["tbl"]] = (r["status"], r["note"])
    sched = store.season_games()
    g = None
    if games is not None and len(games):
        g = games[games["SEASON"].astype(str) == season].copy() if "SEASON" in games.columns else games.copy()
        g["GAME_ID"] = g["GAME_ID"].astype(str).str.zfill(10)
    schedule_n = int(len(g)) if g is not None and len(g) else int(sched.get(season) or len(per))
    # Payda: türetilmiş maç tablosu (games_from_team_log) ev/deplasman eşleşmeyen maçı sessizce eler (ör. iki satırı da " vs. " olan tarafsız saha);
    # oysa o maç izleniyor ve kullanılabiliyor. Ham takım maç kaydındaki ayrık GAME_ID sayısı büyükse payda o olur; fark nedeni healthte görünür.
    extra_ids: list[str] = []
    try:
        tl = store.read_table(season, "gamelog_team", columns=["GAME_ID"])
        team_ids = set(tl["GAME_ID"].astype(str).str.zfill(10)) if len(tl) else set()
    except Exception:                                      # noqa: BLE001
        team_ids = set()
    frame_ids = set(g["GAME_ID"]) if g is not None and len(g) else set()
    if team_ids and len(team_ids) > schedule_n:
        extra_ids = sorted(team_ids - frame_ids) if frame_ids else []
        schedule_n = len(team_ids)
    from . import minutes_rule
    ac = minutes_rule.read_cache(Path(store.root) / "derived", season)
    accepted = set(ac["accepted_ids"]) if ac else set()           # dakika kuralıyla kabul edilen maçlar (tek nedeni dakika uyuşmazlığı)
    used, reason_games, by_pair = set(), {}, {}
    for gid, d in per.items():
        sp, sr = d.get("pbp", ("missing", "")), d.get("rotation", ("missing", ""))
        if sp[0] == "done" and sr[0] == "done":
            used.add(gid)
            continue
        if gid in accepted and sp[0] == "done":
            used.add(gid)
            continue
        key = f"pbp:{sp[0]}|rot:{sr[0]}"
        by_pair[key] = by_pair.get(key, 0) + 1
        why = set()
        for tbl, (st, nt) in (("pbp", sp), ("rotation", sr)):
            if st != "done":
                why.update(f"{tbl}:{x}" for x in _reasons(st, nt))
        for w in why:
            reason_games[w] = reason_games.get(w, 0) + 1
    out: dict = {"season": season, "schedule_games": schedule_n, "tracked_games": len(per), "used_games": len(used),
                 "used_pct_of_schedule": round(100.0 * len(used) / schedule_n, 1) if schedule_n else None,
                 "excluded_by_status": dict(sorted(by_pair.items(), key=lambda kv: -kv[1])),
                 "excluded_by_reason": dict(sorted(reason_games.items(), key=lambda kv: -kv[1])),
                 "not_tracked": max(0, schedule_n - len(per)),
                 "accepted_by_minutes_rule": len(accepted & set(per))}
    if extra_ids:
        out["schedule_source"] = "team_log"
        out["not_in_games_frame_n"] = len(extra_ids)
        out["not_in_games_frame"] = extra_ids[:10]
        out["not_in_games_frame_by_prefix"] = {k: sum(1 for x in extra_ids if x.startswith(k)) for k in sorted({x[:3] for x in extra_ids})}
    extra_used = sorted(used - team_ids) if team_ids else []
    if extra_used:                                         # izlenen ama ham takım kaydında olmayan maç: kapsam %100'ü aşmasın diye ayrıca bildirilir
        out["used_not_in_team_log_n"] = len(extra_used)
        out["used_not_in_team_log"] = extra_used[:10]
    if g is not None and len(g):
        g["used"] = g["GAME_ID"].isin(used)
        g["month"] = g["GAME_DATE"].astype(str).str[:7]
        for key, col in (("by_type", "SEASON_TYPE"), ("by_month", "month")):
            t = g.groupby(col)["used"].agg(["size", "mean"])
            out[key] = {str(k): {"games": int(v["size"]), "used_pct": round(100 * float(v["mean"]), 1)} for k, v in t.iterrows()}
        tm = pd.concat([g[["HOME", "used"]].rename(columns={"HOME": "team"}), g[["AWAY", "used"]].rename(columns={"AWAY": "team"})])
        tt = tm.groupby("team")["used"].agg(["size", "mean"]).sort_values("mean")
        out["worst_teams"] = {str(k): {"games": int(v["size"]), "used_pct": round(100 * float(v["mean"]), 1)} for k, v in tt.head(top_teams).iterrows()}
        out["team_used_pct_range"] = [round(100 * float(tt["mean"].min()), 1), round(100 * float(tt["mean"].max()), 1)] if len(tt) else None
        mo = [v["used_pct"] for v in out["by_month"].values() if v["games"] >= 20]
        out["month_used_pct_range"] = [min(mo), max(mo)] if mo else None
        # sistematik mi? aylar/takımlar arası dağılım geniş mi, yoksa eleme düzgün mü (rastgele)
        out["systematic"] = bool(out["month_used_pct_range"] and out["month_used_pct_range"][1] - out["month_used_pct_range"][0] > 25) \
            or bool(out["team_used_pct_range"] and out["team_used_pct_range"][1] - out["team_used_pct_range"][0] > 25)
    return out


def all_seasons(store, games: pd.DataFrame | None = None, seasons: list[str] | None = None) -> dict:
    with store._conn() as c:
        have = [r[0] for r in c.execute("SELECT DISTINCT season FROM pbp_backfill WHERE tbl IN ('pbp','rotation') ORDER BY season")]
    return {s: season_coverage(store, s, games) for s in (seasons or have)}


def to_markdown(cov: dict) -> str:
    L = ["# Sezon kapsamı (RAPM'e giren maç / takvim)", "", "| Sezon | takvim | giren | % | en büyük neden | en kötü ay % | takım %aralık |", "|---|--:|--:|--:|---|---|---|"]
    for s, c in cov.items():
        top = next(iter(c["excluded_by_reason"].items()), ("-", 0))
        mo = c.get("month_used_pct_range"); tm = c.get("team_used_pct_range")
        L.append(f"| {s} | {c['schedule_games']} | {c['used_games']} | {c['used_pct_of_schedule']} | {top[0]} ({top[1]}) | {mo[0] if mo else '-'} | {tm if tm else '-'} |")
    return "\n".join(L) + "\n"


def main(argv=None) -> int:
    from src.pbp import store as st
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=None)
    ap.add_argument("--season", default=None)
    a = ap.parse_args(argv)
    store = st.Store(a.dir)
    gp = Path(store.root) / "derived" / "_all__games.parquet"
    games = pd.read_parquet(gp) if gp.exists() else None
    cov = all_seasons(store, games, [a.season] if a.season else None)
    print(to_markdown(cov)); print(json.dumps(cov, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
