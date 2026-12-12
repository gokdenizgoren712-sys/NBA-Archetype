# -*- coding: utf-8 -*-
"""Mutabakat: çekilen olaylar/rotasyon, kutu skoruyla (tablo A) tutuyor mu?

Plan §5. Uymayan maç yine kaydedilir ama `pbp_backfill`'e 'mismatch' düşer ve sayısı
sync-health'te görünür (hedef: maçların ≥%99'u birebir).

  * Olaylar: oyuncu başına PTS (son pointsTotal), FGA (isFieldGoal), REB (oyuncu
    ribaundu) = kutu skoru.
  * Rotasyon: her an takım başına tam 5 oyuncu; oyuncu dakikası kutu dakikasıyla ±1.

Kutu skoru satırı yoksa (ör. eski sezon, tablo A henüz çekilmedi) kontrol YAPILAMAZ:
sonuç checked=False döner, maç 'done' sayılır ama 'unverified' notu düşer.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from .derive import lineup_stints, player_minutes, ON_COURT

MINUTES_TOLERANCE = 1.0


@dataclass
class Check:
    ok: bool = True
    checked: bool = False
    problems: list[str] = field(default_factory=list)

    def note(self) -> str:
        if not self.checked:
            return "unverified"
        return "" if self.ok else "; ".join(self.problems[:4])[:300]


def event_totals(pbp: pd.DataFrame) -> pd.DataFrame:
    """Olaylardan oyuncu başına PTS/FGA/REB (PLAYER_ID indeksli)."""
    p = pbp[pbp["personId"] > 0]
    pts = p.groupby("personId")["pointsTotal"].max().fillna(0)
    fga = p[p["isFieldGoal"] == 1].groupby("personId").size()
    # Takım ribaundunda personId takım kimliğine eşit ya da 0 olabilir → ele
    reb_rows = p[(p["actionType"].astype(str) == "Rebound") & (p["personId"] != p["teamId"])]
    reb = reb_rows.groupby("personId").size()
    out = pd.DataFrame({"PTS": pts, "FGA": fga, "REB": reb}).fillna(0).astype(int)
    out.index.name = "PLAYER_ID"
    return out


def reconcile_pbp(pbp: pd.DataFrame, box: pd.DataFrame | None) -> Check:
    """box: o maçın tablo-A satırları (PLAYER_ID, PTS, FGA?, REB?)."""
    res = Check()
    if box is None or box.empty or pbp.empty:
        return res
    res.checked = True
    ev = event_totals(pbp)
    b = box.set_index("PLAYER_ID")
    for metric in ("PTS", "FGA", "REB"):
        if metric not in b.columns:
            continue                                   # eski sezonda sütun yok → o metrik atlanır
        box_vals = pd.to_numeric(b[metric], errors="coerce")
        if box_vals.isna().all():
            continue
        ev_vals = ev[metric].reindex(box_vals.index).fillna(0)
        bad = box_vals[(box_vals.fillna(0) != ev_vals) & box_vals.notna()]
        if len(bad):
            res.ok = False
            res.problems.append(f"{metric}:{len(bad)}")
    return res


def check_rotation(rotation: pd.DataFrame, box: pd.DataFrame | None = None) -> Check:
    """Her an takım başına 5 oyuncu + (kutu skoru varsa) dakika ±1."""
    res = Check()
    if rotation.empty:
        return res
    res.checked = True
    stints = lineup_stints(rotation)
    bad = stints[stints["N_ON_COURT"] != ON_COURT]
    if len(bad):
        res.ok = False
        res.problems.append(f"not5:{len(bad)}")
    if box is not None and not box.empty and "MIN" in box.columns:
        mins = player_minutes(rotation).set_index("PERSON_ID")["MIN"]
        b = pd.to_numeric(box.set_index("PLAYER_ID")["MIN"], errors="coerce").dropna()
        both = mins.reindex(b.index).dropna()
        off = (both - b.reindex(both.index)).abs() > MINUTES_TOLERANCE
        if off.any():
            res.ok = False
            res.problems.append(f"min:{int(off.sum())}")
    return res
