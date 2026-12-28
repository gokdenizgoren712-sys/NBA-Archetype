# -*- coding: utf-8 -*-
"""Big Games uydurma takım kimliği: ad, kısaltma, renkler, rozet. Gerçek NBA takım adı / şehir+maskot yok.

Şehir ve maskot listeleri KURAL (isim havuzu), kart değeri değil. Hepsi deterministik: aynı tohum → aynı takım
(common.rng, süreçler arası aynı). Kara liste testi (tests/test_bigg_duel.py) gerçek NBA adlarına karşı çalışır.
"""

from __future__ import annotations

import colorsys

from src.arcade.common import rng

CITIES = (
    "Harbor City", "Red Mesa", "Iron Ridge", "Silver Bay", "Cedar Falls", "Copper Basin", "Northgate", "Stormvale",
    "Amber Coast", "Granite Peak", "Lakeshore", "Pine Hollow", "Sun Valley", "Crescent Bay", "Ember Fields",
    "Frost Harbor", "Golden Plains", "Willow Creek", "Blue Summit", "Stone Haven", "Maple Ridge", "Coral Point",
    "Thunder Flats", "Ashford", "Driftwood", "Falcon Heights", "Glass Lake", "Hollow Pines", "Ivory Coast Bay",
    "Jade Valley", "Kestrel Bluff", "Lantern Bay", "Mistral Reach", "Oak Meridian", "Prairie Gate", "Quarry Hill",
    "Rivermoor", "Saltmarsh", "Timber Cove", "Violet Dunes",
)
MASCOTS = (
    "Tides", "Embers", "Comets", "Vipers", "Ironclads", "Sentinels", "Drifters", "Foxes", "Talons", "Tempest",
    "Cyclones", "Glaciers", "Harriers", "Marauders", "Pilots", "Otters", "Badgers", "Condors", "Scorpions",
    "Phantoms", "Anchors", "Lanterns", "Bison", "Herons", "Mustangs", "Ospreys", "Cobras", "Voyagers", "Gales",
    "Forgers", "Nomads", "Lancers", "Rangers", "Stingers", "Wardens", "Cinders", "Prowlers", "Skiffs", "Cutters",
    "Regents",
)
SHAPES = ("shield", "circle", "hex", "diamond")
STRIPES = ("none", "band", "diagonal", "chevron")


def _hex(h: float, s: float, v: float) -> str:
    r, g, b = colorsys.hsv_to_rgb(h, s, v)
    return "#{:02x}{:02x}{:02x}".format(int(r * 255), int(g * 255), int(b * 255))


def team_identity(seed) -> dict:
    """{name, short (3 harf), colors [2 hex], badge {shape, monogram, stripe}} — tohumdan deterministik."""
    r = rng("team", seed)
    city, mascot = r.choice(CITIES), r.choice(MASCOTS)
    h = r.random()
    c1 = _hex(h, r.uniform(0.55, 0.9), r.uniform(0.35, 0.65))
    c2 = _hex((h + r.uniform(0.3, 0.6)) % 1.0, r.uniform(0.15, 0.6), r.uniform(0.8, 0.97))
    return {
        "name": f"{city} {mascot}",
        "short": "".join(ch for ch in city if ch.isalpha())[:3].upper(),
        "colors": [c1, c2],
        "badge": {"shape": r.choice(SHAPES), "monogram": city[0] + mascot[0], "stripe": r.choice(STRIPES)},
    }
