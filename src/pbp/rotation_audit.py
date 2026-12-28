# -*- coding: utf-8 -*-
"""Rotasyon DAKİKA kuralı (|rotasyon − kutu| > 1 dk) neden maç eliyor? Ağ yok, yalnız diskteki ham parçalar + _backfill.sqlite.

Sezon başına, 'min' kuralıyla mismatch maçları ile temiz (done) maçların örneğini karşılaştırır:
  * sapan oyuncu sayısı / fark büyüklüğü (p50/p90/max) ve yönü, takım toplam dakikası (rotasyon/kutu), her an 5 kişi mi,
  * sapma tek takımda / ayda mı, 10 örnek (kutu/rotasyon),
  * BAĞIMSIZ HAKEM: pbp olayını yapan oyuncu o an rotasyona göre sahada mı (tolerans OFF_TOL_TENTHS). Sapan ve sapmayan maçlarda kıyas.
Kural BU MODÜLDE DEĞİŞMEZ ve tolerans büyütülmez; yalnız ölçer. Çıktı: derived/_rotation_audit.json (sezon başına, sürümlü)."""
from __future__ import annotations

import json
import random
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

AUDIT_VERSION = "1"
AUDIT_FILE = "_rotation_audit.json"
OFF_TOL_TENTHS = 10            # olay zamanı sahada-süre sınırından en çok 1 sn dışarıda olabilir (değişiklik anı belirsizliği)
EVENT_TYPES = ("Made Shot", "Missed Shot", "Free Throw", "Rebound", "Turnover", "Foul")
MIN_TOL = 1.0                  # validate.MINUTES_TOLERANCE ile aynı (burada yalnız raporlamak için; değiştirilmez)


def _q(a, qs=(50, 90)):
    a = np.asarray(a, float)
    if not len(a):
        return {f"p{q}": None for q in qs} | {"max": None}
    return {f"p{q}": round(float(np.percentile(a, q)), 2) for q in qs} | {"max": round(float(a.max()), 2)}


def audit_game(rot: pd.DataFrame, box: pd.DataFrame | None, pbp: pd.DataFrame | None) -> dict:
    """Tek maçın ölçümleri (rot: rotasyon satırları, box: gamelog_player, pbp: olaylar)."""
    from .derive import lineup_stints, merge_overlaps, player_minutes
    from . import common
    rm = merge_overlaps(rot).dropna(subset=["IN_TIME_REAL", "OUT_TIME_REAL"])
    pm = player_minutes(rot).set_index("PERSON_ID")["MIN"]
    out: dict = {"devs": [], "teams_dev": [], "ratio": {}, "not5_share": 0.0, "events": 0, "off_court": 0, "not_in_rot": 0}
    if box is not None and len(box) and "MIN" in box.columns:
        b = pd.to_numeric(box.set_index("PLAYER_ID")["MIN"], errors="coerce").dropna()
        both = pm.reindex(b.index).dropna()
        d = (both - b.reindex(both.index))
        team_of = box.drop_duplicates("PLAYER_ID").set_index("PLAYER_ID")["TEAM_ID"] if "TEAM_ID" in box.columns else None
        dev = d[d.abs() > MIN_TOL]
        out["devs"] = [round(float(x), 2) for x in dev.values]
        out["n_in_box_not_rot"] = int((~b[b > 0].index.isin(pm.index)).sum())
        if team_of is not None and len(dev):
            out["teams_dev"] = sorted({int(team_of[p]) for p in dev.index if p in team_of.index})
            out["examples"] = [{"player_id": int(p), "box": round(float(b[p]), 1), "rotation": round(float(pm[p]), 1)} for p in dev.abs().sort_values(ascending=False).index[:3]]
        if "TEAM_ID" in box.columns:
            bt = box.assign(_m=pd.to_numeric(box["MIN"], errors="coerce")).groupby("TEAM_ID")["_m"].sum()
            rt = (rm["OUT_TIME_REAL"] - rm["IN_TIME_REAL"]).clip(lower=0).groupby(rm["TEAM_ID"]).sum() / 600.0
            out["ratio"] = {str(int(t)): round(float(rt.get(t, 0.0) / v), 3) for t, v in bt.items() if v > 0}
            out["box_team_min"] = {str(int(t)): round(float(v), 1) for t, v in bt.items()}
    st = lineup_stints(rot)
    if len(st):
        dur = (st["END"] - st["START"]).clip(lower=0)
        out["not5_share"] = round(float(dur[st["N_ON_COURT"] != 5].sum() / max(float(dur.sum()), 1.0)), 4)
    if pbp is not None and len(pbp):
        p = pbp[pbp["actionType"].isin(EVENT_TYPES)].copy()
        p["pid"] = pd.to_numeric(p["personId"], errors="coerce").fillna(0).astype(int)
        p = p[p["pid"] > 0]
        p["_c"] = p["clock"].map(common.parse_clock)
        p["period"] = pd.to_numeric(p["period"], errors="coerce")
        p = p.dropna(subset=["_c", "period"])
        if len(p):
            t = np.array([common.seconds_elapsed(int(a), c) * 10.0 for a, c in zip(p["period"], p["_c"])])
            iv = {int(k): (g["IN_TIME_REAL"].to_numpy(float), g["OUT_TIME_REAL"].to_numpy(float)) for k, g in rm.groupby("PERSON_ID")}
            off = nin = 0
            for pid, tt in zip(p["pid"].to_numpy(), t):
                v = iv.get(int(pid))
                if v is None:
                    nin += 1
                elif not ((v[0] - OFF_TOL_TENTHS <= tt) & (tt <= v[1] + OFF_TOL_TENTHS)).any():
                    off += 1
            out["events"], out["off_court"], out["not_in_rot"] = int(len(p)), off, nin
    return out


