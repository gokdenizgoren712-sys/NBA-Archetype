# -*- coding: utf-8 -*-
"""Rotasyon dakika kuralı çalışması v2 (ÖLÇER, KURALI DEĞİŞTİRMEZ; RULES_VERSION'a dokunmaz).

1. Pozitif kontrol: hakem (pbp olayını yapan sahada mı) 30/60/120 sn kaymayı ve stint takasını yakalıyor mu?
   + Bağımsızlık testi: rotasyon giriş/çıkışları pbp 'Substitution' olaylarıyla örtüşüyor mu (yüksek örtüşme = rotasyon büyük ölçüde pbp'den
   türemiş, hakem BAĞIMSIZ DEĞİL; açıkça yazılır).
2. not_in_rotation dökümü: olayı yapan kim (takım kimliği, kutuda dk>0, kutuda 0 dk, kutuda yok) ve olay türü; sapan vs temiz.
3. Kutu yuvarlaması: sezon başına tam sayı dakika payı; pbp'de olayı olup kutuda 0 dk/yok olan oyuncular (kutunun pbp ile sınanabilen ucu).
4. Kural önerisi SİMÜLASYONU (uygulanmaz): 5 kişi hep tam + takım toplam oranı ∈ [0.99, 1.01] + sahada-değil olay yok + en büyük |fark| ≤ 2.5 dk.
   min-mismatch maçların kaçı kabul edilirdi (sezon başına; tüm sezonlar).
5. Duyarlılık: kabul edilecek maçlar eklenirse RAPM (aynı prior, aynı fit) eski/yeni sıra korelasyonu ve en çok oynayan 10 oyuncu.
Sonuç: derived/_rotation_study.json (sürümlü); sync-health pbp.derived.rotation_study."""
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

STUDY_VERSION = "1"
STUDY_FILE = "_rotation_study.json"
SHIFTS_SEC = (30, 60, 120)
ACCEPT = {"ratio_lo": 0.99, "ratio_hi": 1.01, "max_diff_min": 2.5}
EV_COLS = ["actionNumber", "clock", "period", "actionType", "subType", "teamId", "personId"]
SENS_SEASONS = ("2003-04", "2004-05", "2005-06", "2006-07")


def _events(pbp_g: pd.DataFrame) -> pd.DataFrame:
    from . import common
    p = pbp_g.copy()
    p["pid"] = pd.to_numeric(p["personId"], errors="coerce").fillna(0).astype(int)
    p["_c"] = p["clock"].map(common.parse_clock)
    p["period"] = pd.to_numeric(p["period"], errors="coerce")
    p = p.dropna(subset=["_c", "period"])
    p["t"] = [common.seconds_elapsed(int(a), c) * 10.0 for a, c in zip(p["period"], p["_c"])]
    return p


def _intervals(rm: pd.DataFrame) -> dict:
    return {int(k): (g["IN_TIME_REAL"].to_numpy(float), g["OUT_TIME_REAL"].to_numpy(float)) for k, g in rm.groupby("PERSON_ID")}


def off_court(iv: dict, ev: pd.DataFrame, types, tol: float = 10.0) -> tuple[int, int, int]:
    """(olay, sahada-değil, rotasyonda-yok) — yalnız personId>0 ve verilen olay türleri."""
    e = ev[ev["actionType"].isin(types) & (ev["pid"] > 0)]
    off = nin = 0
    for pid, tt in zip(e["pid"].to_numpy(), e["t"].to_numpy()):
        v = iv.get(int(pid))
        if v is None:
            nin += 1
        elif not ((v[0] - tol <= tt) & (tt <= v[1] + tol)).any():
            off += 1
    return int(len(e)), off, nin


