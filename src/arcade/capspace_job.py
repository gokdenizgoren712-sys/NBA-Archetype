# -*- coding: utf-8 -*-
"""Cap Space günlük tahta işi — AYRI SÜREÇTE çalışır (api/arcade.py). Saf-Python maç simülasyonu 3–40 sn GIL tutar;
API sürecinde thread olarak koşsa canlı istekleri yavaşlatırdı. Yalnızca `src` içe aktarır (FastAPI yüklemez)."""

from __future__ import annotations


def compute(season: str, day: str) -> tuple:
    from src.arcade import capspace as C
    return C.cached_day(season, day)
