# -*- coding: utf-8 -*-
"""F4 — Signature Moves (şut alt türü: Step Back, Driving Layup…) ve şut haritası (altıgen kutular). SAF fonksiyonlar.

Koordinat: xLegacy/yLegacy ham stats.nba.com (1/10 ft), pota (0,0)'da; x ∈ [-250, 250], y yarı sahada ~[-50, 420].
Altıgen: sivri uçlu (pointy-top) eksenel koordinatlar, HEX_SIZE merkezden köşeye mesafe (1/10 ft)."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from .validate import event_points

HEX_SIZE = 24.0
Y_MAX = 470.0            # sahanın ötesi (arka saha atışları) haritaya girmez
SQ3 = math.sqrt(3.0)


def shot_rows(pbp: pd.DataFrame) -> pd.DataFrame:
    """Saha içi atışlar (serbest atış hariç): person_id, subtype, made, pts, x, y."""
    if pbp is None or pbp.empty:
        return pd.DataFrame(columns=["person_id", "subtype", "made", "pts", "x", "y"])
    d = pbp
    at = d["actionType"].astype(str)
    isfg = (pd.to_numeric(d["isFieldGoal"], errors="coerce").fillna(0) == 1) if "isFieldGoal" in d.columns else at.isin(["Made Shot", "Missed Shot"])
    d = d[isfg | at.isin(["Made Shot", "Missed Shot"])]
    pts = event_points(d)
    made = (pts > 0).astype(int)
    out = pd.DataFrame({"person_id": pd.to_numeric(d["personId"], errors="coerce").fillna(0).astype(int).values,
                        "subtype": d["subType"].fillna("").astype(str).str.strip().values if "subType" in d.columns else "",
                        "made": made.values, "pts": pts.values,
                        "value3": (d["description"].fillna("").astype(str).str.contains("3PT").values if "description" in d.columns
                                   else np.zeros(len(d), dtype=bool)),
                        "x": pd.to_numeric(d["xLegacy"], errors="coerce").values if "xLegacy" in d.columns else np.nan,
                        "y": pd.to_numeric(d["yLegacy"], errors="coerce").values if "yLegacy" in d.columns else np.nan})
    return out[out["person_id"] > 0].reset_index(drop=True)


def signature_moves(shots: pd.DataFrame) -> pd.DataFrame:
    """Oyuncu × alt tür: fga, fgm, pts. Alt türü boş olanlar atılır."""
    s = shots[shots["subtype"] != ""]
    if s.empty:
        return pd.DataFrame(columns=["person_id", "subtype", "fga", "fgm", "pts"])
    return s.groupby(["person_id", "subtype"], as_index=False).agg(fga=("made", "size"), fgm=("made", "sum"), pts=("pts", "sum"))


def hex_of(x, y, size: float = HEX_SIZE):
    """(x, y) → eksenel altıgen (q, r) (tam sayı). Vektörleştirilmiş, kübik yuvarlama."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    q = (SQ3 / 3 * x - 1.0 / 3 * y) / size
    r = (2.0 / 3 * y) / size
    cx, cz = q, r
    cy = -cx - cz
    rx, ry, rz = np.round(cx), np.round(cy), np.round(cz)
    dx, dy, dz = np.abs(rx - cx), np.abs(ry - cy), np.abs(rz - cz)
    fix_x = (dx > dy) & (dx > dz)
    fix_y = ~fix_x & (dy > dz)
    rx = np.where(fix_x, -ry - rz, rx)
    rz = np.where(~fix_x & ~fix_y, -rx - ry, rz)
    return rx.astype(int), rz.astype(int)


def hex_center(q, r, size: float = HEX_SIZE):
    q, r = np.asarray(q, float), np.asarray(r, float)
    return size * SQ3 * (q + r / 2.0), size * 1.5 * r


def shot_hex(shots: pd.DataFrame, size: float = HEX_SIZE) -> pd.DataFrame:
    """Oyuncu × altıgen: fga, fgm, pts, merkez (hx, hy). Koordinatı olmayan/saha dışı atışlar atılır."""
    s = shots.dropna(subset=["x", "y"])
    s = s[(s["y"] <= Y_MAX) & (s["y"] >= -100) & (s["x"].abs() <= 260)]
    if s.empty:
        return pd.DataFrame(columns=["person_id", "q", "r", "hx", "hy", "fga", "fgm", "pts"])
    q, r = hex_of(s["x"].to_numpy(), s["y"].to_numpy(), size)
    d = pd.DataFrame({"person_id": s["person_id"].values, "q": q, "r": r, "made": s["made"].values, "pts": s["pts"].values})
    g = d.groupby(["person_id", "q", "r"], as_index=False).agg(fga=("made", "size"), fgm=("made", "sum"), pts=("pts", "sum"))
    hx, hy = hex_center(g["q"], g["r"], size)
    g["hx"], g["hy"] = np.round(hx, 1), np.round(hy, 1)
    return g