def sub_overlap(rm: pd.DataFrame, ev: pd.DataFrame, tol: float = 30.0) -> dict:
    """Rotasyon IN/OUT zamanlarının (maç başı/sonu hariç) pbp Substitution olayıyla (aynı oyuncu, ±tol 1/10 sn) örtüşme payı."""
    s = ev[ev["actionType"] == "Substitution"]
    by = {int(k): g["t"].to_numpy(float) for k, g in s.groupby("pid")}
    end = float(rm["OUT_TIME_REAL"].max()) if len(rm) else 0.0
    hit = tot = 0
    for r in rm.itertuples():
        for tm in (r.IN_TIME_REAL, r.OUT_TIME_REAL):
            if tm <= 5 or tm >= end - 5:
                continue
            tot += 1
            a = by.get(int(r.PERSON_ID))
            if a is not None and (np.abs(a - tm) <= tol).any():
                hit += 1
    return {"transitions": tot, "matched": hit}


def perturb(rm: pd.DataFrame, kind: str, sec: int, rng: random.Random) -> pd.DataFrame:
    r = rm.copy()
    tm = r.groupby("PERSON_ID")["OUT_TIME_REAL"].sum()
    pid = rng.choice(list(tm[tm > 6000].index) or list(tm.index))
    if kind == "shift":                                     # bir oyuncunun TÜM giriş/çıkışları sec saniye geç
        m = r["PERSON_ID"] == pid
        d = sec * 10.0
        r.loc[m, "IN_TIME_REAL"] += d; r.loc[m, "OUT_TIME_REAL"] += d
    else:                                                   # aynı takımdan iki oyuncunun TEK stint'ini takas et
        team = r.loc[r["PERSON_ID"] == pid, "TEAM_ID"].iloc[0]
        mates = [x for x in r.loc[r["TEAM_ID"] == team, "PERSON_ID"].unique() if x != pid]
        if mates:
            o = rng.choice(mates)
            i1 = r.index[r["PERSON_ID"] == pid][0]; i2 = r.index[r["PERSON_ID"] == o][0]
            r.loc[i1, "PERSON_ID"], r.loc[i2, "PERSON_ID"] = o, pid
    return r


def positive_control(rot_by: dict, pbp_by: dict, games: list[str], seed: int = 3) -> dict:
    from .derive import merge_overlaps
    from .rotation_audit import EVENT_TYPES
    rng = random.Random(seed)
    base = {"ev": 0, "off": 0}
    per = {f"shift_{s}": {"ev": 0, "off": 0} for s in SHIFTS_SEC}
    per["swap_stint"] = {"ev": 0, "off": 0}
    sub = {"transitions": 0, "matched": 0}
    used = 0
    for g in games:
        if g not in rot_by or g not in pbp_by:
            continue
        ev = _events(pbp_by[g])
        rm = merge_overlaps(rot_by[g]).dropna(subset=["IN_TIME_REAL", "OUT_TIME_REAL"])
        if rm.empty or ev.empty:
            continue
        used += 1
        n, off, _ = off_court(_intervals(rm), ev, EVENT_TYPES)
        base["ev"] += n; base["off"] += off
        so = sub_overlap(rm, ev); sub["transitions"] += so["transitions"]; sub["matched"] += so["matched"]
        for s in SHIFTS_SEC:
            n, off, _ = off_court(_intervals(perturb(rm, "shift", s, rng)), ev, EVENT_TYPES)
            per[f"shift_{s}"]["ev"] += n; per[f"shift_{s}"]["off"] += off
        n, off, _ = off_court(_intervals(perturb(rm, "swap", 0, rng)), ev, EVENT_TYPES)
        per["swap_stint"]["ev"] += n; per["swap_stint"]["off"] += off
    pct = lambda d: round(100.0 * d["off"] / d["ev"], 3) if d["ev"] else None   # noqa: E731
    return {"games": used, "baseline_off_court_pct": pct(base), "perturbed_off_court_pct": {k: pct(v) for k, v in per.items()},
            "substitution_overlap": {**sub, "share": round(sub["matched"] / sub["transitions"], 4) if sub["transitions"] else None},
            "reading": "Kayma/takas ölçülebilir off_court_pct artışı veriyorsa hakem duyarlıdır. Substitution örtüşmesi ~1.0 ise rotasyon pbp değişikliklerinden "
                       "türemiştir: hakem BAĞIMSIZ DEĞİL (uyum mekaniktir); bağımsız kanıt yalnız kutu dakikaları ve takım toplamıdır."}


