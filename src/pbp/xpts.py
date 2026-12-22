# -*- coding: utf-8 -*-
"""B1 — Beklenen şut değeri (xPts) ve Points over Expectation (PoE). SAF fonksiyonlar.

Atış başına beklenen sayı = P(isabet | bölge, atış tipi, 2/3) × değer. P, sezonun lig tablosundan, hiyerarşik büzmeyle:
  hücre   = (altıgen q,r) × (3'lük mü) × (atış grubu)      → ebeveyn: (merkezin pota uzaklığı bandı, 3'lük, grup)
  ebeveyn → büyükebeveyn: (3'lük, grup)
  p_hücre = (F + m·p_ebeveyn) / (N + m)   (F: isabet, N: atış; m = ön ağırlık)
SIZINTISIZ: bir oyuncunun beklentisi hesaplanırken ONUN KENDİ atışları lig tablosundan çıkarılır (leave-player-out) —
seyrek hücrede kendi isabeti kendi beklentisini şişirip PoE'yi sıfıra çekmesin. (Tahmin değil betimleme: sezonun diğer
oyuncularının atışlarından beklenti; ileriye dönük kullanım için kayan tablo ayrı iş.)
Atış grupları subType'tan (PBP'de savunucu mesafesi/şut saati YOK): rim (smaç/lay-up/tip/finger roll), pullup
(pull-up/step back/fadeaway/turnaround — kendi yarattığı sıçrama şutu), jump (düz Jump Shot; çoğu catch-and-shoot ama
dribble-sonrası da olabilir), other (hook/floater/bilinmeyen). "pullup" payı bu yüzden bir ALT SINIRdır.
Serbest atış ve and-one dahil DEĞİL (yalnız saha atışı sayısı)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import shots as sh

M_CELL = 20.0        # hücre → ebeveyn büzme ağırlığı (atış)
M_PARENT = 60.0      # ebeveyn → büyükebeveyn
BAND = 20.0          # ebeveyn bandı: pota merkezinden 2 ft (1/10 ft birim)
GROUPS = ("rim", "pullup", "jump", "other")


def shot_group(sub) -> str:
    s = str(sub or "").lower()
    if any(k in s for k in ("dunk", "layup", "lay-up", "finger roll", "tip")):
        return "rim"
    if any(k in s for k in ("pullup", "pull-up", "pull up", "step back", "stepback", "fadeaway", "fade away", "turnaround")):
        return "pullup"
    if "jump" in s:
        return "jump"
    return "other"


def prepare(shots: pd.DataFrame) -> pd.DataFrame:
    """shots.shot_rows çıktısı → hücre anahtarlı atışlar. Koordinatsız/saha dışı atışlar atılır (kapsam ayrıca raporlanır)."""
    d = shots.dropna(subset=["x", "y"]).copy()
    d = d[(d["y"] <= sh.Y_MAX) & (d["y"] >= -100) & (d["x"].abs() <= 260)]
    if d.empty:
        return d.assign(q=[], r=[], v3=[], grp=[], band=[])
    q, r = sh.hex_of(d["x"].to_numpy(), d["y"].to_numpy())
    hx, hy = sh.hex_center(q, r)
    d["q"], d["r"] = q, r
    d["band"] = (np.hypot(hx, hy) // BAND).astype(int)
    d["v3"] = d["value3"].astype(bool) if "value3" in d.columns else (d["pts"] == 3)
    d["grp"] = d["subtype"].map(shot_group)
    return d


def _lpo(F, N, f, n, prior, m):
    """Leave-player-out büzülmüş oran: ((F−f) + m·prior) / ((N−n) + m)."""
    return ((F - f) + m * prior) / ((N - n) + m)


def expected(d: pd.DataFrame, m_cell: float = M_CELL, m_parent: float = M_PARENT) -> pd.DataFrame:
    """Hazırlanmış atışlar → oyuncu × hücre satırları: fga, fgm, value, p (LPO), xpts, var. (pts = fgm × value)."""
    if d.empty:
        return pd.DataFrame(columns=["person_id", "q", "r", "v3", "grp", "fga", "fgm", "value", "p", "xpts", "pts", "var"])
    k_cell = ["q", "r", "v3", "grp"]
    k_par = ["band", "v3", "grp"]
    k_gp = ["v3", "grp"]
    pc = d.groupby(["person_id", *k_cell, "band"], as_index=False).agg(fga=("made", "size"), fgm=("made", "sum"))
    for key, name in ((k_cell, "cell"), (k_par, "par"), (k_gp, "gp")):
        tot = pc.groupby(key, as_index=False)[["fga", "fgm"]].sum().rename(columns={"fga": f"N_{name}", "fgm": f"F_{name}"})
        pc = pc.merge(tot, on=key, how="left")
        own = pc.groupby(["person_id", *key], as_index=False)[["fga", "fgm"]].sum().rename(
            columns={"fga": f"n_{name}", "fgm": f"f_{name}"})
        pc = pc.merge(own, on=["person_id", *key], how="left")
    # büyükebeveyn (LPO, büzme yok: örnek çok büyük; payda 0 ise lig geneli)
    gp_den = (pc["N_gp"] - pc["n_gp"]).replace(0, np.nan)
    overall = float(pc["fgm"].sum() / max(pc["fga"].sum(), 1))
    p_gp = ((pc["F_gp"] - pc["f_gp"]) / gp_den).fillna(overall)
    p_par = _lpo(pc["F_par"], pc["N_par"], pc["f_par"], pc["n_par"], p_gp, m_parent)
    p = _lpo(pc["F_cell"], pc["N_cell"], pc["f_cell"], pc["n_cell"], p_par, m_cell).clip(0.0, 1.0)
    pc["value"] = np.where(pc["v3"], 3.0, 2.0)
    pc["p"] = p
    pc["xpts"] = pc["fga"] * pc["p"] * pc["value"]
    pc["pts"] = pc["fgm"] * pc["value"]
    pc["var"] = pc["fga"] * pc["value"] ** 2 * pc["p"] * (1 - pc["p"])
    return pc[["person_id", "q", "r", "v3", "grp", "fga", "fgm", "value", "p", "xpts", "pts", "var"]]


def by_group(cells: pd.DataFrame) -> pd.DataFrame:
    """Oyuncu × grup toplamı."""
    if cells.empty:
        return pd.DataFrame(columns=["person_id", "grp", "fga", "fgm", "pts", "xpts", "var"])
    return cells.groupby(["person_id", "grp"], as_index=False)[["fga", "fgm", "pts", "xpts", "var"]].sum().round(3)


def by_hex(cells: pd.DataFrame) -> pd.DataFrame:
    """Oyuncu × altıgen toplamı (shot-map xpts_diff için)."""
    if cells.empty:
        return pd.DataFrame(columns=["person_id", "q", "r", "fga", "pts", "xpts"])
    return cells.groupby(["person_id", "q", "r"], as_index=False)[["fga", "pts", "xpts"]].sum().round(3)


def summarize(groups: pd.DataFrame, league_xpts_per_shot: float | None = None) -> pd.DataFrame:
    """Oyuncu toplamı: fga, pts, xpts, poe, poe_per100 (+SE), xpts_per_shot, shot_quality (lige göre fark)."""
    if groups.empty:
        return pd.DataFrame(columns=["person_id", "fga", "pts", "xpts", "poe", "poe_per100", "poe_se_per100", "xpts_per_shot", "shot_quality"])
    t = groups.groupby("person_id", as_index=False)[["fga", "fgm", "pts", "xpts", "var"]].sum()
    lg = league_xpts_per_shot if league_xpts_per_shot is not None else float(t["xpts"].sum() / max(t["fga"].sum(), 1))
    t["poe"] = t["pts"] - t["xpts"]
    t["poe_per100"] = (t["poe"] / t["fga"] * 100).round(2)
    t["poe_se_per100"] = (np.sqrt(t["var"]) / t["fga"] * 100).round(2)
    t["xpts_per_shot"] = (t["xpts"] / t["fga"]).round(4)
    t["shot_quality"] = (t["xpts_per_shot"] - lg).round(4)
    t["poe"] = t["poe"].round(2)
    return t.drop(columns=["var"])
