# -*- coding: utf-8 -*-
"""PBP özellik katmanı için ortak SAF yardımcılar: oyun saati, clutch, sezon→arketip eşlemesi.

Ağ/dosya yok (arketip yükleyici hariç, o da dışarıdan enjekte edilebilir). F2-F4 hepsi bunları kullanır.
"""
from __future__ import annotations

import re

import pandas as pd

REG_PERIOD_SECONDS = 12 * 60
OT_PERIOD_SECONDS = 5 * 60
CLUTCH_SECONDS = 5 * 60            # son 5 dk (4. periyot veya uzatma)
CLUTCH_MARGIN = 5                  # ±5 sayı

_CLOCK = re.compile(r"^PT(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?$")


def parse_clock(clock) -> float | None:
    """playbyplayv3 saati 'PT05M32.00S' → kalan saniye (5*60+32). Geçersiz → None."""
    if clock is None or (isinstance(clock, float) and pd.isna(clock)):
        return None
    m = _CLOCK.match(str(clock).strip())
    if not m or not (m.group(1) or m.group(2)):
        return None
    return int(m.group(1) or 0) * 60 + float(m.group(2) or 0)


def period_length(period: int) -> int:
    return REG_PERIOD_SECONDS if period <= 4 else OT_PERIOD_SECONDS


def seconds_elapsed(period: int, clock_left: float) -> float:
    """Maçın başlangıcından geçen saniye (periyot + kalan saat)."""
    period = int(period)
    before = min(period - 1, 4) * REG_PERIOD_SECONDS + max(period - 5, 0) * OT_PERIOD_SECONDS
    return before + (period_length(period) - clock_left)


def seconds_remaining_regulation(period: int, clock_left: float) -> float:
    """Normal sürenin bitimine kalan saniye (uzatmada 0'dan büyük = o periyodun kalanı)."""
    if period <= 4:
        return (4 - period) * REG_PERIOD_SECONDS + clock_left
    return clock_left


def is_clutch(period: int, clock_left: float, margin: int | float) -> bool:
    """Son 5 dk (4. periyot ya da uzatma) ve fark ±5 içinde."""
    return int(period) >= 4 and clock_left <= CLUTCH_SECONDS and abs(margin) <= CLUTCH_MARGIN


def season_label(start: int) -> str:
    return f"{start}-{(start + 1) % 100:02d}"


def season_start(season: str) -> int:
    return int(str(season)[:4])


def archetype_map(scores: pd.DataFrame | None) -> dict[int, str]:
    """Bir sezonun skor tablosundan {PLAYER_ID: primary_arch}. Sütun adı büyük/küçük harfe duyarsız;
    tablo yoksa/boşsa/sütun yoksa boş sözlük (arketip rozeti olmadan da yanıt çalışsın)."""
    if scores is None or scores.empty:
        return {}
    cols = {str(c).lower(): c for c in scores.columns}
    pid, arch = cols.get("player_id"), cols.get("primary_arch")
    if pid is None or arch is None:
        return {}
    s = scores[[pid, arch]].dropna()
    return {int(p): str(a) for p, a in zip(s[pid], s[arch]) if str(a)}


def load_archetype_map(season: str, read=None) -> dict[int, str]:
    """Sezonun player_scores dosyasından arketip eşlemesi (en iyi çaba: dosya yoksa boş)."""
    try:
        if read is None:
            from api import season_data
            p = season_data.season_file(season, "player_scores")
            if not p.exists():
                return {}
            read = pd.read_parquet
            return archetype_map(read(p))
        return archetype_map(read(season))
    except Exception:                                   # noqa: BLE001
        return {}