def not_in_rotation_breakdown(games: list[str], rot_by: dict, pbp_by: dict, box_by: dict) -> dict:
    from .derive import merge_overlaps
    from .rotation_audit import EVENT_TYPES
    cat: dict[str, int] = {}; typ: dict[str, int] = {}; tot = 0
    for g in games:
        if g not in rot_by or g not in pbp_by:
            continue
        ev = _events(pbp_by[g]); rm = merge_overlaps(rot_by[g]).dropna(subset=["IN_TIME_REAL", "OUT_TIME_REAL"])
        e = ev[ev["actionType"].isin(EVENT_TYPES) & (ev["pid"] > 0)]
        inrot = set(int(x) for x in rm["PERSON_ID"].unique())
        box = box_by.get(g)
        bmin = {}
        if box is not None and len(box):
            bmin = dict(zip(box["PLAYER_ID"].astype(int), pd.to_numeric(box["MIN"], errors="coerce").fillna(0)))
        teams = set(int(x) for x in e["teamId"].dropna().unique()) if "teamId" in e.columns else set()
        for pid, at in zip(e["pid"], e["actionType"]):
            tot += 1
            if int(pid) in inrot:
                continue
            c = "team_id_as_person" if int(pid) in teams else ("box_min_gt0_not_in_rotation" if bmin.get(int(pid), 0) > 0
                                                              else ("box_min_0" if int(pid) in bmin else "not_in_box"))
            cat[c] = cat.get(c, 0) + 1; typ[at] = typ.get(at, 0) + 1
    n = sum(cat.values())
    return {"events": tot, "not_in_rotation": n, "pct": round(100.0 * n / tot, 3) if tot else None, "by_category": cat,
            "by_action_type": dict(sorted(typ.items(), key=lambda kv: -kv[1])[:5])}


def box_rounding(box: pd.DataFrame) -> dict:
    m = pd.to_numeric(box["MIN"], errors="coerce") if len(box) else pd.Series(dtype=float)
    m = m[m > 0]
    if m.empty:
        return {"players": 0}
    return {"players": int(len(m)), "integer_minutes_pct": round(100.0 * float(((m - m.round()).abs() < 1e-6).mean()), 1)}


def box_vs_pbp(games: list[str], pbp_by: dict, box_by: dict) -> dict:
    """pbp'de olayı olan ama kutuda 0 dk/yok oyuncu (kutunun pbp ile sınanabilen ucu)."""
    from .rotation_audit import EVENT_TYPES
    bad = tot = 0
    for g in games:
        if g not in pbp_by or g not in box_by:
            continue
        ev = _events(pbp_by[g]); e = ev[ev["actionType"].isin(EVENT_TYPES) & (ev["pid"] > 0)]
        b = box_by[g]; bm = dict(zip(b["PLAYER_ID"].astype(int), pd.to_numeric(b["MIN"], errors="coerce").fillna(0)))
        for pid in e["pid"].unique():
            tot += 1
            if bm.get(int(pid), 0) <= 0:
                bad += 1
    return {"players_with_events": tot, "box_zero_or_missing": bad, "pct": round(100.0 * bad / tot, 3) if tot else None}


def accept_game(m: dict) -> tuple[bool, list[str]]:
    """Önerilen kural (YALNIZ simülasyon): audit_game çıktısı m için. Döner (kabul, ret nedenleri)."""
    why = []
    if m["not5_share"] > 0:
        why.append("not5")
    ratios = list(m["ratio"].values())
    if not ratios or any(not (ACCEPT["ratio_lo"] <= r <= ACCEPT["ratio_hi"]) for r in ratios):
        why.append("team_ratio")
    if m["off_court"] > 0:
        why.append("off_court")
    if m["events"] == 0:
        why.append("no_events")
    if m["devs"] and max(abs(x) for x in m["devs"]) > ACCEPT["max_diff_min"]:
        why.append("max_diff")
    return (not why), why


