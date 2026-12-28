# -*- coding: utf-8 -*-
"""F5 — Free Throw Lab: serbest atış isabeti; atış sırası ("1 of 2"), teknik/flagrant ve clutch (son 5 dk, fark ≤5) kırılımı.
SAF fonksiyonlar. Atış sırası description/subType'tan okunur: "Free Throw 1 of 2", "Free Throw Technical", "Free Throw Flagrant 2 of 3"."""
from __future__ import annotations

import re

import numpy as np
import pandas as pd

from . import common

_POS = re.compile(r"(\d)\s+of\s+(\d)")
COLS = ["person_id", "trip", "clutch", "fta", "ftm"]


def trip_of(description, subtype="") -> str:
    """"Free Throw 2 of 3" → "2of3"; teknik → "technical"; sıra okunamazsa "other"; flagrant/clear path sıralıysa yine sıra (+ "flagrant" ayrı değil)."""
    text = f"{description or ''} {subtype or ''}"
    low = text.lower()
    if "technical" in low:
        return "technical"
    m = _POS.search(text)
    return f"{m.group(1)}of{m.group(2)}" if m else "other"


def free_throw_rows(pbp: pd.DataFrame) -> pd.DataFrame:
    """Serbest atışlar: person_id, trip, clutch, made. Skor farkı olay ÖNCESİ (score ffill, actionNumber sırası)."""
    if pbp is None or pbp.empty:
        return pd.DataFrame(columns=["person_id", "trip", "clutch", "made"])
    d = pbp.copy()
    d["_gid"] = d["gameId"].astype(str)
    d = d.sort_values(["_gid", "actionNumber"], kind="stable")
    for c in ("scoreHome", "scoreAway"):
        d[c] = pd.to_numeric(d[c], errors="coerce")
        d[c] = d.groupby("_gid")[c].ffill()
    margin_after = (d["scoreHome"].fillna(0) - d["scoreAway"].fillna(0))
    d["_margin"] = margin_after.groupby(d["_gid"]).shift(1).fillna(0)
    ft = d[d["actionType"].astype(str) == "Free Throw"].copy()
    if ft.empty:
        return pd.DataFrame(columns=["person_id", "trip", "clutch", "made"])
    desc = ft["description"].fillna("").astype(str)
    sub = ft["subType"].fillna("").astype(str) if "subType" in ft.columns else pd.Series("", index=ft.index)
    clock = ft["clock"].map(common.parse_clock)
    per = pd.to_numeric(ft["period"], errors="coerce").fillna(0).astype(int)
    out = pd.DataFrame({
        "person_id": pd.to_numeric(ft["personId"], errors="coerce").fillna(0).astype(int).values,
        "trip": [trip_of(a, b) for a, b in zip(desc, sub)],
        "clutch": [bool(c is not None and not pd.isna(c) and common.is_clutch(p, c, m)) for p, c, m in zip(per, clock, ft["_margin"])],
        "made": (~desc.str.lstrip().str.startswith("MISS ")).astype(int).values})
    return out[out["person_id"] > 0].reset_index(drop=True)


def summarize(rows: pd.DataFrame) -> pd.DataFrame:
    """Oyuncu × atış sırası × clutch: fta, ftm."""
    if rows.empty:
        return pd.DataFrame(columns=COLS)
    return rows.groupby(["person_id", "trip", "clutch"], as_index=False).agg(fta=("made", "size"), ftm=("made", "sum"))


def pct(ftm, fta):
    return np.round(np.asarray(ftm, float) / np.where(np.asarray(fta) > 0, fta, np.nan), 4)