def _summarize(rows: list[dict], teams_by_game: dict, month_by_game: dict) -> dict:
    if not rows:
        return {"games": 0}
    devs = [abs(x) for r in rows for x in r["devs"]]
    sgn = [x for r in rows for x in r["devs"]]
    per_game = [len(r["devs"]) for r in rows]
    ratios = [v for r in rows for v in r["ratio"].values()]
    ev = sum(r["events"] for r in rows)
    res = {"games": len(rows), "games_with_dev": int(sum(1 for n in per_game if n)), "dev_players_per_game": _q(per_game, (50, 90)),
           "abs_diff_min": _q(devs), "rotation_longer_than_box_share": round(float(np.mean([x > 0 for x in sgn])), 3) if sgn else None,
           "team_total_rot_over_box": _q(ratios, (10, 50, 90)), "games_with_not5_time": int(sum(1 for r in rows if r["not5_share"] > 0)),
           "not5_time_share_mean": round(float(np.mean([r["not5_share"] for r in rows])), 4),
           "events": ev, "off_court_pct": round(100.0 * sum(r["off_court"] for r in rows) / ev, 2) if ev else None,
           "not_in_rotation_pct": round(100.0 * sum(r["not_in_rot"] for r in rows) / ev, 2) if ev else None,
           "games_one_team_only": int(sum(1 for r in rows if len(r["teams_dev"]) == 1)), "games_both_teams": int(sum(1 for r in rows if len(r["teams_dev"]) >= 2))}
    mo: dict[str, int] = {}
    for gid, r in zip(teams_by_game, rows):
        if r["devs"]:
            m = month_by_game.get(gid, "?")
            mo[m] = mo.get(m, 0) + 1
    res["deviating_games_by_month"] = dict(sorted(mo.items()))
    tc: dict[int, int] = {}
    for r in rows:
        for t in r["teams_dev"]:
            tc[t] = tc.get(t, 0) + 1
    res["deviating_teams_top"] = {str(k): v for k, v in sorted(tc.items(), key=lambda kv: -kv[1])[:6]}
    res["examples"] = [dict(game_id=gid, **e) for gid, r in zip(teams_by_game, rows) for e in r.get("examples", [])[:1]][:10]
    return res


def audit_season(store, season: str, games: pd.DataFrame | None = None, *, cap: int = 120, seed: int = 7,
                 deadline: float | None = None) -> dict:
    with store._conn() as c:
        bad = [str(r[0]).zfill(10) for r in c.execute(
            "SELECT game_id FROM pbp_backfill WHERE season=? AND tbl='rotation' AND status='mismatch' AND (note LIKE 'min:%' OR note LIKE '%;%min:%' OR note LIKE '% min:%')", (season,))]
        okr = {str(r[0]).zfill(10) for r in c.execute("SELECT game_id FROM pbp_backfill WHERE season=? AND tbl='rotation' AND status='done'", (season,))}
    rng = random.Random(seed)
    bad_s = sorted(bad); rng.shuffle(bad_s); bad_s = bad_s[:cap]
    ok_s = sorted(okr); rng.shuffle(ok_s); ok_s = ok_s[:cap]
    want = set(bad_s) | set(ok_s)
    rot = store.read_table(season, "rotation")
    if rot.empty:
        return {"season": season, "state": "no_rotation"}
    rot = rot.assign(GAME_ID=rot["GAME_ID"].astype(str).str.zfill(10))
    rot = rot[rot["GAME_ID"].isin(want)]
    box = store.read_table(season, "gamelog_player")
    box = box.assign(GAME_ID=box["GAME_ID"].astype(str).str.zfill(10)) if len(box) else box
    pb = store.read_table(season, "pbp", columns=["actionNumber", "clock", "period", "actionType", "personId"])
    if len(pb):
        pb = pb.assign(gameId=pb["gameId"].astype(str).str.zfill(10))
        pb = pb[pb["gameId"].isin(want)]
    rg = {g: d for g, d in rot.groupby("GAME_ID")}
    bg = {g: d for g, d in box.groupby("GAME_ID")} if len(box) else {}
    pg = {g: d for g, d in pb.groupby("gameId")} if len(pb) else {}
    month = {}
    if games is not None and len(games):
        month = dict(zip(games["GAME_ID"].astype(str).str.zfill(10), games["GAME_DATE"].astype(str).str[:7]))
    res: dict = {"season": season, "version": AUDIT_VERSION, "min_mismatch_games_total": len(bad), "sampled": {"mismatch": len(bad_s), "ok": len(ok_s)},
                 "off_tol_tenths": OFF_TOL_TENTHS, "state": "ok"}
    for name, ids in (("min_mismatch", bad_s), ("ok", ok_s)):
        rows, used = [], []
        for g in ids:
            if g not in rg:
                continue
            if deadline is not None and time.time() > deadline:
                res["state"] = "partial"
                break
            rows.append(audit_game(rg[g], bg.get(g), pg.get(g))); used.append(g)
        res[name] = _summarize(rows, used, month)
    a, b = res.get("min_mismatch", {}), res.get("ok", {})
    if a.get("off_court_pct") is not None and b.get("off_court_pct") is not None:
        # gösterge (karar değil): sapan maçlarda sahada-olmayan olay oranı ve 5-kişi ihlali temizlerle kıyaslanabilir mi
        res["indicator"] = {"off_court_gap_pp": round(a["off_court_pct"] - b["off_court_pct"], 2),
                            "not5_games_pct_mismatch": round(100.0 * a["games_with_not5_time"] / max(a["games"], 1), 1),
                            "not5_games_pct_ok": round(100.0 * b["games_with_not5_time"] / max(b["games"], 1), 1)}
    return res