def simulate_rule(store, season: str, deadline: float | None = None) -> dict:
    """Sezonun TÜM min-mismatch maçlarında kural simülasyonu (örnek değil)."""
    from .rotation_audit import audit_game
    with store._conn() as c:
        bad = sorted(str(r[0]).zfill(10) for r in c.execute(
            "SELECT game_id FROM pbp_backfill WHERE season=? AND tbl='rotation' AND status='mismatch' AND (note LIKE 'min:%' OR note LIKE '%;%min:%' OR note LIKE '% min:%')", (season,)))
    out = {"season": season, "min_mismatch": len(bad), "evaluated": 0, "accepted": 0, "accepted_ids": [], "rejected_by": {}}
    if not bad:
        return out
    rot = store.read_table(season, "rotation")
    if rot.empty:
        return out
    rot = rot.assign(GAME_ID=rot["GAME_ID"].astype(str).str.zfill(10)); rot = rot[rot["GAME_ID"].isin(bad)]
    box = store.read_table(season, "gamelog_player"); box = box.assign(GAME_ID=box["GAME_ID"].astype(str).str.zfill(10)) if len(box) else box
    pb = store.read_table(season, "pbp", columns=["actionNumber", "clock", "period", "actionType", "personId"])
    pb = pb.assign(gameId=pb["gameId"].astype(str).str.zfill(10)) if len(pb) else pb
    if len(pb):
        pb = pb[pb["gameId"].isin(bad)]
    rg = {g: d for g, d in rot.groupby("GAME_ID")}; bg = {g: d for g, d in box.groupby("GAME_ID")} if len(box) else {}
    pg = {g: d for g, d in pb.groupby("gameId")} if len(pb) else {}
    for g in bad:
        if g not in rg:
            continue
        if deadline is not None and time.time() > deadline:
            out["state"] = "partial"; break
        m = audit_game(rg[g], bg.get(g), pg.get(g))
        out["evaluated"] += 1
        ok, why = accept_game(m)
        if ok:
            out["accepted"] += 1; out["accepted_ids"].append(g)
        for w in why:
            out["rejected_by"][w] = out["rejected_by"].get(w, 0) + 1
    out["accepted_pct"] = round(100.0 * out["accepted"] / max(out["evaluated"], 1), 1)
    return out


def rapm_sensitivity(pbp_dir, season: str, extra: set[str], deadline: float | None = None) -> dict:
    """RAPM'i kabul edilecek maçlar eklenerek aynı prior ve aynı fit ile yeniden kur; yayımlananla karşılaştır."""
    from . import derived, rapm
    from .store import Store
    from scipy.stats import spearmanr
    out = derived.derived_dir(pbp_dir)
    store = Store(pbp_dir)
    pub = pd.read_parquet(out / derived.RAPM_FILE)
    cur = pub[pub["season"] == season]
    if cur.empty or not extra:
        return {"season": season, "state": "no_published_or_no_extra"}
    segs, games, total = derived._season_segments(pbp_dir, season, store, extra_games=extra, deadline=deadline)
    if segs is None:
        return {"season": season, "state": "no_segments"}
    obs = rapm.observations(segs)
    pv = pub[pub["season"] == derived._prev_season(season)]
    pO = dict(zip(pv["person_id"], pv["O"])) if len(pv) else None
    pD = dict(zip(pv["person_id"], pv["D"])) if len(pv) else None
    with derived.blas_limit():
        res = rapm.fit(obs, pO, pD, deadline=deadline)
    new = rapm.to_frame(res, obs, season, None, None)
    m = cur.merge(new[["person_id", "O", "D", "RAPM", "poss_off"]], on="person_id", suffixes=("_old", "_new"))
    top = m.sort_values("poss_off_old", ascending=False).head(10)
    return {"season": season, "games_old": ((derived._read_json(out / derived.RAPM_META) or {}).get("stats", {}).get(season) or {}).get("games"), "games_new": int(len(games)), "added_games": len(extra), "players": int(len(m)),
            "spearman_rapm": round(float(spearmanr(m["RAPM_old"], m["RAPM_new"])[0]), 4), "spearman_O": round(float(spearmanr(m["O_old"], m["O_new"])[0]), 4),
            "spearman_D": round(float(spearmanr(m["D_old"], m["D_new"])[0]), 4), "mean_abs_change_rapm": round(float((m["RAPM_old"] - m["RAPM_new"]).abs().mean()), 3),
            "top10_by_poss": [{"person_id": int(r.person_id), "name": r.name if hasattr(r, "name") and isinstance(r.name, str) else None,
                               "old": round(float(r.RAPM_old), 2), "new": round(float(r.RAPM_new), 2)} for r in top.itertuples()],
            "top10_mean_abs_change": round(float((top["RAPM_old"] - top["RAPM_new"]).abs().mean()), 3), "r2_new": res.get("r2")}


