# -*- coding: utf-8 -*-
"""Gravity tahmini etki listesi (YALNIZ RAPOR; canlıya bağlı değil): varyant A tahmini, P(eşik) ≥ 0.80 olanlara 'özellik' verilseydi.
(1) kimler kazanır (dakika, GP, P), (2) nötr 0.50 yerine tahmin girince duo/lineup puanı en çok kimde değişir,
(3) P≥0.80 kuralının OOF kalibrasyonu, dakika tabanı önerisi. CLI: python -m src.gravity_impact [--season 2025-26]"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "config"))
sys.path.insert(0, str(ROOT / "src"))
from src import gravity_predict as gp                      # noqa: E402

P_RULE = 0.80


def calibration(tr: dict, d: pd.DataFrame) -> dict:
    """OOF'ta P≥0.80 diyenlerin yüzde kaçı gerçekten eşiği geçiyor (n yazılı) + dakika/GP tabanına göre gürültü."""
    P = gp.p_pass(tr["oof"], tr["sd"]); real = tr["actual"] >= gp.THR
    out = {"n_listed": int(len(P)), "actual_pass_n": int(real.sum())}
    for lo in (0.5, 0.6, 0.7, 0.8, 0.9):
        m = P >= lo
        out[f"P>={lo}"] = {"n": int(m.sum()), "actually_pass": int(real[m].sum()), "share": None if not m.any() else round(float(real[m].mean()), 3)}
    mpg = pd.to_numeric(d.iloc[tr["listed_idx"]]["MIN"], errors="coerce").to_numpy()
    gpm = pd.to_numeric(d.iloc[tr["listed_idx"]]["GP"], errors="coerce").to_numpy()
    err = np.abs(tr["oof"] - tr["actual"])
    b = []
    for lo, hi in ((0, 15), (15, 20), (20, 25), (25, 30), (30, 99)):
        m = (mpg >= lo) & (mpg < hi)
        if m.sum() >= 5:
            b.append({"mpg": f"{lo}-{hi}", "n": int(m.sum()), "median_abs_err": round(float(np.median(err[m])), 3),
                      "sd": round(float((tr["oof"] - tr["actual"])[m].std()), 3)})
    out["by_minutes"] = b
    return out


def gainers(d: pd.DataFrame, pred: np.ndarray, tr_sd: float, listed: np.ndarray, min_mpg: float, min_gp: int) -> pd.DataFrame:
    P = gp.p_pass(pred, tr_sd)
    df = pd.DataFrame({"PLAYER_NAME": d["PLAYER_NAME"], "TEAM": d.get("TEAM_ABBREVIATION"), "MPG": pd.to_numeric(d["MIN"], errors="coerce"),
                       "GP": pd.to_numeric(d["GP"], errors="coerce"), "pred": np.round(pred, 3), "P": np.round(P, 3), "listed": listed})
    df = df[~df["listed"] & (df["P"] >= P_RULE) & (df["MPG"] >= min_mpg) & (df["GP"] >= min_gp)]
    return df.sort_values("P", ascending=False)


def duo_lineup_effect(season: str, d: pd.DataFrame, ps: pd.DataFrame, new_gravity: dict[int, float]) -> dict:
    """score_Gravity nötr (0.5) → tahmin; lineups_5man (≥100 dk) ve lineups_2man (≥250 dk) üzerinde skor değişimi."""
    import score_compat as sc
    from roles import compute_role_vec
    tbl = ps.copy().reset_index(drop=True)
    by_id = {int(r["PLAYER_ID"]): i for i, r in tbl.iterrows()}
    tbl2 = tbl.copy()
    for pid, g in new_gravity.items():
        if pid in by_id:
            tbl2.loc[by_id[pid], "score_Gravity"] = g
    names = dict(zip(tbl["PLAYER_ID"].astype(int), tbl["PLAYER_NAME"]))
    out: dict = {"lineups5": [], "duos": []}
    try:
        l5 = pd.read_parquet(ROOT / "data" / f"{season}__lineups_5man.parquet")
        l5 = l5[l5["MIN"] >= 100]
        for _, r in l5.iterrows():
            ids = [int(x) for x in str(r["GROUP_ID"]).strip("-").split("-")]
            if not any(i in new_gravity for i in ids) or any(i not in by_id for i in ids):
                continue
            a = sc._lineup_role_score([tbl.iloc[by_id[i]] for i in ids]); b = sc._lineup_role_score([tbl2.iloc[by_id[i]] for i in ids])
            key = "lineup_score" if "lineup_score" in a else next(k for k, v in a.items() if isinstance(v, float))
            out["lineups5"].append({"lineup": r["GROUP_NAME"], "team": r["TEAM_ABBREVIATION"], "min": float(r["MIN"]),
                                    "gained": [names[i] for i in ids if i in new_gravity], "before": round(float(a[key]), 3), "after": round(float(b[key]), 3),
                                    "delta": round(float(b[key] - a[key]), 3), "score_key": key,
                                    "spacing_before": round(float(a.get("spacing", np.nan)), 3), "spacing_after": round(float(b.get("spacing", np.nan)), 3)})
    except Exception as exc:                       # noqa: BLE001
        out["lineups5_error"] = f"{type(exc).__name__}: {exc}"
    try:
        l2 = pd.read_parquet(ROOT / "data" / f"{season}__lineups_2man.parquet")
        l2 = l2[l2["MIN"] >= 250]
        for _, r in l2.iterrows():
            ids = [int(x) for x in str(r["GROUP_ID"]).strip("-").split("-")]
            if len(ids) != 2 or not any(i in new_gravity for i in ids) or any(i not in by_id for i in ids):
                continue
            r1, r2 = tbl.iloc[by_id[ids[0]]], tbl.iloc[by_id[ids[1]]]; s1, s2 = tbl2.iloc[by_id[ids[0]]], tbl2.iloc[by_id[ids[1]]]
            a = sc._duo_role_score(sc._role_vec(r1), sc._role_vec(r2), r1.get("primary_arch", ""), r2.get("primary_arch", ""))[3]
            b = sc._duo_role_score(sc._role_vec(s1), sc._role_vec(s2), s1.get("primary_arch", ""), s2.get("primary_arch", ""))[3]
            out["duos"].append({"duo": r["GROUP_NAME"], "team": r["TEAM_ABBREVIATION"], "min": float(r["MIN"]), "gained": [names[i] for i in ids if i in new_gravity],
                                "before": round(float(a), 3), "after": round(float(b), 3), "delta": round(float(b - a), 3)})
    except Exception as exc:                       # noqa: BLE001
        out["duos_error"] = f"{type(exc).__name__}: {exc}"
    for k in ("lineups5", "duos"):
        out[k] = sorted(out[k], key=lambda x: -abs(x["delta"]))
    return out