def _candidates(store, max_seasons: int = 3) -> list[str]:
    with store._conn() as c:
        cnt = [(r[0], r[1]) for r in c.execute("SELECT season, COUNT(*) FROM pbp_backfill WHERE tbl='rotation' AND status='mismatch' GROUP BY season ORDER BY 2 DESC")]
    return [s for s, n in cnt if n >= 50][:max_seasons * 3]


def pending(pbp_dir) -> bool:
    """Ölçülecek (min-mismatch'i en çok) sezon var ve sürümlü kaydı yok mu?"""
    from . import derived
    from .store import Store
    cur = derived._read_json(derived.derived_dir(pbp_dir) / AUDIT_FILE) or {}
    return any((cur.get(s) or {}).get("version") != AUDIT_VERSION for s in _candidates(Store(pbp_dir))[:3])


def run(pbp_dir, seasons: list[str] | None = None, budget_s: float = 600.0, max_seasons: int = 3) -> dict:
    from . import derived
    from .store import Store
    store = Store(pbp_dir)
    outd = derived.derived_dir(pbp_dir)
    path = outd / AUDIT_FILE
    cur = derived._read_json(path) or {}
    if seasons is None:                                    # min-mismatch'i en çok sezonlar, henüz ölçülmemiş olanlar önce
        seasons = _candidates(store, max_seasons)
    todo = [s for s in seasons if (cur.get(s) or {}).get("version") != AUDIT_VERSION or (cur.get(s) or {}).get("state") != "ok"][:max_seasons]
    gm = derived._read_games(outd)
    t0 = time.time()
    for s in todo:
        left = budget_s - (time.time() - t0)
        if left <= 5:
            break
        cur[s] = audit_season(store, s, gm, deadline=time.time() + left)
        derived._write_json(cur, path)
    return {"audited": [s for s in todo if s in cur], "total": len(cur)}


def summary(pbp_dir) -> dict:
    """sync-health için kısa özet (ölçülen sezonlar)."""
    from . import derived
    cur = derived._read_json(derived.derived_dir(pbp_dir) / AUDIT_FILE) or {}
    out = {}
    for s, r in sorted(cur.items()):
        a, b = r.get("min_mismatch") or {}, r.get("ok") or {}
        out[s] = {"state": r.get("state"), "total_min_mismatch": r.get("min_mismatch_games_total"), "sampled": r.get("sampled"),
                  "mismatch": {k: a.get(k) for k in ("games", "dev_players_per_game", "abs_diff_min", "rotation_longer_than_box_share", "team_total_rot_over_box",
                                                    "games_with_not5_time", "off_court_pct", "not_in_rotation_pct", "games_one_team_only", "games_both_teams",
                                                    "deviating_games_by_month", "deviating_teams_top", "examples")},
                  "ok": {k: b.get(k) for k in ("games", "off_court_pct", "not_in_rotation_pct", "games_with_not5_time", "team_total_rot_over_box")},
                  "indicator": r.get("indicator")}
    return out


def main(argv=None) -> int:
    import argparse
    from .store import pbp_dir
    ap = argparse.ArgumentParser(); ap.add_argument("--dir", default=None); ap.add_argument("--season", action="append"); ap.add_argument("--budget", type=float, default=600.0)
    a = ap.parse_args(argv)
    print(json.dumps(run(a.dir or pbp_dir(), a.season, a.budget), ensure_ascii=False))
    print(json.dumps(summary(a.dir or pbp_dir()), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