def run(pbp_dir, budget_s: float = 900.0, seasons_control=("2003-04", "2004-05", "2005-06"), ctl_games: int = 60) -> dict:
    from . import derived
    from .store import Store
    store = Store(pbp_dir)
    path = derived.derived_dir(pbp_dir) / STUDY_FILE
    cur = derived._read_json(path) or {}
    t0 = time.time()
    dl = lambda: t0 + budget_s   # noqa: E731
    cur["version"] = STUDY_VERSION; cur["rule"] = ACCEPT
    with store._conn() as c:
        all_seasons = [r[0] for r in c.execute("SELECT DISTINCT season FROM pbp_backfill WHERE tbl='rotation' ORDER BY season")]
    # 3. kutu yuvarlaması: tüm sezonlar (ucuz)
    if "box_rounding" not in cur:
        cur["box_rounding"] = {}
        for s in all_seasons:
            b = store.read_table(s, "gamelog_player")
            if len(b):
                cur["box_rounding"][s] = box_rounding(b)
        derived._write_json(cur, path)
    # 1-3: üç sezonda pozitif kontrol, not_in_rotation, kutu-pbp
    cur.setdefault("control", {})
    for s in seasons_control:
        if s in cur["control"] or time.time() - t0 > budget_s:
            continue
        rot = store.read_table(s, "rotation"); box = store.read_table(s, "gamelog_player"); pb = store.read_table(s, "pbp", columns=EV_COLS)
        if rot.empty or pb.empty:
            continue
        rot = rot.assign(GAME_ID=rot["GAME_ID"].astype(str).str.zfill(10)); pb = pb.assign(gameId=pb["gameId"].astype(str).str.zfill(10))
        box = box.assign(GAME_ID=box["GAME_ID"].astype(str).str.zfill(10))
        with store._conn() as c:
            bad = sorted(str(r[0]).zfill(10) for r in c.execute("SELECT game_id FROM pbp_backfill WHERE season=? AND tbl='rotation' AND status='mismatch' AND note LIKE '%min:%'", (s,)))
            ok = sorted(str(r[0]).zfill(10) for r in c.execute("SELECT game_id FROM pbp_backfill WHERE season=? AND tbl='rotation' AND status='done'", (s,)))
        rng = random.Random(5); rng.shuffle(bad); rng.shuffle(ok)
        bad, ok = bad[:ctl_games], ok[:ctl_games]
        want = set(bad) | set(ok)
        rb = {g: d for g, d in rot[rot["GAME_ID"].isin(want)].groupby("GAME_ID")}
        pbb = {g: d for g, d in pb[pb["gameId"].isin(want)].groupby("gameId")}
        bb = {g: d for g, d in box[box["GAME_ID"].isin(want)].groupby("GAME_ID")}
        cur["control"][s] = {"positive_control": positive_control(rb, pbb, ok[:40]),
                             "not_in_rotation": {"min_mismatch": not_in_rotation_breakdown(bad, rb, pbb, bb), "ok": not_in_rotation_breakdown(ok, rb, pbb, bb)},
                             "box_vs_pbp": {"min_mismatch": box_vs_pbp(bad, pbb, bb), "ok": box_vs_pbp(ok, pbb, bb)}}
        derived._write_json(cur, path)
    # 4: kural simülasyonu: min-mismatch'i olan tüm sezonlar (en kötüden)
    cur.setdefault("rule_sim", {})
    with store._conn() as c:
        order = [r[0] for r in c.execute("SELECT season FROM pbp_backfill WHERE tbl='rotation' AND status='mismatch' GROUP BY season ORDER BY COUNT(*) DESC")]
    for s in order:
        if s in cur["rule_sim"] and cur["rule_sim"][s].get("state") != "partial":
            continue
        if time.time() - t0 > budget_s:
            break
        cur["rule_sim"][s] = simulate_rule(store, s, deadline=dl())
        derived._write_json(cur, path)
    # 5: duyarlılık (dört sezon; yalnız simülasyonu bitenlerde)
    cur.setdefault("sensitivity", {})
    for s in SENS_SEASONS:
        sim = cur["rule_sim"].get(s)
        if s in cur["sensitivity"] or not sim or sim.get("state") == "partial" or time.time() - t0 > budget_s:
            continue
        try:
            cur["sensitivity"][s] = rapm_sensitivity(pbp_dir, s, set(sim["accepted_ids"]), deadline=dl())
        except Exception as exc:                          # noqa: BLE001
            cur["sensitivity"][s] = {"season": s, "error": f"{type(exc).__name__}: {exc}"}
        derived._write_json(cur, path)
    cur["done"] = bool(cur.get("rule_sim")) and all(s in cur["sensitivity"] for s in SENS_SEASONS if (cur["rule_sim"].get(s) or {}).get("state") != "partial" and s in cur["rule_sim"])
    derived._write_json(cur, path)
    return {"control": list(cur["control"]), "rule_sim": len(cur["rule_sim"]), "sensitivity": list(cur["sensitivity"])}