def current_report(train_path: Path, new_path: Path, min_mpg: float = 12.0, min_gp: int = 10) -> dict:
    """Sunucuda çalışır: 2025-26'da eğitilen model GÜNCEL sezonun listelenen oyuncularında sınanır (dış sınama) ve güncel sezonda
    listede olmayan P≥0.80 / P≥0.50 oyuncular (dakika/GP tabanıyla) listelenir. Yalnız rapor; puana bağlı değil."""
    dt = pd.read_parquet(train_path).reset_index(drop=True)
    dn = pd.read_parquet(new_path).reset_index(drop=True)
    res = {"train": str(Path(train_path).name), "new": str(Path(new_path).name), "external": gp.external_check(dt, dn)}
    tr = gp.fit_A(dt)
    listed = dn[gp.T1].notna().to_numpy() if gp.T1 in dn.columns else np.zeros(len(dn), bool)
    pred = gp.predict_A(dn, tr)
    P = gp.p_pass(pred, tr["sd"])
    base = pd.DataFrame({"PLAYER_NAME": dn["PLAYER_NAME"], "TEAM": dn.get("TEAM_ABBREVIATION"), "MPG": pd.to_numeric(dn["MIN"], errors="coerce"),
                         "GP": pd.to_numeric(dn["GP"], errors="coerce"), "pred": np.round(pred, 3), "P": np.round(P, 3), "listed": listed})
    for lo, key in ((0.80, "gainers_p80"), (0.50, "gainers_p50")):
        g = base[~base["listed"] & (base["P"] >= lo) & (base["MPG"] >= min_mpg) & (base["GP"] >= min_gp)].sort_values("P", ascending=False)
        res[key] = {"n": int(len(g)), "players": g.head(25).drop(columns="listed").to_dict("records")}
    res["listed_n"] = int(listed.sum()); res["players_n"] = int(len(dn))
    return res


def run(season: str = "2025-26", min_mpg: float = 12.0, min_gp: int = 10) -> dict:
    d = pd.read_parquet(ROOT / "data" / f"{season}__merged_bref.parquet").reset_index(drop=True)
    ps = pd.read_parquet(ROOT / "data" / f"{season}__player_scores.parquet")
    tr = gp.fit_A(d)
    listed = d[gp.T1].notna().to_numpy()
    pred = gp.predict_A(d, tr)
    res: dict = {"season": season, "rule": f"P(eşik) ≥ {P_RULE}", "thr": gp.THR, "resid_sd": round(tr["sd"], 3),
                 "calibration": calibration(tr, d), "min_mpg": min_mpg, "min_gp": min_gp}
    g_all = gainers(d, pred, tr["sd"], listed, 0.0, 0)
    g = g_all[(g_all["MPG"] >= min_mpg) & (g_all["GP"] >= min_gp)]
    res["gainers_all_n"] = int(len(g_all)); res["gainers_n"] = int(len(g))
    res["gainers"] = g.head(40).to_dict("records")
    res["gainers_below_floor"] = g_all[~g_all.index.isin(g.index)].head(15).to_dict("records")
    ids = dict(zip(d["PLAYER_NAME"], d["PLAYER_ID"].astype(int)))
    new_g = {int(ids[n]): float(p) for n, p in zip(g["PLAYER_NAME"], g["pred"])}
    res["effect"] = duo_lineup_effect(season, d, ps, new_g)
    for k in ("lineups5", "duos"):
        v = res["effect"][k]
        res["effect"][k + "_summary"] = {"n": len(v), "mean_delta": round(float(np.mean([x["delta"] for x in v])), 4) if v else None,
                                         "max_delta": round(float(max([x["delta"] for x in v], default=0)), 3),
                                         "min_delta": round(float(min([x["delta"] for x in v], default=0)), 3)}
        res["effect"][k] = v[:15]
    # 2026-27 gibi başka sezon (varsa, yerelde yok): dış sınama
    res["external"] = None
    return res