def pending(pbp_dir) -> bool:
    """Çalışma gerekli mi: min-mismatch'i yeterli (≥50) sezon var ve çalışma bitmemiş/sürüm eski."""
    from . import derived, rotation_audit
    from .store import Store
    if not rotation_audit._candidates(Store(pbp_dir)):
        return False
    cur = derived._read_json(derived.derived_dir(pbp_dir) / STUDY_FILE) or {}
    return cur.get("version") != STUDY_VERSION or not cur.get("done")


def summary(pbp_dir) -> dict:
    from . import derived
    cur = derived._read_json(derived.derived_dir(pbp_dir) / STUDY_FILE) or {}
    if not cur:
        return {}
    sim = {s: {k: v.get(k) for k in ("min_mismatch", "evaluated", "accepted", "accepted_pct", "rejected_by", "state")} for s, v in sorted((cur.get("rule_sim") or {}).items())}
    return {"rule": cur.get("rule"), "done": cur.get("done"), "control": cur.get("control"), "box_rounding": cur.get("box_rounding"),
            "rule_sim": sim, "sensitivity": cur.get("sensitivity")}


def main(argv=None) -> int:
    import argparse
    from .store import pbp_dir
    ap = argparse.ArgumentParser(); ap.add_argument("--dir", default=None); ap.add_argument("--budget", type=float, default=900.0)
    a = ap.parse_args(argv)
    print(json.dumps(run(a.dir or pbp_dir(), a.budget), ensure_ascii=False)); print(json.dumps(summary(a.dir or pbp_dir()), ensure_ascii=False, indent=1)[:6000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