def to_markdown(r: dict) -> str:
    c = r["calibration"]
    L = [f"# Gravity tahmini — etki listesi ({r['season']}; yalnız rapor, canlıya bağlı değil)", "",
         f"Kural: listede olmayan oyuncuya varyant A tahmini, P(gerçek bileşik ≥ {r['thr']}) ≥ 0.80 ise 'Gravity özelliği'. Artık SD {r['resid_sd']}. Dakika tabanı ({r['min_mpg']} mpg, {r['min_gp']} GP) uygulanmış.", "",
         "## 3. Kalibrasyon (OOF, 234 listedeki oyuncu)", "", "| P eşiği | n | gerçekten geçen | pay |", "|--:|--:|--:|--:|"]
    for k in ("P>=0.5", "P>=0.6", "P>=0.7", "P>=0.8", "P>=0.9"):
        e = c[k]; L.append(f"| ≥{k[3:]} | {e['n']} | {e['actually_pass']} | {e['share']} |")
    L += ["", f"Gerçekte eşiği geçen: {c['actual_pass_n']}/{c['n_listed']}.", "", "Dakikaya göre tahmin hatası (OOF; az oynayan gürültüsü):", "", "| mpg | n | medyan mutlak hata | artık SD |", "|---|--:|--:|--:|"]
    for b in c["by_minutes"]:
        L.append(f"| {b['mpg']} | {b['n']} | {b['median_abs_err']} | {b['sd']} |")
    L += ["", f"## 1. Kazananlar (P≥0.80, tabanı geçen): {r['gainers_n']} oyuncu (tabansız {r['gainers_all_n']})", "", "| Oyuncu | Takım | mpg | GP | Tahmin | P |", "|---|---|--:|--:|--:|--:|"]
    for g in r["gainers"]:
        L.append(f"| {g['PLAYER_NAME']} | {g['TEAM']} | {g['MPG']:.1f} | {int(g['GP'])} | {g['pred']} | {g['P']} |")
    if r["gainers_below_floor"]:
        L += ["", "Dakika/GP tabanının altında kalıp P≥0.80 olanlar (tabanla elenir): " + ", ".join(f"{g['PLAYER_NAME']} ({g['MPG']:.0f} mpg, {int(g['GP'])} GP, P={g['P']})" for g in r["gainers_below_floor"])]
    e = r["effect"]
    L += ["", "## 2. Duo / lineup etkisi (nötr 0.50 → tahmin)", "",
          f"Lineup (≥100 dk, kazanan içeren): {e['lineups5_summary']}", "", "| Lineup | Takım | dk | Kazanan | önce | sonra | Δ | Spacing önce → sonra |", "|---|---|--:|---|--:|--:|--:|---|"]
    for x in e["lineups5"][:10]:
        L.append(f"| {x['lineup']} | {x['team']} | {int(x['min'])} | {', '.join(x['gained'])} | {x['before']} | {x['after']} | {x['delta']:+} | {x['spacing_before']} → {x['spacing_after']} |")
    L += ["", f"Duo (≥250 dk, kazanan içeren): {e['duos_summary']}", "", "| Duo | Takım | dk | Kazanan | önce | sonra | Δ |", "|---|---|--:|---|--:|--:|--:|"]
    for x in e["duos"][:10]:
        L.append(f"| {x['duo']} | {x['team']} | {int(x['min'])} | {', '.join(x['gained'])} | {x['before']} | {x['after']} | {x['delta']:+} |")
    for k in ("lineups5_error", "duos_error"):
        if k in e:
            L.append(f"\n{k}: {e[k]}")
    if r.get("external"):
        L += ["", "## Dış sınama", "", str(r["external"])]
    return "\n".join(L) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--season", default="2025-26")
    ap.add_argument("--out", default=str(ROOT / "docs" / "reports"))
    a = ap.parse_args()
    r = run(a.season)
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    (out / f"gravity-etki-{a.season}.json").write_text(json.dumps(r, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    (out / f"gravity-etki-{a.season}.md").write_text(to_markdown(r), encoding="utf-8")
    print(to_markdown(r))
    return 0


if __name__ == "__main__":
    sys.exit(main())
